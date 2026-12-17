import io

import pytest
from matplotlib import font_manager

from core import theme
from core.charts import chart_png
from core.facts import prepare_chart_data


def test_fonts_loaded():
    assert theme.setup_fonts()
    names = {f.name for f in font_manager.fontManager.ttflist}
    assert theme.FONT_FAMILY in names
    # 中文字會被解析到 Noto Sans TC，而不是預設字體（方框）
    path = font_manager.findfont(font_manager.FontProperties(family=theme.FONT_FAMILY))
    assert "NotoSansTC" in path


@pytest.mark.parametrize("kind", ["line", "bar", "scatter"])
def test_chart_png(small_df, small_cfg, kind):
    from PIL import Image

    spec = small_cfg.charts.main.model_copy(update={"type": kind, "agg": "none" if kind == "scatter" else "median"})
    png = chart_png(prepare_chart_data(small_df, spec), "main", width_in=6, height_in=4)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert Image.open(io.BytesIO(png)).size == (600, 400)


def test_contrast():
    assert theme.contrast_ratio(theme.NAVY, theme.PRIMARY) >= 4.5   # 封面深藍字
    assert theme.contrast_ratio(theme.NAVY, theme.PAPER) >= 4.5
    assert theme.contrast_ratio(theme.CORAL, theme.NAVY) >= 4.5    # 往右滑
