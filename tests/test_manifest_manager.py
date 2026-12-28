"""Manifest format, publication boundaries and real catalog interoperability."""

import json
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest

from vectorforge.catalog import _json_file, manifest_manager
from vectorforge.catalog.catalog_manager import CatalogManager
from vectorforge.catalog.manifest_manager import ManifestManager
from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric, IndexType
from vectorforge.core.exceptions import (
    CommitUncertainError, CorruptStorageError, StorageError, UnsupportedFormatError, ValidationError,
)
from vectorforge.core.models import CollectionManifest, CollectionSchema
from vectorforge.storage.file_header import FileKind
from vectorforge.storage.metadata_store import MetadataStore
from vectorforge.storage.payload_store import PayloadStore
from vectorforge.storage.record_directory import RecordDirectory
from vectorforge.storage.vector_store import VectorStore

SCHEMA = CollectionSchema(collection_id=UUID(int=42), name="docs", dimensions=3,
                          metric=DistanceMetric.COSINE, created_at=datetime(2026, 1, 1, tzinfo=UTC))
EMPTY = dict(format_version=1, storage_generation=1, commit_sequence=0, committed_vector_rows=0,
             active_vector_count=0, directory_entries=0, payload_committed_bytes=64,
             metadata_committed_bytes=64, index=None)
NEXT = CollectionManifest(commit_sequence=1, committed_vector_rows=3, active_vector_count=3,
                          directory_entries=3, payload_committed_bytes=79, metadata_committed_bytes=66)
INDEX = dict(type="ivf", generation=7, built_for_commit=1, storage_generation=1)
MAX_END = 2**63 - 1


@pytest.fixture
def config(tmp_path):
    return EngineConfig(data_root=tmp_path)


@pytest.fixture
def path(config):
    folder = config.data_root/"collections"/str(SCHEMA.collection_id)
    folder.mkdir(parents=True)
    return folder/"manifest.json"


@pytest.fixture
def manager(config):
    return ManifestManager(config=config, schema=SCHEMA)


def test_create_reopen(config, path, manager):
    with pytest.raises(CorruptStorageError):
        manager.read()
    with pytest.raises(CorruptStorageError):
        manager.publish_atomic(NEXT)
    assert not path.exists()
    state = manager.create()
    assert state == CollectionManifest(**EMPTY)
    assert json.loads(path.read_bytes()) == EMPTY
    assert path.read_bytes() == manager.serialize(state)
    assert set(manager.expected_lengths(state).values()) == {64}
    with pytest.raises(StorageError):
        manager.create()
    manager.publish_atomic(NEXT)
    assert ManifestManager(config=config, schema=SCHEMA).read() == NEXT


@pytest.mark.parametrize("field", sorted(EMPTY.keys() - {"index"}))
@pytest.mark.parametrize("value", [True, False, -1, 2**64, 1.0, None, "1"])
def test_counter_types_and_ranges(manager, field, value):
    invalid = EMPTY | {field: value}
    with pytest.raises(ValidationError):
        manager.serialize(CollectionManifest(**invalid))
    with pytest.raises(CorruptStorageError):
        manager.deserialize(json.dumps(invalid).encode())


@pytest.mark.parametrize("changes", [
    dict(storage_generation=0), dict(payload_committed_bytes=63), dict(metadata_committed_bytes=63),
    dict(metadata_committed_bytes=65), dict(metadata_committed_bytes=2**63),
    dict(payload_committed_bytes=2**63), dict(active_vector_count=4), dict(active_vector_count=2),
    dict(directory_entries=2), dict(directory_entries=4), dict(committed_vector_rows=4),
    dict(commit_sequence=0),
])
def test_inconsistent(manager, changes):
    with pytest.raises(ValidationError):
        manager.validate(replace(NEXT, **changes))


@pytest.mark.parametrize("changes", [
    dict(storage_generation=2), dict(commit_sequence=1), dict(payload_committed_bytes=65),
    dict(metadata_committed_bytes=66), dict(index=INDEX),
])
def test_initial_invariants(manager, changes):
    with pytest.raises(ValidationError):
        manager.validate(CollectionManifest(**changes))


