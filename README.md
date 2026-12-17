# 數據看生活：半自動化數據分析產圖系統

> **文件狀態：v0.2，M1–M4 已實作**（核心流程、文案與稽核、頁面渲染與匯出、Streamlit 介面）。
> 下方第 1–19 節是原本審閱通過的開發規格（LLM 與示範案例的調整見「與規格的差異」）；M5（雲端部署）、M6（使用者測試、改寫成正式使用說明）待完成。

## 快速開始

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt                      # 含 pytest；雲端只裝 requirements.txt
streamlit run app.py                                     # 網頁版：上方「載入示範案例」即可走完整流程
python cli.py examples/airbnb_nyc/config_revenue.yaml    # CLI：輸出到 outputs/，含完整 ZIP
python -m pytest                                         # 單元與情境測試
```

- **AI 文案（選用）**：預設用 Groq（免費額度）。本機把 key 放在 `.streamlit/secrets.toml`（網頁）或 `.env`（CLI），兩個檔案都已被 `.gitignore` 排除；格式見 `.streamlit/secrets.toml.example`。也可以在網頁 sidebar 直接貼 key。沒有 key 時用範本模式，一樣能跑完。
- **示範案例**：兩篇都用同一份清理後的 NYC Airbnb 資料（Kaggle AB_NYC_2019，排除價格為 0 的房源，加上年營收等推估欄位），抽樣 5,000 筆放在 `examples/airbnb_nyc/`：
  - `config.yaml`：紐約住哪一區最划算？（每晚房價）
  - `config_revenue.yaml`：在紐約當房東，誰賺比較多？（推估年營收）
  - 換一份設定檔就出一篇新的，證明「不需改程式碼」。抽樣方式與推估公式見 `examples/airbnb_nyc/prepare_sample.py`。
- **部署**：見 [docs/deploy_streamlit_cloud.md](docs/deploy_streamlit_cloud.md)。

### 與規格的差異（實作時的決定）

| 項目 | 規格 | 實作 |
| --- | --- | --- |
| LLM | Gemini | **Groq 為主**（`openai/gpt-oss-120b`，JSON Schema 結構化輸出），Gemini 保留為第二選項；`auto` 時依序 Groq → Gemini → 範本 |
| 示範案例 | 機票迷思 + NYC Airbnb | 改為兩篇 NYC Airbnb（房價、房東營收），使用者提供的清理後資料 |
| Python 版本 | 3.11 | 本機以 3.12 開發測試；程式碼相容 3.11，部署時選 3.11 |
| 字型檔 | `NotoSansTC-*.ttf` | Noto CJK 官方的 `NotoSansTC-Regular/Bold.otf`（附 OFL 授權） |
| 模型名稱 | 實作時確認 | 集中在 `core/theme.py`（`GROQ_MODEL`、`GEMINI_MODEL`），可用 secrets 的 `GROQ_MODEL`／`GEMINI_MODEL` 覆寫 |
| 圖表設定 | — | 每張圖多一個選填欄位 `unit`（文案與長條標籤用） |
| HTML + Playwright 渲染器 | 選用 | 尚未實作，目前只有 matplotlib 渲染器 |

--- | --- | --- |
| Python 版本 | 3.11 | 本機以 3.12 開發測試；程式碼相容 3.11，部署時仍選 3.11 |
| 字型檔 | `NotoSansTC-*.ttf` | 用 Noto CJK 官方的 `NotoSansTC-Regular/Bold.otf`（matplotlib 可直接載入，附 OFL 授權） |
| Gemini 模型 | 實作時確認 | `core/theme.py` 的 `GEMINI_MODEL = "gemini-flash-latest"`（官方最新 Flash 別名），可用 secrets 的 `GEMINI_MODEL` 覆寫 |
| 圖表設定 | — | 每張圖多一個選填欄位 `unit`（文案與長條標籤用） |
| HTML + Playwright 渲染器 | 選用 | 尚未實作（規格列為「有餘力再做」），目前只有 matplotlib 渲染器 |

---

## 目錄

1. [專案目標與使用者](#1-專案目標與使用者)
2. [功能範圍（MVP）](#2-功能範圍mvp)
3. [系統架構](#3-系統架構)
4. [資料流程](#4-資料流程)
5. [專案目錄與模組](#5-專案目錄與模組)
6. [設定檔規格（YAML Schema）](#6-設定檔規格yaml-schema)
7. [6 頁輪播版型規格](#7-6-頁輪播版型規格)
8. [視覺規範：Pantone 284C 色系與字體](#8-視覺規範pantone-284c-色系與字體)
9. [網頁介面（UI 畫面）](#9-網頁介面ui-畫面)
10. [文案生成：Gemini 與範本備援](#10-文案生成gemini-與範本備援)
11. [數字稽核](#11-數字稽核)
12. [輸出：一鍵下載 ZIP](#12-輸出一鍵下載-zip)
13. [技術堆疊](#13-技術堆疊)
14. [部署到 Streamlit Community Cloud](#14-部署到-streamlit-community-cloud)
15. [測試計畫](#15-測試計畫)
16. [示範案例](#16-示範案例)
17. [風險與備案](#17-風險與備案)
18. [開發時程（里程碑）](#18-開發時程里程碑)
19. [對應評分標準](#19-對應評分標準)

---

## 1. 專案目標與使用者

### 要解決的問題

資料分析社團「數據看生活」系列，每一篇貼文都要重複做：整理資料 → 畫圖 → 寫文案 → 核對數字與來源 → 排版成 IG 輪播。實際做過機票主題後發現，最花時間的不是想法，而是**反覆調整格式與核對每個數字的來源**。

### 目標

給系統「一個主題 + 一份 CSV」，在網頁上點幾下，就產出一組 **6 頁、1080×1350 的 IG 輪播圖**，附上 IG 貼文說明、數字稽核報告與設定檔，讓人把時間留給選題與判斷。

### 目標使用者

| 使用者 | 特性 | 設計上的對應 |
| --- | --- | --- |
| 社團行銷幹部（主要） | 不會寫程式，會用 Excel/Google 試算表 | 全部操作在網頁完成，用下拉選單選欄位，不需手寫 YAML |
| 下一屆交接幹部 | 第一次接觸系統 | 每個欄位有說明文字與範例；附兩個示範案例可直接載入 |
| 開發者（本人） | 會 Python | 可直接編輯 YAML、用 CLI 批次產出 |

### 成功標準

- 不會寫程式的人，第一次使用在 **15 分鐘內**產出一組可審稿的 6 頁輪播。
- 換一份 CSV 與主題設定，就能產出新的一篇，**不需改程式碼**。
- 文案中每個數字都經過稽核；資料表中找不到的數字一定會被標示。
- **零成本可用**：沒有 API Key 時，系統仍能用範本產出完整文案。

---

## 2. 功能範圍（MVP）

### 必做（期末前完成）

- [ ] 網頁上傳 CSV，預覽前 20 筆與欄位型別
- [ ] 表單填寫主題、鉤子（hook）、資料範圍、結論建議、來源
- [ ] 下拉選單選擇 X / Y / 分組欄位與圖表類型（折線 / 長條 / 散佈）
- [ ] 系統自動產生 YAML 設定檔（可預覽、可下載、可再上傳沿用）
- [ ] 資料檢查（缺欄位、缺來源、缺範圍時擋下並說明原因）
- [ ] matplotlib 產生主圖與對照圖，套用 Pantone 284C 色系
- [ ] 文案生成：有 Gemini Key 用 Gemini，沒有就用範本 + 統計數字
- [ ] 數字稽核：文案數字逐一比對資料，找不到的標紅
- [ ] 網頁上直接編輯每頁文案、加註解，修改後單頁或全部重新產圖
- [ ] 6 頁 PNG（1080×1350）預覽
- [ ] 一鍵下載 ZIP（6 張 PNG + IG caption + 稽核報告 + 設定檔）
- [ ] 部署到 Streamlit Community Cloud，可用網址直接開啟
- [ ] 兩個完整示範案例：機票迷思、NYC Airbnb

### 不做（列為延伸）

- 自動發佈到 Instagram
- 圖表類型以外的視覺（地圖、熱力圖、圓餅圖）
- 多人帳號、雲端儲存歷史專案
- 自動排程

---

## 3. 系統架構

```
┌──────────────────────── Streamlit 網頁（app.py） ────────────────────────┐
│  ① 上傳資料   ② 主題設定   ③ 圖表設定   ④ 文案與稽核   ⑤ 預覽與下載      │
└───────┬───────────┬────────────┬─────────────┬───────────────┬──────────┘
        │           │            │             │               │
        ▼           ▼            ▼             ▼               ▼
   data_loader  config_builder  charts     copywriter       renderer
   validator    (→ YAML)        (mpl)     ├ gemini         ├ mpl_page（預設）
                                          └ template       └ html_page（選用）
                                              │
                                              ▼
                                           auditor ──→ 稽核報告
                                                          │
                                                          ▼
                                                      exporter（ZIP）
