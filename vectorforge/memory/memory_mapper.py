"""Single-owner vector snapshots backed by the operating system's page cache.

The owner must serialize access and release mappings before truncation or
replacement. A size check cannot protect against concurrent POSIX truncation.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

import numpy as np

from ..core.config import EngineConfig
from ..core.exceptions import CorruptStorageError, StorageError, ValidationError
from ..core.models import CollectionSchema, Float32Matrix, Float32Vector
from ..storage.file_header import FileHeader, FileHeaderCodec
from ..storage.vector_store import VectorStore, _index

__all__ = ["MappingStats", "MemoryMapper"]

_FLOAT = np.dtype("<f4")


@dataclass(frozen=True, slots=True)
class MappingStats:
    """Logical data and requested mapping span, excluding OS page rounding and RSS."""

    shape: tuple[int, int]
    logical_bytes: int
    mapped_bytes: int
    physical_bytes: int


class MemoryMapper:
    """Pin a committed vectors.vf prefix. No mapped array escapes this owner."""

    def __init__(self, path: str | Path = "vectors.vf", *, config: EngineConfig,
                 schema: CollectionSchema, generation: int) -> None:
        self._store = VectorStore(path, config=config, schema=schema, generation=generation)
        self._block = config.block_rows
        self._matrix: np.memmap | None = None
        self._session = object()

    @property
    def header(self) -> FileHeader:
        """Validated vector identity for pairing an open snapshot with its directory."""
        return self._store.header

    @property
    def block_rows(self) -> int:
        """Configured maximum transfer size in rows."""
        return self._block

    @property
    def closed(self) -> bool:
        """An empty open snapshot has a file handle but no mapping."""
        return self._store.closed

    @property
    def committed_rows(self) -> int:
        """Visible physical row count for this session."""
        return self._store.committed_rows

    @property
    def shape(self) -> tuple[int, int]:
        """Logical matrix shape including the empty case."""
        return self.committed_rows, self._store.header.dimensions

    def open(self, *, committed_rows: int) -> Self:
        """Validate identity and size before mapping only the requested prefix."""
        self._store.open(committed_rows=committed_rows)
        try:
            if self.committed_rows:
                try:
                    self._matrix = np.memmap(
                        self._store._mapping_stream(), dtype=_FLOAT, mode="r",
                        offset=FileHeaderCodec.HEADER_SIZE, shape=self.shape, order="C",
                    )
                except (OSError, ValueError, OverflowError, MemoryError) as exc:
                    raise StorageError("Cannot map committed vector data.") from exc
        except BaseException:
            self.close()
            raise
        return self

    def refresh(self, *, committed_rows: int) -> Self:
        """Revalidate even unchanged counts. Failure leaves the session closed."""
        if self.closed:
            raise StorageError("Cannot refresh a closed mapper.")
        self.close()
        return self.open(committed_rows=committed_rows)

    def _check_size(self) -> int:
        try:
            return self._store.physical_size()
        except StorageError:
            self.close()
            raise

    def stats(self) -> MappingStats:
        """Report file bytes and mapping span including the aligned header prefix."""
        physical = self._check_size()
        mapped = 0 if self._matrix is None else len(self._matrix._mmap)
        return MappingStats(self.shape, self.committed_rows * self._store.row_size,
                            mapped, physical)

    def _copy(self, result: Float32Matrix, selection: slice | list[int]) -> None:
        # Recheck the pinned descriptor immediately before each bounded transfer.
        self._check_size()
        if self._matrix is None:
            raise StorageError("No vector data mapped.")
        result[:] = self._matrix[selection]
        try:
            self._store._check_values(result)
        except ValidationError as exc:
            raise CorruptStorageError("Invalid mapped vector values.") from exc

    def read_row(self, row: int | np.integer) -> Float32Vector:
        """Copy a single committed physical row."""
        index = _index(row)
        return self.read_range(index, index + 1)[0]

    def read_range(self, start: int, stop: int) -> Float32Matrix:
        """Copy [start, stop) in bounded transfers, allowing an empty range."""
        first, end = _index(start), _index(stop)
        if not first <= end <= self.committed_rows:
            raise ValidationError("Invalid committed row range.")
        result = np.empty((end - first, self.shape[1]), dtype=_FLOAT)
        for pos in range(first, end, self._block):
            limit = min(pos + self._block, end)
            self._copy(result[pos-first:limit-first], slice(pos, limit))
        result.flags.writeable = False
        return result

    def read_rows(self, rows: Sequence[int] | np.ndarray) -> Float32Matrix:
        """Gather in caller order with duplicates. Only the output scales with request size."""
        visible, dims = self.shape
        if isinstance(rows, np.ndarray):
            if rows.ndim != 1 or rows.dtype.kind not in "iu" or np.ma.isMaskedArray(rows):
                raise ValidationError("Expected a one-dimensional integer array.")
        elif not isinstance(rows, Sequence) or isinstance(rows, (str, bytes, bytearray, memoryview)):
            raise ValidationError("Expected a sequence of physical rows.")
        result = np.empty((len(rows), dims), dtype=_FLOAT)
        for start in range(0, len(rows), self._block):
            stop = min(start + self._block, len(rows))
            indices = [_index(rows[i]) for i in range(start, stop)]
            if any(i >= visible for i in indices):
                raise ValidationError("Row outside committed vector range.")
            self._copy(result[start:stop], indices)
        result.flags.writeable = False
        return result

    def close(self) -> None:
        """Release the OS mapping before the file, including on Windows."""
        self._session = object()
        matrix, self._matrix = self._matrix, None
        try:
            if matrix is not None:
                # NumPy has no public memmap.close(). We exclusively own all views.
                matrix._mmap.close()
        except (OSError, BufferError) as exc:
            raise StorageError("Cannot release vector mapping.") from exc
        finally:
            self._store.close()

    def __enter__(self) -> Self:
        if self.closed:
            raise StorageError("Mapper is closed.")
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 traceback: TracebackType | None) -> None:
        self.close()
