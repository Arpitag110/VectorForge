"""P03-T09. Run serially with python -m benchmarks.storage from the checkout."""

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
import tracemalloc
from contextlib import ExitStack
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from struct import pack
from time import perf_counter_ns as clock
from uuid import UUID

import numpy as np
import psutil

from benchmarks.file_io import storage_info
from benchmarks.vector_representation import cpu_name
from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.models import CollectionSchema, RecordLocation
from vectorforge.memory.block_reader import BlockReader
from vectorforge.memory.memory_mapper import MemoryMapper
from vectorforge.storage.metadata_store import MetadataStore
from vectorforge.storage.payload_store import PayloadStore
from vectorforge.storage.record_directory import DirectoryLimits, RecordDirectory
from vectorforge.storage.vector_store import VectorStore

BATCHES = (1, 256, 4096)
BLOCKS = (256, 1024, 4096, 8192, 16384)
FILES = ("vectors.vf", "payloads.vf", "metadata.vf", "directory.vf")
PROCESS = psutil.Process()


def rss() -> int:
    return PROCESS.memory_info().rss


def require(ok: bool) -> None:
    if not ok:
        raise ValueError("Storage benchmark verification failed")


def settings(root, dims, block=4096):
    return dict(config=EngineConfig(data_root=root, block_rows=block), generation=1,
                schema=CollectionSchema(collection_id=UUID(int=42), dimensions=dims,
                                        metric=DistanceMetric.COSINE, name="survey"))


def dataset(n, dims, seed):
    """Build inputs and independent expected body digests outside timers."""
    vectors = np.random.default_rng(seed).standard_normal((n, dims), dtype=np.float32)
    order = np.random.default_rng(seed + n).permutation(n).tolist()
    texts, objects = [], []
    digests = [hashlib.sha256() for _ in FILES]
    digests[0].update(vectors.astype("<f4", copy=False))
    po = mo = 64
    for i in range(n):
        text = (f"Survey {i//8}, section {i%8}. नदी का जल स्तर।\n" +
                "Seasonal rainfall feeds the river and replenishes groundwater. " * (1 + i % 7))
        obj = {"document": i//8, "page": i%8, "verified": bool(i%2),
               "tags": ["water", "जल", "climate"][:1+i%3]}
        texts.append(text)
        objects.append(obj)
        p = text.encode()
        m = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
        digests[1].update(p)
        digests[2].update(m)
        digests[3].update(pack("<6QI12x", 7*i+11, i, po, len(p), mo, len(m), 6))
        po += len(p)
        mo += len(m)
    return vectors, texts, objects, order, DirectoryLimits(
        vector_rows=n, payload_size=po, metadata_size=mo), [h.hexdigest() for h in digests]


def verify(root, hashes):
    for name, expected in zip(FILES, hashes, strict=True):
        with (root/name).open("rb") as f:
            f.seek(64)
            digest = hashlib.sha256()
            for part in iter(lambda: f.read(1048576), b""):
                digest.update(part)
            require(digest.hexdigest() == expected)


def write(root, data, batch, emit):
    """Time each component and enclosing four-store batch. Sync once at end."""
    x, texts, objects, _, limits, hashes = data
    n, dims = x.shape
    opts = settings(root, dims)
    timings = [[] for _ in range(5)]
    with ExitStack() as stack:
        v, p, m, d = [stack.enter_context(cls(**opts).create())
                      for cls in (VectorStore, PayloadStore, MetadataStore, RecordDirectory)]
        for i in range(0, n, batch):
            end = min(n, i+batch)
            t = clock()
            first = v.append(x[i]) if batch == 1 else v.append_rows(x[i:end])
            a = clock()
            ps = [p.append(texts[i])] if batch == 1 else p.append_many(texts[i:end])
            b = clock()
            ms = [m.append(objects[i])] if batch == 1 else m.append_many(objects[i:end])
            c = clock()
            entries = [RecordLocation(vector_id=7*(i+j)+11, vector_row=first+j,
                                      payload_offset=po, payload_length=pl, metadata_offset=mo,
                                      metadata_length=ml, flags=6)
                       for j, ((po, pl), (mo, ml)) in enumerate(zip(ps, ms, strict=True))]
            if batch == 1:
                d.append(entries[0], limits=limits)
            else:
                d.append_many(entries, limits=limits)
            finish = clock()
            for samples, elapsed in zip(timings, (a-t, b-a, c-b, finish-c, finish-t)):
                samples.append(elapsed)
        t = clock()
        for store in (v, p, m, d):
            store.flush_and_sync()
        sync = clock()-t
    sizes = [(root/file).stat().st_size-64 for file in FILES]
    for name, samples, size in zip(("vector", "payload", "metadata", "directory", "record"),
                                   timings, sizes+[sum(sizes)], strict=True):
        emit("write_"+name, batch, samples, n, size)
    emit("sync_four", batch, [sync], 0, 0)
    emit("write_synced", batch, [sum(timings[-1])+sync], n, sum(sizes))
    verify(root, hashes)


