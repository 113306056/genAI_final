"""文案引擎共用介面與引擎選擇邏輯（README 第 10 節）。

引擎：template（範本，免費）、groq、gemini。auto 時依序：有 Groq Key → Groq；有 Gemini Key → Gemini；都沒有 → 範本。
任何 LLM 失敗（逾時、額度、金鑰錯誤）都自動改用範本，並記錄原因。
"""
from __future__ import annotations

import re
from typing import Optional

from .. import theme
from ..models import CopyDraft, DataFacts, ProjectConfig

LLM_ENGINES = ("groq", "gemini")
ENGINE_LABELS = {"auto": "自動", "groq": "Groq", "gemini": "Gemini", "template": "範本（免費）"}


class CopywriterError(RuntimeError):
    pass


def choose_engine(engine: str, keys: Optional[dict] = None) -> tuple[str, str]:
    """回傳 (引擎名稱, 原因)。keys 例：{"groq": "...", "gemini": None}"""
    keys = keys or {}
    if engine == "template":
        return "template", "使用者選擇範本模式"
    if engine in LLM_ENGINES:
        if keys.get(engine):
            return engine, f"使用 {ENGINE_LABELS[engine]}"
        return "template", f"選了 {ENGINE_LABELS[engine]} 但沒有 API Key，改用範本"
    for name in LLM_ENGINES:
        if keys.get(name):
            return name, f"有 {ENGINE_LABELS[name]} API Key"
    return "template", "沒有 API Key，使用範本（免費）"


def _llm(name: str, key: str, model: Optional[str]):
    if name == "groq":
        from .groq import GroqCopywriter

        return GroqCopywriter(key, model=model)
    from .gemini import GeminiCopywriter

    return GeminiCopywriter(key, model=model)


def generate(facts: DataFacts, cfg: ProjectConfig, keys: Optional[dict] = None,
             engine: Optional[str] = None, models: Optional[dict] = None) -> CopyDraft:
    """依設定選引擎產生文案；LLM 失敗時自動改用範本並記錄原因。"""
    from .template import TemplateCopywriter

    keys, models = keys or {}, models or {}
    name, reason = choose_engine(engine or cfg.copy_settings.engine, keys)
    if name in LLM_ENGINES:
        try:
            draft = _llm(name, keys[name], models.get(name)).generate(facts, cfg)
            draft.note = reason
            return draft
        except CopywriterError as e:
            draft = TemplateCopywriter().generate(facts, cfg)
            draft.note = f"{ENGINE_LABELS[name]} 失敗，已改用範本：{e}"
            return draft
    draft = TemplateCopywriter().generate(facts, cfg)
    draft.note = reason
    return draft


def regenerate_field(field: str, draft: CopyDraft, facts: DataFacts, cfg: ProjectConfig,
                     keys: Optional[dict] = None, engine: Optional[str] = None,
                     attempt: int = 1, models: Optional[dict] = None) -> tuple[CopyDraft, str]:
    """回傳 (新文案, 實際使用的引擎或失敗原因)。"""
    from .template import TemplateCopywriter

    keys, models = keys or {}, models or {}
    name, _ = choose_engine(engine or cfg.copy_settings.engine, keys)
    if name in LLM_ENGINES:
        try:
            return _llm(name, keys[name], models.get(name)).regenerate_field(field, draft, facts, cfg, attempt), name
        except CopywriterError as e:
            return (TemplateCopywriter().regenerate_field(field, draft, facts, cfg, attempt),
                    f"{ENGINE_LABELS[name]} 失敗，已改用範本：{e}")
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
    return "\n".join(lines)[: theme.LIMITS["caption"]]
