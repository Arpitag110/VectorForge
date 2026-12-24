"""Core contracts from DESIGN.md sections 4 and 15."""

import json
from collections.abc import Iterator
from dataclasses import FrozenInstanceError, fields, replace
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from enum import StrEnum
from importlib import import_module
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

import numpy as np
import pytest

from vectorforge.core import exceptions as errors
from vectorforge.core import validator
from vectorforge.core.config import EngineConfig, load_config, validate_config
from vectorforge.core.enums import DataType, DistanceMetric, IndexType, StorageType
from vectorforge.core.models import (
    CollectionManifest,
    CollectionSchema,
    IndexConfig,
    IndexDescriptor,
    Metadata,
    RecordLocation,
    SearchQuery,
    SearchResult,
    SearchStats,
    Snapshot,
    VectorRecord,
)


@pytest.mark.parametrize("module", [
    "vectorforge", "vectorforge.core", "vectorforge.core.enums", "vectorforge.core.models",
    "vectorforge.core.config", "vectorforge.core.exceptions", "vectorforge.core.validator",
])
def test_package_import(module: str) -> None:
    assert import_module(module).__name__ == module


@pytest.mark.parametrize(
    ("enum_type", "values"),
    [
        (DistanceMetric, ("cosine", "euclidean", "dot_product")),
        (DataType, ("float32",)),
        (IndexType, ("brute_force", "ivf", "lsh", "hnsw")),
        (StorageType, ("contiguous", "in_memory", "paged", "segmented")),
    ],
)
def test_canonical_members(enum_type: type[StrEnum], values: tuple[str, ...]) -> None:
    # __members__ includes aliases, which ordinary enum iteration would skip.
    assert set(enum_type.__members__) == {value.upper() for value in values}
    for value in values:
        member = enum_type[value.upper()]
        assert member.value == value
        assert enum_type(value) is member
        assert isinstance(member, str)
        assert str(member) == value
        encoded = json.dumps(member)
        assert json.loads(encoded) == value
        assert enum_type(json.loads(encoded)) is member


@pytest.mark.parametrize(
    ("enum_type", "invalid"),
    [
        (DistanceMetric, "manhattan"),
        (DistanceMetric, "dot"),
        (DataType, "float64"),
        (DataType, "int32"),
        (IndexType, "kd_tree"),
        (StorageType, "unknown"),
    ],
)
def test_unknown_value(enum_type: type[StrEnum], invalid: str) -> None:
    with pytest.raises(ValueError):
        enum_type(invalid)


@pytest.mark.parametrize("enum_type", [DistanceMetric, DataType, IndexType, StorageType])
def test_strict_enum_input(enum_type: type[StrEnum]) -> None:
    for invalid in ("", None):
        with pytest.raises(ValueError):
            enum_type(invalid)
    for member in enum_type:
        for invalid in (member.value.upper(), f" {member.value}", f"{member.value} "):
            with pytest.raises(ValueError):
                enum_type(invalid)


@pytest.mark.parametrize("dimensions", [128, 384])
def test_schema_defaults(dimensions: int) -> None:
    before = datetime.now(UTC)
    schema = CollectionSchema(name="docs", dimensions=dimensions, metric=DistanceMetric.COSINE)
    other = CollectionSchema(name="images", dimensions=dimensions, metric=DistanceMetric.COSINE)
    assert before <= schema.created_at <= datetime.now(UTC)
    assert schema.created_at.tzinfo is UTC
    assert schema.collection_id.version == 4
    assert schema.collection_id != other.collection_id
    assert schema.dimensions == dimensions
    assert schema.dtype is DataType.FLOAT32
    assert schema.schema_version == 1
    assert schema.embedding_model is schema.embedding_model_version is None


def test_schema_explicit_identity() -> None:
    identity = UUID(int=123)
    created = datetime(2026, 1, 1, tzinfo=UTC)
    schema = CollectionSchema(
        name="docs", dimensions=384, metric=DistanceMetric.DOT_PRODUCT,
        collection_id=identity, created_at=created,
        embedding_model="example", embedding_model_version="v2",
    )
    assert (schema.collection_id, schema.created_at) == (identity, created)
    assert (schema.embedding_model, schema.embedding_model_version) == ("example", "v2")
    assert schema.metric is DistanceMetric.DOT_PRODUCT


@pytest.mark.parametrize("vector_id", [0, 2**64 - 1])
def test_minimal_record(vector_id: int) -> None:
    record = VectorRecord(vector_id=vector_id, embedding=np.ones(128, dtype=np.float32))
    assert record.vector_id == vector_id
    assert record.payload is record.metadata is None
    assert record.embedding.shape == (128,)


@pytest.mark.parametrize("payload", [None, "", "  पहली पंक्ति\nCafé 📝\t "])
@pytest.mark.parametrize("metadata", [None, {}, {"available": True, "tags": [None, 2.5]}])
def test_optional_record_content(payload: str | None, metadata: Metadata | None) -> None:
    record = VectorRecord(
        vector_id=1, embedding=np.ones(3, dtype=np.float32), payload=payload, metadata=metadata
    )
    assert record.payload == payload
    assert record.metadata == metadata
    if metadata is not None:
        assert record.metadata is not metadata


def test_chunks_and_result_do_not_share_nested_metadata() -> None:
    source = {"document_id": "DOC001", "source": {"pages": [12, 13]}}
    vector = np.ones(384, dtype=np.float32)
    chunk = "  A vector represents a document chunk.\nदूसरी पंक्ति।  "
    first = VectorRecord(vector_id=10001, embedding=vector, payload=chunk, metadata=source)
    second = VectorRecord(vector_id=10002, embedding=vector, payload="Next.", metadata=source)
    result = SearchResult(
        vector_id=first.vector_id, rank=1, score=0.9, payload=first.payload, metadata=first.metadata
    )
    source["source"]["pages"].append(14)
    assert first.payload == result.payload == chunk
    assert first.metadata == second.metadata == result.metadata == {
        "document_id": "DOC001", "source": {"pages": [12, 13]}
    }
    assert result.metadata is not None
    result.metadata.clear()
    assert first.metadata == second.metadata != {}
    assert first.vector_id != second.vector_id
    assert not np.shares_memory(first.embedding, second.embedding)
    for item in (first, result):
        assert "DOC001" not in repr(item)
        assert "document chunk" not in repr(item)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_vector_ownership_and_layout(dtype: type[np.floating]) -> None:
    source = np.array([3, 7, -4, 8], dtype=dtype)[::2]
    record = VectorRecord(vector_id=8, embedding=source)
    query = SearchQuery(query_vector=source, top_k=1)
    np.testing.assert_array_equal(source, [3, -4])
    assert source.flags.writeable
    source[:] = 0
    assert not np.shares_memory(record.embedding, query.query_vector)
    for vector in (record.embedding, query.query_vector):
        np.testing.assert_array_equal(vector, [3, -4])
        assert vector.dtype == np.float32
        assert vector.flags.c_contiguous
        assert not np.shares_memory(source, vector)
        with pytest.raises(ValueError):
            vector[0] = 10
        with pytest.raises(ValueError):
            vector.setflags(write=True)


def test_location_defaults_and_empty_payload() -> None:
    absent = RecordLocation(vector_id=10001, vector_row=42)
    assert (absent.vector_id, absent.vector_row) == (10001, 42)
    assert absent.flags == absent.payload_offset == absent.payload_length == 0
    assert absent.metadata_offset == absent.metadata_length == 0
    empty = replace(absent, flags=2, payload_offset=64)
    assert empty.payload_length == 0 and empty.flags == 2
    both = replace(empty, flags=6, payload_length=12, metadata_offset=128, metadata_length=2)
    assert (both.flags, both.payload_offset, both.payload_length) == (6, 64, 12)
    assert (both.metadata_offset, both.metadata_length) == (128, 2)


def test_query_defaults() -> None:
    query = SearchQuery(query_vector=np.ones(3, dtype=np.float32), top_k=1)
    assert query.top_k == 1
    assert query.index_type is query.nprobe is query.filter is None
    assert not query.include_payload and not query.include_metadata
    assert not query.guarantee_coverage


@pytest.mark.parametrize("kind, probes", [(IndexType.IVF, 8), (IndexType.BRUTE_FORCE, None)])
def test_query_options(kind: IndexType, probes: int | None) -> None:
    criteria = {"tags": ["science"]}
    query = SearchQuery(
        query_vector=np.ones(3, dtype=np.float32), top_k=5, index_type=kind,
        nprobe=probes, filter=criteria, include_payload=True,
        include_metadata=True, guarantee_coverage=True,
    )
    criteria["tags"].clear()
    assert query.filter == {"tags": ["science"]}
    assert "science" not in repr(query)
    assert (query.index_type, query.nprobe, query.top_k) == (kind, probes, 5)
    assert query.include_payload and query.include_metadata and query.guarantee_coverage


def test_result_defaults_and_negative_score() -> None:
    result = SearchResult(vector_id=8, score=-1.25, rank=2)
    assert (result.vector_id, result.score, result.rank) == (8, -1.25, 2)
    assert result.payload is result.metadata is None
    assert replace(result, payload="").payload == ""


