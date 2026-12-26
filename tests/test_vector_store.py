"""P03-T02. Committed limits in these tests are supplied by the test owner."""

import struct
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import numpy as np
import pytest

from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import (
    CorruptStorageError, StorageError, UnsupportedFormatError, ValidationError,
)
from vectorforge.core.models import CollectionSchema
from vectorforge.core.validator import validate_record
from vectorforge.storage.base_store import BaseStore
from vectorforge.storage.file_header import FileHeaderCodec, FileKind
from vectorforge.storage.vector_store import VectorStore

ID = UUID("00112233-4455-6677-8899-aabbccddeeff")
HEADER = bytes.fromhex(
    "56464f5247450000 0100 0100 40000000 02000000 04000000 "
    "0300000000000000 00112233445566778899aabbccddeeff "
    "00000000000000000000000000000000"
)
BODY = bytes.fromhex("00004040 00008040 0000c0bf 00000080 0000803f 00000040")


def make(root: Path, dims: int = 2, metric: DistanceMetric = DistanceMetric.COSINE) -> VectorStore:
    schema = CollectionSchema(collection_id=ID, name="docs", dimensions=dims, metric=metric)
    return VectorStore(config=EngineConfig(data_root=root, block_rows=2), schema=schema, generation=3)


@pytest.fixture
def store(tmp_path: Path) -> VectorStore:
    return make(tmp_path)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "vectors.vf"


def test_empty(store: VectorStore, path: Path) -> None:
    assert store.closed and not path.exists()
    with store.create() as f:
        assert f is store and f.writable
        assert f.header.file_kind is FileKind.VECTORS
        assert f.physical_size() == 64 and f.committed_rows == f.physical_rows == 0
        assert f.append_rows([]) == 0
        assert f.append_rows(np.empty((0, 2))) == 0
        assert f.read_rows([]).shape == (0, 2)
        with pytest.raises(ValidationError):
            f.read_row(0)
    assert path.read_bytes() == HEADER
    with store.open(committed_rows=0):
        assert not store.writable and store.read_rows([]).dtype == np.dtype("<f4")
    with pytest.raises(StorageError):
        store.create()
    assert path.read_bytes() == HEADER


def test_exact_layout(store: VectorStore, path: Path) -> None:
    batch = np.array([[-1.5, -0.0], [1.0, 2.0]], dtype=">f8")
    with store.create():
        assert store.append([3, 4]) == 0
        assert store.append_rows(batch) == 1
        batch[:] = 0
        assert store.physical_size() == 88
        assert store.append_rows([]) == 3
        assert store.physical_rows == 3 and store.committed_rows == 0
        store.flush()
        store.flush_and_sync()
        with pytest.raises(ValidationError):
            store.read_row(0)
    assert path.read_bytes() == HEADER + BODY
    with store.open(committed_rows=3):
        assert store.read_row(1).tobytes() == BODY[8:16]
        assert store.read_rows(range(3)).tobytes() == BODY
        assert store.read_rows([2, 0, 2]).tobytes() == BODY[16:] + BODY[:8] + BODY[16:]


@pytest.mark.parametrize("dims", [1, 2, 3, 128, 384, 1536])
def test_widths(tmp_path: Path, dims: int) -> None:
    store = make(tmp_path, dims)
    values = np.random.default_rng(42).standard_normal((7, dims), dtype=np.float32)
    with store.create():
        assert store.row_size == dims * 4
        assert store.append_rows(values) == 0
        assert store.physical_size() == 64 + 7 * dims * 4
    with store.open(committed_rows=7):
        for i in range(7):
            assert store.row_offset(i) == 64 + 4 * dims * i
            np.testing.assert_array_equal(store.read_row(i), values[i])
        selection = np.array([5, 1, 2, 0, 5], dtype=np.uint64)
        np.testing.assert_array_equal(store.read_rows(selection), values[selection])


def test_reopen_append(store: VectorStore, path: Path) -> None:
    path.write_bytes(HEADER + BODY[:8])
    with store.open(committed_rows=1, writable=True):
        assert store.append_rows([[-1.5, -0.0], (1, 2)]) == 1
        assert store.physical_rows == 3 and store.committed_rows == 1
        np.testing.assert_array_equal(store.read_row(0), [3, 4])
        with pytest.raises(ValidationError):
            store.read_rows([0, 1])
    assert path.read_bytes() == HEADER + BODY


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "f8", "i4", "u8", "f2"])
def test_strided_and_rounding(store: VectorStore, dtype: str) -> None:
    data = np.array([[4, 3], [2, 1]], dtype=dtype)[:, ::-1]
    data.flags.writeable = False
    with store.create():
        store.append_rows(data)
        store.append_rows(np.array([[2**24+1, 1+2**-24]], dtype=np.float64))
    with store.open(committed_rows=3):
        result = store.read_rows([0, 1, 2])
        one = store.read_row(np.int64(1))
    np.testing.assert_array_equal(result, [[3, 4], [1, 2], [2**24, 1]])
    assert not result.flags.writeable and not one.flags.writeable
    assert not np.shares_memory(result, data)
    assert not data.flags.writeable
    np.testing.assert_array_equal(one, [1, 2])


