"""Database ownership and physical creation through the catalog publication boundary."""

import json
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from struct import unpack
from uuid import UUID

import pytest

from vectorforge import VectorForge, database
from vectorforge.catalog import catalog_manager
from vectorforge.catalog.manifest_manager import ManifestManager
from vectorforge.core.config import EngineConfig
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.exceptions import (
    CollectionExistsError, CollectionNotFoundError, CommitUncertainError, CorruptStorageError,
    StorageError, ValidationError,
)
from vectorforge.core.models import CollectionManifest

FILES = ("vectors.vf", "payloads.vf", "metadata.vf", "directory.vf")


def test_initialize_and_reopen(tmp_path):
    root = tmp_path/"new"/"db"
    config = EngineConfig(data_root=tmp_path/"other", block_rows=23)
    with VectorForge.open(root, config=config) as db:
        assert db.config.data_root == root and db.config.block_rows == 23
        assert not config.data_root.exists()
        assert db.list_collections() == db.orphan_directories() == ()
        assert json.loads((root/"catalog.json").read_bytes()) == {"format_version": 1, "collections": {}}
        assert (root/"collections").is_dir()
        with pytest.raises(CollectionNotFoundError):
            db.get_collection("missing")
    assert db.closed
    with VectorForge.open(config=db.config) as reopened:
        assert reopened.list_collections() == ()


def test_layout_and_discovery(tmp_path):
    with VectorForge.open(tmp_path) as db:
        docs = db.create_collection("नदी", 128, "cosine", embedding_model="research",
                                    embedding_model_version="v2")
        images = db.create_collection("images", 384, DistanceMetric.EUCLIDEAN,
                                      embedding_model="image-encoder")
        assert docs.collection_id != images.collection_id
        assert db.list_collections() == ("images", "नदी")
        with pytest.raises(FrozenInstanceError):
            docs.dimensions = 12
        before = (tmp_path/"catalog.json").read_bytes()
        assert json.loads(before)["collections"] == {
            s.name: str(s.collection_id) for s in (docs, images)}
        for schema in (docs.schema, images.schema):
            folder = tmp_path/"collections"/str(schema.collection_id)
            assert {p.name for p in folder.iterdir()} == {
                "schema.json", "storage", "indexes", "manifest.json"}
            assert not list((folder/"indexes").iterdir())
            raw = json.loads((folder/"schema.json").read_bytes())
            assert raw["collection_id"] == str(schema.collection_id)
            assert raw["embedding_model"] == schema.embedding_model
            assert raw["embedding_model_version"] == schema.embedding_model_version
            assert raw["created_at"] == schema.created_at.isoformat()
            assert ManifestManager(config=db.config, schema=schema).read() == CollectionManifest()
            for kind, name in enumerate(FILES, 1):
                header = (folder/"storage/generation_001"/name).read_bytes()
                assert unpack("<8sHHIIIQ16s16s", header) == (
                    b"VFORGE\0\0", 1, kind, 64, schema.dimensions if kind == 1 else 0,
                    (4, 1, 1, 64)[kind-1], 1, schema.collection_id.bytes, bytes(16))
    with VectorForge.open(tmp_path) as db:
        assert db.get_collection("नदी") == docs
        assert db.get_collection("images") == images
        assert db.orphan_directories() == ()
        assert (tmp_path/"catalog.json").read_bytes() == before


@pytest.mark.parametrize("changes", [
    dict(name="../outside"), dict(name=""), dict(name=r"a\b"), dict(name=" a"),
    dict(dimensions=0), dict(dimensions=True), dict(dimensions=2**32),
    dict(metric="invalid"), dict(dtype="float64"), dict(embedding_model=" "),
    dict(embedding_model_version="v1"),
])
def test_invalid_before_staging(tmp_path, changes):
    with VectorForge.open(tmp_path) as db:
        with pytest.raises(ValidationError):
            db.create_collection(**(dict(name="docs", dimensions=2, metric="dot_product") | changes))
        assert not list((tmp_path/"collections").iterdir())
        assert db.list_collections() == ()


@pytest.mark.parametrize("path", ["", " ", "a\x00b", 7])
def test_invalid_root(path):
    with pytest.raises(ValidationError):
        VectorForge.open(path)


def test_duplicate_name_and_uuid(tmp_path, monkeypatch):
    with VectorForge.open(tmp_path) as db:
        first = db.create_collection("a", 2, "dot_product")
        with pytest.raises(CollectionExistsError):
            db.create_collection("a", 3, "cosine")
        monkeypatch.setattr(database, "uuid4", lambda: first.collection_id)
        with pytest.raises(CollectionExistsError):
            db.create_collection("b", 3, "cosine")
        orphan = tmp_path/"collections"/str(UUID(int=123))
        orphan.mkdir()
        monkeypatch.setattr(database, "uuid4", lambda: UUID(int=123))
        with pytest.raises(CollectionExistsError):
            db.create_collection("b", 3, "cosine")
        assert db.orphan_directories() == (orphan,)
        assert db.list_collections() == ("a",)