def reopen(root, data, emit, stack):
    x, _, _, _, bounds, _ = data
    n, dims = x.shape
    opts = settings(root, dims)
    handles = []
    start_rss = rss()
    for cls, args, name in (
            (VectorStore, dict(committed_rows=n), "vectors"),
            (PayloadStore, dict(committed_size=bounds.payload_size), "payload"),
            (MetadataStore, dict(committed_size=bounds.metadata_size), "metadata"),
            (RecordDirectory, dict(entry_count=n, limits=bounds), "directory"),
            (MemoryMapper, dict(committed_rows=n), "map")):
        before = rss()
        t = clock()
        handle = cls(**opts).open(**args)
        elapsed = clock()-t
        handles.append(stack.enter_context(handle))
        emit("open_"+name, 0, [elapsed], n if name=="directory" else 0,
             n*64 if name=="directory" else 0, rss_delta=rss()-before)
    stats = handles[-1].stats()
    emit("reopen_rss", 0, [], 0, 0, rss_delta=rss()-start_rss,
         mapped=stats.mapped_bytes, logical=stats.logical_bytes)
    return handles


def reads(data, handles, emit, trial):
    x, texts, objects, order, _, _ = data
    v, p, m, d, mapper = handles
    n, dims = x.shape
    random_rows = order[:1000]
    sequential = list(range(len(random_rows)))
    jobs = []
    for suffix, indices in (("seq", sequential), ("random", random_rows)):
        jobs.extend([("vector_"+suffix, indices, v.read_row),
                     ("map_"+suffix, indices, mapper.read_row)])
    if trial % 2:
        jobs.reverse()
    for name, indices, get in jobs:
        samples = []
        for i in indices:
            t = clock()
            result = get(i)
            samples.append(clock()-t)
            require(np.array_equal(result, x[i]))
        emit(name, 1, samples, len(indices), len(indices)*dims*4)

    samples = [[] for _ in range(4)]
    pb = mb = 0
    for i in random_rows:
        key = 7*i+11
        t = clock()
        loc = d.lookup(key)
        a = clock()
        vector = v.read_row(loc.vector_row)
        b = clock()
        text = p.read(loc.payload_offset, loc.payload_length)
        c = clock()
        obj = m.read(loc.metadata_offset, loc.metadata_length)
        finish = clock()
        for group, ns in zip(samples, (a-t, c-b, finish-c, finish-t)):
            group.append(ns)
        require(loc.vector_row == i and np.array_equal(vector, x[i])
                and text == texts[i] and obj == objects[i])
        pb += loc.payload_length
        mb += loc.metadata_length
    count = len(random_rows)
    vb = count*dims*4
    for name, times, size in zip(("lookup", "payload_read", "metadata_read", "record_read"),
                                 samples, (0, pb, mb, vb+pb+mb)):
        emit(name, 1, times, count, size)

    # Compare equivalent full sequential copies, without directory resolution.
    for name, source in (("binary_range", v), ("map_range", mapper)):
        times = []
        for start in range(0, n, 4096):
            end = min(start+4096, n)
            t = clock()
            result = (source.read_rows(range(start, end)) if source is v
                      else source.read_rows(range(start, end)))
            times.append(clock()-t)
            require(np.array_equal(result, x[start:end]))
        emit(name, 4096, times, n, x.nbytes)

