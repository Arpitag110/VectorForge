"""Committed mapping, ownership and lifecycle integration tests."""

from struct import pack
from uuid import UUID

import numpy as np
import pytest

from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import CorruptStorageError, StorageError, ValidationError
from vectorforge.core.models import CollectionSchema
from vectorforge.memory.memory_mapper import MappingStats, MemoryMapper
from vectorforge.storage.vector_store import VectorStore

DATA = np.array([[1.25, -2], [3, 4], [-5, 6], [7, 8], [9, 10]], dtype="<f4")


@pytest.fixture
def options(tmp_path):
    schema = CollectionSchema(name="docs", dimensions=2, metric=DistanceMetric.COSINE,
                              collection_id=UUID("00112233-4455-6677-8899-aabbccddeeff"))
    return dict(config=EngineConfig(data_root=tmp_path, block_rows=2), schema=schema, generation=3)


@pytest.fixture
def mapper(options):
    with VectorStore(**options).create() as store:
        store.append_rows(DATA)
    return MemoryMapper(**options)


def test_empty(options, monkeypatch):
    with VectorStore(**options).create():
        pass
    monkeypatch.setattr(np, "memmap", lambda *a, **kw: pytest.fail("unexpected empty mapping"))
    with MemoryMapper(**options).open(committed_rows=0) as reader:
        assert reader.stats() == MappingStats((0, 2), 0, 0, 64)
        assert reader.read_range(0, 0).shape == reader.read_rows([]).shape == (0, 2)
        with pytest.raises(ValidationError):
            reader.read_row(0)


def test_single_and_release(options, tmp_path):
    path = tmp_path / "vectors.vf"
    with VectorStore(**options).create():
        pass
    with path.open("ab") as stream:
        stream.write(pack("<ff", 1.25, -2))
    with MemoryMapper(**options).open(committed_rows=1) as reader:
        assert reader.stats() == MappingStats((1, 2), 8, 72, 72)
        matrix = reader._matrix
        assert isinstance(matrix, np.memmap)
        assert matrix.mode == "r" and matrix.offset == 64 and matrix.dtype.str == "<f4"
        assert matrix.shape == (1, 2) and matrix.flags.c_contiguous
        with pytest.raises(ValueError):
            matrix[0, 0] = 0
        row = reader.read_row(0)
        assert not np.shares_memory(row, matrix)
        handle = matrix._mmap
        del matrix
    assert handle.closed and reader.closed
    path.rename(tmp_path / "released.vf")
    np.testing.assert_array_equal(row, DATA[0])


def test_copy_and_bounded_gather(mapper, options, monkeypatch):
    calls = []
    original = mapper._copy

    def capture(result, selection):
        calls.append(len(result))
        original(result, selection)

    monkeypatch.setattr(mapper, "_copy", capture)
    indices = np.array([4, 0, 4, 1, 2], dtype=np.uint64)
    with mapper.open(committed_rows=5), VectorStore(**options).open(committed_rows=5) as store:
        gathered = mapper.read_rows(indices)
        assert calls == [2, 2, 1]
        contiguous = mapper.read_range(1, 5)
        assert calls[-2:] == [2, 2]
        np.testing.assert_array_equal(gathered, store.read_rows(indices))
        for result in (contiguous, gathered, mapper.read_row(np.int64(2))):
            assert type(result) is np.ndarray and not result.flags.writeable
            assert not np.shares_memory(result, mapper._matrix)
            with pytest.raises(ValueError):
                result.flat[0] = 100
    np.testing.assert_array_equal(contiguous, DATA[1:])
    np.testing.assert_array_equal(gathered, DATA[indices])


def test_refresh_tail_and_shrink(mapper):
    with mapper.open(committed_rows=0):
        mapper.refresh(committed_rows=2)
        assert mapper.stats() == MappingStats((2, 2), 16, 80, 104)
        old = mapper.read_range(0, 2)
        handle = mapper._matrix._mmap
        with pytest.raises(ValidationError):
            mapper.read_row(2)
        mapper.refresh(committed_rows=5)
        assert handle.closed
        np.testing.assert_array_equal(mapper.read_row(4), DATA[4])
        mapper.refresh(committed_rows=1)
        with pytest.raises(ValidationError):
            mapper.read_rows([0, 1])
    np.testing.assert_array_equal(old, DATA[:2])


