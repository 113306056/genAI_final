"""① 上傳資料"""
from __future__ import annotations

import streamlit as st

from core.data_loader import DataLoadError, apply_filters, profile, read_csv
from core.models import FilterSpec

from .state import ss


def _on_upload() -> None:
    f = ss.get("csv_upload")
    if f is None:
        return
    try:
        df, enc = read_csv(f.getvalue(), "auto")
    except DataLoadError as e:
        ss.messages.append(("error", str(e)))
        return
    ss.df, ss.csv_name, ss.csv_encoding = df, f.name, "auto"
    ss.messages.append(("success", f"已讀取 {f.name}（編碼 {enc}）"))
    ss.draft = None
    ss.render_cache = {}


def render() -> None:
    st.file_uploader("上傳 CSV（UTF-8 或 Big5 皆可，上限 50 MB）", type=["csv"], key="csv_upload",
                     on_change=_on_upload, help="Excel 請另存為 CSV。系統會自動偵測編碼與欄位型別。")
    df = ss.df
    if df is None:
        st.info("先上傳一份 CSV，或從上方「載入示範案例」開始。")
        ss.filters_now = ss.filters_df
        return

    c1, c2, c3 = st.columns(3)
    c1.metric("筆數", f"{len(df):,}")
    c2.metric("欄位數", len(df.columns))
    c3.metric("檔名", ss.csv_name or "—")
    st.markdown("**前 20 筆資料**")
    st.dataframe(df.head(20), width="stretch", hide_index=True)
    with st.expander("每欄型別與缺值比例", expanded=False):
        st.dataframe(profile(df), width="stretch", hide_index=True)

    st.markdown("**簡單篩選（選填）**　例如只看曼哈頓：欄位 `neighbourhood_group(行政區)`、條件 `==`、值 `Manhattan`；`in` 可用逗號分隔多個值")
    ss.filters_now = st.data_editor(
        ss.filters_df, key=f"filters_editor_{ss.editor_ver}", num_rows="dynamic", width="stretch", hide_index=True,
        column_config={
            "column": st.column_config.SelectboxColumn("欄位", options=list(df.columns), required=True),
            "op": st.column_config.SelectboxColumn("條件", options=["==", "!=", ">", "<", ">=", "<=", "in"], default="=="),
            "value": st.column_config.TextColumn("值"),
        },
    )
    rows = [r for r in ss.filters_now.to_dict("records") if r.get("column")]
    if rows:
        try:
            n = len(apply_filters(df, [FilterSpec(column=r["column"], op=r.get("op") or "==", value=r.get("value") or "") for r in rows]))
            st.caption(f"篩選後剩 {n:,} 筆")
        except Exception as e:
            st.warning(f"篩選條件有誤：{e}")
