"""Catalog integration using real, test-prepared four-file collections."""

import json
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest

from vectorforge.catalog import catalog_manager as catalog
from vectorforge.catalog.catalog_manager import CatalogManager
from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import (
    CollectionExistsError, CollectionNotFoundError, CommitUncertainError,
    CorruptStorageError, StorageError, UnsupportedFormatError, ValidationError,
)
from vectorforge.core.models import CollectionSchema
from vectorforge.storage.metadata_store import MetadataStore
from vectorforge.storage.payload_store import PayloadStore
from vectorforge.storage.record_directory import RecordDirectory
from vectorforge.storage.vector_store import VectorStore

A = CollectionSchema(name="नदी", collection_id=UUID(int=123), dimensions=128,
                     metric=DistanceMetric.COSINE, created_at=datetime(2026, 1, 1, tzinfo=UTC),
                     embedding_model="survey", embedding_model_version="r2")
B = replace(A, name="images", collection_id=UUID(int=456), dimensions=384,
            metric=DistanceMetric.EUCLIDEAN, embedding_model=None, embedding_model_version=None)
EMPTY = dict(format_version=1, storage_generation=1, commit_sequence=0, committed_vector_rows=0,
             active_vector_count=0, directory_entries=0, payload_committed_bytes=64,
             metadata_committed_bytes=64, index=None)


@pytest.fixture
def config(tmp_path):
    return EngineConfig(data_root=tmp_path/"db")


def prepare(config, schema=A):
    """Only fixtures create collection files. The catalog receives the final UUID path."""
    folder = config.data_root/"collections"/str(schema.collection_id)
    storage = folder/"storage"/"generation_001"
    storage.mkdir(parents=True)
    (folder/"indexes").mkdir()
    data = asdict(schema)
    data.update(collection_id=str(schema.collection_id), created_at=schema.created_at.isoformat())
    (folder/"schema.json").write_text(json.dumps(data), encoding="utf8")
    (folder/"manifest.json").write_text(json.dumps(EMPTY), encoding="utf8")
    for cls in (VectorStore, PayloadStore, MetadataStore, RecordDirectory):
        with cls(config=EngineConfig(data_root=storage), schema=schema, generation=1).create() as store:
            store.flush_and_sync()
    return folder


def test_initialization(config):
    manager = CatalogManager(config)
    with pytest.raises(StorageError):
        manager.list_collections()
    with pytest.raises(CorruptStorageError):
        manager.open()
    assert not config.data_root.exists()
    assert manager.create().list_collections() == ()
    path = config.data_root/"catalog.json"
    assert json.loads(path.read_bytes()) == {"format_version": 1, "collections": {}}
    with pytest.raises(StorageError):
        manager.create()
    assert CatalogManager(config).open().orphan_directories() == ()


def test_registration_and_identity(config):
    manager = CatalogManager(config).create()
    other = CatalogManager(config).open()
    a = prepare(config)
    b = prepare(config, B)
    before = (a/"schema.json").read_bytes()
    assert set(manager.orphan_directories()) == {a, b}
    manager.register(A)
    assert manager.orphan_directories() == (b,)
    other.register(B)  # A stale writer must preserve the latest registry.
    assert manager.orphan_directories() == ()
    assert manager.open().list_collections() == (B, A)
    assert manager.lookup(A.name) == A and manager.lookup_uuid(B.collection_id) == B
    assert manager.collection_path(A.collection_id) == a
    assert manager.collection_path(B.collection_id) == b
    assert (a/"schema.json").read_bytes() == before
    assert manager.orphan_directories() == ()
    assert json.loads((config.data_root/"catalog.json").read_bytes()) == {
        "format_version": 1, "collections": {s.name: str(s.collection_id) for s in (A, B)}}
    with pytest.raises(CollectionNotFoundError):
        manager.lookup("unknown")
    with pytest.raises(CollectionNotFoundError):
        manager.lookup_uuid(UUID(int=777))


def test_isolated_roots(config):
    for root, schema in [(config.data_root, A), (config.data_root.parent/"two", replace(B, name=A.name))]:
        cfg = EngineConfig(data_root=root)
        owner = CatalogManager(cfg).create()
        prepare(cfg, schema)
        owner.register(schema)
        assert owner.lookup(A.name) == schema
    assert CatalogManager(config).open().lookup(A.name) == A


@pytest.mark.parametrize("duplicate", [A, replace(A, name="different"), replace(B, name=A.name)])
def test_conflicts(config, duplicate):
    owner = CatalogManager(config).create()
    prepare(config)
    owner.register(A)
    with pytest.raises(CollectionExistsError):
        owner.register(duplicate)
    assert owner.open().list_collections() == (A,)


