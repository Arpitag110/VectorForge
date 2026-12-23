"""VectorForge domain errors.

Supply a diagnostic message without payloads, metadata or credentials.
When translating a lower-level failure, preserve its cause with raise ... from.
"""

__all__ = [
    "VectorForgeError",
    "ValidationError",
    "DuplicateIDError",
    "CollectionExistsError",
    "CollectionNotFoundError",
    "RecordNotFoundError",
    "UnsupportedFeatureError",
    "StorageError",
    "CorruptStorageError",
    "UnsupportedFormatError",
    "CommitUncertainError",
]


class VectorForgeError(Exception):
    """Base class for expected VectorForge failures."""

    def __init__(self, message: str) -> None:
        super().__init__(message)


class ValidationError(VectorForgeError):
    """Caller input, schema, configuration or operation parameters are invalid."""


class DuplicateIDError(ValidationError):
    """An insertion repeats an active vector ID or an ID in the same batch."""


class CollectionExistsError(VectorForgeError):
    """A collection name is already registered in the catalog."""


class CollectionNotFoundError(VectorForgeError):
    """The requested collection has no catalog entry."""


class RecordNotFoundError(VectorForgeError):
    """An explicit lookup found no active record for the requested vector ID."""


class UnsupportedFeatureError(VectorForgeError):
    """A recognized feature is unavailable and has no documented fallback."""


class StorageError(VectorForgeError):
    """A storage operation failed. Retry safety depends on the publication state."""


class CorruptStorageError(StorageError):
    """Required persistent data is missing, malformed or inconsistent."""


class UnsupportedFormatError(StorageError):
    """A recognized persistent format or version cannot be read by this engine."""


class CommitUncertainError(StorageError):
    """Publication or durability is uncertain. Recover and reconcile before retrying."""


class StaleIndexError(VectorForgeError):
    """Internal signal that an index no longer matches the query snapshot."""
