# 本機字體資料夾（字型檔不進 git）

把有授權的商用字體放在這裡，系統會自動使用（網頁介面與輪播圖）：

- `jf-jinxuan-regular.otf`、`jf-jinxuan-medium.otf`、`jf-jinxuan-bold.otf`（jf 金萱）

這個資料夾的 `.otf` / `.ttf` 已被 `.gitignore` 排除，**不要**用 `git add -f` 加進 repo：
金萱的授權（字型檔內嵌）限安裝兩台電腦、不得轉送他人，放進公開 repo 或公開網站等同散佈。

沒有這些檔案時（例如 Streamlit Cloud），自動改用 repo 內附的 Noto Sans TC（SIL OFL）。
強制改回 Noto：設定環境變數 `DATALIFE_FONT=noto`。
