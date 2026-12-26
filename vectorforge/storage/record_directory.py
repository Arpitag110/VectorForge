"""Insertion-only directory. Opening rebuilds both maps in expected O(E) time and space."""

from collections.abc import Iterable, Mapping, Set
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

from ..core.config import EngineConfig
from ..core.exceptions import CorruptStorageError, DuplicateIDError, StorageError, ValidationError
from ..core.models import CollectionSchema, RecordLocation
from ..core.validator import _validate_vector_id
from .base_store import BaseStore
from .file_header import FileHeader, FileHeaderCodec, FileKind
from .record_codec import RecordCodec

__all__ = ["DirectoryLimits", "RecordDirectory"]

_HEADER = FileHeaderCodec.HEADER_SIZE
_ENTRY = RecordCodec.ENTRY_SIZE
_MAX = (1 << 63) - 1


@dataclass(frozen=True, slots=True, kw_only=True)
class DirectoryLimits:
    """Exclusive row count and absolute byte ends of the three referenced files."""

    vector_rows: int
    payload_size: int
    metadata_size: int

    def __post_init__(self) -> None:
        for value, minimum in ((self.vector_rows, 0), (self.payload_size, _HEADER),
                               (self.metadata_size, _HEADER)):
            if type(value) is not int or not minimum <= value <= _MAX:
                raise ValidationError("Invalid directory storage limit.")


