"""LLM 文案引擎共用邏輯：一篇呼叫 1 次、單頁重新生成另外 1 次；逾時與重試；錯誤分類。

子類別只需實作 _request(prompt, schema) -> dict。
"""
from __future__ import annotations

import re
import time
from dataclasses import replace
from typing import Optional

from pydantic import BaseModel

from .. import theme
from ..models import CopyDraft, DataFacts, ProjectConfig
from .base import CopywriterError, build_caption
from .prompt import CopySchema, build_prompt, single_schema
from .template import load_templates


def retry_after(err: Exception):
    """額度訊息常附「try again in 3.3s」；短時間內可以等一下再重試。"""
    m = re.search(r"try again in (\d+(?:\.\d+)?)s", str(err))
    return float(m.group(1)) + 0.5 if m else None


def classify_error(err: Exception) -> str:
    msg = str(err)
    low = msg.lower()
    if "api key" in low or "api_key" in low or "401" in msg or "403" in msg or "invalid_api_key" in low:
        return "API Key 無效"
    if "429" in msg or "quota" in low or "rate limit" in low or "resource_exhausted" in low:
        return "超過免費額度"
    if "timeout" in low or "timed out" in low or "deadline" in low:
        return "逾時"
    return msg[:120] or err.__class__.__name__


class LLMCopywriter:
    name = "llm"
    default_model = ""

    def __init__(self, api_key: Optional[str], model: Optional[str] = None, client=None):
        if not api_key and client is None:
            raise CopywriterError("沒有 API Key")
        self.model = model or self.default_model
        self._api_key = api_key
        self._client = client

    # 子類別實作
    def _request(self, prompt: str, schema: type[BaseModel]) -> dict:  # pragma: no cover
        raise NotImplementedError

    def _call(self, prompt: str, schema: type[BaseModel]) -> dict:
        last: Exception | None = None
        for _ in range(1 + theme.LLM_RETRIES):
            try:
                data = self._request(prompt, schema)
                schema.model_validate(data)
                return data
            except CopywriterError:
                raise
            except Exception as e:  # 逾時、額度、金鑰錯誤、JSON 格式不符
                last = e
                wait = retry_after(e)
                if wait is not None and wait <= theme.LLM_MAX_WAIT_SEC:
                    time.sleep(wait)
        raise CopywriterError(classify_error(last))

    def generate(self, facts: DataFacts, cfg: ProjectConfig) -> CopyDraft:
        parsed = CopySchema.model_validate(self._call(build_prompt(facts, cfg), CopySchema))
        d = CopyDraft(engine=self.name, cover_title=cfg.hook, **parsed.model_dump())
        if [t for t in cfg.takeaway if t.strip()]:
            d.takeaways = [t for t in cfg.takeaway if t.strip()]
        if cfg.method.strip():
            d.method = cfg.method.strip()
        d.takeaways = [t for t in d.takeaways if t.strip()][:3]
        d.caption = build_caption(d, cfg, load_templates()["hashtags"])
        return d

    def regenerate_field(self, field: str, draft: CopyDraft, facts: DataFacts, cfg: ProjectConfig,
                         attempt: int = 1) -> CopyDraft:
        new = replace(draft)
        if field == "cover_title":
            new.cover_title = cfg.hook
            return new
        if field == "caption":
            new.caption = build_caption(draft, cfg, load_templates()["hashtags"])
            return new
        data = self._call(build_prompt(facts, cfg, only_field=field, current=draft), single_schema(field))
        setattr(new, field, data[field][:3] if field == "takeaways" else data[field])
        return new
