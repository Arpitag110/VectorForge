"""Reproducible representation experiment. Run as python -m benchmarks.vector_representation."""
import argparse
import csv
import gc
import hashlib
import json
import math
import os
import platform
import random
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np
import psutil

KINDS = ("python_list", "numpy_float64", "numpy_float32")
THREADS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")
Row = dict[str, Any]


@dataclass(frozen=True)
class BenchmarkConfig:
    sizes: tuple[int, ...] = (1000, 10000, 100000)
    dimensions: int = 128
    seed: int = 42
    access_seed: int = 12345
    schedule_seed: int = 2026
    warmups: int = 2
    repeats: int = 10
    memory_trials: int = 5
    block_rows: int = 4096
    rss_interval_ms: int = 5

    def __post_init__(self) -> None:
        if not self.sizes or len(set(self.sizes)) != len(self.sizes):
            raise ValueError("Provide unique dataset sizes")
        if min(*self.sizes, self.dimensions, self.repeats, self.memory_trials,
               self.block_rows, self.rss_interval_ms) < 1 or min(
                   self.warmups, self.seed, self.access_seed, self.schedule_seed) < 0:
            raise ValueError("Invalid benchmark parameters")


def reference(n: int, c: BenchmarkConfig) -> np.ndarray:
    """Use one reproducible stream across dataset prefixes."""
    return np.random.Generator(np.random.PCG64(c.seed)).standard_normal((n, c.dimensions))


def permutation(n: int, c: BenchmarkConfig) -> np.ndarray:
    return np.random.Generator(np.random.PCG64(c.access_seed)).permutation(n).astype("<i8")


def digest(a: np.ndarray) -> str:
    return hashlib.sha256(memoryview(a).cast("B")).hexdigest()


def create(x: np.ndarray, kind: str) -> Any:
    if kind == KINDS[0]:
        return x.tolist()
    return x.astype({KINDS[1]: np.float64, KINDS[2]: np.float32}[kind], order="C", copy=True)


def logical_bytes(a: Any) -> int:
    """Controlled tolist output has distinct boxed floats and independent rows."""
    if isinstance(a, list):
        return (sys.getsizeof(a) + sum(map(sys.getsizeof, a))
                + len(a) * len(a[0]) * sys.getsizeof(0.0))
    if not a.flags.owndata or not a.flags.c_contiguous:
        raise ValueError("Expected owned C array")
    return sys.getsizeof(a)


def precision(x: np.ndarray, a: Any, kind: str, block: int) -> Row:
    """Compute reconstruction errors in Float64, retaining relative errors for p95."""
    absolute = squared = energy = maximum = 0.0
    changed = count = 0
    ratios = np.empty(x.size)
    for start in range(0, len(x), block):
        source = x[start:start + block]
        part = np.asarray(a[start:start + block])
        expected = source.astype(np.float32) if kind == KINDS[2] else source
        if part.dtype != expected.dtype or not np.array_equal(part, expected):
            raise ValueError("Unexpected representation")
        err = np.abs(part.astype(np.float64) - source)
        absolute += float(err.sum())
        squared += float((err * err).sum())
        energy += float((source * source).sum())
        maximum = max(maximum, float(err.max()))
        changed += int(np.count_nonzero(err))
        mask = source != 0
        relative = err[mask] / np.abs(source[mask])
        ratios[count:count + relative.size] = relative
        count += relative.size
    r = ratios[:count]
    return dict(components=x.size, mae=absolute/x.size, rmse=math.sqrt(squared/x.size),
                max_absolute_error=maximum, changed_components=changed,
                changed_percent=100*changed/x.size, zero_reference_count=x.size-count,
                relative_reconstruction_error=math.sqrt(squared/energy) if energy else None,
                mean_relative_error=float(r.mean()) if count else None,
                max_relative_error=float(r.max()) if count else None,
                p95_relative_error=float(np.percentile(r, 95)) if count else None)


def scan(a: Any, mode: str, order: list[int], indices: np.ndarray | None, block: int) -> float:
    """Use identical Python indices for matched workloads and bounded native gathers."""
    if mode == "component":
        return sum(float(a[i][0]) for i in order)
    if mode == "scalar":
        return sum(float(v) for i in order for v in a[i])
    if indices is None:
        return sum(map(sum, a)) if isinstance(a, list) else float(a.sum(dtype=np.float64))
    total = 0.0
    for start in range(0, len(order), block):
        if isinstance(a, list):
            total += sum(map(sum, [a[i] for i in order[start:start + block]]))
        else:
            total += float(a[indices[start:start + block]].sum(dtype=np.float64))
    return total


