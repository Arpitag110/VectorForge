"""Supplementary clean-process RSS and traced directory measurements.

Run after benchmarks.storage. No tracing in the RSS workers. Input generation and
file construction run in the parent so child RSS excludes reference datasets.
"""

import argparse
import csv
import json
import subprocess
import sys
import tempfile
import tracemalloc
from contextlib import ExitStack
from pathlib import Path

from benchmarks.storage import PROCESS, dataset, require, rss, settings, write
from vectorforge.memory.block_reader import BlockReader
from vectorforge.memory.memory_mapper import MemoryMapper
from vectorforge.storage.metadata_store import MetadataStore
from vectorforge.storage.payload_store import PayloadStore
from vectorforge.storage.record_directory import DirectoryLimits, RecordDirectory
from vectorforge.storage.vector_store import VectorStore


def probe(root: Path, n: int, dims: int, trace: bool) -> dict:
    """Measure one clean open, or trace directory construction separately."""
    opts = settings(root, dims)
    # Only verified, tail-free test fixtures are passed to this private worker.
    limits = DirectoryLimits(vector_rows=n, payload_size=(root/"payloads.vf").stat().st_size,
                             metadata_size=(root/"metadata.vf").stat().st_size)
    with ExitStack() as stack:
        start = rss()
        stack.enter_context(VectorStore(**opts).open(committed_rows=n))
        stack.enter_context(PayloadStore(**opts).open(committed_size=limits.payload_size))
        stack.enter_context(MetadataStore(**opts).open(committed_size=limits.metadata_size))
        before = rss()
        if trace:
            tracemalloc.start()
        directory = stack.enter_context(RecordDirectory(**opts).open(
            entry_count=n, active_count=n, limits=limits))
        if trace:
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            return dict(directory_traced_bytes=current, directory_peak_traced_bytes=peak)
        after = rss()
        mapper = stack.enter_context(MemoryMapper(**opts).open(committed_rows=n))
        opened = rss()
        seen = 0
        sampled_peak = opened
        for block in BlockReader(mapper, directory).iter_blocks():
            seen += len(block.rows)
            sampled_peak = max(sampled_peak, rss())
        require(seen == n)
        return dict(start_rss=start, stores_rss=before, directory_rss=after,
                    directory_delta=after-before, reopened_rss=opened, map_delta=opened-after,
                    scan_sample_peak=sampled_peak, after_scan_rss=rss(),
                    peak_wset=getattr(PROCESS.memory_info(), "peak_wset", None))


def measure(output: Path) -> None:
    """Recreate identical datasets and verify identity against the timed run."""
    meta = json.loads((output/"environment.json").read_text(encoding="utf8"))
    require(meta["status"] == "complete")
    with (output/"memory.csv").open("x", newline="", encoding="utf8") as stream:
        writer = None
        for dims in meta["dimensions"]:
            for n in meta["sizes"]:
                print(n, dims, flush=True)
                with tempfile.TemporaryDirectory(prefix="vf-memory-") as scratch:
                    data = dataset(n, dims, meta["seed"])
                    require(data[-1] == meta["datasets"][f"{n}x{dims}"]["body_sha256"])
                    write(Path(scratch), data, 4096, lambda *a: None)
                    del data
                    for trial in range(meta["repeats"]):
                        row = dict(n=n, dims=dims, trial=trial)
                        for mode in ("rss", "trace"):
                            args = [sys.executable, "-B", "-m", "benchmarks.storage_memory",
                                    scratch, "--worker", mode, str(n), str(dims)]
                            row.update(json.loads(subprocess.check_output(args, text=True)))
                        if writer is None:
                            writer = csv.DictWriter(stream, fieldnames=list(row))
                            writer.writeheader()
                        writer.writerow(row)
                        stream.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--worker", nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        mode, n, dims = args.worker
        print(json.dumps(probe(args.path, int(n), int(dims), mode == "trace")))
    else:
        measure(args.path)
