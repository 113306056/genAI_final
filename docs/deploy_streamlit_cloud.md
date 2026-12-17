# 部署到 Streamlit Community Cloud

部署完成後會得到一個 `https://<名稱>.streamlit.app` 的網址，手機也能開。免費，不需要信用卡。

## 1. 登入
1. 打開 https://share.streamlit.io
2. 選「Continue with GitHub」，用 **113306056** 這個 GitHub 帳號登入，並允許 Streamlit 讀取你的 repo。

## 2. 建立 App
1. 右上角「Create app」→「Deploy a public app from GitHub」（或「Yup, I have an app」）。
2. 填入：
   - Repository：`113306056/genAI_final`
   - Branch：`main`
   - Main file path：`app.py`
   - App URL：自己取一個好記的名字，例如 `data-life-carousel`
3. 點「Advanced settings」：
   - Python version：選 **3.11**
   - Secrets：貼上下面這段（把引號內換成你的 Groq key）：
     ```toml
     GROQ_API_KEY = "gsk_你的key"
     ```
   - 按 Save。
4. 按「Deploy」。第一次會安裝套件，大約 2–5 分鐘。

> key 只放在 Streamlit Cloud 的 Secrets，**不要**放進 GitHub 或程式碼。之後要換 key：App 右下角「Manage app」→「⋮」→「Settings」→「Secrets」修改後儲存，App 會自動重啟。

## 3. 部署後檢查（情境 8）
- [ ] 用手機瀏覽器打開網址（第一次或閒置後開啟，需要約 30 秒喚醒）
- [ ] sidebar 顯示「✅ 部署者已設定 Groq API Key」
- [ ] 載入「NYC Airbnb：房東營收」→ ④ 產生文案，上方顯示「目前文案引擎：groq」
- [ ] ⑤ 6 頁預覽中文正常顯示（沒有方框）
- [ ] 下載 ZIP，解壓後有 6 張 PNG、caption.txt、audit_report.md、config.yaml

## 常見問題
| 狀況 | 處理 |
| --- | --- |
| Safari 一打開就一直轉圈 | Safari 預設擋跨網站連線。改用直接網址 `https://<名稱>.streamlit.app/~/+/`（例：https://datalife-carousel.streamlit.app/~/+/），或到「Safari → 設定 → 隱私權」取消「防止跨網站追蹤」，或改用 Chrome |
| 一直轉圈圈、畫面出不來 | ① 右下角「Manage app」看 Logs 最後幾行：還在安裝套件就再等幾分鐘；出現紅字錯誤就截圖回報 ② 有新 commit 時按「⋮」→「Reboot app」③ 換無痕視窗或關掉擋廣告外掛再開（Streamlit 需要 WebSocket 連線，部分網路或外掛會擋） |
| 文案引擎顯示「Groq 失敗，已改用範本：超過免費額度」 | Groq 免費額度有每分鐘 token 上限，等一分鐘再按「全部重新生成」；系統會自動改用範本，不會中斷 |
| 顯示「API Key 無效」 | 到 Secrets 確認 key 沒有多空白、引號完整 |
| 部署失敗、紅色錯誤 | Manage app →「Logs」看錯誤訊息；多半是 Python 版本沒選 3.11，刪掉 App 重新部署即可 |
| 公開網址被別人大量使用 | 系統已限制每個瀏覽 session 最多 20 次 AI 生成；超過會改用範本 |
