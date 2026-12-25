"""Independent v1 directory wire fixtures and BinaryFile integration."""

from dataclasses import replace
from pathlib import Path
from uuid import UUID

import pytest

from vectorforge.core.exceptions import CorruptStorageError, ValidationError
from vectorforge.core.models import RecordLocation
from vectorforge.storage.binary_file import BinaryFile
from vectorforge.storage.file_header import FileHeader, FileHeaderCodec, FileKind
from vectorforge.storage.record_codec import RecordCodec, RecordFlags

MAX = 2**64 - 1
ZERO = RecordLocation(vector_id=0, vector_row=0)
BOTH = RecordLocation(
    vector_id=0xFEDCBA9876543210, vector_row=0x0102030405060708,
    payload_offset=0x1122334455667788, payload_length=0x1020304050607080,
    metadata_offset=0x123456789ABCDEF0, metadata_length=0x0817263544536271,
    flags=RecordFlags.HAS_PAYLOAD | RecordFlags.HAS_METADATA,
)
EMPTY = replace(ZERO, vector_id=MAX, payload_offset=64, flags=2)
DEAD = replace(ZERO, vector_id=7, vector_row=MAX, flags=1)
# Handwritten hex in file order, independent of struct and the production encoder.
BOTH_BYTES = bytes.fromhex(
    "1032547698badcfe 0807060504030201 8877665544332211 8070605040302010 "
    "f0debc9a78563412 7162534435261708 06000000 000000000000000000000000"
)
EMPTY_BYTES = bytes.fromhex(
    "ffffffffffffffff 0000000000000000 4000000000000000 0000000000000000 "
    "0000000000000000 0000000000000000 02000000 000000000000000000000000"
)
DEAD_BYTES = bytes.fromhex(
    "0700000000000000 ffffffffffffffff 0000000000000000 0000000000000000 "
    "0000000000000000 0000000000000000 01000000 000000000000000000000000"
)


@pytest.mark.parametrize("location,raw", [
    (ZERO, bytes(64)), (BOTH, BOTH_BYTES), (EMPTY, EMPTY_BYTES), (DEAD, DEAD_BYTES),
])
def test_golden(location: RecordLocation, raw: bytes) -> None:
    allow = location == DEAD
    assert len(raw) == RecordCodec.ENTRY_SIZE == 64
    assert RecordCodec.encode_directory(location, allow_tombstone=allow) == raw
    assert RecordCodec.decode_directory(raw, allow_tombstone=allow) == location


@pytest.mark.parametrize("location", [
    ZERO, BOTH, EMPTY, replace(ZERO, vector_id=MAX, vector_row=MAX-1),
    replace(EMPTY, payload_offset=MAX), replace(EMPTY, payload_length=MAX-64),
    replace(ZERO, flags=4, metadata_offset=64, metadata_length=2),
    replace(ZERO, flags=4, metadata_offset=MAX-2, metadata_length=2),
    replace(ZERO, flags=4, metadata_offset=64, metadata_length=MAX-64),
    replace(EMPTY, flags=6, metadata_offset=64, metadata_length=2),
])
def test_round_trip(location: RecordLocation) -> None:
    raw = RecordCodec.encode_directory(location)
    assert len(raw) == 64 and raw[52:] == bytes(12)
    assert RecordCodec.decode_directory(raw) == location


def test_absent_vs_empty() -> None:
    absent = replace(EMPTY, flags=0, payload_offset=0)
    raw = RecordCodec.encode_directory(absent)
    assert raw != EMPTY_BYTES
    assert RecordCodec.decode_directory(raw).payload_length == EMPTY.payload_length == 0
    assert RecordFlags(EMPTY.flags) == RecordFlags.HAS_PAYLOAD
    assert RecordFlags(0) == RecordFlags.NONE
    assert RecordFlags(1) == RecordFlags.TOMBSTONE
    assert RecordFlags(4) == RecordFlags.HAS_METADATA


@pytest.mark.parametrize("field", [
    "vector_id", "vector_row", "payload_offset", "payload_length",
    "metadata_offset", "metadata_length", "flags",
])
@pytest.mark.parametrize("bad", [-1, 2**64, True, False, 1.0, "1", None])
def test_invalid_numbers(field: str, bad: object) -> None:
    with pytest.raises(ValidationError, match=field):
        RecordCodec.encode_directory(replace(BOTH, **{field: bad}))


@pytest.mark.parametrize("bad", [2**32, 2**63])
def test_flag_width(bad: int) -> None:
    with pytest.raises(ValidationError, match="uint32"):
        RecordCodec.encode_directory(replace(ZERO, flags=bad))


