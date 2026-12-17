"""資料檢查（README 第 6 節驗證規則）。錯誤會擋下後續步驟，警告只提示。"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import theme
from .data_loader import DataLoadError, apply_filters, column_kind
from .facts import CHART_NAMES
from .models import ProjectConfig


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    filtered: pd.DataFrame | None = None

    @property
    def ok(self) -> bool:
        return not self.errors


def validate(df: pd.DataFrame, cfg: ProjectConfig) -> ValidationResult:
    r = ValidationResult()

    # 必填文字
    if not cfg.topic.strip():
        r.errors.append("請填寫主題，讀者需要知道這篇在談什麼")
    elif len(cfg.topic) > theme.LIMITS["topic"]:
        r.warnings.append(f"主題超過 {theme.LIMITS['topic']} 字，副標可能被縮小")
    if not cfg.hook.strip():
        r.errors.append("請填寫鉤子（封面大字），讀者第一眼要看到問題")
    elif len(cfg.hook) > theme.LIMITS["hook"]:
        r.warnings.append(f"封面字太長（{len(cfg.hook)} 字，建議 ≤ {theme.LIMITS['hook']}），可能被縮小")
    if not cfg.scope.strip():
        r.errors.append("請填寫資料範圍，讀者需要知道數字適用在哪裡")
    if not [s for s in cfg.sources if s.name.strip()]:
        r.errors.append("第 6 頁至少需要一個資料來源")

    # 篩選
    try:
        filtered = apply_filters(df, cfg.data.filters)
    except DataLoadError as e:
        r.errors.append(str(e))
        filtered = df
    r.filtered = filtered

    if len(filtered) < theme.MIN_ROWS:
        r.errors.append(f"篩選後只剩 {len(filtered)} 筆，無法畫圖（至少需要 {theme.MIN_ROWS} 筆）")

    # 關鍵數字
    kn = cfg.key_number
    if not kn.column:
        r.errors.append("請選擇第 2 頁關鍵數字的欄位")
    elif kn.column not in df.columns:
        r.errors.append(f"找不到欄位 {kn.column}，請重新選擇")
    elif kn.agg != "count" and column_kind(df[kn.column]) != "number":
        r.errors.append(f"關鍵數字需要數字欄位，{kn.column} 目前是文字")

    # 圖表
    warned_missing: set[str] = set()
    for which, cname in CHART_NAMES.items():
        spec = cfg.chart(which)
        for axis in ("x", "y"):
            col = getattr(spec, axis)
            if not col:
                r.errors.append(f"{cname}尚未選擇 {axis.upper()} 軸欄位")
            elif col not in df.columns:
                r.errors.append(f"找不到欄位 {col}，請重新選擇")
        if spec.group and spec.group not in df.columns:
            r.errors.append(f"找不到分組欄位 {spec.group}，請重新選擇")
        if spec.y in df.columns and spec.agg != "count" and column_kind(df[spec.y]) != "number":
            r.errors.append(f"Y 軸需要數字欄位，{spec.y} 目前是文字")
        if spec.type == "scatter" and spec.x in df.columns and column_kind(df[spec.x]) != "number":
            r.errors.append(f"散佈圖的 X 軸需要數字欄位，{spec.x} 目前是{'日期' if column_kind(df[spec.x]) == 'date' else '文字'}")
        if not spec.source.strip():
            r.errors.append(f"{cname}缺少來源")
        if spec.type == "bar" and spec.x in filtered.columns:
            n = filtered[spec.x].nunique(dropna=True)
            if n > theme.BAR_MAX_CATEGORIES:
                r.warnings.append(f"{cname}有 {n} 個類別，類別太多，已自動取前 {theme.BAR_TOP_N} 名")
        if spec.group and spec.group in filtered.columns:
            n = filtered[spec.group].nunique(dropna=True)
            if n > theme.MAX_SERIES:
                r.warnings.append(f"{cname}分組有 {n} 個，只保留前 {theme.MAX_SERIES - 1} 個，其餘併為「其他」")
        # 數值欄缺值
        for col in (spec.y, kn.column if which == "main" else None):
            if col and col in filtered.columns and col not in warned_missing and column_kind(filtered[col]) == "number":
                ratio = filtered[col].isna().mean() if len(filtered) else 0
                if ratio > theme.MISSING_WARN_RATIO:
                    r.warnings.append(f"{col} 有 {ratio:.0%} 空值，已排除")
                    warned_missing.add(col)
    # 去重
    r.errors = list(dict.fromkeys(r.errors))
    r.warnings = list(dict.fromkeys(r.warnings))
    return r
