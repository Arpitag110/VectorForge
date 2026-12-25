"""P02-T05. Run from the checkout with python -m benchmarks.file_io."""

import argparse
import csv
import hashlib
import json
import platform
import random
import statistics
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from time import get_clock_info, perf_counter_ns
from typing import Any

import psutil

from benchmarks.vector_representation import cpu_name
from vectorforge.storage.binary_file import BinaryFile

type Row = dict[str, Any]
BATCHES = (1, 100, 1000, 4096)
SEQUENTIAL = ("write", "read", "append")
WIDTHS = (64, 512, 1536)
PROCESS = psutil.Process()


def cases(n: int) -> list[tuple[str, int, str, int]]:
    """Separate the batch sweep from a fixed 100-record append sync sweep."""
    jobs = [(op, b, "none", 0) for op in SEQUENTIAL for b in BATCHES if b <= n]
    jobs.append(("random_read", 1, "none", 0))
    for mode in ("flush", "fsync"):
        for interval in sorted({100, 1000, n}):
            if interval <= n:
                jobs.append(("append", 100, mode, interval))
    return jobs


def measure(path: Path, source: bytes, width: int, order: list[int],
            op: str, batch: int, policy: str, interval: int) -> Row:
    """Measure one complete pass. Setup, readback checks and cleanup are untimed."""
    n = len(order)
    size = len(source)
    if size != n * width or (op, batch, policy, interval) not in cases(n):
        raise ValueError("Invalid workload")
    reading = op in ("read", "random_read")
    data = memoryview(source)
    # Distinct initial bytes expose missed reads and writes, including zero bytes.
    target = bytearray(source.translate(INVERT)) if reading else None
    starts = order if op == "random_read" else range(0, n, batch)
    stride = batch * width
    calls = syncs = 0
    with BinaryFile.create(path) as file:
        if reading:
            file.write_all(0, data)
        elif op == "write":
            file.write_all(0, source.translate(INVERT))
        if op != "append":
            file.flush_and_sync()
        before = PROCESS.memory_info().rss
        begin = perf_counter_ns()
        for i in starts:
            start = i * width
            end = min(start + stride, size)
            if reading:
                target[start:end] = file.read_exact(start, end - start)
            elif op == "write":
                file.write_all(start, data[start:end])
            else:
                if file.append(data[start:end]) != start:
                    raise RuntimeError("Append offset mismatch")
                if interval and (end == size or (end // width) % interval == 0):
                    if policy == "flush":
                        file.flush()
                    else:
                        file.flush_and_sync()
                    syncs += 1
            calls += 1
        ns = perf_counter_ns() - begin
        after = PROCESS.memory_info().rss
        if file.size() != size or calls != (n+batch-1)//batch:
            raise RuntimeError("Incomplete pass")
        if reading:
            if target != source:
                raise RuntimeError("Read content mismatch")
        else:
            # Drain deferred writes outside the measurement before the next trial.
            if policy != "fsync":
                file.flush_and_sync()
    if not reading:
        with BinaryFile.open(path) as check:
            for pos in range(0, size, 2**20):
                piece = source[pos:pos+2**20]
                if check.read_exact(pos, len(piece)) != piece:
                    raise RuntimeError("Write content mismatch")
    path.unlink()
    return dict(records=n, width=width, operation=op, batch=batch, policy=policy,
                interval=interval, elapsed_ns=ns, bytes=size, transfer_calls=calls,
                flush_calls=syncs, fsync_calls=syncs if policy == "fsync" else 0,
                logical_calls=calls+syncs, us_per_transfer=ns/calls/1000,
                MB_s=size*1000/ns, records_s=n*1e9/ns, rss_before=before,
                rss_after=after, verified=True)


INVERT = bytes(range(255, -1, -1))


def summarize(rows: list[Row], repeats: int) -> list[Row]:
    """Median pass times with ratios only between equivalent sync policies."""
    keys = ("records", "width", "operation", "batch", "policy", "interval")
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    result = []
    for key, group in sorted(groups.items()):
        if sorted(r["trial"] for r in group) != list(range(1, repeats+1)):
            raise ValueError("Incomplete trial group")
        times = [r["elapsed_ns"] / 1e6 for r in group]
        ms = statistics.median(times)
        n, w, op, b, policy, interval = key
        baseline = groups.get((n, w, op, 1, policy, interval))
        speedup = statistics.median(r["elapsed_ns"] / 1e6 for r in baseline)/ms if baseline else None
        result.append(dict(zip(keys, key), median_ms=ms, min_ms=min(times), max_ms=max(times),
                           mean_ms=statistics.mean(times), MB_s=n*w/(1000*ms), records_s=n*1000/ms,
                           us_per_transfer=ms*1000/group[0]["transfer_calls"], speedup=speedup))
    return result


def storage_info(root: Path) -> Row:
    parts = [p for p in psutil.disk_partitions(all=True) if root.is_relative_to(Path(p.mountpoint))]
    part = max(parts, key=lambda p: len(p.mountpoint), default=None)
    return dict(volume=root.anchor, filesystem=part.fstype if part else None,
                mount_options=part.opts if part else None, free_bytes=psutil.disk_usage(str(root)).free,
                cache="OS-managed, no eviction or direct I/O; reads immediately after synced setup")


def run(output: Path, sizes: list[int], repeats: int, seed: int, temp_root: Path | None) -> Path:
    """Run serially in a private scratch directory. Preserve partial evidence on error."""
    if not sizes or len(sizes) != len(set(sizes)) or min(sizes) < 100 or repeats < 2:
        raise ValueError("Use distinct sizes >= 100 and at least two trials")
    now = datetime.now(UTC)
    out = output / now.strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True)
    rows = []
    rng = random.Random(seed)
    with tempfile.TemporaryDirectory(prefix="vf-io-", dir=temp_root) as scratch:
        root = Path(scratch).resolve()
        path = root/"scratch.bin"
        manifest = dict(started=now.isoformat(), status="incomplete", seed=seed, sizes=sizes,
                        widths=WIDTHS, batches=BATCHES, repeats=repeats, args=sys.argv[1:],
                        warmup="one untimed pass per 100-row case, 100 records per width",
                        source="Random(seed + width).randbytes(n * width)",
                        order="Random(seed + n).shuffle(list(range(n)))",
                        datasets={}, python=sys.version, platform=platform.platform(), cpu=cpu_name(),
                        physical_cores=psutil.cpu_count(False), logical_cpus=psutil.cpu_count(),
                        ram_bytes=psutil.virtual_memory().total, storage=storage_info(root),
                        versions={k: version(k) for k in ("numpy", "psutil", "matplotlib")},
                        timer=vars(get_clock_info("perf_counter")),
                        commit=subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip(),
                        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        def save() -> None:
            (out/"run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")

        save()
        with (out/"raw.csv").open("w", newline="", encoding="utf8") as f:
            for w in WIDTHS:
                for n in sizes:
                    source = random.Random(seed + w).randbytes(n*w)
                    order = list(range(n))
                    random.Random(seed+n).shuffle(order)
                    manifest["datasets"][f"{n}x{w}"] = dict(
                        sha256=hashlib.sha256(source).hexdigest(),
                        permutation_sha256=hashlib.sha256(json.dumps(order).encode()).hexdigest())
                    save()
                    if n == sizes[0]:
                        for job in cases(100):
                            measure(path, source[:100*w], w, list(range(99,-1,-1)), *job)
                    jobs = cases(n)
                    for trial in range(1, repeats+1):
                        rng.shuffle(jobs)
                        print(w, n, trial, flush=True)
                        for job in jobs:
                            row = dict(trial=trial, **measure(path, source, w, order, *job))
                            if not rows:
                                writer = csv.DictWriter(f, fieldnames=list(row))
                                writer.writeheader()
                            rows.append(row)
                            writer.writerow(row)
                        f.flush()
                    del source
    summary = summarize(rows, repeats)
    with (out/"summary.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    plots(out, summary)
    manifest.update(status="complete", finished=datetime.now(UTC).isoformat(), samples=len(rows))
    save()
    return out


def plots(out: Path, rows: list[Row]) -> None:
    """Draw medians from the measured matrix with a common legend per figure."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sizes = sorted({r["records"] for r in rows})
    colors = ["#3765ac", "#e07335", "#14846c", "#844e9e"]
    for op in (*SEQUENTIAL, "random_read", "sync"):
        fig, panels = plt.subplots(1, 3, figsize=(13, 4.6))
        for w, ax in zip(WIDTHS, panels):
            for n in sizes:
                group = [r for r in rows if r["records"] == n and r["width"] == w]
                if op == "sync":
                    points = [r for r in group if r["operation"] == "append" and r["batch"] == 100]
                    points.sort(key=lambda r: (r["policy"] != "none", r["policy"] == "fsync", r["interval"]))
                    def label(r: Row) -> str:
                        if not r["interval"]:
                            return "none"
                        suffix = "end" if r["interval"] == n else str(r["interval"])
                        return r["policy"] + " " + suffix

                    labels = ["none", "flush 100", "flush 1000", "flush end",
                              "fsync 100", "fsync 1000", "fsync end"]
                    ax.set_xticks(range(len(labels)), labels)
                    x = [labels.index(label(r)) for r in points]
                    y = [r["median_ms"] for r in points]
                elif op == "random_read":
                    points = [next(r for r in group if r["operation"] == key and r["batch"] == 1)
                              for key in ("read", "random_read")]
                    x, y = ["Sequential", "Random"], [r["MB_s"] for r in points]
                else:
                    points = [r for r in group if r["operation"] == op and r["policy"] == "none"]
                    x, y = [str(r["batch"]) for r in points], [r["MB_s"] for r in points]
                ax.plot(x, y, marker="o", color=colors[sizes.index(n) % len(colors)], label=f"{n:,} records")
            ax.set_title(f"{w:,} bytes per record")
            ax.set_yscale("log")
            ax.grid(axis="y", alpha=.25)
            if op == "sync":
                ax.tick_params(axis="x", labelrotation=60, labelsize=8)
            elif op != "random_read":
                ax.set_xlabel("Records per call")
        panels[0].set_ylabel("Median ms per pass (log)" if op == "sync" else "Median MB/s (log)")
        fig.suptitle({"sync":"Append • 100 records per call • policy and interval in records",
                      "random_read":"Cached reads • one record per call"}.get(
                          op, f"Sequential {op} • OS cache • no timed sync"))
        fig.legend(*panels[0].get_legend_handles_labels(), loc="lower center", ncol=len(sizes))
        fig.tight_layout(rect=(0, .10, 1, .95))
        fig.savefig(out/(op+".png"), dpi=150)
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000, 100000])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=Path("benchmarks/results/file_io"))
    parser.add_argument("--temp-root", type=Path)
    args = parser.parse_args()
    print(run(args.output, args.sizes, args.repeats, args.seed, args.temp_root))


if __name__ == "__main__":
    main()
