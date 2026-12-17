import pytest

from core.auditor import audit, audit_text, cn_to_number, extract_numbers, to_markdown
from core.facts import compute_facts
from core.models import CopyDraft


@pytest.mark.parametrize("text,expected", [
    ("共 1,240 筆", [1240]),
    ("約 3.5 天", [3.5]),
    ("便宜了 25%", [25]),
    ("便宜了 25 %", [25]),
    ("百分之二十五", [25]),
    ("約 1.2 萬元", [12000]),
    ("3 千人", [3000]),
    ("貴了兩倍", [2]),
    ("4–8 週", [4, 8]),
])
def test_extract(text, expected):
    assert [e.value for e in extract_numbers(text)] == expected


def test_cn_numbers():
    assert cn_to_number("一百二十") == 120 and cn_to_number("十五") == 15 and cn_to_number("兩") == 2


def _facts(df, cfg):
    return compute_facts(df, df, cfg)[0]


def test_match_with_rounding(small_df, small_cfg):
    f = _facts(small_df, small_cfg)
    # 9.1% 為首尾變化率 (110→100) 的四捨五入
    items = audit_text("價格中位數 90 元，少了 9.1%，最低 70 元", "context", f, small_cfg)
    assert [i.status for i in items] == ["ok", "ok", "ok"]


def test_whitelist_config_number(small_df, small_cfg):
    cfg = small_cfg.model_copy(update={"scope": "台北 5 條航線"})
    items = audit_text("台北 5 條航線", "context", _facts(small_df, cfg), cfg)
    assert items[0].status in ("whitelist", "ok")


def test_page_number_whitelist(small_df, small_cfg):
    items = audit_text("第 3/6 頁", "context", _facts(small_df, small_cfg), small_cfg)
    assert items[0].status == "whitelist"


def test_fake_number_missing(small_df, small_cfg):
    items = audit_text("便宜了 87%", "main_insight", _facts(small_df, small_cfg), small_cfg)
    assert items[0].status == "missing"


def test_report_markdown(small_df, small_cfg):
    f = _facts(small_df, small_cfg)
    d = CopyDraft(context="便宜了 87%", main_insight="最低 70 元")
    r = audit(d, f, small_cfg, comments={2: "改為 9%"})
    md = to_markdown(r, small_cfg, "template")
    assert "🔴" in md and "審稿註解：改為 9%" in md and "已知限制" in md
