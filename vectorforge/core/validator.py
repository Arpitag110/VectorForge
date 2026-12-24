"""Pure validation of logical collection schemas and individual records."""

import json
import math
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unicodedata import category
from uuid import UUID

import numpy as np

from .config import EngineConfig, validate_config
from .enums import DataType, DistanceMetric
from .exceptions import ValidationError
from .models import CollectionSchema, Float32Vector, Metadata, VectorRecord

__all__ = ["validate_schema", "validate_record", "validate_metadata"]

type _EmbeddingInput = np.ndarray | Sequence[int | float | np.integer | np.floating]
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


def _check_payload(payload: str | None, limit: int) -> None:
    if payload is None:
        return
    if type(payload) is not str:
        raise ValidationError("Payload must be a string or None.")
    try:
        if len(payload) > limit or len(payload.encode("utf-8")) > limit:
            raise ValidationError(f"Payload exceeds the configured limit of {limit} bytes.")
    except UnicodeEncodeError as exc:
        raise ValidationError("Payload must contain valid UTF-8 text.") from exc


def _check_metadata(metadata: Metadata | None, limit: int) -> None:
    """Count compact JSON bytes during traversal, stopping at the first excess.

    Encode only scalar tokens. Counting punctuation separately lets us check
    original key and container types before JSON can silently coerce them.
    """
    if metadata is None:
        return
    if type(metadata) is not dict:
        raise ValidationError("Metadata must be a dictionary or None.")
    active: set[int] = set()
    remaining = limit

    def consume(count: int) -> None:
        nonlocal remaining
        remaining -= count
        if remaining < 0:
            raise ValidationError(f"Metadata exceeds the configured limit of {limit} bytes.")

    def visit(value: object) -> None:
        if type(value) is dict or type(value) is list:
            if id(value) in active:
                raise ValidationError("Metadata contains a circular reference.")
            active.add(id(value))
            consume(2 + max(0, len(value) - 1))  # Braces or brackets and commas.
            if isinstance(value, dict):
                for key, child in value.items():
                    if type(key) is not str:
                        raise ValidationError("Metadata keys must be strings.")
                    visit(key)
                    consume(1)  # Colon.
                    visit(child)
            else:
                for child in value:
                    visit(child)
            active.remove(id(value))
            return
        if value is not None and type(value) not in (str, int, float, bool):
            raise ValidationError("Metadata contains an unsupported JSON value type.")
        if type(value) is float and not math.isfinite(value):
            raise ValidationError("Metadata contains a nonfinite number.")
        if type(value) is str and len(value) + 2 > remaining:
            raise ValidationError(f"Metadata exceeds the configured limit of {limit} bytes.")
        token = json.dumps(value, ensure_ascii=False, allow_nan=False)
        consume(len(token.encode("utf-8")))

    try:
        visit(metadata)
    except UnicodeEncodeError as exc:
        raise ValidationError("Metadata must contain valid UTF-8 text.") from exc
    except (ValueError, OverflowError) as exc:
        raise ValidationError("Metadata exceeds JSON encoder limits.") from exc
    except RecursionError as exc:
        raise ValidationError("Metadata nesting exceeds the supported depth.") from exc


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
    identifier = _validate_vector_id(vector_id)
    vector = _validate_embedding(embedding, schema)
    _check_payload(payload, config.max_payload_bytes)
    _check_metadata(metadata, config.max_metadata_bytes)
    # VectorRecord owns the final numerical buffer and deep-copies metadata.
    try:
        return VectorRecord(vector_id=identifier, embedding=vector, payload=payload, metadata=metadata)
    except RecursionError as exc:
        raise ValidationError("Metadata nesting exceeds the supported depth.") from exc