```

### 設計原則

1. **核心邏輯與介面分離**：`core/` 內的模組不 import streamlit，可單獨測試，也可以用 CLI 跑。
2. **設定檔是唯一真相**：網頁表單只是「產生 YAML 的介面」；任何一篇都能用 YAML + CSV 完整重現。
3. **LLM 是選配**：所有流程在沒有網路、沒有 API Key 時都要能跑完。
4. **人工審稿是必經步驟**：稽核有紅字時，下載按鈕旁會顯示警告（不強制擋下，但需勾選「我已確認」）。

---

## 4. 資料流程

| 步驟 | 類型 | 輸入 | 輸出 | 失敗時 |
| --- | --- | --- | --- | --- |
| 1. 上傳 CSV | 人工 | CSV 檔（UTF-8 / Big5 自動偵測） | `pandas.DataFrame` | 顯示編碼或格式錯誤 |
| 2. 填寫設定 | 人工 | 表單 | `ProjectConfig`（記憶體）+ YAML | 必填欄位未填則按鈕不可按 |
| 3. 資料檢查 | 自動 | DataFrame + Config | `ValidationResult` | 列出錯誤清單，停止後續步驟 |
| 4. 統計摘要 | 自動 | DataFrame + Config | `DataFacts`（數字清單 + 描述統計） | — |
| 5. 圖表生成 | 自動 | DataFrame + Config | 主圖、對照圖（PNG bytes） | 欄位型別不符時提示改選 |
| 6. 文案生成 | LLM / 範本 | `DataFacts` + Config | `CopyDraft`（6 頁文案 + caption） | Gemini 失敗自動改用範本 |
| 7. 數字稽核 | 自動 | `CopyDraft` + `DataFacts` | `AuditReport` | — |
| 8. 人工修改 | 人工 | 網頁編輯區 | 更新後 `CopyDraft` | 修改後自動重新稽核 |
| 9. 頁面渲染 | 自動 | 圖表 + 文案 + 樣式 | 6 張 1080×1350 PNG | 文字過長時自動縮字並警告 |
| 10. 匯出 | 自動 | 全部產物 | ZIP | — |

所有中間結果存在 `st.session_state`，使用者改了某一步，只重算之後受影響的步驟。

---

## 5. 專案目錄與模組

```
data-life-carousel/
├── app.py                     # Streamlit 入口，只放 UI
├── pages_ui/                  # 各步驟的 UI 區塊（函式，不是 Streamlit 多頁）
│   ├── step1_upload.py
│   ├── step2_topic.py
│   ├── step3_charts.py
│   ├── step4_copy_audit.py
│   └── step5_preview_export.py
├── core/                      # 核心邏輯，不依賴 streamlit
│   ├── models.py              # dataclass / pydantic：ProjectConfig、DataFacts、CopyDraft、AuditReport
│   ├── data_loader.py         # 讀 CSV、偵測編碼、推斷欄位型別
│   ├── validator.py           # 資料檢查規則
│   ├── config_io.py           # Config ↔ YAML
│   ├── facts.py               # 從資料算出可引用的數字（DataFacts）
│   ├── charts.py              # matplotlib 折線 / 長條 / 散佈
│   ├── copywriter/
│   │   ├── base.py            # 介面：generate(facts, config) -> CopyDraft
│   │   ├── gemini.py          # Gemini 實作
│   │   └── template.py        # 範本實作（零成本）
│   ├── auditor.py             # 數字擷取與比對
│   ├── render/
│   │   ├── mpl_page.py        # 用 matplotlib 畫整頁（預設，雲端穩定）
│   │   └── html_page.py       # Jinja2 HTML + Playwright 截圖（選用，本機）
│   ├── theme.py               # 色票、字體、尺寸常數（唯一樣式來源）
│   └── exporter.py            # 打包 ZIP
├── templates/
│   ├── copy_templates.yaml    # 範本文案句型
│   └── page.html.j2           # HTML 版型（選用渲染器）
├── assets/
│   ├── fonts/NotoSansTC-*.ttf # 內建字體（見第 8 節）
│   └── logo.png               # 社團 logo（選用）
├── examples/
│   ├── flights/               # 機票迷思：config.yaml + flights.csv
│   └── airbnb_nyc/            # NYC Airbnb：config.yaml + airbnb_nyc_sample.csv
├── cli.py                     # python cli.py examples/flights/config.yaml
├── tests/
├── AGENTS.md                  # 版型、配色、來源、用字規則（沿用作業九做法）
├── requirements.txt
├── packages.txt               # Streamlit Cloud 系統套件（若需要）
└── .streamlit/
    ├── config.toml            # 網頁主題色（284C）
    └── secrets.toml.example   # GEMINI_API_KEY 範例（不進版控）
