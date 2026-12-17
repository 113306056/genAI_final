"""網頁狀態：session_state ↔ ProjectConfig / CopyDraft。

表單只是「產生 YAML 的介面」：每次重跑都從 widget 值組出 ProjectConfig。
"""
from __future__ import annotations

import hashlib
import json
from typing import Optional

import pandas as pd
import streamlit as st

from core import config_io, theme
from core.models import COPY_FIELDS, CopyDraft, ProjectConfig

ss = st.session_state
CHARTS = ("main", "compare")
NONE = "（不分組）"
EXAMPLES = {
    "NYC Airbnb：住哪區最划算": "examples/airbnb_nyc/config.yaml",
    "NYC Airbnb：房東營收": "examples/airbnb_nyc/config_revenue.yaml",
}


def init() -> None:
    defaults = {
        "df": None, "csv_name": "", "csv_encoding": "auto", "draft": None, "draft_sig": "",
        "render_cache": {}, "gen_count": 0, "downloaded": False, "messages": [],
        "sources_df": pd.DataFrame([{"name": "", "url": ""}]),
        "filters_df": pd.DataFrame(columns=["column", "op", "value"]),
        "editor_ver": 0,
        "w_author": "數據看生活", "w_tone": "輕鬆、口語、不誇大", "w_seed": 42,
    }
    for k, v in defaults.items():
        if k not in ss:
            ss[k] = v
    if "pending_cfg" in ss:
        apply_cfg(ss.pop("pending_cfg"))


def reset() -> None:
    for k in list(ss.keys()):
        del ss[k]


# ------------------------------------------------------------------ cfg → widgets
def apply_cfg(cfg: ProjectConfig) -> None:
    """把設定檔寫進各 widget 的 session_state（必須在 widget 建立前呼叫）。"""
    cols = list(ss.df.columns) if ss.df is not None else []

    def col_or_none(c):
        return c if c in cols else None

    ss.w_topic, ss.w_hook, ss.w_scope = cfg.topic, cfg.hook, cfg.scope
    ss.w_method, ss.w_author = cfg.method, cfg.author
    ss.w_kn_col = col_or_none(cfg.key_number.column)
    ss.w_kn_agg, ss.w_kn_label, ss.w_kn_unit = cfg.key_number.agg, cfg.key_number.label, cfg.key_number.unit
    for i in range(3):
        ss[f"w_take_{i}"] = cfg.takeaway[i] if i < len(cfg.takeaway) else ""
    for w in CHARTS:
        c = cfg.chart(w)
        ss[f"w_{w}_type"], ss[f"w_{w}_agg"] = c.type, c.agg
        ss[f"w_{w}_x"], ss[f"w_{w}_y"] = col_or_none(c.x), col_or_none(c.y)
        ss[f"w_{w}_group"] = col_or_none(c.group) or NONE
        for f in ("title", "x_label", "y_label", "unit", "source"):
            ss[f"w_{w}_{f}"] = getattr(c, f)
    ss.w_engine = cfg.copy_settings.engine
    ss.w_tone = cfg.copy_settings.tone
    ss.w_seed = cfg.copy_settings.seed
    ss.csv_encoding = cfg.data.encoding
    ss.sources_df = pd.DataFrame([s.model_dump() for s in cfg.sources] or [{"name": "", "url": ""}])
    ss.filters_df = pd.DataFrame([{"column": f.column, "op": f.op, "value": str(f.value)} for f in cfg.data.filters],
                                 columns=["column", "op", "value"])
    ss.editor_ver += 1  # 讓 data_editor 重新載入
    ss.draft = None
    ss.render_cache = {}


# ------------------------------------------------------------------ widgets → cfg
def _rows(df: pd.DataFrame) -> list[dict]:
    if df is None or df.empty:
        return []
    return [{k: ("" if pd.isna(v) else v) for k, v in r.items()} for r in df.to_dict("records")]


