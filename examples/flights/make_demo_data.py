"""產生「示範用模擬」機票資料（非真實報價）。

repo 內找不到原本手動查證的機票資料表，所以先用這支程式產生格式相同的模擬資料，
讓系統可以完整示範。正式使用時，請把已查證的 flights.csv 覆蓋這份檔案，
並同步修改 config.yaml 的 scope / sources / method。

執行：python examples/flights/make_demo_data.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(2025)
routes = {"TPE-NRT": 12000, "TPE-KIX": 11000, "TPE-ICN": 9500, "TPE-BKK": 10500, "TPE-SIN": 13000}
airlines = {"傳統航空": ["華航", "長榮"], "廉航": ["台灣虎航", "樂桃", "酷航"]}
days = [7, 14, 21, 30, 45, 60, 90, 120, 150, 180]

rows = []
for route, base in routes.items():
    for atype, names in airlines.items():
        for d in days:
            for _ in range(4):
                # 模擬形狀：太晚買最貴、中段較低、太早買略高
                curve = 1.45 - 0.012 * d if d <= 45 else 0.91 + 0.0012 * (d - 45)
                factor = 0.68 if atype == "廉航" else 1.0
                price = base * curve * factor * rng.normal(1, 0.06)
                rows.append({
                    "origin": "TPE",
                    "route": route,
                    "airline": rng.choice(names),
                    "airline_type": atype,
                    "days_before_departure": d,
                    "price": int(round(price, -1)),
                })

out = Path(__file__).with_name("flights.csv")
pd.DataFrame(rows).to_csv(out, index=False, encoding="utf-8")
print(f"wrote {out} ({len(rows)} rows)")
