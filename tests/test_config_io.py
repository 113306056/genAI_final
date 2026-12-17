from pathlib import Path

import pytest

from core import config_io

ROOT = Path(__file__).resolve().parent.parent


def test_roundtrip(small_cfg):
    again = config_io.from_yaml(config_io.to_yaml(small_cfg))
    assert again == small_cfg
    assert config_io.to_yaml(again) == config_io.to_yaml(small_cfg)


@pytest.mark.parametrize("path", ["examples/airbnb_nyc/config.yaml", "examples/airbnb_nyc/config_revenue.yaml"])
def test_examples_roundtrip(path):
    cfg = config_io.load(ROOT / path)
    assert config_io.from_yaml(config_io.to_yaml(cfg)) == cfg


def test_yaml_uses_copy_key(small_cfg):
    assert "\ncopy:" in config_io.to_yaml(small_cfg)


def test_bad_yaml():
    with pytest.raises(config_io.ConfigError):
        config_io.from_yaml("charts: {main: {type: pie}}")