```

---

## 6. 設定檔規格（YAML Schema）

網頁表單產生的 YAML 長這樣（使用者不需要手寫，但可以下載、修改、再上傳）：

```yaml
version: 1
topic: 機票購買迷思              # 必填，≤ 20 字
hook: 越早買越便宜？              # 必填，封面大字，≤ 16 字
scope: 以台灣出發、台灣購買為例    # 必填，資料範圍說明
author: 數據看生活                # 選填，頁尾署名
data:
  file: flights.csv              # 上傳的檔名
  encoding: auto                 # auto / utf-8 / big5
  filters:                       # 選填，簡單篩選
    - column: origin
      op: "=="                   # == != > < >= <= in
      value: TPE
key_number:                      # 第 2 頁的關鍵數字
  column: price
  agg: median                    # mean / median / min / max / count / sum
  label: 來回機票價格中位數
  unit: 元
charts:
  main:                          # 第 3 頁
    type: line                   # line / bar / scatter
    x: days_before_departure
    y: price
    agg: median                  # 同一 x 有多筆時的彙總方式；scatter 可為 none
    title: 出發前幾天買，價格怎麼變？
    x_label: 距出發天數
    y_label: 價格（元）
    source: Google Flights 手動蒐集，2025/09–11
  compare:                       # 第 4 頁
    type: bar
    x: airline_type
    y: price
    group: null                  # 選填，分組欄位（產生多條線 / 分組長條）
    agg: median
    title: 廉航 vs 傳統航空
    source: 同上
