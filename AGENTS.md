# AGENTS.md — 數據看生活：輪播產圖系統

> AI 或新成員修改本專案前，先讀完本文件與 README 第 5–12 節。

## 1. 架構規則
- `core/` 不 import streamlit，必須能被 CLI 與 pytest 單獨使用；`app.py`、`pages_ui/` 只放 UI。
- **設定檔是唯一真相**：網頁表單只產生 `ProjectConfig`；任何一篇都要能用 `config.yaml + CSV` 重現（`python cli.py <config.yaml>`）。
- **LLM 是選配**：預設 Groq，其次 Gemini；沒有網路或 API Key 時，所有流程都要能用範本跑完。
- 新增功能時，同步在 `tests/` 加測試，`python -m pytest` 必須全綠。

## 2. 版型（README 第 7 節）
- 畫布 1080×1350、安全邊界 72 px；頁碼「n / 6」與署名固定在底部。
- 6 頁順序固定：封面 → 背景與關鍵數字 → 主圖 → 對照圖 → 結論 → 來源與方法。
- 字數上限集中在 `core/theme.py` 的 `LIMITS`；過長時先縮字（最小 80%），仍放不下才截斷並警告。

## 3. 配色與字體（README 第 8 節）
- 所有色碼只寫在 `core/theme.py`，其他檔案一律引用常數，不硬寫色碼。
- 封面 #6CACE4 底上的文字一律用深藍 #1B365D，不用白字；新配色需通過 `theme.contrast_ratio ≥ 4.5`。
- 稽核紅 #D64545 只用在網頁，不能出現在輸出圖。
- 字體：repo 內附 `assets/fonts/` 的 Noto Sans TC（SIL OFL），不依賴系統字體。本機若在 `static/fonts/` 放了 jf 金萱，網頁與輪播圖自動改用金萱。
- **商用字體（如金萱）不得進 git、不得放上公開網站**：授權限兩台電腦、不得轉送；`static/fonts/*.otf` 已被 `.gitignore` 排除，`tests/test_charts.py` 會檢查。

## 4. 數字與來源
- 第 2 頁的大數字由 `key_number` 計算，不給 LLM 改。
- 文案中的數字只能來自 `DataFacts`；LLM prompt（`core/copywriter/prompt.py`）必須明確禁止清單以外的數字與自行推算。
- 每張圖必須有 `source`，第 6 頁至少一個來源；示範用或模擬資料必須在 scope 與來源中寫明「示範用／模擬」。
- 不得捏造資料來源或網址；不確定的來源先不寫，交給使用者補。
- 稽核只能證明「數字存在於資料中」，無法判斷誤用 → 下載前的人工確認不可移除。

## 5. 用字
- 繁體中文（台灣用語），語氣輕鬆、口語、不誇大。
- 禁用「一定」「保證」「穩賺」「必漲」等絕對字眼；提到省錢或划算時，同時提醒成本或限制。
- 第 6 頁固定附「AI 協助生成文案，經人工審稿」（範本模式為「文案由範本協助生成，經人工審稿」）。

## 6. 安全
- API Key 只存在當次 session，不寫入任何檔案、ZIP 或 log；`.streamlit/secrets.toml` 與 `.env` 不進版控，也不寫進程式碼或網頁。
- 推送前檢查：`git grep -nE "gsk_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{20,}"` 必須沒有結果。
- 使用部署者 secrets 的 Key 時，每個 session 最多 `SESSION_GENERATION_LIMIT` 次生成。
