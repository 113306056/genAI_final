import pandas as pd

from core import config_io
from core.validator import validate


def _cfg(base, **changes):
    d = config_io.to_dict(base)
    for path, v in changes.items():
        node = d
        keys = path.split("__")
        for k in keys[:-1]:
            node = node[k]
        node[keys[-1]] = v
    return config_io.from_dict(d)


def test_valid(small_df, small_cfg):
    r = validate(small_df, small_cfg)
    assert r.ok, r.errors


def test_missing_scope(small_df, small_cfg):
    r = validate(small_df, _cfg(small_cfg, scope=""))
    assert any("資料範圍" in e for e in r.errors)


def test_missing_topic_hook(small_df, small_cfg):
    r = validate(small_df, _cfg(small_cfg, topic="", hook=""))
    assert any("主題" in e for e in r.errors) and any("鉤子" in e for e in r.errors)


def test_unknown_column(small_df, small_cfg):
    r = validate(small_df, _cfg(small_cfg, charts__main__y="nope"))
    assert any("找不到欄位 nope" in e for e in r.errors)


def test_y_not_numeric(small_df, small_cfg):
    r = validate(small_df, _cfg(small_cfg, charts__main__y="kind"))
    assert any("Y 軸需要數字欄位" in e for e in r.errors)


def test_chart_source_missing(small_df, small_cfg):
    r = validate(small_df, _cfg(small_cfg, charts__main__source=""))
    assert "主圖缺少來源" in r.errors


def test_sources_empty(small_df, small_cfg):
    r = validate(small_df, _cfg(small_cfg, sources=[]))
    assert "第 6 頁至少需要一個資料來源" in r.errors


def test_too_few_rows(small_df, small_cfg):
    cfg = _cfg(small_cfg, data__filters=[{"column": "price", "op": ">", "value": 100}])
    r = validate(small_df, cfg)
    assert any("篩選後只剩 2 筆" in e for e in r.errors)


def test_too_many_categories(small_cfg):
    df = pd.DataFrame({"cat": [f"c{i}" for i in range(50)], "v": range(50), "day": range(50)})
    cfg = _cfg(small_cfg, charts__compare__x="cat", charts__compare__y="v", charts__main__x="day",
               charts__main__y="v", key_number__column="v")
    r = validate(df, cfg)
    assert r.ok and any("類別太多" in w for w in r.warnings)


def test_missing_values_warning(small_df, small_cfg):
    df = small_df.copy()
    df.loc[:2, "price"] = None
    r = validate(df, small_cfg)
    assert any("price 有 30% 空值" in w for w in r.warnings)


def test_long_hook_warning(small_df, small_cfg):
    r = validate(small_df, _cfg(small_cfg, hook="這是一個非常非常非常非常非常長的封面鉤子"))
    assert r.ok and any("封面字太長" in w for w in r.warnings)
