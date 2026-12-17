"""數字稽核（README 第 11 節）：擷取文案中的所有數字，逐一比對 DataFacts。

結果：
  ok        與 DataFacts 某值相符（相對誤差 ≤ 0.5%，或四捨五入／位數截斷後一致）
  whitelist 頁碼、資料年份範圍內的年份、設定檔裡使用者自己寫的數字
  missing   以上皆非 → 紅字，必須人工處理

已知限制：稽核只能證明「數字存在於資料中」，無法判斷數字是否被誤用。
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

from .models import FIELD_PAGE, AuditItem, AuditReport, CopyDraft, DataFacts, ProjectConfig

REL_TOL = 0.005

CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "两": 2, "三": 3, "四": 4, "五": 5,
             "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}
UNIT_MULT = {"萬": 1e4, "万": 1e4, "千": 1e3, "億": 1e8, "亿": 1e8}
CN_NUM = "[零〇一二兩两三四五六七八九十百千]+"

ARABIC = re.compile(
    r"(?<![\d.,A-Za-z_/#])"
    r"(?P<num>\d{1,3}(?:,\d{3})+|\d+)(?:\.(?P<dec>\d+))?"
    r"(?:\s*(?P<unit>%|％|萬|万|千|億|亿|倍|成))?"
)
CN_PCT = re.compile(rf"百分之(?P<cn>{CN_NUM})")
CN_TIMES = re.compile(rf"(?<![\d])(?P<cn>[一二兩两三四五六七八九十]+)(?P<unit>倍|成)")
PAGE_NO = re.compile(r"\b[1-6]\s*/\s*6\b")


def cn_to_number(s: str) -> Optional[int]:
    """簡單中文數字轉換：二十五、一百二十、兩、十。"""
    if not s:
        return None
    total, cur = 0, 0
    for ch in s:
        if ch in CN_DIGITS:
            cur = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            total += (cur or 1) * CN_UNITS[ch]
            cur = 0
        else:
            return None
    return total + cur


@dataclass
class Extracted:
    raw: str
    value: float
    step: float  # 寫法的精度（例如 1.2 萬 → 1000），用來判斷四捨五入是否一致
    is_pct: bool
    start: int
    end: int


def extract_numbers(text: str) -> list[Extracted]:
    out: list[Extracted] = []
    taken: list[tuple[int, int]] = []

    def overlaps(a: int, b: int) -> bool:
        return any(a < e and s < b for s, e in taken)

    for m in CN_PCT.finditer(text):
        v = cn_to_number(m.group("cn"))
        if v is not None:
            out.append(Extracted(m.group(0), float(v), 1.0, True, m.start(), m.end()))
            taken.append(m.span())
    for m in CN_TIMES.finditer(text):
        if overlaps(*m.span()):
            continue
        v = cn_to_number(m.group("cn"))
        if v is None:
            continue
        if m.group("unit") == "成":
            out.append(Extracted(m.group(0), v * 10.0, 10.0, True, m.start(), m.end()))
        else:
            out.append(Extracted(m.group(0), float(v), 1.0, False, m.start(), m.end()))
        taken.append(m.span())
    for m in ARABIC.finditer(text):
        if overlaps(*m.span()):
            continue
        num = float(m.group("num").replace(",", ""))
        dec = m.group("dec") or ""
        value = num + (float("0." + dec) if dec else 0.0)
        step = 10 ** (-len(dec)) if dec else 1.0
        unit = m.group("unit") or ""
        is_pct = unit in ("%", "％")
        if unit in UNIT_MULT:
            value *= UNIT_MULT[unit]
            step *= UNIT_MULT[unit]
        elif unit == "成":
            value *= 10
            step *= 10
            is_pct = True
        out.append(Extracted(m.group(0).strip(), value, step, is_pct, m.start(), m.end()))
        taken.append(m.span())
    return sorted(out, key=lambda e: e.start)


def matches(written: Extracted, fact_value: float) -> bool:
    for fv in (fact_value, abs(fact_value)):
        if fv == 0:
            if written.value == 0:
                return True
            continue
        if abs(written.value - fv) / abs(fv) <= REL_TOL:
            return True
        if abs(written.value - fv) <= written.step / 2 + 1e-9:
            return True
    return False


def config_numbers(cfg: ProjectConfig) -> set[float]:
    """設定檔裡使用者自己寫的數字（白名單）。"""
    texts: list[str] = [cfg.topic, cfg.hook, cfg.scope, cfg.method, cfg.author, cfg.key_number.label]
    texts += cfg.takeaway
    texts += [s.name for s in cfg.sources]
    for which in ("main", "compare"):
        c = cfg.chart(which)
        texts += [c.title, c.x_label, c.y_label, c.source]
    vals: set[float] = set()
    for t in texts:
        for e in extract_numbers(t or ""):
            vals.add(e.value)
    return vals


def _snippet(text: str, start: int, end: int, pad: int = 8) -> str:
    a, b = max(0, start - pad), min(len(text), end + pad)
    return ("…" if a > 0 else "") + text[a:b].replace("\n", " ") + ("…" if b < len(text) else "")


def audit_text(text: str, field: str, facts: DataFacts, cfg: ProjectConfig,
               cfg_nums: Optional[set[float]] = None) -> list[AuditItem]:
    cfg_nums = config_numbers(cfg) if cfg_nums is None else cfg_nums
    page = FIELD_PAGE.get(field, 0)
    page_no_spans = [m.span() for m in PAGE_NO.finditer(text)]
    items: list[AuditItem] = []
    for e in extract_numbers(text):
        status, match = "missing", ""
        hit = next((f for f in facts.facts if (f.is_pct == e.is_pct or not e.is_pct) and matches(e, f.value)), None)
        if hit is None and e.is_pct:
            hit = next((f for f in facts.facts if matches(e, f.value)), None)
        if hit is not None:
            status, match = "ok", f"{hit.source} = {hit.value:,.4g}"
        elif any(s <= e.start < t for s, t in page_no_spans):
            status, match = "whitelist", "頁碼"
        elif _is_year(e, facts):
            status, match = "whitelist", "資料年份"
        elif any(matches(e, v) for v in cfg_nums):
            status, match = "whitelist", "設定檔中使用者填寫的數字"
        items.append(AuditItem(page=page, field=field, raw=e.raw, value=e.value,
                               snippet=_snippet(text, e.start, e.end), status=status, match=match,
                               start=e.start, end=e.end))
    return items


def _is_year(e: Extracted, facts: DataFacts) -> bool:
    if e.step != 1 or e.is_pct or not (1900 <= e.value <= 2100) or "," in e.raw:
        return False
    if facts.date_range:
        return facts.date_range[0] <= e.value <= facts.date_range[1]
    return False


def audit(draft: CopyDraft, facts: DataFacts, cfg: ProjectConfig,
          comments: Optional[dict[int, str]] = None, fields: Optional[Iterable[str]] = None) -> AuditReport:
    cfg_nums = config_numbers(cfg)
    fields = list(fields) if fields else [f for f in draft.to_dict()]
    report = AuditReport(comments=dict(comments or {}))
    for f in fields:
        if f == "takeaways":
            for t in draft.takeaways:
                report.items += audit_text(t, f, facts, cfg, cfg_nums)
        else:
            report.items += audit_text(draft.get_text(f), f, facts, cfg, cfg_nums)
    return report


# ------------------------------------------------------------------ 輸出
ICONS = {"ok": "✅", "whitelist": "⚠️", "missing": "🔴"}
FIELD_NAMES = {
    "cover_title": "封面標題", "cover_sub": "封面副標", "context": "背景說明", "main_insight": "主圖重點",
    "compare_insight": "對照圖重點", "takeaways": "結論建議", "method": "方法說明", "caption": "IG caption",
}


def to_markdown(report: AuditReport, cfg: ProjectConfig, engine: str, when: Optional[datetime] = None) -> str:
    when = when or datetime.now()
    lines = [
        "# 數字稽核報告",
        f"主題：{cfg.topic}　產生時間：{when:%Y-%m-%d %H:%M}　文案引擎：{engine}",
        f"總計 {len(report.items)} 個數字：✅ {report.count('ok')}　⚠️ {report.count('whitelist')}　🔴 {report.count('missing')}",
        "",
        "| 頁 | 欄位 | 數字 | 原文片段 | 結果 | 對應資料 / 審稿註解 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for it in report.items:
        page = "caption" if it.page == 0 else str(it.page)
        note = it.match
        c = report.comments.get(it.page, "").strip()
        if it.status == "missing":
            note = f"審稿註解：{c}" if c else "找不到對應資料，需人工確認"
        lines.append(f"| {page} | {FIELD_NAMES.get(it.field, it.field)} | {it.raw} | 「{it.snippet}」 | {ICONS[it.status]} | {note} |")
    if report.comments:
        lines += ["", "## 審稿註解"]
        for p, c in sorted(report.comments.items()):
            if c.strip():
                lines.append(f"- {'caption' if p == 0 else f'第 {p} 頁'}：{c.strip()}")
    lines += [
        "",
        "## 已知限制",
        "稽核只能證明「數字存在於資料中」，無法判斷數字是否被誤用（例如把 A 類別的值說成 B 類別）。"
        "這部分需要人工審稿，因此下載前需勾選確認。",
    ]
    return "\n".join(lines) + "\n"


def highlight_html(text: str, items: list[AuditItem], alert: str, ok: str = "#2E7D32", gray: str = "#6B7785") -> str:
    """網頁用：把數字依稽核結果上色（紅底 = 找不到）。"""
    out, pos = [], 0
    for it in sorted(items, key=lambda i: i.start):
        out.append(html.escape(text[pos:it.start]))
        frag = html.escape(text[it.start:it.end])
        tip = html.escape(it.match or "找不到對應資料")
        if it.status == "missing":
            out.append(f'<span title="{tip}" style="background:{alert};color:#fff;padding:0 3px;border-radius:3px">{frag}</span>')
        elif it.status == "ok":
            out.append(f'<span title="{tip}" style="color:{ok};font-weight:600;border-bottom:1px dotted {ok}">{frag}</span>')
        else:
            out.append(f'<span title="{tip}" style="color:{gray}">{frag}</span>')
        pos = it.end
    out.append(html.escape(text[pos:]))
    return "".join(out).replace("\n", "<br>")
