"""ProjectConfig ↔ YAML。"""
from __future__ import annotations

from pathlib import Path
from typing import Union

import yaml
from pydantic import ValidationError

from .models import ProjectConfig


class ConfigError(ValueError):
    pass


def to_dict(cfg: ProjectConfig) -> dict:
    return cfg.model_dump(mode="json", by_alias=True)


def to_yaml(cfg: ProjectConfig) -> str:
    return yaml.safe_dump(to_dict(cfg), allow_unicode=True, sort_keys=False, width=1000)


def from_yaml(text: Union[str, bytes]) -> ProjectConfig:
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig")
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"YAML 格式錯誤：{e}")
    if not isinstance(data, dict):
        raise ConfigError("設定檔內容必須是鍵值格式（key: value）")
    return from_dict(data)


def from_dict(data: dict) -> ProjectConfig:
    data = dict(data)
    # sources 允許只寫字串
    if isinstance(data.get("sources"), list):
        data["sources"] = [{"name": s} if isinstance(s, str) else s for s in data["sources"]]
    if isinstance(data.get("takeaway"), str):
        data["takeaway"] = [data["takeaway"]]
    try:
        return ProjectConfig.model_validate(data)
    except ValidationError as e:
        msgs = []
        for err in e.errors():
            loc = ".".join(str(x) for x in err["loc"])
            msgs.append(f"{loc}：{err['msg']}")
        raise ConfigError("設定檔欄位有誤：\n" + "\n".join(msgs))


def load(path: Union[str, Path]) -> ProjectConfig:
    return from_yaml(Path(path).read_text(encoding="utf-8"))


def save(cfg: ProjectConfig, path: Union[str, Path]) -> None:
    Path(path).write_text(to_yaml(cfg), encoding="utf-8")
