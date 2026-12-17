"""範本文案（零成本）：把 DataFacts 的統計值填進 templates/copy_templates.yaml 的句型。"""
from __future__ import annotations

import random
import re
import string
from functools import lru_cache
from typing import Optional

import yaml

from .. import theme
from ..charts import fmt_num
from ..models import AGG_LABELS, CopyDraft, DataFacts, ProjectConfig
from .base import build_caption, clean_label

TEMPLATE_PATH = theme.ROOT / "templates" / "copy_templates.yaml"


@lru_cache(maxsize=1)
def load_templates() -> dict:
    return yaml.safe_load(TEMPLATE_PATH.read_text(encoding="utf-8"))


def fmt_pct(p: Optional[float]) -> Optional[str]:
    if p is None:
        return None
    p = abs(p)
    return f"{p:.0f}%" if p >= 10 else f"{p:.1f}%"


def fmt_ratio(r: Optional[float]) -> Optional[str]:
    return None if r is None else f"{r:.1f}"


def _fields(tpl: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(tpl) if f}


_CJK_SPACE = re.compile(r"(?<=[\u4e00-\u9fff）」，。])\s+(?=[\u4e00-\u9fff（「，。])")


def _tidy(s: str) -> str:
    """中文字之間不留空白（英文與數字旁的空白保留）。"""
    return _CJK_SPACE.sub("", s)


def _fill(options: list[str], values: dict, limit: int, rng: random.Random) -> Optional[str]:
    """隨機挑一個「變數齊全且不超過字數上限」的句型；都超過時選最短的。"""
    usable = [t for t in options if _fields(t) <= {k for k, v in values.items() if v not in (None, "")}]
    if not usable:
        return None
    filled = [_tidy(t.format(**values)) for t in usable]
    fit = [s for s in filled if len(s) <= limit]
    if fit:
        return rng.choice(fit)
    return min(filled, key=len)