def test_batch_calls(store: VectorStore) -> None:
    source = np.ones((5, 2), dtype="<f4")
    append = BaseStore.append
    read = BaseStore.read_exact

    def check_buffer(base: BaseStore, data: memoryview) -> int:
        assert data.c_contiguous and np.shares_memory(source, np.asarray(data))
        return append(base, data)

    with store.create(), patch.object(BaseStore, "append", autospec=True, side_effect=check_buffer) as put:
        store.append_rows(source)
        put.assert_called_once()
    with store.open(committed_rows=5), patch.object(BaseStore, "read_exact", autospec=True,
                                                    side_effect=read) as get:
        with pytest.raises(ValidationError):
            store.read_rows([0, 1, 5])
        get.assert_not_called()
        np.testing.assert_array_equal(store.read_rows(range(5)), source)
        assert [c.args[1:] for c in get.call_args_list] == [(64, 16), (80, 16), (96, 8)]


@pytest.mark.parametrize("bad", [
    [1], [1, 2, 3], [True, 1], [1, "2"], [complex(1), 2], [], None,
    [0, 0], [1e-50, -1e-50], [np.nan, 1], [np.inf, 1], [-np.inf, 1],
    [1e40, 1], [np.nextafter(float(np.finfo("f4").max), np.inf), 1],
])
def test_bad_vector_no_partial_writes(store: VectorStore, bad: object) -> None:
    with store.create(), np.errstate(all="raise"):
        with pytest.raises(ValidationError):
            store.append(bad)
        with pytest.raises(ValidationError):
            store.append_rows([[3, 4], bad])
        assert store.physical_size() == 64


@pytest.mark.parametrize("bad", [
    np.ones((2,)), np.ones((1, 2, 1)), np.ones((2, 3)), np.empty((0, 1)),
    np.ones((1, 2), dtype=bool), np.ones((1, 2), dtype=complex),
    np.ones((1, 2), dtype=object), np.array([["3", "4"]]),
    np.ma.array([[3, 4]], mask=[[True, False]]), "12", None,
    *[np.array([[1., 2.], [1., 2.], [x, 0.]]) for x in
      (0, 1e-50, np.nan, np.inf, -np.inf, 1e40, np.nextafter(float(np.finfo("f4").max), np.inf))],
])
def test_invalid_batch(store: VectorStore, bad: object) -> None:
    with store.create(), np.errstate(all="raise"):
        with pytest.raises(ValidationError):
            store.append_rows(bad)
        assert store.physical_rows == 0


@pytest.mark.parametrize("metric", list(DistanceMetric))
def test_metric_rules(tmp_path: Path, metric: DistanceMetric) -> None:
    store = make(tmp_path, metric=metric)
    tiny = np.finfo("f4").smallest_subnormal
    with store.create(), np.errstate(all="raise"):
        store.append_rows(np.array([[tiny, 0], [np.finfo("f4").max, 1.0]]))
        if metric is not DistanceMetric.COSINE:
            store.append_rows(np.zeros((1, 2)))
    with store.open(committed_rows=2 if metric is DistanceMetric.COSINE else 3):
        assert store.read_row(0)[0] == tiny
        assert store.read_row(1)[0] == np.finfo("f4").max
        if metric is not DistanceMetric.COSINE:
            np.testing.assert_array_equal(store.read_row(2), [0, 0])


@pytest.mark.parametrize("bad", [-1, True, False, 0.0, "1", None, np.bool_(False), np.timedelta64(1, "s"), 2**63])
def test_invalid_positions(store: VectorStore, bad: object) -> None:
    with pytest.raises(ValidationError):
        store.row_offset(bad)
    with pytest.raises(ValidationError):
        store.open(committed_rows=bad)
    with store.create(), pytest.raises(ValidationError):
        store.read_row(bad)


@pytest.mark.parametrize("bad", [None, "12", {1}, [True], [1.0], [-1], [3], np.ones((1, 1)), np.array([True])])
def test_bad_selection(store: VectorStore, path: Path, bad: object) -> None:
    path.write_bytes(HEADER + BODY)
    with store.open(committed_rows=3), pytest.raises(ValidationError):
        store.read_rows(bad)


