"""Collection reads using test-owned, explicitly bounded four-file fixtures."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from struct import pack
from threading import Event

import numpy as np
import pytest

from vectorforge import VectorForge
from vectorforge.collection import Collection, CollectionStats
from vectorforge.core.exceptions import CorruptStorageError, RecordNotFoundError, StorageError, ValidationError
from vectorforge.core.models import CollectionManifest, VectorRecord
from vectorforge.memory.memory_mapper import MemoryMapper

MAX = 2**64 - 1
FILES = ("vectors.vf", "payloads.vf", "metadata.vf", "directory.vf")
TEXT = "  नदी 🌊\nThe river flows north.\r\n水"
META = {"source": {"pages": [2, 4], "title": "नदी"}, "checked": True, "note": None}


def fixture_files(db, name="docs", dims=3, offset=0):
    """Install independent body bytes after releasing the empty collection.

    Row order differs from directory order. The fourth row and all suffixes
    intentionally lie outside the snapshot. No production insertion is involved.
    """
    with db.create_collection(name, dims, "cosine", embedding_model="fixture") as handle:
        folder = db.config.data_root/"collections"/str(handle.collection_id)
    storage = folder/"storage/generation_001"
    text = TEXT.encode()
    obj = json.dumps(META, ensure_ascii=False, separators=(",", ":")).encode()
    rows = [tuple(offset + i + j + 0.25 for j in range(dims)) for i in range(4)]
    p_end, m_end = 64 + len(text), 64 + len(obj) + 2
    body = [
        b"".join(pack(f"<{dims}f", *values) for values in rows),
        text + b"pending",
        obj + b"{}" + b'{"pending":1}',
        pack("<6QI12x", MAX, 2, 64, len(text), 64, len(obj), 6)
        + pack("<6QI12x", 0, 1, 0, 0, 0, 0, 0)
        + pack("<6QI12x", 42, 0, p_end, 0, m_end-2, 2, 6)
        + pack("<6QI12x", 9, 3, p_end, 7, m_end, 13, 6),
    ]
    for filename, data in zip(FILES, body, strict=True):
        with (storage/filename).open("ab") as stream:
            stream.write(data)
    state = dict(format_version=1, storage_generation=1, commit_sequence=1,
                 committed_vector_rows=3, active_vector_count=3, directory_entries=3,
                 payload_committed_bytes=p_end, metadata_committed_bytes=m_end, index=None)
    (folder/"manifest.json").write_text(json.dumps(state), encoding="utf8")
    return folder, storage, rows


def test_empty_schema_and_stats(tmp_path):
    with VectorForge.open(tmp_path) as db:
        c = db.create_collection("empty", 384, "euclidean")
        assert isinstance(c, Collection) and c is db.get_collection("empty")
        assert c.name == c.schema.name == "empty"
        assert c.dimensions == c.schema.dimensions == 384
        assert c.metric.value == "euclidean"
        assert c.manifest == CollectionManifest()
        assert c.count() == c.committed_rows == 0
        assert c.stats() == CollectionStats(1, 0, 0, 0, 0, 256, 256)
        with pytest.raises(RecordNotFoundError):
            c.get(0)
        with pytest.raises(FrozenInstanceError):
            c.schema.dimensions = 1
        with pytest.raises(FrozenInstanceError):
            c.schema = None
        with pytest.raises(FrozenInstanceError):
            c.stats().committed_bytes = 0
        with pytest.raises(FrozenInstanceError):
            c.manifest.commit_sequence = 2
        assert not hasattr(c, "insert") and not hasattr(c, "search")


def test_records_and_ownership(tmp_path):
    with VectorForge.open(tmp_path) as db:
        _, storage, rows = fixture_files(db)
        with db.get_collection("docs") as c:
            record = c.get(np.uint64(MAX))
            assert isinstance(record, VectorRecord)
            assert record.vector_id == MAX
            assert record.embedding.dtype == np.float32
            assert not record.embedding.flags.writeable
            assert record.payload == TEXT and record.metadata == META
            assert c.get(0).payload is None and c.get(0).metadata is None
            assert c.get(42).payload == "" and c.get(42).metadata == {}
            np.testing.assert_array_equal(c.get(0).embedding, rows[1])
            np.testing.assert_array_equal(c.get(42).embedding, rows[0])
            record.metadata["source"]["pages"].append(77)
            assert c.get(MAX).metadata == META
            assert c.count() == c.committed_rows == 3
            stats = c.stats()
            assert stats.directory_entries == 3 and stats.commit_sequence == 1
            assert stats.physical_bytes == sum((storage/f).stat().st_size for f in FILES)
            assert stats.physical_bytes - stats.committed_bytes == 12 + 7 + 13 + 64
            for missing in (9, 1, 2, 999):
                with pytest.raises(RecordNotFoundError):
                    c.get(missing)
        assert c.closed
        reopened = db.get_collection("docs")
        assert reopened is not c and reopened.get(MAX).metadata == META
    assert reopened.closed
    np.testing.assert_array_equal(record.embedding, rows[2])
    assert record.payload == TEXT
    assert record.metadata["source"]["pages"] == [2, 4, 77]
    with VectorForge.open(tmp_path) as db:
        assert db.get_collection("docs").get(MAX).metadata == META


@pytest.mark.parametrize("bad", [-1, 2**64, None, "0", True, np.bool_(False), 1.2])
def test_invalid_id(tmp_path, bad):
    with VectorForge.open(tmp_path) as db:
        c = db.create_collection("docs", 2, "cosine")
        with pytest.raises(ValidationError):
            c.get(bad)


def test_isolation_and_database_cleanup(tmp_path):
    with VectorForge.open(tmp_path) as db:
        _, a, rows_a = fixture_files(db)
        _, b, rows_b = fixture_files(db, "images", 17, 100)
        left, right = db.get_collection("docs"), db.get_collection("images")
        assert left.collection_id != right.collection_id
        np.testing.assert_array_equal(left.get(MAX).embedding, rows_a[2])
        np.testing.assert_array_equal(right.get(MAX).embedding, rows_b[2])
        left.close()
        left.close()
        assert right.count() == 3
        for call in (left.count, left.stats, left.__enter__, lambda: left.get(MAX),
                     lambda: left.manifest, lambda: left.committed_rows):
            with pytest.raises(StorageError):
                call()
    assert right.closed
    with pytest.raises(StorageError):
        right.get(0)
    for folder in (a, b):
        folder.rename(folder.with_name("released"))


@pytest.mark.parametrize("filename", FILES)
@pytest.mark.parametrize("fault", ["uuid", "generation", "kind", "short"])
def test_revalidate_all_files_and_cleanup(tmp_path, filename, fault):
    with VectorForge.open(tmp_path) as db:
        _, storage, _ = fixture_files(db)
        path = storage/filename
        original = path.read_bytes()
        bad = bytearray(original)
        if fault == "short":
            bad = bad[:64]
        else:
            bad[{"uuid": 32, "generation": 24, "kind": 10}[fault]] ^= 1
        path.write_bytes(bad)
        with pytest.raises(StorageError):
            db.get_collection("docs")
        for file in FILES:
            current = storage/file
            current.rename(storage/"probe").rename(current)
        path.write_bytes(original)
        assert db.get_collection("docs").get(MAX).payload == TEXT


@pytest.mark.parametrize("field,value", [
    ("collection_id", "00000000-0000-0000-0000-000000000042"), ("dimensions", 7),
    ("name", "renamed"), ("embedding_model", "unrelated"),
])
def test_reject_changed_schema(tmp_path, field, value):
    with VectorForge.open(tmp_path) as db:
        folder, _, _ = fixture_files(db)
        path = folder/"schema.json"
        path.write_text(json.dumps(json.loads(path.read_bytes()) | {field: value}), encoding="utf8")
        with pytest.raises(CorruptStorageError):
            db.get_collection("docs")


@pytest.mark.parametrize("field", [8, 16, 32])
def test_reject_directory_reference_into_tail(tmp_path, field):
    with VectorForge.open(tmp_path) as db:
        _, storage, _ = fixture_files(db)
        with (storage/"directory.vf").open("r+b") as stream:
            stream.seek(64 + field)
            stream.write(pack("<Q", 3 if field == 8 else 65 if field == 16 else 67))
        with pytest.raises(CorruptStorageError):
            db.get_collection("docs")


@pytest.mark.parametrize("name", FILES[:3])
def test_corrupt_record_body(tmp_path, name):
    with VectorForge.open(tmp_path) as db:
        _, storage, _ = fixture_files(db)
        with (storage/name).open("r+b") as stream:
            stream.seek(88 if name == "vectors.vf" else 64)
            stream.write(pack("<f", float("nan")) if name == "vectors.vf" else b"\xff")
        c = db.get_collection("docs")
        with pytest.raises(CorruptStorageError):
            c.get(MAX)


def test_failure_after_mapping_unwinds_all_handles(tmp_path, monkeypatch):
    with VectorForge.open(tmp_path) as db:
        _, storage, _ = fixture_files(db)
        seen = []

        def fail(mapper, directory):
            assert isinstance(mapper, MemoryMapper)
            seen.extend((mapper, directory))
            raise StorageError("reader construction failed")

        with monkeypatch.context() as patch:
            patch.setattr("vectorforge.collection.BlockReader", fail)
            with pytest.raises(StorageError, match="reader construction"):
                db.get_collection("docs")
        assert len(seen) == 2 and all(handle.closed for handle in seen)
        storage.rename(storage.parent/"probe").rename(storage)
        assert db.get_collection("docs").count() == 3


def test_manifest_selects_generation(tmp_path):
    with VectorForge.open(tmp_path) as db:
        folder, storage, _ = fixture_files(db)
        newer = storage.with_name("generation_012")
        newer.mkdir()
        for filename in FILES:
            data = bytearray((storage/filename).read_bytes())
            data[24:32] = pack("<Q", 12)
            (newer/filename).write_bytes(data)
        manifest = folder/"manifest.json"
        state = json.loads(manifest.read_bytes())
        state["storage_generation"] = 12
        manifest.write_text(json.dumps(state), encoding="utf8")
        (storage/"vectors.vf").write_bytes(b"unused generation")
        c = db.get_collection("docs")
        assert c.stats().storage_generation == 12
        assert c.get(MAX).payload == TEXT


def test_database_close_waits_for_record_read(tmp_path, monkeypatch):
    started, release, closing = Event(), Event(), Event()
    original = MemoryMapper.read_row

    def pause(mapper, row):
        started.set()
        assert release.wait(10)
        return original(mapper, row)

    monkeypatch.setattr(MemoryMapper, "read_row", pause)
    with VectorForge.open(tmp_path) as db, ThreadPoolExecutor(2) as pool:
        fixture_files(db)
        handle = db.get_collection("docs")

        def close():
            closing.set()
            db.close()

        read = pool.submit(handle.get, MAX)
        try:
            assert started.wait(10)
            shutdown = pool.submit(close)
            assert closing.wait(10)
            assert not shutdown.done()
        finally:
            release.set()
        result = read.result(timeout=10)
        shutdown.result(timeout=10)
        assert db.closed and handle.closed
        assert result.metadata == META and result.payload == TEXT
