"""Correctness checks for the optional file I/O benchmark. No speed thresholds."""
import csv
import json
from pathlib import Path
from unittest.mock import patch

import pytest

pytest.importorskip("psutil")
pytest.importorskip("matplotlib")
from benchmarks import file_io as io


@pytest.mark.parametrize("job", io.cases(101))
def test_transfer_counts(tmp_path: Path, job: tuple[str, int, str, int]) -> None:
    path = tmp_path / "trial"
    data = bytes(range(101)) * 64
    op, batch, policy, interval = job
    row = io.measure(path, data, 64, list(range(100, -1, -1)), *job)
    assert row["transfer_calls"] == (101 if batch == 1 else 2)
    assert row["flush_calls"] == (2 if interval == 100 else int(bool(interval)))
    assert row["fsync_calls"] == (row["flush_calls"] if policy == "fsync" else 0)
    assert row["logical_calls"] == row["transfer_calls"] + row["flush_calls"]
    assert row["bytes"] == len(data)
    assert row["MB_s"] == pytest.approx(len(data) * 1000 / row["elapsed_ns"])
    assert row["records_s"] == pytest.approx(101e9 / row["elapsed_ns"])
    assert row["verified"] and not path.exists()


@pytest.mark.parametrize("op", ["read", "random_read", "write", "append"])
def test_detect_bad_readback(tmp_path: Path, op: str) -> None:
    with patch.object(io.BinaryFile, "read_exact", side_effect=lambda offset, size: bytes(size)):
        with pytest.raises(RuntimeError, match="content mismatch"):
            io.measure(tmp_path/"data", b"x"*6400, 64, list(range(100)), op, 1, "none", 0)


def test_cleanup_after_failure(tmp_path: Path) -> None:
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    keep = scratch / "keep"
    keep.write_bytes(b"existing")
    with patch.object(io.BinaryFile, "write_all", side_effect=RuntimeError("injected")):
        with pytest.raises(RuntimeError, match="injected"):
            io.run(tmp_path/"results", [100], 2, 42, scratch)
    assert list(scratch.iterdir()) == [keep] and keep.read_bytes() == b"existing"
    manifest = next(tmp_path.glob("results/*/run_manifest.json"))
    assert json.loads(manifest.read_text())["status"] == "incomplete"


def test_matrix() -> None:
    assert sum(len(io.cases(n)) for n in [1000, 10000, 100000]) == 52
    assert ("read", 4096, "none", 0) not in io.cases(1000)
    assert ("read", 4096, "none", 0) in io.cases(10000)


def test_smoke(tmp_path: Path) -> None:
    out = io.run(tmp_path/"results", [100], 2, 42, tmp_path)
    assert json.loads((out/"run_manifest.json").read_text())["status"] == "complete"
    with (out/"raw.csv").open() as f:
        raw = list(csv.DictReader(f))
    assert len(raw) == 2*3*len(io.cases(100))
    assert len(list(out.glob("*.png"))) == 5
    with (out/"summary.csv").open() as f:
        for row in csv.DictReader(f):
            if row["policy"] != "none":
                assert not row["speedup"]
            elif row["batch"] == "1":
                assert float(row["speedup"]) == 1
