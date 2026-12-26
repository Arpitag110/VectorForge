"""Aggregate trial medians and plot the P03-T09 experiment without rerunning it."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import median

from benchmarks.storage import BATCHES, BLOCKS, require


def summarize(path: Path, repeats: int) -> dict:
    """Median across trial-level observations, with equivalent baselines only."""
    groups = defaultdict(list)
    with path.open(encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            groups[int(row["n"]), int(row["dims"]), row["operation"], int(row["batch"])].append(row)
    summary = {}
    for key, rows in groups.items():
        require(sorted(int(r["trial"]) for r in rows) == list(range(repeats)))
        summary[key] = {field: median(float(r[field]) for r in rows)
                        for field in list(rows[0])[5:] if rows[0][field] != ""}
    for (n, d, op, b), values in summary.items():
        baseline = None
        if op.startswith("write_"):
            baseline = op, 1
        elif op in ("scan", "gather"):
            baseline = op, 256
        elif op in ("map_seq", "map_random"):
            baseline = op.replace("map_", "vector_"), 1
        elif op == "map_range":
            baseline = "binary_range", 4096
        if baseline:
            values["speedup"] = summary[n, d, *baseline]["total_ns"]/values["total_ns"]
    return summary


def report(out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    meta = json.loads((out/"environment.json").read_text(encoding="utf8"))
    require(meta["status"] == "complete")
    sizes, dims = sorted(meta["sizes"]), sorted(meta["dimensions"])
    table = summarize(out/"trials.csv", meta["repeats"])
    fields = list(dict.fromkeys(k for values in table.values() for k in values))
    with (out/"summary.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["n", "dims", "operation", "batch"]+fields)
        writer.writeheader()
        for (n, d, op, b), values in sorted(table.items()):
            writer.writerow(dict(n=n, dims=d, operation=op, batch=b, **values))

    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.prop_cycle": plt.cycler(color=["#006e7a", "#e17435", "#5941aa",
                                                             "#326f2a", "#b73868"])})
    for plot in ("storage", "blocks"):
        fig, axes = plt.subplots(2, len(dims), figsize=(6*len(dims), 8), squeeze=False)
        largest = sizes[-1]
        for col, d in enumerate(dims):
            top, bottom = axes[:, col]
            if plot == "storage":
                for b in BATCHES:
                    top.plot([str(n) for n in sizes],
                             [table[n,d,"write_synced",b]["records_s"] for n in sizes],
                             "o-", label=f"Batch {b:,}")
                top.set_yscale("log")
                top.set_title(f"{d}D   |   Four-file writes with final sync")
                top.set_ylabel("Records/s · log scale")
                top.set_xlabel("Records")
                names = ("vector_seq", "map_seq", "vector_random", "map_random")
                values = [table[largest,d,name,1]["median_ns"]/1000 for name in names]
                bottom.bar(["File\nseq.", "Map\nseq.", "File\nrandom", "Map\nrandom"], values,
                           color=["#006e7a","#e17435"]*2)
                bottom.set_title(f"{largest:,} rows   |   Cached individual vector reads")
                bottom.set_ylabel("Median latency (µs)")
            else:
                for op in ("scan", "gather"):
                    for axis, metric, unit in ((top, "records_s", 1000), (bottom, "traced", 1e6)):
                        axis.plot([f"{b:,}" for b in BLOCKS],
                                  [table[largest,d,op,b][metric]/unit for b in BLOCKS],
                                  "o-", label=op.capitalize())
                top.set_title(f"{d}D   |   {largest:,} rows")
                top.set_ylabel("Thousand vectors/s")
                bottom.set_ylabel("First block · peak traced MB")
                bottom.set_ylim(bottom=0)
                bottom.set_xlabel("Configured rows per block")
                bottom.legend(frameon=False)
            top.legend(frameon=False)
            for axis in (top, bottom):
                axis.grid(axis="y", alpha=.2)
                axis.set_axisbelow(True)
        fig.suptitle("VectorForge   /   " + ("Storage throughput and read latency"
                     if plot == "storage" else "Block throughput and temporary memory"),
                     fontsize=16, fontweight="bold")
        fig.tight_layout(pad=2)
        fig.savefig(out/f"{plot}.png", dpi=150)
        plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    report(parser.parse_args().output)
