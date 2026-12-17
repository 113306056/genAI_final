"""LLM 文案共用：輸出 schema 與 prompt（Groq、Gemini 共用同一份）。"""
from __future__ import annotations

import json
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, create_model

from .. import theme
from ..models import AGG_LABELS, CopyDraft, DataFacts, ProjectConfig
from .base import clean_label


class CopySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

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


def single_schema(field: str) -> type[BaseModel]:
    """單一欄位重新生成用的 schema。"""
    typ = list[str] if field == "takeaways" else str
    return create_model("Single", __config__=ConfigDict(extra="forbid"), **{field: (typ, ...)})


def _chart_desc(cfg: ProjectConfig, which: str) -> dict:
    s = cfg.chart(which)
    return {
        "圖表類型": s.type, "標題": s.title, "X 軸": clean_label(s.x_label) or s.x,
        "Y 軸": clean_label(s.y_label) or s.y, "分組": s.group, "彙總": AGG_LABELS[s.agg], "單位": s.unit,
    }


def compact_facts(facts: DataFacts) -> list[str]:
    """精簡版數字清單（省 token，免費額度的每分鐘 token 上限較低）。

    每行「來源 = 值」，百分比加 %；X 軸刻度值不列（文案很少需要，稽核仍會比對）。
    """
    out = []
    for f in facts.facts:
        if f.key.endswith(".x"):
            continue
        v = round(f.value, 2) if abs(f.value) < 100 else round(f.value)
        out.append(f"{f.source} = {v:,}{'%' if f.is_pct else ''}")
    return out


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
        "可用數字清單": compact_facts(facts),
    }
    rules = [
        "你是資料分析社團的 IG 輪播文案編輯，用繁體中文（台灣用語）。",
        "只能使用「可用數字清單」裡的數字（可四捨五入到整數或 1 位小數、加千分位）。",
        "嚴禁自行推算任何新數字（不要自己算百分比、差距、倍數）；清單裡沒有的數字一律不要寫。",
        "百分比請直接用清單中帶 % 的值。",
        "不誇大，不寫「一定」「保證」「穩賺」「必漲」等字眼。",
        "嚴格遵守每個欄位的字數上限。",
        "如果「使用者寫的結論」不是空的，takeaways 直接沿用；「使用者寫的方法」不是空的，method 直接沿用。",
        "只輸出 JSON。",
    ]
    if only_field:
        rules.append(f"這次只重寫一個欄位：{only_field}（{FIELD_RULES[only_field]}），寫法要和目前版本不同。")
        if current is not None:
            payload["目前版本"] = current.get_text(only_field)
    else:
        rules.append("欄位：" + "；".join(f"{k}：{v}" for k, v in FIELD_RULES.items()))
    return "\n".join(rules) + "\n\n資料：\n" + json.dumps(payload, ensure_ascii=False, default=str, separators=(",", ":"))
