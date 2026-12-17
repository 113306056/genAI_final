import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import config_io  # noqa: E402
from core.models import ProjectConfig  # noqa: E402


@pytest.fixture
def small_df():
    return pd.DataFrame({
        "day": [10, 20, 30, 40, 50, 10, 20, 30, 40, 50],
        "price": [100, 80, 60, 70, 90, 120, 100, 80, 90, 110],
        "kind": ["A"] * 5 + ["B"] * 5,
    })


@pytest.fixture
def small_cfg():
    return config_io.from_dict({
        "topic": "測試主題",
        "hook": "測試鉤子？",
        "scope": "測試資料",
        "key_number": {"column": "price", "agg": "median", "label": "價格中位數", "unit": "元"},
        "charts": {
            "main": {"type": "line", "x": "day", "y": "price", "agg": "median", "title": "主圖",
                     "x_label": "天數", "y_label": "價格（元）", "unit": "元", "source": "測試"},
            "compare": {"type": "bar", "x": "kind", "y": "price", "agg": "median", "title": "對照",
                        "x_label": "類型", "y_label": "價格", "unit": "元", "source": "測試"},
        },
        "sources": [{"name": "測試來源", "url": "https://example.com"}],
        "copy": {"engine": "template"},
    })


EXAMPLE_CONFIGS = ["examples/airbnb_nyc/config.yaml", "examples/airbnb_nyc/config_revenue.yaml"]


@pytest.fixture(params=EXAMPLE_CONFIGS)
def example(request):
    from core import pipeline

    cfg, df = pipeline.load_example(ROOT / request.param)
    return request.param, cfg, df
