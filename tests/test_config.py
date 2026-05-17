import pytest
from pathlib import Path

from src.config import load_config, ConfigError, Config


VALID_YAML = """
provider: anthropic
model: claude-opus-4-7
api_key: sk-ant-test
telegram_bot_token: 123:abc
telegram_chat_id: 42
interval_seconds: 90
repeat_after_seconds: 360
resolve_after_absent_cycles: 1
capture_downscale_max_px: 1600
jpeg_quality: 80
"""


def test_load_valid_config(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text(VALID_YAML)
    cfg = load_config(p)
    assert isinstance(cfg, Config)
    assert cfg.api_key == "sk-ant-test"
    assert cfg.telegram_chat_id == 42
    assert cfg.interval_seconds == 90


def test_missing_required_field_raises(tmp_path: Path):
    bad = VALID_YAML.replace("api_key: sk-ant-test\n", "")
    p = tmp_path / "config.yaml"
    p.write_text(bad)
    with pytest.raises(ConfigError) as exc:
        load_config(p)
    assert "api_key" in str(exc.value)


def test_interval_too_low_raises(tmp_path: Path):
    bad = VALID_YAML.replace("interval_seconds: 90", "interval_seconds: 5")
    p = tmp_path / "config.yaml"
    p.write_text(bad)
    with pytest.raises(ConfigError) as exc:
        load_config(p)
    assert "interval_seconds" in str(exc.value)


def test_invalid_yaml_raises(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text("this: is: not: valid: yaml: [")
    with pytest.raises(ConfigError):
        load_config(p)
