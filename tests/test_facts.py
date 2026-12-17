import math

from core.facts import compute_facts, prepare_chart_data


def test_line_facts(small_df, small_cfg):
    facts, charts = compute_facts(small_df, small_df, small_cfg)
    assert facts.key_value == 90.0  # price 中位數
    s = facts.charts["main"].summary
    # 每個 day 的中位數：10→110, 20→90, 30→70, 40→80, 50→100
    assert s["y_start"] == 110 and s["y_end"] == 100 and s["x_min"] == "30" and s["y_min"] == 70
    assert math.isclose(s["pct_change"], (100 - 110) / 110 * 100)


def test_bar_facts(small_df, small_cfg):
    facts, _ = compute_facts(small_df, small_df, small_cfg)
    s = facts.charts["compare"].summary
    assert s["top_cat"] == "B" and s["top_val"] == 100 and s["bottom_val"] == 80
    assert math.isclose(s["ratio"], 100 / 80)


def test_scatter_corr(small_df, small_cfg):
    cfg = small_cfg.model_copy(deep=True)
    cfg.charts.main.type, cfg.charts.main.agg = "scatter", "none"
    facts, _ = compute_facts(small_df, small_df, cfg)
    r = facts.charts["main"].summary["r"]
    assert math.isclose(r, small_df["day"].corr(small_df["price"]))


def test_bar_top10():
    import pandas as pd

    from core.models import ChartSpec

    df = pd.DataFrame({"c": [f"k{i}" for i in range(30)], "v": range(30)})
    cd = prepare_chart_data(df, ChartSpec(type="bar", x="c", y="v", agg="sum"))
    assert cd.truncated and len(cd.table) == 10 and cd.table["y"].max() == 29
