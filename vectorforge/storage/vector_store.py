"""Packed v1 embedding rows. Only the storage coordinator authorizes writes."""

from collections.abc import Sequence
from io import FileIO
from pathlib import Path
from types import TracebackType
from typing import Self

import numpy as np

from ..core.config import EngineConfig
from ..core.enums import DistanceMetric
from ..core.exceptions import CorruptStorageError, StorageError, ValidationError
from ..core.models import CollectionSchema, Float32Matrix, Float32Vector
from ..core.validator import _validate_embedding
from .base_store import BaseStore
from .file_header import FileHeader, FileHeaderCodec, FileKind

__all__ = ["VectorStore"]

_START = FileHeaderCodec.HEADER_SIZE
_FLOAT = np.dtype("<f4")
_MAX_POSITION = (1 << 63) - 1
type _Vector = np.ndarray | Sequence[int | float | np.integer | np.floating]


def _index(value: int | np.integer) -> int:
    if isinstance(value, (bool, np.bool_, np.timedelta64)) or not isinstance(value, (int, np.integer)):
        raise ValidationError("Expected an integer row number or count.")
    number = int(value)
    if number < 0:
        raise ValidationError("Row number or count must be nonnegative.")
    return number


class VectorStore:
    """One vectors.vf generation with a fixed visible prefix per open session.

    Row numbers are physical positions, never public IDs. The single owner must
    keep input buffers stable during calls. Neither append nor sync publishes data.
    """

    def __init__(self, path: str | Path = "vectors.vf", *, config: EngineConfig,
                 schema: CollectionSchema, generation: int) -> None:
        self._base = BaseStore(path, config=config, schema=schema, generation=generation,
                               file_kind=FileKind.VECTORS)
        self._schema = schema
        self._block_rows = config.block_rows
        self._capacity = (_MAX_POSITION - _START) // self.row_size

    @property
    def header(self) -> FileHeader:
        """Expected immutable identity of this vector file."""
        return self._base.header

    @property
    def row_size(self) -> int:
        """Bytes occupied by one contiguous embedding."""
        return self.header.dimensions * _FLOAT.itemsize

    @property
    def committed_rows(self) -> int:
        """Number of rows visible to the current session."""
        return (self._base.committed_size - _START) // self.row_size

    @property
    def physical_rows(self) -> int:
        """Count complete physical rows, ignoring any partial uncommitted suffix."""
        return (self.physical_size() - _START) // self.row_size

    def _mapping_stream(self) -> FileIO:
        """Borrow this snapshot's read-only stream for MemoryMapper."""
        return self._base._mapping_stream()

    def physical_size(self) -> int:
        """Report bytes including the header and any uncommitted tail."""
        size = self._base.physical_size()
        if size < self._base.committed_size:
            raise CorruptStorageError("Vector file is shorter than its committed prefix.")
        return size

    @property
    def closed(self) -> bool:
        """Whether there is no active session."""
        return self._base.closed

    @property
    def writable(self) -> bool:
        """Whether the current session has write access."""
        return self._base.writable

    def row_offset(self, row: int | np.integer) -> int:
        """Compute an absolute position for a full row, independently of visibility."""
        index = _index(row)
        if index >= self._capacity:
            raise ValidationError("Vector row end exceeds the file offset limit.")
        return _START + index * self.row_size

    def create(self) -> Self:
        """Create an exclusive, writable file containing only its header."""
        self._base.create()
        return self

    def open(self, *, committed_rows: int, writable: bool = False) -> Self:
        """Validate the file against a trusted row count, never inferred from EOF."""
        count = _index(committed_rows)
        if count > self._capacity:
            raise ValidationError("Committed rows exceed the file offset limit.")
        self._base.open(committed_size=_START + count * self.row_size, writable=writable)
        return self

    def _require_writer(self) -> None:
        if self.closed:
            raise StorageError("Vector store is closed.")
        if not self.writable:
            raise StorageError("Vector store is read-only.")

    def _check_values(self, rows: np.ndarray) -> None:
        """Check canonical values without squaring small Float32 subnormals."""
        if not np.isfinite(rows).all():
            raise ValidationError("Vector rows must contain finite values.")
        if self._schema.metric is DistanceMetric.COSINE and not rows.any(axis=1).all():
            raise ValidationError("Cosine rows must be nonzero after Float32 conversion.")

    def _append(self, rows: np.ndarray) -> int:
        # Avoid a bytes copy. Even empty appends must respect BaseStore's tail checks.
        with memoryview(rows.reshape(-1)) as buffer:
            offset = self._base.append(buffer)
        return (offset - _START) // self.row_size

    def append(self, vector: _Vector) -> int:
        """Validate one embedding and return the physical row at which it was staged."""
        self._require_writer()
        data = _validate_embedding(vector, self._schema)
        return self._append(np.ascontiguousarray(data, dtype=_FLOAT))

    def append_rows(self, matrix: np.ndarray | Sequence[_Vector]) -> int:
        """Stage one caller-sized batch and return its first row (next row if empty).

        Validate before the single append. Already contiguous little-endian Float32
        inputs need no full copy. Other inputs use a canonical batch allocation.
        """
        self._require_writer()
        dims = self.header.dimensions
        if isinstance(matrix, np.ndarray):
            if np.ma.isMaskedArray(matrix) or matrix.dtype.kind not in "iuf":
                raise ValidationError("Expected an unmasked real numeric matrix.")
            source = np.asarray(matrix)
            if source.ndim != 2 or source.shape[1] != dims:
                raise ValidationError(f"Expected a two-dimensional matrix with {dims} columns.")
            # Match the core validator's strict pre-cast range, including values
            # just above Float32 max that would otherwise round back to max.
            if source.dtype.kind == "f" and source.dtype.itemsize > 4 and source.size:
                limit = float(np.finfo(np.float32).max)
                if source.max() > limit or source.min() < -limit:
                    raise ValidationError("Vector values exceed Float32 range.")
            with np.errstate(under="ignore", invalid="ignore", over="ignore"):
                rows = np.ascontiguousarray(source, dtype=_FLOAT)
            for start in range(0, len(rows), self._block_rows):
                self._check_values(rows[start:start + self._block_rows])
        elif isinstance(matrix, Sequence) and not isinstance(matrix, (str, bytes, bytearray, memoryview)):
            rows = np.empty((len(matrix), dims), dtype=_FLOAT)
            for i in range(len(rows)):
                rows[i] = _validate_embedding(matrix[i], self._schema)
        else:
            raise ValidationError("Expected a matrix or sequence of vectors.")
        return self._append(rows)

    def _read(self, first: int, count: int) -> Float32Matrix:
        raw = self._base.read_exact(self.row_offset(first), count * self.row_size)
        rows = np.frombuffer(raw, dtype=_FLOAT).reshape(count, self.header.dimensions)
        try:
            self._check_values(rows)
        except ValidationError as exc:
            raise CorruptStorageError(f"Invalid vector data in rows {first} through {first+count-1}.") from exc
        return rows

    def read_row(self, row: int | np.integer) -> Float32Vector:
        """Return a read-only embedding for one committed physical row."""
        index = _index(row)
        if index >= self.committed_rows:
            raise ValidationError("Row outside committed vector range.")
        return self._read(index, 1)[0]

    def read_rows(self, rows: Sequence[int] | np.ndarray) -> Float32Matrix:
        """Preserve request order and duplicates. Coalesce bounded consecutive runs."""
        visible = self.committed_rows
        if isinstance(rows, np.ndarray):
            if rows.ndim != 1 or rows.dtype.kind not in "iu" or np.ma.isMaskedArray(rows):
                raise ValidationError("Expected a one-dimensional integer row array.")
        elif not isinstance(rows, Sequence) or isinstance(rows, (str, bytes, bytearray, memoryview)):
            raise ValidationError("Expected an ordered sequence of row numbers.")
        indices = [_index(row) for row in rows]
        if any(i >= visible for i in indices):
            raise ValidationError("Row outside committed vector range.")
        if 0 < len(indices) <= self._block_rows and all(
            row == indices[0] + i for i, row in enumerate(indices)
        ):
            return self._read(indices[0], len(indices))
        result = np.empty((len(indices), self.header.dimensions), dtype=_FLOAT)
        start = 0
        while start < len(indices):
            end = start + 1
            stop = min(len(indices), start + self._block_rows)
            while end < stop and indices[end] == indices[end-1] + 1:
                end += 1
            result[start:end] = self._read(indices[start], end-start)
            start = end
        result.flags.writeable = False
        return result

    def flush(self) -> None:
        """Flush the stream without publishing rows."""
        self._base.flush()

    def flush_and_sync(self) -> None:
        """Request OS synchronization without changing visibility."""
        self._base.flush_and_sync()

    def close(self) -> None:
        """Release this session without publishing or removing pending data."""
        self._base.close()

    def __enter__(self) -> Self:
        self._base.__enter__()
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 traceback: TracebackType | None) -> None:
        self.close()
