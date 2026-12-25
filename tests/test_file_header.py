"""Independent wire fixtures and BinaryFile integration for DESIGN.md §5.2."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from uuid import UUID

import pytest

from vectorforge.core.exceptions import (
    CorruptStorageError, StorageError, UnsupportedFormatError, ValidationError,
)
from vectorforge.storage.binary_file import BinaryFile
from vectorforge.storage.file_header import FileHeader, FileHeaderCodec, FileKind

IDENTITY = UUID("00112233-4455-6677-8899-aabbccddeeff")
GENERATION = 0xFEDCBA9876543210
D = 0x01020304
# Literal hex, independent of struct, UUID.bytes and production constants.
PREFIX = "56464f5247450000 0100 "
SUFFIX = (" 1032547698badcfe 00112233445566778899aabbccddeeff"
          " 00000000000000000000000000000000")
CASES = [
    (FileKind.VECTORS, D, 4, "0100 40000000 04030201 04000000"),
    (FileKind.PAYLOADS, 0, 1, "0200 40000000 00000000 01000000"),
    (FileKind.METADATA, 0, 1, "0300 40000000 00000000 01000000"),
    (FileKind.DIRECTORY, 0, 64, "0400 40000000 00000000 40000000"),
    (FileKind.CENTROIDS, D, 4, "0500 40000000 04030201 04000000"),
    (FileKind.CLUSTER_OFFSETS, 0, 8, "0600 40000000 00000000 08000000"),
    (FileKind.CLUSTER_MEMBERS, 0, 8, "0700 40000000 00000000 08000000"),
]
GOLDEN = bytes.fromhex(PREFIX + CASES[0][3] + SUFFIX)


@pytest.fixture
def vector() -> FileHeader:
    return FileHeader(file_kind=FileKind.VECTORS, collection_uuid=IDENTITY,
                      dimensions=D, generation=GENERATION)


@pytest.mark.parametrize("kind,dims,width,fields", CASES)
def test_golden(kind: FileKind, dims: int, width: int, fields: str) -> None:
    raw = bytes.fromhex(PREFIX + fields + SUFFIX)
    header = FileHeader(file_kind=kind, dimensions=dims, generation=GENERATION,
                        collection_uuid=IDENTITY)
    assert len(raw) == FileHeaderCodec.HEADER_SIZE == 64
    assert FileHeaderCodec.FORMAT_VERSION == 1
    assert header.element_size == width
    assert FileHeaderCodec.encode(header) == raw
    assert FileHeaderCodec.decode(raw) == header
    assert FileHeaderCodec.decode(FileHeaderCodec.encode(header)) == header


def test_identifiers_and_immutability(vector: FileHeader) -> None:
    assert len(FileKind.__members__) == len(CASES) == 7
    with pytest.raises(FrozenInstanceError):
        vector.generation = 9
    assert GOLDEN[32:48] == IDENTITY.bytes != IDENTITY.bytes_le


@pytest.mark.parametrize("generation", [0, 1, 2**64-1])
@pytest.mark.parametrize("dimensions", [1, 128, 2**32-1])
def test_bounds(vector: FileHeader, generation: int, dimensions: int) -> None:
    header = replace(vector, generation=generation, dimensions=dimensions)
    data = FileHeaderCodec.encode(header)
    assert data[16:20] == dimensions.to_bytes(4, "little")
    assert data[24:32] == generation.to_bytes(8, "little")
    assert FileHeaderCodec.decode(data) == header


@pytest.mark.parametrize("field,bad", [
    ("file_kind", 1), ("file_kind", True), ("file_kind", "vectors"),
    ("collection_uuid", IDENTITY.bytes), ("collection_uuid", str(IDENTITY)),
    ("generation", -1), ("generation", 2**64), ("generation", True), ("generation", 1.0),
    ("dimensions", 0), ("dimensions", -1), ("dimensions", 2**32),
    ("dimensions", True), ("dimensions", 128.0),
])
def test_bad_input(vector: FileHeader, field: str, bad: object) -> None:
    with pytest.raises(ValidationError, match=field):
        replace(vector, **{field: bad})


def test_api_types(vector: FileHeader) -> None:
    with pytest.raises(ValidationError):
        FileHeaderCodec.encode(None)
    with pytest.raises(ValidationError):
        FileHeaderCodec.decode("x"*64)
    with pytest.raises(ValidationError):
        FileHeaderCodec.validate(vector, None)


@pytest.mark.parametrize("kind,dims,width,fields", CASES)
def test_kind_constraints(kind: FileKind, dims: int, width: int, fields: str) -> None:
    wrong = 0 if dims else 1
    with pytest.raises(ValidationError, match="dimensions"):
        FileHeader(file_kind=kind, dimensions=wrong, generation=1, collection_uuid=IDENTITY)
    raw = bytes.fromhex(PREFIX + fields + SUFFIX)
    with pytest.raises(CorruptStorageError, match="dimensions"):
        FileHeaderCodec.decode(raw[:16] + wrong.to_bytes(4, "little") + raw[20:])
    with pytest.raises(CorruptStorageError, match="element size"):
        FileHeaderCodec.decode(raw[:20] + (width+1).to_bytes(4, "little") + raw[24:])


@pytest.mark.parametrize("index", [*range(8), *range(48, 64)])
def test_fixed_bytes(index: int) -> None:
    data = bytearray(GOLDEN)
    data[index] ^= 1
    with pytest.raises(CorruptStorageError, match="magic" if index < 8 else "reserved"):
        FileHeaderCodec.decode(bytes(data))


@pytest.mark.parametrize("version", [0, 2, 256, 65535])
def test_unknown_version(version: int) -> None:
    with pytest.raises(UnsupportedFormatError, match=str(version)):
        FileHeaderCodec.decode(GOLDEN[:8] + version.to_bytes(2, "little") + GOLDEN[10:])


@pytest.mark.parametrize("value", [0, 8, 256, 65535])
def test_bad_kind(value: int) -> None:
    with pytest.raises(CorruptStorageError, match="kind") as caught:
        FileHeaderCodec.decode(GOLDEN[:10] + value.to_bytes(2, "little") + GOLDEN[12:])
    assert isinstance(caught.value.__cause__, ValueError)


@pytest.mark.parametrize("size", [0, 63, 65, 2**32-1])
def test_declared_size(size: int) -> None:
    with pytest.raises(CorruptStorageError, match="header size"):
        FileHeaderCodec.decode(GOLDEN[:12] + size.to_bytes(4, "little") + GOLDEN[16:])


@pytest.mark.parametrize("size", [*range(64), 65, 128])
def test_actual_size(size: int) -> None:
    with pytest.raises(CorruptStorageError, match="64 header bytes"):
        FileHeaderCodec.decode((GOLDEN*2)[:size])


@pytest.mark.parametrize("field,other", [
    ("file_kind", FileKind.CENTROIDS), ("dimensions", D+1), ("generation", GENERATION-1),
    ("collection_uuid", UUID(bytes_le=IDENTITY.bytes)),
])
def test_wrong_identity(tmp_path: Path, vector: FileHeader, field: str, other: object) -> None:
    path = tmp_path / "file.vf"
    path.write_bytes(GOLDEN)
    with BinaryFile.open(path) as f, pytest.raises(CorruptStorageError, match=field):
        FileHeaderCodec.read(f, replace(vector, **{field: other}))
    assert path.read_bytes() == GOLDEN


def test_binary_file(tmp_path: Path, vector: FileHeader) -> None:
    path = tmp_path / "file.vf"
    with BinaryFile.create(path) as f:
        FileHeaderCodec.write_new(f, vector)
        assert f.size() == 64
        assert f.append(b"body") == 64
        with pytest.raises(ValidationError, match="empty"):
            FileHeaderCodec.write_new(f, replace(vector, generation=9))
        f.flush_and_sync()
    assert path.read_bytes() == GOLDEN + b"body"
    with BinaryFile.open(path) as f:
        assert FileHeaderCodec.read(f, vector) == vector
        assert f.read_exact(64, 4) == b"body"
    with pytest.raises(StorageError, match="closed"):
        FileHeaderCodec.read(f, vector)


@pytest.mark.parametrize("size", [0, 1, 32, 63])
def test_truncated_file(tmp_path: Path, vector: FileHeader, size: int) -> None:
    path = tmp_path / "file.vf"
    path.write_bytes(GOLDEN[:size])
    with BinaryFile.open(path) as f:
        with pytest.raises(CorruptStorageError, match="EOF"):
            FileHeaderCodec.read(f, vector)
        with pytest.raises(ValidationError if size else StorageError):
            FileHeaderCodec.write_new(f, vector)
    assert path.read_bytes() == GOLDEN[:size]
