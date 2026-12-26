"""Insertion-only directory snapshots and cross-store consistency."""

from contextlib import ExitStack
from dataclasses import replace
from struct import pack
from uuid import UUID

import pytest

from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import CorruptStorageError, DuplicateIDError, StorageError, ValidationError
from vectorforge.core.models import CollectionSchema, RecordLocation
from vectorforge.storage.metadata_store import MetadataStore
from vectorforge.storage.payload_store import PayloadStore
from vectorforge.storage.record_codec import RecordFlags
from vectorforge.storage.record_directory import DirectoryLimits, RecordDirectory
from vectorforge.storage.vector_store import VectorStore

HEADER = bytes.fromhex(
    "56464f5247450000 0100 0400 40000000 00000000 40000000 0300000000000000 "
    "00112233445566778899aabbccddeeff 00000000000000000000000000000000"
)
LIMITS = DirectoryLimits(vector_rows=3, payload_size=67, metadata_size=66)
MAX = 2**64 - 1
A = RecordLocation(vector_id=MAX, vector_row=2)
B = RecordLocation(vector_id=0, vector_row=0, payload_offset=67, metadata_offset=64,
                   metadata_length=2, flags=6)
C = RecordLocation(vector_id=17, vector_row=1, payload_offset=64, payload_length=3, flags=2)


@pytest.fixture
def options(tmp_path):
    schema = CollectionSchema(name="docs", dimensions=2, metric=DistanceMetric.COSINE,
                              collection_id=UUID("00112233-4455-6677-8899-aabbccddeeff"))
    return dict(config=EngineConfig(data_root=tmp_path, block_rows=2), schema=schema, generation=3)


@pytest.fixture
def directory(options):
    return RecordDirectory(**options)


def test_empty(directory, tmp_path):
    with directory.create():
        assert directory.entry_count == directory.active_count == 0
        assert directory.active_rows() == ()
        assert directory.lookup(0) is directory.resolve_row(0) is None
        assert directory.append_many([], limits=LIMITS) == 64
    assert (tmp_path / "directory.vf").read_bytes() == HEADER
    with pytest.raises(StorageError):
        directory.lookup(0)


def test_snapshot(directory, tmp_path):
    with directory.create():
        assert directory.append(A, limits=LIMITS) == 64
        assert directory.append_many(iter([B, C]), limits=LIMITS) == 128
        directory.flush()
        directory.flush_and_sync()
        assert directory.committed_size == 64
        assert directory.physical_size() == 256
        assert directory.lookup(MAX) is directory.resolve_row(2) is None
        assert directory.active_rows() == ()
    assert (tmp_path / "directory.vf").read_bytes()[128:192] == pack(
        "<6QI12x", 0, 0, 67, 0, 64, 2, 6)
    with directory.open(entry_count=2, limits=LIMITS, writable=True):
        assert directory.active_rows() == (2, 0)
        assert directory.lookup(17) is None
        with pytest.raises(StorageError):
            directory.append(C, limits=LIMITS)
    with directory.open(entry_count=3, limits=LIMITS, active_count=3):
        assert directory.entry_count == directory.active_count == 3
        assert directory.active_rows() == (2, 0, 1)
        for item in (A, B, C):
            assert directory.lookup(item.vector_id) == item
            assert directory.resolve_row(item.vector_row) == item.vector_id
        assert directory.lookup(999) is None
        with pytest.raises(StorageError):
            directory.append(A, limits=LIMITS)
        with pytest.raises(StorageError):
            directory.append_many([], limits=LIMITS)


@pytest.mark.parametrize("conflict,error", [
    (replace(A, vector_row=1), DuplicateIDError), (replace(A, vector_id=7), ValidationError)])
def test_conflicts(directory, conflict, error):
    with directory.create():
        with pytest.raises(error):
            directory.append_many([A, conflict], limits=LIMITS)
        assert directory.physical_size() == 64
        directory.append(A, limits=LIMITS)
        with pytest.raises(error):
            directory.append(conflict, limits=LIMITS)
    with directory.open(entry_count=1, limits=LIMITS, writable=True):
        with pytest.raises(error):
            directory.append_many([B, conflict], limits=LIMITS)
        assert directory.physical_size() == 128
        assert directory.append(B, limits=LIMITS) == 128
        assert directory.active_count == 1


@pytest.mark.parametrize("bad", [
    None, replace(A, vector_row=3), replace(A, vector_row=-1), replace(A, flags=8),
    replace(A, flags=1, vector_row=MAX), replace(B, payload_offset=68),
    replace(B, payload_offset=63), replace(B, payload_length=1),
    replace(B, metadata_offset=63), replace(B, metadata_length=1),
    replace(B, metadata_length=3), replace(B, flags=2), replace(B, flags=4)])
