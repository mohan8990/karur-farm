"""Shared filtering helpers for the analysis modules."""

from __future__ import annotations

import pandas as pd

from farm.config import Crop, Market
from farm.schema import match_market


def filter_commodity(df: pd.DataFrame, commodity: str, variety_filter: list[str] | None = None) -> pd.DataFrame:
    """Rows for one commodity key, optionally restricted to varieties containing any filter string.

    Rows with an EMPTY variety always pass the filter: aggregated sources (CEDA) carry no
    variety, so e.g. CEDA 'Onion' mixes big and small onion (README: onion variety caveat).
    """
    out = df[df["commodity"] == commodity]
    if variety_filter:
        low = out["variety"].fillna("").astype(str).str.lower()
        mask = low.str.strip() == ""
        for v in variety_filter:
            mask |= low.str.contains(v.lower(), regex=False)
        out = out[mask]
    return out


def filter_markets(df: pd.DataFrame, markets: list[Market]) -> pd.DataFrame:
    """Rows whose (state, market) matches any of ``markets`` (alias prefix match)."""
    if df.empty or not markets:
        return df.iloc[0:0]
    uniq = df[["state", "market"]].drop_duplicates()
    ok = set()
    for st, mk in uniq.itertuples(index=False):
        if any(m.state == st and match_market(mk, m.aliases) for m in markets):
            ok.add((st, mk))
    keys = list(zip(df["state"], df["market"]))
    return df[[k in ok for k in keys]]


def crop_prices(df: pd.DataFrame, crop: Crop, markets: list[Market]) -> pd.DataFrame:
    return filter_markets(filter_commodity(df, crop.commodity, crop.variety_filter), markets)


def local_markets(markets: list[Market]) -> list[Market]:
    return [m for m in markets if m.role == "local"]
