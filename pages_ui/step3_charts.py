"""③ 圖表設定"""
from __future__ import annotations

import streamlit as st

from core import config_io
from core.charts import chart_png
from core.data_loader import numeric_columns
from core.models import AGG_LABELS, CHART_LABELS

from .state import NONE, ss

HELP = {
    "line": "折線：X 是時間或有順序的數字（例：距出發天數），看趨勢",
    "bar": "長條：X 是類別（例：航空公司類型），比較大小",
    "scatter": "散佈：X、Y 都是數字，看兩者有沒有關係",
}


def _chart_form(which: str, label: str, analysis) -> None:
    df = ss.df
    cols = list(df.columns)
    st.markdown(f"#### {label}")
    c1, c2, c3 = st.columns(3)
    c1.selectbox("圖表類型", list(CHART_LABELS), key=f"w_{which}_type", format_func=lambda k: CHART_LABELS[k])
    st.caption(HELP[ss.get(f"w_{which}_type", "line")])
    c2.selectbox("X 軸", cols, key=f"w_{which}_x", index=None, placeholder="選欄位")
    c3.selectbox("Y 軸（數字）", numeric_columns(df), key=f"w_{which}_y", index=None, placeholder="選數字欄位")
    c4, c5, c6 = st.columns(3)
    c4.selectbox("分組（選填）", [NONE] + cols, key=f"w_{which}_group")
    c5.selectbox("彙總方式", list(AGG_LABELS), key=f"w_{which}_agg", format_func=lambda k: AGG_LABELS[k],
                 help="同一個 X 有多筆資料時怎麼合併；散佈圖可選「不彙總」")
    c6.text_input("單位（選填）", key=f"w_{which}_unit", placeholder="元")
    st.text_input("圖表標題", key=f"w_{which}_title")
    c7, c8 = st.columns(2)
    c7.text_input("X 軸名稱", key=f"w_{which}_x_label")
    c8.text_input("Y 軸名稱", key=f"w_{which}_y_label")
    st.text_input("來源（必填）", key=f"w_{which}_source", placeholder="例：Google Flights 手動蒐集，2025/09–11")

    cd = analysis.charts.get(which) if analysis is not None and analysis.ok else None
    if cd is not None:
        st.image(chart_png(cd, which, title=True), width="stretch")
        for n in cd.notes:
            st.caption(f"⚠️ {n}")
    else:
        st.caption("選好 X、Y 並通過資料檢查後，這裡會顯示預覽。")


def render(cfg, analysis) -> None:
    if ss.df is None:
        st.info("請先上傳資料。")
        return
    left, right = st.columns(2, gap="large")
    with left:
        _chart_form("main", "主圖（第 3 頁）", analysis)
    with right:
        _chart_form("compare", "對照圖（第 4 頁）", analysis)

    if cfg is not None:
        yml = config_io.to_yaml(cfg)
        with st.expander("查看產生的 YAML 設定檔"):
            st.code(yml, language="yaml")
        st.download_button("下載 config.yaml", yml.encode("utf-8"), file_name="config.yaml", mime="text/yaml")