takeaway:                        # 第 5 頁，1–3 條
  - 出發前 4–8 週是價格低點，不是越早越好
  - 先比較廉航與傳統航空的含行李總價
sources:                         # 第 6 頁，至少 1 條
  - name: Google Flights
    url: https://www.google.com/travel/flights
method: 每週固定時間查詢 5 條航線，共 1,240 筆報價   # 第 6 頁方法說明
copy:
  engine: auto                   # auto（有 key 用 gemini）/ gemini / template
  tone: 輕鬆、口語、不誇大
```

### 驗證規則（`validator.py`）

| 規則 | 等級 | 訊息範例 |
| --- | --- | --- |
| `topic`、`hook`、`scope` 未填 | 錯誤 | 「請填寫資料範圍，讀者需要知道數字適用在哪裡」 |
| `charts.*.x/y` 不在 CSV 欄位中 | 錯誤 | 「找不到欄位 price，請重新選擇」 |
| `y` 不是數值欄位（line / bar / scatter） | 錯誤 | 「Y 軸需要數字欄位，price 目前是文字」 |
| 每張圖沒有 `source` | 錯誤 | 「主圖缺少來源」 |
| `sources` 為空 | 錯誤 | 「第 6 頁至少需要一個資料來源」 |
| 篩選後資料 < 5 筆 | 錯誤 | 「篩選後只剩 3 筆，無法畫圖」 |
| 篩選後 x 類別 > 12（bar） | 警告 | 「類別太多，建議改用前 10 名」→ 自動取前 10 |
| 數值欄缺值比例 > 20% | 警告 | 「price 有 25% 空值，已排除」 |
| `hook` > 16 字 | 警告 | 「封面字太長可能被縮小」 |

---

## 7. 6 頁輪播版型規格

畫布：**1080 × 1350 px**（IG 4:5），安全邊界四周 72 px，頁碼與署名固定在底部。

| 頁 | 名稱 | 版面內容 | 文案欄位與字數上限 |
| --- | --- | --- | --- |
| 1 | 封面 | 主色 284C 滿版底、超大 hook、副標 topic、「往右滑 →」 | `cover_title`（=hook）、`cover_sub` ≤ 24 字 |
| 2 | 背景與關鍵數字 | 上方背景說明；中央超大關鍵數字 + 單位 + 標籤 | `context` ≤ 80 字；數字由 `key_number` 計算，不給 LLM 改 |
| 3 | 主圖表 | 標題、圖表（約佔 60% 高度）、一句重點、圖下來源 | `main_insight` ≤ 50 字 |
| 4 | 對照圖表 | 同第 3 頁版型 | `compare_insight` ≤ 50 字 |
| 5 | 結論與建議 | 1–3 個編號卡片，每張一條 takeaway | `takeaways[]` 每條 ≤ 30 字 |
| 6 | 來源與方法 | 資料範圍、方法、來源清單（含網址）、製作署名、「AI 協助生成文案，經人工審稿」聲明 | `method` ≤ 100 字；來源由設定檔帶入 |

**IG caption**：≤ 2,200 字元（IG 上限），結構為「一句鉤子 → 3 個重點 → 資料範圍 → 來源 → hashtag（3–8 個）」。

文字過長時：先自動縮字（最小到原字級 80%），仍放不下則截斷並在網頁顯示黃色警告。

---

## 8. 視覺規範：Pantone 284C 色系與字體

### 色票（`core/theme.py` 是唯一來源）

Pantone 284C 的 sRGB 近似值為 **#6CACE4**（不同轉換表會有些微差異，以此值為準）。以它為主色，搭配深藍做文字與強調、暖橘做對比（藍的互補色），中性灰做次要資訊。

| 角色 | 名稱 | HEX | 用途 |
| --- | --- | --- | --- |
| 主色 | Pantone 284C | `#6CACE4` | 封面底色、主資料系列、標題底線 |
| 主色深 | Deep Navy | `#1B365D` | 內文、大數字、座標軸文字（與白底對比足夠） |
| 主色淺 | Sky Mist | `#DCEBF8` | 內頁背景區塊、卡片底 |
| 強調 | Warm Coral | `#F28C38` | 對照系列、重點標記、「往右滑」 |
| 中性 | Slate Gray | `#6B7785` | 來源文字、次要資訊、網格線（50% 透明） |
| 背景 | Paper White | `#FAFCFE` | 內頁底色 |
| 稽核警示 | Alert Red | `#D64545` | 僅用於網頁稽核標示，**不會出現在輸出圖** |

圖表多系列順序：`#6CACE4` → `#F28C38` → `#1B365D` → `#9BB8D3` → `#6B7785`（最多 5 系列，超過時其餘併為灰色「其他」）。