def test_growth_after_release(mapper, options):
    with mapper.open(committed_rows=5):
        previous = mapper.read_row(4)
    with VectorStore(**options).open(committed_rows=5, writable=True) as store:
        store.append([11, 12])
    with mapper.open(committed_rows=5):
        mapper.refresh(committed_rows=6)
        np.testing.assert_array_equal(mapper.read_row(5), [11, 12])
    np.testing.assert_array_equal(previous, DATA[4])


@pytest.mark.parametrize("bad", [-1, True, 2.0, 5, np.bool_(True), 2**64])
def test_bad_row(mapper, bad):
    with mapper.open(committed_rows=5):
        with pytest.raises(ValidationError):
            mapper.read_row(bad)
        with pytest.raises(ValidationError):
            mapper.read_rows([1, 0, bad])


@pytest.mark.parametrize("bounds", [(-1, 1), (1, 0), (0, 6), (6, 6), (True, 2), (0, 1.0)])
def test_bad_range(mapper, bounds):
    with mapper.open(committed_rows=5), pytest.raises(ValidationError):
        mapper.read_range(*bounds)


@pytest.mark.parametrize("rows", ["12", None, {1}, np.array([[1]]), np.array([1.0])])
def test_bad_gather(mapper, rows):
    with mapper.open(committed_rows=5), pytest.raises(ValidationError):
        mapper.read_rows(rows)


@pytest.mark.parametrize("offset", [0, 8, 10, 16, 20, 24, 32, 48])
def test_identity(mapper, tmp_path, offset):
    path = tmp_path / "vectors.vf"
    data = bytearray(path.read_bytes())
    data[offset] ^= 1
    path.write_bytes(data)
    with pytest.raises(StorageError):
        mapper.open(committed_rows=1)
    assert mapper.closed


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 0])
def test_bad_values(mapper, tmp_path, value):
    with (tmp_path / "vectors.vf").open("r+b") as stream:
        stream.seek(64)
        stream.write(pack("<ff", value, 0))
    with mapper.open(committed_rows=1), pytest.raises(CorruptStorageError):
        mapper.read_row(0)


def test_short_file_and_failed_refresh(mapper, tmp_path):
    path = tmp_path / "vectors.vf"
    with path.open("r+b") as stream:
        stream.truncate(103)
    with pytest.raises(CorruptStorageError):
        mapper.open(committed_rows=5)
    mapper.open(committed_rows=4)
    handle = mapper._matrix._mmap
    with pytest.raises(CorruptStorageError):
        mapper.refresh(committed_rows=5)
    assert mapper.closed and handle.closed
    with pytest.raises(StorageError):
        mapper.read_row(0)


def test_detect_size_change_before_access(mapper, monkeypatch):
    with mapper.open(committed_rows=5):
        monkeypatch.setattr(mapper._store._base, "physical_size", lambda: 64)
        with pytest.raises(CorruptStorageError):
            mapper.read_row(4)
        assert mapper.closed


def test_mapping_failure(mapper, monkeypatch, tmp_path):
    def fail(*args, **kwargs):
        raise OSError("simulated mapping failure")

    monkeypatch.setattr(np, "memmap", fail)
    with pytest.raises(StorageError) as exc:
        mapper.open(committed_rows=1)
    assert isinstance(exc.value.__cause__, OSError) and mapper.closed
    (tmp_path / "vectors.vf").unlink()


def test_lifecycle(mapper):
    with pytest.raises(StorageError):
        mapper.refresh(committed_rows=1)
    with pytest.raises(RuntimeError), mapper.open(committed_rows=1):
        with pytest.raises(StorageError):
            mapper.open(committed_rows=2)
        assert mapper.shape == (1, 2)
        raise RuntimeError("caller failed")
    mapper.close()
    assert mapper.closed
    with pytest.raises(StorageError):
        mapper.stats()
