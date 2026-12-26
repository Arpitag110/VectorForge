"""Real four-file snapshots with test-owned visibility. No commit protocol."""

from contextlib import ExitStack, contextmanager
from dataclasses import replace
from struct import pack, pack_into
from uuid import UUID

import numpy as np
import pytest

from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import (
    CorruptStorageError, DuplicateIDError, StorageError, ValidationError,
)
from vectorforge.core.models import CollectionSchema, RecordLocation
from vectorforge.core.validator import validate_batch
from vectorforge.memory.block_reader import BlockReader
from vectorforge.memory.memory_mapper import MemoryMapper
from vectorforge.storage.metadata_store import MetadataStore
from vectorforge.storage.payload_store import PayloadStore
from vectorforge.storage.record_codec import RecordFlags
from vectorforge.storage.record_directory import DirectoryLimits, RecordDirectory
from vectorforge.storage.vector_store import VectorStore

FILES = ("vectors.vf", "payloads.vf", "metadata.vf", "directory.vf")
# Handwritten compact JSON expectations independent of the production encoder.
CHUNKS = [
    (2**64 - 1, "Section 1\nThe river flows north.", {"page": 2}, b'{"page":2}'),
    (0, None, None, b""),
    (903, "", {}, b"{}"),
    (6, "नदी का स्रोत हिमालय है। 🌊", None, b""),
    (78, None, {"tags": [True, None, "水"]}, '{"tags":[true,null,"水"]}'.encode()),
    (19, "水は海へ流れる。\r\né e\u0301", {"source": "résumé"}, '{"source":"résumé"}'.encode()),
]


def options(root, dims=3, identity=1, generation=7, block=2):
    schema = CollectionSchema(name="rivers", collection_id=UUID(int=identity),
                              dimensions=dims, metric=DistanceMetric.COSINE)
    return dict(config=EngineConfig(data_root=root, block_rows=block), schema=schema,
                generation=generation)


def inputs(dims, shift=0):
    return [dict(vector_id=key, embedding=np.arange(dims, dtype=np.float64) + i + 0.1 + shift,
                 payload=text, metadata=obj)
            for i, (key, text, obj, _) in enumerate(CHUNKS)]


def limits(n):
    return DirectoryLimits(
        vector_rows=n,
        payload_size=64 + sum(len((text or "").encode()) for _, text, _, _ in CHUNKS[:n]),
        metadata_size=64 + sum(len(raw) for _, _, _, raw in CHUNKS[:n]),
    )


def stores(opts):
    return tuple(cls(**opts) for cls in (VectorStore, PayloadStore, MetadataStore, RecordDirectory))


@contextmanager
def snapshot(opts, n):
    bound = limits(n)
    vectors, payloads, metadata, directory = stores(opts)
    mapper = MemoryMapper(**opts)
    with ExitStack() as stack:
        stack.enter_context(vectors.open(committed_rows=n))
        stack.enter_context(payloads.open(committed_size=bound.payload_size))
        stack.enter_context(metadata.open(committed_size=bound.metadata_size))
        stack.enter_context(directory.open(entry_count=n, active_count=n, limits=bound))
        stack.enter_context(mapper.open(committed_rows=n))
        yield vectors, payloads, metadata, directory, mapper


def stage(opts, raw):
    records = validate_batch(raw, config=opts["config"], schema=opts["schema"])
    with ExitStack() as stack:
        v, p, m, d = [stack.enter_context(s.create()) for s in stores(opts)]
        if records:
            first = records[0]
            row = v.append(first.embedding)
            po, pl = p.append(first.payload)
            mo, ml = m.append(first.metadata)
            d.append(RecordLocation(vector_id=first.vector_id, vector_row=row,
                                    payload_offset=po, payload_length=pl,
                                    metadata_offset=mo, metadata_length=ml,
                                    flags=RecordFlags.HAS_PAYLOAD | RecordFlags.HAS_METADATA),
                     limits=limits(1))
        if len(records) > 1:
            rest = records[1:]
            start = v.append_rows([r.embedding for r in rest])
            texts = p.append_many(r.payload for r in rest)
            objects = m.append_many(r.metadata for r in rest)
            entries = []
            for i, (r, (po, pl), (mo, ml)) in enumerate(zip(rest, texts, objects, strict=True)):
                flags = RecordFlags.NONE
                if r.payload is not None:
                    flags |= RecordFlags.HAS_PAYLOAD
                if r.metadata is not None:
                    flags |= RecordFlags.HAS_METADATA
                entries.append(RecordLocation(vector_id=r.vector_id, vector_row=start+i,
                                              payload_offset=po, payload_length=pl,
                                              metadata_offset=mo, metadata_length=ml, flags=flags))
            d.append_many(entries, limits=limits(len(records)))
        for store in (v, p, m, d):
            store.flush_and_sync()
        assert v.committed_rows == d.entry_count == d.active_count == 0
        assert p.committed_size == m.committed_size == 64
        assert all(d.lookup(r.vector_id) is None for r in records)


