"""把清理後的 NYC Airbnb 資料（AB_NYC_2019_cleaned.xlsx 的 Data 工作表）抽樣成 5,000 筆 CSV。

原始資料：Kaggle「New York City Airbnb Open Data」(AB_NYC_2019，48,895 筆)
https://www.kaggle.com/datasets/dgomonov/new-york-city-airbnb-open-data

清理後的檔案已排除價格為 0 的 11 筆，並新增了以下估算欄位（公式在 Excel 內）：
- 年入住晚數 = MIN(每月平均評論數 ÷ 評論率 0.5 × MAX(平均住宿晚數 3, 最小入住天數) × 12, 365 × 入住率上限 0.7)
- 年營收 = 年入住晚數 × 每晚價格
- 是否活躍：最近一次評論在資料基準日 2019-07-08 前 365 天內 = 1
- 房源類型：整套 / 獨立房間依最小入住天數 30 天分「短租 / 中期出租」，共用房為「不納入」
- 房東類型：持有 1 間「單一房源」、2–5 間「小型多房」、6 間以上「專業房東」

只保留畫圖需要的欄位，並去掉房源名稱、房東姓名等可識別資訊。
執行：python examples/airbnb_nyc/prepare_sample.py <AB_NYC_2019_cleaned.xlsx>
"""
import sys
from pathlib import Path

import pandas as pd

src = Path(sys.argv[1])
df = pd.read_excel(src, sheet_name="Data") if src.suffix in {".xlsx", ".xls"} else pd.read_csv(src)
drop = [c for c in df.columns if c.startswith(("name(", "host_id(", "host_name(", "latitude(", "longitude(", "last_review("))]
df = df.drop(columns=drop)
sample = df.sample(n=5000, random_state=42).sort_values(df.columns[0])
for c in ("年入住晚數", "年營收"):
    sample[c] = sample[c].round(2)
out = Path(__file__).with_name("airbnb_nyc_sample.csv")
sample.to_csv(out, index=False, encoding="utf-8")
print(f"wrote {out} ({len(sample)} rows from {len(df)}), columns: {list(sample.columns)}")
