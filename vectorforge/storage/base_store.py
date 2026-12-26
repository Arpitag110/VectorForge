"""Internal, single-owner lifecycle for one primary storage file.

Specialized stores compose this class and supply encoded blocks. Only a future
write coordinator may authorize mutations. Callers serialize access and keep
the data root stable. No method publishes bytes or repairs uncommitted tails.
"""

from io import FileIO
from pathlib import Path
from types import TracebackType
from typing import Self

from ..core.config import EngineConfig, validate_config
from ..core.exceptions import CorruptStorageError, StorageError, ValidationError
from ..core.models import CollectionSchema
from ..core.validator import validate_schema
from .binary_file import BinaryData, BinaryFile
from .file_header import FileHeader, FileHeaderCodec, FileKind

__all__ = ["BaseStore"]

_HEADER = FileHeaderCodec.HEADER_SIZE
_PRIMARY = (FileKind.VECTORS, FileKind.PAYLOADS, FileKind.METADATA, FileKind.DIRECTORY)


def _resolve(root: Path, relative: Path) -> Path:
    """Resolve again on each acquisition so a replaced symlink cannot redirect a reopen."""
    try:
        root = root.resolve()
        path = (root / relative).resolve()
    except (OSError, RuntimeError) as exc:
        raise StorageError("Cannot resolve storage path.") from exc
    if path == root or not path.is_relative_to(root):
        raise ValidationError("Storage path must be inside the data root.")
    return path


class BaseStore:
    """One schema-bound file with a fixed read boundary for each open session.

    Construction validates identity without opening a file. Use
    'with store.create()' or 'with store.open(committed_size=...)'. All byte
    positions are absolute and committed_size includes the immutable header.
    """

    def __init__(self, path: str | Path, *, config: EngineConfig, schema: CollectionSchema,
                 file_kind: FileKind, generation: int) -> None:
        validate_config(config)
        schema = validate_schema(schema)
        if not isinstance(file_kind, FileKind) or file_kind not in _PRIMARY:
            raise ValidationError("Expected a primary storage file kind.")
        if not isinstance(path, (str, Path)) or not str(path).strip() or "\x00" in str(path):
            raise ValidationError("Expected a relative storage path.")
        relative = Path(path)
        if relative.anchor or not relative.parts or ".." in relative.parts or ":" in str(relative):
            raise ValidationError("Expected a relative storage path without traversal.")
        self._root = config.data_root.absolute()
        self._relative = relative
        self._header = FileHeader(
            file_kind=file_kind, collection_uuid=schema.collection_id, generation=generation,
            dimensions=schema.dimensions if file_kind is FileKind.VECTORS else 0,
        )
        self._file: BinaryFile | None = None
        self._limit = 0
        self._writable = False
        self._next: int | None = None

    @property
    def header(self) -> FileHeader:
        """Expected file identity, available even before opening."""
        return self._header

    @property
    def closed(self) -> bool:
        """Whether this store has no active session."""
        return self._file is None

    @property
    def writable(self) -> bool:
        """Whether the current session was acquired in read-write mode."""
        return self._writable

    @property
    def committed_size(self) -> int:
        """Exclusive end of the visible prefix, including the header."""
        self._require_open()
        return self._limit

    def _require_open(self) -> BinaryFile:
        if self._file is None:
            raise StorageError("Store is closed.")
        return self._file

    def _acquire(self, limit: int, *, create: bool, writable: bool) -> Self:
        if not self.closed:
            raise StorageError("Store is already open.")
        if type(writable) is not bool:
            raise ValidationError("writable must be a boolean.")
        if type(limit) is not int or not _HEADER <= limit < 2**63:
            raise ValidationError("Invalid committed_size including the header.")
        unit = self.header.element_size * (self.header.dimensions or 1)
        if (limit - _HEADER) % unit:
            raise ValidationError("committed_size splits a fixed-width record.")
        path = _resolve(self._root, self._relative)
        file = BinaryFile.create(path) if create else BinaryFile.open(path, writable=writable)
        try:
            if create:
                FileHeaderCodec.write_new(file, self.header)
            else:
                FileHeaderCodec.read(file, self.header)
            physical = file.size()
            if physical < limit:
                raise CorruptStorageError("Physical size is shorter than the committed prefix.")
        except BaseException:
            file.close()
            raise
        self._limit = limit
        self._writable = writable
        self._next = limit if writable and physical == limit else None
        self._file = file
        return self

    def create(self) -> Self:
        """Exclusively create a writable header-only file in an existing directory."""
        return self._acquire(_HEADER, create=True, writable=True)

    def open(self, *, committed_size: int, writable: bool = False) -> Self:
        """Open without truncation using an explicitly trusted committed boundary."""
        return self._acquire(committed_size, create=False, writable=writable)

    def _mapping_stream(self) -> FileIO:
        """Borrow the same stream whose header was checked during open."""
        return self._require_open()._mapping_stream()

    def physical_size(self) -> int:
        """Return the actual byte length including any invisible tail."""
        return self._require_open().size()

    def read_exact(self, offset: int, size: int) -> bytes:
        """Read an entire body range within this session's committed prefix."""
        file = self._require_open()
        if type(offset) is not int or type(size) is not int or offset < _HEADER or size < 0:
            raise ValidationError("Expected an absolute body offset and nonnegative integer size.")
        if size > self._limit - offset:
            raise ValidationError("Read exceeds the committed prefix.")
        return file.read_exact(offset, size)

    def append(self, data: BinaryData) -> int:
        """Stage contiguous bytes at EOF and return their offset, without publishing.

        After a failed transfer, further appends require external reconciliation.
        Specialized callers are responsible for producing complete encoded records.
        """
        file = self._require_open()
        if not self._writable:
            raise StorageError("Store is read-only.")
        expected = self._next
        if expected is None:
            raise StorageError("Unresolved tail or previous failure prevents append.")
        physical = file.size()
        if physical != expected:
            self._next = None
            if physical < self._limit:
                raise CorruptStorageError("Committed prefix was truncated.")
            raise StorageError("Unexpected physical size change prevents append.")
        self._next = None
        try:
            offset = file.append(data)
        except ValidationError:
            # BinaryFile validates the buffer and byte range before writing.
            self._next = expected
            raise
        if offset != expected:
            raise StorageError("Append position changed during transfer.")
        self._next = file.size()
        return offset

    def flush(self) -> None:
        """Flush stream state without changing visibility."""
        self._require_open().flush()

    def flush_and_sync(self) -> None:
        """Request file synchronization only. This does not commit a collection."""
        self._require_open().flush_and_sync()

    def close(self) -> None:
        """Release the handle once. No automatic sync, rollback or publication."""
        file, self._file = self._file, None
        self._writable = False
        self._next = None
        self._limit = 0
        if file is not None:
            file.close()

    def __enter__(self) -> Self:
        self._require_open()
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 traceback: TracebackType | None) -> None:
        self.close()
