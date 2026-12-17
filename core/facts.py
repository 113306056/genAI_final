"""從資料算出可以被文案引用的數字（DataFacts），以及畫圖用的彙總表。

charts.py 與 facts.py 共用 prepare_chart_data()，確保「圖上畫的值」就是「文案能引用的值」。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from . import theme
from .data_loader import column_kind
from .models import AGG_LABELS, ChartFacts, ChartSpec, DataFacts, ProjectConfig

CHART_NAMES = {"main": "主圖", "compare": "對照圖"}


@dataclass
class ChartData:
    table: pd.DataFrame  # 欄位：x, y,（group）
    spec: ChartSpec
    has_group: bool = False
    notes: list[str] = field(default_factory=list)
    truncated: bool = False


def aggregate(series: pd.Series, agg: str) -> float:
    if agg == "count":
        return float(series.size)
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        return float("nan")
    return float(getattr(s, agg)())


def _agg_frame(d: pd.DataFrame, by: list[str], agg: str) -> pd.DataFrame:
    g = d.groupby(by, sort=False, observed=True)["y"]
    out = g.size() if agg == "count" else g.agg(agg)
    return out.reset_index(name="y")


def prepare_chart_data(df: pd.DataFrame, spec: ChartSpec) -> ChartData:
    cols = {"x": spec.x, "y": spec.y}
    if spec.group:
        cols["group"] = spec.group
    d = pd.DataFrame({k: df[v] for k, v in cols.items()})
    notes: list[str] = []
    if spec.agg != "count":
        before = len(d)
        d = d.dropna(subset=["y"])
        if before and len(d) < before:
            notes.append(f"{spec.y} 有 {1 - len(d) / before:.0%} 空值，已排除")
    d = d.dropna(subset=["x"])
    has_group = "group" in d.columns
    if has_group:
        d["group"] = d["group"].astype(str)
        order = d["group"].value_counts().index.tolist()
        if len(order) > theme.MAX_SERIES:
            keep = set(order[: theme.MAX_SERIES - 1])
            d.loc[~d["group"].isin(keep), "group"] = theme.OTHER_LABEL
            notes.append(f"分組超過 {theme.MAX_SERIES} 個，其餘併為「{theme.OTHER_LABEL}」")

    truncated = False
    x_is_text = column_kind(df[spec.x]) == "text"
    if x_is_text:
        d["x"] = d["x"].astype(str)

    if spec.type == "scatter" and spec.agg == "none":
        table = d.reset_index(drop=True)
    else:
        agg = "median" if spec.agg == "none" else spec.agg
        by = ["x", "group"] if has_group else ["x"]
        table = _agg_frame(d, by, agg)

    if spec.type == "bar":
        # 類別過多：依彙總值取前 10 名
        x_order = (
            _agg_frame(d, ["x"], "median" if spec.agg == "none" else spec.agg)
            .sort_values("y", ascending=False)["x"]
            .tolist()
        )
        if len(x_order) > theme.BAR_MAX_CATEGORIES:
            x_order = x_order[: theme.BAR_TOP_N]
            truncated = True
            notes.append(f"類別太多，已自動取前 {theme.BAR_TOP_N} 名")
        table = table[table["x"].isin(x_order)].copy()
        if not x_is_text:
            x_order = sorted(x_order)
        table["x"] = pd.Categorical(table["x"], categories=x_order, ordered=True)
        table = table.sort_values(["x"] + (["group"] if has_group else [])).reset_index(drop=True)
        table["x"] = table["x"].astype(type(x_order[0]) if x_order else object)
    elif spec.type == "line":
        table = table.sort_values(["x"] + (["group"] if has_group else [])).reset_index(drop=True)

    return ChartData(table=table, spec=spec, has_group=has_group, notes=notes, truncated=truncated)


# ------------------------------------------------------------------ 摘要
def fmt_x(v) -> str:
    if isinstance(v, (float, np.floating)) and float(v).is_integer():
        return str(int(v))
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    return str(v)


def _add_x_values(facts: DataFacts, cd: ChartData, name: str) -> None:
    for xv in pd.unique(cd.table["x"]):
        if isinstance(xv, (int, float, np.integer, np.floating)):
            facts.add(f"{name}.x", float(xv), f"{name} X 軸值 {fmt_x(xv)}")


def _series_summary(facts: DataFacts, t: pd.DataFrame, name: str, label: str) -> dict:
    """單一系列：首尾、最大最小、變化量、變化率。"""
    t = t.dropna(subset=["y"])
    if t.empty:
        return {}
    first, last = t.iloc[0], t.iloc[-1]
    imax, imin = t["y"].idxmax(), t["y"].idxmin()
    s = {
        "x_start": fmt_x(first["x"]),
        "x_end": fmt_x(last["x"]),
        "y_start": float(first["y"]),
        "y_end": float(last["y"]),
        "x_max": fmt_x(t.loc[imax, "x"]),
        "y_max": float(t.loc[imax, "y"]),
        "x_min": fmt_x(t.loc[imin, "x"]),
        "y_min": float(t.loc[imin, "y"]),
        "change": float(last["y"] - first["y"]),
    }
    p = f"{name}{label}"
    facts.add(f"{p}.max", s["y_max"], f"{p} 最大值（x={s['x_max']}）")
    facts.add(f"{p}.min", s["y_min"], f"{p} 最小值（x={s['x_min']}）")
    facts.add(f"{p}.change", s["change"], f"{p} 首尾變化量")
    if first["y"]:
        s["pct_change"] = s["change"] / abs(first["y"]) * 100
        facts.add(f"{p}.pct_change", s["pct_change"], f"{p} 首尾變化率", is_pct=True)
    if s["y_max"]:
        s["max_min_pct"] = (s["y_max"] - s["y_min"]) / s["y_max"] * 100
        facts.add(f"{p}.max_min_pct", s["max_min_pct"], f"{p} 最低點比最高點低的比例", is_pct=True)
    if s["y_min"]:
        s["max_min_ratio"] = s["y_max"] / s["y_min"]
        facts.add(f"{p}.max_min_ratio", s["max_min_ratio"], f"{p} 最高 / 最低倍數")
    return s


def _bar_summary(facts: DataFacts, t: pd.DataFrame, name: str, label: str = "") -> dict:
    t = t.dropna(subset=["y"]).sort_values("y", ascending=False)
    if t.empty:
        return {}
    top, bottom = t.iloc[0], t.iloc[-1]
    s = {
        "top_cat": fmt_x(top["x"]),
        "top_val": float(top["y"]),
        "bottom_cat": fmt_x(bottom["x"]),
        "bottom_val": float(bottom["y"]),
        "n_cats": int(len(t)),
    }
    p = f"{name}{label}"
    diff = s["top_val"] - s["bottom_val"]
    s["diff"] = diff
    facts.add(f"{p}.diff", diff, f"{p} 最高與最低類別差距")
    if s["bottom_val"]:
        s["ratio"] = s["top_val"] / s["bottom_val"]
        s["pct_more"] = diff / abs(s["bottom_val"]) * 100
        facts.add(f"{p}.ratio", s["ratio"], f"{p} {s['top_cat']} / {s['bottom_cat']} 倍數")
        facts.add(f"{p}.pct_more", s["pct_more"], f"{p} {s['top_cat']} 比 {s['bottom_cat']} 高的比例", is_pct=True)
    if s["top_val"]:
        s["pct_less"] = diff / abs(s["top_val"]) * 100
        facts.add(f"{p}.pct_less", s["pct_less"], f"{p} {s['bottom_cat']} 比 {s['top_cat']} 低的比例", is_pct=True)
    return s


def chart_facts(df: pd.DataFrame, cd: ChartData, which: str, facts: DataFacts) -> ChartFacts:
    spec, t = cd.spec, cd.table
    name = CHART_NAMES[which]
    agg_label = AGG_LABELS[spec.agg]
    summary: dict = {"title": spec.title, "n_points": int(len(t)), "agg": agg_label}

    if spec.type == "scatter":
        raw = pd.DataFrame({"x": df[spec.x], "y": df[spec.y]}).apply(pd.to_numeric, errors="coerce").dropna()
        n = int(len(raw))
        r = float(raw["x"].corr(raw["y"])) if n >= 3 else float("nan")
        summary.update({"r": r, "n": n})
        facts.add(f"{name}.r", r, f"{name} 相關係數 r（{spec.x} × {spec.y}）")
        facts.add(f"{name}.n", n, f"{name} 樣本數")
        if cd.has_group:
            for g, sub in df.groupby(spec.group):
                facts.add(f"{name}.{g}.n", len(sub), f"{name} 分組 {g} 樣本數")
        return ChartFacts(which, spec.type, summary)

    # 每個點 / 每根長條的值
    for _, row in t.iterrows():
        gtxt = f"／{row['group']}" if cd.has_group else ""
        facts.add(f"{name}.point", row["y"], f"{name} {spec.y} {agg_label}（x={fmt_x(row['x'])}{gtxt}）")
    _add_x_values(facts, cd, name)

    if cd.has_group:
        # 分組層級：每組整體彙總值，用來比較組別
        agg = "median" if spec.agg == "none" else spec.agg
        groups = {}
        gcol = df[spec.group].astype(str)
        top_groups = set(t["group"].unique())
        for g in top_groups:
            mask = gcol == g if g != theme.OTHER_LABEL else ~gcol.isin(top_groups)
            v = aggregate(df.loc[mask, spec.y] if spec.agg != "count" else df.loc[mask, spec.x], agg)
            groups[g] = v
            facts.add(f"{name}.{g}", v, f"{name} 分組「{g}」整體 {spec.y} {AGG_LABELS[agg]}")
        gt = pd.DataFrame({"x": list(groups), "y": list(groups.values())})
        summary["groups"] = _bar_summary(facts, gt, name, "（分組）")
        if spec.type == "line":
            summary["per_group"] = {
                g: _series_summary(facts, t[t["group"] == g], name, f"／{g}") for g in sorted(top_groups)
            }
        else:
            # X 類別整體（不分組）比較
            xs = pd.DataFrame({"x": df[spec.x], "y": df[spec.y]})
            if column_kind(df[spec.x]) == "text":
                xs["x"] = xs["x"].astype(str)
            xs = xs[xs["x"].isin(set(t["x"]))]
            xt = _agg_frame(xs.dropna(subset=["y"]) if spec.agg != "count" else xs, ["x"], agg)
            for _, row in xt.iterrows():
                facts.add(f"{name}.x.{row['x']}", row["y"], f"{name} X 類別「{fmt_x(row['x'])}」整體 {spec.y} {AGG_LABELS[agg]}")
            summary["x_overall"] = _bar_summary(facts, xt, name, "（X 類別整體）")
            summary["per_x"] = {}
            for xv in pd.unique(t["x"]):
                summary["per_x"][fmt_x(xv)] = _bar_summary(facts, t[t["x"] == xv].rename(columns={"x": "_x", "group": "x"}), name, f"／{fmt_x(xv)}")
    elif spec.type == "line":
        summary.update(_series_summary(facts, t, name, ""))
    else:
        summary.update(_bar_summary(facts, t, name, ""))
    return ChartFacts(which, spec.type, summary)


def compute_facts(df_raw: pd.DataFrame, df: pd.DataFrame, cfg: ProjectConfig) -> tuple[DataFacts, dict[str, ChartData]]:
    facts = DataFacts(n_rows=int(len(df)), n_rows_raw=int(len(df_raw)))
    facts.add("rows", len(df), "篩選後資料筆數")
    if len(df_raw) != len(df):
        facts.add("rows_raw", len(df_raw), "原始資料筆數")

    kn = cfg.key_number
    if kn.column and kn.column in df.columns:
        facts.key_value = aggregate(df[kn.column], kn.agg)
        facts.add("key_number", facts.key_value, f"key_number: {kn.column} {kn.agg}")

    # 日期範圍
    for c in df.columns:
        if column_kind(df[c]) == "date" and df[c].notna().any():
            y0, y1 = int(df[c].min().year), int(df[c].max().year)
            facts.date_range = (y0, y1)
            break

    chart_data: dict[str, ChartData] = {}
    for which in ("main", "compare"):
        spec = cfg.chart(which)
        if not (spec.x and spec.y and spec.x in df.columns and spec.y in df.columns):
            continue
        cd = prepare_chart_data(df, spec)
        chart_data[which] = cd
        facts.charts[which] = chart_facts(df, cd, which, facts)
    return facts, chart_data


def key_number_value(df: pd.DataFrame, cfg: ProjectConfig) -> Optional[float]:
    kn = cfg.key_number
    if kn.column and kn.column in df.columns:
        return aggregate(df[kn.column], kn.agg)
    return None
