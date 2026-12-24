"""用 matplotlib 畫整頁輪播（1080×1350，雲端穩定，不需瀏覽器）。

介面：render_page(page_no, ctx) -> RenderResult(png, warnings)
文字過長時先縮字（最小 80%），仍放不下則截斷並回傳警告。
"""
from __future__ import annotations

import io
import unicodedata
from dataclasses import dataclass, field
from typing import Optional

from .. import theme
from ..charts import draw, fmt_num
from ..facts import ChartData
from ..models import CopyDraft, ProjectConfig

W, H, M = theme.PAGE_W, theme.PAGE_H, theme.MARGIN
PX2PT = 72 / theme.DPI
LINE_H = 1.42
PAGE_NAMES = {1: "01_cover", 2: "02_context", 3: "03_main_chart", 4: "04_compare_chart", 5: "05_takeaways", 6: "06_sources"}


@dataclass
class PageContext:
    cfg: ProjectConfig
    draft: CopyDraft
    key_value: Optional[float]
    charts: dict[str, ChartData]


@dataclass
class RenderResult:
    png: bytes
    warnings: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ 文字排版
def char_w(ch: str) -> float:
    """字寬估計（以字級 px 為 1）：全形 1.0、半形約 0.56。"""
    if unicodedata.east_asian_width(ch) in ("W", "F", "A"):  # A：×、÷ 等在中文字體裡是全形
        return 1.0
    if ch == " ":
        return 0.3
    return 0.58 if ch.isupper() or ch.isdigit() else 0.52


def text_w(s: str, px: float) -> float:
    return sum(char_w(c) for c in s) * px


def _tokens(s: str) -> list[str]:
    """中文逐字可斷；英文、數字連在一起不斷。"""
    toks, buf = [], ""
    for ch in s:
        if unicodedata.east_asian_width(ch) in ("W", "F") or ch == " ":
            if buf:
                toks.append(buf)
                buf = ""
            toks.append(ch)
        else:
            buf += ch
    if buf:
        toks.append(buf)
    return toks


NO_LINE_START = set("，。、；：？！）」』%％…")


def wrap(s: str, px: float, max_w: float) -> list[str]:
    lines: list[str] = []
    for para in (s or "").split("\n"):
        cur = ""
        for tok in _tokens(para):
            if text_w(cur + tok, px) <= max_w or not cur:
                cur += tok
            elif tok[0] in NO_LINE_START:  # 標點不放行首
                cur += tok
            else:
                lines.append(cur.rstrip())
                cur = tok.lstrip()
        lines.append(cur.rstrip())
    return lines