def test_stats_empty_and_fallback() -> None:
    empty = SearchStats(
        actual_index=IndexType.BRUTE_FORCE, candidate_count=0, distance_count=0,
        centroid_distance_count=0, eligible_count_examined=0, elapsed_ns=100,
        returned_count=0, storage_generation=2, commit_sequence=15,
    )
    assert empty.requested_index is empty.fallback_reason is None
    assert empty.returned_count == empty.candidate_count == 0
    fallback = replace(empty, requested_index=IndexType.IVF, fallback_reason="stale")
    assert fallback.requested_index is IndexType.IVF
    assert fallback.actual_index is IndexType.BRUTE_FORCE
    assert fallback.fallback_reason == "stale"
    assert (fallback.storage_generation, fallback.commit_sequence) == (2, 15)
    approximate = replace(
        empty, requested_index=IndexType.IVF, actual_index=IndexType.IVF,
        candidate_count=10, distance_count=8, centroid_distance_count=4,
        eligible_count_examined=8, returned_count=3,
    )
    assert approximate.actual_index == approximate.requested_index == IndexType.IVF
    assert (approximate.candidate_count, approximate.distance_count) == (10, 8)
    assert (approximate.centroid_distance_count, approximate.eligible_count_examined) == (4, 8)
    assert (approximate.returned_count, approximate.elapsed_ns) == (3, 100)


@pytest.mark.parametrize("kind", [IndexType.BRUTE_FORCE, IndexType.IVF])
def test_index_config_defaults(kind: IndexType) -> None:
    config = IndexConfig(index_type=kind, metric=DistanceMetric.EUCLIDEAN)
    assert config.index_type is kind
    assert config.metric is DistanceMetric.EUCLIDEAN
    assert config.nlist is config.nprobe is None
    assert (config.max_iterations, config.tolerance, config.seed) == (50, 1e-4, 42)
    assert config.source_collection_id is None
    assert config.source_storage_generation is config.source_commit_sequence is None


def test_resolved_index_config() -> None:
    config = IndexConfig(
        index_type=IndexType.IVF, metric=DistanceMetric.COSINE, nlist=12, nprobe=3,
        max_iterations=25, tolerance=0.001, seed=7, source_collection_id=UUID(int=1),
        source_storage_generation=3, source_commit_sequence=21,
    )
    assert (config.nlist, config.nprobe, config.seed) == (12, 3, 7)
    assert (config.max_iterations, config.tolerance) == (25, 0.001)
    assert config.source_collection_id == UUID(int=1)
    assert (config.source_storage_generation, config.source_commit_sequence) == (3, 21)


def test_initial_manifest() -> None:
    initial = CollectionManifest()
    assert (initial.format_version, initial.storage_generation, initial.commit_sequence) == (1, 1, 0)
    assert initial.committed_vector_rows == initial.active_vector_count == initial.directory_entries == 0
    assert initial.payload_committed_bytes == initial.metadata_committed_bytes == 64
    assert initial.index is None


def test_published_index_is_protected() -> None:
    descriptor: IndexDescriptor = {
        "type": IndexType.IVF, "generation": 3, "built_for_commit": 9, "storage_generation": 1,
    }
    published = CollectionManifest(
        commit_sequence=9, committed_vector_rows=10, active_vector_count=10,
        directory_entries=10, payload_committed_bytes=512, metadata_committed_bytes=128,
        index=descriptor,
    )
    assert published.index == descriptor
    descriptor["generation"] = 4
    assert published.index is not None and published.index["generation"] == 3
    with pytest.raises(TypeError):
        published.index["generation"] = 5
    successor = replace(published, commit_sequence=10, index=None)
    assert successor.index is None and published.commit_sequence == 9
    assert (successor.payload_committed_bytes, successor.metadata_committed_bytes) == (512, 128)
    assert (successor.committed_vector_rows, successor.active_vector_count) == (10, 10)


@pytest.mark.parametrize("rows", [0, 2])
def test_snapshot_borrows_readonly_views(rows: int) -> None:
    schema = CollectionSchema(name="docs", dimensions=3, metric=DistanceMetric.COSINE)
    manifest = CollectionManifest(
        storage_generation=4, commit_sequence=12, committed_vector_rows=rows,
        directory_entries=rows, active_vector_count=rows,
    )
    directory = {i + 10: RecordLocation(vector_id=i + 10, vector_row=i) for i in range(rows)}
    matrix = np.arange(rows * 3, dtype=np.float32).reshape(rows, 3)
    snapshot = Snapshot(schema=schema, manifest=manifest, directory=directory, vectors=matrix)
    assert snapshot.collection_id == schema.collection_id
    assert (snapshot.storage_generation, snapshot.commit_sequence) == (4, 12)
    assert snapshot.directory == directory
    with pytest.raises(TypeError):
        snapshot.directory[99] = RecordLocation(vector_id=99, vector_row=0)
    assert snapshot.vectors.shape == (rows, 3)
    assert not snapshot.vectors.flags.writeable and matrix.flags.writeable
    np.testing.assert_array_equal(snapshot.vectors, matrix)
    if rows:
        assert np.shares_memory(snapshot.vectors, matrix)
        with pytest.raises(ValueError):
            snapshot.vectors[0, 0] = 1
        with pytest.raises(ValueError):
            snapshot.vectors.setflags(write=True)
    successor = replace(manifest, commit_sequence=13)
    assert snapshot.commit_sequence == 12 and successor.commit_sequence == 13


def test_model_classes_are_frozen_slotted_and_keyword_only() -> None:
    for model in (
        CollectionSchema, VectorRecord, RecordLocation, SearchQuery, SearchResult,
        SearchStats, IndexConfig, CollectionManifest, Snapshot,
    ):
        assert model.__dataclass_params__.frozen
        assert "__slots__" in vars(model)
        assert all(item.kw_only for item in fields(model))
    schema = CollectionSchema(name="docs", dimensions=3, metric=DistanceMetric.COSINE)
    with pytest.raises(FrozenInstanceError):
        setattr(schema, "dimensions", 5)


def test_arrays_do_not_trigger_ambiguous_equality() -> None:
    vector = np.ones(3, dtype=np.float32)
    record = VectorRecord(vector_id=1, embedding=vector)
    query = SearchQuery(query_vector=vector, top_k=1)
    assert record != replace(record)
    assert query != replace(query)
    np.testing.assert_array_equal(record.embedding, query.query_vector)


@pytest.mark.parametrize(
    ("error_type", "parent", "message"),
    [
        (errors.VectorForgeError, Exception, "Collection operation failed."),
        (errors.ValidationError, errors.VectorForgeError, "Expected 384 dimensions, received 128."),
        (errors.DuplicateIDError, errors.ValidationError, "Vector ID 10001 repeats in the batch."),
        (errors.CollectionExistsError, errors.VectorForgeError, "Collection 'शोध' already exists."),
        (errors.CollectionNotFoundError, errors.VectorForgeError, "Collection 'docs' was not found."),
        (errors.RecordNotFoundError, errors.VectorForgeError, "No active record for ID 42."),
        (errors.UnsupportedFeatureError, errors.VectorForgeError, "Filtering is unavailable."),
        (errors.StorageError, errors.VectorForgeError, "Failed to synchronize vector data."),
        (errors.CorruptStorageError, errors.StorageError, "Committed vector file is truncated."),
        (errors.UnsupportedFormatError, errors.StorageError, "Found format 2, supported version is 1."),
        (errors.CommitUncertainError, errors.StorageError, "Recover and reconcile before retrying."),
        (errors.StaleIndexError, errors.VectorForgeError, "Index commit 7 differs from snapshot 9."),
    ],
)
def test_exception_contract(
    error_type: type[errors.VectorForgeError], parent: type[Exception], message: str
) -> None:
    assert error_type.__bases__ == (parent,)
    error = error_type(message=message)
    with pytest.raises(errors.VectorForgeError) as caught:
        raise error
    assert caught.value is error
    assert str(error) == message
    assert error.args == (message,)
    assert error.__cause__ is None


def test_exception_public_exports() -> None:
    public = {
        "VectorForgeError", "ValidationError", "DuplicateIDError", "CollectionExistsError",
        "CollectionNotFoundError", "RecordNotFoundError", "UnsupportedFeatureError",
        "StorageError", "CorruptStorageError", "UnsupportedFormatError", "CommitUncertainError",
    }
    assert set(errors.__all__) == public
    assert len(errors.__all__) == len(public)
    assert errors.StaleIndexError.__name__ not in errors.__all__


@pytest.mark.parametrize(
    ("error_type", "cause", "message"),
    [
        (errors.StorageError, PermissionError("Access denied"), "Cannot open vector storage."),
        (errors.CorruptStorageError, json.JSONDecodeError("Invalid JSON", "{", 1),
         "Committed manifest is malformed."),
        (errors.CommitUncertainError, OSError("Sync failed"),
         "Durability is uncertain. Reopen and reconcile IDs before retrying."),
    ],
)
def test_exception_chaining(
    error_type: type[errors.StorageError], cause: Exception, message: str
) -> None:
    with pytest.raises(errors.StorageError) as caught:
        try:
            raise cause
        except (OSError, json.JSONDecodeError) as original:
            raise error_type(message) from original
    assert type(caught.value) is error_type
    assert caught.value.__cause__ is cause
    assert str(caught.value) == message


@pytest.mark.parametrize(
    ("specific", "general"),
    [
        (errors.DuplicateIDError, errors.ValidationError),
        (errors.CommitUncertainError, errors.StorageError),
        (errors.CorruptStorageError, errors.StorageError),
        (errors.UnsupportedFormatError, errors.StorageError),
        (errors.StaleIndexError, errors.VectorForgeError),
    ],
)
def test_exception_catch_order(
    specific: type[errors.VectorForgeError], general: type[errors.VectorForgeError]
) -> None:
    with pytest.raises(general):
        raise specific("Specific failure")
    try:
        raise specific("Specific failure")
    except specific as error:
        assert str(error) == "Specific failure"
    except general:
        pytest.fail("Expected the specific handler to run first")


