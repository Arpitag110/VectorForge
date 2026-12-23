"""Stable identifiers for VectorForge configuration and data contracts."""

from enum import StrEnum, unique


@unique
class DistanceMetric(StrEnum):
    """Scoring conventions for a collection."""

    COSINE = "cosine"
    EUCLIDEAN = "euclidean"
    DOT_PRODUCT = "dot_product"


@unique
class DataType(StrEnum):
    """Logical vector element types allowed by the v1 design."""

    FLOAT32 = "float32"


@unique
class IndexType(StrEnum):
    """Planned index identifiers, including optional LSH and HNSW."""

    BRUTE_FORCE = "brute_force"
    IVF = "ivf"
    LSH = "lsh"
    HNSW = "hnsw"


@unique
class StorageType(StrEnum):
    """Contiguous is the v1 design. In-memory is reserved for reference tests.

    Paged and segmented layouts are future options.
    """

    CONTIGUOUS = "contiguous"
    IN_MEMORY = "in_memory"
    PAGED = "paged"
    SEGMENTED = "segmented"
