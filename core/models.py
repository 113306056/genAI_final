"""資料模型：設定檔（pydantic）與流程中間產物（dataclass）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Agg = Literal["mean", "median", "min", "max", "count", "sum"]
ChartAgg = Literal["mean", "median", "min", "max", "count", "sum", "none"]
ChartType = Literal["line", "bar", "scatter"]
FilterOp = Literal["==", "!=", ">", "<", ">=", "<=", "in"]

AGG_LABELS = {
    "mean": "平均",
    "median": "中位數",
    "min": "最小值",
    "max": "最大值",
    "count": "筆數",
    "sum": "總和",
    "none": "不彙總",
}
CHART_LABELS = {"line": "折線", "bar": "長條", "scatter": "散佈"}


# ------------------------------------------------------------------ 設定檔
class FilterSpec(BaseModel):
    column: str
    op: FilterOp = "=="
    value: Any = None


class DataSpec(BaseModel):
    file: str = "data.csv"
    encoding: Literal["auto", "utf-8", "big5"] = "auto"
    filters: list[FilterSpec] = Field(default_factory=list)


class KeyNumber(BaseModel):
    column: Optional[str] = None
    agg: Agg = "median"
    label: str = ""
    unit: str = ""


class ChartSpec(BaseModel):
    type: ChartType = "line"
    x: Optional[str] = None
    y: Optional[str] = None
    group: Optional[str] = None
    agg: ChartAgg = "median"
    title: str = ""
    x_label: str = ""
    y_label: str = ""
    unit: str = ""  # 選填：數值單位，用在文案與長條標籤
    source: str = ""


class Charts(BaseModel):
    main: ChartSpec = Field(default_factory=ChartSpec)
    compare: ChartSpec = Field(default_factory=lambda: ChartSpec(type="bar"))


class SourceItem(BaseModel):
    name: str
    url: str = ""


class CopySettings(BaseModel):
    engine: Literal["auto", "groq", "gemini", "template"] = "auto"
    tone: str = "輕鬆、口語、不誇大"
    seed: int = 42


class ProjectConfig(BaseModel):
    """設定檔是唯一真相：任何一篇都能用 YAML + CSV 完整重現。"""

    model_config = ConfigDict(populate_by_name=True)

    version: int = 1
    topic: str = ""
    hook: str = ""
    scope: str = ""
    author: str = "數據看生活"
    data: DataSpec = Field(default_factory=DataSpec)
    key_number: KeyNumber = Field(default_factory=KeyNumber)
    charts: Charts = Field(default_factory=Charts)
    takeaway: list[str] = Field(default_factory=list)
    sources: list[SourceItem] = Field(default_factory=list)
    method: str = ""
    copy_settings: CopySettings = Field(default_factory=CopySettings, alias="copy")

    def chart(self, which: str) -> ChartSpec:
        return getattr(self.charts, which)


# ------------------------------------------------------------------ 中間產物
@dataclass
class Fact:
    """一個可以被文案引用的數字。value 為原始值；source 說明它從哪裡來。"""

    key: str
    value: float
    source: str
    is_pct: bool = False


@dataclass
class ChartFacts:
    """單張圖的摘要，給範本文案與 Gemini prompt 使用。"""

    which: str
    type: str
    summary: dict[str, Any] = field(default_factory=dict)


@dataclass
class DataFacts:
    facts: list[Fact] = field(default_factory=list)
    key_value: Optional[float] = None
    n_rows: int = 0
    n_rows_raw: int = 0
    date_range: Optional[tuple[int, int]] = None  # 年份範圍
    charts: dict[str, ChartFacts] = field(default_factory=dict)

    def add(self, key: str, value: float, source: str, is_pct: bool = False) -> None:
        try:
            v = float(value)
        except (TypeError, ValueError):
            return
        if v != v:  # NaN
            return
        self.facts.append(Fact(key, v, source, is_pct))

    def for_prompt(self) -> list[dict[str, Any]]:
        return [
            {"key": f.key, "value": round(f.value, 4), "is_percent": f.is_pct, "source": f.source}
            for f in self.facts
        ]


# 每頁對應的文案欄位（第 2 頁的大數字由 key_number 計算，不給 LLM 改）
PAGE_FIELDS: dict[int, list[str]] = {
    1: ["cover_title", "cover_sub"],
    2: ["context"],
    3: ["main_insight"],
    4: ["compare_insight"],
    5: ["takeaways"],
    6: ["method"],
}
FIELD_PAGE = {f: p for p, fs in PAGE_FIELDS.items() for f in fs}
FIELD_PAGE["caption"] = 0  # 0 = IG caption（不是輪播頁）
COPY_FIELDS = [f for fs in PAGE_FIELDS.values() for f in fs] + ["caption"]


@dataclass
class CopyDraft:
    cover_title: str = ""
    cover_sub: str = ""
    context: str = ""
    main_insight: str = ""
    compare_insight: str = ""
    takeaways: list[str] = field(default_factory=list)
    method: str = ""
    caption: str = ""
    engine: str = "template"
    note: str = ""  # 例如「Gemini 失敗，已改用範本：逾時」

    def get_text(self, name: str) -> str:
        v = getattr(self, name)
        return "\n".join(v) if isinstance(v, list) else v

    def to_dict(self) -> dict[str, Any]:
        return {f: getattr(self, f) for f in COPY_FIELDS}


@dataclass
class AuditItem:
    page: int
    field: str
    raw: str
    value: float
    snippet: str
    status: Literal["ok", "whitelist", "missing"]
    match: str = ""
    start: int = 0
    end: int = 0


@dataclass
class AuditReport:
    items: list[AuditItem] = field(default_factory=list)
    comments: dict[int, str] = field(default_factory=dict)

    def count(self, status: str) -> int:
        return sum(1 for i in self.items if i.status == status)

    @property
    def missing(self) -> int:
        return self.count("missing")