def test_exception_boundary() -> None:
    assert not issubclass(errors.StaleIndexError, errors.StorageError)
    assert not issubclass(errors.UnsupportedFormatError, errors.CorruptStorageError)
    assert not issubclass(errors.RecordNotFoundError, errors.CollectionNotFoundError)
    assert not issubclass(errors.UnsupportedFeatureError, errors.ValidationError)
    assert not issubclass(ValueError, errors.VectorForgeError)
    assert not issubclass(OSError, errors.VectorForgeError)


def test_config_defaults_and_immutability() -> None:
    config = EngineConfig()
    assert config == load_config() == EngineConfig()
    assert config is not EngineConfig()
    assert config.data_root == Path("vectorforge_data")
    assert config.block_rows == 4096
    assert config.max_payload_bytes == config.max_metadata_bytes == 1_048_576
    assert config.default_top_k == 10
    assert validate_config(config) is None
    assert not hasattr(config, "__dict__")
    with pytest.raises(FrozenInstanceError):
        setattr(config, "block_rows", 12)
    assert replace(config, block_rows=1).block_rows == 1
    assert config.block_rows == 4096
    with pytest.raises(errors.ValidationError, match="block_rows"):
        replace(config, block_rows=0)
    with pytest.raises(errors.ValidationError, match="EngineConfig"):
        validate_config(None)
    with pytest.raises(TypeError):
        EngineConfig(Path("data"))
    with pytest.raises(TypeError):
        EngineConfig(dimensions=384)


@pytest.mark.parametrize("name", [
    "block_rows", "max_payload_bytes", "max_metadata_bytes", "default_top_k",
])
@pytest.mark.parametrize("invalid", [0, -1, True, False, 1.5, 10.0, "10", None, [], {}, np.int64(1)])
def test_config_strict_integer_limits(name: str, invalid: object) -> None:
    with pytest.raises(errors.ValidationError, match=name):
        EngineConfig(**{name: invalid})
    with pytest.raises(errors.ValidationError, match=name):
        load_config(overrides={name: invalid})
    assert getattr(EngineConfig(**{name: 1}), name) == 1


def test_config_independent_limits() -> None:
    config = EngineConfig(
        data_root=Path("docs"), block_rows=1, max_payload_bytes=2**40,
        max_metadata_bytes=50, default_top_k=100,
    )
    assert config.block_rows == 1 and config.default_top_k == 100
    assert config.max_payload_bytes == 2**40 and config.max_metadata_bytes == 50
    assert config.data_root == Path("docs")


@pytest.mark.parametrize("invalid", ["", "   ", "a\x00b", "\ud800", 42, False, [], None])
def test_config_invalid_paths(invalid: object) -> None:
    with pytest.raises(errors.ValidationError, match="data_root"):
        load_config(overrides={"data_root": invalid})
    with pytest.raises(errors.ValidationError, match="data_root"):
        EngineConfig(data_root=invalid)
    if invalid is not None:
        with pytest.raises(errors.ValidationError, match="config_path"):
            load_config(invalid)


def test_config_no_implicit_io(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.json").write_text("invalid", encoding="utf-8")

    def unexpected_read(*args: object, **kwargs: object) -> str:
        pytest.fail("Unexpected configuration file read")

    monkeypatch.setattr(Path, "read_text", unexpected_read)
    assert load_config() == EngineConfig()
    target = tmp_path / "नया डेटा"
    assert load_config(overrides={"data_root": target}).data_root == target
    assert {p.name for p in tmp_path.iterdir()} == {"config.json"}


def test_config_full_file_and_precedence(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    settings = {
        "data_root": "शोध data", "block_rows": 8192, "max_payload_bytes": 4000,
        "max_metadata_bytes": 500, "default_top_k": 12,
    }
    content = json.dumps(settings, ensure_ascii=False).encode("utf-8")
    path.write_bytes(content)
    file_config = EngineConfig(
        data_root=Path("शोध data"), block_rows=8192, max_payload_bytes=4000,
        max_metadata_bytes=500, default_top_k=12,
    )
    assert load_config(str(path)) == file_config
    assert load_config(path, overrides={}) == file_config
    assert load_config(path, overrides=None) == file_config
    overrides = {"block_rows": 256, "data_root": str(tmp_path / "missing")}
    original = overrides.copy()
    merged = load_config(path, overrides=overrides)
    assert merged == replace(file_config, block_rows=256, data_root=tmp_path / "missing")
    assert overrides == original
    overrides.clear()
    assert merged.block_rows == 256
    complete = EngineConfig(default_top_k=2)
    assert load_config(path, overrides=complete) == complete
    assert path.read_bytes() == content
    assert list(tmp_path.iterdir()) == [path]


def test_config_partial_file(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{}", encoding="utf-8")
    assert load_config(path) == EngineConfig()
    path.write_text('{"block_rows": 2, "default_top_k": 25}', encoding="utf-8")
    assert load_config(path, overrides={"default_top_k": 3}) == EngineConfig(
        block_rows=2, default_top_k=3
    )
    with pytest.raises(errors.ValidationError, match="default_top_k"):
        load_config(path, overrides={"default_top_k": 0})


@pytest.mark.parametrize("name", [
    "block_row", "BLOCK_ROWS", "dimensions", "metric", "dtype", "index_type",
    "nlist", "nprobe", "seed", "commit_sequence", "include_payload",
])
def test_config_unknown_keys(tmp_path: Path, name: str) -> None:
    path = tmp_path / "config.json"
    settings = {name: 1}
    path.write_text(json.dumps(settings), encoding="utf-8")
    with pytest.raises(errors.ValidationError, match=name):
        load_config(path, overrides=EngineConfig())
    with pytest.raises(errors.ValidationError, match=name):
        load_config(overrides=settings)


@pytest.mark.parametrize("invalid", [[], 0, False, "config", {42: 1}])
def test_config_invalid_overrides(invalid: object) -> None:
    with pytest.raises(errors.ValidationError):
        load_config(overrides=invalid)


@pytest.mark.parametrize("document", [
    "", "[]", '"hello"', "42", "null", "true", '{"block_rows": 12,}',
    '{"block_rows": 2, "block_rows": 4}', '{"block_rows": false}',
    '{"block_rows": null}', '{"block_rows": "4"}', '{"block_rows": -10}',
    '{"block_rows": NaN}', '{"block_rows": Infinity}', '{"block_rows": -Infinity}',
    '{"block_rows": 1e999}', '{"data_root": ""}',
])
def test_config_rejects_invalid_file_before_overrides(tmp_path: Path, document: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(document, encoding="utf-8")
    with pytest.raises(errors.ValidationError):
        load_config(path, overrides={"block_rows": 4, "data_root": "valid"})


@pytest.mark.parametrize(("content", "cause", "diagnostic"), [
    (b'{"private": "hidden",}', json.JSONDecodeError, "line 1, column"),
    (b"hidden\xff", UnicodeDecodeError, "UTF-8"),
])
def test_config_decode_errors(
    tmp_path: Path, content: bytes, cause: type[Exception], diagnostic: str
) -> None:
    path = tmp_path / "bad.json"
    path.write_bytes(content)
    with pytest.raises(errors.ValidationError, match=diagnostic) as caught:
        load_config(path)
    assert isinstance(caught.value.__cause__, cause)
    assert "hidden" not in str(caught.value)


def test_config_missing_file_and_directory(tmp_path: Path) -> None:
    with pytest.raises(errors.StorageError) as caught:
        load_config(tmp_path / "missing.json")
    assert isinstance(caught.value.__cause__, FileNotFoundError)
    with pytest.raises(errors.StorageError) as caught:
        load_config(tmp_path)
    assert isinstance(caught.value.__cause__, OSError)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("failure", [PermissionError("denied"), OSError("read failure")])
def test_config_read_failure(monkeypatch: pytest.MonkeyPatch, failure: OSError) -> None:
    def fail_read(*args: object, **kwargs: object) -> str:
        raise failure

    monkeypatch.setattr(Path, "read_text", fail_read)
    with pytest.raises(errors.StorageError, match="read") as caught:
        load_config("settings.json")
    assert caught.value.__cause__ is failure


@pytest.fixture
def valid_schema() -> CollectionSchema:
    return CollectionSchema(name="research_documents", dimensions=384, metric=DistanceMetric.COSINE)


@pytest.mark.parametrize("invalid", [
    None, {}, {"name": "docs", "dimensions": 128, "metric": DistanceMetric.COSINE},
    "docs", 42, EngineConfig(),
    IndexConfig(index_type=IndexType.IVF, metric=DistanceMetric.EUCLIDEAN),
])
def test_validate_schema_requires_model(invalid: object) -> None:
    with pytest.raises(errors.ValidationError, match="CollectionSchema"):
        validator.validate_schema(invalid)


@pytest.mark.parametrize("identity", [UUID(int=0), UUID(int=123), UUID(int=2**128 - 1), uuid4()])
def test_validate_schema_uuid(valid_schema: CollectionSchema, identity: UUID) -> None:
    original = replace(valid_schema, collection_id=identity)
    assert validator.validate_schema(original).collection_id == identity


@pytest.mark.parametrize("invalid", [str(UUID(int=123)), "bad-id", 123, True, None])
def test_validate_schema_invalid_uuid(valid_schema: CollectionSchema, invalid: object) -> None:
    with pytest.raises(errors.ValidationError, match="collection_id"):
        validator.validate_schema(replace(valid_schema, collection_id=invalid))


@pytest.mark.parametrize("name", [
    "A", "123", "Research  Documents", "research-documents", "research_documents",
    "research.v1", "research..archive", "शोध दस्तावेज़", "文档集合", "CON", "research:2026",
    "Research", "research", "e\u0301", "é", "a" * 4096,
])
def test_validate_schema_name_preserved(valid_schema: CollectionSchema, name: str) -> None:
    assert validator.validate_schema(replace(valid_schema, name=name)).name == name


@pytest.mark.parametrize("name", [
    "", " ", "   ", " docs", "docs ", "\u00a0docs", ".", "..", "../collection",
    "../../private", "collection/../other", "research/data", r"research\data",
    r"..\collection", r"C:\research", "/absolute/path", r"\\host\share",
    "a\x00b", "a\nb", "a\rb", "a\tb", "a\x7fb", "a\x9fb", 123, True, None,
])
def test_validate_schema_unsafe_names(valid_schema: CollectionSchema, name: object) -> None:
    with pytest.raises(errors.ValidationError, match="name"):
        validator.validate_schema(replace(valid_schema, name=name))


@pytest.mark.parametrize("dimensions", [1, 2, 128, 384, 768, 1536, 2**32 - 1])
def test_validate_schema_dimensions(valid_schema: CollectionSchema, dimensions: int) -> None:
    schema = replace(valid_schema, dimensions=dimensions)
    assert validator.validate_schema(schema).dimensions == dimensions


@pytest.mark.parametrize("invalid", [
    0, -1, 2**32, 2**64, True, False, 128.0, 128.5, "128", None, [],
    np.int64(384), float("inf"), float("nan"),
])
def test_validate_schema_invalid_dimensions(valid_schema: CollectionSchema, invalid: object) -> None:
    with pytest.raises(errors.ValidationError, match="dimensions"):
        validator.validate_schema(replace(valid_schema, dimensions=invalid))


@pytest.mark.parametrize("invalid", [
    "float32", "float64", "float16", "int8", np.float32, np.dtype("float32"),
    DistanceMetric.COSINE, None, True,
])
def test_validate_schema_invalid_dtype(valid_schema: CollectionSchema, invalid: object) -> None:
    with pytest.raises(errors.ValidationError, match="dtype"):
        validator.validate_schema(replace(valid_schema, dtype=invalid))


@pytest.mark.parametrize("metric", [
    DistanceMetric.COSINE, DistanceMetric.EUCLIDEAN, DistanceMetric.DOT_PRODUCT,
])
def test_validate_schema_metrics(valid_schema: CollectionSchema, metric: DistanceMetric) -> None:
    result = validator.validate_schema(replace(valid_schema, metric=metric))
    assert result.metric is metric
    assert result.dtype is DataType.FLOAT32


@pytest.mark.parametrize("invalid", [
    "cosine", "euclidean", "dot_product", "COSINE", "manhattan", IndexType.IVF,
    DataType.FLOAT32, None, "",
])
def test_validate_schema_invalid_metric(valid_schema: CollectionSchema, invalid: object) -> None:
    with pytest.raises(errors.ValidationError, match="metric"):
        validator.validate_schema(replace(valid_schema, metric=invalid))


@pytest.mark.parametrize(("model", "revision"), [
    (None, None), ("model-A", None), ("org/model-A", "1.0"),
    ("मॉडल", "release/1.0"), ("Model.V2", "abc123"),
])
def test_validate_schema_provenance(
    valid_schema: CollectionSchema, model: str | None, revision: str | None
) -> None:
    schema = replace(valid_schema, embedding_model=model, embedding_model_version=revision)
    result = validator.validate_schema(schema)
    assert (result.embedding_model, result.embedding_model_version) == (model, revision)


def test_validate_schema_orphan_revision(valid_schema: CollectionSchema) -> None:
    with pytest.raises(errors.ValidationError, match="embedding_model_version requires"):
        validator.validate_schema(replace(valid_schema, embedding_model_version="v1"))


@pytest.mark.parametrize("field", ["embedding_model", "embedding_model_version"])
@pytest.mark.parametrize("invalid", ["", " ", " model", "model ", "a\x00b", "a\nb", 1, 1.5, False])
def test_validate_schema_invalid_provenance(
    valid_schema: CollectionSchema, field: str, invalid: object
) -> None:
    schema = replace(valid_schema, embedding_model="model")
    with pytest.raises(errors.ValidationError, match=field):
        validator.validate_schema(replace(schema, **{field: invalid}))


@pytest.mark.parametrize("field", ["name", "embedding_model", "embedding_model_version"])
def test_validate_schema_unicode_cause(valid_schema: CollectionSchema, field: str) -> None:
    schema = replace(valid_schema, embedding_model="model")
    with pytest.raises(errors.ValidationError, match=field) as caught:
        validator.validate_schema(replace(schema, **{field: "private\ud800"}))
    assert isinstance(caught.value.__cause__, UnicodeEncodeError)
    assert "private" not in str(caught.value)

@pytest.mark.parametrize("created", [
    datetime.min.replace(tzinfo=UTC), datetime.max.replace(tzinfo=UTC),
    datetime(2026, 12, 24, 10, 30, 1, 123456, tzinfo=timezone(timedelta(0), "GMT")),
])
def test_validate_schema_utc(valid_schema: CollectionSchema, created: datetime) -> None:
    original = replace(valid_schema, created_at=created)
    result = validator.validate_schema(original)
    assert result.created_at.tzinfo is UTC
    assert result.created_at == created
    assert original.created_at is created


@pytest.mark.parametrize("invalid", [
    datetime(2026, 1, 1), datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=5, minutes=30))),
    datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=-8))),
    "2026-01-01T00:00:00Z", 123456, date(2026, 1, 1), None,
])
def test_validate_schema_invalid_timestamp(valid_schema: CollectionSchema, invalid: object) -> None:
    with pytest.raises(errors.ValidationError, match="created_at"):
        validator.validate_schema(replace(valid_schema, created_at=invalid))


