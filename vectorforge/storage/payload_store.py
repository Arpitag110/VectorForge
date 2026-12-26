"""Append-only UTF-8 chunks with absolute byte ranges in payloads.vf."""

from collections.abc import Iterable, Mapping, Set
from pathlib import Path
from types import TracebackType
from typing import Self

from ..core.config import EngineConfig
from ..core.exceptions import CorruptStorageError, StorageError, ValidationError
from ..core.models import CollectionSchema
from ..core.validator import _encode_payload
from .base_store import BaseStore
from .file_header import FileHeader, FileKind

__all__ = ["PayloadStore"]


class PayloadStore:
    """One payload generation. Only a trusted caller can supply a visible prefix."""

    def __init__(self, path: str | Path = "payloads.vf", *, config: EngineConfig,
                 schema: CollectionSchema, generation: int) -> None:
        self._base = BaseStore(path, config=config, schema=schema, generation=generation,
                               file_kind=FileKind.PAYLOADS)
        self._max_bytes = config.max_payload_bytes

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
            raise CorruptStorageError("Payload file is shorter than its committed prefix.")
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

    def append(self, text: str | None) -> tuple[int, int]:
        """Stage a chunk and return its absolute offset and encoded length."""
        data = _encode_payload(text, self._max_bytes)
        offset = self._base.append(data or b"")
        return (0, 0) if data is None else (offset, len(data))

    def append_many(self, payloads: Iterable[str | None]) -> list[tuple[int, int]]:
        """Validate an ordered batch before one append. Caller bounds batch memory."""
        if not self.writable:
            raise StorageError("Payload store requires a writable session.")
        if isinstance(payloads, (str, bytes, bytearray, memoryview, Mapping, Set)):
            raise ValidationError("Expected an ordered batch of payloads.")
        try:
            items = iter(payloads)
        except TypeError as exc:
            raise ValidationError("Expected an iterable of payloads.") from exc

        buffer = bytearray()
        spans: list[tuple[int, int] | None] = []
        for text in items:
            data = _encode_payload(text, self._max_bytes)
            if data is None:
                spans.append(None)
            else:
                spans.append((len(buffer), len(data)))
                buffer.extend(data)
        start = self._base.append(buffer)
        return [(0, 0) if span is None else (start + span[0], span[1]) for span in spans]

    def read(self, offset: int, length: int) -> str | None:
        """Read one committed range. Only (0, 0) represents an absent payload."""
        if type(offset) is not int or type(length) is not int:
            raise ValidationError("Payload offset and length must be integers.")
        if self.closed:
            raise StorageError("Payload store is closed.")
        if offset == length == 0:
            return None
        if length > self._max_bytes:
            raise ValidationError("Payload range exceeds the configured byte limit.")
        data = self._base.read_exact(offset, length)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CorruptStorageError("Invalid UTF-8 in payload range.") from exc

    def flush(self) -> None:
        """Flush the stream without publishing payloads."""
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
