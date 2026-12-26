"""Lazy visible-row access over a caller-owned, serialized storage snapshot."""

from collections.abc import Iterable, Iterator, Mapping, Set
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ..core.exceptions import StorageError, ValidationError
from ..core.models import Float32Matrix
from ..storage.record_directory import RecordDirectory
from ..storage.vector_store import _index
from .memory_mapper import MemoryMapper

__all__ = ["BlockReader", "VectorBlock"]


@dataclass(frozen=True, slots=True, eq=False)
class VectorBlock:
    """Aligned, independent read-only arrays that survive snapshot closure."""

    rows: NDArray[np.int64]
    vector_ids: NDArray[np.uint64]
    vectors: Float32Matrix


class BlockReader:
    """Borrow two open handles from the same committed snapshot.

    Keep both handles stable while consuming iterators. After close or refresh,
    construct a new reader. The caller controls handle lifetime and must avoid
    concurrent mutations. Each retained block consumes its own output memory.
    """

    def __init__(self, mapper: MemoryMapper, directory: RecordDirectory) -> None:
        if not isinstance(mapper, MemoryMapper) or not isinstance(directory, RecordDirectory):
            raise ValidationError("Expected a MemoryMapper and RecordDirectory.")
        self._mapper = mapper
        self._directory = directory
        self._mapping_session = mapper._session
        self._directory_session = directory._session
        self._check_session()
        vectors, entries = mapper.header, directory.header
        if (vectors.collection_uuid != entries.collection_uuid
                or vectors.generation != entries.generation
                or mapper.committed_rows != directory.committed_vector_rows):
            raise ValidationError("Vector and directory snapshots are incompatible.")
        self._count = mapper.committed_rows

    def _check_session(self) -> None:
        if (self._mapper.closed or self._directory.closed
                or self._mapper._session is not self._mapping_session
                or self._directory._session is not self._directory_session):
            raise StorageError("Block reader snapshot is closed or has changed.")

    def iter_blocks(self, start: int = 0, stop: int | None = None) -> Iterator[VectorBlock]:
        """Scan active rows in ascending physical order within [start, stop)."""
        self._check_session()
        first = _index(start)
        end = self._count if stop is None else _index(stop)
        if not first <= end <= self._count:
            raise ValidationError("Invalid committed scan range.")
        return self._iterate(iter(range(first, end)))

    def iter_candidates(self, rows: Iterable[int | np.integer]) -> Iterator[VectorBlock]:
        """Preserve ordered candidate occurrences, including repeats, skipping inactive rows.

        Row validation is lazy. A later invalid candidate can follow valid blocks.
        """
        self._check_session()
        if isinstance(rows, np.ndarray):
            if rows.ndim != 1 or rows.dtype.kind not in "iu" or np.ma.isMaskedArray(rows):
                raise ValidationError("Expected a one-dimensional integer candidate array.")
        elif isinstance(rows, (str, bytes, bytearray, memoryview, Mapping, Set)):
            raise ValidationError("Expected ordered candidate rows.")
        try:
            candidates = iter(rows)
        except TypeError as exc:
            raise ValidationError("Expected iterable candidate rows.") from exc
        return self._iterate(candidates)

    def _iterate(self, candidates: Iterator[int | np.integer]) -> Iterator[VectorBlock]:
        self._check_session()
        rows: list[int] = []
        ids: list[int] = []
        for candidate in candidates:
            row = _index(candidate)
            if row >= self._count:
                raise ValidationError("Candidate outside committed vector range.")
            owner = self._directory.resolve_row(row)
            if owner is None:
                continue
            rows.append(row)
            ids.append(owner)
            if len(rows) == self._mapper.block_rows:
                yield self._read(rows, ids)
                self._check_session()
                rows.clear()
                ids.clear()
        self._check_session()
        if rows:
            yield self._read(rows, ids)

    def _read(self, rows: list[int], ids: list[int]) -> VectorBlock:
        self._check_session()
        if all(row == rows[0] + i for i, row in enumerate(rows)):
            vectors = self._mapper.read_range(rows[0], rows[-1] + 1)
        else:
            vectors = self._mapper.read_rows(rows)
        physical = np.asarray(rows, dtype=np.int64)
        public = np.asarray(ids, dtype=np.uint64)
        physical.flags.writeable = public.flags.writeable = False
        return VectorBlock(physical, public, vectors)