def check_bytes(opts, raw):
    dims = opts["schema"].dimensions
    bodies = [bytearray() for _ in FILES]
    for i, item in enumerate(raw):
        key, text, obj, encoded = CHUNKS[i]
        chunk = (text or "").encode()
        bodies[0].extend(pack(f"<{dims}f", *item["embedding"]))
        bodies[3].extend(pack("<6QI12x", key, i, 0 if text is None else 64 + len(bodies[1]),
                              len(chunk), 0 if obj is None else 64 + len(bodies[2]), len(encoded),
                              (0 if text is None else 2) | (0 if obj is None else 4)))
        bodies[1].extend(chunk)
        bodies[2].extend(encoded)
    for i, name in enumerate(FILES):
        header = pack("<8sHHIIIQ16s16x", b"VFORGE", 1, i+1, 64, dims if i == 0 else 0,
                      (4, 1, 1, 64)[i], opts["generation"], opts["schema"].collection_id.bytes)
        assert (opts["config"].data_root / name).read_bytes() == header + bodies[i]


def check_records(handles, raw):
    v, p, m, d, mapper = handles
    assert d.active_count == mapper.committed_rows == len(raw)
    for row in reversed(range(len(raw))):
        item = raw[row]
        loc = d.lookup(item["vector_id"])
        assert loc.vector_row == row and d.resolve_row(row) == item["vector_id"]
        expected = item["embedding"].astype("<f4")
        np.testing.assert_array_equal(v.read_row(loc.vector_row), expected)
        np.testing.assert_array_equal(mapper.read_row(loc.vector_row), expected)
        assert p.read(loc.payload_offset, loc.payload_length) == item["payload"]
        assert m.read(loc.metadata_offset, loc.metadata_length) == item["metadata"]
    reader = BlockReader(mapper, d)
    rows = list(range(len(raw)))
    candidates = [len(raw)-1, 0, len(raw)//2, 0] if raw else []
    for blocks, order in ((reader.iter_blocks(), rows), (reader.iter_candidates(candidates), candidates)):
        seen = []
        for block in blocks:
            assert 0 < len(block.rows) <= mapper.block_rows
            for index, key, vector in zip(block.rows, block.vector_ids, block.vectors, strict=True):
                seen.append(int(index))
                assert int(key) == raw[index]["vector_id"]
                np.testing.assert_array_equal(vector, raw[index]["embedding"].astype("<f4"))
        assert seen == order


@pytest.mark.parametrize("n,dims", [(0, 1), (1, 1), (2, 3), (5, 128), (6, 384)])
def test_complete_snapshot(tmp_path, n, dims):
    opts = options(tmp_path, dims)
    raw = inputs(dims)[:n]
    stage(opts, raw)
    check_bytes(opts, raw)
    for _ in range(2):
        with snapshot(opts, n) as handles:
            check_records(handles, raw)
        assert all(s.closed for s in handles)
    for name in FILES:
        (tmp_path / name).rename(tmp_path / (name + ".released"))


def test_invisible_suffix_and_refresh(tmp_path):
    opts = options(tmp_path)
    raw = inputs(3)
    stage(opts, raw)
    with snapshot(opts, 3) as handles:
        v, p, m, d, mapper = handles
        check_records(handles, raw[:3])
        assert d.lookup(6) is None and d.resolve_row(3) is None
        reader = BlockReader(mapper, d)
        for operation in (lambda: v.read_row(3), lambda: mapper.read_row(3),
                          lambda: p.read(p.committed_size, 1), lambda: m.read(m.committed_size, 2),
                          lambda: list(reader.iter_candidates([3]))):
            with pytest.raises(ValidationError):
                operation()
        mapper.refresh(committed_rows=6)
        with pytest.raises(StorageError):
            list(reader.iter_blocks())
        with pytest.raises(ValidationError):
            BlockReader(mapper, d)
    with snapshot(opts, 6) as handles:
        check_records(handles, raw)


def test_duplicate_rejection(tmp_path):
    opts = options(tmp_path)
    raw = inputs(3)
    with pytest.raises(DuplicateIDError):
        stage(opts, raw + raw[:1])
    assert not list(tmp_path.iterdir())
    stage(opts, raw)
    with snapshot(opts, 6) as (_, _, _, directory, _):
        with pytest.raises(DuplicateIDError):
            validate_batch(raw[:1], config=opts["config"], schema=opts["schema"],
                           existing_ids=lambda key: directory.lookup(key) is not None)
    with RecordDirectory(**opts).open(entry_count=6, limits=limits(6), writable=True) as d:
        with pytest.raises(DuplicateIDError):
            d.append(RecordLocation(vector_id=0, vector_row=6),
                     limits=replace(limits(6), vector_rows=7))
    check_bytes(opts, raw)


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("fault", ["uuid", "generation", "short"])
def test_incompatible_or_short_file(tmp_path, name, fault):
    opts = options(tmp_path)
    stage(opts, inputs(3))
    path = tmp_path / name
    bad = bytearray(path.read_bytes())
    if fault == "short":
        bad.pop()
    else:
        bad[32 if fault == "uuid" else 24] ^= 1
    path.write_bytes(bad)
    with pytest.raises(CorruptStorageError), snapshot(opts, 6):
        pytest.fail("Invalid snapshot was accepted")
    assert path.read_bytes() == bad
    for file in FILES:
        (tmp_path / file).unlink()


@pytest.mark.parametrize("field", [8, 16, 24, 32, 40])
def test_directory_outside_committed_files(tmp_path, field):
    opts = options(tmp_path)
    stage(opts, inputs(3))
    path = tmp_path / "directory.vf"
    data = bytearray(path.read_bytes())
    pack_into("<Q", data, 64 + field, 6 if field == 8 else 1000)
    path.write_bytes(data)
    with pytest.raises(CorruptStorageError), snapshot(opts, 6):
        pytest.fail("Invalid reference was accepted")


def test_collection_isolation(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    left, right = options(a), options(b, identity=2)
    stage(left, inputs(3))
    stage(right, inputs(3, shift=100))
    with snapshot(left, 6) as one, snapshot(right, 6) as two:
        check_records(one, inputs(3))
        check_records(two, inputs(3, shift=100))
        with pytest.raises(ValidationError):
            BlockReader(one[4], two[3])


def test_large_streamed_snapshot(tmp_path):
    n, width, size = 10003, 128, 256
    opts = options(tmp_path, width, block=size)
    with ExitStack() as stack:
        v, p, m, d = [stack.enter_context(s.create()) for s in stores(opts)]
        for start in range(0, n, size):
            stop = min(start+size, n)
            indices = np.arange(start, stop)
            matrix = indices[:, None] + np.arange(1, width+1, dtype="<f4")
            first = v.append_rows(matrix)
            texts = p.append_many(f"Chunk {i}" for i in indices)
            objects = m.append_many({"page": int(i)} for i in indices)
            bound = DirectoryLimits(vector_rows=stop, payload_size=p.physical_size(),
                                    metadata_size=m.physical_size())
            d.append_many((RecordLocation(vector_id=(first+j)*7+5, vector_row=first+j,
                                          payload_offset=po, payload_length=pl,
                                          metadata_offset=mo, metadata_length=ml, flags=6)
                           for j, ((po, pl), (mo, ml)) in enumerate(zip(texts, objects, strict=True))),
                          limits=bound)
    with ExitStack() as stack:
        mapper = stack.enter_context(MemoryMapper(**opts).open(committed_rows=n))
        directory = stack.enter_context(d.open(entry_count=n, limits=bound, active_count=n))
        stack.enter_context(p.open(committed_size=bound.payload_size))
        stack.enter_context(m.open(committed_size=bound.metadata_size))
        seen = 0
        for block in BlockReader(mapper, directory).iter_blocks():
            expected = np.arange(seen, min(seen+size, n))
            np.testing.assert_array_equal(block.rows, expected)
            np.testing.assert_array_equal(block.vector_ids, expected*7+5)
            np.testing.assert_array_equal(block.vectors, expected[:, None] + np.arange(1, width+1))
            for row in (int(expected[0]), int(expected[-1])):
                loc = directory.lookup(row*7+5)
                assert p.read(loc.payload_offset, loc.payload_length) == f"Chunk {row}"
                assert m.read(loc.metadata_offset, loc.metadata_length) == {"page": row}
            seen += len(block.rows)
        assert seen == n