> 注意：白字放在 #6CACE4 上對比不足，封面主色底上的文字一律用 **#1B365D 深藍**，不用白字。實作時用對比檢查工具確認 ≥ 4.5:1。

### 字體

| 用途 | 字體 | 授權 |
| --- | --- | --- |
| 中文標題 | Noto Sans TC Bold | SIL OFL，可隨專案散佈 |
| 中文內文 | Noto Sans TC Regular | 同上 |
| 數字 / 英文 | 同上（Noto Sans TC 內含拉丁字形，避免中英字體混搭不一致） | — |

**Streamlit Cloud 上的做法**：雲端主機預設沒有中文字體，matplotlib 會顯示方框。因此**把字型檔直接放進 `assets/fonts/`**，啟動時用 `matplotlib.font_manager.fontManager.addfont()` 載入，不依賴系統安裝。這比用 `packages.txt` 安裝 `fonts-noto-cjk` 更可靠（檔案也較小，只放 TC 的 Regular/Bold 兩個字重）。

---

## 9. 網頁介面（UI 畫面）

單頁式流程，左側 sidebar 顯示步驟進度與設定；主區塊依步驟展開。頂部有「載入示範案例」下拉選單（機票 / Airbnb）。

### Sidebar

- 步驟進度：① 資料 ② 主題 ③ 圖表 ④ 文案 ⑤ 輸出（完成打勾）
- 文案引擎：`自動` / `Gemini` / `範本（免費）`
- Gemini API Key 輸入框（type=password；若部署時已設定 secrets 則顯示「已設定」）
- 上傳既有 `config.yaml`（沿用舊設定）
- 「重新開始」按鈕

### ① 上傳資料

- `st.file_uploader`（CSV，上限 50 MB）
- 顯示：筆數、欄位數、前 20 筆 `st.dataframe`、每欄型別與缺值比例
- 選填：簡單篩選（欄位 + 條件 + 值），可加多條

### ② 主題設定

- 文字輸入：主題、鉤子（即時顯示字數 / 上限）、資料範圍、方法說明
- 關鍵數字：選欄位 + 彙總方式 + 標籤 + 單位 → 即時顯示算出來的值
- 結論建議：1–3 條（可留空讓 AI 建議，建議內容一樣會經過稽核）
- 資料來源：可新增多列（名稱 + 網址）

### ③ 圖表設定

- 主圖 / 對照圖各一組：圖表類型（折線 / 長條 / 散佈，附小圖示說明何時用）、X、Y、分組、彙總方式、標題、來源
- 選完立即顯示圖表預覽（套用正式色系）
- 「查看產生的 YAML」展開區 + 下載按鈕

### ④ 文案與稽核

- 按鈕「產生文案」→ 顯示使用的引擎（Gemini / 範本）
- 每頁一個可編輯文字框，旁邊顯示：
  - 字數 / 上限
  - 稽核結果：✅ 數字都能在資料中找到 / 🔴 列出找不到的數字（文字中以紅底標示）
  - 註解欄（審稿者備註，會寫入稽核報告）
- 每頁有「重新生成這一頁文案」按鈕；全頁有「全部重新生成」
- 修改文字後自動重新稽核

### ⑤ 預覽與下載

- 6 頁縮圖並排（3×2），點擊放大
- 每頁「重新渲染」按鈕（改完文案只重畫該頁）
- IG caption 預覽（可編輯、有字元數）
- 稽核摘要：紅字數量；若 > 0，需勾選「我已人工確認以上數字」才能下載
- **「下載 ZIP」**按鈕

---

## 10. 文案生成：Gemini 與範本備援

### 引擎選擇邏輯

```
engine == "template"                     → 範本
engine == "gemini" 且有 key               → Gemini
engine == "auto"   且有 key               → Gemini
其他情況，或 Gemini 呼叫失敗 / 逾時 / 超額 → 範本（並在畫面顯示原因）
```

API Key 來源優先順序：sidebar 輸入 > `st.secrets["GEMINI_API_KEY"]` > 無。Key 只存在當次 session，不寫入任何檔案或 ZIP。

### Gemini 實作（`copywriter/gemini.py`）

