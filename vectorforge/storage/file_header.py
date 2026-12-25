"""Immutable v1 binary file headers (DESIGN.md §§5.2, 5.7)."""

from dataclasses import dataclass
from enum import IntEnum
from struct import Struct
from uuid import UUID

from ..core.exceptions import CorruptStorageError, UnsupportedFormatError, ValidationError
from .binary_file import BinaryFile

__all__ = ["FileKind", "FileHeader", "FileHeaderCodec"]

_MAGIC = b"VFORGE\x00\x00"
_VERSION = 1
_LAYOUT = Struct("<8sHHIIIQ16s16s")
_RESERVED = bytes(16)


class FileKind(IntEnum):
    """On-disk identifiers, independent of the engine's storage strategy."""

    VECTORS = 1
    PAYLOADS = 2
    METADATA = 3
    DIRECTORY = 4
    CENTROIDS = 5
    CLUSTER_OFFSETS = 6
    CLUSTER_MEMBERS = 7


_ELEMENT_SIZE = {
    FileKind.VECTORS: 4,
    FileKind.PAYLOADS: 1,
    FileKind.METADATA: 1,
    FileKind.DIRECTORY: 64,
    FileKind.CENTROIDS: 4,
    FileKind.CLUSTER_OFFSETS: 8,
    FileKind.CLUSTER_MEMBERS: 8,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class FileHeader:
    """File identity. Generation refers to the owning storage or index generation."""

    file_kind: FileKind
    collection_uuid: UUID
    generation: int
    dimensions: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.file_kind, FileKind):
            raise ValidationError("file_kind must be a FileKind member.")
        if not isinstance(self.collection_uuid, UUID):
            raise ValidationError("collection_uuid must be a UUID.")
        if type(self.generation) is not int or not 0 <= self.generation < 2**64:
            raise ValidationError("generation must be a uint64 integer.")
        if type(self.dimensions) is not int:
            raise ValidationError("dimensions must be an integer.")
        if self.file_kind in (FileKind.VECTORS, FileKind.CENTROIDS):
            if not 1 <= self.dimensions < 2**32:
                raise ValidationError("Vector and centroid dimensions must be positive uint32 values.")
        elif self.dimensions != 0:
            raise ValidationError("Only vectors and centroids may have nonzero dimensions.")

    @property
    def element_size(self) -> int:
        """Fixed byte width of one element for this file kind."""
        return _ELEMENT_SIZE[self.file_kind]


class FileHeaderCodec:
    """Encode and validate a fixed v1 prefix without interpreting the file body."""

    HEADER_SIZE = _LAYOUT.size
    FORMAT_VERSION = _VERSION

    @staticmethod
    def encode(header: FileHeader) -> bytes:
        """Serialize one validated header with fixed magic and zero padding."""
        if not isinstance(header, FileHeader):
            raise ValidationError("Expected a FileHeader.")
        return _LAYOUT.pack(
            _MAGIC, _VERSION, header.file_kind, _LAYOUT.size, header.dimensions,
            header.element_size, header.generation, header.collection_uuid.bytes, _RESERVED,
        )

    @staticmethod
    def decode(data: bytes) -> FileHeader:
        """Check structural invariants on exactly one header, without external identity."""
        if not isinstance(data, bytes):
            raise ValidationError("Expected header bytes.")
        if len(data) != _LAYOUT.size:
            raise CorruptStorageError(f"Expected {_LAYOUT.size} header bytes, received {len(data)}.")
        magic, version, kind, size, dims, width, generation, uuid_bytes, reserved = _LAYOUT.unpack(data)
        if magic != _MAGIC:
            raise CorruptStorageError("Invalid file magic.")
        if version != _VERSION:
            raise UnsupportedFormatError(f"Unsupported file format version {version}.")
        if size != _LAYOUT.size:
            raise CorruptStorageError(f"Invalid header size {size}.")
        if reserved != _RESERVED:
            raise CorruptStorageError("Nonzero reserved header bytes.")
        try:
            file_kind = FileKind(kind)
        except ValueError as exc:
            raise CorruptStorageError(f"Unknown v1 file kind {kind}.") from exc
        try:
            header = FileHeader(file_kind=file_kind, dimensions=dims, generation=generation,
                                collection_uuid=UUID(bytes=uuid_bytes))
        except ValidationError as exc:
            raise CorruptStorageError(f"Invalid header dimensions for {file_kind.name}.") from exc
        if width != header.element_size:
            raise CorruptStorageError(f"Invalid element size {width} for {file_kind.name}.")
        return header

    @staticmethod
    def validate(header: FileHeader, expected_identity: FileHeader) -> None:
        """Reject a well-formed file belonging to a different collection, generation or role."""
        if not isinstance(header, FileHeader) or not isinstance(expected_identity, FileHeader):
            raise ValidationError("Expected FileHeader identities.")
        for field in ("file_kind", "collection_uuid", "generation", "dimensions"):
            if getattr(header, field) != getattr(expected_identity, field):
                raise CorruptStorageError(f"File header {field} mismatch.")

    @classmethod
    def write_new(cls, file: BinaryFile, header: FileHeader) -> None:
        """Initialize an empty, exclusively owned file. The caller manages sync and close."""
        data = cls.encode(header)
        if file.size() != 0:
            raise ValidationError("Header initialization requires an empty file.")
        file.write_all(0, data)

    @classmethod
    def read(cls, file: BinaryFile, expected_identity: FileHeader) -> FileHeader:
        """Read the prefix at offset zero and check it against trusted external identity."""
        header = cls.decode(file.read_exact(0, _LAYOUT.size))
        cls.validate(header, expected_identity)
        return header
