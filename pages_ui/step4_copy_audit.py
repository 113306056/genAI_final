"""④ 文案與稽核"""
from __future__ import annotations

import streamlit as st

from core import auditor, pipeline, theme
from core.copywriter import base as copywriter
from core.models import PAGE_FIELDS

from .state import api_key, build_cfg, current_draft, put_draft, secrets_model, ss

FIELD_LABELS = {
    "cover_title": ("封面標題（= 鉤子，請在②修改）", theme.LIMITS["cover_title"]),
    "cover_sub": ("封面副標", theme.LIMITS["cover_sub"]),
    "context": ("背景說明", theme.LIMITS["context"]),
    "main_insight": ("主圖重點", theme.LIMITS["main_insight"]),
    "compare_insight": ("對照圖重點", theme.LIMITS["compare_insight"]),
    "takeaways": ("結論建議（一行一條，最多 3 條）", theme.LIMITS["takeaway"]),
    "method": ("方法說明", theme.LIMITS["method"]),
}
PAGE_TITLES = {1: "封面", 2: "背景與關鍵數字", 3: "主圖表", 4: "對照圖表", 5: "結論與建議", 6: "來源與方法"}


def _analysis():
    cfg = build_cfg()
    return pipeline.analyze(ss.df, cfg)


def _count_generation(source: str, engine_used: str) -> None:
    if source == "secrets" and engine_used == "gemini":
        ss.gen_count += 1


def _generate_all() -> None:
    a = _analysis()
    if not a.ok:
        ss.messages.append(("error", "資料檢查未通過，請先修正錯誤"))
        return
    key, source = api_key()
    with st.spinner("產生文案中…"):
        d = pipeline.write_copy(a, api_key=key, model=secrets_model())
    if source == "limit":
        d.note = f"本次使用已達 {theme.SESSION_GENERATION_LIMIT} 次生成上限，改用範本"
    _count_generation(source, d.engine)
    put_draft(d)
    from .state import cfg_sig

    ss.draft_sig = cfg_sig(a.cfg)
    ss.render_cache = {}


def _regen(field: str) -> None:
    a = _analysis()
    d = current_draft()
    if not a.ok or d is None:
        return
    key, source = api_key()
    ss[f"attempt_{field}"] = ss.get(f"attempt_{field}", 0) + 1
    new, used = copywriter.regenerate_field(field, d, a.facts, a.cfg, api_key=key,
                                            attempt=ss[f"attempt_{field}"], model=secrets_model())
    _count_generation(source, "gemini" if used == "gemini" else "template")
    if used.startswith("Gemini 失敗"):
        ss.messages.append(("warning", used))
    ss[f"c_{field}"] = new.get_text(field)


def _counter_text(field: str, text: str) -> str:
    limit = FIELD_LABELS[field][1]
    if field == "takeaways":
        lines = [t for t in text.split("\n") if t.strip()]
        over = [i + 1 for i, t in enumerate(lines) if len(t) > limit]
        return f"{len(lines)} 條，每條上限 {limit} 字" + (f"（第 {', '.join(map(str, over))} 條超過）" if over else "")
    return f"{len(text)} / {limit} 字" + ("（超過上限，輸出時會縮字或截斷）" if len(text) > limit else "")


def render(analysis) -> None:
    if analysis is None or not analysis.ok:
        st.info("資料檢查通過後才能產生文案（錯誤清單在頁面上方）。")
        return
    key, source = api_key()
    engine_name, reason = copywriter.choose_engine(analysis.cfg.copy_settings.engine, key)
    c1, c2 = st.columns([1, 2])
    c1.button("產生文案" if ss.draft is None else "全部重新生成", type="primary", on_click=_generate_all)
    c2.caption(f"將使用：**{'Gemini' if engine_name == 'gemini' else '範本（免費）'}**　— {reason}")
    if source == "limit":
        st.warning(f"已達每個 session {theme.SESSION_GENERATION_LIMIT} 次 Gemini 生成上限，之後使用範本。")

    draft = current_draft()
    if draft is None:
        return
    st.info(f"目前文案引擎：**{draft.engine}**　{draft.note}")
    from .state import cfg_sig

    if ss.draft_sig and ss.draft_sig != cfg_sig(analysis.cfg):
        st.warning("設定或資料已變更，文案可能過時，建議按「全部重新生成」。")

    comments = {p: ss.get(f"cm_{p}", "") for p in range(0, 7)}
    report = pipeline.run_audit(analysis, draft, comments)
    ss.last_report = report
    st.markdown(f"**稽核摘要**：✅ {report.count('ok')}　⚠️ {report.count('whitelist')}　🔴 {report.missing}")

    for page, fields in PAGE_FIELDS.items():
        with st.container(border=True):
            st.markdown(f"**第 {page} 頁｜{PAGE_TITLES[page]}**")
            if page == 2:
                kn = analysis.cfg.key_number
                st.caption(f"大數字由資料計算，不給 AI 改：{kn.label or kn.column} = {analysis.facts.key_value:,.4g} {kn.unit}")
            for f in fields:
                label, _ = FIELD_LABELS[f]
                st.text_area(label, key=f"c_{f}", height=68 if f != "takeaways" else 100,
                             disabled=(f == "cover_title"))
                text = ss.get(f"c_{f}", "")
                st.caption(_counter_text(f, text))
                items = [i for i in report.items if i.field == f]
                if f == "takeaways":
                    items = auditor.audit_text(text, f, analysis.facts, analysis.cfg)
                if items:
                    missing = [i for i in items if i.status == "missing"]
                    head = "✅ 數字都能在資料中找到" if not missing else "🔴 找不到：" + "、".join(i.raw for i in missing)
                    st.markdown(head)
                    st.markdown(f'<div style="line-height:1.8">{auditor.highlight_html(text, items, theme.ALERT)}</div>',
                                unsafe_allow_html=True)
            c1, c2 = st.columns([3, 1])
            c1.text_input("審稿註解（會寫進稽核報告）", key=f"cm_{page}", label_visibility="collapsed",
                          placeholder="審稿註解（會寫進稽核報告）")
            regen_field = [f for f in fields if f != "cover_title"]
            if regen_field:
                c2.button("重新生成這一頁", key=f"regen_{page}", on_click=_regen, args=(regen_field[0],))