def test_ownership_and_isolation(tmp_path):
    a, b = tmp_path/"a", tmp_path/"b"
    with VectorForge.open(a) as left, VectorForge.open(b) as right:
        with pytest.raises(StorageError, match="ownership"):
            VectorForge.open(a)
        first = left.create_collection("docs", 3, "cosine")
        second = right.create_collection("docs", 12, "euclidean")
        assert left.get_collection("docs") == first
        assert right.get_collection("docs") == second
    with VectorForge.open(a) as db:
        assert db.get_collection("docs") == first


def test_process_lock_and_abrupt_exit(tmp_path):
    program = """
import os, sys
from vectorforge import VectorForge
from vectorforge.core.exceptions import StorageError
try:
    db = VectorForge.open(sys.argv[1])
except StorageError as exc:
    if "ownership" not in str(exc):
        raise
    sys.exit(23)
db.create_collection("child", 3, "cosine")
os._exit(0)
"""
    command = [sys.executable, "-B", "-c", program, str(tmp_path)]
    with VectorForge.open(tmp_path) as db:
        assert subprocess.run(command, timeout=60).returncode == 23
        assert db.list_collections() == ()
    assert subprocess.run(command, timeout=60).returncode == 0
    with VectorForge.open(tmp_path) as db:
        assert db.list_collections() == ("child",)


def test_close_and_exception_cleanup(tmp_path):
    with pytest.raises(RuntimeError), VectorForge.open(tmp_path) as db:
        raise RuntimeError("caller failed")
    db.close()
    assert db.closed
    for call in (db.list_collections, db.orphan_directories, lambda: db.get_collection("a"),
                 lambda: db.create_collection("a", 3, "cosine"), db.__enter__):
        with pytest.raises(StorageError):
            call()
    with VectorForge.open(tmp_path) as other:
        assert not other.closed


@pytest.mark.parametrize("failure", ["schema", *FILES, "manifest", "rename", "catalog"])
def test_failed_creation(tmp_path, monkeypatch, failure):
    with VectorForge.open(tmp_path) as db:
        original = db.create_collection("old", 3, "cosine")
        before = (tmp_path/"catalog.json").read_bytes()

        def fail(*args, **kwargs):
            raise OSError("injected")

        targets = {"schema": (database, "publish"), "manifest": (ManifestManager, "create"),
                   "rename": (Path, "rename"), "catalog": (catalog_manager, "_publish")}
        for name, cls in zip(FILES, (database.VectorStore, database.PayloadStore,
                                     database.MetadataStore, database.RecordDirectory)):
            targets[name] = (cls, "flush_and_sync")
        with monkeypatch.context() as patch:
            patch.setattr(*targets[failure], fail)
            with pytest.raises(StorageError):
                db.create_collection("failed", 16, "euclidean")
        assert (tmp_path/"catalog.json").read_bytes() == before
        assert db.list_collections() == ("old",)
        assert db.get_collection("old") == original
        orphans = db.orphan_directories()
        assert len(orphans) == int(failure == "catalog")
        if orphans:
            assert (orphans[0]/"manifest.json").is_file()
    with VectorForge.open(tmp_path) as db:
        assert db.orphan_directories() == orphans
        assert db.list_collections() == ("old",)


def test_catalog_last_and_uncertain(tmp_path, monkeypatch):
    with VectorForge.open(tmp_path) as db:
        def fail_after_replace(parent):
            registered = json.loads((parent/"catalog.json").read_bytes())["collections"]
            folder = parent/"collections"/registered["ready"]
            assert (folder/"manifest.json").is_file()
            assert (folder/"schema.json").is_file()
            assert all((folder/"storage/generation_001"/name).stat().st_size == 64 for name in FILES)
            raise OSError("sync outcome unknown")

        monkeypatch.setattr(catalog_manager, "_sync_parent", fail_after_replace)
        with pytest.raises(CommitUncertainError):
            db.create_collection("ready", 3, "cosine")
        assert db.closed
    with VectorForge.open(tmp_path) as db:
        assert db.list_collections() == ("ready",)
        assert not db.orphan_directories()


@pytest.mark.parametrize("name", ["schema.json", "manifest.json", "catalog.json", *FILES])
@pytest.mark.parametrize("missing", [True, False])
def test_damaged_reopen_releases_ownership(tmp_path, name, missing):
    with VectorForge.open(tmp_path) as db:
        schema = db.create_collection("docs", 3, "cosine")
    folder = tmp_path/"collections"/str(schema.collection_id)
    parent = tmp_path if name == "catalog.json" else folder
    if name in FILES:
        parent = folder/"storage/generation_001"
    file = parent/name
    original = file.read_bytes()
    if missing:
        file.unlink()
    else:
        file.write_bytes(b"invalid")
    with pytest.raises(CorruptStorageError):
        VectorForge.open(tmp_path)
    assert not file.exists() if missing else file.read_bytes() == b"invalid"
    file.write_bytes(original)
    with VectorForge.open(tmp_path) as db:
        assert db.get_collection("docs") == schema
