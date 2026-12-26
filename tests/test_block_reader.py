"""Bounded, snapshot-consistent physical scans and candidate gathers."""

from contextlib import contextmanager
from uuid import UUID

import numpy as np
import pytest

from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import StorageError, ValidationError
from vectorforge.core.models import CollectionSchema, RecordLocation
from vectorforge.memory.block_reader import BlockReader
from vectorforge.memory.memory_mapper import MemoryMapper
from vectorforge.storage.record_directory import DirectoryLimits, RecordDirectory
from vectorforge.storage.vector_store import VectorStore

MAX_ID = 2**64 - 1


def identifier(row):
    return MAX_ID if row == 0 else row - 1


@contextmanager
def snapshot(root, n, *, size=3, active=None, tail=0, directory_rows=None,
             generation=1, collection=1):
    config = EngineConfig(data_root=root, block_rows=size)
    schema = CollectionSchema(name="docs", dimensions=2, metric=DistanceMetric.COSINE,
                              collection_id=UUID(int=1))
    opts = dict(config=config, schema=schema, generation=1)
    vectors = VectorStore(**opts)
    with vectors.create():
        for start in range(0, n + tail, 256):
            x = np.arange(start, min(start + 256, n + tail), dtype=np.float32)
            vectors.append_rows(np.column_stack((x, x + 1)))
    rows = range(n) if active is None else active
    directory = RecordDirectory(config=config, generation=generation, schema=CollectionSchema(
        name="docs", dimensions=2, metric=DistanceMetric.COSINE, collection_id=UUID(int=collection)))
    limits = DirectoryLimits(vector_rows=n if directory_rows is None else directory_rows,
                             payload_size=64, metadata_size=64)
    with directory.create():
        for start in range(0, len(rows), 256):
            directory.append_many((RecordLocation(vector_id=identifier(i), vector_row=i)
                                   for i in rows[start:start+256]), limits=limits)
    with MemoryMapper(**opts).open(committed_rows=n) as mapper, directory.open(
            entry_count=len(rows), limits=limits), vectors.open(committed_rows=n):
        yield mapper, directory, vectors


@pytest.mark.parametrize("n,size,counts", [
    (0, 3, []), (1, 3, [1]), (2, 3, [2]), (3, 3, [3]), (6, 3, [3, 3]),
    (7, 3, [3, 3, 1]), (3, 1, [1, 1, 1]), (8, 5, [5, 3])])
def test_scan(tmp_path, n, size, counts):
    with snapshot(tmp_path, n, size=size, active=range(n-1, -1, -1)) as (mapper, directory, store):
        blocks = list(BlockReader(mapper, directory).iter_blocks())
        assert [len(b.rows) for b in blocks] == counts
        assert [int(row) for b in blocks for row in b.rows] == list(range(n))
        for block in blocks:
            assert block.vector_ids.tolist() == [identifier(int(i)) for i in block.rows]
            assert block.vector_ids.dtype == np.uint64
            np.testing.assert_array_equal(block.vectors, store.read_rows(block.rows))


def test_ranges_and_inactive(tmp_path):
    with snapshot(tmp_path, 9, active=[8, 1, 5, 3, 0]) as (mapper, directory, store):
        reader = BlockReader(mapper, directory)
        assert [b.rows.tolist() for b in reader.iter_blocks()] == [[0, 1, 3], [5, 8]]
        assert [b.rows.tolist() for b in reader.iter_blocks(1, 8)] == [[1, 3, 5]]
        assert list(reader.iter_blocks(9, 9)) == []
        assert list(reader.iter_blocks(6, 8)) == []
        assert list(reader.iter_candidates([])) == []
        assert list(reader.iter_candidates([2, 4, 7])) == []
        blocks = list(reader.iter_candidates(np.array([5, 2, 0, 5, 3, 1], dtype=np.uint64)))
        assert [b.rows.tolist() for b in blocks] == [[5, 0, 5], [3, 1]]
        assert [b.vector_ids.tolist() for b in blocks] == [[4, MAX_ID, 4], [2, 0]]
        for b in blocks:
            np.testing.assert_array_equal(b.vectors, store.read_rows(b.rows))


