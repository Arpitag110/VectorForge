"""Session contracts using temporary files and explicit test-owned visibility limits."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import pytest

from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import (
    CorruptStorageError, StorageError, UnsupportedFormatError, ValidationError,
)
from vectorforge.core.models import CollectionSchema
from vectorforge.storage.base_store import BaseStore
from vectorforge.storage.binary_file import BinaryFile
from vectorforge.storage.file_header import FileHeaderCodec, FileKind
from vectorforge.storage.record_codec import RecordCodec


@pytest.fixture
def settings(tmp_path: Path) -> dict:
    return dict(config=EngineConfig(data_root=tmp_path),
                schema=CollectionSchema(name="docs", dimensions=128, metric=DistanceMetric.COSINE),
                file_kind=FileKind.PAYLOADS, generation=5)


@pytest.fixture
def store(settings: dict) -> BaseStore:
    return BaseStore("test.vf", **settings)


@pytest.fixture
def saved(store: BaseStore) -> BaseStore:
    with store.create():
        assert store.append(b"abcTAIL") == 64
    return store


@pytest.mark.parametrize("kind,width,dims", [
    (FileKind.VECTORS, 512, 128), (FileKind.DIRECTORY, RecordCodec.ENTRY_SIZE, 0),
    (FileKind.PAYLOADS, 1, 0), (FileKind.METADATA, 1, 0),
])
def test_primary_identity(settings: dict, tmp_path: Path, kind: FileKind, width: int, dims: int) -> None:
    settings["file_kind"] = kind
    obj = BaseStore(Path("primary.vf"), **settings)
    assert obj.closed and not obj.writable and not list(tmp_path.iterdir())
    assert obj.header.collection_uuid == settings["schema"].collection_id
    assert obj.header.dimensions == dims and obj.header.file_kind is kind
    body = b"z" * (width * 3)
    with obj.create() as opened:
        assert opened is obj and obj.writable and not obj.closed
        assert obj.physical_size() == obj.committed_size == 64
        assert obj.read_exact(64, 0) == b""
        assert obj.append(body) == 64
        assert obj.committed_size == 64
        with pytest.raises(ValidationError):
            obj.read_exact(64, 1)
        obj.flush_and_sync()
    assert obj.closed and not obj.writable
    path = tmp_path / "primary.vf"
    assert path.read_bytes() == FileHeaderCodec.encode(obj.header) + body
    with obj.open(committed_size=64+len(body)):
        assert not obj.writable and obj.read_exact(64, len(body)) == body
    if width > 1:
        with pytest.raises(ValidationError, match="splits"):
            obj.open(committed_size=65)
        assert obj.closed


@pytest.mark.parametrize("path", ["", ".", "../x", "a/../../x", "file:stream", "a\x00b", 42])
def test_path_validation(settings: dict, path: object) -> None:
    with pytest.raises(ValidationError):
        BaseStore(path, **settings)


def test_outside_root(settings: dict, tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        BaseStore(tmp_path/"absolute", **settings)
    obj = BaseStore("redirect", **settings)
    original = Path.resolve

    def redirect(path: Path) -> Path:
        if path.name == "redirect":
            return tmp_path.parent/"outside"
        return original(path)

    with patch.object(Path, "resolve", redirect), patch.object(BinaryFile, "create") as acquire:
        with pytest.raises(ValidationError, match="root"):
            obj.create()
        acquire.assert_not_called()


@pytest.mark.parametrize("key,bad", [
    ("generation", -1), ("generation", True), ("generation", 2**64), ("file_kind", 1),
    ("file_kind", FileKind.CENTROIDS), ("file_kind", FileKind.CLUSTER_OFFSETS),
    ("file_kind", FileKind.CLUSTER_MEMBERS), ("config", None), ("schema", None),
])
def test_invalid_context(settings: dict, tmp_path: Path, key: str, bad: object) -> None:
    settings[key] = bad
    with pytest.raises(ValidationError):
        BaseStore("test.vf", **settings)
    assert not list(tmp_path.iterdir())


def test_creation_missing_and_duplicate(store: BaseStore, tmp_path: Path) -> None:
    with pytest.raises(StorageError) as missing:
        store.open(committed_size=64, writable=True)
    assert isinstance(missing.value.__cause__, FileNotFoundError)
    assert store.closed and not list(tmp_path.iterdir())
    with store.create():
        store.append(b"x")
        for action in (store.create, lambda: store.open(committed_size=64)):
            with pytest.raises(StorageError, match="already open"):
                action()
        assert store.physical_size() == 65
    with pytest.raises(StorageError) as exists:
        store.create()
    assert isinstance(exists.value.__cause__, FileExistsError)
    assert store.closed
    assert (tmp_path/"test.vf").read_bytes() == FileHeaderCodec.encode(store.header) + b"x"


def test_session_lifecycle(store: BaseStore) -> None:
    with pytest.raises(RuntimeError, match="body"):
        with store.create():
            raise RuntimeError("body")
    store.close()
    for action in (store.physical_size, store.flush, store.flush_and_sync, store.__enter__,
                   lambda: store.committed_size, lambda: store.read_exact(64, 0),
                   lambda: store.append(b"")):
        with pytest.raises(StorageError, match="closed"):
            action()
    with store.open(committed_size=64):
        assert store.physical_size() == 64


@pytest.mark.parametrize("limit", [0, 63, -1, True, 64.0, 2**63, None])
def test_invalid_limit(store: BaseStore, limit: object) -> None:
    with pytest.raises(ValidationError, match="committed_size"):
        store.open(committed_size=limit)
    assert store.closed


def test_mode_restrictions(saved: BaseStore) -> None:
    with pytest.raises(ValidationError, match="writable"):
        saved.open(committed_size=71, writable=1)
    with saved.open(committed_size=71):
        saved.flush()
        for action in (lambda: saved.append(b""), lambda: saved.append(b"x"), saved.flush_and_sync):
            with pytest.raises(StorageError, match="read-only"):
                action()
        assert saved.read_exact(64, 7) == b"abcTAIL"


@pytest.mark.parametrize("offset,size", [
    (0, 0), (63, 1), (-1, 1), (True, 0), (64, False), (64, -1), (64, 4),
    (67, 1), (68, 0), (64, 2**64), (2**63, 1), (64.0, 0),
])
def test_bound_before_io(saved: BaseStore, offset: int, size: int) -> None:
    with saved.open(committed_size=67):
        with patch.object(BinaryFile, "read_exact") as read:
            with pytest.raises(ValidationError):
                saved.read_exact(offset, size)
            read.assert_not_called()
        assert saved.read_exact(64, 3) == b"abc"
        assert saved.read_exact(67, 0) == b""


def test_invisible_tail(saved: BaseStore, tmp_path: Path) -> None:
    path = tmp_path/"test.vf"
    original = path.read_bytes()
    with saved.open(committed_size=67, writable=True):
        assert saved.physical_size() == 71 and saved.committed_size == 67
        assert saved.read_exact(65, 2) == b"bc"
        with pytest.raises(StorageError, match="tail"):
            saved.append(b"more")
    assert path.read_bytes() == original


def test_append_is_not_publication(saved: BaseStore) -> None:
    with saved.open(committed_size=71, writable=True):
        with pytest.raises(ValidationError):
            saved.append("invalid")
        assert saved.append(b"") == 71
        assert saved.append(bytearray(b"hello")) == 71
        with patch.object(BinaryFile, "append", autospec=True, side_effect=BinaryFile.append) as append:
            assert saved.append(memoryview(b"x"*4096)) == 76
            append.assert_called_once()
        saved.flush_and_sync()
        assert saved.committed_size == 71 and saved.physical_size() == 4172
        with pytest.raises(ValidationError):
            saved.read_exact(71, 1)
    with saved.open(committed_size=4172):
        assert saved.read_exact(71, 4101) == b"hello" + b"x"*4096


@pytest.mark.parametrize("case", ["uuid", "generation", "kind", "dimensions", "version",
                                  "magic", "reserved", "truncated", "short_body"])
def test_failed_open_cleanup(tmp_path: Path, settings: dict, case: str) -> None:
    settings["file_kind"] = FileKind.VECTORS
    obj = BaseStore("file", **settings)
    header = obj.header
    if case == "uuid":
        header = replace(header, collection_uuid=UUID(int=0))
    elif case == "generation":
        header = replace(header, generation=9)
    elif case == "kind":
        header = replace(header, file_kind=FileKind.CENTROIDS)
    elif case == "dimensions":
        header = replace(header, dimensions=384)
    source = bytearray(FileHeaderCodec.encode(header))
    if case in ("version", "magic", "reserved"):
        source[{"version": 8, "magic": 0, "reserved": 63}[case]] ^= 1
    if case == "truncated":
        source.pop()
    path = tmp_path/"file"
    path.write_bytes(source)
    error = UnsupportedFormatError if case == "version" else CorruptStorageError
    raw = BinaryFile.open(path, writable=True)
    with patch.object(BinaryFile, "open", return_value=raw), pytest.raises(error):
        obj.open(committed_size=576 if case == "short_body" else 64, writable=True)
    assert raw.closed and obj.closed and not obj.writable
    assert path.read_bytes() == source


def test_initialization_error(store: BaseStore, tmp_path: Path) -> None:
    raw = BinaryFile.create(tmp_path/"test.vf")
    fault = StorageError("header write")
    with patch.object(BinaryFile, "create", return_value=raw), \
         patch.object(BinaryFile, "write_all", side_effect=fault), pytest.raises(StorageError) as caught:
        store.create()
    assert caught.value is fault and raw.closed and store.closed


@pytest.mark.parametrize("method", ["read_exact", "size", "flush", "flush_and_sync", "close"])
def test_failure_propagation(saved: BaseStore, method: str) -> None:
    fault = StorageError("fault")
    with saved.open(committed_size=71, writable=True):
        def close(file: BinaryFile) -> None:
            real_close(file)
            raise fault

        real_close = BinaryFile.close
        actions = {"read_exact": lambda: saved.read_exact(64, 1), "size": saved.physical_size,
                   "flush": saved.flush, "flush_and_sync": saved.flush_and_sync, "close": saved.close}
        with patch.object(BinaryFile, method, autospec=True,
                          side_effect=close if method == "close" else fault):
            with pytest.raises(StorageError) as caught:
                actions[method]()
        assert caught.value is fault
    assert saved.closed


def test_partial_append(saved: BaseStore) -> None:
    append = BinaryFile.append

    def partial(file: BinaryFile, data: bytes) -> int:
        append(file, data[:1])
        raise StorageError("partial")

    with saved.open(committed_size=71, writable=True):
        with patch.object(BinaryFile, "append", partial), pytest.raises(StorageError, match="partial"):
            saved.append(b"xyz")
        assert saved.physical_size() == 72 and saved.read_exact(64, 7) == b"abcTAIL"
        with pytest.raises(StorageError, match="failure"):
            saved.append(b"abc")


def test_truncated_after_open(saved: BaseStore, tmp_path: Path) -> None:
    with saved.open(committed_size=71, writable=True):
        with BinaryFile.open(tmp_path/"test.vf", writable=True) as external:
            external.truncate(63)
        with pytest.raises(CorruptStorageError):
            saved.read_exact(64, 1)
        with pytest.raises(CorruptStorageError):
            saved.append(b"abc")
        assert saved.physical_size() == 63
