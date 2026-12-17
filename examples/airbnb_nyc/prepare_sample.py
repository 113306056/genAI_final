"""把 Kaggle「New York City Airbnb Open Data」(AB_NYC_2019) 抽樣成約 5,000 筆。

原始資料：https://www.kaggle.com/datasets/dgomonov/new-york-city-airbnb-open-data
（48,895 筆、16 欄；Kaggle 頁面說明資料來自 Inside Airbnb）

只保留畫圖需要的欄位，去掉房東姓名等個人資訊，以符合 Streamlit Cloud 約 1 GB 記憶體限制。
執行：python examples/airbnb_nyc/prepare_sample.py <AB_NYC_2019.csv 或 .xlsx 路徑>
"""
import sys
from pathlib import Path

import pandas as pd

src = Path(sys.argv[1])
df = pd.read_excel(src) if src.suffix in {".xlsx", ".xls"} else pd.read_csv(src)
# 有些 Excel 版本的第一欄（id）標題是空的
if "id" not in df.columns:
    df = df.rename(columns={df.columns[0]: "id"})
keep = ["id", "neighbourhood_group", "neighbourhood", "room_type", "price",
        "minimum_nights", "number_of_reviews", "reviews_per_month", "availability_365"]
df = df[keep]
df = df[df["price"] > 0]  # 價格 0 的房源視為無效資料
sample = df.sample(n=5000, random_state=42).sort_values("id")
out = Path(__file__).with_name("airbnb_nyc_sample.csv")
sample.to_csv(out, index=False, encoding="utf-8")
print(f"wrote {out} ({len(sample)} rows from {len(df)})")
