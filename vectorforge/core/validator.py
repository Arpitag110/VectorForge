"""Pure validation of logical collection schemas."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unicodedata import category
from uuid import UUID

from .enums import DataType, DistanceMetric
from .exceptions import ValidationError
from .models import CollectionSchema

__all__ = ["validate_schema"]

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
