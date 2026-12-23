"""Package and enumeration contracts from DESIGN.md section 4.1."""

import json
from enum import StrEnum
from importlib import import_module

import pytest

from vectorforge.core.enums import DataType, DistanceMetric, IndexType, StorageType


@pytest.mark.parametrize("module", ["vectorforge", "vectorforge.core", "vectorforge.core.enums"])
def test_package_import(module: str) -> None:
    assert import_module(module).__name__ == module


@pytest.mark.parametrize(
    ("enum_type", "values"),
    [
        (DistanceMetric, ("cosine", "euclidean", "dot_product")),
        (DataType, ("float32",)),
        (IndexType, ("brute_force", "ivf", "lsh", "hnsw")),
        (StorageType, ("contiguous", "in_memory", "paged", "segmented")),
    ],
)
def test_canonical_members(enum_type: type[StrEnum], values: tuple[str, ...]) -> None:
    # __members__ includes aliases, which ordinary enum iteration would skip.
    assert set(enum_type.__members__) == {value.upper() for value in values}
    for value in values:
        member = enum_type[value.upper()]
        assert member.value == value
        assert enum_type(value) is member
        assert isinstance(member, str)
        assert str(member) == value
        encoded = json.dumps(member)
        assert json.loads(encoded) == value
        assert enum_type(json.loads(encoded)) is member


@pytest.mark.parametrize(
    ("enum_type", "invalid"),
    [
        (DistanceMetric, "manhattan"),
        (DistanceMetric, "dot"),
        (DataType, "float64"),
        (DataType, "int32"),
        (IndexType, "kd_tree"),
        (StorageType, "unknown"),
    ],
)
def test_unknown_value(enum_type: type[StrEnum], invalid: str) -> None:
    with pytest.raises(ValueError):
        enum_type(invalid)


@pytest.mark.parametrize("enum_type", [DistanceMetric, DataType, IndexType, StorageType])
def test_strict_enum_input(enum_type: type[StrEnum]) -> None:
    for invalid in ("", None):
        with pytest.raises(ValueError):
            enum_type(invalid)
    for member in enum_type:
        for invalid in (member.value.upper(), f" {member.value}", f"{member.value} "):
            with pytest.raises(ValueError):
                enum_type(invalid)
