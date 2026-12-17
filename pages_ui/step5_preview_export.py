"""⑤ 預覽與下載"""
from __future__ import annotations

import streamlit as st

from core import auditor, pipeline, theme
from core.copywriter.base import build_caption
from core.copywriter.template import load_templates
from core.render.mpl_page import render_page

from .state import current_draft, page_hash, ss


def _df_sig() -> str:
    df = ss.df
    return f"{ss.csv_name}:{len(df)}:{len(df.columns)}" if df is not None else ""


def _rerender(n: int) -> None:
    ss.force_render = ss.get("force_render", set()) | {n}


def _rebuild_caption() -> None:
    d = current_draft()
    if d is None:
        return
    from .state import build_cfg

    ss.c_caption = build_caption(d, build_cfg(), load_templates()["hashtags"])


def _mark_downloaded() -> None:
    ss.downloaded = True


def render(analysis) -> None:
    draft = current_draft()
    if analysis is None or not analysis.ok or draft is None:
        st.info("完成 ④ 文案後，這裡會顯示 6 頁預覽與下載按鈕。")
        return

    ctx = pipeline.page_context(analysis, draft)
    force = ss.get("force_render", set())
    slides, warnings = {}, []
    with st.spinner("渲染頁面中…（只重畫有變動的頁）"):
        for n in range(1, 7):
            h = page_hash(n, analysis.cfg, draft, _df_sig())
            if len(ss.render_cache) > 60:
                ss.render_cache = {}
            if n in force or h not in ss.render_cache:
                ss.render_cache[h] = render_page(n, ctx)
            r = ss.render_cache[h]
            slides[n] = r.png
            warnings += [f"第 {n} 頁：{w}" if not w.startswith("第") else w for w in r.warnings]
    ss.force_render = set()
    for w in dict.fromkeys(warnings):
        st.warning(w)

    st.caption("縮圖右上角可以放大檢視。")
    for row in (range(1, 4), range(4, 7)):
        cols = st.columns(3)
        for col, n in zip(cols, row):
            with col:
                st.image(slides[n], caption=f"{n} / 6", width="stretch")
                st.button("重新渲染", key=f"rerender_{n}", on_click=_rerender, args=(n,))

    st.subheader("IG 貼文說明（caption）")
    st.text_area("caption", key="c_caption", height=260, label_visibility="collapsed")
    cap = ss.get("c_caption", "")
    lim = theme.LIMITS["caption"]
    (st.caption if len(cap) <= lim else st.error)(f"{len(cap):,} / {lim:,} 字元")
    st.button("依目前文案重新組合 caption", on_click=_rebuild_caption)

    comments = {p: ss.get(f"cm_{p}", "") for p in range(0, 7)}
    report = pipeline.run_audit(analysis, draft, comments)
    cap_items = [i for i in report.items if i.field == "caption"]
    if cap_items:
        st.markdown(f'<div style="line-height:1.8">{auditor.highlight_html(cap, cap_items, theme.ALERT)}</div>',
                    unsafe_allow_html=True)

    st.subheader("稽核摘要與下載")
    st.markdown(f"✅ {report.count('ok')}　⚠️ {report.count('whitelist')}　🔴 {report.missing}")
    st.caption("稽核只能證明「數字存在於資料中」，無法判斷數字是否被誤用，仍需人工審稿。")
    can_download = True
    if report.missing > 0:
        st.error(f"還有 {report.missing} 個數字在資料中找不到（見 ④）。")
        can_download = st.checkbox("我已人工確認以上數字", key="confirm_missing")
    from core.exporter import zip_filename

    def build_zip() -> bytes:  # 按下下載時才打包（不在每次重跑時都產生）
        return pipeline.package(analysis, draft, report, slides)[1]

    st.download_button("下載 ZIP", build_zip, file_name=zip_filename(analysis.cfg.topic), mime="application/zip",
                       type="primary", disabled=not can_download, on_click=_mark_downloaded)
    st.caption("ZIP 內含：6 張 PNG、caption.txt、audit_report.md、config.yaml、charts/ 原始圖表")
