"""Version 1 committed boundaries for one UUID directory, under caller ownership."""

import json
import os
from dataclasses import fields
from uuid import UUID

from ..core.config import EngineConfig, validate_config
from ..core.enums import IndexType
from ..core.exceptions import (
    CommitUncertainError, CorruptStorageError, StorageError, UnsupportedFormatError, ValidationError,
)
from ..core.models import CollectionManifest, CollectionSchema, IndexDescriptor
from ..core.validator import validate_schema
from ..storage.file_header import FileHeaderCodec, FileKind
from ..storage.record_codec import RecordCodec
from ._json_file import _check, _sync_parent, decode_object, publish

__all__ = ["ManifestManager"]

_HEADER = FileHeaderCodec.HEADER_SIZE
_MAX_END = (1 << 63) - 1  # BinaryFile uses signed file positions.
_FIELDS = tuple(field.name for field in fields(CollectionManifest))


def _counter(value: object, name: str, minimum: int = 0) -> None:
    if type(value) is not int or not minimum <= value < 2**64:
        raise ValidationError(f"Invalid unsigned manifest field: {name}.")


def _end(count: int, width: int) -> int:
    if count > (_MAX_END - _HEADER) // width:
        raise ValidationError("Committed file length exceeds the file position limit.")
    return _HEADER + count * width


def _document(state: CollectionManifest) -> dict:
    # MappingProxyType is intentionally immutable and cannot be deep-copied by asdict.
    data = {key: getattr(state, key) for key in _FIELDS}
    if state.index is not None:
        data["index"] = dict(state.index)
    return data


