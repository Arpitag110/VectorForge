"""In-memory validation of schemas, records, queries and batches."""

import json
import math
from collections.abc import Callable, Iterable, Mapping, Sequence, Set
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unicodedata import category
from uuid import UUID

import numpy as np

from .config import EngineConfig, validate_config
from .enums import DataType, DistanceMetric, IndexType
from .exceptions import DuplicateIDError, UnsupportedFeatureError, ValidationError
from .models import CollectionSchema, FilterSpec, Float32Vector, Metadata, SearchQuery, VectorRecord

__all__ = ["validate_schema", "validate_record", "validate_metadata", "validate_query", "validate_batch"]

type _EmbeddingInput = np.ndarray | Sequence[int | float | np.integer | np.floating]
type _RecordInput = VectorRecord | Mapping[str, object]
type _IDLookup = Set[int] | Callable[[int], bool]
_MAX_VECTOR_ID = (1 << 64) - 1
_FLOAT32_MAX = float(np.finfo(np.float32).max)

_MAX_DIMENSIONS = (1 << 32) - 1  # The v1 dimension field is unsigned 32-bit.
_SUPPORTED_SCHEMA_VERSION = 1


def _validate_text(value: str, field: str) -> None:
    """Preserve valid identifiers exactly, including case and internal spaces."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a nonempty, nonblank string.")
    if value != value.strip():
        raise ValidationError(f"{field} must not have surrounding whitespace.")
    if any(category(char) == "Cc" for char in value):
        raise ValidationError(f"{field} must not contain control characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationError(f"{field} must contain valid Unicode.") from exc


def _validate_collection_name(name: str) -> None:
    _validate_text(name, "Collection name")
    if name in (".", ".."):
        raise ValidationError("Collection name must not be '.' or '..'.")
    if "/" in name or "\\" in name:
        raise ValidationError("Collection name must not contain path separators.")


def _validate_provenance(schema: CollectionSchema) -> None:
    if schema.embedding_model is not None:
        _validate_text(schema.embedding_model, "embedding_model")
    if schema.embedding_model_version is not None:
        _validate_text(schema.embedding_model_version, "embedding_model_version")
        if schema.embedding_model is None:
            raise ValidationError("embedding_model_version requires embedding_model.")


def _canonical_timestamp(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise ValidationError("created_at must be a datetime instance.")
    try:
        offset = value.utcoffset()
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValidationError("created_at has an invalid UTC offset.") from exc
    if offset is None:
        raise ValidationError("created_at must be timezone-aware.")
    if offset != timedelta(0):
        raise ValidationError("created_at must use UTC.")
    # A zero offset has already been established, so no clock adjustment is needed.
    return value.replace(tzinfo=UTC)


def validate_schema(schema: CollectionSchema) -> CollectionSchema:
    """Return an independent, immutable v1 schema with a canonical UTC timestamp.

    Raise ValidationError at the first invalid field. The catalog is responsible
    for detecting duplicate names and collection identities.
    """
    if not isinstance(schema, CollectionSchema):
        raise ValidationError("Expected a CollectionSchema instance.")
    if not isinstance(schema.collection_id, UUID):
        raise ValidationError("collection_id must be a UUID instance.")
    _validate_collection_name(schema.name)
    if type(schema.dimensions) is not int or not 1 <= schema.dimensions <= _MAX_DIMENSIONS:
        raise ValidationError(
            f"Collection dimensions must be an integer between 1 and {_MAX_DIMENSIONS}."
        )
    if schema.dtype is not DataType.FLOAT32:
        raise ValidationError("Collection dtype must be DataType.FLOAT32.")
    # StrEnum members compare equal to strings, so check the enum type explicitly.
    if not isinstance(schema.metric, DistanceMetric):
        raise ValidationError("Collection metric must be a supported DistanceMetric.")
    _validate_provenance(schema)
    created_at = _canonical_timestamp(schema.created_at)
    if type(schema.schema_version) is not int or schema.schema_version != _SUPPORTED_SCHEMA_VERSION:
        raise ValidationError(f"schema_version must be the integer {_SUPPORTED_SCHEMA_VERSION}.")
    return replace(schema, created_at=created_at)


def _validate_vector_id(value: int | np.integer) -> int:
    if isinstance(value, (bool, np.bool_, np.timedelta64)) or not isinstance(value, (int, np.integer)):
        raise ValidationError("vector_id must be a Python or NumPy integer.")
    result = int(value)
    if not 0 <= result <= _MAX_VECTOR_ID:
        raise ValidationError(f"vector_id must be between 0 and {_MAX_VECTOR_ID}.")
    return result


def _validate_embedding(embedding: _EmbeddingInput, schema: CollectionSchema) -> Float32Vector:
    """Check original types before casting can hide booleans, strings or complex data."""
    if isinstance(embedding, np.ndarray):
        if np.ma.isMaskedArray(embedding) or embedding.dtype.kind not in "iuf":
            raise ValidationError("Embedding must be an unmasked real numeric array.")
        values = np.asarray(embedding)
        if values.ndim != 1:
            raise ValidationError(f"Embedding must be one-dimensional. Received {values.ndim} dimensions.")
    elif isinstance(embedding, Sequence) and not isinstance(embedding, (str, bytes, bytearray, memoryview)):
        values = embedding
    else:
        raise ValidationError("Embedding must be a one-dimensional real numeric sequence or array.")

    try:
        size = len(values)
    except OverflowError as exc:
        raise ValidationError("Embedding length exceeds the supported dimensions.") from exc
    if size != schema.dimensions:
        raise ValidationError(f"Embedding dimension mismatch. Expected {schema.dimensions}, received {size}.")

    if isinstance(values, np.ndarray):
        if values.dtype.kind == "f":
            if not np.isfinite(values).all():
                raise ValidationError("Embedding contains NaN or infinity.")
            if values.dtype.itemsize > 4 and (values.max() > _FLOAT32_MAX or values.min() < -_FLOAT32_MAX):
                raise ValidationError("Embedding exceeds the finite Float32 range.")
    else:
        # A mixed sequence can lose its original types during NumPy inference.
        values = list(values)
        for item in values:
            if isinstance(item, (bool, np.bool_, np.timedelta64)) or not isinstance(
                item, (int, float, np.integer, np.floating)
            ):
                raise ValidationError("Embedding elements must be real numeric scalars.")
            if isinstance(item, (float, np.floating)) and not np.isfinite(item):
                raise ValidationError("Embedding contains NaN or infinity.")
            number = int(item) if isinstance(item, (int, np.integer)) else np.longdouble(item)
            if not -_FLOAT32_MAX <= number <= _FLOAT32_MAX:
                raise ValidationError("Embedding exceeds the finite Float32 range.")

    try:
        with np.errstate(over="raise", invalid="raise", under="ignore"):
            vector = np.ascontiguousarray(values, dtype=np.float32)
    except (TypeError, ValueError, OverflowError, FloatingPointError) as exc:
        raise ValidationError("Embedding cannot be represented as Float32.") from exc
    if vector.shape != (schema.dimensions,) or not np.isfinite(vector).all():
        raise ValidationError("Expected a finite one-dimensional Float32 embedding.")
    if schema.metric is DistanceMetric.COSINE:
        # Widen before squaring so even the smallest Float32 subnormal survives.
        wide = vector.astype(np.float64)
        if np.sum(wide * wide) == 0:
            raise ValidationError("Cosine similarity requires a nonzero embedding after Float32 conversion.")
    return vector


def _encode_payload(payload: str | None, limit: int) -> bytes | None:
    """Validate once and let storage reuse the exact bytes counted."""
    if payload is None:
        return None
    if type(payload) is not str:
        raise ValidationError("Payload must be a string or None.")
    if len(payload) > limit:
        raise ValidationError(f"Payload exceeds the configured limit of {limit} bytes.")
    try:
        data = payload.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationError("Payload must contain valid UTF-8 text.") from exc
    if len(data) > limit:
        raise ValidationError(f"Payload exceeds the configured limit of {limit} bytes.")
    return data


def _check_metadata(metadata: Metadata | None, limit: int) -> None:
    if metadata is not None:
        _check_json_object(metadata, "Metadata", limit)


def _check_json_object(data: Metadata, field: str, limit: int | None = None) -> None:
    """Count compact JSON bytes during traversal, stopping at the first excess.

    Encode only scalar tokens. Counting punctuation separately lets us check
    original key and container types before JSON can silently coerce them.
    """
    if type(data) is not dict:
        raise ValidationError(f"{field} must be a dictionary or None.")
    active: set[int] = set()
    checked: set[int] = set()
    remaining = limit

    def consume(count: int) -> None:
        nonlocal remaining
        if remaining is None:
            return
        remaining -= count
        if remaining < 0:
            raise ValidationError(f"Metadata exceeds the configured limit of {limit} bytes.")

    def visit(value: object) -> None:
        if type(value) is dict or type(value) is list:
            if id(value) in active:
                raise ValidationError(f"{field} contains a circular reference.")
            if id(value) in checked:
                return
            active.add(id(value))
            consume(2 + max(0, len(value) - 1))  # Braces or brackets and commas.
            if isinstance(value, dict):
                for key, child in value.items():
                    if type(key) is not str:
                        raise ValidationError(f"{field} keys must be strings.")
                    visit(key)
                    consume(1)  # Colon.
                    visit(child)
            else:
                for child in value:
                    visit(child)
            active.remove(id(value))
            # Only unmetered filters can skip shared subtrees. Metadata must
            # count every occurrence in its serialized representation.
            if limit is None:
                checked.add(id(value))
            return
        if value is not None and type(value) not in (str, int, float, bool):
            raise ValidationError(f"{field} contains an unsupported JSON value type.")
        if type(value) is float and not math.isfinite(value):
            raise ValidationError(f"{field} contains a nonfinite number.")
        if remaining is None:
            if type(value) is str:
                value.encode("utf-8")
            return
        if type(value) is str and len(value) + 2 > remaining:
            raise ValidationError(f"Metadata exceeds the configured limit of {limit} bytes.")
        token = json.dumps(value, ensure_ascii=False, allow_nan=False)
        consume(len(token.encode("utf-8")))

    try:
        visit(data)
    except UnicodeEncodeError as exc:
        raise ValidationError(f"{field} must contain valid UTF-8 text.") from exc
    except (ValueError, OverflowError) as exc:
        raise ValidationError(f"{field} exceeds JSON encoder limits.") from exc
    except RecursionError as exc:
        raise ValidationError(f"{field} nesting exceeds the supported depth.") from exc


def validate_metadata(metadata: Metadata | None, *, config: EngineConfig) -> Metadata | None:
    """Validate strict JSON and return an independently owned metadata object."""
    validate_config(config)
    _check_metadata(metadata, config.max_metadata_bytes)
    try:
        return deepcopy(metadata)
    except RecursionError as exc:
        raise ValidationError("Metadata nesting exceeds the supported depth.") from exc


def validate_record(
    *,
    vector_id: int | np.integer,
    embedding: _EmbeddingInput,
    schema: CollectionSchema,
    config: EngineConfig,
    payload: str | None = None,
    metadata: Metadata | None = None,
) -> VectorRecord:
    """Validate raw inputs and return an owned record without normalizing its vector.

    Raise ValidationError for invalid fields. ID uniqueness belongs to the
    batch and collection layers.
    """
    schema = validate_schema(schema)
    validate_config(config)
    return _validate_record_components(
        vector_id=vector_id, embedding=embedding, schema=schema, config=config,
        payload=payload, metadata=metadata,
    )


def _validate_record_components(
    *,
    vector_id: int | np.integer,
    embedding: _EmbeddingInput,
    schema: CollectionSchema,
    config: EngineConfig,
    payload: str | None = None,
    metadata: Metadata | None = None,
) -> VectorRecord:
    """Validate one record against an already checked schema and configuration."""
    identifier = _validate_vector_id(vector_id)
    vector = _validate_embedding(embedding, schema)
    _encode_payload(payload, config.max_payload_bytes)
    _check_metadata(metadata, config.max_metadata_bytes)
    # VectorRecord owns the final numerical buffer and deep-copies metadata.
    try:
        return VectorRecord(vector_id=identifier, embedding=vector, payload=payload, metadata=metadata)
    except RecursionError as exc:
        raise ValidationError("Metadata nesting exceeds the supported depth.") from exc


def _require_positive_int(value: int, field: str) -> None:
    if type(value) is not int or value <= 0:
        raise ValidationError(f"{field} must be a positive integer.")


def validate_query(
    *,
    query_vector: _EmbeddingInput,
    schema: CollectionSchema,
    top_k: int,
    index_type: IndexType | None = None,
    nprobe: int | None = None,
    filter: FilterSpec | None = None,
    include_payload: bool = False,
    include_metadata: bool = False,
    guarantee_coverage: bool = False,
) -> SearchQuery:
    """Validate a raw request and return a query owning its unnormalized vector.

    Index availability, the upper probe bound and fallback decisions require
    a collection snapshot and belong to the future planner.
    """
    schema = validate_schema(schema)
    vector = _validate_embedding(query_vector, schema)
    _require_positive_int(top_k, "top_k")
    if index_type is not None and not isinstance(index_type, IndexType):
        raise ValidationError("index_type must be an IndexType member or None.")
    if index_type in (IndexType.LSH, IndexType.HNSW):
        raise UnsupportedFeatureError(f"{index_type.name} search is unavailable.")
    if nprobe is not None:
        _require_positive_int(nprobe, "nprobe")
        if index_type is IndexType.BRUTE_FORCE:
            raise ValidationError("nprobe cannot be supplied with brute-force search.")
    for field, value in (
        ("include_payload", include_payload),
        ("include_metadata", include_metadata),
        ("guarantee_coverage", guarantee_coverage),
    ):
        if type(value) is not bool:
            raise ValidationError(f"{field} must be a boolean.")
    if filter is not None:
        _check_json_object(filter, "filter")
        raise UnsupportedFeatureError("Metadata filtering is unavailable.")
    return SearchQuery(
        query_vector=vector,
        top_k=top_k,
        index_type=index_type,
        nprobe=nprobe,
        include_payload=include_payload,
        include_metadata=include_metadata,
        guarantee_coverage=guarantee_coverage,
    )


def _batch_record(
    item: _RecordInput, schema: CollectionSchema, config: EngineConfig
) -> VectorRecord:
    if isinstance(item, VectorRecord):
        return _validate_record_components(
            vector_id=item.vector_id, embedding=item.embedding, payload=item.payload,
            metadata=item.metadata, schema=schema, config=config,
        )
    if not isinstance(item, Mapping):
        raise ValidationError("Expected a record mapping or VectorRecord.")
    fields = dict(item)
    if any(type(k) is not str or k not in ("vector_id", "embedding", "payload", "metadata")
           for k in fields):
        raise ValidationError("Unknown record field.")
    for required in ("vector_id", "embedding"):
        if required not in fields:
            raise ValidationError(f"Missing required field {required}.")
    return _validate_record_components(schema=schema, config=config, **fields)


def validate_batch(
    records: Iterable[_RecordInput],
    *,
    schema: CollectionSchema,
    config: EngineConfig,
    existing_ids: _IDLookup | None = None,
) -> list[VectorRecord]:
    """Return all validated records in input order or raise without returning a prefix.

    Consume a finite ordered iterable once. Use raw mappings to preserve source
    types for validation. An existing model can only expose its current values.
    The caller supplies a stable active-ID set or read-only membership callback.
    """
    schema = validate_schema(schema)
    validate_config(config)
    if isinstance(records, (str, bytes, bytearray, memoryview, Mapping, Set, np.ndarray)):
        raise ValidationError("Expected an ordered iterable of records.")
    try:
        iterator = iter(records)
    except TypeError as exc:
        raise ValidationError("Expected an ordered iterable of records.") from exc
    if existing_ids is not None and not isinstance(existing_ids, Set) and not callable(existing_ids):
        raise ValidationError("existing_ids must be a set, a callback or None.")

    validated: list[VectorRecord] = []
    first_position: dict[int, int] = {}
    for position, item in enumerate(iterator):
        try:
            record = _batch_record(item, schema, config)
        except ValidationError as exc:
            raise ValidationError(f"Invalid record at batch position {position}. {exc}") from exc
        identifier = record.vector_id
        if identifier in first_position:
            raise DuplicateIDError(
                f"Vector ID {identifier} occurs at batch positions "
                f"{first_position[identifier]} and {position}."
            )
        first_position[identifier] = position
        validated.append(record)

    # Do not consult the caller's directory until all local validation succeeds.
    if existing_ids is not None:
        for position, record in enumerate(validated):
            identifier = record.vector_id
            if isinstance(existing_ids, Set):
                conflict = identifier in existing_ids
            else:
                conflict = existing_ids(identifier)
                if type(conflict) is not bool:
                    raise ValidationError("existing_ids callback must return a boolean.")
            if conflict:
                raise DuplicateIDError(
                    f"Vector ID {identifier} at batch position {position} already exists in the collection."
                )
    return validated