@pytest.mark.parametrize("bad", ["", "  ", " x", "..", ".", "../x", r"..\x", "/tmp", "\x00", 123])
def test_invalid_names(config, bad):
    owner = CatalogManager(config).create()
    with pytest.raises(ValidationError):
        owner.register(replace(A, name=bad))
    with pytest.raises(ValidationError):
        owner.lookup(bad)
    assert owner.list_collections() == ()


@pytest.mark.parametrize("bad", ["../escape", "bad", str(A.collection_id), None, 7])
def test_invalid_uuid_argument(config, bad):
    owner = CatalogManager(config).create()
    with pytest.raises(ValidationError):
        owner.collection_path(bad)
    with pytest.raises(ValidationError):
        owner.register(replace(A, collection_id=bad))


@pytest.mark.parametrize("content", [
    b"", b"\xff", b"[1]", b"{}", b'{"format_version":true,"collections":{}}',
    b'{"format_version":1,"collections":[]}', b'{"format_version":1,"collections":{},"extra":1}',
    b'{"format_version":1,"collections":{},"collections":{}}',
    b'{"format_version":1,"collections":{"x":null,"x":"other"}}',
    b'{"format_version":1,"collections":{"x":NaN}}',
    b'{"format_version":1,"collections":{"x":"../escape"}}',
    b'{"format_version":1,"collections":{"x":false}}',
    b'{"format_version":1,"collections":{"x":"00000000000000000000000000000001"}}',
])
def test_corrupted_registry(config, content):
    owner = CatalogManager(config).create()
    path = config.data_root/"catalog.json"
    path.write_bytes(content)
    with pytest.raises(CorruptStorageError):
        owner.open()
    with pytest.raises(StorageError):
        owner.list_collections()
    assert path.read_bytes() == content


@pytest.mark.parametrize("part", ["catalog", "schema", "manifest"])
def test_bad_version(config, part):
    owner = CatalogManager(config).create()
    folder = prepare(config)
    owner.register(A)
    path = (config.data_root if part == "catalog" else folder)/(part+".json")
    obj = json.loads(path.read_bytes())
    obj["schema_version" if part == "schema" else "format_version"] = 2
    path.write_text(json.dumps(obj), encoding="utf8")
    with pytest.raises(UnsupportedFormatError):
        owner.open()


@pytest.mark.parametrize("part", ["schema.json", "manifest.json", "indexes", "storage",
                                  *["storage/generation_001/"+s+".vf"
                                    for s in ("vectors", "payloads", "metadata", "directory")]])
def test_missing_prerequisite(config, part):
    owner = CatalogManager(config).create()
    folder = prepare(config)
    target = folder/part
    target.rename(target.with_name("unavailable"))
    with pytest.raises(CorruptStorageError):
        owner.register(A)
    assert owner.open().list_collections() == ()
    assert owner.orphan_directories() == (folder,)


@pytest.mark.parametrize("change", [
    {"storage_generation": 2}, {"commit_sequence": False}, {"committed_vector_rows": 1},
    {"active_vector_count": 1}, {"metadata_committed_bytes": 63}, {"index": {}}, {"extra": 1},
])
def test_unready_manifest(config, change):
    owner = CatalogManager(config).create()
    folder = prepare(config)
    (folder/"manifest.json").write_text(json.dumps(EMPTY | change), encoding="utf8")
    with pytest.raises(CorruptStorageError):
        owner.register(A)
    assert owner.open().list_collections() == ()


@pytest.mark.parametrize("field,value", [
    ("collection_id", str(B.collection_id)), ("name", "different"), ("dimensions", 42),
    ("dtype", "float64"), ("metric", "invalid"), ("created_at", "2026-01-01"),
])
def test_inconsistent_schema(config, field, value):
    owner = CatalogManager(config).create()
    folder = prepare(config)
    owner.register(A)
    path = folder/"schema.json"
    path.write_text(json.dumps(json.loads(path.read_bytes()) | {field: value}), encoding="utf8")
    with pytest.raises(CorruptStorageError):
        owner.open()


@pytest.mark.parametrize("fault", ["short", "generation", "uuid", "tail"])
def test_file_readiness(config, fault):
    owner = CatalogManager(config).create()
    folder = prepare(config)
    path = folder/"storage/generation_001/vectors.vf"
    data = bytearray(path.read_bytes())
    if fault == "short":
        data.pop()
    elif fault == "tail":
        data.extend(b"extra")
    else:
        data[24 if fault == "generation" else 32] ^= 1
    path.write_bytes(data)
    with pytest.raises(CorruptStorageError):
        owner.register(A)
    assert owner.open().list_collections() == ()


