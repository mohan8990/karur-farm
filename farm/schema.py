"""Normalised price schema shared by every ingest path, plus cleaning helpers."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Iterable

import numpy as np
import pandas as pd

#: Column order of the normalised Parquet schema. Prices are Rs/quintal.
COLUMNS: list[str] = [
    "date", "state", "district", "market", "commodity", "variety", "grade",
    "min_price", "max_price", "modal_price", "arrivals_tonnes", "source",
]
KEY_COLUMNS: list[str] = ["date", "state", "district", "market", "commodity", "variety", "grade"]

_DATE_FORMATS = (
    "%d %b %Y",   # 02 Jan 2024   (Agmarknet HTML grid)
    "%d-%b-%Y",   # 02-Jan-2024
    "%d-%b-%y",   # 02-Jan-24
    "%d/%m/%Y",   # 02/01/2024    (Excel export, Indian order)
    "%d-%m-%Y",
    "%Y-%m-%d",   # ISO (CEDA)
    "%Y/%m/%d",
    "%d %B %Y",   # 02 January 2024
    "%d.%m.%Y",
)


def parse_date(value: Any) -> date | None:
    """Parse the date spellings seen in Agmarknet/CEDA exports. Returns None if unparseable."""
    if value is None:
        return None
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else value.date()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    if not s or s.lower() in {"nan", "nat", "none", "-"}:
        return None
    s = re.sub(r"\s+", " ", s)
    s = s.split(" 00:00")[0]  # "2024-01-02 00:00:00"
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def clean_number(value: Any) -> float | None:
    """'1,250' -> 1250.0; 'NR', '', '-', 'N/A' -> None."""
    if value is None:
        return None
    if isinstance(value, (int, float, np.integer, np.floating)):
        return None if pd.isna(value) else float(value)
    s = str(value).strip()
    if not s or s.upper() in {"NR", "NA", "N/A", "-", "--", "NIL", "NAN"}:
        return None
    # first number in the string, so "Rs. 900" -> 900 (not ".900")
    m = _NUMBER.search(s.replace(",", ""))
    return float(m.group(0)) if m else None


def _clean_text(v: Any) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def normalise_frame(df: pd.DataFrame, source: str) -> pd.DataFrame:
    """Coerce a frame that already has (a subset of) COLUMNS into the canonical schema.

    - parses dates, cleans numerics, strips text
    - drops rows without a date or a modal price, and rows with modal <= 0
    - repairs min/max that are missing or inverted
    - deduplicates on KEY_COLUMNS (keeps the row with arrivals if any, else last)
    """
    out = pd.DataFrame(index=df.index)
    out["date"] = [parse_date(v) for v in df.get("date", pd.Series([None] * len(df), index=df.index))]
    for col in ["state", "district", "market", "commodity", "variety", "grade"]:
        series = df[col] if col in df.columns else pd.Series([""] * len(df), index=df.index)
        out[col] = [_clean_text(v) for v in series]
    for col in ["min_price", "max_price", "modal_price", "arrivals_tonnes"]:
        series = df[col] if col in df.columns else pd.Series([None] * len(df), index=df.index)
        out[col] = pd.array([clean_number(v) for v in series], dtype="Float64")
    out["source"] = df["source"] if "source" in df.columns else source

    out = out[out["date"].notna() & out["modal_price"].notna()]
    out = out[out["modal_price"] > 0]
    # repair min/max
    out["min_price"] = out["min_price"].fillna(out["modal_price"])
    out["max_price"] = out["max_price"].fillna(out["modal_price"])
    swap = out["min_price"] > out["max_price"]
    if swap.any():
        lo = out.loc[swap, "max_price"].copy()
        out.loc[swap, "max_price"] = out.loc[swap, "min_price"]
        out.loc[swap, "min_price"] = lo
    out["date"] = pd.to_datetime(out["date"])
    return dedupe(out[COLUMNS].reset_index(drop=True))


def dedupe(df: pd.DataFrame) -> pd.DataFrame:
    """Drop duplicate observations on KEY_COLUMNS, preferring rows that carry arrivals."""
    if df.empty:
        return df
    tmp = df.assign(_has_arr=df["arrivals_tonnes"].notna().astype(int), _ord=np.arange(len(df)))
    tmp = tmp.sort_values(["_has_arr", "_ord"])
    tmp = tmp.drop_duplicates(subset=KEY_COLUMNS, keep="last")
    return tmp.drop(columns=["_has_arr", "_ord"]).sort_values(KEY_COLUMNS).reset_index(drop=True)


def empty_frame() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype="object") for c in COLUMNS})


def norm_name(s: str) -> str:
    """Normalise a market/variety name for fuzzy matching: lowercase alnum only."""
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def match_market(name: str, aliases: Iterable[str]) -> bool:
    """True if the normalised `name` starts with any normalised alias."""
    n = norm_name(name)
    return any(n.startswith(norm_name(a)) for a in aliases if norm_name(a))
