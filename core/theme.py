"""色票、字體、尺寸常數：全專案唯一的樣式來源（README 第 7、8 節）。"""
from __future__ import annotations

from pathlib import Path

# ---- 色票（Pantone 284C 色系） ----
PRIMARY = "#6CACE4"   # Pantone 284C：封面底色、主資料系列、標題底線
NAVY = "#1B365D"      # 主色深：內文、大數字、座標軸文字
MIST = "#DCEBF8"      # 主色淺：內頁卡片底
CORAL = "#F28C38"     # 強調：對照系列、重點標記、「往右滑」
SLATE = "#6B7785"     # 中性：來源文字、次要資訊、網格線
PAPER = "#FAFCFE"     # 內頁底色
ALERT = "#D64545"     # 稽核警示：只用在網頁，不會出現在輸出圖

# 圖表多系列順序；超過 5 系列時，前 4 個保留，其餘併為灰色「其他」
SERIES = [PRIMARY, CORAL, NAVY, "#9BB8D3", SLATE]
MAX_SERIES = 5
OTHER_LABEL = "其他"

# ---- 畫布 ----
PAGE_W, PAGE_H = 1080, 1350   # IG 4:5
DPI = 100
MARGIN = 72                   # 安全邊界
MIN_FONT_SCALE = 0.8          # 文字過長時最多縮到原字級 80%

# ---- 字數上限（README 第 7 節） ----
LIMITS = {
    "topic": 20,
    "hook": 16,
    "cover_title": 16,
    "cover_sub": 24,
    "context": 80,
    "main_insight": 50,
    "compare_insight": 50,
    "takeaway": 30,
    "method": 100,
    "caption": 2200,
}

# 長條圖類別上限：超過 BAR_MAX_CATEGORIES 時自動取前 BAR_TOP_N 名
BAR_MAX_CATEGORIES = 12
BAR_TOP_N = 10
MIN_ROWS = 5
MISSING_WARN_RATIO = 0.2

# ---- LLM 設定（集中在這裡，模型下架時只改這幾行；部署時也可用 secrets 覆寫） ----
# Groq：免費額度可用；2026-12 以 API 的 /models 清單確認可用模型
GROQ_MODEL = "openai/gpt-oss-120b"
# Gemini：使用 Google 的「最新 Flash」別名
GEMINI_MODEL = "gemini-flash-latest"
LLM_TIMEOUT_SEC = 20
LLM_RETRIES = 1
LLM_MAX_WAIT_SEC = 10  # 遇到每分鐘額度限制時，最多等幾秒再重試
GEMINI_TIMEOUT_SEC = LLM_TIMEOUT_SEC  # 舊名稱，保留相容
SESSION_GENERATION_LIMIT = 20  # 使用部署者 secrets 裡的 key 時，每個 session 最多生成次數

# ---- 字體 ----
# 預設：repo 內附的 Noto Sans TC（SIL OFL，可隨專案散佈，雲端也用這套）。
# 本機若在 static/fonts/ 放了有授權的 jf 金萱，網頁介面與輪播圖會自動改用金萱；
# 金萱的授權不允許散佈，所以字型檔已被 .gitignore 排除（見 static/fonts/README.md）。
# 設定環境變數 DATALIFE_FONT=noto 可強制改回 Noto。
ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"
FONT_FILES = ["NotoSansTC-Regular.otf", "NotoSansTC-Bold.otf"]
FONT_FAMILY = "Noto Sans TC"  # 內附備援字體

LOCAL_FONT_DIR = ROOT / "static" / "fonts"
JINXUAN_FAMILY = "jf-jinxuan"
JINXUAN_FILES = {400: "jf-jinxuan-regular.otf", 500: "jf-jinxuan-medium.otf", 700: "jf-jinxuan-bold.otf"}

_fonts_ready = False
_active_family = FONT_FAMILY


def jinxuan_available() -> bool:
    import os

    if os.environ.get("DATALIFE_FONT", "").lower() == "noto":
        return False
    return all((LOCAL_FONT_DIR / f).exists() for f in (JINXUAN_FILES[400], JINXUAN_FILES[700]))


def active_font_family() -> str:
    """目前輪播圖使用的字體名稱（金萱或 Noto Sans TC）。"""
    setup_fonts()
    return _active_family


def setup_fonts() -> bool:
    """把字型檔載入 matplotlib（不依賴系統安裝）。回傳內附 Noto 是否載入成功。

    字體順序：金萱（本機有才用）→ Noto Sans TC。matplotlib 會逐字備援，
    金萱缺的符號（例如 ✓）自動用 Noto 補上。
    """
    global _fonts_ready, _active_family
    if _fonts_ready:
        return True
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import font_manager

    loaded = 0
    for name in FONT_FILES:
        path = FONT_DIR / name
        if path.exists():
            font_manager.fontManager.addfont(str(path))
            loaded += 1
    families = [FONT_FAMILY, "sans-serif"]
    if jinxuan_available():
        for name in JINXUAN_FILES.values():
            path = LOCAL_FONT_DIR / name
            if path.exists():
                font_manager.fontManager.addfont(str(path))
        families = [JINXUAN_FAMILY] + families
        _active_family = JINXUAN_FAMILY
    matplotlib.rcParams["font.family"] = families
    matplotlib.rcParams["axes.unicode_minus"] = False
    _fonts_ready = loaded == len(FONT_FILES)
    return _fonts_ready


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG 對比值，用來確認文字配色 ≥ 4.5:1。"""

    def lum(hex_color: str) -> float:
        h = hex_color.lstrip("#")
        rgb = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    a, b = sorted([lum(fg), lum(bg)], reverse=True)
    return (a + 0.05) / (b + 0.05)
