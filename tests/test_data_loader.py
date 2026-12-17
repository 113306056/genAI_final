import pytest

from core.data_loader import DataLoadError, apply_filters, column_kind, read_csv
from core.models import FilterSpec

CSV = "城市,價格,日期\n台北,\"1,200\",2025-01-01\n高雄,900,2025-02-01\n"


def test_utf8():
    df, enc = read_csv(CSV.encode("utf-8"))
    assert enc == "utf-8" and list(df.columns) == ["城市", "價格", "日期"]
    assert column_kind(df["價格"]) == "number" and df["價格"].tolist() == [1200, 900]
    assert column_kind(df["日期"]) == "date"


def test_utf8_bom():
    df, enc = read_csv(CSV.encode("utf-8-sig"))
    assert enc == "utf-8" and df.columns[0] == "城市"


def test_big5():
    df, enc = read_csv(CSV.encode("big5"))
    assert enc in ("cp950", "big5") and df.iloc[0]["城市"] == "台北"


def test_empty_file():
    with pytest.raises(DataLoadError, match="空的"):
        read_csv(b"")


def test_header_only():
    with pytest.raises(DataLoadError, match="只有標題列"):
        read_csv("a,b\n".encode())


def test_filters(small_df):
    assert len(apply_filters(small_df, [FilterSpec(column="kind", op="==", value="A")])) == 5
    assert len(apply_filters(small_df, [FilterSpec(column="price", op=">=", value="100")])) == 4
    assert len(apply_filters(small_df, [FilterSpec(column="day", op="in", value="10, 20")])) == 4
