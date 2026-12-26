"""Independent file fixtures and lifecycle checks for UTF-8 JSON metadata."""

from pathlib import Path
from uuid import UUID

import pytest

from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import CorruptStorageError, StorageError, ValidationError
from vectorforge.core.models import CollectionSchema
from vectorforge.storage.base_store import BaseStore
from vectorforge.storage.metadata_store import MetadataStore

HEADER = bytes.fromhex(
    "56464f5247450000 0100 0300 40000000 00000000 01000000 0300000000000000 "
    "00112233445566778899aabbccddeeff 00000000000000000000000000000000"
)


@pytest.fixture
def store(tmp_path: Path) -> MetadataStore:
    schema = CollectionSchema(name="docs", dimensions=2, metric=DistanceMetric.COSINE,
                              collection_id=UUID("00112233-4455-6677-8899-aabbccddeeff"))
    return MetadataStore(config=EngineConfig(data_root=tmp_path, max_metadata_bytes=64),
                        schema=schema, generation=3)


def test_empty_and_absent(store, tmp_path):
    assert store.closed
    with store.create():
        assert store.writable and store.committed_size == 64
        assert store.append(None) == (0, 0)
        assert store.append_many([]) == []
        assert store.read(0, 0) is None
        assert store.physical_size() == store.committed_size == 64
    assert store.closed
    assert (tmp_path / "metadata.vf").read_bytes() == HEADER
    with pytest.raises(StorageError):
        store.read(0, 0)


def test_layout_and_visibility(store, tmp_path):
    with store.create():
        assert store.append({}) == (64, 2)
        assert store.append_many(iter([{"x": "😀"}, None, {}, {"n": 1}])) == [
            (66, 12), (0, 0), (78, 2), (80, 7)]
        store.flush()
        store.flush_and_sync()
        assert store.physical_size() == 87
        assert store.committed_size == 64
        with pytest.raises(ValidationError):
            store.read(64, 2)
    expected = '{}{"x":"😀"}{}{"n":1}'.encode()
    assert (tmp_path / "metadata.vf").read_bytes() == HEADER + expected
    with store.open(committed_size=87, writable=True):
        assert store.read(80, 7) == {"n": 1}
        assert store.read(64, 2) == {}
        assert store.read(66, 12) == {"x": "😀"}
        assert store.append({}) == (87, 2)
    with store.open(committed_size=89):
        assert store.read(87, 2) == {}


def test_nested_ownership(store):
    original = {"文": [{"हिंदी": [True, False, None, -2, 0.5]}]}
    with store.create():
        span = store.append(original)
        end = store.physical_size()
    original.clear()
    with store.open(committed_size=end):
        first = store.read(*span)
        assert first == {"文": [{"हिंदी": [True, False, None, -2, 0.5]}]}
        first["文"].clear()
        assert store.read(*span)["文"][0]["हिंदी"][0] is True


def test_exact_byte_limit(store):
    with store.create():
        assert store.append({"x": "é" * 28}) == (64, 64)
        assert store.append({"x": "\n" * 28}) == (128, 64)
    with store.open(committed_size=192):
        assert store.read(64, 64) == {"x": "é" * 28}


@pytest.mark.parametrize("bad", [1, [], False, "text", {1: 2}, {"x": [{2: 3}]},
                                 {"x": (1,)}, {"x": b"a"}, {"x": "\ud800"},
                                 {"x": float("nan")}, {"x": [float("inf")]},
                                 {"x": -float("inf")}, {"x": "é" * 28 + "a"}])
def test_invalid_before_write(store, bad):
    with store.create():
        with pytest.raises(ValidationError):
            store.append(bad)
        with pytest.raises(ValidationError):
            store.append_many([{}, None, bad])
        assert store.physical_size() == 64


def test_cycle(store):
    value = {}
    value["self"] = value
    with store.create(), pytest.raises(ValidationError):
        store.append(value)


@pytest.mark.parametrize("bad", [None, "abc", b"", {"key": 1}, {"item"}])
def test_invalid_batch(store, bad):
    with store.create(), pytest.raises(ValidationError):
        store.append_many(bad)


@pytest.mark.parametrize("span", [(False, 0), (0, False), (0, 1), (-1, 0), (63, 0),
                                  (64, -1), (64.0, 0), (64, 65), (130, 0), (129, 1)])
def test_invalid_ranges(store, tmp_path, span):
    (tmp_path / "metadata.vf").write_bytes(HEADER + b"a" * 65)
    with store.open(committed_size=129), pytest.raises(ValidationError):
        store.read(*span)


@pytest.mark.parametrize("body", [
    b"", b"\xff", b'{"x":"\xc0\xaf"}', b"{", b"{}{}", b'{"x":1,}', b"[]",
    b"null", b"true", b"1", b'"x"', b'{"x":NaN}', b'{"x":Infinity}',
    b'{"x":-Infinity}', b'{"x":1e999}', br'{"x":"\ud800"}',
    b'{"x":{"a":1,"a":2}}', "{}".encode("utf-16"),
])
def test_invalid_storage(store, tmp_path, body):
    (tmp_path / "metadata.vf").write_bytes(HEADER + body)
    with store.open(committed_size=64 + len(body)), pytest.raises(CorruptStorageError):
        store.read(64, len(body))


@pytest.mark.parametrize("index", [0, 10, 24, 32])
def test_wrong_identity(store, tmp_path, index):
    data = bytearray(HEADER)
    data[index] ^= 1
    (tmp_path / "metadata.vf").write_bytes(data)
    with pytest.raises(StorageError):
        store.open(committed_size=64)
    assert store.closed


def test_truncated(store, tmp_path):
    (tmp_path / "metadata.vf").write_bytes(HEADER + b"ab")
    with pytest.raises(CorruptStorageError):
        store.open(committed_size=67)
    assert store.closed


def test_tail_and_read_only(store, tmp_path):
    path = tmp_path / "metadata.vf"
    path.write_bytes(HEADER + b'{} {} ')
    with store.open(committed_size=67):
        assert store.read(64, 2) == {}
        assert store.physical_size() == 70
        with pytest.raises(ValidationError):
            store.read(66, 2)
        with pytest.raises(ValidationError):
            store.read(68, 0)
        with pytest.raises(StorageError):
            store.append(None)
        with pytest.raises(StorageError):
            store.append_many([{}])
    with store.open(committed_size=67, writable=True), pytest.raises(StorageError):
        store.append({})
    assert path.read_bytes() == HEADER + b'{} {} '


def test_one_transfer(store, monkeypatch):
    calls = []
    original = BaseStore.append

    def capture(base, data):
        calls.append(bytes(data))
        return original(base, data)

    monkeypatch.setattr(BaseStore, "append", capture)
    with store.create():
        assert store.append_many([{}, None, {}]) == [(64, 2), (0, 0), (66, 2)]
    assert calls == [b"{}{}"]
