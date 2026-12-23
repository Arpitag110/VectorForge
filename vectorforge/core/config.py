"""Immutable engine settings and explicit UTF-8 configuration loading."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Never

from .exceptions import StorageError, ValidationError

__all__ = ["EngineConfig", "load_config", "validate_config"]


@dataclass(frozen=True, slots=True, kw_only=True)
class EngineConfig:
    """Engine-wide limits. Construction never inspects or creates the data root."""

    data_root: Path = Path("vectorforge_data")
    block_rows: int = 4096
    max_payload_bytes: int = 1_048_576
    max_metadata_bytes: int = 1_048_576
    default_top_k: int = 10

    def __post_init__(self) -> None:
        validate_config(self)


def _path(value: object, name: str) -> Path:
    """Preserve relative paths and spaces without consulting the filesystem."""
    if not isinstance(value, (str, Path)):
        raise ValidationError(f"{name} must be a string or pathlib.Path.")
    text = str(value)
    if not text.strip() or "\x00" in text:
        raise ValidationError(f"{name} must be a nonempty path without NUL characters.")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationError(f"{name} must contain valid Unicode.") from exc
    return Path(value)


def validate_config(config: EngineConfig) -> None:
    """Raise ValidationError for invalid canonical settings, without doing I/O."""
    if not isinstance(config, EngineConfig):
        raise ValidationError("Expected an EngineConfig instance.")
    if not isinstance(config.data_root, Path):
        raise ValidationError("data_root must be a pathlib.Path.")
    _path(config.data_root, "data_root")
    for name in ("block_rows", "max_payload_bytes", "max_metadata_bytes", "default_top_k"):
        value = getattr(config, name)
        if type(value) is not int or value <= 0:
            raise ValidationError(f"{name} must be a positive integer.")


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError(f"Duplicate configuration setting {key!r}.")
        result[key] = value
    return result


def _reject_constant(value: str) -> Never:
    raise ValidationError(f"Invalid JSON numeric constant {value}.")


def _read_json_config(path: Path) -> dict[str, object]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("Configuration file must contain valid UTF-8 text.") from exc
    except OSError as exc:
        raise StorageError("Unable to read the configuration file.") from exc

    try:
        settings = json.loads(
            text, object_pairs_hook=_unique_keys, parse_constant=_reject_constant
        )
    except json.JSONDecodeError as exc:
        raise ValidationError(
            f"Invalid configuration JSON at line {exc.lineno}, column {exc.colno}."
        ) from exc
    except (ValueError, RecursionError) as exc:
        # The decoder can exceed Python's integer or nesting limits.
        raise ValidationError("Configuration JSON exceeds decoder limits.") from exc
    if not isinstance(settings, dict):
        raise ValidationError("Configuration must be a JSON object.")
    return settings


def _apply_settings(base: EngineConfig, settings: Mapping[str, object]) -> EngineConfig:
    allowed = {item.name for item in fields(EngineConfig)}
    changes = dict(settings)
    for key in changes:
        if not isinstance(key, str):
            raise ValidationError("Configuration setting names must be strings.")
        if key not in allowed:
            raise ValidationError(f"Unknown configuration setting {key!r}.")
    if "data_root" in changes:
        changes["data_root"] = _path(changes["data_root"], "data_root")
    # Each layer must be valid even when a later override replaces a bad value.
    return replace(base, **changes)


def load_config(
    config_path: str | Path | None = None,
    *,
    overrides: Mapping[str, object] | EngineConfig | None = None,
) -> EngineConfig:
    """Apply defaults, an optional JSON file, then explicit settings.

    A mapping overrides only supplied keys. An EngineConfig replaces all five
    settings. Invalid settings raise ValidationError and read failures raise
    StorageError. Relative data roots remain relative to the working directory.
    """
    config = EngineConfig()
    if config_path is not None:
        path = _path(config_path, "config_path")
        config = _apply_settings(config, _read_json_config(path))
    if overrides is None:
        return config
    if isinstance(overrides, EngineConfig):
        validate_config(overrides)
        return overrides
    if not isinstance(overrides, Mapping):
        raise ValidationError("Overrides must be a mapping or EngineConfig.")
    return _apply_settings(config, overrides)
