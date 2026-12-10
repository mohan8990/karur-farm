"""Monthly panel: one modal-price series per (commodity, scope).

Scopes
------
* ``district:<name>`` - each district that has a ``local`` market in config/markets.yaml
  (TN rows only): median modal price across the district's markets per day, then the
  median of those daily values per month.
* ``local``           - the basket harvest_dist and the simulator use (every local market,
  median per day, then per month). The forecast that feeds harvest_dist comes from here.
* ``state:TN``        - the CEDA state-level monthly history (``prices_monthly``, from 2006)
  where it exists for the commodity; otherwise the median across all TN rows per day,
  then per month.

Benchmark (feature only, never forecast): ``bench:Nashik`` onion (MH rows whose district
is Nashik, or MH state-level monthly rows).

A month needs at least ``MIN_DAYS`` daily observations, else it is missing. Each series is
reindexed to a complete monthly grid (gaps = NaN) so ``shift(k)`` means k months.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from farm.analysis.common import filter_markets

STATE = "TN"
SCOPE_LOCAL = "local"
SCOPE_STATE = f"state:{STATE}"
BENCH_SCOPE = "bench:Nashik"
MIN_DAYS = 3
PANEL_COLUMNS = ["commodity", "scope", "month", "price", "arrivals"]


def district_scope(district: str) -> str:
    return f"district:{district}"


def scope_kind(scope: str) -> str:
    return scope.split(":", 1)[0]


def _monthly(daily: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """daily rows (keys + date, price, arr) -> monthly median price / mean daily arrivals."""
    d = daily.assign(month=daily["date"].dt.to_period("M").dt.to_timestamp())
    g = d.groupby(keys + ["month"]).agg(price=("price", "median"), arrivals=("arr", "mean"),
                                        n=("price", "size")).reset_index()
    g.loc[g["n"] < MIN_DAYS, "price"] = np.nan
    return g.drop(columns="n")


def _daily_median(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    g = df.groupby(keys + ["date"])
    return pd.DataFrame({"price": g["modal_price"].median(),
                         "arr": g["arrivals_tonnes"].sum(min_count=1)}).reset_index()


def monthly_panel(df: pd.DataFrame, markets: list, monthly_long: pd.DataFrame | None = None,
                  commodities: list[str] | None = None) -> pd.DataFrame:
    """Long frame [commodity, scope, month, price, arrivals] on a complete monthly grid.

    ``df`` is the daily ``prices`` table; ``markets`` the configured markets (all roles);
    ``monthly_long`` the optional ``prices_monthly`` table (column ``month``).
    """
    if commodities is not None:
        df = df[df["commodity"].isin(commodities)]
    local = [m for m in markets if m.role == "local"]
    districts = sorted({m.district for m in local})
    tn = df[df["state"] == STATE]
    parts = []
    # districts
    d = tn[tn["district"].isin(districts)]
    if not d.empty:
        m = _monthly(_daily_median(d, ["commodity", "district"]), ["commodity", "district"])
        m["scope"] = m.pop("district").map(district_scope)
        parts.append(m)
    # local basket (same markets as harvest_dist)
    loc = filter_markets(df, local)
    if not loc.empty:
        m = _monthly(_daily_median(loc, ["commodity"]), ["commodity"])
        m["scope"] = SCOPE_LOCAL
        parts.append(m)
    # state
    have_long: set[str] = set()
    if monthly_long is not None and not monthly_long.empty:
        ml = monthly_long[(monthly_long["state"] == STATE)
                          & (monthly_long["district"].fillna("") == "")]
        if commodities is not None:
            ml = ml[ml["commodity"].isin(commodities)]
        if not ml.empty:
            ml = ml.assign(month=pd.to_datetime(ml["month"]).dt.to_period("M").dt.to_timestamp())
            m = (ml.groupby(["commodity", "month"])
                 .agg(price=("modal_price", "median"), arrivals=("arrivals_tonnes", "mean"))
                 .reset_index())
            m["scope"] = SCOPE_STATE
            parts.append(m)
            have_long = set(m["commodity"])
    rest = tn[~tn["commodity"].isin(have_long)]
    if not rest.empty:
        m = _monthly(_daily_median(rest, ["commodity"]), ["commodity"])
        m["scope"] = SCOPE_STATE
        parts.append(m)
    if not parts:
        return pd.DataFrame(columns=PANEL_COLUMNS)
    p = pd.concat(parts, ignore_index=True)[PANEL_COLUMNS]
    p.loc[~(p["price"] > 0), "price"] = np.nan
    return complete_grid(p)


def complete_grid(p: pd.DataFrame) -> pd.DataFrame:
    """Reindex every (commodity, scope) to consecutive months between its first and last
    non-missing price."""
    out = []
    for (c, s), g in p.groupby(["commodity", "scope"], sort=True):
        g = g.dropna(subset=["price"]).sort_values("month")
        if g.empty:
            continue
        idx = pd.date_range(g["month"].min(), g["month"].max(), freq="MS")
        g = g.set_index("month").reindex(idx)
        g.index.name = "month"
        g["commodity"], g["scope"] = c, s
        out.append(g.reset_index())
    if not out:
        return pd.DataFrame(columns=PANEL_COLUMNS)
    return pd.concat(out, ignore_index=True)[PANEL_COLUMNS]


def benchmark_series(df: pd.DataFrame, monthly_long: pd.DataFrame | None = None,
                     commodity: str = "onion", state: str = "MH",
                     district: str = "Nashik") -> pd.DataFrame:
    """[month, price] of the out-of-state benchmark (Nashik onion), empty if absent."""
    d = df[(df["commodity"] == commodity) & (df["state"] == state) & (df["district"] == district)]
    if not d.empty:
        m = _monthly(_daily_median(d, ["commodity"]), ["commodity"])
        return m[["month", "price"]].dropna()
    if monthly_long is not None and not monthly_long.empty:
        ml = monthly_long[(monthly_long["commodity"] == commodity) & (monthly_long["state"] == state)]
        if not ml.empty:
            ml = ml.assign(month=pd.to_datetime(ml["month"]).dt.to_period("M").dt.to_timestamp())
            return ml.groupby("month")["modal_price"].median().rename("price").reset_index()
    return pd.DataFrame(columns=["month", "price"])


def history_months(panel: pd.DataFrame) -> pd.Series:
    """Months with a price, per commodity (max over its scopes)."""
    if panel.empty:
        return pd.Series(dtype=int)
    n = panel.dropna(subset=["price"]).groupby(["commodity", "scope"]).size()
    return n.groupby(level=0).max()


def load_monthly_long(paths) -> pd.DataFrame:
    """The ``prices_monthly`` table from data/karur.duckdb (empty frame if absent)."""
    import duckdb
    if not paths.duckdb.exists():
        return pd.DataFrame()
    con = duckdb.connect(str(paths.duckdb), read_only=True)
    try:
        if "prices_monthly" not in {r[0] for r in con.execute("SHOW TABLES").fetchall()}:
            return pd.DataFrame()
        df = con.execute("SELECT month, state, district, market, commodity, modal_price, "
                         "arrivals_tonnes FROM prices_monthly").df()
    finally:
        con.close()
    df["month"] = pd.to_datetime(df["month"])
    return df


def build_panel(paths, data, commodities: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(monthly panel, Nashik onion benchmark) from the database."""
    from farm.config import load_markets
    markets = load_markets(paths.config / "markets.yaml")
    ml = load_monthly_long(paths)
    panel = monthly_panel(data.df, markets, ml, commodities)
    return panel, benchmark_series(data.df, ml)