def test_lengths_and_versions(manager, path):
    assert manager.expected_lengths(NEXT) == {
        FileKind.VECTORS: 100, FileKind.DIRECTORY: 256, FileKind.PAYLOADS: 79, FileKind.METADATA: 66}
    state = replace(NEXT, commit_sequence=2**64-1, storage_generation=2**64-1,
                    payload_committed_bytes=MAX_END, metadata_committed_bytes=MAX_END)
    assert manager.deserialize(manager.serialize(state)) == state
    path.write_text(json.dumps(EMPTY | {"format_version": 2}), encoding="utf8")
    with pytest.raises(UnsupportedFormatError):
        manager.read()


@pytest.mark.parametrize("dims,width,kind", [(3, 64, FileKind.DIRECTORY), (128, 512, FileKind.VECTORS)])
def test_checked_arithmetic(config, dims, width, kind):
    owner = ManifestManager(config=config, schema=replace(SCHEMA, dimensions=dims))
    limit = (MAX_END-64)//width

    def state(count):
        return replace(NEXT, committed_vector_rows=count, active_vector_count=count,
                       directory_entries=count)

    assert owner.expected_lengths(state(limit))[kind] == 64 + limit*width
    with pytest.raises(ValidationError):
        owner.expected_lengths(state(limit+1))


def test_descriptor(manager, path):
    state = replace(NEXT, index=INDEX)
    raw = manager.serialize(state)
    assert json.loads(raw)["index"] == INDEX
    restored = manager.deserialize(raw)
    assert restored.index["type"] is IndexType.IVF
    with pytest.raises(TypeError):
        restored.index["generation"] = 3
    assert restored == state and not path.exists()


def test_unknown_version_precedes_field_layout(manager):
    with pytest.raises(UnsupportedFormatError):
        manager.deserialize(b'{"format_version":2,"new_layout":true}')


def test_descriptor_does_not_advance_data_sequence(manager, path):
    manager.create()
    manager.publish_atomic(NEXT)
    indexed = replace(NEXT, index=INDEX)
    manager.publish_atomic(indexed)
    with pytest.raises(ValidationError):
        manager.publish_atomic(replace(NEXT, index=INDEX | {"generation": 6}))
    assert manager.read() == indexed
    assert manager.read().commit_sequence == NEXT.commit_sequence


@pytest.mark.parametrize("index", [
    [], "ivf", {}, False, INDEX | {"extra": True}, INDEX | {"type": "hnsw"},
    INDEX | {"generation": 0}, INDEX | {"generation": 2**64}, INDEX | {"generation": True},
    INDEX | {"storage_generation": 2}, INDEX | {"storage_generation": True},
    INDEX | {"built_for_commit": False}, INDEX | {"built_for_commit": 0},
    INDEX | {"built_for_commit": 2}, {k:v for k,v in INDEX.items() if k != "generation"},
])
def test_bad_descriptor(manager, index):
    with pytest.raises(CorruptStorageError):
        manager.deserialize(json.dumps(asdict(NEXT) | {"index": index}).encode())


@pytest.mark.parametrize("raw", [
    b"", b"\xff", b"[]", b"{}", b"null", b'{"index":NaN}', b'{"index":Infinity}',
    json.dumps(EMPTY | {"extra": 1}).encode(), json.dumps(EMPTY).encode()[:-1] + b',"index":null}',
    json.dumps({k:v for k,v in EMPTY.items() if k != "index"}).encode(),
])
def test_corrupt_never_reset(manager, path, raw):
    path.write_bytes(raw)
    with pytest.raises(CorruptStorageError):
        manager.read()
    with pytest.raises(StorageError):
        manager.create()
    with pytest.raises(CorruptStorageError):
        manager.publish_atomic(NEXT)
    assert path.read_bytes() == raw