def timings(x: np.ndarray, kind: str, idx: np.ndarray, c: BenchmarkConfig) -> tuple[list, Row]:
    """Exclude creation teardown, checksum verification and scheduling from timed regions."""
    n = len(x)
    rows = []
    sequential, shuffled = list(range(n)), idx.tolist()
    active = gc.isenabled()
    gc.collect()
    gc.disable()
    try:
        for trial in range(1-c.warmups, c.repeats+1):
            start = time.perf_counter_ns()
            a = create(x, kind)
            elapsed = time.perf_counter_ns() - start
            if trial > 0:
                rows.append(dict(operation="creation", trial=trial, passes=1,
                                 elapsed_ns=elapsed, checksum=None))
            if trial < c.repeats:
                del a
        if isinstance(a, np.ndarray) and (np.shares_memory(a, x) or not a.flags.owndata):
            raise ValueError("Shared buffer")
        canonical = x.astype(np.float32) if kind == KINDS[2] else x
        sums = [float(canonical.sum(dtype=np.float64)), float(canonical[:, 0].sum(dtype=np.float64))]
        del canonical
        jobs = [(mode, rand) for mode in ("scalar", "component", "native") for rand in (False, True)]
        rng = random.Random(c.schedule_seed + n)
        for trial in range(1-c.warmups, c.repeats+1):
            rng.shuffle(jobs)
            for mode, rand in jobs:
                order, indices = (shuffled, idx) if rand else (sequential, None)
                passes = max(1, 10000 // n) if mode != "scalar" else 1
                start = time.perf_counter_ns()
                for _ in range(passes):
                    checksum = scan(a, mode, order, indices, c.block_rows)
                elapsed = time.perf_counter_ns() - start
                if not math.isclose(checksum, sums[mode == "component"], rel_tol=1e-10, abs_tol=1e-8):
                    raise ValueError("Scan checksum mismatch")
                if trial > 0:
                    op = ("random_" if rand else "sequential_") + mode
                    rows.append(dict(operation=op, trial=trial, passes=passes,
                                     elapsed_ns=elapsed, checksum=checksum))
    finally:
        if active:
            gc.enable()
    for row in rows:
        ns = row["elapsed_ns"] / (n * row["passes"])
        width = 1 if row["operation"].endswith("component") else c.dimensions
        row.update(ns_per_vector=ns, ns_per_component=ns/width, vectors_per_second=1e9/ns,
                   logical_mib_per_second=1e9/ns*width*(4 if kind == KINDS[2] else 8)/2**20)
    return rows, precision(x, a, kind, c.block_rows)

def worker() -> None:
    """Separate memory trials from timings. Keep the reference live throughout."""
    cfg, n, kind, trial = json.loads(input())
    c = BenchmarkConfig(**cfg)
    x, idx = reference(n, c), permutation(n, c)
    result = dict(data=digest(x), order=digest(idx))
    if trial:
        proc = psutil.Process()

        def readings() -> list[int]:
            values = []
            for _ in range(5):
                values.append(proc.memory_info().rss)
                time.sleep(c.rss_interval_ms/1000)
            return values

        gc.collect()
        before = readings()
        print("ready", flush=True)
        input()
        a = create(x, kind)
        after = readings()
        print("done", flush=True)
        raw = x.size * (4 if kind == KINDS[2] else 8)
        logical = logical_bytes(a)
        if isinstance(a, list):
            if type(a[0][0]) is not float or (n > 1 and a[0][0] is a[1][0]):
                raise ValueError("Unexpected boxing")
        elif a.nbytes != raw:
            raise ValueError("Wrong numerical allocation")
        result.update(trial=trial, raw_numeric_bytes=raw, logical_bytes=logical,
                      overhead_bytes=logical-raw, logical_bytes_per_vector=logical/n,
                      baseline_rss_bytes=sorted(before)[2], post_rss_bytes=sorted(after)[2],
                      baseline_samples=before, post_samples=after)
    else:
        result["times"], result["errors"] = timings(x, kind, idx, c)
    print(json.dumps(result, allow_nan=False))


def launch(c: BenchmarkConfig, n: int, kind: str, trial: int) -> Row:
    """Poll the child working set from the parent between explicit barriers."""
    env = dict(os.environ, **dict.fromkeys(THREADS, "1"))
    with subprocess.Popen([sys.executable, "-B", __file__, "--worker"], env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
        stream, sink = child.stdout, child.stdin
        sink.write(json.dumps([asdict(c), n, kind, trial]) + "\n")
        sink.flush()
        samples = []
        if trial:
            if stream.readline().strip() != "ready":
                raise RuntimeError("Worker initialization failed")
            process = psutil.Process(child.pid)
            stop = threading.Event()

            def poll() -> None:
                while not stop.wait(c.rss_interval_ms/1000):
                    try:
                        samples.append(process.memory_info().rss)
                    except psutil.NoSuchProcess:
                        return

            monitor = threading.Thread(target=poll)
            monitor.start()
            try:
                sink.write("go\n")
                sink.flush()
                if stream.readline().strip() != "done":
                    raise RuntimeError("Memory trial failed")
            finally:
                stop.set()
                monitor.join()
        output = stream.read()
        if child.wait():
            raise RuntimeError("Measurement failed")
        result = json.loads(output)
    if trial:
        baseline = result["baseline_rss_bytes"]
        peak = max(samples + result["post_samples"])
        result.update(rss_delta_bytes=result["post_rss_bytes"]-baseline,
                      peak_rss_bytes=peak, peak_delta_bytes=peak-baseline, rss_samples=len(samples))
    return result


def stats(values: list[float]) -> Row:
    """Summarize measured trials only."""
    a = np.asarray(values, dtype=float)
    mean = float(a.mean())
    sd = float(a.std(ddof=1)) if len(a) > 1 else None
    return dict(sample_count=len(a), mean=mean, median=float(np.median(a)), stddev=sd,
                minimum=float(a.min()), maximum=float(a.max()), p95=float(np.percentile(a, 95)),
                cv_percent=100*sd/abs(mean) if mean and sd is not None else None)


def save(path: Path, data: Any) -> None:
    if path.suffix == ".json":
        path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")
    elif data:
        with path.open("w", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)


def summarize(tables: dict[str, list], c: BenchmarkConfig) -> list:
    groups = {}
    for table, entries in tables.items():
        for r in entries:
            n, k = r["n_vectors"], r["representation"]
            if table == "timing_raw":
                metrics = {r["operation"]: r["elapsed_ns"]/r["passes"]/1e6}
            elif table == "memory_raw":
                metrics = {m: r[m] for m in ("raw_numeric_bytes", "logical_bytes",
                                              "rss_delta_bytes", "peak_delta_bytes")}
            else:
                metrics = {m: r[m] for m in ("mae", "rmse", "max_absolute_error")}
            for metric, value in metrics.items():
                groups.setdefault((n, k, metric), []).append(value)
    rows = []
    for (n, k, m), values in groups.items():
        unit = "bytes" if m.endswith("_bytes") else "absolute" if m in (
            "mae", "rmse", "max_absolute_error") else "ms"
        expected = {"bytes": c.memory_trials, "absolute": 1, "ms": c.repeats}[unit]
        if len(values) != expected:
            raise ValueError("Incomplete trials")
        rows.append(dict(n_vectors=n, representation=k, metric=m, unit=unit, **stats(values)))
    if len(rows) != 14*len(c.sizes)*len(KINDS):
        raise ValueError("Incomplete matrix")
    return rows


def cpu_name() -> str:
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return platform.processor()


def run(c: BenchmarkConfig, root: Path) -> Path:
    """Write auditable partial results even if a worker exits early."""
    now = datetime.now(UTC)
    out = root / now.strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True)
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], text=True).strip()

    manifest = dict(run_id=out.name, started_at_utc=now.isoformat(), status="running",
                    configuration=asdict(c), command=sys.argv[1:], git_commit=git("rev-parse", "HEAD"),
                    git_dirty=bool(git("status", "--porcelain")), script_sha256=hashlib.sha256(
                        Path(__file__).read_bytes()).hexdigest(), platform=platform.platform(),
                    cpu=cpu_name(), architecture=platform.machine(),
                    physical_cores=psutil.cpu_count(False), logical_cpus=psutil.cpu_count(),
                    total_ram_bytes=psutil.virtual_memory().total, available_ram_bytes=psutil.virtual_memory().available,
                    versions=dict(python=platform.python_version(), numpy=np.__version__,
                                  psutil=psutil.__version__, matplotlib=version("matplotlib")),
                    worker_threads=dict.fromkeys(THREADS, 1), timer=vars(time.get_clock_info("perf_counter")),
                    cache="warm in-memory scans", rss="median of five readings, parent sampled peak",
                    fingerprints={})
    tables = dict(memory_raw=[], timing_raw=[], precision=[])
    save(out/"run_manifest.json", manifest)
    rng = random.Random(c.schedule_seed)
    try:
        for n in c.sizes:
            for trial in range(c.memory_trials+1):
                for kind in rng.sample(KINDS, len(KINDS)):
                    print(n, kind, "memory" if trial else "timings", trial, flush=True)
                    result = launch(c, n, kind, trial)
                    hashes = {m: result.pop(m) for m in ("data", "order")}
                    if manifest["fingerprints"].setdefault(str(n), hashes) != hashes:
                        raise ValueError("Dataset mismatch")
                    base = dict(run_id=out.name, n_vectors=n, dimensions=c.dimensions, representation=kind)
                    if trial:
                        tables["memory_raw"].append(dict(base, **result))
                    else:
                        tables["timing_raw"].extend(dict(base, **r) for r in result["times"])
                        tables["precision"].append(dict(base, **result["errors"]))
        summary = summarize(tables, c)
        save(out/"summary.csv", summary)
        save(out/"summary.json", summary)
        plots(out)
        manifest["status"] = "complete"
    finally:
        if manifest["status"] != "complete":
            manifest["status"] = "incomplete"
        manifest["completed_at_utc"] = datetime.now(UTC).isoformat()
        save(out/"run_manifest.json", manifest)
        for name, rows in tables.items():
            save(out/(name+".csv"), rows)
    return out