class ManifestManager:
    """Read or publish a single manifest. Caller serializes access and syncs data first.

    The configured root contains collections/<uuid>/. No creation of directories,
    inference from physical EOF, recovery, or multi-file coordination occurs here.
    """

    def __init__(self, *, config: EngineConfig, schema: CollectionSchema) -> None:
        validate_config(config)
        self._schema = validate_schema(schema)
        if type(schema.collection_id) is not UUID:
            raise ValidationError("Expected a collection UUID.")
        self._root = config.data_root.absolute()
        self._folder = self._root / "collections" / str(schema.collection_id)
        self._path = self._folder / "manifest.json"
        self._uncertain = False

    def _check_folder(self) -> None:
        for folder in (self._root, self._folder.parent, self._folder):
            _check(folder, directory=True)

    def validate(self, state: CollectionManifest) -> CollectionManifest:
        """Check v1 insertion-only counts, lengths and optional current IVF identity."""
        if not isinstance(state, CollectionManifest):
            raise ValidationError("Expected CollectionManifest.")
        _counter(state.format_version, "format_version")
        if state.format_version != 1:
            raise UnsupportedFormatError("Unsupported manifest format version.")
        for name in ("commit_sequence", "committed_vector_rows", "active_vector_count",
                     "directory_entries"):
            _counter(getattr(state, name), name)
        _counter(state.storage_generation, "storage_generation", 1)
        for name in ("payload_committed_bytes", "metadata_committed_bytes"):
            length = getattr(state, name)
            _counter(length, name, _HEADER)
            if length > _MAX_END:
                raise ValidationError("Committed byte length exceeds the file position limit.")
        rows = state.committed_vector_rows
        _end(rows, self._schema.dimensions * 4)
        _end(state.directory_entries, RecordCodec.ENTRY_SIZE)
        if not rows or not state.commit_sequence:
            if state != CollectionManifest():
                raise ValidationError("An empty or uncommitted collection requires initial state.")
        if rows != state.active_vector_count or rows != state.directory_entries:
            raise ValidationError("Insertion-only row, active and entry counts must agree.")
        if state.metadata_committed_bytes == _HEADER + 1:
            raise ValidationError("One byte cannot contain a metadata object.")
        index = state.index
        if index is not None:
            if (set(index) != IndexDescriptor.__required_keys__
                    or not isinstance(index["type"], str) or index["type"] != IndexType.IVF):
                raise ValidationError("Expected a version 1 IVF index descriptor.")
            _counter(index["generation"], "index.generation", 1)
            _counter(index["built_for_commit"], "index.built_for_commit")
            _counter(index["storage_generation"], "index.storage_generation", 1)
            if (index["storage_generation"] != state.storage_generation
                    or index["built_for_commit"] != state.commit_sequence):
                raise ValidationError("Index descriptor does not identify this snapshot.")
        return state

    def expected_lengths(self, state: CollectionManifest) -> dict[FileKind, int]:
        """Compute committed file ends including headers, without inspecting storage."""
        self.validate(state)
        return {
            FileKind.VECTORS: _end(state.committed_vector_rows, self._schema.dimensions * 4),
            FileKind.DIRECTORY: _end(state.directory_entries, RecordCodec.ENTRY_SIZE),
            FileKind.PAYLOADS: state.payload_committed_bytes,
            FileKind.METADATA: state.metadata_committed_bytes,
        }

    def serialize(self, state: CollectionManifest) -> bytes:
        """Encode the exact nine-field object as strict UTF-8 JSON."""
        return json.dumps(_document(self.validate(state)), ensure_ascii=False, allow_nan=False,
                          sort_keys=True).encode("utf-8")

    def deserialize(self, raw: bytes) -> CollectionManifest:
        """Reject missing fields, unknown keys and coercions before model construction."""
        if not isinstance(raw, bytes):
            raise ValidationError("Expected manifest bytes.")
        data = decode_object(raw, "manifest.json")
        version = data.get("format_version")
        if type(version) is int and 0 <= version < 2**64 and version != 1:
            raise UnsupportedFormatError("Unsupported manifest format version.")
        if data.keys() != set(_FIELDS):
            raise CorruptStorageError("Unexpected manifest fields.")
        index = data["index"]
        if index is not None and not isinstance(index, dict):
            raise CorruptStorageError("Expected an index descriptor object or null.")
        if index is not None and index.get("type") == IndexType.IVF:
            index["type"] = IndexType.IVF
        try:
            return self.validate(CollectionManifest(**data))
        except ValidationError as exc:
            raise CorruptStorageError(f"Invalid manifest. {exc}") from exc

    def read(self) -> CollectionManifest:
        """Load the published state. Only a successful read clears uncertainty."""
        try:
            self._check_folder()
            _check(self._path)
            state = self.deserialize(self._path.read_bytes())
        except FileNotFoundError as exc:
            raise CorruptStorageError("Missing collection manifest.") from exc
        except OSError as exc:
            raise StorageError("Cannot read manifest.") from exc
        self._uncertain = False
        return state

    def _write(self, state: CollectionManifest) -> None:
        try:
            publish(self._path, _document(state), _sync_parent)
        except CommitUncertainError:
            self._uncertain = True
            raise

    def _require_available(self) -> None:
        if self._uncertain:
            raise CommitUncertainError("Reload and reconcile before publishing again.")

    def create(self) -> CollectionManifest:
        """Publish the initial state only in an existing, exclusively owned directory."""
        self._require_available()
        self._check_folder()
        if os.path.lexists(self._path):
            raise StorageError("Manifest already exists.")
        state = CollectionManifest()
        self._write(state)
        return state

    def publish_atomic(self, state: CollectionManifest) -> None:
        """Replace a valid manifest without rolling back or skipping a data commit.

        The caller supplies an already prepared snapshot. This primitive never
        writes data files, builds an index or decides which snapshot to publish.
        """
        self._require_available()
        self.validate(state)
        previous = self.read()
        if state.storage_generation != previous.storage_generation:
            raise ValidationError("Storage generation changes require lifecycle coordination.")
        if (previous.index and state.index and previous.index != state.index
                and state.index["generation"] <= previous.index["generation"]):
            raise ValidationError("A replacement descriptor requires a newer index generation.")
        if state.commit_sequence == previous.commit_sequence:
            if any(getattr(state, key) != getattr(previous, key) for key in _FIELDS if key != "index"):
                raise ValidationError("Changed data requires a new commit sequence.")
        elif (state.commit_sequence != previous.commit_sequence + 1
              or state.committed_vector_rows <= previous.committed_vector_rows
              or state.payload_committed_bytes < previous.payload_committed_bytes
              or state.metadata_committed_bytes < previous.metadata_committed_bytes):
            raise ValidationError("Invalid insertion-only manifest transition.")
        self._write(state)
