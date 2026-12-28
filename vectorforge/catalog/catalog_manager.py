"""Single-process catalog snapshots. The owner prepares and syncs collections first."""

import json
import os
from contextlib import contextmanager, suppress
from dataclasses import fields
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Iterator, Self
from uuid import UUID

from ..core.config import EngineConfig, validate_config
from ..core.enums import DataType, DistanceMetric
from ..core.exceptions import (
    CollectionExistsError, CollectionNotFoundError, CommitUncertainError,
    CorruptStorageError, StorageError, UnsupportedFormatError, ValidationError,
)
from ..core.models import CollectionManifest, CollectionSchema
from ..core.validator import _validate_collection_name, validate_schema
from ..storage.binary_file import BinaryFile
from ..storage.file_header import FileHeader, FileHeaderCodec, FileKind
from ._json_file import _check, _sync_parent, decode_object, publish
from .manifest_manager import ManifestManager

__all__ = ["CatalogManager"]

_VERSION = 1
_LOCK = RLock()  # Serialize catalog publications across local handles, including first creation.
_HEADER = FileHeaderCodec.HEADER_SIZE


@contextmanager
def _access() -> Iterator[None]:
    with _LOCK:
        try:
            yield
        except FileNotFoundError as exc:
            raise CorruptStorageError("Required catalog or collection path is missing.") from exc
        except OSError as exc:
            raise StorageError("Catalog filesystem operation failed.") from exc


def _read(path: Path) -> dict:
    _check(path)
    return decode_object(path.read_bytes(), path.name)


def _version(obj: dict, field: str = "format_version") -> None:
    if type(obj.get(field)) is not int:
        raise CorruptStorageError(f"Invalid {field}.")
    if obj[field] != _VERSION:
        raise UnsupportedFormatError(f"Unsupported catalog dependency or catalog {field}.")


def _uuid(value: str) -> UUID:
    if not isinstance(value, str):
        raise CorruptStorageError("Expected a canonical UUID string.")
    try:
        uid = UUID(value)
    except ValueError as exc:
        raise CorruptStorageError("Malformed collection UUID.") from exc
    if str(uid) != value:
        raise CorruptStorageError("Noncanonical collection UUID.")
    return uid


def _read_schema(path: Path) -> CollectionSchema:
    data = _read(path)
    _version(data, "schema_version")
    required = {field.name for field in fields(CollectionSchema)}
    optional = {"embedding_model", "embedding_model_version"}
    if not (required - optional <= data.keys() <= required):
        raise CorruptStorageError("Invalid schema fields.")
    try:
        data["collection_id"] = _uuid(data["collection_id"])
        data["metric"] = DistanceMetric(data["metric"])
        data["dtype"] = DataType(data["dtype"])
        data["created_at"] = datetime.fromisoformat(data["created_at"])
        return validate_schema(CollectionSchema(**data))
    except (ValueError, TypeError, ValidationError) as exc:
        raise CorruptStorageError("Invalid collection schema.") from exc


def _check_files(folder: Path, schema: CollectionSchema, *, initial: bool) -> None:
    """Gate registration on the exact initial state. Never publish or repair manifests."""
    manager = ManifestManager(config=EngineConfig(data_root=folder.parent.parent), schema=schema)
    state = manager.read()
    if initial and state != CollectionManifest():
        raise CorruptStorageError("Registration requires the initial empty manifest.")
    generation = state.storage_generation
    sizes = manager.expected_lengths(state)
    _check(folder/"indexes", directory=True)
    _check(folder/"storage", directory=True)
    storage = folder/"storage"/f"generation_{generation:03d}"
    _check(storage, directory=True)
    for kind, size in sizes.items():
        file = storage/(kind.name.lower() + ".vf")
        _check(file)
        expected = FileHeader(file_kind=kind, generation=generation,
                              collection_uuid=schema.collection_id,
                              dimensions=schema.dimensions if kind is FileKind.VECTORS else 0)
        with BinaryFile.open(file) as handle:
            physical = handle.size()
            if not _HEADER <= size <= physical or (initial and physical != _HEADER):
                raise CorruptStorageError("Collection file length is inconsistent.")
            FileHeaderCodec.read(handle, expected)


def _publish(path: Path, registry: dict[str, CollectionSchema]) -> None:
    document = {"format_version": _VERSION,
                "collections": {name: str(s.collection_id) for name, s in registry.items()}}
    publish(path, document, _sync_parent)


