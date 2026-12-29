"""Read-only collection sessions owned by VectorForge.

Lock order is database then collection. Reads never call back into the database.
The directory costs O(E) memory for E committed entries. The OS pages vector
data on demand. Only the requested record is copied out of the snapshot.
"""

import os
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import RLock
from types import TracebackType
from typing import Self
from uuid import UUID

import numpy as np

from .catalog._json_file import _check
from .catalog.catalog_manager import _read_schema
from .catalog.manifest_manager import ManifestManager
from .core.config import EngineConfig
from .core.enums import DistanceMetric
from .core.exceptions import CorruptStorageError, RecordNotFoundError, StorageError
from .core.models import CollectionManifest, CollectionSchema, VectorRecord
from .memory.block_reader import BlockReader
from .memory.memory_mapper import MemoryMapper
from .storage.metadata_store import MetadataStore
from .storage.payload_store import PayloadStore
from .storage.record_directory import DirectoryLimits, RecordDirectory


@dataclass(frozen=True, slots=True)
class CollectionStats:
    """Immutable snapshot identity and counts. Byte totals include four headers."""

    storage_generation: int
    commit_sequence: int
    committed_vector_rows: int
    active_vector_count: int
    directory_entries: int
    committed_bytes: int
    physical_bytes: int


class _Session:
    """Own the read handles for one registered UUID and generation."""

    def __init__(self, config: EngineConfig, folder: Path, schema: CollectionSchema) -> None:
        self.lock = RLock()
        self.pid = os.getpid()
        self.closed = False
        self.config = config
        self.folder = folder
        self.schema = schema
        self.load_snapshot()

    def load_snapshot(self) -> None:
        """Bind fresh readers under the stable session lock after releasing old handles."""
        config, folder, schema = self.config, self.folder, self.schema
        manager = ManifestManager(config=config, schema=schema)
        state = manager.read()
        self.manifest = state
        lengths = manager.expected_lengths(state)
        self.committed_bytes = sum(lengths.values())
        storage = folder / "storage" / f"generation_{state.storage_generation:03d}"
        _check(storage.parent, directory=True)
        _check(storage, directory=True)
        for kind in lengths:
            _check(storage / f"{kind.name.lower()}.vf")
        cfg = replace(config, data_root=storage)
        generation = state.storage_generation
        limits = DirectoryLimits(vector_rows=state.committed_vector_rows,
                                 payload_size=state.payload_committed_bytes,
                                 metadata_size=state.metadata_committed_bytes)
        with ExitStack() as stack:
            self.payloads = stack.enter_context(
                PayloadStore(config=cfg, schema=schema, generation=generation).open(
                    committed_size=limits.payload_size))
            self.metadata = stack.enter_context(
                MetadataStore(config=cfg, schema=schema, generation=generation).open(
                    committed_size=limits.metadata_size))
            self.directory = stack.enter_context(
                RecordDirectory(config=cfg, schema=schema, generation=generation).open(
                    entry_count=state.directory_entries, limits=limits,
                    active_count=state.active_vector_count))
            # MemoryMapper owns the validated VectorStore and its read-only descriptor.
            self.mapper = stack.enter_context(
                MemoryMapper(config=cfg, schema=schema, generation=generation).open(
                    committed_rows=limits.vector_rows))
            self.blocks = BlockReader(self.mapper, self.directory)
            self.resources = stack.pop_all()


@dataclass(frozen=True)
class Collection:
    """A shared read-only handle. Closing it closes all aliases of this session.

    Obtain handles from VectorForge. Reopen with get_collection after close.
    Schema identity stays readable after close. Data access requires a live session.
    """

    schema: CollectionSchema
    _session: _Session = field(compare=False, repr=False)

    @classmethod
    def _open(cls, config: EngineConfig, folder: Path, schema: CollectionSchema) -> Self:
        try:
            if _read_schema(folder / "schema.json") != schema:
                raise CorruptStorageError("Registered collection schema changed.")
            return cls(schema, _Session(config, folder, schema))
        except OSError as exc:
            raise StorageError("Cannot open registered collection.") from exc

    @property
    def name(self) -> str:
        """Registered collection name."""
        return self.schema.name

    @property
    def collection_id(self) -> UUID:
        """Persistent identity independent of the public name."""
        return self.schema.collection_id

    @property
    def dimensions(self) -> int:
        """Number of Float32 elements per embedding."""
        return self.schema.dimensions

    @property
    def metric(self) -> DistanceMetric:
        """Immutable collection metric."""
        return self.schema.metric

    @property
    def closed(self) -> bool:
        """Whether this session is unavailable in the current process."""
        session = self._session
        return session.closed or session.pid != os.getpid()

    def _require_open(self) -> None:
        if self.closed:
            raise StorageError("Collection is closed or belongs to a different process.")

    @property
    def manifest(self) -> CollectionManifest:
        """Pinned immutable committed state."""
        with self._session.lock:
            self._require_open()
            return self._session.manifest

    @property
    def committed_rows(self) -> int:
        """Committed physical vector row count, excluding any tail."""
        return self.manifest.committed_vector_rows

    def count(self) -> int:
        """Return the active count verified during directory reconstruction."""
        return self.manifest.active_vector_count

    def stats(self) -> CollectionStats:
        """Report logical visibility separately from physical file growth."""
        s = self._session
        with s.lock:
            state = self.manifest
            physical = (s.mapper.stats().physical_bytes + s.payloads.physical_size()
                        + s.metadata.physical_size() + s.directory.physical_size())
            return CollectionStats(state.storage_generation, state.commit_sequence,
                                   state.committed_vector_rows, state.active_vector_count,
                                   state.directory_entries, s.committed_bytes, physical)

    def get(self, vector_id: int | np.integer) -> VectorRecord:
        """Resolve one validated ID and copy its complete committed record."""
        s = self._session
        with s.lock:
            self._require_open()
            location = s.directory.lookup(vector_id)
            if location is None:
                raise RecordNotFoundError("No committed record for this vector ID.")
            # RecordCodec has validated presence flags. Both stores interpret (0, 0)
            # as absent and preserve explicitly empty values at body offsets.
            return VectorRecord(
                vector_id=location.vector_id,
                embedding=s.mapper.read_row(location.vector_row),
                payload=s.payloads.read(location.payload_offset, location.payload_length),
                metadata=s.metadata.read(location.metadata_offset, location.metadata_length),
            )

    def close(self) -> None:
        """Release the mapping and all stores, waiting for any current read."""
        s = self._session
        with s.lock:
            if not s.closed:
                s.closed = True
                s.resources.close()

    def __enter__(self) -> Self:
        with self._session.lock:
            self._require_open()
            return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 traceback: TracebackType | None) -> None:
        self.close()
