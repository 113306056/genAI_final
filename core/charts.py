"""matplotlib 折線 / 長條 / 散佈圖，套用 Pantone 284C 色系。

draw() 畫在任意 Axes 上：整頁渲染（render/mpl_page.py）與網頁預覽共用同一份畫法。
"""
from __future__ import annotations

import io

import numpy as np
import pandas as pd

from . import theme
from .facts import ChartData, fmt_x


def fmt_num(v: float) -> str:
    """圖上與文案共用的數字寫法：≥100 取整數加千分位，其餘最多 1 位小數。"""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    if abs(v) >= 100:
        return f"{round(v):,}"
    if float(v).is_integer():
        return f"{int(v)}"
    return f"{v:.1f}"


def _colors(n: int, single: str) -> list[str]:
    if n == 1:
        return [single]
    return theme.SERIES[:n]


def style_axes(ax, scale: float = 1.0) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(theme.SLATE)
    ax.tick_params(colors=theme.NAVY, labelsize=13 * scale)
    ax.yaxis.grid(True, color=theme.SLATE, alpha=0.5, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_facecolor("none")


def draw(ax, cd: ChartData, which: str = "main", scale: float = 1.0) -> None:
    theme.setup_fonts()
    spec, t = cd.spec, cd.table
    single = theme.PRIMARY if which == "main" else theme.CORAL
    style_axes(ax, scale)
    groups = sorted(t["group"].unique(), key=lambda g: (g == theme.OTHER_LABEL, g)) if cd.has_group else [None]
    colors = _colors(len(groups), single)
    if cd.has_group and theme.OTHER_LABEL in groups:
        colors[groups.index(theme.OTHER_LABEL)] = theme.SLATE

    if spec.type == "line":
        for g, c in zip(groups, colors):
            sub = t if g is None else t[t["group"] == g]
            ax.plot(sub["x"], sub["y"], color=c, linewidth=3 * scale, marker="o", markersize=6 * scale, label=g)
    elif spec.type == "bar":
        cats = list(pd.unique(t["x"]))
        pos = np.arange(len(cats))
        width = 0.8 / len(groups)
        for i, (g, c) in enumerate(zip(groups, colors)):
            sub = t if g is None else t[t["group"] == g]
            vals = [sub.loc[sub["x"] == cat, "y"].iloc[0] if (sub["x"] == cat).any() else np.nan for cat in cats]
            offs = pos - 0.4 + width * (i + 0.5)
            bars = ax.bar(offs, vals, width=width * 0.9, color=c, label=g)
            if len(groups) * len(cats) <= 15:
                for b, v in zip(bars, vals):
                    if not np.isnan(v):
                        ax.annotate(fmt_num(v), (b.get_x() + b.get_width() / 2, b.get_height()),
                                    ha="center", va="bottom", fontsize=12 * scale, color=theme.NAVY,
                                    xytext=(0, 3), textcoords="offset points")
        labels = [fmt_x(c) for c in cats]
        ax.set_xticks(pos)
        if len(cats) <= 6:
            # 類別少：長標籤換行，不旋轉（避免被裁掉）
            labels = [l.replace(" ", "\n", 1) if len(l) > 9 and " " in l else l for l in labels]
            ax.set_xticklabels(labels)
        else:
            ax.set_xticklabels(labels, rotation=30, ha="right", rotation_mode="anchor")
    else:  # scatter
        pts = t
        if len(pts) > 3000:
            pts = pts.sample(3000, random_state=0)
        for g, c in zip(groups, colors):
            sub = pts if g is None else pts[pts["group"] == g]
            ax.scatter(sub["x"], sub["y"], color=c, alpha=0.55, s=18 * scale, edgecolors="none", label=g)

    ax.set_xlabel(spec.x_label or spec.x, color=theme.NAVY, fontsize=14 * scale, labelpad=8 * scale)
    ax.set_ylabel(spec.y_label or spec.y, color=theme.NAVY, fontsize=14 * scale)
    ax.yaxis.set_major_formatter(lambda v, _: fmt_num(v))
    if cd.has_group:
        leg = ax.legend(frameon=False, fontsize=12 * scale, loc="best")
        for txt in leg.get_texts():
            txt.set_color(theme.NAVY)


def chart_png(cd: ChartData, which: str = "main", width_in: float = 9.36, height_in: float = 6.0,
              transparent: bool = True, title: bool = False) -> bytes:
    """單張圖表 PNG（網頁預覽、ZIP 內 charts/ 原始圖）。"""
    theme.setup_fonts()
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(width_in, height_in), dpi=theme.DPI)
    draw(ax, cd, which)
    if title and cd.spec.title:
        ax.set_title(cd.spec.title, color=theme.NAVY, fontsize=18, fontweight="bold", loc="left")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=transparent)
    plt.close(fig)
    return buf.getvalue()
