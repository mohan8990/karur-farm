"""Tabular view of the crop catalog (``farm crops``, README table)."""

from __future__ import annotations

import pandas as pd

from farm.config import CropConfig

TIER_ORDER = {"A": 0, "B": 1, "C": 2}


def catalog_frame(
    cfg: CropConfig,
    tiers: list[str] | None = None,
    categories: list[str] | None = None,
    multi_year: bool | None = None,
    with_sources: bool = False,
) -> pd.DataFrame:
    """One row per crop: key, names, tier, category, duration, multi-year, price source."""
    rows = []
    tiers_u = {t.upper() for t in tiers} if tiers else None
    cats = {c.lower() for c in categories} if categories else None
    for key, c in cfg.crops.items():
        if tiers_u and c.tier not in tiers_u:
            continue
        if cats and c.category not in cats:
            continue
        if multi_year is not None and c.multi_year != multi_year:
            continue
        if c.multi_year:
            dur = f"{c.crop_life_years:g} y (1st harvest {c.years_to_first_harvest:g} y)"
        else:
            dur = f"{c.duration_days} d"
        row = {
            "crop": key, "name": c.display_name, "tamil": c.tamil_name, "tier": c.tier,
            "category": c.category, "duration": dur, "multi_year": "yes" if c.multi_year else "",
            "price_source": c.price_source,
        }
        if with_sources:
            row["sourced_fields"] = ", ".join(sorted(c.sources)) or "-"
            row["tier_reason"] = c.tier_reason
        rows.append(row)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["_t"] = df["tier"].map(TIER_ORDER)
    return df.sort_values(["_t", "category", "crop"]).drop(columns="_t").reset_index(drop=True)
