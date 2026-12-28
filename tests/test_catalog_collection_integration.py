"""P04-T05. Test-owned boundaries over real registered collection files."""

import json
import os
from contextlib import ExitStack
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from struct import pack

import numpy as np
import pytest

from vectorforge import VectorForge, database
from vectorforge.catalog import _json_file, catalog_manager
from vectorforge.catalog.manifest_manager import ManifestManager
from vectorforge.core.config import EngineConfig
from vectorforge.core.exceptions import (
    CollectionExistsError, CollectionNotFoundError, CommitUncertainError, CorruptStorageError, RecordNotFoundError,
    StorageError, ValidationError,
)
from vectorforge.core.models import CollectionManifest, RecordLocation
from vectorforge.storage.metadata_store import MetadataStore
from vectorforge.storage.payload_store import PayloadStore
from vectorforge.storage.record_directory import DirectoryLimits, RecordDirectory
from vectorforge.storage.vector_store import VectorStore


def fail_replace(monkeypatch, filename):
    """Fail only at the selected rename, after real serialization and fsync."""
    original = os.replace

    def replace_file(src, dst):
        if Path(dst).name == filename:
            raise OSError("simulated publication failure")
        original(src, dst)

    monkeypatch.setattr(_json_file.os, "replace", replace_file)


def test_first_catalog_failure_is_retryable(tmp_path, monkeypatch):
    root = tmp_path/"new"
    with monkeypatch.context() as patch:
        fail_replace(patch, "catalog.json")
        with pytest.raises(StorageError):
            VectorForge.open(root)
    assert not (root/"catalog.json").exists()
    with VectorForge.open(root) as db:
        assert db.list_collections() == ()


def test_prior_empty_layout_survives_failed_create(tmp_path, monkeypatch):
    folder = tmp_path/"collections"
    folder.mkdir()
    fail_replace(monkeypatch, "catalog.json")
    with pytest.raises(StorageError):
        catalog_manager.CatalogManager(EngineConfig(data_root=tmp_path)).create()
    assert folder.is_dir()
    with pytest.raises(CorruptStorageError):
        VectorForge.open(tmp_path)


def test_uncertain_first_publication_preserves_layout(tmp_path, monkeypatch):
    def fail_after_replace(parent):
        raise OSError("directory sync failed")

    monkeypatch.setattr(catalog_manager, "_sync_parent", fail_after_replace)
    with pytest.raises(CommitUncertainError):
        VectorForge.open(tmp_path)
    assert (tmp_path/"collections").is_dir()
    assert (tmp_path/"catalog.json").is_file()
    with VectorForge.open(tmp_path) as db:
        assert db.list_collections() == ()


FILES = ("vectors.vf", "payloads.vf", "metadata.vf", "directory.vf")
IDS = (2**64-1, 0, 105)