class TemplateCopywriter:
    name = "template"

    # ---------------------------------------------------------------- 變數
    def _chart_values(self, facts: DataFacts, cfg: ProjectConfig, which: str) -> tuple[list[str], dict]:
        spec = cfg.chart(which)
        cf = facts.charts.get(which)
        unit = spec.unit or (cfg.key_number.unit if spec.y == cfg.key_number.column else "")
        v: dict = {
            "x_label": clean_label(spec.x_label) or spec.x,
            "y_label": clean_label(spec.y_label) or spec.y,
            "unit": unit,
        }
        if cf is None:
            return [], v
        s = cf.summary
        situations: list[str] = []
        if cf.type == "scatter":
            r = s.get("r")
            v.update({"r": None if r is None or r != r else f"{r:.2f}", "n": fmt_num(s.get("n", 0))})
            if r is None or r != r:
                return [], v
            a = abs(r)
            if a < 0.1:
                situations.append("scatter_none")
            else:
                v["strength"] = "弱" if a < 0.3 else ("中等" if a < 0.6 else "強")
                v["direction"] = "正" if r > 0 else "負"
                situations.append("scatter")
            return situations, v

        if "groups" in s and s["groups"]:
            g = s["groups"]
            v.update({
                "g_top": g["top_cat"], "g_top_val": fmt_num(g["top_val"]),
                "g_bottom": g["bottom_cat"], "g_bottom_val": fmt_num(g["bottom_val"]),
                "g_pct_more": fmt_pct(g.get("pct_more")), "g_pct_less": fmt_pct(g.get("pct_less")),
                "g_ratio": fmt_ratio(g.get("ratio")),
            })
            if g["top_val"] != g["bottom_val"]:
                situations.append("group")
        if s.get("x_overall"):
            xo = s["x_overall"]
            v.update({"x_top": xo["top_cat"], "x_top_val": fmt_num(xo["top_val"]),
                      "x_bottom": xo["bottom_cat"], "x_bottom_val": fmt_num(xo["bottom_val"])})
            if xo["top_val"] != xo["bottom_val"]:
                situations.append("x_overall")
        if cf.type == "line" and "y_start" in s:
            v.update({
                "x_start": s["x_start"], "x_end": s["x_end"],
                "y_start": fmt_num(s["y_start"]), "y_end": fmt_num(s["y_end"]),
                "pct_change": fmt_pct(s.get("pct_change")),
                "x_min": s["x_min"], "y_min": fmt_num(s["y_min"]),
                "max_min_pct": fmt_pct(s.get("max_min_pct")),
            })
            if s["change"] < 0:
                situations.append("line_down")
            elif s["change"] > 0:
                situations.append("line_up")
            if s["x_min"] not in (s["x_start"], s["x_end"]):
                situations.insert(0, "line_min")  # 中段有低點時最值得說
        if cf.type == "bar" and "top_cat" in s:
            v.update({
                "top_cat": s["top_cat"], "top_val": fmt_num(s["top_val"]),
                "bottom_cat": s["bottom_cat"], "bottom_val": fmt_num(s["bottom_val"]),
                "ratio": fmt_ratio(s.get("ratio")), "diff": fmt_num(s["diff"]),
                "pct_less": fmt_pct(s.get("pct_less")),
            })
            if s["top_val"] != s["bottom_val"]:
                situations.append("bar")
        return situations, v

    def _base_values(self, facts: DataFacts, cfg: ProjectConfig) -> dict:
        kn = cfg.key_number
        return {
            "topic": cfg.topic,
            "hook": cfg.hook,
            "scope": cfg.scope,
            "n_rows": fmt_num(facts.n_rows),
            "key_label": kn.label or kn.column,
            "key_value": None if facts.key_value is None else fmt_num(facts.key_value),
            "key_unit": kn.unit,
            "agg_main": AGG_LABELS[cfg.charts.main.agg],
            "agg_compare": AGG_LABELS[cfg.charts.compare.agg],
        }

    # ---------------------------------------------------------------- 各欄位
    def _rng(self, cfg: ProjectConfig, field: str, attempt: int) -> random.Random:
        return random.Random(f"{cfg.copy_settings.seed}-{field}-{attempt}")

    def _insight(self, facts, cfg, which, rng, attempt: int = 0) -> str:
        """依情況優先順序挑句型；重新生成時（attempt>0）輪替到下一個情況。"""
        situations, v = self._chart_values(facts, cfg, which)
        limit = theme.LIMITS[f"{which}_insight"]
        tpls = load_templates()["insight"]
        if situations:
            k = attempt % len(situations)
            situations = situations[k:] + situations[:k]
        for sit in situations:
            s = _fill(tpls.get(sit, []), v, limit, rng)
            if s:
                return s
        return ""

    def _takeaways(self, facts, cfg, rng) -> list[str]:
        if [t for t in cfg.takeaway if t.strip()]:
            return [t for t in cfg.takeaway if t.strip()][:3]
        tpls = load_templates()["takeaway"]
        out: list[str] = []
        for which in ("main", "compare"):
            situations, v = self._chart_values(facts, cfg, which)
            for sit in situations:
                key = {"line_min": "line_min", "bar": "bar", "group": "group", "x_overall": "bar",
                       "scatter": "scatter", "scatter_none": "scatter"}.get(sit)
                if key == "bar" and sit == "x_overall":
                    v = {**v, "bottom_cat": v.get("x_bottom"), "top_cat": v.get("x_top")}
                if key:
                    s = _fill(tpls.get(key, []), v, theme.LIMITS["takeaway"], rng)
                    if s and s not in out:
                        out.append(s)
                        break
        if len(out) < 3:
            out.append(rng.choice(tpls["general"]))
        return out[:3]

    def _field(self, field: str, facts: DataFacts, cfg: ProjectConfig, rng: random.Random,
               draft: Optional[CopyDraft] = None, attempt: int = 0):
        T = load_templates()
        base = self._base_values(facts, cfg)
        if field == "cover_title":
            return cfg.hook
        if field == "cover_sub":
            return _fill(T["cover_sub"], base, theme.LIMITS["cover_sub"], rng) or cfg.topic
        if field == "context":
            return _fill(T["context"], base, theme.LIMITS["context"], rng) or cfg.scope
        if field in ("main_insight", "compare_insight"):
            return self._insight(facts, cfg, field.split("_")[0], rng, attempt)
        if field == "takeaways":
            return self._takeaways(facts, cfg, rng)
        if field == "method":
            if cfg.method.strip():
                return cfg.method.strip()
            return _fill(T["method"], base, theme.LIMITS["method"], rng) or ""
        if field == "caption":
            return build_caption(draft, cfg, T["hashtags"])
        raise KeyError(field)

    def generate(self, facts: DataFacts, cfg: ProjectConfig) -> CopyDraft:
        d = CopyDraft(engine="template")
        for f in ["cover_title", "cover_sub", "context", "main_insight", "compare_insight", "takeaways", "method"]:
            setattr(d, f, self._field(f, facts, cfg, self._rng(cfg, f, 0)))
        d.caption = self._field("caption", facts, cfg, self._rng(cfg, "caption", 0), d)
        return d

    def regenerate_field(self, field: str, draft: CopyDraft, facts: DataFacts, cfg: ProjectConfig,
                         attempt: int = 1) -> CopyDraft:
        from dataclasses import replace

        new = replace(draft)
        if field == "takeaways" and [t for t in cfg.takeaway if t.strip()]:
            # 使用者自己寫的結論不覆蓋
            return new
        setattr(new, field, self._field(field, facts, cfg, self._rng(cfg, field, attempt), draft, attempt))
        return new
