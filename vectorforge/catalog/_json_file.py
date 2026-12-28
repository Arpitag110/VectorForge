"""Shared strict JSON and atomic publication for single-owner catalog files."""

import json
import os
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..core.exceptions import CommitUncertainError, CorruptStorageError, StorageError


def _check(path: Path, *, directory: bool = False) -> None:
    if path.is_symlink() or path.is_junction():
        raise CorruptStorageError("Catalog paths cannot be symbolic links or junctions.")
    if not (path.is_dir() if directory else path.is_file()):
        raise CorruptStorageError(f"Missing or invalid path: {path.name}.")


def _unique(pairs: list[tuple[str, object]]) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise CorruptStorageError("Duplicate JSON key.")
    return obj


def _nonfinite(token: str) -> None:
    raise CorruptStorageError("Invalid JSON numeric constant.")


def decode_object(raw: bytes, label: str) -> dict:
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=_nonfinite)
    except (ValueError, RecursionError) as exc:
        raise CorruptStorageError(f"Malformed {label}.") from exc
    if not isinstance(obj, dict):
        raise CorruptStorageError(f"Expected a JSON object in {label}.")
    return obj


def _sync_parent(parent: Path) -> None:
    """Windows has no portable directory fsync via the Python standard library."""
    if os.name == "nt":
        return
    fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(path: Path, document: dict, sync_parent: Callable[[Path], None]) -> None:
    """Replace one JSON file. Caller serializes writers and handles uncertain outcomes."""
    try:
        temp = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                  prefix=f".{path.stem}-", suffix=".tmp", delete=False)
    except OSError as exc:
        raise StorageError("Cannot create temporary JSON file.") from exc
    pending = Path(temp.name)
    try:
        with temp:
            json.dump(document, temp, ensure_ascii=False, allow_nan=False, sort_keys=True)
            temp.flush()
            os.fsync(temp.fileno())
        try:
            os.replace(pending, path)
        except OSError as exc:
            # A failed rename normally leaves its source intact. If we cannot
            # prove that, a retry could overwrite an already published state.
            try:
                pending.stat()
            except OSError:
                raise CommitUncertainError("Replacement outcome unknown. Reload before retry.") from exc
            raise
    except OSError as exc:
        raise StorageError("JSON publication failed before replacement.") from exc
    finally:
        with suppress(OSError):
            pending.unlink()
    try:
        sync_parent(path.parent)
    except OSError as exc:
        raise CommitUncertainError("File replaced but directory sync failed. Reload before retry.") from exc