@pytest.mark.parametrize("offset", [None, timedelta(days=1)])
def test_validate_schema_bad_timezone(valid_schema: CollectionSchema, offset: timedelta | None) -> None:
    class BadZone(tzinfo):
        def utcoffset(self, dt: datetime | None) -> timedelta | None:
            return offset

    created = datetime(2026, 1, 1, tzinfo=BadZone())
    with pytest.raises(errors.ValidationError, match="created_at") as caught:
        validator.validate_schema(replace(valid_schema, created_at=created))
    if offset is not None:
        assert isinstance(caught.value.__cause__, ValueError)


@pytest.mark.parametrize("invalid", [0, -1, 2, 100, True, False, 1.0, "1", None, np.int64(1)])
def test_validate_schema_version(valid_schema: CollectionSchema, invalid: object) -> None:
    with pytest.raises(errors.ValidationError, match="schema_version"):
        validator.validate_schema(replace(valid_schema, schema_version=invalid))


def test_validate_schema_frozen_copy(valid_schema: CollectionSchema) -> None:
    assert validator.__all__ == [
        "validate_schema", "validate_record", "validate_metadata", "validate_query", "validate_batch"
    ]
    result = validator.validate_schema(valid_schema)
    again = validator.validate_schema(result)
    assert isinstance(result, CollectionSchema)
    assert again == result == valid_schema
    assert again is not result and result is not valid_schema
    assert result.collection_id == valid_schema.collection_id
    assert result.created_at == valid_schema.created_at
    assert result.schema_version == 1
    for item in fields(result):
        with pytest.raises(FrozenInstanceError):
            setattr(result, item.name, None)


def test_validate_schema_first_error(valid_schema: CollectionSchema) -> None:
    invalid = replace(valid_schema, name="..", dimensions=-1, schema_version=2)
    with pytest.raises(errors.ValidationError, match="name"):
        validator.validate_schema(invalid)
    assert invalid.name == ".." and invalid.dimensions == -1


