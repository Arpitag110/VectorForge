"""Logical data contracts. Raw input validation belongs to the validator.

Constructors expect compatible inputs. Frozen fields prevent reassignment, but
each record, query and result owns its own editable JSON content.
"""

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import MappingProxyType
from typing import TypedDict
from uuid import UUID, uuid4

import numpy as np
from numpy.typing import NDArray

from .enums import DataType, DistanceMetric, IndexType

type Float32Vector = NDArray[np.float32]
type Float32Matrix = NDArray[np.float32]
type JSONScalar = str | int | float | bool | None
type JSONValue = JSONScalar | list[JSONValue] | dict[str, JSONValue]
type Metadata = dict[str, JSONValue]
type FilterSpec = dict[str, JSONValue]


class IndexDescriptor(TypedDict):
    """Identity of the published index, separate from its build parameters."""

    type: IndexType
    generation: int
    built_for_commit: int
    storage_generation: int


def _owned_vector(values: Float32Vector) -> Float32Vector:
    """Copy canonical data in C order onto an immutable, independent buffer."""
    array = np.asarray(values, dtype=np.float32)
    return np.frombuffer(array.tobytes(order="C"), dtype=np.float32).reshape(array.shape)


@dataclass(frozen=True, slots=True, kw_only=True)
class CollectionSchema:
    """Immutable identity and embedding space shared by a collection."""

    name: str
    dimensions: int
    metric: DistanceMetric
    collection_id: UUID = field(default_factory=uuid4)
    dtype: DataType = DataType.FLOAT32
    embedding_model: str | None = None
    embedding_model_version: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    schema_version: int = 1


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class VectorRecord:
    """Public ID, embedding, optional original text and application metadata."""

    vector_id: int
    embedding: Float32Vector = field(repr=False)
    payload: str | None = field(default=None, repr=False)
    metadata: Metadata | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "embedding", _owned_vector(self.embedding))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordLocation:
    """Directory information in memory. Offsets and lengths count bytes."""

    vector_id: int
    vector_row: int
    payload_offset: int = 0
    payload_length: int = 0
    metadata_offset: int = 0
    metadata_length: int = 0
    flags: int = 0


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class SearchQuery:
    """One request. An unspecified index leaves selection to the planner."""

    query_vector: Float32Vector = field(repr=False)
    top_k: int
    index_type: IndexType | None = None
    nprobe: int | None = None
    filter: FilterSpec | None = field(default=None, repr=False)
    include_payload: bool = False
    include_metadata: bool = False
    guarantee_coverage: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "query_vector", _owned_vector(self.query_vector))
        object.__setattr__(self, "filter", deepcopy(self.filter))


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchResult:
    """One ranked match with a one-based rank and optional requested content."""

    vector_id: int
    score: float
    rank: int
    payload: str | None = field(default=None, repr=False)
    metadata: Metadata | None = field(default=None, repr=False, hash=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchStats:
    """Final counters and source identity for one search execution."""

    actual_index: IndexType
    candidate_count: int
    distance_count: int
    centroid_distance_count: int
    eligible_count_examined: int
    elapsed_ns: int
    returned_count: int
    storage_generation: int
    commit_sequence: int
    requested_index: IndexType | None = None
    fallback_reason: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class IndexConfig:
    """Index parameters and optional source identity for a resolved build."""

    index_type: IndexType
    metric: DistanceMetric
    nlist: int | None = None
    nprobe: int | None = None
    max_iterations: int = 50
    tolerance: float = 1e-4
    seed: int = 42
    source_collection_id: UUID | None = None
    source_storage_generation: int | None = None
    source_commit_sequence: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CollectionManifest:
    """Committed counts, including file headers in both byte totals."""

    format_version: int = 1
    storage_generation: int = 1
    commit_sequence: int = 0
    committed_vector_rows: int = 0
    active_vector_count: int = 0
    directory_entries: int = 0
    payload_committed_bytes: int = 64
    metadata_committed_bytes: int = 64
    index: IndexDescriptor | MappingProxyType[str, object] | None = field(
        default=None, hash=False
    )

    def __post_init__(self) -> None:
        if self.index is not None:
            # All descriptor values are immutable scalars.
            object.__setattr__(self, "index", MappingProxyType(dict(self.index)))


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class Snapshot:
    """Borrow a stable directory and matrix from the snapshot owner.

    The owner must keep the backing data alive and unchanged for all readers.
    Constructing this view neither pins resources nor copies the matrix.
    """

    schema: CollectionSchema
    manifest: CollectionManifest
    directory: Mapping[int, RecordLocation] = field(repr=False)
    vectors: Float32Matrix = field(repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "directory", MappingProxyType(self.directory))
        readonly = memoryview(self.vectors).toreadonly()
        object.__setattr__(self, "vectors", np.asarray(readonly))

    @property
    def collection_id(self) -> UUID:
        """Collection identity from the schema."""
        return self.schema.collection_id

    @property
    def storage_generation(self) -> int:
        """Committed storage generation."""
        return self.manifest.storage_generation

    @property
    def commit_sequence(self) -> int:
        """Data commit visible to this reader."""
        return self.manifest.commit_sequence