class CatalogManager:
    """One validated registry snapshot. Use create or open before accessing it.

    Use one owner per database. Reads use the last loaded snapshot. Registration
    rereads the current catalog under a process-local lock to preserve other entries.
    """

    def __init__(self, config: EngineConfig) -> None:
        validate_config(config)
        self._root = config.data_root.absolute()
        self._path = self._root/"catalog.json"
        self._folders = self._root/"collections"
        self._names: dict[str, CollectionSchema] | None = None
        self._ids: dict[UUID, CollectionSchema] = {}

    def _layout(self) -> None:
        _check(self._root, directory=True)
        _check(self._folders, directory=True)

    def _install(self, registry: dict[str, CollectionSchema]) -> None:
        self._ids = {s.collection_id: s for s in registry.values()}
        self._names = registry

    def _snapshot(self) -> dict[str, CollectionSchema]:
        if self._names is None:
            raise StorageError("Open or reload the catalog first.")
        return self._names

    def create(self) -> Self:
        """Initialize a new database root. Never reconstruct a missing catalog implicitly."""
        with _access():
            self._root.mkdir(parents=True, exist_ok=True)
            _check(self._root, directory=True)
            if os.path.lexists(self._path):
                raise StorageError("Catalog already exists.")
            try:
                self._folders.mkdir()
            except FileExistsError:
                created = False
            else:
                created = True
            self._layout()
            if any(self._folders.iterdir()):
                raise StorageError("Cannot initialize over existing collection data.")
            try:
                _publish(self._path, {})
            except CommitUncertainError:
                raise
            except StorageError:
                # An empty layout left by this failed first publication would
                # look like a lost catalog on retry. Never remove existing data.
                if created:
                    with suppress(OSError):
                        self._folders.rmdir()
                raise
            self._install({})
            return self

    def _load(self) -> dict[str, CollectionSchema]:
        self._layout()
        doc = _read(self._path)
        _version(doc)
        if set(doc) != {"format_version", "collections"} or not isinstance(doc["collections"], dict):
            raise CorruptStorageError("Invalid catalog structure.")
        registry = {}
        seen = set()
        for name, value in doc["collections"].items():
            uid = _uuid(value)
            if uid in seen:
                raise CorruptStorageError("Duplicate collection UUID.")
            seen.add(uid)
            folder = self._folders/str(uid)
            _check(folder, directory=True)
            schema = _read_schema(folder/"schema.json")
            if schema.collection_id != uid or schema.name != name:
                raise CorruptStorageError("Catalog and schema identities disagree.")
            _check_files(folder, schema, initial=False)
            registry[name] = schema
        return registry

    def _reload(self) -> dict[str, CollectionSchema]:
        self._names = None
        self._ids.clear()
        registry = self._load()
        self._install(registry)
        return registry

    def open(self) -> Self:
        """Load or reload all registered identities. A failed reload invalidates reads."""
        with _access():
            self._reload()
            return self

    def register(self, schema: CollectionSchema) -> None:
        """Publish a prepared, synchronized collection. Never modify its files."""
        schema = validate_schema(schema)
        if type(schema.collection_id) is not UUID:
            raise ValidationError("Expected a collection UUID.")
        with _access():
            self._snapshot()
            current = self._reload()
            if schema.name in current or schema.collection_id in self._ids:
                raise CollectionExistsError("Collection name or UUID already registered.")
            folder = self._folders/str(schema.collection_id)
            _check(folder, directory=True)
            actual = _read_schema(folder/"schema.json")
            if actual != schema:
                raise CorruptStorageError("Prepared schema differs from registration.")
            _check_files(folder, actual, initial=True)
            registry = {**current, actual.name: actual}
            try:
                _publish(self._path, registry)
            except CommitUncertainError:
                self._names = None
                self._ids.clear()
                raise
            self._install(registry)

    def lookup(self, name: str) -> CollectionSchema:
        """Resolve a case-sensitive validated collection name."""
        _validate_collection_name(name)
        with _LOCK:
            try:
                return self._snapshot()[name]
            except KeyError as exc:
                raise CollectionNotFoundError("Unknown collection name.") from exc

    def lookup_uuid(self, uid: UUID) -> CollectionSchema:
        """Resolve a public UUID object without accepting a path."""
        if type(uid) is not UUID:
            raise ValidationError("Expected a collection UUID.")
        with _LOCK:
            self._snapshot()
            try:
                return self._ids[uid]
            except KeyError as exc:
                raise CollectionNotFoundError("Unknown collection UUID.") from exc

    def list_collections(self) -> tuple[CollectionSchema, ...]:
        """Return immutable schemas in deterministic name order."""
        with _LOCK:
            registry = self._snapshot()
            return tuple(registry[name] for name in sorted(registry))

    def collection_path(self, uid: UUID) -> Path:
        """Resolve a registered UUID beneath the trusted root."""
        with _access():
            self.lookup_uuid(uid)
            self._layout()
            folder = self._folders/str(uid)
            _check(folder, directory=True)
            return folder

    def orphan_directories(self) -> tuple[Path, ...]:
        """Refresh before reporting unregistered directories, including staging remnants."""
        with _access():
            self._snapshot()
            self._reload()
            names = {str(uid) for uid in self._ids}
            result = []
            for path in self._folders.iterdir():
                if path.is_symlink() or path.is_junction():
                    raise CorruptStorageError("Unsafe link under collections.")
                if path.name not in names and path.is_dir():
                    result.append(path)
            return tuple(sorted(result))