def fit(s: str, px: float, max_w: float, max_h: float, max_lines: Optional[int] = None) -> tuple[list[str], float, str]:
    """回傳 (行, 字級, 狀態)；狀態：'' / 'shrunk' / 'truncated'。"""
    scale = 1.0
    while scale >= theme.MIN_FONT_SCALE - 1e-9:
        p = px * scale
        lines = wrap(s, p, max_w)
        cap = int(max_h // (p * LINE_H))
        if max_lines:
            cap = min(cap, max_lines)
        if len(lines) <= cap:
            return lines, p, ("" if scale == 1.0 else "shrunk")
        scale -= 0.05
    p = px * theme.MIN_FONT_SCALE
    lines = wrap(s, p, max_w)
    cap = max(1, int(max_h // (p * LINE_H)))
    if max_lines:
        cap = min(cap, max_lines)
    lines = lines[:cap]
    last = lines[-1]
    while last and text_w(last + "…", p) > max_w:
        last = last[:-1]
    lines[-1] = last + "…"
    return lines, p, "truncated"


class Page:
    def __init__(self, bg: str):
        theme.setup_fonts()
        import matplotlib.pyplot as plt

        self.plt = plt
        self.fig = plt.figure(figsize=(W / theme.DPI, H / theme.DPI), dpi=theme.DPI)
        self.fig.patch.set_facecolor(bg)
        self.warnings: list[str] = []

    def text(self, x, y, s, px, color=theme.NAVY, bold=False, ha="left", va="top"):
        self.fig.text(x / W, 1 - y / H, s, fontsize=px * PX2PT, color=color, ha=ha, va=va,
                      fontweight="bold" if bold else "normal")

    def block(self, x, y, s, px, max_w, max_h, name: str, color=theme.NAVY, bold=False,
              ha="left", max_lines=None) -> float:
        """多行文字區塊，回傳結束時的 y。"""
        lines, p, state = fit(s, px, max_w, max_h, max_lines)
        if state == "shrunk":
            self.warnings.append(f"{name}文字較長，已自動縮小字級")
        elif state == "truncated":
            self.warnings.append(f"{name}文字過長，已截斷，請縮短文案")
        for i, line in enumerate(lines):
            self.text(x, y + i * p * LINE_H, line, p, color=color, bold=bold, ha=ha)
        return y + len(lines) * p * LINE_H

    def rect(self, x, y, w, h, color, radius=24, alpha=1.0):
        from matplotlib.patches import FancyBboxPatch

        self.fig.patches.append(FancyBboxPatch(
            (x / W, 1 - (y + h) / H), w / W, h / H,
            boxstyle=f"round,pad=0,rounding_size={radius / W}", transform=self.fig.transFigure,
            facecolor=color, edgecolor="none", alpha=alpha, mutation_aspect=W / H))

    def heading(self, s: str, name: str = "標題") -> float:
        end = self.block(M, 96, s, 58, W - 2 * M, 170, name, bold=True, max_lines=2)
        self.rect(M, end + 14, 120, 8, theme.PRIMARY, radius=4)
        return end + 50

    def footer(self, n: int, author: str, color=theme.SLATE):
        self.text(M, H - 40, author or "", 22, color=color, va="bottom")
        self.text(W - M, H - 40, f"{n} / 6", 22, color=color, ha="right", va="bottom")

    def png(self) -> bytes:
        buf = io.BytesIO()
        self.fig.savefig(buf, format="png", dpi=theme.DPI, facecolor=self.fig.get_facecolor())
        self.plt.close(self.fig)
        return buf.getvalue()


# ------------------------------------------------------------------ 各頁
def _cover(ctx: PageContext) -> Page:
    p = Page(theme.PRIMARY)
    d, cfg = ctx.draft, ctx.cfg
    p.text(M, 110, cfg.topic, 34, bold=True)
    p.rect(M, 170, 80, 8, theme.NAVY, radius=4)
    end = p.block(M, 330, d.cover_title or cfg.hook, 128, W - 2 * M, 520, "第 1 頁封面標題", bold=True, max_lines=3)
    p.block(M, end + 40, d.cover_sub, 48, W - 2 * M, 150, "第 1 頁副標", max_lines=2)
    # 「往右滑 →」：暖橘字放在深藍底上（對比足夠）
    p.rect(W - M - 290, H - 230, 290, 92, theme.NAVY, radius=46)
    p.text(W - M - 145, H - 184, "往右滑 →", 40, color=theme.CORAL, bold=True, ha="center", va="center")
    p.footer(1, cfg.author, color=theme.NAVY)
    return p


def _context(ctx: PageContext) -> Page:
    p = Page(theme.PAPER)
    d, cfg = ctx.draft, ctx.cfg
    y = p.heading("先看背景")
    p.block(M, y + 10, d.context, 42, W - 2 * M, 330, "第 2 頁背景說明")
    # 關鍵數字卡片
    top, h = 700, 460
    p.rect(M, top, W - 2 * M, h, theme.MIST, radius=36)
    kn = cfg.key_number
    num = fmt_num(ctx.key_value) if ctx.key_value is not None else "—"
    num_px, unit_px = 190, 60
    while text_w(num, num_px) + text_w(kn.unit, unit_px) + 20 > W - 2 * M - 80 and num_px > 100:
        num_px -= 10
    total = text_w(num, num_px) + (text_w(kn.unit, unit_px) + 16 if kn.unit else 0)
    x0 = W / 2 - total / 2
    base_y = top + 270
    p.text(x0, base_y, num, num_px, bold=True, va="baseline")
    if kn.unit:
        p.text(x0 + text_w(num, num_px) + 16, base_y, kn.unit, unit_px, bold=True, va="baseline")
    p.block(W / 2, base_y + 50, kn.label or kn.column or "", 40, W - 2 * M - 80, 120, "第 2 頁關鍵數字標籤",
            color=theme.NAVY, ha="center", max_lines=2)
    p.footer(2, cfg.author)
    return p


def _chart_page(ctx: PageContext, which: str, n: int) -> Page:
    p = Page(theme.PAPER)
    cfg, d = ctx.cfg, ctx.draft
    spec = cfg.chart(which)
    y = p.heading(spec.title or ("主圖" if which == "main" else "對照圖"), f"第 {n} 頁標題")
    chart_top, chart_bottom = max(y, 230), 1000
    cd = ctx.charts.get(which)
    if cd is not None:
        left, right = M + 80, W - M
        n_cats = cd.table["x"].nunique() if spec.type == "bar" else 0
        pad_bottom = 180 if n_cats > 6 else 125  # 預留 X 軸標籤與軸名稱的空間（重點卡片從 y=1020 開始）
        ax_top, ax_bottom = chart_top + 20, 1020 - pad_bottom
        ax = p.fig.add_axes([left / W, 1 - ax_bottom / H, (right - left) / W, (ax_bottom - ax_top) / H])
        draw(ax, cd, which, scale=1.5)
    else:
        p.text(W / 2, (chart_top + chart_bottom) / 2, "（圖表資料不足）", 40, color=theme.SLATE, ha="center")
    insight = d.main_insight if which == "main" else d.compare_insight
    p.rect(M, 1020, W - 2 * M, 170, theme.MIST, radius=28)
    p.block(M + 36, 1046, insight, 38, W - 2 * M - 72, 125, f"第 {n} 頁重點")
    p.block(M, 1206, f"資料來源：{spec.source}", 22, W - 2 * M, 60, f"第 {n} 頁來源", color=theme.SLATE, max_lines=2)
    p.footer(n, cfg.author)
    return p


def _takeaways(ctx: PageContext) -> Page:
    p = Page(theme.PAPER)
    cfg, d = ctx.cfg, ctx.draft
    y = p.heading("結論與建議")
    items = [t for t in d.takeaways if t.strip()][:3] or ["（尚未填寫結論）"]
    gap = 40
    card_h = min(270, (H - 160 - y - gap * (len(items) - 1)) / len(items))
    for i, t in enumerate(items):
        top = y + 20 + i * (card_h + gap)
        p.rect(M, top, W - 2 * M, card_h, theme.MIST, radius=30)
        cx, cy = M + 80, top + card_h / 2
        from matplotlib.patches import Ellipse

        p.fig.patches.append(Ellipse((cx / W, 1 - cy / H), 96 / W, 96 / H, transform=p.fig.transFigure,
                                     facecolor=theme.CORAL, edgecolor="none"))
        p.text(cx, cy, str(i + 1), 48, bold=True, ha="center", va="center")
        lines, px, state = fit(t, 44, W - 2 * M - 200, card_h - 50)
        if state:
            p.warnings.append(f"第 5 頁第 {i + 1} 條結論" + ("文字較長，已自動縮小字級" if state == "shrunk" else "文字過長，已截斷"))
        block_h = len(lines) * px * LINE_H
        for j, line in enumerate(lines):
            p.text(M + 160, cy - block_h / 2 + j * px * LINE_H + px * 0.1, line, px)
    p.footer(5, cfg.author)
    return p


def _sources(ctx: PageContext) -> Page:
    p = Page(theme.PAPER)
    cfg, d = ctx.cfg, ctx.draft
    y = p.heading("資料來源與方法")
    maxw = W - 2 * M

    def section(label: str, body: str, y: float, max_h: float, px: float = 32) -> float:
        p.text(M, y, label, 28, bold=True)
        return p.block(M, y + 46, body, px, maxw, max_h, f"第 6 頁{label}") + 30

    y = section("資料範圍", cfg.scope, y + 10, 140)
    y = section("方法", d.method, y, 200)
    p.text(M, y, "資料來源", 28, bold=True)
    y += 46
    for s in [s for s in cfg.sources if s.name.strip()][:4]:
        y = p.block(M, y, f"・{s.name}", 30, maxw, 90, "第 6 頁來源名稱", max_lines=2)
        if s.url:
            y = p.block(M + 30, y, s.url, 22, maxw - 30, 60, "第 6 頁網址", color=theme.SLATE, max_lines=2)
        y += 12
    y += 18
    if cfg.author:
        p.text(M, y, "製作", 28, bold=True)
        p.text(M, y + 46, cfg.author, 30)
    disclaimer = ("AI 協助生成文案，經人工審稿" if d.engine == "gemini" else "文案由範本協助生成，經人工審稿")
    p.rect(M, H - 210, maxw, 100, theme.MIST, radius=24)
    p.text(W / 2, H - 160, disclaimer, 30, ha="center", va="center")
    p.footer(6, cfg.author)
    return p


def render_page(n: int, ctx: PageContext) -> RenderResult:
    builders = {1: _cover, 2: _context, 3: lambda c: _chart_page(c, "main", 3),
                4: lambda c: _chart_page(c, "compare", 4), 5: _takeaways, 6: _sources}
    page = builders[n](ctx)
    return RenderResult(page.png(), page.warnings)


def render_all(ctx: PageContext) -> dict[int, RenderResult]:
    return {n: render_page(n, ctx) for n in range(1, 7)}