def test_last_offset(store: VectorStore) -> None:
    capacity = (2**63-1-64)//8
    assert store.row_offset(capacity-1) == 64 + 8*(capacity-1)
    with pytest.raises(ValidationError):
        store.row_offset(capacity)


@pytest.mark.parametrize("byte", [0, 8, 10, 16, 20, 24, 32, 63])
def test_header_validation(store: VectorStore, path: Path, byte: int) -> None:
    raw = bytearray(HEADER + BODY)
    raw[byte] ^= 1
    path.write_bytes(raw)
    with pytest.raises(UnsupportedFormatError if byte == 8 else CorruptStorageError):
        store.open(committed_rows=3, writable=True)
    assert store.closed and path.read_bytes() == raw


@pytest.mark.parametrize("length", [0, 63, 64, 72, 87])
def test_missing_committed_bytes(store: VectorStore, path: Path, length: int) -> None:
    path.write_bytes((HEADER+BODY)[:length])
    with pytest.raises(CorruptStorageError):
        store.open(committed_rows=3)
    assert store.closed


@pytest.mark.parametrize("suffix", [b"x", BODY[:8], BODY[:11]])
def test_tail(store: VectorStore, path: Path, suffix: bytes) -> None:
    raw = HEADER + BODY + suffix
    path.write_bytes(raw)
    with store.open(committed_rows=3, writable=True):
        assert store.physical_size() == len(raw)
        assert store.physical_rows == 3 + len(suffix)//8
        with pytest.raises(ValidationError):
            store.read_row(3)
        with pytest.raises(StorageError):
            store.append([1, 2])
    assert path.read_bytes() == raw


@pytest.mark.parametrize("value", [0., np.nan, np.inf, -np.inf])
def test_invalid_persisted_values(store: VectorStore, path: Path, value: float) -> None:
    path.write_bytes(HEADER + BODY + struct.pack("<ff", value, 0.))
    with store.open(committed_rows=4):
        with pytest.raises(CorruptStorageError):
            store.read_row(3)
        with pytest.raises(CorruptStorageError):
            store.read_rows([0, 3])


def test_readonly_and_closed(store: VectorStore, path: Path) -> None:
    path.write_bytes(HEADER + BODY)
    with store.open(committed_rows=3):
        for action in (lambda: store.append([1, 2]), lambda: store.append_rows([]), store.flush_and_sync):
            with pytest.raises(StorageError, match="read-only"):
                action()
    store.close()
    for action in (lambda: store.read_row(0), lambda: store.read_rows([]), store.physical_size,
                   lambda: store.append([1, 2]), store.flush):
        with pytest.raises(StorageError, match="closed"):
            action()
    assert path.read_bytes() == HEADER + BODY


def test_record_integration(tmp_path: Path, path: Path) -> None:
    schema = CollectionSchema(name="docs", dimensions=2, metric=DistanceMetric.COSINE, collection_id=ID)
    config = EngineConfig(data_root=tmp_path)
    record = validate_record(vector_id=2**64-1, embedding=[3, 4], schema=schema, config=config,
                             payload="private chunk", metadata={"page": 42})
    store = VectorStore(schema=schema, config=config, generation=3)
    with store.create():
        assert store.append(record.embedding) == 0
    assert path.read_bytes() == HEADER + BODY[:8]
    assert FileHeaderCodec.decode(HEADER) == store.header
    with store.open(committed_rows=1):
        np.testing.assert_array_equal(store.read_row(0), record.embedding)


@pytest.mark.parametrize("dims", [0, -1, True, 2.5, 2**32])
def test_bad_schema(tmp_path: Path, path: Path, dims: int) -> None:
    with pytest.raises(ValidationError, match="dimensions"):
        make(tmp_path, dims)
    assert not path.exists()


def test_failed_append_keeps_visible_prefix(store: VectorStore, path: Path) -> None:
    from vectorforge.storage.binary_file import BinaryFile

    path.write_bytes(HEADER + BODY)
    append = BinaryFile.append

    def partial(file: BinaryFile, data: memoryview) -> int:
        append(file, data.cast("B")[:3])
        raise StorageError("injected failure")

    with store.open(committed_rows=3, writable=True):
        with patch.object(BinaryFile, "append", partial), pytest.raises(StorageError, match="injected"):
            store.append_rows([[3, 4], [1, 2]])
        assert store.physical_size() == 91
        assert store.committed_rows == store.physical_rows == 3
        assert store.read_rows([1, 2]).tobytes() == BODY[8:]
        with pytest.raises(StorageError):
            store.append([3, 4])
    assert path.read_bytes() == HEADER + BODY + BODY[:3]
