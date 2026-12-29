"""Single-owner, insertion-only commits. No public collection write API."""

from collections.abc import Iterable, Mapping
from contextlib import ExitStack
from dataclasses import dataclass, replace

from ..catalog.manifest_manager import ManifestManager
from ..collection import Collection
from ..core.exceptions import CommitUncertainError, StorageError
from ..core.models import CollectionManifest, RecordLocation, VectorRecord
from ..core.validator import validate_batch
from ..storage.binary_file import BinaryFile
from ..storage.metadata_store import MetadataStore
from ..storage.payload_store import PayloadStore
from ..storage.record_codec import RecordFlags
from ..storage.record_directory import DirectoryLimits, RecordDirectory
from ..storage.vector_store import VectorStore


@dataclass(frozen=True, slots=True)
class CommitResult:
    """Acknowledgement in input order, including the unchanged sequence for no work."""

    vector_ids: tuple[int, ...]
    commit_sequence: int

    @property
    def inserted_count(self) -> int:
        """Number of records made visible together."""
        return len(self.vector_ids)


class CommitManager:
    """Coordinate one batch through the collection's existing shared session."""

    def __init__(self, collection: Collection) -> None:
        self._collection = collection
        session = collection._session
        self._manager = ManifestManager(config=session.config, schema=collection.schema)

    def commit(self, records: Iterable[VectorRecord | Mapping[str, object]]) -> CommitResult:
        """Validate before appending. Never retry a failed acknowledgement automatically."""
        session = self._collection._session
        with session.lock:
            self._collection._require_open()
            old = self._manager.read()
            if old != session.manifest:
                raise StorageError("Stale collection snapshot. Close and reopen before writing.")
            batch = validate_batch(records, schema=session.schema, config=session.config,
                                   existing_ids=lambda key: session.directory.lookup(key) is not None)
            # Iteration can run caller code under a reentrant lock.
            self._collection._require_open()
            if old != session.manifest:
                raise StorageError("Snapshot changed during validation.")
            if not batch:
                return CommitResult((), old.commit_sequence)
            if any(self._manager.validate_storage(old).values()):
                raise StorageError("Uncommitted tails require recovery before insertion.")
            rows = old.committed_vector_rows + len(batch)
            proposed = replace(old, committed_vector_rows=rows, directory_entries=rows,
                               active_vector_count=rows, commit_sequence=old.commit_sequence + 1,
                               index=None)
            self._manager.validate(proposed)
            result = CommitResult(tuple(item.vector_id for item in batch), proposed.commit_sequence)
            # Release all read descriptors, especially Windows mappings, before resizing.
            try:
                session.resources.close()
            except BaseException:
                session.closed = True
                raise
            try:
                state = self._append(old, proposed, batch)
                self._manager.publish_synced(state)
            except CommitUncertainError:
                session.closed = True
                raise
            except BaseException:
                self._restore(old)
                raise

            try:
                session.load_snapshot()
                if session.manifest != state:
                    raise StorageError("Unexpected snapshot after publication.")
            except BaseException as exc:
                self._collection.close()
                raise CommitUncertainError(
                    "Manifest published but refresh failed. Reopen and verify before retry."
                ) from exc
            return result

    def _append(self, old: CollectionManifest, proposed: CollectionManifest,
                batch: list[VectorRecord]) -> CollectionManifest:
        session = self._collection._session
        generation = old.storage_generation
        folder = session.folder / "storage" / f"generation_{generation:03d}"
        config = replace(session.config, data_root=folder)
        opts = dict(config=config, schema=session.schema, generation=generation)
        limits = DirectoryLimits(vector_rows=old.committed_vector_rows,
                                 payload_size=old.payload_committed_bytes,
                                 metadata_size=old.metadata_committed_bytes)
        with ExitStack() as stack:
            vectors = stack.enter_context(VectorStore(**opts).open(
                committed_rows=limits.vector_rows, writable=True))
            payloads = stack.enter_context(PayloadStore(**opts).open(
                committed_size=limits.payload_size, writable=True))
            metadata = stack.enter_context(MetadataStore(**opts).open(
                committed_size=limits.metadata_size, writable=True))
            directory = stack.enter_context(RecordDirectory(**opts).open(
                entry_count=old.directory_entries, active_count=old.active_vector_count,
                limits=limits, writable=True))

            start = vectors.append_rows([item.embedding for item in batch])
            if start != limits.vector_rows:
                raise StorageError("Unexpected vector row allocation.")
            texts = payloads.append_many(item.payload for item in batch)
            objects = metadata.append_many(item.metadata for item in batch)
            new = DirectoryLimits(vector_rows=proposed.committed_vector_rows,
                                  payload_size=payloads.physical_size(),
                                  metadata_size=metadata.physical_size())
            entries = []
            for row, (item, text, obj) in enumerate(zip(batch, texts, objects, strict=True), start):
                flags = RecordFlags.NONE
                if item.payload is not None:
                    flags |= RecordFlags.HAS_PAYLOAD
                if item.metadata is not None:
                    flags |= RecordFlags.HAS_METADATA
                entries.append(RecordLocation(
                    vector_id=item.vector_id, vector_row=row, flags=int(flags),
                    payload_offset=text[0], payload_length=text[1],
                    metadata_offset=obj[0], metadata_length=obj[1]))
            directory.append_many(entries, limits=new)
            for store in (vectors, payloads, metadata, directory):
                store.flush_and_sync()
        return replace(proposed, payload_committed_bytes=new.payload_size,
                       metadata_committed_bytes=new.metadata_size)

    def _restore(self, old: CollectionManifest) -> None:
        """Only remove this attempt's tails after all writers and mappings have closed."""
        session = self._collection._session
        try:
            current = self._manager.read()
        except BaseException as exc:
            session.closed = True
            raise CommitUncertainError("Cannot confirm publication. Reopen and verify.") from exc
        if current != old:
            session.closed = True
            raise CommitUncertainError("Manifest changed. Reopen and verify before retry.")
        try:
            folder = session.folder / "storage" / f"generation_{old.storage_generation:03d}"
            tails = self._manager.validate_storage(old)
            for kind, end in self._manager.expected_lengths(old).items():
                if tails[kind]:
                    with BinaryFile.open(folder / f"{kind.name.lower()}.vf", writable=True) as file:
                        file.truncate(end)
                        file.flush_and_sync()
            session.load_snapshot()
        except BaseException as exc:
            session.closed = True
            raise StorageError("Rollback or reader restoration failed. Recovery required.") from exc
