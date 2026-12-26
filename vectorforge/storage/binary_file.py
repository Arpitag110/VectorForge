"""Offset-based I/O for regular files, independent of VectorForge file formats.

Use one owner per handle and serialize mutations externally. Seek plus transfer
and size plus append are not atomic. A failed write can leave a partial prefix.
"""

import io
import os
from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import Self

from ..core.exceptions import CorruptStorageError, StorageError, ValidationError

__all__ = ["BinaryFile"]

_MAX_OFFSET = (1 << 63) - 1
_READ_BLOCK = 8 * 1024 * 1024
type BinaryData = bytes | bytearray | memoryview


def _position(value: int, name: str) -> None:
    if type(value) is not int or not 0 <= value <= _MAX_OFFSET:
        raise ValidationError(f"{name} must be a nonnegative signed 64-bit integer.")


def _io[T](operation: str, call: Callable[..., T], *args: object) -> T:
    """Retry only interrupted calls. Preserve the original OS failure."""
    while True:
        try:
            return call(*args)
        except InterruptedError:
            continue
        except (OSError, OverflowError, ValueError) as exc:
            raise StorageError(f"Binary file {operation} failed.") from exc


def _data_view(data: BinaryData) -> memoryview:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ValidationError("Expected bytes, bytearray or a contiguous memoryview.")
    try:
        return memoryview(data).cast("B")
    except (TypeError, ValueError) as exc:
        raise ValidationError("Expected a live C-contiguous buffer.") from exc


class BinaryFile:
    """Own an unbuffered binary handle. Prefer create() or open() in a with block.

    Paths are supplied by the caller. No parent directories are created.
    Closing releases the handle without requesting durable synchronization.
    """

    def __init__(self, path: str | Path, *, writable: bool = False, create: bool = False) -> None:
        if not isinstance(path, (str, Path)) or not str(path) or "\x00" in str(path):
            raise ValidationError("Expected a nonempty file path without NUL characters.")
        if type(writable) is not bool or type(create) is not bool:
            raise ValidationError("writable and create must be booleans.")
        mode = "x+" if create else "r+" if writable else "r"
        self._file = _io("creation" if create else "open", io.FileIO, Path(path), mode)
        self._writable = create or writable

    @classmethod
    def create(cls, path: str | Path) -> Self:
        """Exclusively create an empty read-write file. Never replace an existing file."""
        return cls(path, create=True)

    @classmethod
    def open(cls, path: str | Path, *, writable: bool = False) -> Self:
        """Open an existing file without truncation, read-only by default."""
        return cls(path, writable=writable)

    @property
    def closed(self) -> bool:
        """Whether the handle has been closed."""
        return self._file.closed

    def _check(self, *, write: bool = False) -> None:
        if self.closed:
            raise StorageError("Binary file is closed.")
        if write and not self._writable:
            raise StorageError("Binary file is read-only.")

    def _mapping_stream(self) -> io.FileIO:
        """Borrow the validated read-only stream for mapping. Ownership stays here."""
        self._check()
        if self._writable:
            raise StorageError("Mapping requires a read-only file.")
        return self._file

    def size(self) -> int:
        """Return the current file length in bytes, independent of cursor position."""
        self._check()
        return _io("size", os.fstat, self._file.fileno()).st_size

    def read_exact(self, offset: int, size: int) -> bytes:
        """Read exactly size bytes. Empty reads are valid through EOF inclusive."""
        self._check()
        _position(offset, "offset")
        _position(size, "size")
        _position(offset + size, "end offset")
        if offset + size > self.size():
            raise CorruptStorageError(f"Unexpected EOF reading {size} bytes at offset {offset}.")
        if not size:
            return b""
        _io("seek", self._file.seek, offset)
        remaining = size
        # Keep single transfers allocation-free beyond the returned bytes.
        # For long or short reads avoid retaining every chunk alongside a joined copy.
        buffer = None
        while remaining:
            chunk = _io("read", self._file.read, min(remaining, _READ_BLOCK))
            if chunk is None:
                raise StorageError("Binary file read would block.")
            if not chunk:
                raise CorruptStorageError(f"Unexpected EOF at offset {offset + size - remaining}.")
            if len(chunk) == size:
                return chunk
            if buffer is None:
                buffer = io.BytesIO()
            buffer.write(chunk)
            remaining -= len(chunk)
        assert buffer is not None
        return buffer.getvalue()

    def _write(self, offset: int, data: BinaryData) -> None:
        with _data_view(data) as view:
            _position(offset + len(view), "end offset")
            if not view:
                return
            _io("seek", self._file.seek, offset)
            done = 0
            while done < len(view):
                with view[done:] as tail:
                    count = _io("write", self._file.write, tail)
                if count is None or count <= 0:
                    raise StorageError(f"Binary file write made no progress at offset {offset + done}.")
                done += count

    def write_all(self, offset: int, data: BinaryData) -> None:
        """Overwrite or extend from an existing position. Reject holes, even for empty writes."""
        self._check(write=True)
        _position(offset, "offset")
        if offset > self.size():
            raise ValidationError("Write offset exceeds file size. Resize explicitly first.")
        self._write(offset, data)

    def append(self, data: BinaryData) -> int:
        """Write at EOF and return the starting byte offset, including for empty data."""
        self._check(write=True)
        offset = self.size()
        self._write(offset, data)
        return offset

    def truncate(self, size: int) -> None:
        """Set the physical byte length. Extension semantics depend on the filesystem."""
        self._check(write=True)
        _position(size, "size")
        _io("truncate", self._file.truncate, size)

    def flush(self) -> None:
        """Flush the stream only. FileIO has no Python write buffer."""
        self._check()
        _io("flush", self._file.flush)

    def flush_and_sync(self) -> None:
        """Flush then request OS file synchronization. Parent directories are outside scope."""
        self._check(write=True)
        self.flush()
        _io("sync", os.fsync, self._file.fileno())

    def close(self) -> None:
        """Close idempotently. Never retry an interrupted close on a possibly reused descriptor."""
        if not self.closed:
            try:
                self._file.close()
            except OSError as exc:
                raise StorageError("Binary file close failed.") from exc

    def __enter__(self) -> Self:
        self._check()
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 traceback: TracebackType | None) -> None:
        self.close()
