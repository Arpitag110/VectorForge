"""Small deterministic oracles for the optional benchmark extra."""
import csv
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("psutil")
pytest.importorskip("matplotlib")
from benchmarks import vector_representation as b


@pytest.fixture
def config() -> b.BenchmarkConfig:
    return b.BenchmarkConfig(sizes=(10,), dimensions=3, warmups=1, repeats=2,
                             memory_trials=1, block_rows=4)


def test_inputs(config):
    data = b.reference(10, config)
    np.testing.assert_array_equal(data, b.reference(21, config)[:10])
    assert b.digest(data) != b.digest(b.reference(10, replace(config, seed=3)))
    order = b.permutation(10, config)
    np.testing.assert_array_equal(order, b.permutation(10, config))
    assert sorted(order) == list(range(10))


@pytest.mark.parametrize("kind", b.KINDS)
def test_allocation(kind):
    x = np.arange(12, dtype=np.float64).reshape(4, 3)
    a = b.create(x, kind)
    x.fill(-5)
    np.testing.assert_array_equal(a, np.arange(12).reshape(4, 3))
    if isinstance(a, list):
        expected = sys.getsizeof(a) + sum(sys.getsizeof(row) + sum(map(sys.getsizeof, row))
                                          for row in a)
        assert b.logical_bytes(a) == expected
    else:
        assert a.flags.owndata and a.flags.c_contiguous
        assert a.nbytes == (48 if kind == "numpy_float32" else 96)
        assert b.logical_bytes(a) == sys.getsizeof(a)


@pytest.mark.parametrize("kind", b.KINDS)
def test_rounding(kind):
    x = np.array([[0., 2**24+1.]])
    errors = b.precision(x, b.create(x, kind), kind, 1)
    assert errors["zero_reference_count"] == 1
    assert errors["mae"] == (0.5 if kind == "numpy_float32" else 0)
    zero = np.zeros((1, 2))
    assert b.precision(zero, b.create(zero, kind), kind, 1)["mean_relative_error"] is None


@pytest.mark.parametrize("kind", b.KINDS)
@pytest.mark.parametrize("mode", ["component", "native", "scalar"])
def test_scans(kind, mode):
    a = b.create(np.arange(6, dtype=float).reshape(3, 2), kind)
    order = [2, 0, 1]
    expected = 6 if mode == "component" else 15
    assert b.scan(a, mode, [0, 1, 2], None, 2) == expected
    assert b.scan(a, mode, order, np.array(order), 2) == expected


def test_statistics():
    result = b.stats([1, 2, 3])
    assert result["stddev"] == 1
    assert result["median"] == result["mean"] == 2
    assert result["p95"] == pytest.approx(2.9)


@pytest.mark.parametrize("changes", [dict(sizes=()), dict(sizes=(1, 1)), dict(repeats=0),
                                    dict(dimensions=0), dict(memory_trials=-1)])
def test_invalid(config, changes):
    with pytest.raises(ValueError):
        replace(config, **changes)


def test_failed_run(config, tmp_path: Path, monkeypatch):
    def fail(*args):
        raise RuntimeError("worker failure")

    monkeypatch.setattr(b, "launch", fail)
    with pytest.raises(RuntimeError, match="worker failure"):
        b.run(config, tmp_path)
    assert json.loads(next(tmp_path.glob("*/run_manifest.json")).read_text())["status"] == "incomplete"


def test_smoke(config, tmp_path: Path):
    out = b.run(config, tmp_path)
    assert json.loads((out/"run_manifest.json").read_text())["status"] == "complete"
    with (out/"timing_raw.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 3 * 7 * 2
    assert {r["trial"] for r in rows} == {"1", "2"}
    assert len(json.loads((out/"summary.json").read_text())) == 42
    plots = list((out/"plots").glob("*.png"))
    assert len(plots) == 8 and all(p.stat().st_size for p in plots)