def plots(out: Path) -> None:
    """Render median comparisons from saved measurements, with min-max whiskers."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = json.loads((out/"summary.json").read_text())
    data = {(r["n_vectors"], r["representation"], r["metric"]): r for r in rows}
    sizes = sorted({r["n_vectors"] for r in rows})
    directory = out/"plots"
    directory.mkdir(exist_ok=True)
    scans = ["component", "scalar", "native"]
    charts = dict(raw_storage=["raw_numeric_bytes"], logical_memory=["logical_bytes"],
                  resident_memory=["rss_delta_bytes", "peak_delta_bytes"], creation_time=["creation"],
                  sequential_access=["sequential_"+s for s in scans],
                  random_access=["random_"+s for s in scans], access_penalty=["ratio_"+s for s in scans],
                  precision_error=["mae", "rmse", "max_absolute_error"])
    for name, metrics in charts.items():
        fig, panels = plt.subplots(1, len(metrics), figsize=(max(7, 4*len(metrics)), 4.6), squeeze=False)
        for ax, metric in zip(panels[0], metrics):
            ratio = metric.startswith("ratio")
            unit = "Random / sequential" if ratio else "MiB" if metric.endswith("bytes") else (
                "Absolute error" if name == "precision_error" else "ms per dataset")
            for i, kind in enumerate(KINDS):
                centers, lo, hi = [], [], []
                for n in sizes:
                    if ratio:
                        v = data[n, kind, metric.replace("ratio", "random")]["median"]
                        v /= data[n, kind, metric.replace("ratio", "sequential")]["median"]
                        low = high = v
                    else:
                        r = data[n, kind, metric]
                        low, v, high = [r[key]/(2**20 if unit == "MiB" else 1)
                                        for key in ("minimum", "median", "maximum")]
                    centers.append(v)
                    lo.append(v-low)
                    hi.append(high-v)
                bars = ax.bar(np.arange(len(sizes))+(i-1)*.26, centers, .25,
                              color=["#dc821d", "#3372b4", "#128464"][i],
                              label=["Python list", "NumPy Float64", "NumPy Float32"][i],
                              yerr=None if ratio else [lo, hi], capsize=2)
                if name == "precision_error":
                    ax.bar_label(bars, labels=["0" if v == 0 else "" for v in centers])
            if ratio:
                ax.axhline(1, linestyle="--", color="gray")
            ax.set_xticks(range(len(sizes)), [f"{n:,}" for n in sizes])
            ax.set(xlabel="Vectors", ylabel=unit, title=metric.replace("_", " ").capitalize())
            ax.set_axisbelow(True)
            ax.grid(axis="y", alpha=.2)
        fig.legend(*panels[0, 0].get_legend_handles_labels(), loc="lower center", ncol=3)
        fig.suptitle(name.replace("_", " ").title() + (" • ratio of medians" if ratio else
                     " • median and range" if name != "precision_error" else " • Float64 reference"))
        fig.tight_layout(rect=(0, .09, 1, .96))
        fig.savefig(directory/(name+".png"), dpi=160)
        plt.close(fig)
    lines = ["# Median measurements", "", "Times cover one dataset pass. See summary.csv for ranges.",
             "", "| N | Representation | Metric | Median | Unit |", "|---:|---|---|---:|---|"]
    for r in rows:
        lines.append("| {n_vectors} | {representation} | {metric} | {median:.8g} | {unit} |".format(**r))
    (out/"report.md").write_text("\n".join(lines)+"\n", encoding="utf8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for key, value in asdict(BenchmarkConfig()).items():
        parser.add_argument("--"+key.replace("_", "-"), type=int, default=value,
                            nargs="+" if key == "sizes" else None)
    parser.add_argument("--output-dir", type=Path, default=Path("benchmarks/results/vector_representation"))
    parser.add_argument("--plot-only", type=Path)
    args = vars(parser.parse_args())
    root, existing = args.pop("output_dir"), args.pop("plot_only")
    if existing:
        plots(existing)
    else:
        print(run(BenchmarkConfig(**args), root))


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        worker()
    else:
        main()
