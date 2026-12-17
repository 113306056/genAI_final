"""讀 CSV、偵測編碼、推斷欄位型別、套用篩選。"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Iterable, Union

import pandas as pd

from .models import FilterSpec

AUTO_ENCODINGS = ["utf-8-sig", "utf-8", "cp950", "big5"]
MAX_BYTES = 50 * 1024 * 1024


class DataLoadError(ValueError):
    pass


def read_csv(src: Union[str, Path, bytes], encoding: str = "auto") -> tuple[pd.DataFrame, str]:
    """回傳 (DataFrame, 實際使用的編碼)。src 可以是路徑或檔案內容 bytes。"""
    raw = Path(src).read_bytes() if isinstance(src, (str, Path)) else bytes(src)
    if len(raw) > MAX_BYTES:
        raise DataLoadError("檔案超過 50 MB，請先抽樣或只保留需要的欄位")
    if not raw.strip():
        raise DataLoadError("檔案是空的，請確認上傳的是有內容的 CSV")

    candidates = AUTO_ENCODINGS if encoding == "auto" else [encoding]
    text, used = None, None
    for enc in candidates:
        try:
            text = raw.decode(enc)
            used = enc
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise DataLoadError("無法辨識檔案編碼，請在試算表另存為「CSV UTF-8」後再上傳")

    try:
        df = pd.read_csv(io.StringIO(text))
    except pd.errors.EmptyDataError:
        raise DataLoadError("檔案沒有任何欄位，請確認是 CSV 格式")
    except pd.errors.ParserError as e:
        raise DataLoadError(f"CSV 格式錯誤：{e}")

    if df.empty:
        raise DataLoadError("檔案只有標題列，沒有資料")
    df.columns = [str(c).strip() for c in df.columns]
    df = coerce_types(df)
    return df, ("utf-8" if used == "utf-8-sig" else used)


def coerce_types(df: pd.DataFrame) -> pd.DataFrame:
    """把「看起來是數字的文字」轉成數字（去掉千分位、貨幣符號、%）。"""
    df = df.copy()
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s):
            continue
        non_null = s.dropna().astype(str).str.strip()
        non_null = non_null[non_null != ""]
        if non_null.empty:
            continue
        cleaned = non_null.str.replace(r"[,\s$NT＄元%]", "", regex=True)
        nums = pd.to_numeric(cleaned, errors="coerce")
        if nums.notna().mean() >= 0.9:
            full = s.astype(str).str.replace(r"[,\s$NT＄元%]", "", regex=True)
            df[col] = pd.to_numeric(full, errors="coerce")
            continue
        # 日期：大部分值能被解析才轉
        if non_null.str.contains(r"\d{4}[-/]\d{1,2}", regex=True).mean() >= 0.9:
            dates = pd.to_datetime(s, errors="coerce", format="mixed")
            if dates.notna().mean() >= 0.9 * s.notna().mean():
                df[col] = dates
    return df


def column_kind(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "text"
    if pd.api.types.is_numeric_dtype(s):
        return "number"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date"
    return "text"


KIND_LABELS = {"number": "數字", "text": "文字", "date": "日期"}


def profile(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for c in df.columns:
        rows.append(
            {
                "欄位": c,
                "型別": KIND_LABELS[column_kind(df[c])],
                "缺值比例": f"{df[c].isna().mean():.0%}",
                "不重複值": int(df[c].nunique(dropna=True)),
                "範例": "" if df[c].dropna().empty else str(df[c].dropna().iloc[0])[:30],
            }
        )
    return pd.DataFrame(rows)


def numeric_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if column_kind(df[c]) == "number"]


def _cast_value(series: pd.Series, value):
    if column_kind(series) == "number":
        try:
            return float(str(value).replace(",", ""))
        except ValueError:
            return value
    if column_kind(series) == "date":
        return pd.to_datetime(value, errors="coerce")
    return str(value)


def apply_filters(df: pd.DataFrame, filters: Iterable[FilterSpec]) -> pd.DataFrame:
    out = df
    for f in filters:
        if f.column not in out.columns:
            raise DataLoadError(f"篩選條件的欄位「{f.column}」不存在")
        s = out[f.column]
        if f.op == "in":
            values = f.value if isinstance(f.value, list) else str(f.value).split(",")
            values = [_cast_value(s, v.strip() if isinstance(v, str) else v) for v in values]
            mask = s.isin(values)
        else:
            v = _cast_value(s, f.value)
            if column_kind(s) == "text":
                s = s.astype(str)
            mask = {
                "==": s == v,
                "!=": s != v,
                ">": s > v,
                "<": s < v,
                ">=": s >= v,
                "<=": s <= v,
            }[f.op]
        out = out[mask]
    return out.reset_index(drop=True)