@pytest.mark.parametrize("size", [0, -1, True, 1.5, "4"])
def test_invalid_config(size):
    with pytest.raises(ValidationError):
        EngineConfig(block_rows=size)


@pytest.mark.parametrize("bounds", [(-1, 1), (2, 1), (0, 4), (True, 2), (1, 2.5)])
def test_invalid_ranges(tmp_path, bounds):
    with snapshot(tmp_path, 3, tail=1) as (mapper, directory, _):
        with pytest.raises(ValidationError):
            list(BlockReader(mapper, directory).iter_blocks(*bounds))


@pytest.mark.parametrize("bad", [[True], [-1], [3], [1.0], [2**64], {1}, "0", None,
                                 np.array([[1]]), np.array([1.0]), np.ma.array([1])])
def test_invalid_candidates(tmp_path, bad):
    with snapshot(tmp_path, 3, tail=1) as (mapper, directory, _):
        with pytest.raises(ValidationError):
            list(BlockReader(mapper, directory).iter_candidates(bad))


def test_lazy_and_tail(tmp_path):
    with snapshot(tmp_path, 4, size=2, tail=2) as (mapper, directory, _):
        reader = BlockReader(mapper, directory)
        assert [b.rows.tolist() for b in reader.iter_blocks()] == [[0, 1], [2, 3]]
        seen = []

        def candidates():
            for i in (3, 1, 4):
                seen.append(i)
                yield i

        blocks = reader.iter_candidates(candidates())
        assert not seen
        assert next(blocks).rows.tolist() == [3, 1]
        assert seen == [3, 1]
        with pytest.raises(ValidationError):
            next(blocks)


@pytest.mark.parametrize("change", ["refresh", "directory", "close"])
def test_session_and_ownership(tmp_path, change):
    with snapshot(tmp_path, 6) as (mapper, directory, _):
        reader = BlockReader(mapper, directory)
        blocks = reader.iter_blocks()
        first = next(blocks)
        if change == "refresh":
            mapper.refresh(committed_rows=6)
        elif change == "directory":
            directory.close()
            directory.open(entry_count=6, limits=DirectoryLimits(
                vector_rows=6, payload_size=64, metadata_size=64))
        else:
            mapper.close()
        with pytest.raises(StorageError):
            next(blocks)
        with pytest.raises(StorageError):
            reader.iter_candidates([])
    for array in (first.rows, first.vector_ids, first.vectors):
        assert not array.flags.writeable
        with pytest.raises(ValueError):
            array.flat[0] = 0
    assert first.vectors.tolist() == [[0, 1], [1, 2], [2, 3]]
    assert first.vector_ids.tolist() == [MAX_ID, 0, 1]


@pytest.mark.parametrize("mismatch", [dict(collection=2), dict(generation=2), dict(directory_rows=4)])
def test_incompatible(tmp_path, mismatch):
    with snapshot(tmp_path, 3, **mismatch) as (mapper, directory, _):
        with pytest.raises(ValidationError):
            BlockReader(mapper, directory)


def test_default_and_bounded_reads(tmp_path, monkeypatch):
    size = EngineConfig().block_rows
    assert size == 4096
    n = size * 4 + 17
    with snapshot(tmp_path, n, size=size) as (mapper, directory, _):
        reader = BlockReader(mapper, directory)
        original_range, original_rows = mapper.read_range, mapper.read_rows

        def bounded_range(start, stop):
            assert 0 < stop - start <= size
            return original_range(start, stop)

        def bounded_rows(rows):
            assert 0 < len(rows) <= size
            return original_rows(rows)

        monkeypatch.setattr(mapper, "read_range", bounded_range)
        monkeypatch.setattr(mapper, "read_rows", bounded_rows)
        monkeypatch.setattr(directory, "active_rows", lambda: pytest.fail("full row copy"))
        for blocks, expected in [(reader.iter_blocks(), range(n)),
                                 (reader.iter_candidates(reversed(range(n))), range(n-1, -1, -1))]:
            count = 0
            for block in blocks:
                length = len(block.rows)
                assert length == min(size, n - count)
                assert block.rows.tolist() == list(expected[count:count+length])
                np.testing.assert_array_equal(block.vectors[:, 0], block.rows)
                count += length
            assert count == n
