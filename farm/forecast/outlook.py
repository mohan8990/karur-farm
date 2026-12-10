"""IMD seasonal monsoon outlooks AS ISSUED (config/outlook.yaml) -> the ``outlook_cat`` feature.

Each entry is a forecast published BEFORE the season (not what happened), so using it at
an origin month after its issue date leaks nothing: it is exactly what a farmer could have
read in the newspaper at that time.

Lookup rule (:func:`outlook_at`): at time ``at`` (the last day of the origin month), take
the latest outlook with ``issued <= at`` whose season has not ended yet (NE monsoon ends
31 Dec of its year, SW monsoon 30 Sep). No such outlook -> NaN. In Jan-Mar there is
usually none (the NE season is over and the SW forecast comes in April).

Coding: below = -1, normal = 0, above = +1 (ordinal, so trees and ridge can use it).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from farm.config import load_yaml

SEASONS = ("ne_monsoon", "sw_monsoon")
CATEGORIES = {"below": -1.0, "normal": 0.0, "above": 1.0}
COLUMNS = ["issued", "season", "year", "category", "code", "season_end", "source_url", "issuer", "note"]


class OutlookError(ValueError):
    pass


def season_end(season: str, year: int) -> pd.Timestamp:
    if season == "ne_monsoon":
        return pd.Timestamp(year, 12, 31)
    if season == "sw_monsoon":
        return pd.Timestamp(year, 9, 30)
    raise OutlookError(f"season must be one of {SEASONS}, got {season!r}")


def load_outlooks(path: Path) -> pd.DataFrame:
    """config/outlook.yaml -> frame sorted by issue date (validated)."""
    raw = load_yaml(path) or {}
    rows = []
    for i, e in enumerate(raw.get("outlooks") or []):
        try:
            issued = pd.Timestamp(date.fromisoformat(str(e["issued"])))
            season, year, cat = str(e["season"]), int(e["year"]), str(e["category"]).lower()
        except (KeyError, ValueError) as exc:
            raise OutlookError(f"outlook #{i}: {exc}") from exc
        if cat not in CATEGORIES:
            raise OutlookError(f"outlook #{i}: category must be one of {sorted(CATEGORIES)}, got {cat!r}")
        end = season_end(season, year)
        if issued > end:
            raise OutlookError(f"outlook #{i}: issued {issued.date()} after its season ended {end.date()}")
        rows.append({"issued": issued, "season": season, "year": year, "category": cat,
                     "code": CATEGORIES[cat], "season_end": end, "source_url": e.get("source_url", ""),
                     "issuer": e.get("issuer", ""), "note": e.get("note", "")})
    df = pd.DataFrame(rows, columns=COLUMNS)
    return df.sort_values("issued", kind="stable").reset_index(drop=True)


def outlook_at(outlooks: pd.DataFrame, at) -> dict | None:
    """The outlook in force at ``at`` (see module docstring), or None."""
    at = pd.Timestamp(at)
    ok = outlooks[(outlooks["issued"] <= at) & (outlooks["season_end"] >= at)]
    if ok.empty:
        return None
    return ok.iloc[-1].to_dict()


def outlook_codes(outlooks: pd.DataFrame, origins) -> np.ndarray:
    """``outlook_cat`` for each origin month: the outlook in force on the LAST day of the
    month (the origin month's data is complete only then)."""
    out = []
    for o in pd.to_datetime(pd.Series(origins)):
        r = outlook_at(outlooks, o + pd.offsets.MonthEnd(0))
        out.append(np.nan if r is None else float(r["code"]))
    return np.array(out, dtype=float)


__all__ = ["load_outlooks", "outlook_at", "outlook_codes", "season_end", "CATEGORIES", "OutlookError"]