class RecordDirectory:
    """A single pinned snapshot with expected O(1) lookups and private writer reservations."""

    def __init__(self, path: str | Path = "directory.vf", *, config: EngineConfig,
                 schema: CollectionSchema, generation: int) -> None:
        self._base = BaseStore(path, config=config, schema=schema, generation=generation,
                               file_kind=FileKind.DIRECTORY)
        self._row_size = schema.dimensions * 4
        self._block = min(config.block_rows, 4096)
        self._locations: dict[int, RecordLocation] = {}
        self._owners: dict[int, int] = {}
        self._pending_ids: set[int] = set()
        self._pending_rows: set[int] = set()
        self._session = object()
        self._committed_vector_rows = 0
        self._limits = DirectoryLimits(vector_rows=0, payload_size=_HEADER, metadata_size=_HEADER)

    @property
    def header(self) -> FileHeader:
        """Expected immutable directory identity."""
        return self._base.header

    @property
    def closed(self) -> bool:
        """Whether the session is closed."""
        return self._base.closed

    @property
    def writable(self) -> bool:
        """Whether this session has write access."""
        return self._base.writable

    @property
    def committed_size(self) -> int:
        """Pinned directory length including the header."""
        return self._base.committed_size

    @property
    def committed_vector_rows(self) -> int:
        """Vector limit pinned at open, unaffected by staged appends."""
        self._require_open()
        return self._committed_vector_rows

    @property
    def entry_count(self) -> int:
        """Committed entry count, excluding the physical tail."""
        return (self.committed_size - _HEADER) // _ENTRY

    @property
    def active_count(self) -> int:
        """Number of visible logical IDs."""
        self._require_open()
        return len(self._locations)

    def physical_size(self) -> int:
        """Actual bytes including any invisible tail."""
        size = self._base.physical_size()
        if size < self.committed_size:
            raise CorruptStorageError("Directory truncated below committed size.")
        return size

    def _require_open(self) -> None:
        if self.closed:
            raise StorageError("Directory is closed.")

    def _check_limits(self, limits: DirectoryLimits) -> None:
        if not isinstance(limits, DirectoryLimits):
            raise ValidationError("Expected DirectoryLimits.")
        if limits.vector_rows > (_MAX - _HEADER) // self._row_size:
            raise ValidationError("Vector row limit exceeds the file position range.")

    def create(self) -> Self:
        """Create an exclusive empty directory. Supply target limits when staging."""
        self._base.create()
        return self

    def open(self, *, entry_count: int, limits: DirectoryLimits,
             active_count: int | None = None, writable: bool = False) -> Self:
        """Load exactly the supplied committed entries and optionally verify active count."""
        self._check_limits(limits)
        if type(entry_count) is not int or not 0 <= entry_count <= (_MAX - _HEADER) // _ENTRY:
            raise ValidationError("Invalid directory entry count.")
        if active_count is not None and (type(active_count) is not int or active_count < 0):
            raise ValidationError("Invalid active count.")
        self._base.open(committed_size=_HEADER + entry_count * _ENTRY, writable=writable)
        try:
            self._limits = limits
            self._committed_vector_rows = limits.vector_rows
            self._load(entry_count)
            if active_count is not None and self.active_count != active_count:
                raise CorruptStorageError("Directory active count mismatch.")
        except BaseException:
            self.close()
            raise
        return self

    def _check_entry(self, item: RecordLocation, limits: DirectoryLimits) -> None:
        # RecordCodec already checked presence bits, minima and unsigned arithmetic.
        if item.vector_row >= limits.vector_rows:
            raise ValidationError("Vector row outside storage limits.")
        if item.payload_offset + item.payload_length > limits.payload_size:
            raise ValidationError("Payload range outside storage limits.")
        if item.metadata_offset + item.metadata_length > limits.metadata_size:
            raise ValidationError("Metadata range outside storage limits.")
        if item.vector_id in self._locations or item.vector_id in self._pending_ids:
            raise DuplicateIDError("Duplicate directory vector ID.")
        if item.vector_row in self._owners or item.vector_row in self._pending_rows:
            raise ValidationError("Vector row already has an owner.")

    def _load(self, count: int) -> None:
        for first in range(0, count, self._block):
            size = min(count - first, self._block) * _ENTRY
            block = self._base.read_exact(RecordCodec.directory_offset(first), size)
            for pos in range(0, size, _ENTRY):
                item = RecordCodec.decode_directory(block[pos:pos + _ENTRY])
                try:
                    self._check_entry(item, self._limits)
                except ValidationError as exc:
                    raise CorruptStorageError(f"Invalid committed directory entry. {exc}") from exc
                self._locations[item.vector_id] = item
                self._owners[item.vector_row] = item.vector_id

    def lookup(self, vector_id: int) -> RecordLocation | None:
        """Return the frozen committed location or None for an unknown ID."""
        self._require_open()
        return self._locations.get(_validate_vector_id(vector_id))

    def resolve_row(self, row: int) -> int | None:
        """Return the committed owner or None for an unowned row."""
        self._require_open()
        if type(row) is not int or not 0 <= row < (_MAX - _HEADER) // self._row_size:
            raise ValidationError("Invalid physical row.")
        return self._owners.get(row)

    def active_rows(self) -> tuple[int, ...]:
        """Return an independent O(E) snapshot in committed directory order."""
        self._require_open()
        return tuple(self._owners)

    def append(self, entry: RecordLocation, *, limits: DirectoryLimits) -> int:
        """Stage one entry and return its absolute byte offset."""
        return self.append_many((entry,), limits=limits)

    def append_many(self, entries: Iterable[RecordLocation], *, limits: DirectoryLimits) -> int:
        """Stage one validated batch against proposed file ends, without publication."""
        if not self.writable:
            raise StorageError("Directory requires a writable session.")
        self._check_limits(limits)
        previous = self._limits
        if (limits.vector_rows < previous.vector_rows or limits.payload_size < previous.payload_size
                or limits.metadata_size < previous.metadata_size):
            raise ValidationError("Insertion-only storage limits cannot shrink.")
        if isinstance(entries, (str, bytes, bytearray, memoryview, Mapping, Set)):
            raise ValidationError("Expected an ordered batch of directory entries.")
        try:
            items = iter(entries)
        except TypeError as exc:
            raise ValidationError("Expected iterable directory entries.") from exc

        data = bytearray()
        ids: set[int] = set()
        rows: set[int] = set()
        for item in items:
            data.extend(RecordCodec.encode_directory(item))
            self._check_entry(item, limits)
            if item.vector_id in ids:
                raise DuplicateIDError("Duplicate vector ID in batch.")
            if item.vector_row in rows:
                raise ValidationError("Conflicting row ownership in batch.")
            ids.add(item.vector_id)
            rows.add(item.vector_row)
        offset = self._base.append(data)
        if ids:
            self._pending_ids.update(ids)
            self._pending_rows.update(rows)
            self._limits = limits
        return offset

    def flush(self) -> None:
        """Flush without changing visibility."""
        self._base.flush()

    def flush_and_sync(self) -> None:
        """Synchronize this file without publishing entries."""
        self._base.flush_and_sync()

    def close(self) -> None:
        """Drop all committed maps and staged reservations and release the file."""
        self._session = object()
        self._committed_vector_rows = 0
        self._locations.clear()
        self._owners.clear()
        self._pending_ids.clear()
        self._pending_rows.clear()
        self._limits = DirectoryLimits(vector_rows=0, payload_size=_HEADER, metadata_size=_HEADER)
        self._base.close()

    def __enter__(self) -> Self:
        self._base.__enter__()
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 traceback: TracebackType | None) -> None:
        self.close()
