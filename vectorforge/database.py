"""Single-owner database lifecycle and catalog-last collection creation.

The ownership file stays in place. Its open OS lock, never its existence,
indicates ownership. Use a stable local filesystem and close before forking.
"""

import os
from contextlib import ExitStack
from dataclasses import asdict, replace
from io import FileIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from types import TracebackType
from typing import Self
from uuid import UUID, uuid4

from .catalog._json_file import _check, _sync_parent, publish
from .catalog.catalog_manager import CatalogManager
from .catalog.manifest_manager import ManifestManager
from .collection import Collection
from .core.config import EngineConfig, load_config, validate_config
from .core.enums import DataType, DistanceMetric
from .core.exceptions import (
    CollectionExistsError, CollectionNotFoundError, CommitUncertainError,
    CorruptStorageError, StorageError, ValidationError,
)
from .core.models import CollectionSchema
from .core.validator import validate_schema
from .storage.metadata_store import MetadataStore
from .storage.payload_store import PayloadStore
from .storage.record_directory import RecordDirectory
from .storage.vector_store import VectorStore

__all__ = ["VectorForge"]


def _acquire(root: Path) -> FileIO:
    """Keep the descriptor open for the lifetime of the database."""
    path = root / ".vectorforge.lock"
    if os.path.lexists(path):
        _check(path)
    handle = FileIO(path, "a+")
    try:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise StorageError("Cannot acquire exclusive database ownership.") from exc
    except BaseException:
        handle.close()
        raise
    return handle


class VectorForge:
    """Own one database root and its live collection sessions."""

    @classmethod
    def open(cls, path: str | Path | None = None, *, config: EngineConfig | None = None) -> Self:
        """Open an existing database or initialize a new root. Explicit path wins."""
        settings = EngineConfig() if config is None else config
        validate_config(settings)
        if path is not None:
            settings = replace(settings, data_root=load_config(overrides={"data_root": path}).data_root)
        return cls(settings)

    def __init__(self, config: EngineConfig) -> None:
        validate_config(config)
        self._lock = RLock()
        self._pid = os.getpid()
        self._config = replace(config, data_root=config.data_root.absolute())
        root = self._config.data_root
        self._folders = root / "collections"
        self._catalog = CatalogManager(self._config)
        self._collections: dict[UUID, Collection] = {}
        try:
            root.mkdir(parents=True, exist_ok=True)
            _check(root, directory=True)
            self._owner = _acquire(root)
            try:
                if os.path.lexists(root / "catalog.json"):
                    self._catalog.open()
                elif os.path.lexists(self._folders):
                    raise CorruptStorageError("Missing catalog in an existing database layout.")
                else:
                    _sync_parent(root.parent)
                    self._catalog.create()
            except BaseException:
                self._owner.close()
                raise
        except OSError as exc:
            raise StorageError("Cannot open database root.") from exc

    @property
    def config(self) -> EngineConfig:
        """Effective immutable configuration with an absolute data root."""
        return self._config

    @property
    def closed(self) -> bool:
        """Whether this process has a usable ownership handle."""
        return self._owner.closed or self._pid != os.getpid()

    def _require_open(self) -> None:
        if self.closed:
            raise StorageError("Database is closed or belongs to a different process.")

    def _stage(self, staging: Path, schema: CollectionSchema) -> Path:
        """Prepare a private UUID directory using the existing manifest path contract."""
        config = replace(self._config, data_root=staging)
        folder = staging / "collections" / str(schema.collection_id)
        folder.mkdir(parents=True)
        document = asdict(schema)
        document.update(collection_id=str(schema.collection_id), created_at=schema.created_at.isoformat())
        publish(folder / "schema.json", document, _sync_parent)

        storage = folder / "storage" / "generation_001"
        storage.mkdir(parents=True)
        (folder / "indexes").mkdir()
        files = replace(config, data_root=storage)
        for store in (VectorStore, PayloadStore, MetadataStore, RecordDirectory):
            with store(config=files, schema=schema, generation=1).create() as handle:
                handle.flush_and_sync()
        ManifestManager(config=config, schema=schema).create()
        for directory in (storage, storage.parent, folder / "indexes", folder, folder.parent, staging):
            _sync_parent(directory)
        return folder

    def create_collection(
        self, name: str, dimensions: int, metric: DistanceMetric | str, *,
        dtype: DataType | str = DataType.FLOAT32, embedding_model: str | None = None,
        embedding_model_version: str | None = None,
    ) -> Collection:
        """Initialize, register and open an empty collection."""
        with self._lock:
            self._require_open()
            try:
                distance = DistanceMetric(metric)
                element = DataType(dtype)
            except (ValueError, TypeError) as exc:
                raise ValidationError("Unsupported collection metric or dtype.") from exc
            schema = validate_schema(CollectionSchema(
                collection_id=uuid4(), name=name, dimensions=dimensions, metric=distance, dtype=element,
                embedding_model=embedding_model, embedding_model_version=embedding_model_version,
            ))
            try:
                self._catalog.lookup(name)
            except CollectionNotFoundError:
                pass
            else:
                raise CollectionExistsError("Collection name already registered.")

            target = self._folders / str(schema.collection_id)
            try:
                _check(self._config.data_root, directory=True)
                _check(self._folders, directory=True)
                if os.path.lexists(target):
                    raise CollectionExistsError("Collection UUID directory already exists.")
                try:
                    self._catalog.lookup_uuid(schema.collection_id)
                except CollectionNotFoundError:
                    pass
                else:
                    raise CollectionExistsError("Collection UUID already registered.")
                with TemporaryDirectory(dir=self._folders, prefix=".staging-") as scratch:
                    prepared = self._stage(Path(scratch), schema)
                    prepared.rename(target)
                    _sync_parent(prepared.parent)
                    _sync_parent(self._folders)
                # From rename onwards a failure may leave a recoverable orphan.
                # Never remove the final directory or undo an uncertain publication.
                self._catalog.register(schema)
            except CommitUncertainError:
                self.close()
                raise
            except OSError as exc:
                raise StorageError("Collection initialization failed.") from exc
            return self.get_collection(schema.name)

    def get_collection(self, name: str) -> Collection:
        """Reuse one open session per registered UUID until explicitly closed."""
        with self._lock:
            self._require_open()
            schema = self._catalog.lookup(name)
            uid = schema.collection_id
            handle = self._collections.get(uid)
            if handle is None or handle.closed:
                folder = self._catalog.collection_path(uid)
                handle = Collection._open(self._config, folder, schema)
                self._collections[uid] = handle
            return handle

    def list_collections(self) -> tuple[str, ...]:
        """Return the registered names in deterministic order."""
        with self._lock:
            self._require_open()
            return tuple(schema.name for schema in self._catalog.list_collections())

    def orphan_directories(self) -> tuple[Path, ...]:
        """Report unregistered directories without adopting or deleting them."""
        with self._lock:
            self._require_open()
            return self._catalog.orphan_directories()

    def close(self) -> None:
        """Close all collection resources before releasing database ownership."""
        with self._lock:
            try:
                with ExitStack() as stack:
                    stack.callback(self._owner.close)
                    for collection in self._collections.values():
                        stack.callback(collection.close)
                    self._collections.clear()
            except OSError as exc:
                raise StorageError("Unable to close database ownership file.") from exc

    def __enter__(self) -> Self:
        with self._lock:
            self._require_open()
            return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 traceback: TracebackType | None) -> None:
        self.close()