def test_validate_schema_no_catalog(
    valid_schema: CollectionSchema, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    same_name = replace(valid_schema, collection_id=uuid4())
    same_id = replace(valid_schema, name="other")
    for schema in (valid_schema, same_name, same_id):
        assert validator.validate_schema(schema) == schema
    assert not list(tmp_path.iterdir())


@pytest.fixture
def record_args() -> dict[str, object]:
    return {
        "vector_id": 42,
        "embedding": [3, 4],
        "schema": CollectionSchema(name="docs", dimensions=2, metric=DistanceMetric.COSINE),
        "config": EngineConfig(),
    }


@pytest.mark.parametrize("identifier", [
    0, 1, 2**32, 2**63, 2**64 - 1, np.int8(1), np.int16(2), np.int32(3),
    np.int64(4), np.uint8(0), np.uint16(5), np.uint32(6), np.uint64(2**64 - 1),
])
def test_record_id(record_args: dict[str, Any], identifier: Any) -> None:
    record_args["vector_id"] = identifier
    record = validator.validate_record(**record_args)
    assert type(record.vector_id) is int and record.vector_id == int(identifier)


@pytest.mark.parametrize("invalid", [
    -1, np.int64(-5), 2**64, 2**100, True, False, np.bool_(True), 1.0,
    np.float32(1), "1", 1j, np.array(1), None, np.timedelta64(3, "D"), np.datetime64("2020"),
])
def test_record_bad_id_first(record_args: dict[str, Any], invalid: Any) -> None:
    record_args.update(vector_id=invalid, embedding=None)
    with pytest.raises(errors.ValidationError, match="vector_id"):
        validator.validate_record(**record_args)


@pytest.mark.parametrize("dtype", [
    "float16", "float32", "float64", "int8", "int16", "int32", "int64",
    "uint8", "uint16", "uint32", "uint64", ">f4", ">f8",
])
@pytest.mark.parametrize("readonly", [False, True])
def test_record_array_ownership(record_args: dict[str, Any], dtype: Any, readonly: bool) -> None:
    array = np.array([4, 7, 3], dtype=dtype)[::-2]
    array.flags.writeable = not readonly
    record_args["embedding"] = array
    a = validator.validate_record(**record_args)
    b = validator.validate_record(**record_args)
    assert a.vector_id == b.vector_id == 42
    assert not np.shares_memory(a.embedding, b.embedding)
    assert not np.shares_memory(a.embedding, array)
    np.testing.assert_array_equal(array, [3, 4])
    assert array.flags.writeable == (not readonly)
    if not readonly:
        array[:] = 0
    np.testing.assert_array_equal(a.embedding, [3, 4])
    assert a.embedding.dtype == np.float32 and a.embedding.shape == (2,)
    assert a.embedding.flags.c_contiguous and not a.embedding.flags.writeable
    with pytest.raises(ValueError):
        a.embedding[0] = 0
    with pytest.raises(ValueError):
        a.embedding.setflags(write=True)


@pytest.mark.parametrize("values", [
    [3, 4], [3.0, 4.0], [3, 4.0], (3, 4), range(3, 5), [np.float16(3), np.uint64(4)],
])
@pytest.mark.parametrize("metric", list(DistanceMetric))
def test_record_unscaled_sequence(record_args: dict[str, Any], values: Any, metric: DistanceMetric) -> None:
    source = values.copy() if isinstance(values, list) else values
    record_args.update(embedding=source, schema=replace(record_args["schema"], metric=metric))
    record = validator.validate_record(**record_args)
    if isinstance(source, list):
        source.clear()
    np.testing.assert_array_equal(record.embedding, [3, 4])
    assert record.payload is record.metadata is None


@pytest.mark.parametrize("size", [1, 128, 384, 768])
def test_record_dimensions(record_args: dict[str, Any], size: int) -> None:
    record_args.update(embedding=np.ones(size), schema=replace(record_args["schema"], dimensions=size))
    assert validator.validate_record(**record_args).embedding.shape == (size,)


@pytest.mark.parametrize("bad", [
    None, [], [1], [1, 2, 3], np.array([]), np.ones((1, 2)), np.ones((2, 1)),
    np.ones((2, 2)), np.ones((1, 1, 2)), np.array(3), 3, np.array([True, False]),
    [True, False], [1.0, True], [np.bool_(False), 1], np.array([1+0j, 2]), [1j, 2],
    np.array(["1", "2"]), ["1", "2"], [1, "2"], np.array([1, 2], dtype=object),
    np.zeros(2, dtype=[("x", "i4")]), np.zeros(2, dtype="datetime64[D]"),
    np.zeros(2, dtype="timedelta64[D]"), [np.timedelta64(1, "D"), 2],
    np.ma.array([1, 2], mask=[False, True]), [[1], [2, 3]], {}, {1, 2},
    b"12", bytearray(b"12"), "12", iter([1, 2]), [[1, 2]], range(2**100),
])
def test_record_bad_embedding(record_args: dict[str, Any], bad: Any) -> None:
    record_args["embedding"] = bad
    with pytest.raises(errors.ValidationError, match="Embedding"):
        validator.validate_record(**record_args)


@pytest.mark.parametrize("bad", [
    np.nan, np.inf, -np.inf, 1e40, -1e40,
    np.nextafter(float(np.finfo(np.float32).max), np.inf),
])
@pytest.mark.parametrize("as_array", [True, False])
def test_record_nonfinite_overflow(record_args: dict[str, Any], bad: Any, as_array: bool) -> None:
    source = np.array([bad, 1.0]) if as_array else [bad, 1.0]
    record_args["embedding"] = source
    with np.errstate(all="raise"):
        before = np.geterr()
        with pytest.raises(errors.ValidationError, match="Embedding"):
            validator.validate_record(**record_args)
        assert np.geterr() == before
    np.testing.assert_array_equal(source, [bad, 1.0])


@pytest.mark.parametrize("value", [2**500, -(2**500)])
def test_record_huge_integer(record_args: dict[str, Any], value: Any) -> None:
    record_args["embedding"] = [value, 1]
    with pytest.raises(errors.ValidationError, match="Float32"):
        validator.validate_record(**record_args)


@pytest.mark.parametrize("value", [
    np.finfo(np.float32).max, -np.finfo(np.float32).max,
    np.finfo(np.float32).smallest_subnormal, 1e-30, -1.25, 0.123456789,
])
def test_record_cosine_nonzero_extremes(record_args: dict[str, Any], value: Any) -> None:
    record_args["embedding"] = np.array([value, -0.0], dtype=np.float64)
    with np.errstate(all="raise"):
        result = validator.validate_record(**record_args)
    np.testing.assert_array_equal(result.embedding, [np.float32(value), -0.0])
    assert np.signbit(result.embedding[1])


@pytest.mark.parametrize("metric", list(DistanceMetric))
@pytest.mark.parametrize("values", [[0, 0], [-0.0, 0.0], [1e-50, -1e-50]])
def test_record_zero_after_conversion(record_args: dict[str, Any], metric: DistanceMetric, values: Any) -> None:
    record_args.update(embedding=values, schema=replace(record_args["schema"], metric=metric))
    with np.errstate(all="raise"):
        if metric is DistanceMetric.COSINE:
            with pytest.raises(errors.ValidationError, match="nonzero"):
                validator.validate_record(**record_args)
        else:
            np.testing.assert_array_equal(validator.validate_record(**record_args).embedding, [0, 0])
        assert np.geterr()["under"] == "raise"


@pytest.mark.parametrize("payload", [
    None, "", "   ", "A document chunk.", "  Café\nनमस्ते\t😀\r\n", "a\x00b", "e\u0301", "a" * 2**20,
], ids=["absent", "empty", "spaces", "chunk", "unicode", "nul", "combining", "one-mib"])
def test_record_payload_exact(record_args: dict[str, Any], payload: str | None) -> None:
    assert validator.validate_record(**record_args, payload=payload).payload == payload


@pytest.mark.parametrize("bad", [b"text", 1, True, {}, [], "secret\ud800"])
def test_record_bad_payload(record_args: dict[str, Any], bad: Any) -> None:
    with pytest.raises(errors.ValidationError, match="Payload") as caught:
        validator.validate_record(**record_args, payload=bad)
    assert "secret" not in str(caught.value)
    if isinstance(bad, str):
        assert isinstance(caught.value.__cause__, UnicodeEncodeError)


@pytest.mark.parametrize("text,size", [("abc", 3), ("éé", 4), ("अ", 3), ("😀A", 5)])
def test_record_payload_limit(record_args: dict[str, Any], text: str, size: int) -> None:
    for limit in (size, size + 1):
        record_args["config"] = EngineConfig(max_payload_bytes=limit)
        assert validator.validate_record(**record_args, payload=text).payload == text
    record_args["config"] = EngineConfig(max_payload_bytes=size - 1)
    with pytest.raises(errors.ValidationError, match="Payload"):
        validator.validate_record(**record_args, payload=text)


@pytest.mark.parametrize("data,size", [
    ({}, 2), ({"a": 1}, 7), ({"x": "A"}, 9), ({"x": "é"}, 10),
    ({"x": "अ"}, 11), ({"x": "😀"}, 12), ({"é": 1}, 8), ({"x": "\n"}, 10),
])
def test_record_metadata_limit(record_args: dict[str, Any], data: Any, size: int) -> None:
    config = EngineConfig(max_metadata_bytes=size, max_payload_bytes=1)
    record_args["config"] = config
    result = validator.validate_record(**record_args, metadata=data, payload="X")
    assert result.metadata == data and result.metadata is not data
    assert validator.validate_metadata(data, config=config) == data
    smaller = replace(config, max_metadata_bytes=size - 1)
    with pytest.raises(errors.ValidationError, match="Metadata"):
        validator.validate_metadata(data, config=smaller)
    record_args["config"] = smaller
    with pytest.raises(errors.ValidationError, match="Metadata"):
        validator.validate_record(**record_args, metadata=data)
    assert validator.validate_metadata(None, config=smaller) is None


def test_record_document_ownership(record_args: dict[str, Any]) -> None:
    pages = {"pages": [1, 2]}
    data = {"": None, "doc": "研究", "source": pages, "other": pages,
            "values": [True, False, -2.5, {}, [], '"\\\t']}
    text = "  Vector search\n第二段  "
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    config = EngineConfig(max_metadata_bytes=len(encoded))
    record_args["config"] = config
    independent = validator.validate_metadata(data, config=config)
    first = validator.validate_record(**record_args, payload=text, metadata=data)
    record_args["vector_id"] = 43
    second = validator.validate_record(**record_args, payload="Next", metadata=data)
    with pytest.raises(errors.ValidationError):
        validator.validate_metadata(data, config=replace(config, max_metadata_bytes=len(encoded)-1))
    pages["pages"].append(3)
    assert independent == first.metadata == second.metadata == json.loads(encoded)
    independent["source"]["pages"].clear()
    first.metadata["source"]["pages"].append(4)
    assert second.metadata["source"]["pages"] == [1, 2]
    assert first.payload == text and first.vector_id == 42


@pytest.mark.parametrize("bad", [
    [], "text", 42, True, {1: "doc"}, {"x": [{False: 1}]},
    {"private": [float("nan")]}, {"x": float("inf")}, {"x": -float("inf")},
    {"x": (1, 2)}, {"x": {1}}, {"x": b"abc"}, {"x": np.ones(2)},
    {"x": np.int64(1)}, {"x": np.float64(1)}, {"x": np.bool_(True)},
    {"x": datetime(2026, 1, 1)}, {"x": UUID(int=1)}, {"x": object()},
    {"private\ud800": 1}, {"x": "private\ud800"},
])
def test_record_bad_metadata(record_args: dict[str, Any], bad: Any) -> None:
    with pytest.raises(errors.ValidationError, match="Metadata") as caught:
        validator.validate_metadata(bad, config=record_args["config"])
    assert "private" not in str(caught.value)
    with pytest.raises(errors.ValidationError, match="Metadata"):
        validator.validate_record(**record_args, metadata=bad)


def test_record_metadata_no_custom_copy(record_args: dict[str, Any]) -> None:
    class Unsafe:
        def __deepcopy__(self, memo: dict[int, object]) -> None:
            pytest.fail("A custom copy hook was invoked")

    with pytest.raises(errors.ValidationError):
        validator.validate_record(**record_args, metadata={"x": Unsafe()})


def test_record_metadata_cycles_and_depth(record_args: dict[str, Any]) -> None:
    direct = {}
    direct["self"] = direct
    items = []
    items.append(items)
    indirect = {"child": []}
    indirect["child"].append(indirect)
    for data in (direct, {"items": items}, indirect):
        with pytest.raises(errors.ValidationError, match="circular"):
            validator.validate_record(**record_args, metadata=data)
    deep = {}
    for _ in range(2000):
        deep = {"x": deep}
    with pytest.raises(errors.ValidationError):
        validator.validate_record(**record_args, metadata=deep)


def test_record_context_and_no_storage(record_args: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert isinstance(validator.validate_record(**record_args), VectorRecord)
    assert not list(tmp_path.iterdir())
    record_args["embedding"] = [1]
    with pytest.raises(errors.ValidationError, match="Expected 2, received 1"):
        validator.validate_record(**record_args)
    record_args["config"] = None
    with pytest.raises(errors.ValidationError, match="EngineConfig"):
        validator.validate_record(**record_args)
    record_args["schema"] = replace(record_args["schema"], dimensions=0)
    with pytest.raises(errors.ValidationError, match="dimensions"):
        validator.validate_record(**record_args)


@pytest.fixture
def query_args(record_args: dict[str, Any]) -> dict[str, Any]:
    return {"schema": record_args["schema"], "query_vector": [3, 4], "top_k": 1}


@pytest.mark.parametrize("size", [1, 128, 384])
@pytest.mark.parametrize("metric", list(DistanceMetric))
def test_validate_query_defaults(size: int, metric: DistanceMetric) -> None:
    schema = CollectionSchema(name="docs", dimensions=size, metric=metric)
    query = validator.validate_query(schema=schema, query_vector=[3] * size, top_k=10**12)
    assert isinstance(query, SearchQuery)
    assert query.top_k == 10**12
    assert query.index_type is query.nprobe is query.filter is None
    assert not (query.include_payload or query.include_metadata or query.guarantee_coverage)
    np.testing.assert_array_equal(query.query_vector, [3] * size)


@pytest.mark.parametrize("dtype", ["f2", "f4", "f8", "i4", "u8", ">f4"])
@pytest.mark.parametrize("readonly", [True, False])
def test_validate_query_ownership(query_args: dict[str, Any], dtype: str, readonly: bool) -> None:
    source = np.array([4, 7, 3], dtype=dtype)[::-2]
    source.flags.writeable = not readonly
    query_args["query_vector"] = source
    first = validator.validate_query(**query_args).query_vector
    second = validator.validate_query(**query_args).query_vector
    assert not np.shares_memory(first, source) and not np.shares_memory(first, second)
    assert first.dtype == np.float32 and first.flags.c_contiguous and not first.flags.writeable
    assert source.flags.writeable == (not readonly)
    if not readonly:
        source[:] = 0
    np.testing.assert_array_equal(first, [3, 4])
    with pytest.raises(ValueError):
        first[0] = 0
    with pytest.raises(ValueError):
        first.setflags(write=True)


@pytest.mark.parametrize("values", [
    [3, 4], (3, 4.0), range(3, 5), [-3.5, 4],
    [np.finfo(np.float32).max, 0], [np.finfo(np.float32).smallest_subnormal, 0], [1e-30, 0],
])
@pytest.mark.parametrize("metric", list(DistanceMetric))
def test_validate_query_record_parity(record_args: dict[str, Any], values: Any, metric: DistanceMetric) -> None:
    if isinstance(values, list):
        values = values.copy()
    schema = replace(record_args["schema"], metric=metric)
    record_args.update(schema=schema, embedding=values)
    with np.errstate(all="raise"):
        query = validator.validate_query(query_vector=values, schema=schema, top_k=1)
        record = validator.validate_record(**record_args)
    expected = np.array(values, dtype=np.float32)
    if isinstance(values, list):
        values.clear()
    np.testing.assert_array_equal(query.query_vector, expected)
    np.testing.assert_array_equal(query.query_vector, record.embedding)


@pytest.mark.parametrize("values", [[0, 0], [-0.0, 0.0], [1e-50, -1e-50]])
@pytest.mark.parametrize("metric", list(DistanceMetric))
def test_validate_query_zero(query_args: dict[str, Any], values: Any, metric: DistanceMetric) -> None:
    query_args.update(query_vector=values, schema=replace(query_args["schema"], metric=metric))
    if metric is DistanceMetric.COSINE:
        with pytest.raises(errors.ValidationError, match="nonzero"):
            validator.validate_query(**query_args)
    else:
        np.testing.assert_array_equal(validator.validate_query(**query_args).query_vector, [0, 0])


@pytest.mark.parametrize("bad", [
    None, [], [1], [1, 2, 3], np.ones((1, 2)), np.ones((2, 1)), np.ones((2, 2)),
    np.ones((1, 1, 2)), np.array(3), 4, np.array([False, True]), [1, True],
    [1, np.bool_(False)], [1j, 0], np.array([1, 2], dtype=complex), ["1", "2"],
    np.array([1, 2], dtype=object), np.ma.array([1, 2]), np.zeros(2, dtype=[("a", "i4")]),
    np.zeros(2, dtype="datetime64[D]"), np.zeros(2, dtype="timedelta64[D]"), iter([1, 2]),
    [np.inf, 1], [-np.inf, 0], [np.nan, 0], [1e40, 2], np.array([-1e40, 1]),
])
def test_validate_query_invalid_vector(query_args: dict[str, Any], bad: Any) -> None:
    query_args.update(query_vector=bad, top_k=0)
    with pytest.raises(errors.ValidationError, match="Embedding"):
        validator.validate_query(**query_args)


@pytest.mark.parametrize("field", ["top_k", "nprobe"])
@pytest.mark.parametrize("bad", [0, -1, True, False, 1.0, 1.5, "1", np.bool_(True), np.int64(10), [], {}])
def test_validate_query_positive_int(query_args: dict[str, Any], field: str, bad: Any) -> None:
    query_args[field] = bad
    with pytest.raises(errors.ValidationError, match=field):
        validator.validate_query(**query_args)


def test_validate_query_schema_and_k(query_args: dict[str, Any]) -> None:
    query_args["top_k"] = None
    with pytest.raises(errors.ValidationError, match="top_k"):
        validator.validate_query(**query_args)
    query_args["schema"] = None
    with pytest.raises(errors.ValidationError, match="CollectionSchema"):
        validator.validate_query(**query_args)


@pytest.mark.parametrize("kind, probes", [
    (None, None), (None, 8), (IndexType.BRUTE_FORCE, None), (IndexType.IVF, None),
    (IndexType.IVF, 1), (IndexType.IVF, 8), (IndexType.IVF, 10**9),
])
def test_validate_query_strategy(query_args: dict[str, Any], kind: Any, probes: Any) -> None:
    query_args["schema"] = replace(query_args["schema"], metric=DistanceMetric.DOT_PRODUCT)
    query = validator.validate_query(**query_args, index_type=kind, nprobe=probes)
    assert query.index_type is kind and query.nprobe == probes


@pytest.mark.parametrize("bad", ["brute_force", "ivf", "unknown", True, 1, DistanceMetric.COSINE])
def test_validate_query_bad_index(query_args: dict[str, Any], bad: Any) -> None:
    with pytest.raises(errors.ValidationError, match="index_type"):
        validator.validate_query(**query_args, index_type=bad)


@pytest.mark.parametrize("kind", [IndexType.LSH, IndexType.HNSW])
def test_validate_query_unsupported_index(query_args: dict[str, Any], kind: Any) -> None:
    with pytest.raises(errors.UnsupportedFeatureError, match=kind.name):
        validator.validate_query(**query_args, index_type=kind)


def test_validate_query_exact_probes(query_args: dict[str, Any]) -> None:
    with pytest.raises(errors.ValidationError, match="nprobe"):
        validator.validate_query(**query_args, index_type=IndexType.BRUTE_FORCE, nprobe=1)


@pytest.mark.parametrize("field", ["include_payload", "include_metadata", "guarantee_coverage"])
@pytest.mark.parametrize("bad", [0, 1, "true", None, np.bool_(False), [], {}])
def test_validate_query_bad_flags(query_args: dict[str, Any], field: str, bad: Any) -> None:
    with pytest.raises(errors.ValidationError, match=field):
        validator.validate_query(**query_args, **{field: bad})


@pytest.mark.parametrize("flags", range(8))
@pytest.mark.parametrize("kind", [IndexType.BRUTE_FORCE, IndexType.IVF])
def test_validate_query_flags(query_args: dict[str, Any], flags: int, kind: Any) -> None:
    names = ("include_payload", "include_metadata", "guarantee_coverage")
    options = {name: bool(flags & (1 << i)) for i, name in enumerate(names)}
    query = validator.validate_query(**query_args, index_type=kind, **options)
    assert all(getattr(query, name) is value for name, value in options.items())


@pytest.mark.parametrize("criteria", [{}, {"page": 1}, {"nested": [None, True, {"tag": "秘密"}]}])
def test_validate_query_filter_unavailable(query_args: dict[str, Any], criteria: Any) -> None:
    with pytest.raises(errors.UnsupportedFeatureError, match="filter"):
        validator.validate_query(**query_args, filter=criteria)


@pytest.mark.parametrize("bad", [
    [], "private", False, lambda: pytest.fail("filter executed"), {1: "private"},
    {"private": [{2: None}]}, {"private": np.nan}, {"private": np.inf},
    {"private": object()}, {"private": "\ud800"},
])
def test_validate_query_bad_filter(query_args: dict[str, Any], bad: Any) -> None:
    with pytest.raises(errors.ValidationError, match="filter") as caught:
        validator.validate_query(**query_args, filter=bad)
    assert "private" not in str(caught.value)


def test_validate_query_cyclic_filter(query_args: dict[str, Any]) -> None:
    criteria = {}
    criteria["self"] = criteria
    with pytest.raises(errors.ValidationError, match="circular"):
        validator.validate_query(**query_args, filter=criteria)


@pytest.fixture
def batch_args(record_args: dict[str, Any]) -> dict[str, Any]:
    return {"schema": record_args["schema"], "config": record_args["config"]}


def _row(identifier: int) -> dict[str, Any]:
    return {"vector_id": identifier, "embedding": [3, 4]}


@pytest.mark.parametrize("factory", [list, tuple, iter])
def test_validate_batch_empty(batch_args: dict[str, Any], factory: Any) -> None:
    def unexpected(identifier: int) -> bool:
        pytest.fail("Empty batch performed a lookup")

    assert validator.validate_batch(factory([]), **batch_args, existing_ids=unexpected) == []
    with pytest.raises(errors.ValidationError, match="EngineConfig"):
        validator.validate_batch([], schema=batch_args["schema"], config=None)
    with pytest.raises(errors.ValidationError, match="CollectionSchema"):
        validator.validate_batch([], schema=None, config=batch_args["config"])


@pytest.mark.parametrize("factory", [list, tuple, iter])
def test_validate_batch_order_and_models(batch_args: dict[str, Any], factory: Any) -> None:
    first = VectorRecord(vector_id=42, embedding=np.array([3, 4], dtype=np.float32))
    data = [first, _row(2**64 - 1), _row(0), _row(9)]
    result = validator.validate_batch(factory(data), **batch_args)
    assert isinstance(result, list)
    assert [r.vector_id for r in result] == [42, 2**64 - 1, 0, 9]
    assert result[0] is not first and not np.shares_memory(result[0].embedding, first.embedding)
    for r in result:
        assert r.metadata is r.payload is None
        np.testing.assert_array_equal(r.embedding, [3, 4])


@pytest.mark.parametrize("bad", [
    None, "abc", b"abc", bytearray(), 42, set(), frozenset(), np.ones((1, 2)),
    _row(1), VectorRecord(vector_id=1, embedding=np.ones(2, dtype=np.float32)),
])
def test_validate_batch_container(batch_args: dict[str, Any], bad: Any) -> None:
    with pytest.raises(errors.ValidationError, match="iterable"):
        validator.validate_batch(bad, **batch_args)


@pytest.mark.parametrize("bad", [
    None, object(), [_row(2)], {}, {"embedding": [1, 2]}, {"vector_id": 2},
    {**_row(2), "unknown": 3}, {**_row(2), "schema": None}, {**_row(2), "config": None},
    {**_row(2), 0: "invalid"}, _row(-1), _row(2**64), _row(True),
    *[{"vector_id": 2, "embedding": v} for v in (
        [1], [1, True], [1j, 2], ["1", "2"], np.array([1, 2], dtype=object),
        [1, np.nan], [1, np.inf], [1e40, 2], [0, 0],
    )],
    {**_row(2), "payload": 42}, {**_row(2), "payload": "secret\ud800"},
    {**_row(2), "metadata": []}, {**_row(2), "metadata": {1: None}},
    {**_row(2), "metadata": {"secret": [np.nan]}},
])
def test_validate_batch_bad_item(batch_args: dict[str, Any], bad: Any) -> None:
    with pytest.raises(errors.ValidationError, match="position 1") as caught:
        validator.validate_batch([_row(1), bad, _row(3)], **batch_args)
    assert isinstance(caught.value.__cause__, errors.ValidationError)
    assert "secret" not in str(caught.value)


@pytest.mark.parametrize("metric", [DistanceMetric.DOT_PRODUCT, DistanceMetric.EUCLIDEAN])
def test_validate_batch_zero(batch_args: dict[str, Any], metric: DistanceMetric) -> None:
    batch_args["schema"] = replace(batch_args["schema"], metric=metric)
    result = validator.validate_batch([{"vector_id": 1, "embedding": [0, 0]}], **batch_args)
    np.testing.assert_array_equal(result[0].embedding, [0, 0])


def test_validate_batch_metadata_rechecked(batch_args: dict[str, Any]) -> None:
    record = VectorRecord(vector_id=1, embedding=np.ones(2, dtype=np.float32), metadata={})
    record.metadata["cycle"] = record.metadata
    with pytest.raises(errors.ValidationError, match="circular"):
        validator.validate_batch([record], **batch_args)


@pytest.mark.parametrize("identifier", [0, np.int32(3), np.uint64(2**64 - 1)])
@pytest.mark.parametrize("gap", [0, 3])
def test_validate_batch_duplicates(batch_args: dict[str, Any], identifier: Any, gap: int) -> None:
    first = VectorRecord(vector_id=int(identifier), embedding=np.ones(2, dtype=np.float32))
    rows = [first, *(_row(10+i) for i in range(gap)), _row(identifier)]
    with pytest.raises(errors.DuplicateIDError, match=f"positions 0 and {gap+1}") as caught:
        validator.validate_batch(rows, **batch_args, existing_ids=lambda _: pytest.fail("early lookup"))
    assert isinstance(caught.value, errors.ValidationError)


@pytest.mark.parametrize("existing", [None, set(), {100, 101}, frozenset({4}), {5: "x"}.keys()])
def test_validate_batch_disjoint(batch_args: dict[str, Any], existing: Any) -> None:
    rows = [_row(1), _row(2)]
    first = validator.validate_batch(rows, **batch_args, existing_ids=existing)
    second = validator.validate_batch(rows, **batch_args, existing_ids=existing)
    assert [r.vector_id for r in first] == [r.vector_id for r in second] == [1, 2]
    assert rows == [_row(1), _row(2)]
    for left, right in zip(first, second, strict=True):
        assert not np.shares_memory(left.embedding, right.embedding)


@pytest.mark.parametrize("position", [0, 1, 2])
def test_validate_batch_conflicts(batch_args: dict[str, Any], position: int) -> None:
    ids = [0, 27, 2**64 - 1]
    rows = [_row(np.uint64(i)) for i in ids]
    active = {ids[position]}
    calls = []

    def lookup(identifier: int) -> bool:
        assert type(identifier) is int
        calls.append(identifier)
        return identifier in active

    for source in (active, lookup):
        with pytest.raises(errors.DuplicateIDError, match=f"position {position}"):
            validator.validate_batch(rows, **batch_args, existing_ids=source)
    assert calls == ids[:position + 1]
    assert active == {ids[position]}


@pytest.mark.parametrize("bad", [0, 1, "yes", None, np.bool_(False)])
def test_validate_batch_callback_contract(batch_args: dict[str, Any], bad: Any) -> None:
    with pytest.raises(errors.ValidationError, match="boolean"):
        validator.validate_batch([_row(1)], **batch_args, existing_ids=lambda _: bad)


@pytest.mark.parametrize("bad", [[], (), {}, 0, False, "active"])
def test_validate_batch_lookup_type(batch_args: dict[str, Any], bad: Any) -> None:
    with pytest.raises(errors.ValidationError, match="existing_ids"):
        validator.validate_batch([], **batch_args, existing_ids=bad)


@pytest.mark.parametrize("failure", [errors.StorageError("read failed"), RuntimeError("failed")])
def test_validate_batch_external_errors(batch_args: dict[str, Any], failure: Exception) -> None:
    def lookup(identifier: int) -> bool:
        raise failure

    def producer() -> Iterator[dict[str, Any]]:
        yield _row(1)
        raise failure

    with pytest.raises(type(failure)) as caught:
        validator.validate_batch([_row(1)], **batch_args, existing_ids=lookup)
    assert caught.value is failure
    with pytest.raises(type(failure)) as caught:
        validator.validate_batch(producer(), **batch_args, existing_ids=lambda _: pytest.fail("lookup"))
    assert caught.value is failure


@pytest.mark.parametrize("position", [0, 1, 2])
def test_validate_batch_local_failure(batch_args: dict[str, Any], position: int) -> None:
    rows = [_row(i) for i in range(3)]
    rows[position]["embedding"] = [0, 0]
    with pytest.raises(errors.ValidationError, match=f"position {position}"):
        validator.validate_batch(rows, **batch_args, existing_ids=lambda _: pytest.fail("lookup"))
    assert rows[position]["embedding"] == [0, 0]


@pytest.mark.parametrize("field, value", [("payload", "😀"), ("metadata", {"a": 1})])
def test_validate_batch_limits(batch_args: dict[str, Any], field: str, value: Any) -> None:
    batch_args["config"] = EngineConfig(max_payload_bytes=3, max_metadata_bytes=6)
    with pytest.raises(errors.ValidationError, match="position 1"):
        validator.validate_batch([_row(1), {**_row(2), field: value}], **batch_args)


def test_validate_batch_document_ownership(batch_args: dict[str, Any]) -> None:
    shared = np.array([3, 4], dtype=np.float32)
    metadata = {"doc": "A", "pages": [1, 2]}
    texts = ["  First chunk\n", "दूसरा अंश 📝"]
    rows = [dict(vector_id=i, embedding=shared, payload=text, metadata=metadata)
            for i, text in enumerate(texts)]
    rows.append({**_row(2), "metadata": {}, "payload": ""})
    result = validator.validate_batch(rows, **batch_args)
    rows[0].clear()
    rows.clear()
    shared[:] = 0
    metadata["pages"].clear()
    assert [r.payload for r in result] == texts + [""]
    assert result[-1].metadata == {}
    result[0].metadata["pages"].append(3)
    assert result[1].metadata == {"doc": "A", "pages": [1, 2]}
    assert not np.shares_memory(result[0].embedding, result[1].embedding)
    for r in result:
        np.testing.assert_array_equal(r.embedding, [3, 4])
        assert not r.embedding.flags.writeable


def test_validate_batch_context_once(batch_args: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    with patch.object(validator, "validate_schema", wraps=validator.validate_schema) as schema_check, \
         patch.object(validator, "validate_config", wraps=validator.validate_config) as config_check:
        calls = []

        def lookup(identifier: int) -> bool:
            calls.append(identifier)
            return False

        result = validator.validate_batch(
            (_row(i) for i in range(10)), **batch_args,
            existing_ids=lookup,
        )
        schema_check.assert_called_once()
        config_check.assert_called_once()
        assert [r.vector_id for r in result] == calls == list(range(10))
    assert not list(tmp_path.iterdir())


# Phase 1 acceptance workflows (IMPLEMENTATION_PLAN.md §4.4)


def test_phase1_schema_pair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    schemas = [
        CollectionSchema(name="docs128", dimensions=128, metric=DistanceMetric.COSINE,
                         embedding_model="model_a", embedding_model_version="v1"),
        CollectionSchema(name="docs384", dimensions=384, metric=DistanceMetric.EUCLIDEAN,
                         embedding_model="model_b", embedding_model_version="v2"),
    ]
    assert schemas[0].collection_id != schemas[1].collection_id
    for schema, other in (schemas, schemas[::-1]):
        original = replace(schema)
        vector = np.arange(schema.dimensions, dtype=np.float64)
        config = load_config(overrides={"default_top_k": 7})
        row = dict(vector_id=2**64 - 1, embedding=vector, payload="नमस्ते 😀", metadata={"page": 2})
        record = validator.validate_record(**row, schema=schema, config=config)
        query = validator.validate_query(query_vector=vector, schema=schema, top_k=config.default_top_k)
        assert query.top_k == 7
        np.testing.assert_array_equal(query.query_vector, vector)
        np.testing.assert_array_equal(record.embedding, vector)
        assert (record.vector_id, record.payload, record.metadata) == (2**64 - 1, "नमस्ते 😀", {"page": 2})
        with pytest.raises(errors.ValidationError, match="dimension"):
            validator.validate_record(**row, schema=other, config=config)
        with pytest.raises(errors.ValidationError, match="dimension"):
            validator.validate_query(query_vector=vector, schema=other, top_k=1)
        equal_size = replace(other, dimensions=schema.dimensions)
        assert validator.validate_schema(equal_size).embedding_model == other.embedding_model
        assert equal_size.embedding_model != schema.embedding_model
        assert validator.validate_schema(schema) == original == schema
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("value, expected", [
    (2**24 - 1, 16777215), (2**24, 16777216), (2**24 + 1, 16777216),
    (2**24 + 2, 16777218), (1 + 2**-24, 1.0), (1 + 3 * 2**-24, 1.000000238418579),
    (1e-50, 0.0), (-1e-50, -0.0),
])
def test_phase1_rounding(batch_args: dict[str, Any], value: float, expected: float) -> None:
    # Exact binary midpoints exercise both directions of ties-to-even rounding.
    source = np.array([value, -0.0 if abs(value) >= 1 else 2**100], dtype=np.float64)
    target = [expected, source[1]]
    row = dict(vector_id=1, embedding=source)
    with np.errstate(all="raise"):
        record = validator.validate_record(**row, **batch_args)
        query = validator.validate_query(query_vector=source, schema=batch_args["schema"], top_k=1)
        batch = validator.validate_batch([row], **batch_args)
        again = validator.validate_batch(batch, **batch_args)
    source[:] = 99
    arrays = [record.embedding, query.query_vector, batch[0].embedding, again[0].embedding]
    for i, array in enumerate(arrays):
        assert array.dtype == np.float32 and array.flags.c_contiguous and not array.flags.writeable
        np.testing.assert_array_equal(array.astype(np.float64), target)
        np.testing.assert_array_equal(np.signbit(array), np.signbit(target))
        assert not any(np.shares_memory(array, previous) for previous in arrays[:i])


@pytest.mark.parametrize("metric", list(DistanceMetric))
@pytest.mark.parametrize("value", [0.0, np.nan, np.inf, -1e40])
def test_phase1_vector_contract(batch_args: dict[str, Any], metric: DistanceMetric, value: float) -> None:
    schema = replace(batch_args["schema"], metric=metric)
    batch_args["schema"] = schema
    row = dict(vector_id=0, embedding=[value, 0])
    calls = [
        lambda: validator.validate_record(**row, **batch_args).embedding,
        lambda: validator.validate_query(query_vector=row["embedding"], schema=schema, top_k=1).query_vector,
        lambda: validator.validate_batch([row], **batch_args)[0].embedding,
    ]
    with np.errstate(all="raise"):
        settings = np.geterr()
        for i, call in enumerate(calls):
            if value == 0 and metric is not DistanceMetric.COSINE:
                np.testing.assert_array_equal(call(), [0, 0])
            else:
                with pytest.raises(errors.ValidationError) as caught:
                    call()
                assert type(caught.value) is errors.ValidationError
                if i == 2:
                    assert type(caught.value.__cause__) is errors.ValidationError
            assert np.geterr() == settings


@pytest.mark.parametrize("field", ["payload", "metadata"])
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_phase1_config_limits(tmp_path: Path, batch_args: dict[str, Any], field: str, offset: int) -> None:
    shared = ["😀", 'é"\n\\', None, True]
    metadata = {"頁": shared, "again": shared}
    payload = "😀A"
    encoded = json.dumps(metadata, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    limits = {"max_payload_bytes": len(payload.encode()), "max_metadata_bytes": len(encoded.encode())}
    key = f"max_{field}_bytes"
    path = tmp_path / "limits.json"
    path.write_text(json.dumps(limits), encoding="utf-8")
    overrides = {key: limits[key] + offset} if offset else {}
    config = load_config(path, overrides=overrides)
    overrides.clear()
    assert getattr(config, key) == limits[key] + offset
    batch_args["config"] = config
    row = dict(vector_id=2, embedding=[3, 4], payload=payload, metadata=metadata)
    if offset < 0:
        with pytest.raises(errors.ValidationError, match=field.capitalize()):
            validator.validate_record(**row, **batch_args)
        with pytest.raises(errors.ValidationError, match="position 1") as caught:
            validator.validate_batch([_row(1), row], **batch_args)
        assert field.capitalize() in str(caught.value)
        assert "😀" not in str(caught.value)
    else:
        record = validator.validate_record(**row, **batch_args)
        batch = validator.validate_batch([_row(1), row], **batch_args)
        shared.clear()
        for result in (record, batch[1]):
            assert result.payload == payload and result.metadata == json.loads(encoded)
        assert record.metadata is not None
        record.metadata.clear()
        assert batch[1].metadata == json.loads(encoded)
    assert list(tmp_path.iterdir()) == [path]


def test_phase1_batch_retry(batch_args: dict[str, Any]) -> None:
    source = np.array([3, 4], dtype=np.float32)
    first = VectorRecord(vector_id=1, embedding=source, payload="private chunk")
    last = dict(vector_id=3, embedding=source, metadata={"private": [float("inf")]})
    rows = [first, _row(2), last]
    with pytest.raises(errors.ValidationError, match="position 2") as caught:
        validator.validate_batch(rows, **batch_args, existing_ids=lambda _: pytest.fail("early lookup"))
    assert "private" not in str(caught.value)
    assert type(caught.value.__cause__) is errors.ValidationError
    assert last["metadata"] == {"private": [float("inf")]}
    assert rows[1] == _row(2) and first.payload == "private chunk"
    np.testing.assert_array_equal(source, [3, 4])
    last["metadata"] = {"page": 3}
    result = validator.validate_batch(rows, **batch_args)
    assert [r.vector_id for r in result] == [1, 2, 3]
    assert result[-1].metadata == {"page": 3}
    for lookup in ({3}, lambda identifier: identifier == 3):
        with pytest.raises(errors.DuplicateIDError, match="position 2") as conflict:
            validator.validate_batch(rows, **batch_args, existing_ids=lookup)
        assert type(conflict.value) is errors.DuplicateIDError
