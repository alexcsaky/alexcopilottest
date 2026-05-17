from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Raised when the config file is missing, malformed, or fails validation."""


@dataclass(frozen=True)
class Config:
    provider: str
    model: str
    api_key: str
    telegram_bot_token: str
    telegram_chat_id: int
    interval_seconds: int
    repeat_after_seconds: int
    resolve_after_absent_cycles: int
    capture_downscale_max_px: int
    jpeg_quality: int


REQUIRED_STRING_FIELDS = ("provider", "model", "api_key", "telegram_bot_token")
REQUIRED_INT_FIELDS = (
    "telegram_chat_id",
    "interval_seconds",
    "repeat_after_seconds",
    "resolve_after_absent_cycles",
    "capture_downscale_max_px",
    "jpeg_quality",
)
MIN_INTERVAL_SECONDS = 30


def load_config(path: Path) -> Config:
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")

    try:
        raw: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in {path}: {e}") from e

    if not isinstance(raw, dict):
        raise ConfigError(f"Config must be a YAML mapping, got {type(raw).__name__}")

    for field in REQUIRED_STRING_FIELDS:
        if field not in raw or not isinstance(raw[field], str) or not raw[field].strip():
            raise ConfigError(f"Missing or empty required string field: {field}")

    for field in REQUIRED_INT_FIELDS:
        if field not in raw or not isinstance(raw[field], int):
            raise ConfigError(f"Missing or non-integer required field: {field}")

    if raw["interval_seconds"] < MIN_INTERVAL_SECONDS:
        raise ConfigError(
            f"interval_seconds too low ({raw['interval_seconds']}); "
            f"minimum is {MIN_INTERVAL_SECONDS} to avoid rate limits"
        )

    return Config(
        provider=raw["provider"],
        model=raw["model"],
        api_key=raw["api_key"],
        telegram_bot_token=raw["telegram_bot_token"],
        telegram_chat_id=raw["telegram_chat_id"],
        interval_seconds=raw["interval_seconds"],
        repeat_after_seconds=raw["repeat_after_seconds"],
        resolve_after_absent_cycles=raw["resolve_after_absent_cycles"],
        capture_downscale_max_px=raw["capture_downscale_max_px"],
        jpeg_quality=raw["jpeg_quality"],
    )
