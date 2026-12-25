"""Fixed-width directory entries from DESIGN.md §§5.4–5.5."""

from enum import IntFlag
from struct import Struct

from ..core.exceptions import CorruptStorageError, ValidationError
from ..core.models import RecordLocation
from .file_header import FileHeaderCodec

__all__ = ["RecordFlags", "RecordCodec"]

_ENTRY = Struct("<QQQQQQI12s")
_RESERVED = bytes(12)
_UINT64_MAX = (1 << 64) - 1
_MAX_FILE_POSITION = (1 << 63) - 1  # BinaryFile's signed offset and end limit.


class RecordFlags(IntFlag):
    """The only defined bits in a version 1 directory entry."""

    NONE = 0
    TOMBSTONE = 1
    HAS_PAYLOAD = 2
    HAS_METADATA = 4


_KNOWN_BITS = int(RecordFlags.TOMBSTONE | RecordFlags.HAS_PAYLOAD | RecordFlags.HAS_METADATA)


def _uint64(name: str, value: int) -> None:
    if type(value) is not int or not 0 <= value <= _UINT64_MAX:
        raise ValidationError(f"{name} must be a uint64 integer.")


def _span(field: str, offset: int, length: int, present: bool, minimum: int) -> None:
    _uint64(f"{field}_offset", offset)
    _uint64(f"{field}_length", length)
    if not present:
        if offset or length:
            raise ValidationError(f"Absent {field} must have zero offset and length.")
        return
    if offset < FileHeaderCodec.HEADER_SIZE:
        raise ValidationError(f"{field} offset points inside the file header.")
    if length < minimum:
        raise ValidationError(f"{field} length must be at least {minimum} bytes.")
    if length > _UINT64_MAX - offset:
        raise ValidationError(f"{field} end offset exceeds uint64.")


def _validate(location: RecordLocation, allow_tombstone: bool) -> None:
    _uint64("vector_id", location.vector_id)
    _uint64("vector_row", location.vector_row)
    flags = location.flags
    if type(flags) not in (int, RecordFlags) or not 0 <= flags < 1 << 32:
        raise ValidationError("flags must be a uint32 integer.")
    if int(flags) & ~_KNOWN_BITS:
        raise ValidationError("Unknown directory flags.")
    bits = RecordFlags(flags)
    tombstone = bool(bits & RecordFlags.TOMBSTONE)
    if tombstone:
        if bits != RecordFlags.TOMBSTONE or location.vector_row != _UINT64_MAX:
            raise ValidationError("A tombstone requires flags=1 and vector_row=UINT64_MAX.")
    elif location.vector_row == _UINT64_MAX:
        raise ValidationError("The tombstone row sentinel is invalid for a live record.")

    _span("payload", location.payload_offset, location.payload_length,
          bool(bits & RecordFlags.HAS_PAYLOAD), 0)
    # Even the smallest strict UTF-8 JSON object, {}, occupies two bytes.
    _span("metadata", location.metadata_offset, location.metadata_length,
          bool(bits & RecordFlags.HAS_METADATA), 2)
    if tombstone and not allow_tombstone:
        raise ValidationError("Tombstones are disabled in insertion-only directories.")


class RecordCodec:
    """Convert single entries without consulting a directory, manifest or data file."""

    ENTRY_SIZE = _ENTRY.size

    @staticmethod
    def directory_offset(entry_index: int) -> int:
        """Return a zero-based entry's file offset if the full entry fits BinaryFile."""
        _uint64("entry_index", entry_index)
        start = FileHeaderCodec.HEADER_SIZE
        if entry_index > (_MAX_FILE_POSITION - start - _ENTRY.size) // _ENTRY.size:
            raise ValidationError("Directory entry end exceeds the file offset limit.")
        return start + entry_index * _ENTRY.size

    @staticmethod
    def encode_directory(location: RecordLocation, *, allow_tombstone: bool = False) -> bytes:
        """Encode one validated location. Tombstone format access requires explicit opt-in."""
        if not isinstance(location, RecordLocation):
            raise ValidationError("Expected a RecordLocation.")
        if type(allow_tombstone) is not bool:
            raise ValidationError("allow_tombstone must be a boolean.")
        _validate(location, allow_tombstone)
        return _ENTRY.pack(
            location.vector_id, location.vector_row,
            location.payload_offset, location.payload_length,
            location.metadata_offset, location.metadata_length,
            location.flags, _RESERVED,
        )

    @staticmethod
    def decode_directory(data: bytes, *, allow_tombstone: bool = False) -> RecordLocation:
        """Decode exactly one entry. Invalid on-disk fields indicate corrupt storage."""
        if type(allow_tombstone) is not bool:
            raise ValidationError("allow_tombstone must be a boolean.")
        if not isinstance(data, bytes):
            raise ValidationError("Expected directory entry bytes.")
        if len(data) != _ENTRY.size:
            raise CorruptStorageError(f"Expected {_ENTRY.size} directory bytes, received {len(data)}.")
        identifier, row, po, pl, mo, ml, flags, reserved = _ENTRY.unpack(data)
        if reserved != _RESERVED:
            raise CorruptStorageError("Nonzero reserved directory bytes.")
        location = RecordLocation(
            vector_id=identifier, vector_row=row,
            payload_offset=po, payload_length=pl,
            metadata_offset=mo, metadata_length=ml, flags=flags,
        )
        try:
            _validate(location, allow_tombstone)
        except ValidationError as exc:
            raise CorruptStorageError(f"Invalid directory entry. {exc}") from exc
        return location
