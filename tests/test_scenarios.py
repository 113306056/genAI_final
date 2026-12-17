"""README 第 15 節情境測試（可自動化的部分）。

情境 2（真的 Groq Key，另見 tests/test_groq_live.py）與情境 8（雲端手機實測）需要人工執行，見 docs/scenario_tests.md。
"""
from pathlib import Path

import pandas as pd
import pytest

from core import config_io, pipeline
from core.copywriter import base

ROOT = Path(__file__).resolve().parent.parent


def test_s1_example_template_all_green():
    cfg, df = pipeline.load_example(ROOT / "examples/airbnb_nyc/config_revenue.yaml")
    a = pipeline.analyze(df, cfg)
    d = pipeline.write_copy(a, engine="template")
    r = pipeline.run_audit(a, d)
    assert a.ok and r.missing == 0
    name, data = pipeline.package(a, d, r, {n: x.png for n, x in pipeline.render(a, d).items()})
    assert len(data) > 10_000


@pytest.mark.parametrize("kind,x,agg", [("bar", "neighbourhood_group(行政區)", "median"),
                                        ("line", "minimum_nights(最小入住天數)", "median"),
                                        ("scatter", "number_of_reviews(累計評論數量)", "none")])
def test_s3_airbnb_three_chart_types(kind, x, agg):
    cfg, df = pipeline.load_example(ROOT / "examples/airbnb_nyc/config.yaml")
    cfg.charts.main = cfg.charts.main.model_copy(update={"type": kind, "x": x, "agg": agg})
    a = pipeline.analyze(df, cfg)
    assert a.ok, a.validation.errors
    d = pipeline.write_copy(a, engine="template")
    assert d.main_insight
    assert len(pipeline.render(a, d, page=3)[3].png) > 10_000


def test_s4_wrong_key_falls_back(monkeypatch):
    from types import SimpleNamespace

    from core.copywriter.gemini import GeminiCopywriter

    cfg, df = pipeline.load_example(ROOT / "examples/airbnb_nyc/config_revenue.yaml")
    a = pipeline.analyze(df, cfg)

    def boom(**kw):
        raise Exception("400 INVALID_ARGUMENT. API key not valid.")

    orig = GeminiCopywriter.__init__
    monkeypatch.setattr(GeminiCopywriter, "__init__", lambda self, k, model=None: orig(
        self, k, model=model, client=SimpleNamespace(models=SimpleNamespace(generate_content=boom))))
    d = base.generate(a.facts, cfg, keys={"gemini": "wrong-key"}, engine="gemini")
    assert d.engine == "template" and "API Key 無效" in d.note


def test_s5_config_without_sources_blocked():
    cfg, df = pipeline.load_example(ROOT / "examples/airbnb_nyc/config_revenue.yaml")
    data = config_io.to_dict(cfg)
    data["sources"] = []
    a = pipeline.analyze(df, config_io.from_dict(data))
    assert not a.ok and "第 6 頁至少需要一個資料來源" in a.validation.errors


def test_s6_fake_number_flagged():
    cfg, df = pipeline.load_example(ROOT / "examples/airbnb_nyc/config_revenue.yaml")
    a = pipeline.analyze(df, cfg)
    d = pipeline.write_copy(a, engine="template")
    d.main_insight = "其實單一房源反而多賺了 87%。"
    r = pipeline.run_audit(a, d)
    assert [i.raw for i in r.items if i.status == "missing"] == ["87%"]


def test_s6_download_needs_confirm_in_ui():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    at.selectbox(key="example_choice").select("NYC Airbnb：房東營收").run()
    next(b for b in at.button if b.label == "載入示範案例").click().run()
    next(b for b in at.button if b.label == "產生文案").click().run()
    at.text_area(key="c_main_insight").set_value("便宜了 87%！").run()
    dl = next(d for d in at.get("download_button") if d.proto.label == "下載 ZIP")
    assert dl.proto.disabled
    at.checkbox(key="confirm_missing").check().run()
    dl = next(d for d in at.get("download_button") if d.proto.label == "下載 ZIP")
    assert not dl.proto.disabled and not at.exception


def test_s7_fifty_categories_top10():
    cfg, _ = pipeline.load_example(ROOT / "examples/airbnb_nyc/config.yaml")
    df = pd.DataFrame({"neighbourhood_group(行政區)": [f"區{i}" for i in range(50)] * 2,
                       "room_type(房型類別)": ["A", "B"] * 50, "price(每晚價格)": range(100)})
    data = config_io.to_dict(cfg)
    data["charts"]["compare"]["group"] = None
    a = pipeline.analyze(df, config_io.from_dict(data))
    assert a.ok and any("類別太多" in w for w in a.validation.warnings)
    assert a.charts["main"].table["x"].nunique() == 10
