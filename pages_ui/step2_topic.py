"""② 主題設定"""
from __future__ import annotations

import streamlit as st

from core import theme
from core.charts import fmt_num
from core.data_loader import numeric_columns
from core.facts import aggregate
from core.models import AGG_LABELS

from .state import ss


def _counter(key: str, limit: int) -> None:
    n = len(ss.get(key, "") or "")
    (st.caption if n <= limit else st.warning)(f"{n} / {limit} 字")


def render(filtered) -> None:
    df = ss.df
    st.text_input("主題", key="w_topic", placeholder="例：紐約 Airbnb 房東營收", help="會出現在封面副標與 hashtag")
    _counter("w_topic", theme.LIMITS["topic"])
    st.text_input("鉤子（封面大字）", key="w_hook", placeholder="例：在紐約當房東，誰賺比較多？", help="一句讓人想往右滑的問題")
    _counter("w_hook", theme.LIMITS["hook"])
    st.text_input("資料範圍", key="w_scope", placeholder="例：2019 年紐約市 Airbnb 房源隨機抽樣",
                  help="讀者需要知道數字適用在哪裡（必填）")
    st.text_area("方法說明（第 6 頁，選填；留空會自動產生）", key="w_method", height=80,
                 placeholder="例：從 Kaggle 資料集隨機抽樣 5000 筆，依行政區計算中位數")
    _counter("w_method", theme.LIMITS["method"])
    st.text_input("署名", key="w_author")

    st.subheader("關鍵數字（第 2 頁）")
    if df is None:
        st.info("上傳資料後才能選欄位。")
    else:
        c1, c2, c3, c4 = st.columns([2, 1.3, 2, 1])
        nums = numeric_columns(df)
        c1.selectbox("欄位", nums, key="w_kn_col", index=None, placeholder="選數字欄位")
        c2.selectbox("彙總方式", list(k for k in AGG_LABELS if k != "none"), key="w_kn_agg",
                     format_func=lambda k: AGG_LABELS[k])
        c3.text_input("標籤", key="w_kn_label", placeholder="例：推估年營收中位數")
        c4.text_input("單位", key="w_kn_unit", placeholder="元")
        col = ss.get("w_kn_col")
        if col and filtered is not None and col in filtered.columns:
            v = aggregate(filtered[col], ss.get("w_kn_agg", "median"))
            st.metric(ss.get("w_kn_label") or col, f"{fmt_num(v)} {ss.get('w_kn_unit', '')}")

    st.subheader("結論建議（第 5 頁，1–3 條，可留空讓系統建議）")
    for i in range(3):
        st.text_input(f"第 {i + 1} 條", key=f"w_take_{i}", label_visibility="collapsed",
                      placeholder=f"第 {i + 1} 條（≤ {theme.LIMITS['takeaway']} 字）")
    st.caption("你寫的數字會被視為「使用者自己寫的數字」（稽核標灰色），請自行確認正確。")

    st.subheader("資料來源（第 6 頁，至少 1 筆）")
    ss.sources_now = st.data_editor(
        ss.sources_df, key=f"sources_editor_{ss.editor_ver}", num_rows="dynamic", width="stretch", hide_index=True,
        column_config={"name": st.column_config.TextColumn("名稱", required=True),
                       "url": st.column_config.TextColumn("網址")},
    )
