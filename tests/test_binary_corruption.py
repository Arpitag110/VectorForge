"""P02-T04. Exercise the three storage primitives together against independent bytes."""

import errno
import io
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import pytest

from vectorforge.core.exceptions import (
    CorruptStorageError, StorageError, UnsupportedFormatError, ValidationError,
)
from vectorforge.storage.binary_file import BinaryFile
from vectorforge.storage.file_header import FileHeader, FileHeaderCodec, FileKind
from vectorforge.storage.record_codec import RecordCodec

# No production encoder supplies the input or the expected bytes.
HEADER = bytes.fromhex(
    "56464f5247450000 0100 0400 40000000 00000000 40000000 "
    "0900000000000000 00112233445566778899aabbccddeeff "
    "00000000000000000000000000000000"
)
ENTRY = bytes.fromhex(
    "2a00000000000000 0100000000000000 4000000000000000 0000000000000000 "
    "4000000000000000 0200000000000000 06000000 000000000000000000000000"
)
# First live entry has ID and row zero, no text or metadata.
IMAGE = HEADER + bytes(64) + ENTRY
EXPECTED = FileHeader(file_kind=FileKind.DIRECTORY, generation=9,
                      collection_uuid=UUID("00112233-4455-6677-8899-aabbccddeeff"))
MAX = 2**64 - 1


def _read_second(file: BinaryFile) -> int:
    header = FileHeaderCodec.read(file, EXPECTED)
    data = file.read_exact(RecordCodec.directory_offset(1), header.element_size)
    return RecordCodec.decode_directory(data).vector_id


def _reject(path: Path, image: bytes, error: type[StorageError], message: str) -> None:
    path.write_bytes(image)
    # A writable handle makes the non-modification check meaningful.
    with BinaryFile.open(path, writable=True) as file:
        with pytest.raises(error, match=message) as caught:
            _read_second(file)
        assert type(caught.value) is error
        assert file.size() == len(image)
    assert path.read_bytes() == image


@pytest.mark.parametrize("offset,replacement,error,message", [
    (0, b"v", CorruptStorageError, "magic"),
    (7, b"\x01", CorruptStorageError, "magic"),
    (8, b"\x00\x01", UnsupportedFormatError, "version 256"),
    (10, b"\xff\xff", CorruptStorageError, "kind"),
    (12, b"\x00\x00\x00\x40", CorruptStorageError, "header size"),
    (16, b"\x01", CorruptStorageError, "dimensions"),
    (20, b"\x04", CorruptStorageError, "element size"),
    (31, b"\x80", CorruptStorageError, "generation"),
    (47, b"\xfe", CorruptStorageError, "collection_uuid"),
    (63, b"\x01", CorruptStorageError, "reserved"),
])
def test_damaged_header(tmp_path: Path, offset: int, replacement: bytes,
                        error: type[StorageError], message: str) -> None:
    altered = IMAGE[:offset] + replacement + IMAGE[offset + len(replacement):]
    _reject(tmp_path / "directory.vf", altered, error, message)


def test_valid_header_wrong_role(tmp_path: Path) -> None:
    # A structurally correct payload header must still fail the external kind check.
    wrong = HEADER[:10] + b"\x02" + HEADER[11:20] + b"\x01" + HEADER[21:]
    assert FileHeaderCodec.decode(wrong).file_kind is FileKind.PAYLOADS
    _reject(tmp_path / "directory.vf", wrong + IMAGE[64:], CorruptStorageError, "file_kind")


@pytest.mark.parametrize("cut", [0, 7, 8, 10, 12, 16, 20, 24, 32, 48, 63, 64, 127, *range(128, 192)])
def test_missing_required_bytes(tmp_path: Path, cut: int) -> None:
    # The caller requests entry 1. A shorter directory alone need not be corrupt.
    _reject(tmp_path / "directory.vf", IMAGE[:cut], CorruptStorageError, "EOF")


@pytest.mark.parametrize("offset,width,value,message", [
    (48, 4, 1 << 31, "flags"),
    (48, 4, 4, "Absent payload"),
    (48, 4, 2, "Absent metadata"),
    (16, 8, 63, "payload offset"),
    (24, 8, MAX - 63, "payload end"),
    (32, 8, MAX - 1, "metadata end"),
    (40, 8, 1, "metadata length"),
    (8, 8, MAX, "sentinel"),
    (48, 4, 7, "tombstone"),
    (52, 1, 128, "reserved"),
    (63, 1, 1, "reserved"),
])
def test_damaged_second_entry(tmp_path: Path, offset: int, width: int, value: int, message: str) -> None:
    entry = ENTRY[:offset] + value.to_bytes(width, "little") + ENTRY[offset+width:]
    _reject(tmp_path / "directory.vf", IMAGE[:128] + entry, CorruptStorageError, message)


@pytest.mark.parametrize("field", [None, 8, 16, 24, 32, 40])
def test_tombstone_boundaries(tmp_path: Path, field: int | None) -> None:
    dead = bytearray(ENTRY[:8] + b"\xff"*8 + bytes(32) + b"\x01" + bytes(15))
    if field is None:
        assert RecordCodec.decode_directory(bytes(dead), allow_tombstone=True).vector_id == 42
        message = "disabled"
    else:
        dead[field] ^= 1
        with pytest.raises(CorruptStorageError):
            RecordCodec.decode_directory(bytes(dead), allow_tombstone=True)
        message = "Invalid directory entry"
    _reject(tmp_path / "directory.vf", IMAGE[:128] + dead, CorruptStorageError, message)