@pytest.mark.parametrize("changes", [
    dict(payload_offset=64), dict(payload_length=1),
    dict(metadata_offset=64), dict(metadata_length=2),
    dict(flags=2), dict(flags=2, payload_offset=63, payload_length=1),
    dict(flags=2, payload_offset=MAX, payload_length=1),
    dict(flags=4, metadata_offset=0, metadata_length=2),
    dict(flags=4, metadata_offset=63, metadata_length=2),
    dict(flags=4, metadata_offset=64), dict(flags=4, metadata_offset=64, metadata_length=1),
    dict(flags=4, metadata_offset=MAX-1, metadata_length=2),
    dict(flags=6, payload_offset=64), dict(flags=8), dict(flags=2**32-1),
    dict(vector_row=MAX), dict(flags=1), dict(flags=3, vector_row=MAX, payload_offset=64),
    dict(flags=5, vector_row=MAX, metadata_offset=64, metadata_length=2),
    dict(flags=7, vector_row=MAX, payload_offset=64, metadata_offset=64, metadata_length=2),
    *[dict(flags=1, vector_row=MAX, **{field: 1}) for field in
      ("payload_offset", "payload_length", "metadata_offset", "metadata_length")],
])
def test_invalid_combinations(changes: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        RecordCodec.encode_directory(replace(ZERO, **changes), allow_tombstone=True)
    # Construct invalid bytes directly using the specified offsets.
    raw = bytearray(64)
    for offset, field in enumerate(("vector_id", "vector_row", "payload_offset", "payload_length",
                                    "metadata_offset", "metadata_length", "flags")):
        width = 4 if field == "flags" else 8
        raw[offset*8:offset*8+width] = changes.get(field, 0).to_bytes(width, "little")
    with pytest.raises(CorruptStorageError) as caught:
        RecordCodec.decode_directory(bytes(raw), allow_tombstone=True)
    assert isinstance(caught.value.__cause__, ValidationError)


def test_insertion_only() -> None:
    with pytest.raises(ValidationError, match="disabled"):
        RecordCodec.encode_directory(DEAD)
    with pytest.raises(CorruptStorageError, match="disabled"):
        RecordCodec.decode_directory(DEAD_BYTES)
    with pytest.raises(ValidationError):
        RecordCodec.encode_directory(DEAD, allow_tombstone=1)
    with pytest.raises(ValidationError):
        RecordCodec.decode_directory(DEAD_BYTES, allow_tombstone="yes")


@pytest.mark.parametrize("position", range(52, 64))
def test_reserved(position: int) -> None:
    raw = bytearray(BOTH_BYTES)
    raw[position] = 255
    with pytest.raises(CorruptStorageError, match="reserved"):
        RecordCodec.decode_directory(bytes(raw))


@pytest.mark.parametrize("size", [*range(64), 65, 128])
def test_size(size: int) -> None:
    with pytest.raises(CorruptStorageError, match="64"):
        RecordCodec.decode_directory(bytes(size))


def test_api_types() -> None:
    with pytest.raises(ValidationError):
        RecordCodec.encode_directory({})
    with pytest.raises(ValidationError):
        RecordCodec.decode_directory("x" * 64)


def test_checked_entry_offsets() -> None:
    assert RecordCodec.directory_offset(0) == 64
    assert RecordCodec.directory_offset(1) == 128
    assert RecordCodec.directory_offset(2**57-3) == 2**63-128
    for bad in (-1, False, 1.5, 2**57-2, 2**57-1, MAX, MAX+1):
        with pytest.raises(ValidationError):
            RecordCodec.directory_offset(bad)


def test_file_integration(tmp_path: Path) -> None:
    path = tmp_path / "directory.vf"
    header = FileHeader(file_kind=FileKind.DIRECTORY, generation=1, collection_uuid=UUID(int=7))
    with BinaryFile.create(path) as file:
        FileHeaderCodec.write_new(file, header)
        for i, location in enumerate((ZERO, EMPTY, BOTH)):
            assert file.append(RecordCodec.encode_directory(location)) == 64 + i*64
        assert file.size() == 256
        file.flush_and_sync()
    assert path.read_bytes()[64:] == bytes(64) + EMPTY_BYTES + BOTH_BYTES
    with BinaryFile.open(path) as file:
        assert FileHeaderCodec.read(file, header).element_size == RecordCodec.ENTRY_SIZE
        for i, expected in enumerate((ZERO, EMPTY, BOTH)):
            raw = file.read_exact(RecordCodec.directory_offset(i), RecordCodec.ENTRY_SIZE)
            assert RecordCodec.decode_directory(raw) == expected
