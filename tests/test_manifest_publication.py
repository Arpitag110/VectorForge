"""P05-T01 with real collection headers and independent committed byte fixtures."""

import os
import struct
from dataclasses import replace

import pytest

from vectorforge import VectorForge
from vectorforge.catalog import _json_file, manifest_manager
from vectorforge.catalog.manifest_manager import ManifestManager
from vectorforge.core.exceptions import (
    CommitUncertainError, CorruptStorageError, RecordNotFoundError, StorageError, ValidationError,
)
from vectorforge.core.models import CollectionManifest
from vectorforge.storage.file_header import FileKind

FIRST = CollectionManifest(commit_sequence=1, committed_vector_rows=1, active_vector_count=1,
                           directory_entries=1, payload_committed_bytes=65, metadata_committed_bytes=66)
SECOND = replace(FIRST, commit_sequence=2, committed_vector_rows=2, active_vector_count=2,
                 directory_entries=2, payload_committed_bytes=66, metadata_committed_bytes=68)
INDEX = dict(type="ivf", generation=1, built_for_commit=1, storage_generation=1)
FILES = {"vectors": 8, "payloads": 1, "metadata": 2, "directory": 64}


@pytest.fixture
def prepared(tmp_path):
    with VectorForge.open(tmp_path) as db:
        with db.create_collection("docs", 2, "cosine") as collection:
            schema = collection.schema
        folder = tmp_path / "collections" / str(schema.collection_id)
        storage = folder / "storage" / "generation_001"
        bodies = {
            "vectors": struct.pack("<4f", 1, 2, 3, 4),
            "payloads": b"ab",
            "metadata": b"{}{}",
            "directory": b"".join(struct.pack("<6QI12x", 90-i, i, 64+i, 1, 64+2*i, 2, 6)
                                  for i in range(2)),
        }
        for name, body in bodies.items():
            with (storage / f"{name}.vf").open("ab") as stream:
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
        yield ManifestManager(config=db.config, schema=schema), storage, db


def test_visibility_and_reload(prepared):
    manager, storage, db = prepared
    manager.publish_synced(FIRST)
    assert manager.validate_storage(manager.read()) == {
        FileKind[name.upper()]: width for name, width in FILES.items()}
    with db.get_collection("docs") as collection:
        record = collection.get(90)
        assert record.embedding.tolist() == [1, 2]
        assert record.payload == "a" and record.metadata == {}
        with pytest.raises(RecordNotFoundError):
            collection.get(89)
        reopened = ManifestManager(config=db.config, schema=collection.schema)
    assert reopened.read() == FIRST
    reopened.publish_synced(SECOND)
    assert manager.read() == SECOND
    assert not any(manager.validate_storage(SECOND).values())
    with db.get_collection("docs") as collection:
        assert collection.get(89).payload == "b"


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("damage", ["missing", "short", "generation", "uuid", "magic"])
def test_bad_storage_blocks_publication(prepared, name, damage):
    manager, storage, _ = prepared
    manager.publish_synced(FIRST)
    path = storage / f"{name}.vf"
    raw = bytearray(path.read_bytes())
    if damage == "missing":
        path.unlink()
    elif damage == "short":
        path.write_bytes(raw[:63 + FILES[name]])
    else:
        raw[{"magic": 0, "generation": 24, "uuid": 32}[damage]] ^= 2
        path.write_bytes(raw)
    before = {p: p.read_bytes() for p in storage.iterdir()}
    with pytest.raises(CorruptStorageError):
        manager.validate_storage(manager.read())
    with pytest.raises(CorruptStorageError):
        manager.publish_synced(SECOND)
    assert manager.read() == FIRST
    assert before == {p: p.read_bytes() for p in storage.iterdir()}


def test_wrong_dimensions(prepared):
    _, _, db = prepared
    with db.get_collection("docs") as collection:
        wrong = replace(collection.schema, dimensions=1)
    with pytest.raises(CorruptStorageError):
        ManifestManager(config=db.config, schema=wrong).publish_synced(FIRST)
    with pytest.raises(ValidationError):
        ManifestManager(config=db.config, schema=replace(wrong, dimensions=2**32))


@pytest.mark.parametrize("changes", [
    dict(commit_sequence=3), dict(active_vector_count=True), dict(directory_entries=1),
    dict(storage_generation=2), dict(metadata_committed_bytes=67), dict(payload_committed_bytes=64),
    dict(index=INDEX), dict(index=INDEX | {"built_for_commit": 2, "generation": 2}),
])
def test_index_and_data_transitions(prepared, changes):
    manager, _, _ = prepared
    manager.publish_synced(FIRST)
    indexed = replace(FIRST, index=INDEX)
    manager.publish_synced(indexed)
    with pytest.raises(ValidationError):
        manager.publish_synced(replace(SECOND, **changes))
    assert manager.read() == indexed
    manager.publish_synced(SECOND)
    assert manager.read().index is None


@pytest.mark.parametrize("stage", ["dump", "fsync", "replace", "lost", "parent"])
def test_synced_failure(prepared, monkeypatch, stage):
    manager, storage, _ = prepared
    manager.publish_synced(FIRST)
    move = os.replace

    def fail(*args, **kwargs):
        if stage == "lost":
            move(*args)
        raise OSError("injected failure")

    target, attr = {
        "dump": (_json_file.json, "dump"), "fsync": (os, "fsync"),
        "replace": (os, "replace"), "lost": (os, "replace"),
        "parent": (manifest_manager, "_sync_parent"),
    }[stage]
    monkeypatch.setattr(target, attr, fail)
    uncertain = stage in ("lost", "parent")
    with pytest.raises(StorageError) as error:
        manager.publish_synced(SECOND)
    assert isinstance(error.value, CommitUncertainError) == uncertain
    if uncertain:
        with pytest.raises(CommitUncertainError, match="reconcile"):
            manager.publish_synced(SECOND)
    assert manager.read() == (SECOND if uncertain else FIRST)
    assert not list(storage.parent.parent.glob(".manifest-*.tmp"))
