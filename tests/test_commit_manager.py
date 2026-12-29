"""Real storage, isolated roots and deterministic failures at commit boundaries."""

import struct
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import numpy as np
import pytest

from vectorforge import VectorForge
from vectorforge.catalog import manifest_manager
from vectorforge.catalog.manifest_manager import ManifestManager
from vectorforge.consistency.commit_manager import CommitManager
from vectorforge.core.config import EngineConfig
from vectorforge.core.exceptions import (
    CommitUncertainError, CorruptStorageError, DuplicateIDError, StorageError, ValidationError,
)
from vectorforge.storage.binary_file import BinaryFile
from vectorforge.storage.metadata_store import MetadataStore
from vectorforge.storage.payload_store import PayloadStore
from vectorforge.storage.record_directory import RecordDirectory
from vectorforge.storage.vector_store import VectorStore


def row(key, **changes):
    return dict(vector_id=key, embedding=np.array([3, 4]), payload="水", metadata={"x": 1}) | changes


@pytest.fixture
def db(tmp_path):
    with VectorForge.open(tmp_path, config=EngineConfig(max_payload_bytes=16,
                                                       max_metadata_bytes=16)) as owner:
        owner.create_collection("docs", 2, "cosine")
        yield owner


def snapshot(collection):
    folder = collection._session.folder
    return {p.name: p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def fail(*args, **kwargs):
    raise StorageError("injected failure")


def test_commit_and_restart(tmp_path):
    with VectorForge.open(tmp_path) as owner:
        c = owner.create_collection("docs", 2, "cosine")
        alias = owner.get_collection("docs")
        initial = snapshot(c)
        writer = CommitManager(c)
        one = writer.commit([row(91)])
        assert (one.inserted_count, one.vector_ids, one.commit_sequence) == (1, (91,), 1)
        retained = c.get(91)
        result = writer.commit(iter([row(0, payload="", metadata={}),
                                     row(15, payload=None, metadata=None)]))
        assert (result.inserted_count, result.vector_ids, result.commit_sequence) == (2, (0, 15), 2)
        assert alias.count() == alias.committed_rows == alias.manifest.directory_entries == 3
        assert alias.manifest.payload_committed_bytes == 67
        assert alias.manifest.metadata_committed_bytes == 73
        assert alias.get(0).payload == "" and alias.get(0).metadata == {}
        assert alias.get(15).payload is alias.get(15).metadata is None
        files = snapshot(c)
        for name in initial:
            if name.endswith(".vf"):
                assert files[name][:64] == initial[name]
        assert files["directory.vf"][64:] == b"".join(struct.pack("<6QI12x", *entry) for entry in [
            (91, 0, 64, 3, 64, 7, 6), (0, 1, 67, 0, 71, 2, 6), (15, 2, 0, 0, 0, 0, 0)])
        assert files["payloads.vf"][64:] == "水".encode()
        assert files["metadata.vf"][64:] == b'{"x":1}{}'
        empty = writer.commit([])
        assert empty.inserted_count == 0 and empty.commit_sequence == 2
        assert snapshot(c) == files
    with VectorForge.open(tmp_path) as owner:
        c = owner.get_collection("docs")
        assert c.count() == 3 and c.manifest.commit_sequence == 2
        assert c.get(91).payload == "水" and c.get(91).metadata == {"x": 1}
        np.testing.assert_array_equal(retained.embedding, [3, 4])
        np.testing.assert_array_equal(c.get(91).embedding, [3, 4])
        with pytest.raises(StorageError):
            writer.commit([row(5)])


@pytest.mark.parametrize("bad", [
    row(1), row(2), row(True), row(3, embedding=[1]), row(3, embedding=["x", "y"]),
    row(3, embedding=[0, 0]), row(3, embedding=[np.nan, 1]), row(3, embedding=[1, np.inf]),
    row(3, payload=4), row(3, payload="水"*6), row(3, payload="\ud800"),
    row(3, metadata={"a": object()}), row(3, metadata={1: 2}), row(3, metadata={"x": "a"*16}),
])
def test_preflight(db, bad, monkeypatch):
    c = db.get_collection("docs")
    writer = CommitManager(c)
    writer.commit([row(1)])
    before = snapshot(c)
    monkeypatch.setattr(VectorStore, "append_rows", fail)
    with pytest.raises(DuplicateIDError if bad["vector_id"] is not True and
                       bad["vector_id"] in (1, 2) else ValidationError):
        writer.commit([row(2), bad])
    assert snapshot(c) == before and c.count() == 1


@pytest.mark.parametrize("component, method", [
    (VectorStore, "append_rows"), (PayloadStore, "append_many"),
    (MetadataStore, "append_many"), (RecordDirectory, "append_many"),
    (VectorStore, "flush_and_sync"), (PayloadStore, "flush_and_sync"),
    (MetadataStore, "flush_and_sync"), (RecordDirectory, "flush_and_sync"),
    (ManifestManager, "publish_synced"),
])
def test_definite_failure(db, component, method, monkeypatch):
    c = db.get_collection("docs")
    writer = CommitManager(c)
    writer.commit([row(1)])
    before = snapshot(c)
    with monkeypatch.context() as patch:
        patch.setattr(component, method, fail)
        with pytest.raises(StorageError, match="injected"):
            writer.commit([row(2), row(3)])
    assert snapshot(c) == before and c.get(1).metadata == {"x": 1}
    assert writer.commit([row(2)]).commit_sequence == 2


def test_failed_rollback(db, monkeypatch):
    c = db.get_collection("docs")
    monkeypatch.setattr(MetadataStore, "append_many", fail)
    monkeypatch.setattr(BinaryFile, "truncate", fail)
    with pytest.raises(StorageError, match="Recovery"):
        CommitManager(c).commit([row(1)])
    assert c.closed
    with pytest.raises(StorageError):
        c.count()
    reopened = db.get_collection("docs")
    assert reopened.count() == 0
    with pytest.raises(StorageError, match="tails"):
        CommitManager(reopened).commit([row(2)])


@pytest.mark.parametrize("stage", ["before", "parent", "refresh", "lost"])
def test_uncertain_or_published(db, stage, monkeypatch):
    c = db.get_collection("docs")
    writer = CommitManager(c)
    writer.commit([row(1)])
    original = ManifestManager.publish_synced

    def uncertain(manager, state):
        if stage == "lost":
            original(manager, state)
            raise StorageError("lost acknowledgement")
        raise CommitUncertainError("unknown")

    def parent(path):
        raise OSError("parent sync failed")

    with monkeypatch.context() as patch:
        if stage == "parent":
            patch.setattr(manifest_manager, "_sync_parent", parent)
        elif stage == "refresh":
            patch.setattr(c._session, "load_snapshot", fail)
        else:
            patch.setattr(ManifestManager, "publish_synced", uncertain)
        patch.setattr(BinaryFile, "truncate", fail)
        with pytest.raises(CommitUncertainError):
            writer.commit([row(2)])
    assert c.closed
    with pytest.raises(StorageError):
        writer.commit([row(2)])
    reopened = db.get_collection("docs")
    assert reopened.count() == (1 if stage == "before" else 2)
    assert reopened.stats().physical_bytes == 256 + 2*(8+3+7+64)
    if stage != "before":
        assert reopened.get(2).payload == "水"


def test_index_invalidation(db):
    c = db.get_collection("docs")
    CommitManager(c).commit([row(1)])
    manager = ManifestManager(config=db.config, schema=c.schema)
    manager.publish_synced(replace(c.manifest, index=dict(
        type="ivf", generation=1, storage_generation=1, built_for_commit=1)))
    with pytest.raises(StorageError, match="Stale"):
        CommitManager(c).commit([row(2)])
    c.close()
    c = db.get_collection("docs")
    CommitManager(c).commit([row(2)])
    assert c.manifest.index is None and manager.read() == c.manifest


def test_read_waits_for_publication(db, monkeypatch):
    c = db.get_collection("docs")
    waiting, resume, started = Event(), Event(), Event()
    original = ManifestManager.publish_synced

    def pause(manager, state):
        waiting.set()
        assert resume.wait(10)
        original(manager, state)

    def read():
        started.set()
        return c.count()

    monkeypatch.setattr(ManifestManager, "publish_synced", pause)
    with ThreadPoolExecutor(2) as pool:
        future = pool.submit(CommitManager(c).commit, [row(1), row(2)])
        try:
            assert waiting.wait(10)
            reader = pool.submit(read)
            assert started.wait(10) and not reader.done()
        finally:
            resume.set()
        assert future.result().inserted_count == reader.result() == 2


def test_corrupt_storage_prevents_append(db, monkeypatch):
    c = db.get_collection("docs")
    writer = CommitManager(c)
    writer.commit([row(1)])
    path = c._session.folder / "storage/generation_001/metadata.vf"
    with path.open("r+b") as stream:
        stream.truncate(65)
    before = snapshot(c)
    monkeypatch.setattr(VectorStore, "append_rows", fail)
    with pytest.raises(CorruptStorageError):
        writer.commit([row(2)])
    assert snapshot(c) == before


def test_partial_append_rollback(db, monkeypatch):
    c = db.get_collection("docs")
    writer = CommitManager(c)
    writer.commit([row(1)])
    before = snapshot(c)
    append = BinaryFile.append

    def partial(file, data):
        append(file, memoryview(data).cast("B")[:3])
        raise StorageError("partial transfer")

    monkeypatch.setattr(BinaryFile, "append", partial)
    with pytest.raises(StorageError, match="partial transfer"):
        writer.commit([row(2)])
    assert snapshot(c) == before and c.count() == 1


def test_sync_before_publication(db, monkeypatch):
    c = db.get_collection("docs")
    events = []
    stores = (VectorStore, PayloadStore, MetadataStore, RecordDirectory)
    sync = {cls: cls.flush_and_sync for cls in stores}
    publish = ManifestManager.publish_synced

    def synced(store):
        sync[type(store)](store)
        events.append(type(store))

    def checked(manager, state):
        assert events == list(stores)
        publish(manager, state)
        events.append("published")

    for cls in stores:
        monkeypatch.setattr(cls, "flush_and_sync", synced)
    monkeypatch.setattr(ManifestManager, "publish_synced", checked)
    CommitManager(c).commit([row(1)])
    assert events[-1] == "published"


def test_two_writers_share_lock(db):
    c = db.get_collection("docs")
    with ThreadPoolExecutor(2) as pool:
        tasks = [pool.submit(CommitManager(c).commit, [row(key)]) for key in (1, 2)]
        assert sorted(task.result().commit_sequence for task in tasks) == [1, 2]
    assert c.count() == 2
    assert [c.get(i).vector_id for i in (1, 2)] == [1, 2]