- 套件：`google-genai`（Google 官方 Python SDK）
- 模型：預設使用 Gemini 的 Flash 等級模型（免費額度可用），模型名稱寫在 `theme.py` 旁的設定常數，實作時依 [Google 官方額度頁](https://ai.google.dev/gemini-api/docs/rate-limits) 確認當下可用的免費模型再填入
- 一篇貼文只呼叫 **1 次**（一次產生 6 頁 + caption），單頁重新生成時另外呼叫 1 次 → 免費額度內綽綽有餘，成本為 0
- 要求 JSON 輸出（`response_mime_type="application/json"` + schema），直接解析成 `CopyDraft`
- Prompt 要點：
  - 只提供 `DataFacts`（已算好的數字清單），**明確禁止使用清單以外的數字**
  - 帶入字數上限、語氣、資料範圍
  - 要求在每個數字後不加任何自行推算（例如不要自己算百分比）；需要的百分比由 `facts.py` 事先算好
- 逾時 20 秒、失敗重試 1 次，仍失敗則改用範本

### 範本實作（`copywriter/template.py`，零成本）

由 `facts.py` 算出的統計值填入 `templates/copy_templates.yaml` 的句型，每個欄位準備 3–5 種句型隨機挑選（可固定 seed 重現）。例如：

| 情況（自動判斷） | 句型 |
| --- | --- |
| 折線、末段比首段低 | 「{x_label}從 {x_start} 到 {x_end}，{y_label}從 {y_start} 降到 {y_end}，少了 {pct_change}。」 |
| 折線、有明顯低點 | 「最低點出現在 {x_min}，{y_label}約 {y_min}{unit}。」 |
| 長條比較 | 「{top_cat} 的 {y_label} 最高（{top_val}{unit}），是 {bottom_cat} 的 {ratio} 倍。」 |
| 散佈 | 「{x_label}和 {y_label} 呈{strength}{direction}相關（r = {r}）。」 |

範本文案的數字全部來自 `DataFacts`，所以稽核必定通過；品質較制式，由使用者在網頁上潤飾。

### `DataFacts` 包含哪些數字

- 關鍵數字（依設定）
- 每張圖：每個點 / 每根長條的值、最大、最小、首尾值、變化量與變化百分比、類別比值
- 散佈圖：相關係數、樣本數
- 資料筆數、日期範圍（若有日期欄）

每個數字保留原始值與「常見寫法」（四捨五入到整數、1 位小數、加千分位、萬元換算），供稽核比對。

---

## 11. 數字稽核

### 擷取（`auditor.py`）

用正規表示式從文案擷取所有數字，支援：

- 整數、小數、千分位：`1,240`、`3.5`
- 百分比：`25%`、`25 %`、`百分之二十五`（中文數字轉換）
- 中文單位：`1.2 萬`、`3 千`、`兩倍`
- 範圍：`4–8 週` → 拆成 4 與 8

### 比對

| 結果 | 條件 | 顯示 |
| --- | --- | --- |
| ✅ 吻合 | 與 `DataFacts` 某值相符（容許四捨五入誤差：相對誤差 ≤ 0.5% 或位數截斷一致） | 綠色，滑過顯示對應的資料來源（哪張圖、哪個值） |
| ⚠️ 白名單 | 屬於頁碼、年份範圍內的年份、設定檔裡使用者自己寫的數字（例如 scope、takeaway） | 灰色 |
| 🔴 找不到 | 以上皆非 | 紅底，必須人工處理 |

### 稽核報告（`audit_report.md`，放進 ZIP）

```markdown
# 數字稽核報告
主題：機票購買迷思　產生時間：2026-12-20 14:03　文案引擎：gemini
總計 14 個數字：✅ 12　⚠️ 1　🔴 1

| 頁 | 數字 | 原文片段 | 結果 | 對應資料 / 審稿註解 |
| 2 | 8,450 | 「中位數約 8,450 元」 | ✅ | key_number: price median = 8450.0 |
| 3 | 30% | 「便宜了 30%」 | 🔴 | 審稿註解：改為 27%（已修正） |
```

### 已知限制（寫進報告與 README）

稽核只能證明「數字存在於資料中」，**無法判斷數字是否被誤用**（例如把 A 航線的價格說成 B 航線）。這部分靠人工審稿，因此下載前需勾選確認。

---

## 12. 輸出：一鍵下載 ZIP

用 `io.BytesIO` + `zipfile` 在記憶體中打包，不落地暫存檔，透過 `st.download_button` 下載。

```
機票購買迷思_20261220.zip
├── slides/
│   ├── 01_cover.png
│   ├── 02_context.png
│   ├── 03_main_chart.png
│   ├── 04_compare_chart.png
│   ├── 05_takeaways.png
│   └── 06_sources.png
├── caption.txt            # IG 貼文說明（含 hashtag）
├── audit_report.md        # 數字稽核報告（含審稿註解）
├── config.yaml            # 本次設定（可再上傳重現）
└── charts/                # 選配：去背的原始圖表 PNG，方便另外排版
```

檔名規則：`{topic}_{YYYYMMDD}.zip`，topic 中不合法的檔名字元替換為 `_`。

---

## 13. 技術堆疊

| 類別 | 選擇 | 理由 |
| --- | --- | --- |
| 語言 | Python 3.11 | Streamlit Cloud 支援、課程使用 |
| 網頁 | Streamlit | 純 Python、免費雲端部署 |
| 資料 | pandas | 讀 CSV、彙總 |
| 圖表與整頁渲染 | matplotlib | 不需瀏覽器，雲端穩定 |
| 設定檔 | PyYAML + pydantic | YAML 讀寫與驗證，錯誤訊息清楚 |
| LLM | google-genai（Gemini 免費額度） | 有免費額度；無 key 時有範本備援 |
| 中文數字轉換 | 自寫小函式（或 `cn2an`） | 稽核需要 |
| HTML 渲染（選用） | Jinja2 + Playwright | 本機要更精緻排版時使用 |
| 測試 | pytest | — |
| 版控 / 部署 | GitHub + Streamlit Community Cloud | 免費 |

**預算**：Streamlit Cloud 免費、Gemini 使用免費額度、字體 OFL 免費。預期花費 **0 元**；即使改用付費 API，一篇貼文約 2–3 次呼叫，遠低於 1,000 credits 上限。

### 為什麼預設用 matplotlib 畫整頁，而不是 HTML + Playwright

原提案是 HTML 模板 + Playwright 截圖。但 Playwright 需要下載 Chromium 與一串系統函式庫，在 Streamlit Community Cloud 上安裝不穩定（社群論壇多次回報失敗），也會拖慢啟動。因此：

- **雲端預設**：`render/mpl_page.py` 用 matplotlib 的 figure（10.8 × 13.5 吋、100 dpi = 1080×1350）直接畫出整頁：色塊、文字、嵌入圖表。
- **本機選用**：`render/html_page.py` 保留 HTML 模板 + Playwright，畫面更細緻；兩者共用 `theme.py` 與同一份 `CopyDraft`，輸出尺寸一致。
- 兩個渲染器實作同一個介面 `render(page_spec) -> PNG bytes`，在 sidebar 可切換（雲端偵測不到 Playwright 時自動隱藏選項）。

---

## 14. 部署到 Streamlit Community Cloud

1. 專案推到 GitHub（公開或私人 repo 皆可）
2. 到 share.streamlit.io → New app → 選 repo、分支、`app.py`
3. Python 版本選 3.11
4. （選用）在 App settings → Secrets 加入：
   ```toml
   GEMINI_API_KEY = "..."
   ```
   不設定也能用（範本模式）；設定後，社團幹部不用自己申請 key。
5. 部署完成後取得網址，放進社團交接文件

### 部署相關檔案

- `requirements.txt`：鎖定主要版本（streamlit、pandas、matplotlib、pyyaml、pydantic、google-genai）
- `assets/fonts/`：中文字體隨 repo 部署（見第 8 節），不靠 `packages.txt`
- `.streamlit/config.toml`：網頁主題色 `primaryColor = "#6CACE4"`、`textColor = "#1B365D"`
- `.gitignore`：排除 `.streamlit/secrets.toml`

### 雲端限制與對應

| 限制 | 對應 |
| --- | --- |
| 記憶體約 1 GB | CSV 上限 50 MB；Airbnb 範例使用抽樣版（約 5,000 筆） |
| 閒置會休眠 | 交接文件註明「第一次開啟需等約 30 秒喚醒」 |
| 無持久儲存 | 不存歷史；靠 ZIP 內的 `config.yaml` 重現 |
| 公開 key 被濫用 | 若在 secrets 放 key，加上每個 session 最多 20 次生成的限制 |

---

## 15. 測試計畫

### 單元測試（pytest，`tests/`）

| 模組 | 測什麼 |
| --- | --- |
| `data_loader` | UTF-8、UTF-8-BOM、Big5 CSV；空檔；只有標題列 |
| `validator` | 第 6 節每一條規則各一個正例、一個反例 |
| `config_io` | 表單 → YAML → 讀回，內容完全一致（round-trip） |
| `facts` | 已知小資料表，算出的中位數、變化率、相關係數正確 |
| `charts` | 三種圖表都能產生 PNG、尺寸正確、中文不出現方框（檢查字體已載入） |
| `auditor` | 數字擷取：千分位、小數、百分比、中文數字、範圍；比對：四捨五入容錯、白名單、找不到 |
| `copywriter.template` | 產出的文案 100% 通過稽核；字數不超過上限 |
| `copywriter.gemini` | 用 mock 回應測 JSON 解析；模擬逾時 → 自動改用範本 |
| `render` | 6 頁皆為 1080×1350；超長文字觸發縮字與警告 |
| `exporter` | ZIP 內檔案清單與命名正確；不含 API key |

### 情境測試（不同輸入，對應評分「測試過不同的輸入或情境」）

| # | 情境 | 預期 |
| --- | --- | --- |
| 1 | 機票範例，範本模式 | 完整產出，稽核全綠 |
| 2 | 機票範例，Gemini 模式 | 完整產出，稽核結果正確標示 |
| 3 | Airbnb 範例，三種圖表各試一次 | 皆可產出 |
| 4 | 故意填錯 Key | 顯示提示並改用範本，不中斷 |
| 5 | 上傳缺來源的設定檔 | 被資料檢查擋下並說明 |
| 6 | 手動在文案加入假數字「87%」 | 稽核標紅，下載需勾選確認 |
| 7 | 類別 50 個的長條圖 | 自動取前 10 並警告 |
| 8 | 雲端實機：手機瀏覽器開啟並下載 ZIP | 可操作、可下載 |

### 使用者測試

請 1–2 位不會寫程式的社團幹部，只給網址與一頁說明，記錄完成時間與卡關點，結果寫進期末報告。

---

## 16. 示範案例

### 案例 A：機票迷思（既有）

- 資料：已查證的機票價格資料表（台灣出發、台灣購買）
- 主圖：折線，距出發天數 × 價格中位數
- 對照圖：長條，廉航 vs 傳統航空（或不同航線）
- 用途：與先前手動版本對照，證明系統能重現既有成果，並比較花費時間

### 案例 B：NYC Airbnb

- 資料：公開的 NYC Airbnb 房源資料集（實作時確認來源授權與網址，寫入第 6 頁；例如 Inside Airbnb 或 Kaggle 上的 2019 版本）
- 前處理：抽樣約 5,000 筆、只保留需要的欄位，放在 `examples/airbnb_nyc/`
- 建議主題：「紐約住哪一區最划算？」
  - 主圖：長條，行政區（neighbourhood_group）× 每晚價格中位數
  - 對照圖：長條分組，房型（整套 / 私人房 / 共用房）× 行政區
  - 或散佈：評論數 × 價格，呈現「熱門不一定比較貴」
- 用途：證明「換一份設定檔與資料就能出新的一篇」

---

## 17. 風險與備案

| 風險 | 可能性 | 影響 | 備案 |
| --- | --- | --- | --- |
| Playwright 在 Streamlit Cloud 裝不起來 | 高 | 中 | 預設就用 matplotlib 整頁渲染；Playwright 僅本機選用 |
| 雲端中文字顯示方框 | 中 | 高 | 字型檔放進 repo，程式啟動時載入；測試會檢查 |
| Gemini 免費額度調整或模型下架 | 中 | 低 | 模型名稱集中設定；失敗自動改範本，功能不中斷 |
| LLM 文案出現資料沒有的數字 | 高 | 中 | 數字稽核標紅 + 下載前確認 |
| 稽核抓不到「數字被誤用」 | 中 | 中 | 人工審稿必經；報告中列出每個數字對應的資料，方便核對 |
| 範本文案太制式 | 高 | 低 | 每欄多種句型；網頁可直接潤飾 |
| 使用者資料欄位很亂（文字型數字、日期格式） | 中 | 中 | 載入時自動轉型並提示；不行就請使用者在試算表先整理 |
| 頁面文字過長破版 | 中 | 中 | 字數上限即時顯示 + 自動縮字 + 警告 |
| 開發時間不足 | 中 | 高 | 依里程碑順序，先完成 M1–M3 的可展示版本 |

---

## 18. 開發時程（里程碑）

以約 3 週、每週 10–12 小時估算；每個里程碑結束都有可展示的成果。

| 里程碑 | 內容 | 完成標準 |
| --- | --- | --- |
| **M0 規格**（本文件） | README 開發規格審閱 | 使用者確認「好，開始做」 |
| **M1 核心流程（CLI）** | `models`、`data_loader`、`validator`、`config_io`、`facts`、`charts`、`theme`、字體 | `python cli.py examples/flights/config.yaml` 產出兩張圖 |
| **M2 文案與稽核** | `copywriter/template`、`copywriter/gemini`、`auditor` | CLI 產出文案 JSON + 稽核報告；單元測試通過 |
| **M3 頁面渲染與匯出** | `render/mpl_page`、`exporter` | CLI 產出完整 ZIP（6 PNG + caption + 報告 + 設定） |
| **M4 Streamlit 介面** | 5 個步驟 UI、session_state、編輯 / 重新生成 / 重新渲染 | 本機 `streamlit run app.py` 走完全流程 |
| **M5 部署與案例** | Streamlit Cloud 部署、Airbnb 案例、情境測試 1–8 | 公開網址可用；兩個案例 ZIP 完成 |
| **M6 收尾** | 使用者測試、README 改寫成使用說明、期末報告素材（截圖、前後時間比較） | 可交付 |
| 選用 | `render/html_page`（Playwright 本機版） | 有餘力再做 |

---

## 19. 對應評分標準

| 評分項目 | 本專案如何回應 |
| --- | --- |
| **專案完整度**：功能完成、能正常運作 | 從上傳到下載 ZIP 全流程在雲端可用；兩個完整案例 |
| **專案完整度**：成果完整呈現 | 公開網址 + 兩組 6 頁輪播成品 + 稽核報告 |
| **專案完整度**：細節與穩定性 | 單元測試 + 8 個情境測試（含錯誤 key、缺來源、假數字、類別過多） |
| **創意與實用性**：明確使用者與問題 | 社團行銷幹部、可交接；解決「反覆排版與核對數字」 |
| **創意與實用性**：真的能解決問題 | 使用者測試記錄完成時間；與手動版機票貼文比較花費時間 |
| **創意與實用性**：自己的切入角度 | 「LLM 寫、程式稽核、人工確認」的三層把關；無 key 也能零成本運作 |

---

*參考資料（實作時再次確認）：*
[Gemini API 額度說明](https://ai.google.dev/gemini-api/docs/rate-limits)・
[Streamlit Community Cloud 相依套件說明](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)・
[社群討論：在 Streamlit Cloud 安裝 Playwright](https://discuss.streamlit.io/t/installing-playwright-on-streamlit-cloud/30979)
