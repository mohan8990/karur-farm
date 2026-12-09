"""Monthly seasonal price index and year-over-year volatility.

Seasonal index for (commodity, variety, market, month) =
    mean over years of  [ median modal price in that month / median modal price in that year ]
Only years with at least ``min_months`` months of data are used, so a partial
first/last year does not bias the annual denominator.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

GROUP = ["commodity", "variety", "market"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Reference categorical/neutral inks (see dataviz palette): one series per panel.
INK = "#191919"
INK_2 = "#666666"
SERIES = "#257de0"
BAND = "#cce3fd"
GRID = "#e6e6e6"


def _with_ym(df: pd.DataFrame) -> pd.DataFrame:
    return df.assign(year=df["date"].dt.year, month=df["date"].dt.month)


def seasonal_index(df: pd.DataFrame, min_months: int = 8) -> pd.DataFrame:
    """Long table: commodity, variety, market, month, index, index_std, n_years."""
    d = _with_ym(df)
    monthly = d.groupby(GROUP + ["year", "month"])["modal_price"].median().rename("m_med").reset_index()
    cover = monthly.groupby(GROUP + ["year"])["month"].nunique().rename("n_months").reset_index()
    annual = d.groupby(GROUP + ["year"])["modal_price"].median().rename("y_med").reset_index()
    annual = annual.merge(cover, on=GROUP + ["year"])
    annual = annual[annual["n_months"] >= min_months]
    m = monthly.merge(annual, on=GROUP + ["year"], how="inner")
    m["ratio"] = m["m_med"] / m["y_med"]
    out = (m.groupby(GROUP + ["month"])["ratio"]
           .agg(index="mean", index_std="std", n_years="count").reset_index())
    return out


def yoy_volatility(df: pd.DataFrame, min_months: int = 8) -> pd.DataFrame:
    """Per series: n_years, std of log year-over-year change in the annual median price."""
    d = _with_ym(df)
    cover = d.groupby(GROUP + ["year"])["month"].nunique()
    annual = d.groupby(GROUP + ["year"])["modal_price"].median()
    annual = annual[cover >= min_months].reset_index()
    rows = []
    for key, g in annual.groupby(GROUP):
        g = g.sort_values("year")
        lr = np.diff(np.log(g["modal_price"].to_numpy()))
        rows.append(dict(zip(GROUP, key), n_years=len(g),
                         annual_median=float(g["modal_price"].median()),
                         yoy_log_std=float(np.std(lr, ddof=1)) if len(lr) > 1 else np.nan,
                         max_yoy_change=float(np.max(np.abs(np.exp(lr) - 1))) if len(lr) else np.nan))
    return pd.DataFrame(rows)


def summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per series: peak/trough month, peak/trough ratio, YoY volatility."""
    idx = seasonal_index(df)
    if idx.empty:
        return pd.DataFrame()
    rows = []
    for key, g in idx.groupby(GROUP):
        g = g.set_index("month")["index"]
        rows.append(dict(zip(GROUP, key), peak_month=MONTHS[int(g.idxmax()) - 1],
                         trough_month=MONTHS[int(g.idxmin()) - 1],
                         peak_index=round(float(g.max()), 2), trough_index=round(float(g.min()), 2),
                         peak_to_trough=round(float(g.max() / g.min()), 2)))
    s = pd.DataFrame(rows)
    vol = yoy_volatility(df)
    if not vol.empty:
        s = s.merge(vol, on=GROUP, how="left")
    return s


def wide_table(idx: pd.DataFrame) -> pd.DataFrame:
    """Pivot the long index into one row per series, columns Jan..Dec."""
    w = idx.pivot_table(index=GROUP, columns="month", values="index").round(2)
    w.columns = [MONTHS[int(c) - 1] for c in w.columns]
    return w.reset_index()


def plot_small_multiples(idx: pd.DataFrame, out_path: Path, title_note: str = "") -> Path:
    """One panel per commodity/variety: median seasonal index across markets, IQR band."""
    keys = sorted(idx.groupby(["commodity", "variety"]).groups.keys())
    n = len(keys)
    ncols = 4
    nrows = max(1, int(np.ceil(n / ncols)))
    fig, axes = plt.subplots(nrows, ncols, figsize=(3.4 * ncols, 2.4 * nrows), sharex=True, squeeze=False)
    for ax in axes.flat:
        ax.set_visible(False)
    for ax, (c, v) in zip(axes.flat, keys):
        ax.set_visible(True)
        g = idx[(idx["commodity"] == c) & (idx["variety"] == v)]
        q = g.groupby("month")["index"].quantile([0.25, 0.5, 0.75]).unstack()
        x = q.index.to_numpy()
        ax.fill_between(x, q[0.25], q[0.75], color=BAND, linewidth=0)
        ax.plot(x, q[0.5], color=SERIES, linewidth=2)
        ax.axhline(1.0, color=INK_2, linewidth=0.8, linestyle=(0, (2, 2)))
        n_m = g["market"].nunique()
        ax.set_title(f"{c} / {v}  ({n_m} mkts)", fontsize=9, color=INK, loc="left")
        ax.set_xticks([1, 4, 7, 10])
        ax.set_xticklabels(["Jan", "Apr", "Jul", "Oct"], fontsize=8, color=INK_2)
        ax.tick_params(axis="y", labelsize=8, colors=INK_2)
        ax.grid(axis="y", color=GRID, linewidth=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(GRID)
    fig.suptitle("Seasonal price index (month median / annual median; line = median across "
                 "markets, band = IQR across markets)" + (f"\n{title_note}" if title_note else ""),
                 fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=130)
    plt.close(fig)
    return out_path
