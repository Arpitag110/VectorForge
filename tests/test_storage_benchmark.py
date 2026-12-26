"""Small real benchmarks with correctness checks, no speed thresholds."""

import csv
import json

import pytest

pytest.importorskip("psutil")
pytest.importorskip("matplotlib")
from benchmarks import storage, storage_memory, storage_report


def test_storage_measurements(tmp_path):
    out = tmp_path/"results"
    storage.run(out, sizes=[17], dimensions=[8], repeats=2)
    env = json.loads((out/"environment.json").read_text(encoding="utf8"))
    assert env["status"] == "complete"
    sizes = env["datasets"]["17x8"]["file_bytes"]
    assert sizes["directory.vf"] == 64 + 17*64
    assert sizes["vectors.vf"] == 64 + 17*32
    table = storage_report.summarize(out/"trials.csv", 2)
    for b in storage.BATCHES:
        record = table[17,8,"write_record",b]
        assert record["calls"] == (17 if b == 1 else 1)
        assert record["bytes"] == sum(sizes.values())-256
        assert table[17,8,"write_synced",b]["total_ns"] >= record["total_ns"]
    assert table[17,8,"write_record",1]["speedup"] == 1
    for b in storage.BLOCKS:
        for op in ("scan", "gather"):
            result = table[17,8,op,b]
            assert result["records"] == 17
            assert result["output"] == (32+16)*17
    assert table[17,8,"reopen_rss",0]["logical"] == 17*32
    with pytest.raises(ValueError):
        storage_report.summarize(out/"trials.csv", 3)
    with (out/"trials.csv").open(encoding="utf8") as stream:
        assert {row["trial"] for row in csv.DictReader(stream)} == {"0", "1"}
    assert not list(out.rglob("*.vf"))


def test_storage_memory_and_readback(tmp_path):
    data = storage.dataset(11, 5, 42)
    assert storage.dataset(11, 5, 42)[-1] == data[-1]
    storage.write(tmp_path, data, 4, lambda *a: None)
    assert storage_memory.probe(tmp_path, 11, 5, False)["reopened_rss"] > 0
    assert storage_memory.probe(tmp_path, 11, 5, True)["directory_traced_bytes"] > 0
    with (tmp_path/"vectors.vf").open("ab") as stream:
        stream.write(b"!")
    with pytest.raises(ValueError, match="verification"):
        storage.verify(tmp_path, data[-1])


@pytest.mark.parametrize("kwargs", [dict(repeats=1), dict(sizes=[0]), dict(dimensions=[-2])])
def test_invalid_experiment(tmp_path, kwargs):
    with pytest.raises(ValueError):
        storage.run(tmp_path/"bad", **kwargs)