def test_structural_limit(tmp_path: Path) -> None:
    # Without a checksum or independent ID reference both records are well-formed.
    path = tmp_path / "directory.vf"
    for image, expected in [(IMAGE, 42), (IMAGE[:128] + b"\x2b" + ENTRY[1:], 43)]:
        path.write_bytes(image)
        with BinaryFile.open(path) as file:
            assert _read_second(file) == expected
        assert path.read_bytes() == image


@pytest.mark.parametrize("writable", [False, True])
def test_open_failure(tmp_path: Path, writable: bool) -> None:
    path = tmp_path / "directory.vf"
    with pytest.raises(StorageError) as missing:
        BinaryFile.open(path, writable=writable)
    assert isinstance(missing.value.__cause__, FileNotFoundError)
    assert not path.exists()
    path.write_bytes(IMAGE)
    # Deterministic even with admin privileges or Windows ACL differences.
    denied = PermissionError(errno.EACCES, "denied")
    with patch.object(io, "FileIO", side_effect=denied):
        with pytest.raises(StorageError) as caught:
            BinaryFile.open(path, writable=writable)
    assert type(caught.value) is StorageError and caught.value.__cause__ is denied
    assert path.read_bytes() == IMAGE


@pytest.mark.parametrize("start", [0, 128])
@pytest.mark.parametrize("outcome", ["resume", "eof", "error"])
def test_transfer_after_size_check(tmp_path: Path, start: int, outcome: str) -> None:
    path = tmp_path / "directory.vf"
    path.write_bytes(IMAGE)
    failure = OSError(errno.EIO, "device failure")
    with BinaryFile.open(path, writable=True) as file:
        raw = file._file
        calls = []

        def interrupted_read(size: int) -> bytes:
            if start <= raw.tell() < start + 64:
                calls.append((raw.tell(), size))
                if len(calls) == 1:
                    return raw.read(13)
                if len(calls) == 2:
                    raise InterruptedError()
                if outcome == "eof":
                    return b""
                if outcome == "error":
                    raise failure
            return raw.read(size)

        with patch.object(file, "_file", wraps=raw) as proxy:
            proxy.closed = False
            proxy.read.side_effect = interrupted_read
            if outcome == "resume":
                assert _read_second(file) == 42
            elif outcome == "eof":
                with pytest.raises(CorruptStorageError, match=f"EOF at offset {start+13}"):
                    _read_second(file)
            else:
                with pytest.raises(StorageError) as caught:
                    _read_second(file)
                assert type(caught.value) is StorageError and caught.value.__cause__ is failure
            assert calls == [(start, 64), (start+13, 51), (start+13, 51)]
        assert _read_second(file) == 42
    assert path.read_bytes() == IMAGE


def test_bounds_and_read_only(tmp_path: Path) -> None:
    path = tmp_path / "directory.vf"
    path.write_bytes(IMAGE)
    with BinaryFile.open(path) as file:
        for operation, args in [(file.write_all, (0, b"x")), (file.truncate, (0,)),
                                (file.append, (ENTRY,)), (file.flush_and_sync, ())]:
            with pytest.raises(StorageError, match="read-only"):
                operation(*args)
    with BinaryFile.open(path, writable=True) as file:
        for offset, length in [(-1, 1), (0, -1), (2**63 - 1, 1), (0, 2**63)]:
            with pytest.raises(ValidationError):
                file.read_exact(offset, length)
        with patch.object(file, "size", return_value=2**63-1):
            with pytest.raises(ValidationError, match="end offset"):
                file.append(b"x")
        with pytest.raises(ValidationError):
            RecordCodec.directory_offset(2**57-2)
        assert _read_second(file) == 42
    assert path.read_bytes() == IMAGE


@pytest.mark.parametrize("failure", [False, True])
def test_partial_append(tmp_path: Path, failure: bool) -> None:
    path = tmp_path / "directory.vf"
    path.write_bytes(IMAGE[:128])
    fault = OSError(errno.ENOSPC, "no space")
    with BinaryFile.open(path, writable=True) as file:
        raw = file._file
        attempts = []

        def write(data: memoryview) -> int:
            attempts.append(bytes(data))
            if len(attempts) == 1:
                return raw.write(data[:17])
            if len(attempts) == 2:
                raise InterruptedError()
            if failure:
                raise fault
            return raw.write(data)

        with patch.object(file, "_file", wraps=raw) as proxy:
            proxy.closed = False
            proxy.write.side_effect = write
            if failure:
                with pytest.raises(StorageError) as caught:
                    file.append(ENTRY)
                assert caught.value.__cause__ is fault
            else:
                assert file.append(ENTRY) == 128
        assert attempts == [ENTRY, ENTRY[17:], ENTRY[17:]]
    expected = IMAGE[:145] if failure else IMAGE
    assert path.read_bytes() == expected
    with BinaryFile.open(path) as file:
        if failure:
            with pytest.raises(CorruptStorageError, match="EOF"):
                _read_second(file)
        else:
            assert _read_second(file) == 42
    assert path.read_bytes() == expected