def seed(db, name="river", dims=3, metric="cosine", base=1):
    """Stage four rows through storage, then select only three in a fixture manifest."""
    with db.create_collection(name, dims, metric, embedding_model=f"model-{dims}") as empty:
        schema = empty.schema
        folder = db.config.data_root/"collections"/str(schema.collection_id)
        assert empty.manifest == CollectionManifest()
        assert empty.stats().physical_bytes == 256
    storage = folder/"storage/generation_001"
    config = replace(db.config, data_root=storage)
    vectors = [[base + row + col/4 for col in range(dims)] for row in range(4)]
    text = f"{name}\r\n नदी में पानी है। 🌊\n水"
    metadata = {"doc": name, "pages": [base, None], "source": {"verified": True}}
    texts = [text, None, "", "tail"]
    objects = [metadata, None, {}, {"pending": True}]
    expected_p = text.encode("utf-8")
    expected_m = json.dumps(metadata, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with ExitStack() as stack:
        def store(cls, **kwargs):
            handle = cls(config=config, schema=schema, generation=1)
            return stack.enter_context(handle.open(writable=True, **kwargs))

        v = store(VectorStore, committed_rows=0)
        p = store(PayloadStore, committed_size=64)
        m = store(MetadataStore, committed_size=64)
        d = store(RecordDirectory, entry_count=0,
                  limits=DirectoryLimits(vector_rows=0, payload_size=64, metadata_size=64))
        assert v.append_rows(vectors) == 0
        ps, ms = p.append_many(texts), m.append_many(objects)
        locations = []
        for i, key in enumerate((*IDS, 99)):
            locations.append(RecordLocation(
                vector_id=key, vector_row=i, payload_offset=ps[i][0], payload_length=ps[i][1],
                metadata_offset=ms[i][0], metadata_length=ms[i][1], flags=0 if i == 1 else 6))
        d.append_many([locations[i] for i in (2, 0, 1, 3)], limits=DirectoryLimits(
            vector_rows=4, payload_size=p.physical_size(), metadata_size=m.physical_size()))
        for handle in (v, p, m, d):
            handle.flush_and_sync()

    # Compute visibility from independent input bytes, never from physical EOF.
    state = CollectionManifest(commit_sequence=1, committed_vector_rows=3, active_vector_count=3,
                               directory_entries=3, payload_committed_bytes=64+len(expected_p),
                               metadata_committed_bytes=66+len(expected_m))
    ManifestManager(config=db.config, schema=schema).publish_atomic(state)
    assert (storage/"payloads.vf").read_bytes()[64:] == expected_p + b"tail"
    assert (storage/"metadata.vf").read_bytes()[64:] == expected_m + b'{}{"pending":true}'
    assert (storage/"directory.vf").read_bytes()[64:128] == pack(
        "<6QI12x", 105, 2, 64+len(expected_p), 0, 64+len(expected_m), 2, 6)
    return folder, schema, vectors[:3], texts[:3], objects[:3]


def verify(handle, expected):
    _, schema, vectors, texts, objects = expected
    assert handle.schema == schema
    assert handle.committed_rows == handle.count() == 3
    assert handle.stats().physical_bytes > handle.stats().committed_bytes
    for i in (1, 2, 0):
        record = handle.get(IDS[i])
        assert record.vector_id == IDS[i]
        np.testing.assert_array_equal(record.embedding, vectors[i])
        assert record.payload == texts[i] and record.metadata == objects[i]
    with pytest.raises(RecordNotFoundError):
        handle.get(99)
    # Inspect the actual bound reader without introducing a public scan method.
    blocks = list(handle._session.blocks.iter_blocks())
    assert [b.vector_ids.tolist() for b in blocks] == [list(IDS[:2]), [105]]
    np.testing.assert_array_equal(np.vstack([b.vectors for b in blocks]), vectors)
    with pytest.raises(ValidationError):
        list(handle._session.blocks.iter_candidates([3]))
    with pytest.raises(ValidationError):
        handle._session.mapper.read_row(3)


def snapshot(root):
    return {f.relative_to(root): f.read_bytes() for f in root.rglob("*")
            if f.is_file() and f.name != ".vectorforge.lock"}


def test_two_populated_collections(tmp_path):
    cfg = EngineConfig(data_root=tmp_path/"db", block_rows=2)
    with VectorForge.open(config=cfg) as db:
        assert db.list_collections() == ()
        first = seed(db)
        second = seed(db, "images", 128, "euclidean", 40)
        assert first[1].collection_id != second[1].collection_id
        assert db.list_collections() == ("images", "river")
        assert db.orphan_directories() == ()
        before = snapshot(cfg.data_root)
    for _ in range(2):
        with VectorForge.open(config=cfg) as db:
            left, right = db.get_collection("river"), db.get_collection("images")
            verify(left, first)
            verify(right, second)
            with pytest.raises(FrozenInstanceError):
                left.schema.dimensions = 5
            record = left.get(IDS[0])
            record.metadata["pages"].clear()
            left.close()
            with pytest.raises(StorageError):
                left.get(0)
            assert right.get(IDS[0]).metadata == second[4][0]
            reopened = db.get_collection("river")
            assert reopened is not left
            verify(reopened, first)
            with pytest.raises(StorageError):
                VectorForge.open(config=cfg)
        assert reopened.closed and right.closed
        with pytest.raises(StorageError):
            db.get_collection("river")
        with pytest.raises(StorageError):
            right.count()
        np.testing.assert_array_equal(record.embedding, first[2][0])
        assert record.payload == first[3][0]
        assert snapshot(cfg.data_root) == before


@pytest.mark.parametrize("fault", ["name", "uuid", "invalid"])
def test_rejected_creation_preserves_populated_database(tmp_path, monkeypatch, fault):
    with VectorForge.open(tmp_path) as db:
        _, schema, *_ = seed(db)
        before = snapshot(tmp_path)
        if fault == "uuid":
            monkeypatch.setattr(database, "uuid4", lambda: schema.collection_id)
        with pytest.raises(ValidationError if fault == "invalid" else CollectionExistsError):
            db.create_collection("river" if fault == "name" else "new",
                                 0 if fault == "invalid" else 8, "cosine")
        assert snapshot(tmp_path) == before
        assert db.get_collection("river").count() == 3


@pytest.mark.parametrize("filename", ["schema.json", "manifest.json", "catalog.json"])
def test_failed_publication_preserves_prior_state(tmp_path, monkeypatch, filename):
    cfg = EngineConfig(data_root=tmp_path, block_rows=2)
    with VectorForge.open(config=cfg) as db:
        expected = seed(db)
        old = db.get_collection("river")
        before = snapshot(tmp_path)
        with monkeypatch.context() as patch:
            fail_replace(patch, filename)
            with pytest.raises(StorageError):
                db.create_collection("failed", 5, "dot_product")
        assert all((tmp_path/path).read_bytes() == data for path, data in before.items())
        assert not list(tmp_path.rglob("*.tmp"))
        assert not list((tmp_path/"collections").glob(".staging-*"))
        assert db.list_collections() == ("river",)
        with pytest.raises(CollectionNotFoundError):
            db.get_collection("failed")
        verify(old, expected)
        orphans = db.orphan_directories()
        assert len(orphans) == int(filename == "catalog.json")
        if orphans:
            assert (orphans[0]/"manifest.json").is_file()
    with VectorForge.open(config=cfg) as db:
        assert db.orphan_directories() == orphans
        verify(db.get_collection("river"), expected)


def test_existing_manifest_failed_replace(tmp_path, monkeypatch):
    cfg = EngineConfig(data_root=tmp_path, block_rows=2)
    with VectorForge.open(config=cfg) as db:
        expected = seed(db)
        manager = ManifestManager(config=cfg, schema=expected[1])
        current = manager.read()
        before = snapshot(tmp_path)
        fail_replace(monkeypatch, "manifest.json")
        with pytest.raises(StorageError):
            manager.publish_atomic(replace(current, commit_sequence=2, committed_vector_rows=4,
                                           active_vector_count=4, directory_entries=4,
                                           payload_committed_bytes=current.payload_committed_bytes+4,
                                           metadata_committed_bytes=current.metadata_committed_bytes+16))
        assert snapshot(tmp_path) == before
        assert manager.read() == current
    with VectorForge.open(config=cfg) as db:
        verify(db.get_collection("river"), expected)


@pytest.mark.parametrize("filename", FILES)
@pytest.mark.parametrize("fault", ["missing", "uuid", "generation", "truncated"])
def test_corrupt_registered_storage(tmp_path, filename, fault):
    with VectorForge.open(tmp_path) as db:
        folder, *_ = seed(db)
    path = folder/"storage/generation_001"/filename
    good = path.read_bytes()
    if fault == "missing":
        path.unlink()
    elif fault == "truncated":
        path.write_bytes(good[:64])
    else:
        data = bytearray(good)
        data[32 if fault == "uuid" else 24] ^= 1
        path.write_bytes(data)
    before = snapshot(tmp_path)
    with pytest.raises(CorruptStorageError):
        VectorForge.open(tmp_path)
    assert snapshot(tmp_path) == before
    path.write_bytes(good)
    with VectorForge.open(tmp_path) as db:
        assert db.get_collection("river").count() == 3


@pytest.mark.parametrize("fault", ["catalog", "identity", "manifest", "counts", "length", "directory"])
def test_invalid_registration_or_manifest(tmp_path, fault):
    with VectorForge.open(tmp_path) as db:
        folder, *_ = seed(db)
    if fault == "directory":
        folder.rename(folder.with_name("unregistered"))
    else:
        path = tmp_path/"catalog.json" if fault in ("catalog", "identity") else folder/"manifest.json"
        data = json.loads(path.read_bytes())
        if fault in ("catalog", "manifest"):
            path.write_bytes(b'{"format_version":1,')
        else:
            if fault == "identity":
                data["collections"]["other"] = data["collections"].pop("river")
            elif fault == "counts":
                data["active_vector_count"] = 2
            else:
                data["metadata_committed_bytes"] += 999
            path.write_text(json.dumps(data), encoding="utf8")
    before = snapshot(tmp_path)
    with pytest.raises(CorruptStorageError):
        VectorForge.open(tmp_path)
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("offset", [8, 16, 32])
def test_directory_reference_to_invisible_data(tmp_path, offset):
    with VectorForge.open(tmp_path) as db:
        folder, *_ = seed(db)
    directory = folder/"storage/generation_001/directory.vf"
    state = json.loads((folder/"manifest.json").read_bytes())
    invalid = {8: 3, 16: state["payload_committed_bytes"]+1, 32: state["metadata_committed_bytes"]}
    with directory.open("r+b") as stream:
        stream.seek(64+offset)
        stream.write(pack("<Q", invalid[offset]))
    before = snapshot(tmp_path)
    with VectorForge.open(tmp_path) as db:
        with pytest.raises(CorruptStorageError):
            db.get_collection("river")
        assert db.list_collections() == ("river",)
    assert snapshot(tmp_path) == before
    directory.rename(directory.with_suffix(".released"))