@pytest.mark.parametrize("phase", ["temporary", "dump", "sync", "replace"])
def test_definite_failure(manager, path, monkeypatch, phase):
    manager.create()
    old = path.read_bytes()

    def fail(*args, **kwargs):
        raise OSError("simulated failure")

    obj, name = {"temporary": (_json_file, "NamedTemporaryFile"), "dump": (json, "dump"),
                 "sync": (_json_file.os, "fsync"), "replace": (_json_file.os, "replace")}[phase]
    monkeypatch.setattr(obj, name, fail)
    with pytest.raises(StorageError):
        manager.publish_atomic(NEXT)
    assert path.read_bytes() == old
    assert manager.read() == CollectionManifest()
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("phase", ["replace", "parent"])
def test_uncertain_outcome(manager, path, monkeypatch, phase):
    manager.create()
    original = _json_file.os.replace

    def replace_then_fail(src, dst):
        original(src, dst)
        raise OSError("lost confirmation")

    def sync_failure(folder):
        raise OSError("directory sync failed")

    if phase == "replace":
        monkeypatch.setattr(_json_file.os, "replace", replace_then_fail)
    else:
        monkeypatch.setattr(manifest_manager, "_sync_parent", sync_failure)
    with pytest.raises(CommitUncertainError):
        manager.publish_atomic(NEXT)
    with pytest.raises(CommitUncertainError):
        manager.publish_atomic(NEXT)
    assert manager.read() == NEXT
    assert list(path.parent.iterdir()) == [path]


def test_publication_order(manager, path, monkeypatch):
    manager.create()
    old = path.read_bytes()
    ops = []
    sync, move = _json_file.os.fsync, _json_file.os.replace

    def fsync(fd):
        assert path.read_bytes() == old
        assert next(path.parent.glob(".manifest-*.tmp")).read_bytes() == manager.serialize(NEXT)
        ops.append("sync")
        sync(fd)

    def publish(src, dst):
        assert Path(src).parent == dst.parent == path.parent
        assert path.read_bytes() == old
        move(src, dst)
        ops.append("replace")

    monkeypatch.setattr(_json_file.os, "fsync", fsync)
    monkeypatch.setattr(_json_file.os, "replace", publish)
    monkeypatch.setattr(manifest_manager, "_sync_parent", lambda folder: ops.append(folder))
    manager.publish_atomic(NEXT)
    assert ops == ["sync", "replace", path.parent]


@pytest.mark.parametrize("state", [
    CollectionManifest(), replace(NEXT, commit_sequence=3), replace(NEXT, storage_generation=2),
    replace(NEXT, payload_committed_bytes=80), replace(NEXT, commit_sequence=2),
    replace(NEXT, commit_sequence=2, active_vector_count=4, directory_entries=4,
            committed_vector_rows=4, metadata_committed_bytes=64),
])
def test_reject_invalid_transition(manager, path, state):
    manager.create()
    manager.publish_atomic(NEXT)
    with pytest.raises(ValidationError):
        manager.publish_atomic(state)
    assert manager.read() == NEXT


def test_catalog_storage_interop(config, manager):
    catalog = CatalogManager(config).create()
    folder = config.data_root/"collections"/str(SCHEMA.collection_id)
    storage = folder/"storage/generation_001"
    storage.mkdir(parents=True)
    (folder/"indexes").mkdir()
    schema = asdict(SCHEMA)
    schema.update(collection_id=str(SCHEMA.collection_id), created_at=SCHEMA.created_at.isoformat())
    (folder/"schema.json").write_text(json.dumps(schema), encoding="utf8")
    opts = dict(config=EngineConfig(data_root=storage), schema=SCHEMA, generation=1)
    for cls in (VectorStore, PayloadStore, MetadataStore, RecordDirectory):
        with cls(**opts).create() as handle:
            handle.flush_and_sync()
    manager.create()
    catalog.register(SCHEMA)
    with VectorStore(**opts).open(committed_rows=0, writable=True) as vectors:
        vectors.append([1, 2, 3])
        assert vectors.physical_size() == 76
        assert manager.expected_lengths(manager.read())[FileKind.VECTORS] == 64
    assert catalog.open().lookup(SCHEMA.name) == SCHEMA
    # A valid logical snapshot still requires sufficient physical bytes on catalog open.
    manager.publish_atomic(NEXT)
    with pytest.raises(CorruptStorageError):
        catalog.open()
