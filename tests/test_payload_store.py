"""Independent file fixtures and lifecycle checks for UTF-8 payloads."""

from pathlib import Path
from uuid import UUID

import pytest

from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import CorruptStorageError, StorageError, ValidationError
from vectorforge.core.models import CollectionSchema
from vectorforge.storage.base_store import BaseStore
from vectorforge.storage.payload_store import PayloadStore

HEADER = bytes.fromhex(
    "56464f5247450000 0100 0200 40000000 00000000 01000000 0300000000000000 "
    "00112233445566778899aabbccddeeff 00000000000000000000000000000000"
)


@pytest.fixture
def store(tmp_path: Path) -> PayloadStore:
    schema = CollectionSchema(name="docs", dimensions=2, metric=DistanceMetric.COSINE,
                              collection_id=UUID("00112233-4455-6677-8899-aabbccddeeff"))
    return PayloadStore(config=EngineConfig(data_root=tmp_path, max_payload_bytes=64),
                        schema=schema, generation=3)


def test_empty_and_absent(store, tmp_path):
    assert store.closed
    with store.create():
        assert store.writable and store.committed_size == 64
        assert store.append(None) == (0, 0)
        assert store.append("") == (64, 0)
        assert store.append_many([]) == []
        assert store.read(0, 0) is None
        assert store.read(64, 0) == ""
        assert store.physical_size() == 64
    assert store.closed
    assert (tmp_path / "payloads.vf").read_bytes() == HEADER
    with pytest.raises(StorageError):
        store.read(0, 0)


def test_exact_layout_and_reopen(store, tmp_path):
    with store.create():
        assert store.append("Hi") == (64, 2)
        assert store.append_many(iter(["हिंदी", "", None, "😀"])) == [
            (66, 15), (81, 0), (0, 0), (81, 4)]
        store.flush()
        store.flush_and_sync()
        assert store.physical_size() == 85
        assert store.committed_size == 64
        with pytest.raises(ValidationError):
            store.read(64, 2)
    path = tmp_path / "payloads.vf"
    assert path.read_bytes() == HEADER + "Hiहिंदी😀".encode()
    with store.open(committed_size=85, writable=True):
        assert store.read(81, 4) == "😀"
        assert store.read(66, 15) == "हिंदी"
        assert store.read(64, 2) == "Hi"
        assert store.append("!") == (85, 1)
    with store.open(committed_size=86):
        assert store.read(85, 1) == "!"


@pytest.mark.parametrize("text", ["  a\tb\r\nline\n\x00 ", "日本語 العربية", "e\u0301é",
                                  "\ufeffstart", "😀" * 16, "a" * 64])
def test_exact_text(store, text):
    with store.create():
        span = store.append(text)
        assert span == (64, len(text.encode()))
        end = store.physical_size()
    with store.open(committed_size=end):
        assert store.read(*span) == text


@pytest.mark.parametrize("bad", [1, False, b"text", "\ud800", "é" * 33, "x" * 65])
def test_rejected_before_write(store, bad):
    with store.create():
        with pytest.raises(ValidationError):
            store.append(bad)
        with pytest.raises(ValidationError):
            store.append_many(["valid", None, bad])
        assert store.physical_size() == 64


@pytest.mark.parametrize("bad", [None, "abc", b"", {"key": 1}, {"item"}])
def test_invalid_batch(store, bad):
    with store.create(), pytest.raises(ValidationError):
        store.append_many(bad)


@pytest.mark.parametrize("span", [(False, 0), (0, False), (0, 1), (-1, 0), (63, 0),
                                  (64, -1), (64.0, 0), (64, 65), (130, 0), (129, 1)])
def test_invalid_ranges(store, tmp_path, span):
    (tmp_path / "payloads.vf").write_bytes(HEADER + b"a" * 65)
    with store.open(committed_size=129), pytest.raises(ValidationError):
        store.read(*span)


@pytest.mark.parametrize("body", [b"\xff", b"\xc0\xaf", b"\xf0\x9f", b"\xed\xa0\x80"])
def test_invalid_utf8(store, tmp_path, body):
    (tmp_path / "payloads.vf").write_bytes(HEADER + body)
    with store.open(committed_size=64 + len(body)):
        with pytest.raises(CorruptStorageError) as error:
            store.read(64, len(body))
        assert isinstance(error.value.__cause__, UnicodeDecodeError)


@pytest.mark.parametrize("index", [0, 10, 24, 32])
def test_wrong_identity(store, tmp_path, index):
    data = bytearray(HEADER)
    data[index] ^= 1
    (tmp_path / "payloads.vf").write_bytes(data)
    with pytest.raises(StorageError):
        store.open(committed_size=64)
    assert store.closed


def test_truncated(store, tmp_path):
    (tmp_path / "payloads.vf").write_bytes(HEADER + b"ab")
    with pytest.raises(CorruptStorageError):
        store.open(committed_size=67)
    assert store.closed


def test_tail_and_read_only(store, tmp_path):
    path = tmp_path / "payloads.vf"
    path.write_bytes(HEADER + b"abcdef")
    with store.open(committed_size=67):
        assert store.read(64, 3) == "abc"
        assert store.physical_size() == 70
        with pytest.raises(ValidationError):
            store.read(66, 2)
        with pytest.raises(ValidationError):
            store.read(68, 0)
        with pytest.raises(StorageError):
            store.append(None)
        with pytest.raises(StorageError):
            store.append_many(["x"])
    with store.open(committed_size=67, writable=True), pytest.raises(StorageError):
        store.append("x")
    assert path.read_bytes() == HEADER + b"abcdef"


def test_one_transfer(store, monkeypatch):
    calls = []
    original = BaseStore.append

    def capture(base, data):
        calls.append(bytes(data))
        return original(base, data)

    monkeypatch.setattr(BaseStore, "append", capture)
    with store.create():
        assert store.append_many(["a", None, "é"]) == [(64, 1), (0, 0), (65, 2)]
    assert calls == [b"a\xc3\xa9"]
