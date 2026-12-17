"""Gemini 文案引擎（google-genai 官方 SDK）。

- 一篇只呼叫 1 次（6 頁 + caption 一起產生），單頁重新生成另外呼叫 1 次
- 只提供 DataFacts，明確禁止使用清單以外的數字
- 要求 JSON 輸出並用 schema 約束；逾時 20 秒、失敗重試 1 次，仍失敗由呼叫端改用範本
"""
from __future__ import annotations

import json
from typing import Optional

from pydantic import BaseModel, Field

from .. import theme
from ..models import AGG_LABELS, CopyDraft, DataFacts, ProjectConfig
from .base import CopywriterError, build_caption, clean_label
from .template import load_templates


class CopySchema(BaseModel):
    cover_sub: str = Field(description=f"封面副標，≤ {theme.LIMITS['cover_sub']} 字")
    context: str = Field(description=f"第 2 頁背景說明，≤ {theme.LIMITS['context']} 字")
    main_insight: str = Field(description=f"第 3 頁主圖重點一句話，≤ {theme.LIMITS['main_insight']} 字")
    compare_insight: str = Field(description=f"第 4 頁對照圖重點一句話，≤ {theme.LIMITS['compare_insight']} 字")
    takeaways: list[str] = Field(description=f"第 5 頁結論建議 1–3 條，每條 ≤ {theme.LIMITS['takeaway']} 字")
    method: str = Field(description=f"第 6 頁方法說明，≤ {theme.LIMITS['method']} 字")


FIELD_RULES = {
    "cover_sub": f"封面副標，≤ {theme.LIMITS['cover_sub']} 字",
    "context": f"第 2 頁背景說明，≤ {theme.LIMITS['context']} 字，要提到資料範圍",
    "main_insight": f"第 3 頁主圖的一句重點，≤ {theme.LIMITS['main_insight']} 字",
    "compare_insight": f"第 4 頁對照圖的一句重點，≤ {theme.LIMITS['compare_insight']} 字",
    "takeaways": f"第 5 頁結論建議 1–3 條，每條 ≤ {theme.LIMITS['takeaway']} 字",
    "method": f"第 6 頁方法說明，≤ {theme.LIMITS['method']} 字",
}


def _chart_desc(cfg: ProjectConfig, which: str) -> dict:
    s = cfg.chart(which)
    return {
        "圖表類型": s.type, "標題": s.title, "X 軸": clean_label(s.x_label) or s.x,
        "Y 軸": clean_label(s.y_label) or s.y, "分組": s.group, "彙總": AGG_LABELS[s.agg], "單位": s.unit,
    }


def build_prompt(facts: DataFacts, cfg: ProjectConfig, only_field: Optional[str] = None,
                 current: Optional[CopyDraft] = None) -> str:
    kn = cfg.key_number
    payload = {
        "主題": cfg.topic,
        "封面鉤子": cfg.hook,
        "資料範圍": cfg.scope,
        "語氣": cfg.copy_settings.tone,
        "關鍵數字": {"標籤": kn.label, "值": facts.key_value, "單位": kn.unit},
        "主圖": _chart_desc(cfg, "main"),
        "對照圖": _chart_desc(cfg, "compare"),
        "使用者寫的結論": [t for t in cfg.takeaway if t.strip()],
        "使用者寫的方法": cfg.method,
        "可用數字清單": facts.for_prompt(),
    }
    rules = [
        "你是資料分析社團的 IG 輪播文案編輯，用繁體中文（台灣用語）。",
        "只能使用「可用數字清單」裡的數字（可四捨五入到整數或 1 位小數、加千分位）。",
        "嚴禁自行推算任何新數字（不要自己算百分比、差距、倍數）；清單裡沒有的數字一律不要寫。",
        "百分比請直接用清單中 is_percent=true 的值。",
        "不誇大，不寫「一定」「保證」「必漲」，不給投資或消費建議以外的承諾。",
        "嚴格遵守每個欄位的字數上限。",
        "如果「使用者寫的結論」不是空的，takeaways 直接沿用；「使用者寫的方法」不是空的，method 直接沿用。",
    ]
    if only_field:
        rules.append(f"這次只重寫一個欄位：{only_field}（{FIELD_RULES[only_field]}），寫法要和目前版本不同。")
        if current is not None:
            payload["目前版本"] = current.get_text(only_field)
    return "\n".join(rules) + "\n\n資料：\n" + json.dumps(payload, ensure_ascii=False, default=str)


class GeminiCopywriter:
    name = "gemini"

    def __init__(self, api_key: str, model: Optional[str] = None, client=None):
        if not api_key and client is None:
            raise CopywriterError("沒有 API Key")
        self.model = model or theme.GEMINI_MODEL
        self._client = client
        self._api_key = api_key

    @property
    def client(self):
        if self._client is None:
            try:
                from google import genai
                from google.genai import types
            except ImportError as e:  # pragma: no cover
                raise CopywriterError(f"未安裝 google-genai：{e}")
            self._client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(timeout=theme.GEMINI_TIMEOUT_SEC * 1000),
            )
        return self._client

    def _call(self, prompt: str, schema) -> dict:
        from google.genai import types

        last_err: Exception | None = None
        for _ in range(1 + theme.GEMINI_RETRIES):
            try:
                resp = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=schema,
                        temperature=0.7,
                    ),
                )
                return json.loads(resp.text)
            except Exception as e:  # 逾時、額度、金鑰錯誤、JSON 解析失敗
                last_err = e
        msg = str(last_err)
        if "API key" in msg or "API_KEY" in msg or "401" in msg or "403" in msg:
            reason = "API Key 無效"
        elif "429" in msg or "quota" in msg.lower() or "RESOURCE_EXHAUSTED" in msg:
            reason = "超過免費額度"
        elif "timeout" in msg.lower() or "timed out" in msg.lower() or "deadline" in msg.lower():
            reason = "逾時"
        else:
            reason = msg[:120]
        raise CopywriterError(reason)

    def generate(self, facts: DataFacts, cfg: ProjectConfig) -> CopyDraft:
        data = self._call(build_prompt(facts, cfg), CopySchema)
        try:
            parsed = CopySchema.model_validate(data)
        except Exception as e:
            raise CopywriterError(f"回傳格式不符：{e}")
        d = CopyDraft(engine="gemini", cover_title=cfg.hook, **parsed.model_dump())
        if [t for t in cfg.takeaway if t.strip()]:
            d.takeaways = [t for t in cfg.takeaway if t.strip()][:3]
        if cfg.method.strip():
            d.method = cfg.method.strip()
        d.takeaways = [t for t in d.takeaways if t.strip()][:3]
        d.caption = build_caption(d, cfg, load_templates()["hashtags"])
        return d

    def regenerate_field(self, field: str, draft: CopyDraft, facts: DataFacts, cfg: ProjectConfig,
                         attempt: int = 1) -> CopyDraft:
        from dataclasses import replace

        new = replace(draft)
        if field == "cover_title":
            new.cover_title = cfg.hook
            return new
        if field == "caption":
            new.caption = build_caption(draft, cfg, load_templates()["hashtags"])
            return new
        typ = list[str] if field == "takeaways" else str
        Single = type("Single", (BaseModel,), {"__annotations__": {field: typ}})
        data = self._call(build_prompt(facts, cfg, only_field=field, current=draft), Single)
        if field not in data:
            raise CopywriterError("回傳格式不符")
        setattr(new, field, data[field])
        return new