def build_cfg() -> ProjectConfig:
    g = ss.get
    charts = {}
    for w in CHARTS:
        grp = g(f"w_{w}_group")
        charts[w] = {
            "type": g(f"w_{w}_type", "line" if w == "main" else "bar"),
            "x": g(f"w_{w}_x"), "y": g(f"w_{w}_y"),
            "group": None if grp in (None, NONE) else grp,
            "agg": g(f"w_{w}_agg", "median"),
            "title": g(f"w_{w}_title", ""), "x_label": g(f"w_{w}_x_label", ""),
            "y_label": g(f"w_{w}_y_label", ""), "unit": g(f"w_{w}_unit", ""),
            "source": g(f"w_{w}_source", ""),
        }
    filters = []
    for r in _rows(ss.get("filters_now")):
        if r.get("column"):
            filters.append({"column": r["column"], "op": r.get("op") or "==", "value": r.get("value", "")})
    sources = [{"name": str(r.get("name", "")).strip(), "url": str(r.get("url", "")).strip()}
               for r in _rows(ss.get("sources_now")) if str(r.get("name", "")).strip()]
    data = {
        "version": 1,
        "topic": g("w_topic", ""), "hook": g("w_hook", ""), "scope": g("w_scope", ""),
        "author": g("w_author", "數據看生活"),
        "data": {"file": ss.csv_name or "data.csv", "encoding": ss.csv_encoding, "filters": filters},
        "key_number": {"column": g("w_kn_col"), "agg": g("w_kn_agg", "median"),
                       "label": g("w_kn_label", ""), "unit": g("w_kn_unit", "")},
        "charts": charts,
        "takeaway": [g(f"w_take_{i}", "") for i in range(3) if g(f"w_take_{i}", "").strip()],
        "sources": sources,
        "method": g("w_method", ""),
        "copy": {"engine": g("w_engine", "auto"), "tone": g("w_tone", "輕鬆、口語、不誇大"),
                 "seed": int(g("w_seed", 42))},
    }
    return config_io.from_dict(data)


def cfg_sig(cfg: ProjectConfig) -> str:
    return hashlib.sha1(config_io.to_yaml(cfg).encode()).hexdigest()


# ------------------------------------------------------------------ 文案
def put_draft(d: CopyDraft) -> None:
    ss.draft = d
    for f in COPY_FIELDS:
        ss[f"c_{f}"] = d.get_text(f)


def current_draft() -> Optional[CopyDraft]:
    if ss.draft is None:
        return None
    d = ss.draft
    vals = {f: ss.get(f"c_{f}", d.get_text(f)) for f in COPY_FIELDS}
    vals["takeaways"] = [t.strip() for t in vals["takeaways"].split("\n") if t.strip()][:3]
    vals["cover_title"] = ss.get("w_hook") or vals["cover_title"]  # 封面標題永遠等於鉤子
    return CopyDraft(**vals, engine=d.engine, note=d.note)


# ------------------------------------------------------------------ API key
PROVIDERS = ("groq", "gemini")


def _secret(name: str) -> Optional[str]:
    try:
        return st.secrets.get(name) or None
    except Exception:  # 沒有 secrets.toml
        return None


def secrets_key(provider: str) -> Optional[str]:
    return _secret(f"{provider.upper()}_API_KEY")


def models() -> dict:
    return {p: _secret(f"{p.upper()}_MODEL") for p in PROVIDERS}


def api_keys() -> tuple[dict, dict]:
    """回傳 ({provider: key}, {provider: 來源})。

    來源優先順序：sidebar 輸入 > st.secrets > 無。key 只存在當次 session。
    使用部署者 secrets 的 key 時，超過每個 session 的生成上限就不再提供（改用範本）。
    """
    keys, sources = {}, {}
    for p in PROVIDERS:
        typed = (ss.get(f"w_{p}_key") or "").strip()
        if typed:
            keys[p], sources[p] = typed, "sidebar"
            continue
        s = secrets_key(p)
        if s and ss.gen_count < theme.SESSION_GENERATION_LIMIT:
            keys[p], sources[p] = s, "secrets"
        else:
            keys[p], sources[p] = None, ("limit" if s else "none")
    return keys, sources


def _table_sig(cd) -> str:
    return hashlib.sha1(pd.util.hash_pandas_object(cd.table, index=False).values.tobytes()).hexdigest()


def chart_preview(cd, which: str) -> bytes:
    """圖表預覽快取：同一份資料與設定只畫一次（雲端 CPU 較慢，避免每次打字都重畫）。"""
    from core.charts import chart_png

    key = hashlib.sha1((which + cd.spec.model_dump_json() + _table_sig(cd)).encode()).hexdigest()
    cache = ss.setdefault("chart_cache", {})
    if key not in cache:
        if len(cache) > 20:
            cache.clear()
        cache[key] = chart_png(cd, which, title=True)
    return cache[key]


def page_hash(n: int, cfg: ProjectConfig, draft: CopyDraft, df_sig: str) -> str:
    payload = {"n": n, "cfg": config_io.to_dict(cfg), "draft": draft.to_dict(), "engine": draft.engine, "df": df_sig}
    return hashlib.sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()