def test_invalid_batch(directory, bad):
    with directory.create():
        with pytest.raises(ValidationError):
            directory.append_many([C, bad], limits=LIMITS)
        assert directory.physical_size() == 64


@pytest.mark.parametrize("field,value", [
    ("vector_rows", True), ("vector_rows", -1), ("payload_size", 63),
    ("metadata_size", 2**63), ("metadata_size", 0)])
def test_limits(field, value):
    with pytest.raises(ValidationError):
        replace(LIMITS, **{field: value})


@pytest.mark.parametrize("bad", [True, -1, 2**64, 1.5])
def test_invalid_indices(directory, bad):
    with pytest.raises(ValidationError):
        directory.open(entry_count=bad, limits=LIMITS)
    with directory.create():
        with pytest.raises(ValidationError):
            directory.lookup(bad)
        with pytest.raises(ValidationError):
            directory.resolve_row(bad)


@pytest.mark.parametrize("index", [0, 10, 24, 32])
def test_wrong_identity(directory, tmp_path, index):
    data = bytearray(HEADER)
    data[index] ^= 1
    (tmp_path / "directory.vf").write_bytes(data)
    with pytest.raises(StorageError):
        directory.open(entry_count=0, limits=LIMITS)
    assert directory.closed


@pytest.mark.parametrize("second", [
    bytes(63), bytes(63) + b"x", pack("<QQ48x", 9, 1), pack("<QQ48x", 7, 0),
    pack("<QQ48x", 7, 3), pack("<QQ32xI12x", 7, MAX, 1),
    pack("<QQ32xI12x", 7, 1, 8), pack("<6QI12x", 7, 1, 67, 1, 0, 0, 2),
    pack("<6QI12x", 7, 1, 0, 0, 65, 2, 4)])
def test_corrupted_prefix_and_invisible_tail(directory, tmp_path, second):
    path = tmp_path / "directory.vf"
    original = HEADER + pack("<QQ48x", 9, 0) + second
    path.write_bytes(original)
    with pytest.raises(CorruptStorageError):
        directory.open(entry_count=2, limits=LIMITS)
    assert directory.closed
    with directory.open(entry_count=1, limits=LIMITS):
        assert directory.resolve_row(0) == 9
    assert path.read_bytes() == original


def test_counts_and_shrinking_limits(directory):
    with directory.create():
        directory.append(A, limits=LIMITS)
        with pytest.raises(ValidationError):
            directory.append(B, limits=replace(LIMITS, vector_rows=2))
    with pytest.raises(CorruptStorageError):
        directory.open(entry_count=1, limits=LIMITS, active_count=0)
    assert directory.closed


def test_four_files(options, directory):
    vectors = VectorStore(**options)
    payloads = PayloadStore(**options)
    metadata = MetadataStore(**options)
    with ExitStack() as stack:
        for store in (vectors, payloads, metadata, directory):
            stack.enter_context(store.create())
        row = vectors.append([3, 4])
        po, pl = payloads.append("")
        mo, ml = metadata.append({})
        vectors.append([1, 2])
        limits = DirectoryLimits(vector_rows=vectors.physical_rows,
                                 payload_size=payloads.physical_size(),
                                 metadata_size=metadata.physical_size())
        directory.append_many([
            RecordLocation(vector_id=99, vector_row=row, payload_offset=po, payload_length=pl,
                           metadata_offset=mo, metadata_length=ml,
                           flags=RecordFlags.HAS_PAYLOAD | RecordFlags.HAS_METADATA),
            RecordLocation(vector_id=8, vector_row=1)], limits=limits)
    with ExitStack() as stack:
        stack.enter_context(vectors.open(committed_rows=limits.vector_rows))
        stack.enter_context(payloads.open(committed_size=limits.payload_size))
        stack.enter_context(metadata.open(committed_size=limits.metadata_size))
        stack.enter_context(directory.open(entry_count=2, limits=limits))
        for key, vector, text, obj in [(99, [3, 4], "", {}), (8, [1, 2], None, None)]:
            item = directory.lookup(key)
            assert vectors.read_row(item.vector_row).tolist() == vector
            assert bool(item.flags & RecordFlags.HAS_PAYLOAD) == (text is not None)
            assert bool(item.flags & RecordFlags.HAS_METADATA) == (obj is not None)
            assert payloads.read(item.payload_offset, item.payload_length) == text
            assert metadata.read(item.metadata_offset, item.metadata_length) == obj
