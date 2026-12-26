"""Append-only UTF-8 JSON objects with absolute byte ranges in metadata.vf."""

import json
from collections.abc import Iterable, Mapping, Set
from pathlib import Path
from types import TracebackType
from typing import Self

from ..core.config import EngineConfig
from ..core.exceptions import CorruptStorageError, StorageError, ValidationError
from ..core.models import CollectionSchema, Metadata
from ..core.validator import _check_json_object
from .base_store import BaseStore
from .file_header import FileHeader, FileKind

__all__ = ["MetadataStore"]


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Prevent silent last-key-wins decoding, including nested objects."""
    result = dict(pairs)
    if len(result) != len(pairs):
        raise CorruptStorageError("Duplicate JSON object key in metadata.")
    return result


class MetadataStore:
    """One metadata generation. Only a trusted caller can supply a visible prefix."""

    def __init__(self, path: str | Path = "metadata.vf", *, config: EngineConfig,
                 schema: CollectionSchema, generation: int) -> None:
        self._base = BaseStore(path, config=config, schema=schema, generation=generation,
                               file_kind=FileKind.METADATA)
        self._max_bytes = config.max_metadata_bytes

    @property
    def header(self) -> FileHeader:
        """Expected immutable file identity."""
        return self._base.header

    @property
    def committed_size(self) -> int:
        """Exclusive end of the visible prefix, including the header."""
        return self._base.committed_size

    def physical_size(self) -> int:
        """Report bytes including the header and any uncommitted tail."""
        size = self._base.physical_size()
        if size < self._base.committed_size:
            raise CorruptStorageError("Metadata file is shorter than its committed prefix.")
        return size

    @property
    def closed(self) -> bool:
        """Whether there is no active session."""
        return self._base.closed

    @property
    def writable(self) -> bool:
        """Whether the current session has write access."""
        return self._base.writable

    def create(self) -> Self:
        """Exclusively create a writable header-only file."""
        self._base.create()
        return self

    def open(self, *, committed_size: int, writable: bool = False) -> Self:
        """Validate identity and pin a committed byte length for this session."""
        self._base.open(committed_size=committed_size, writable=writable)
        return self

    def _encode(self, metadata: Metadata | None) -> bytes | None:
        if metadata is None:
            return None
        _check_json_object(metadata, "Metadata", self._max_bytes)
        try:
            return json.dumps(metadata, ensure_ascii=False, allow_nan=False,
                              separators=(",", ":")).encode("utf-8")
        except (ValueError, TypeError, RecursionError, OverflowError) as exc:
            raise ValidationError("Cannot encode metadata as strict UTF-8 JSON.") from exc

    def append(self, metadata: Metadata | None) -> tuple[int, int]:
        """Stage an object and return its absolute offset and encoded length."""
        data = self._encode(metadata)
        offset = self._base.append(data or b"")
        return (0, 0) if data is None else (offset, len(data))

    def append_many(self, records: Iterable[Metadata | None]) -> list[tuple[int, int]]:
        """Validate an ordered batch before one append. Caller bounds batch memory."""
        if not self.writable:
            raise StorageError("Metadata store requires a writable session.")
        if isinstance(records, (str, bytes, bytearray, memoryview, Mapping, Set)):
            raise ValidationError("Expected an ordered batch of records.")
        try:
            items = iter(records)
        except TypeError as exc:
            raise ValidationError("Expected an iterable of records.") from exc

        buffer = bytearray()
        spans: list[tuple[int, int] | None] = []
        for metadata in items:
            data = self._encode(metadata)
            if data is None:
                spans.append(None)
            else:
                spans.append((len(buffer), len(data)))
                buffer.extend(data)
        start = self._base.append(buffer)
        return [(0, 0) if span is None else (start + span[0], span[1]) for span in spans]

    def read(self, offset: int, length: int) -> Metadata | None:
        """Read one committed range. Only (0, 0) represents absent metadata."""
        if type(offset) is not int or type(length) is not int:
            raise ValidationError("Metadata offset and length must be integers.")
        if self.closed:
            raise StorageError("Metadata store is closed.")
        if offset == length == 0:
            return None
        if length > self._max_bytes:
            raise ValidationError("Metadata range exceeds the configured byte limit.")
        data = self._base.read_exact(offset, length)
        try:
            obj = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object)
            # Reject non-object roots, escaped surrogates, NaN and exponent overflow.
            _check_json_object(obj, "Metadata")
            return obj
        except (ValueError, ValidationError, RecursionError, OverflowError) as exc:
            raise CorruptStorageError("Invalid UTF-8 JSON metadata object.") from exc

    def flush(self) -> None:
        """Flush the stream without publishing metadata."""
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