def test_missing_registered_and_orphan(config):
    owner = CatalogManager(config).create()
    folder = prepare(config)
    owner.register(A)
    other = folder.with_name("staging-remnant")
    folder.rename(other)
    with pytest.raises(CorruptStorageError):
        owner.collection_path(A.collection_id)
    with pytest.raises(CorruptStorageError):
        owner.open()
    assert (other/"manifest.json").is_file()
    (config.data_root/"catalog.json").unlink()
    with pytest.raises(StorageError):
        owner.create()
    assert (other/"schema.json").is_file()


def test_invalidated_on_failed_registration_reload(config):
    owner = CatalogManager(config).create()
    folder = prepare(config)
    owner.register(A)
    prepare(config, B)
    (folder/"storage/generation_001/metadata.vf").unlink()
    with pytest.raises(CorruptStorageError):
        owner.register(B)
    with pytest.raises(StorageError):
        owner.lookup(A.name)
    assert json.loads((config.data_root/"catalog.json").read_bytes())["collections"] == {
        A.name: str(A.collection_id)}


def test_duplicate_persisted_uuid(config):
    owner = CatalogManager(config).create()
    prepare(config)
    owner.register(A)
    path = config.data_root/"catalog.json"
    doc = json.loads(path.read_bytes())
    doc["collections"][B.name] = str(A.collection_id)
    path.write_text(json.dumps(doc), encoding="utf8")
    with pytest.raises(CorruptStorageError, match="Duplicate collection UUID"):
        owner.open()


def test_registration_checks_immutable_schema(config):
    owner = CatalogManager(config).create()
    prepare(config)
    with pytest.raises(CorruptStorageError):
        owner.register(replace(A, metric=DistanceMetric.DOT_PRODUCT))
    assert owner.open().list_collections() == ()


@pytest.mark.parametrize("link", ["is_junction", "is_symlink"])
def test_reject_linked_folder(config, monkeypatch, link):
    owner = CatalogManager(config).create()
    folder = prepare(config)
    original = getattr(Path, link)
    monkeypatch.setattr(Path, link, lambda path: path == folder or original(path))
    with pytest.raises(CorruptStorageError):
        owner.register(A)
    with pytest.raises(CorruptStorageError):
        owner.orphan_directories()


def test_atomic_order(config, monkeypatch):
    owner = CatalogManager(config).create()
    prepare(config)
    path = config.data_root/"catalog.json"
    before = path.read_bytes()
    events = []
    original = catalog.os.replace
    sync = catalog.os.fsync

    def fsync(fd):
        assert path.read_bytes() == before
        assert json.loads(next(config.data_root.glob(".catalog-*.tmp")).read_bytes())["collections"]
        events.append("file")
        sync(fd)

    def publish(src, dst):
        assert Path(src).parent == dst.parent == config.data_root
        assert dst.read_bytes() == before
        original(src, dst)
        events.append("replace")

    monkeypatch.setattr(catalog.os, "fsync", fsync)
    monkeypatch.setattr(catalog.os, "replace", publish)
    monkeypatch.setattr(catalog, "_sync_parent", lambda root: events.append("parent"))
    owner.register(A)
    assert events == ["file", "replace", "parent"]
    assert owner.open().lookup(A.name) == A


@pytest.mark.parametrize("fault", ["dump", "fsync", "replace", "parent"])
def test_publication_failure(config, monkeypatch, fault):
    owner = CatalogManager(config).create()
    prepare(config)
    owner.register(A)
    orphan = prepare(config, B)
    path = config.data_root/"catalog.json"
    before = path.read_bytes()

    def fail(*args, **kwargs):
        raise OSError("simulated I/O failure")

    target, method = {"dump": (catalog.json, "dump"), "fsync": (catalog.os, "fsync"),
                      "replace": (catalog.os, "replace"), "parent": (catalog, "_sync_parent")}[fault]
    monkeypatch.setattr(target, method, fail)
    with pytest.raises(CommitUncertainError if fault == "parent" else StorageError):
        owner.register(B)
    assert not list(config.data_root.glob(".catalog-*.tmp"))
    if fault == "parent":
        with pytest.raises(StorageError):
            owner.lookup(A.name)
        assert owner.open().list_collections() == (B, A)
    else:
        assert path.read_bytes() == before
        assert owner.list_collections() == owner.open().list_collections() == (A,)
        assert owner.orphan_directories() == (orphan,)
