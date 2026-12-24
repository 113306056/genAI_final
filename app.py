"""數據看生活：半自動化數據分析產圖系統（Streamlit 入口，只放 UI）。

執行：streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

from core import config_io, pipeline, theme
from core.config_io import ConfigError
from core.data_loader import DataLoadError, read_csv
from pages_ui import step1_upload, step2_topic, step3_charts, step4_copy_audit, step5_preview_export
from pages_ui.state import EXAMPLES, build_cfg, init, reset, secrets_key, ss

st.set_page_config(page_title="數據看生活｜輪播產圖系統", page_icon="📊", layout="wide")
theme.setup_fonts()
init()


def _inject_local_font() -> None:
    """本機有金萱字型時，網頁介面也改用金萱（從 static/fonts/ 讀取，雲端沒有就維持預設字體）。"""
    if not theme.jinxuan_available():
        return
    faces = "".join(
        f'@font-face{{font-family:"{theme.JINXUAN_FAMILY}";src:url("app/static/fonts/{name}") format("opentype");'
        f"font-weight:{weight};font-display:swap;}}"
        for weight, name in theme.JINXUAN_FILES.items()
        if (theme.LOCAL_FONT_DIR / name).exists()
    )
    family = f'"{theme.JINXUAN_FAMILY}", "Noto Sans TC", "Source Sans Pro", sans-serif'
    # 圖示（Material Symbols）與程式碼區塊保留原本的字體
    rule = (f".stApp, .stApp :not([data-testid='stIconMaterial']):not(.material-symbols-rounded)"
            f":not(code):not(pre):not(kbd) {{font-family:{family} !important;}}")
    st.html(f"<style>{faces}{rule}</style>")


_inject_local_font()


# ------------------------------------------------------------------ callbacks
def _load_example() -> None:
    name = ss.get("example_choice")
    if name not in EXAMPLES:
        return
    path = theme.ROOT / EXAMPLES[name]
    cfg = config_io.load(path)
    df, _ = read_csv(path.parent / cfg.data.file, cfg.data.encoding)
    ss.df, ss.csv_name = df, cfg.data.file
    ss.pending_cfg = cfg
    ss.messages.append(("success", f"已載入示範案例：{name}"))


def _load_yaml() -> None:
    f = ss.get("yaml_upload")
    if f is None:
        return
    try:
        cfg = config_io.from_yaml(f.getvalue())
    except ConfigError as e:
        ss.messages.append(("error", str(e)))
        return
    ss.pending_cfg = cfg
    msg = f"已套用設定檔 {f.name}"
    if ss.df is None:
        msg += "（請在 ① 上傳對應的 CSV：" + cfg.data.file + "）"
    ss.messages.append(("success", msg))


def _reset() -> None:
    reset()


if "pending_cfg" in ss:  # callback 設定的新 cfg，要在 widget 建立前寫入
    init()

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("數據看生活")
    st.caption("一個主題 + 一份 CSV → 6 頁 IG 輪播")
    progress = st.container()
    st.divider()
    st.radio("文案引擎", ["auto", "groq", "gemini", "template"], key="w_engine",
             format_func={"auto": "自動（有 Key 用 AI）", "groq": "Groq", "gemini": "Gemini",
                          "template": "範本（免費）"}.get)
    for prov, label in (("groq", "Groq"), ("gemini", "Gemini")):
        if secrets_key(prov):
            st.caption(f"✅ 部署者已設定 {label} API Key（每次使用最多 {theme.SESSION_GENERATION_LIMIT} 次生成）")
        else:
            st.text_input(f"{label} API Key（選填）", key=f"w_{prov}_key", type="password",
                          help="只存在這次瀏覽，不會寫進任何檔案或 ZIP。")
    st.text_input("語氣", key="w_tone")
    st.divider()
    st.file_uploader("上傳既有 config.yaml（沿用舊設定）", type=["yaml", "yml"], key="yaml_upload", on_change=_load_yaml)
    st.button("重新開始", on_click=_reset)

# ------------------------------------------------------------------ main
st.title("📊 數據看生活：輪播產圖系統")
c1, c2 = st.columns([3, 1])
c1.selectbox("載入示範案例", ["—"] + list(EXAMPLES), key="example_choice", label_visibility="collapsed")
c2.button("載入示範案例", on_click=_load_example, width="stretch")

for level, msg in ss.messages:
    getattr(st, level)(msg)
ss.messages = []

# key 讓目前所在的分頁在按鈕重跑後保持不變
tabs = st.tabs(["① 上傳資料", "② 主題設定", "③ 圖表設定", "④ 文案與稽核", "⑤ 預覽與下載"], key="main_tabs")
with tabs[0]:
    step1_upload.render()

# 先算出篩選後資料，給 ② 即時顯示關鍵數字
filtered = None
if ss.df is not None:
    try:
        from core.data_loader import apply_filters
        from core.models import FilterSpec

        rows = [r for r in ss.get("filters_now").to_dict("records") if r.get("column")] if ss.get("filters_now") is not None else []
        filtered = apply_filters(ss.df, [FilterSpec(column=r["column"], op=r.get("op") or "==", value=r.get("value") or "") for r in rows])
    except (DataLoadError, Exception):
        filtered = ss.df

with tabs[1]:
    step2_topic.render(filtered)

cfg, analysis, cfg_error = None, None, None
try:
    cfg = build_cfg()
except ConfigError as e:
    cfg_error = str(e)
if cfg is not None and ss.df is not None:
    analysis = pipeline.analyze(ss.df, cfg)

with tabs[2]:
    step3_charts.render(cfg, analysis)
with tabs[3]:
    step4_copy_audit.render(analysis)
with tabs[4]:
    step5_preview_export.render(analysis)

# ------------------------------------------------------------------ 資料檢查結果（顯示在頁面頂端的 sidebar 進度下方）
with progress:
    v = analysis.validation if analysis else None
    has_draft = ss.draft is not None
    steps = [
        ("① 資料", ss.df is not None),
        ("② 主題", bool(cfg and cfg.topic and cfg.hook and cfg.scope and cfg.key_number.column and cfg.sources)),
        ("③ 圖表", bool(v and v.ok)),
        ("④ 文案", has_draft),
        ("⑤ 輸出", bool(ss.downloaded)),
    ]
    for name, done in steps:
        st.markdown(f"{'✅' if done else '⬜'} {name}")
    if cfg_error:
        st.error(cfg_error)
    if v is not None:
        with st.expander(f"資料檢查：{len(v.errors)} 個錯誤、{len(v.warnings)} 個警告", expanded=bool(v.errors)):
            for e in v.errors:
                st.error(e)
            for w in v.warnings:
                st.warning(w)
            if v.ok and not v.warnings:
                st.success("全部通過")
