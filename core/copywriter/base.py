"""文案引擎共用介面與引擎選擇邏輯（README 第 10 節）。"""
from __future__ import annotations

import re
from typing import Optional, Protocol

from .. import theme
from ..models import CopyDraft, DataFacts, ProjectConfig


class CopywriterError(RuntimeError):
    pass


class Copywriter(Protocol):
    name: str

    def generate(self, facts: DataFacts, cfg: ProjectConfig) -> CopyDraft: ...

    def regenerate_field(self, field: str, draft: CopyDraft, facts: DataFacts, cfg: ProjectConfig,
                         attempt: int = 1) -> CopyDraft: ...


def choose_engine(engine: str, api_key: Optional[str]) -> tuple[str, str]:
    """回傳 (引擎名稱, 原因)。"""
    if engine == "template":
        return "template", "使用者選擇範本模式"
    if api_key:
        return "gemini", "有 Gemini API Key"
    if engine == "gemini":
        return "template", "選了 Gemini 但沒有 API Key，改用範本"
    return "template", "沒有 API Key，使用範本（免費）"


def generate(facts: DataFacts, cfg: ProjectConfig, api_key: Optional[str] = None,
             engine: Optional[str] = None, model: Optional[str] = None) -> CopyDraft:
    """依設定選引擎產生文案；Gemini 失敗時自動改用範本並記錄原因。"""
    from .template import TemplateCopywriter

    name, reason = choose_engine(engine or cfg.copy_settings.engine, api_key)
    if name == "gemini":
        from .gemini import GeminiCopywriter

        try:
            draft = GeminiCopywriter(api_key, model=model).generate(facts, cfg)
            draft.note = reason
            return draft
        except CopywriterError as e:
            draft = TemplateCopywriter().generate(facts, cfg)
            draft.note = f"Gemini 失敗，已改用範本：{e}"
            return draft
    draft = TemplateCopywriter().generate(facts, cfg)
    draft.note = reason
    return draft


def regenerate_field(field: str, draft: CopyDraft, facts: DataFacts, cfg: ProjectConfig,
                     api_key: Optional[str] = None, engine: Optional[str] = None,
                     attempt: int = 1, model: Optional[str] = None) -> tuple[CopyDraft, str]:
    from .template import TemplateCopywriter

    name, _ = choose_engine(engine or cfg.copy_settings.engine, api_key)
    if name == "gemini":
        from .gemini import GeminiCopywriter

        try:
            return GeminiCopywriter(api_key, model=model).regenerate_field(field, draft, facts, cfg, attempt), "gemini"
        except CopywriterError as e:
            return TemplateCopywriter().regenerate_field(field, draft, facts, cfg, attempt), f"Gemini 失敗，已改用範本：{e}"
    return TemplateCopywriter().regenerate_field(field, draft, facts, cfg, attempt), "template"


def clean_label(label: str) -> str:
    """「價格（元）」→「價格」，放進句子比較自然。"""
    return re.sub(r"\s*[（(][^）)]*[）)]\s*", "", label or "").strip()


def build_caption(draft: CopyDraft, cfg: ProjectConfig, hashtags: list[str]) -> str:
    """IG caption：一句鉤子 → 3 個重點 → 資料範圍 → 來源 → hashtag。"""
    points = [p for p in [draft.main_insight, draft.compare_insight] + list(draft.takeaways) if p][:3]
    lines = [cfg.hook, ""]
    lines += [f"✓ {p}" for p in points]
    lines += ["", f"資料範圍：{cfg.scope}"]
    src = "、".join(s.name for s in cfg.sources if s.name)
    if src:
        lines.append(f"資料來源：{src}")
    lines.append("（文案由 AI／範本協助生成，經人工審稿）")
    topic_tag = "#" + re.sub(r"[\s#，,。、？?！!：:]+", "", cfg.topic) if cfg.topic else ""
    tags = list(dict.fromkeys(([topic_tag] if topic_tag != "#" else []) + hashtags))[:8]
    lines += ["", " ".join(tags)]
    text = "\n".join(lines)
    return text[: theme.LIMITS["caption"]]