def blocks(root, data, directory, emit, trial):
    x, _, _, order, _, _ = data
    n, dims = x.shape
    for size in BLOCKS[trial:] + BLOCKS[:trial]:
        with MemoryMapper(**settings(root, dims, size)).open(committed_rows=n) as mapper:
            reader = BlockReader(mapper, directory)
            for name, factory in (("scan", reader.iter_blocks),
                                  ("gather", lambda: reader.iter_candidates(order))):
                iterator = factory()
                seen = 0
                times = []
                while seen < n:
                    t = clock()
                    block = next(iterator)
                    times.append(clock()-t)
                    end = min(seen+size, n)
                    rows = np.arange(seen, end) if name=="scan" else np.asarray(order[seen:end])
                    require(np.array_equal(block.rows, rows)
                            and np.array_equal(block.vector_ids, rows*7+11)
                            and np.array_equal(block.vectors, x[rows]))
                    seen = end
                    del block
                require(next(iterator, None) is None)
                # Separate allocation pass: tracing does not affect measured latency.
                tracemalloc.start()
                try:
                    sample = next(factory())
                    peak = tracemalloc.get_traced_memory()[1]
                    output = sample.vectors.nbytes + sample.rows.nbytes + sample.vector_ids.nbytes
                    del sample
                finally:
                    tracemalloc.stop()
                emit(name, size, times, n, x.nbytes, traced=peak, output=output)


def run(output: Path, sizes=(1000, 10000, 100000), dimensions=(128, 384), repeats=3, seed=42):
    if repeats < 2 or min(*sizes, *dimensions) < 1:
        raise ValueError("Use positive sizes and at least two repeats")
    output.mkdir(parents=True, exist_ok=False)
    start = clock()
    with tempfile.TemporaryDirectory(prefix="vf-storage-") as scratch:
        root = Path(scratch).resolve()
        meta = dict(status="incomplete", started=datetime.now(UTC).isoformat(), seed=seed,
                    sizes=sizes, dimensions=dimensions, repeats=repeats, batches=BATCHES,
                    blocks=BLOCKS, platform=platform.platform(), python=sys.version, cpu=cpu_name(),
                    cores=psutil.cpu_count(False), logical_cpus=psutil.cpu_count(),
                    ram=psutil.virtual_memory().total, storage=storage_info(root), datasets={},
                    versions={k: version(k) for k in ("numpy", "psutil", "matplotlib")},
                    revision=subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip(),
                    script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())

        def save():
            (output/"environment.json").write_text(json.dumps(meta, indent=2), encoding="utf8")

        save()
        with (output/"trials.csv").open("w", newline="", encoding="utf8") as f:
            writer = csv.writer(f)
            writer.writerow("n dims trial operation batch calls records bytes total_ns mean_ns median_ns p95_ns records_s MB_s rss rss_delta mapped logical traced output".split())

            def emit(name, batch, samples, count, size, rss_delta="", mapped="", logical="",
                     traced="", output=""):
                total = sum(samples)
                med, high = np.percentile(samples, [50, 95]) if samples else ("", "")
                writer.writerow([n, dims, trial, name, batch, len(samples), count, size, total,
                                 total/len(samples) if samples else "", med, high,
                                 count*1e9/total if count else "", size*1000/total if size else "",
                                 rss(), rss_delta, mapped, logical, traced, output])

            for dims in dimensions:
                for n in sizes:
                    print(f"{n} x {dims}", flush=True)
                    data = dataset(n, dims, seed)
                    with tempfile.TemporaryDirectory(dir=root) as warm:
                        small = dataset(min(256, n), dims, seed)
                        noop = lambda *a, **kw: None
                        write(Path(warm), small, 1, noop)
                        with ExitStack() as stack:
                            handles = reopen(Path(warm), small, noop, stack)
                            reads(small, handles, noop, 0)
                            blocks(Path(warm), small, handles[3], noop, 0)
                    for trial in range(repeats):
                        rotation = trial % len(BATCHES)
                        with ExitStack() as paths:
                            for batch in BATCHES[rotation:] + BATCHES[:rotation]:
                                path = Path(paths.enter_context(tempfile.TemporaryDirectory(dir=root)))
                                write(path, data, batch, emit)
                                print(f"  trial {trial+1} verified batch {batch}", flush=True)
                            with ExitStack() as stack:
                                handles = reopen(path, data, emit, stack)
                                reads(data, handles, emit, trial)
                                blocks(path, data, handles[3], emit, trial)
                            meta["datasets"][f"{n}x{dims}"] = dict(
                                file_bytes={file:(path/file).stat().st_size for file in FILES},
                                body_sha256=data[-1])
                            f.flush()
                            save()
                    del data
    meta.update(status="complete", elapsed_ns=clock()-start,
                process_peak_wset=getattr(PROCESS.memory_info(), "peak_wset", None))
    save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1000, 10000, 100000])
    parser.add_argument("--dimensions", nargs="+", type=int, default=[128, 384])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    run(**vars(parser.parse_args()))
