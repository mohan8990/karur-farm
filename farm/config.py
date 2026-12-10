"""Project paths and YAML config loading."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import yaml


def project_root() -> Path:
    """Repository root. Override with the KARUR_FARM_ROOT env var."""
    env = os.environ.get("KARUR_FARM_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Paths:
    """All filesystem locations used by the pipeline."""

    root: Path

    @property
    def config(self) -> Path:
        return self.root / "config"

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def raw(self) -> Path:
        return self.data / "raw"

    @property
    def parquet(self) -> Path:
        return self.data / "parquet"

    @property
    def parquet_long(self) -> Path:
        """Long-history (monthly) tables, kept out of the daily ``prices`` table."""
        return self.data / "parquet_long"

    @property
    def manual(self) -> Path:
        return self.data / "manual"

    @property
    def duckdb(self) -> Path:
        return self.data / "karur.duckdb"

    @property
    def reports(self) -> Path:
        return self.root / "reports"


def get_paths(root: Path | None = None) -> Paths:
    return Paths(root or project_root())


def load_yaml(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@dataclass(frozen=True)
class ForecastSettings:
    """config/forecast.yaml (``forecast:`` block); defaults when the file or a key is absent.

    ``margin``, ``min_origins`` and ``horizons`` are the backtest's selection rule (the CLI
    flags ``farm backtest --margin/--min-origins`` override them for one run)."""

    use_weather: bool = True
    margin: float = 0.05
    min_origins: int = 24
    horizons: tuple = tuple(range(1, 10))


def load_forecast_settings(paths: "Paths") -> ForecastSettings:
    p = paths.config / "forecast.yaml"
    raw = (load_yaml(p) or {}).get("forecast", {}) if p.exists() else {}
    raw = raw or {}
    hz = raw.get("horizons")
    return ForecastSettings(
        use_weather=bool(raw.get("use_weather", True)),
        margin=float(raw.get("margin", 0.05)),
        min_origins=int(raw.get("min_origins", 24)),
        horizons=tuple(sorted({int(h) for h in hz})) if hz else tuple(range(1, 10)))


#: Allowed values for the enumerated crop fields (see config/crops.yaml header).
CATEGORIES = ("vegetable", "field", "pulse", "oilseed", "flower", "fruit", "plantation",
              "spice", "medicinal", "fodder", "commercial")
TIERS = ("A", "B", "C")
LEVELS = ("low", "med", "high")
SOILS = ("red", "clay")
MARKET_CHANNELS = ("apmc_mandi", "uzhavar_sandhai", "trader_contract", "exporter",
                   "dairy_coop", "local")
PRICE_SOURCES = ("agmarknet", "manual_annual", "scenario")
IRRIGATION = ("flood", "drip")
#: yield field name -> (unit kind, multiplier to the crop's price unit)
#:   mass crops are priced per quintal (Rs/qtl), count crops per piece (Rs/nos).
YIELD_FIELDS = {
    "yield_t_per_acre": ("mass", 10.0),     # tonnes -> quintals
    "yield_kg_per_acre": ("mass", 0.01),    # kg -> quintals
    "yield_nos_per_acre": ("count", 1.0),   # pieces (coconuts) -> pieces
}
SCENARIO_PRICE_UNITS = {"quintal": 1.0, "kg": 100.0, "nos": 1.0}  # -> Rs per price unit


class CropConfigError(ValueError):
    """crops.yaml (or a data/manual CSV) does not satisfy the schema."""


@dataclass
class Scenario:
    """One row of a ``price_source: scenario`` table. ``price`` is Rs per price unit
    (Rs/quintal for mass crops, Rs/nos for count crops) after unit conversion."""

    name: str
    probability: float
    price: float
    yield_multiplier: float = 1.0


@dataclass
class Crop:
    """One crop's agronomic + economic parameters (see config/crops.yaml).

    Prices inside the model are Rs per *price unit*: Rs/quintal for mass crops
    (every Agmarknet/CEDA series, and manual CSVs after x100 from Rs/kg) and Rs/nos
    for count crops (coconut). ``yield_units`` converts the configured yield into
    the same unit, so revenue = yield_units x price x farmgate_discount.
    """

    key: str
    display_name: str
    commodity: str | None
    duration_days: int
    planting_months: list[int]
    yield_t_per_acre: dict[str, float]   # kept for back-compat: tonnes (or t-equivalent)
    cost_per_acre: dict[str, float]      # sub-annual: buckets; multi-year: recurring/yr
    soil_ok: list[str]
    harvest_span_days: int = 0
    variety_filter: list[str] = field(default_factory=list)
    farmgate_discount: float = 0.85
    enabled: bool = True
    perennial: bool = False              # legacy alias of multi_year
    # --- catalog fields (added with the crop-catalog expansion) ---
    tamil_name: str = ""
    category: str = "vegetable"
    tier: str = "B"
    tier_reason: str = ""
    multi_year: bool = False
    years_to_first_harvest: float = 0.0
    crop_life_years: float = 0.0
    yield_ramp: list[float] = field(default_factory=list)
    harvest_months: list[int] = field(default_factory=list)
    establishment_cost_per_acre: dict[str, float] = field(default_factory=dict)
    water_need: str = "med"
    labour_intensity: str = "med"
    labour_note: str = ""
    market_channel: list[str] = field(default_factory=lambda: ["apmc_mandi"])
    price_source: str = "agmarknet"
    unit_kind: str = "mass"              # mass (Rs/quintal) | count (Rs/nos)
    yield_units_per_acre: dict[str, float] = field(default_factory=dict)
    scenarios: list[Scenario] = field(default_factory=list)
    manual_prices: dict[int, float] = field(default_factory=dict)  # year -> Rs/quintal
    manual_jitter_sigma: float = 0.25
    notes: str = ""
    sources: dict[str, str] = field(default_factory=dict)
    supplementary_series: list[str] = field(default_factory=list)
    #: alternate names / spellings (Tamil transliterations, trade names) for UI search
    aliases: list[str] = field(default_factory=list)
    #: ``manual_annual:<file>`` (data/manual/<file>) -> a per-season price FLOOR (Rs/quintal),
    #: e.g. paddy MSP + Tamil Nadu incentive, sugarcane FRP. "" = no floor.
    price_floor_source: str = ""
    price_floor: dict[int, float] = field(default_factory=dict)   # season year -> Rs/quintal
    #: first month of the marketing season the floor's ``year`` refers to (KMS: Oct; TN paddy: Sep)
    price_floor_season_start_month: int = 10

    def __post_init__(self) -> None:
        if self.perennial:
            self.multi_year = True
        if not self.yield_units_per_acre:
            self.yield_units_per_acre = {k: float(v) * 10.0 for k, v in self.yield_t_per_acre.items()}

    # ---------------- economics
    @property
    def total_cost_per_acre(self) -> float:
        """Sub-annual: cash cost of one planting. Multi-year: recurring cost per year."""
        return float(sum(self.cost_per_acre.values()))

    @property
    def establishment_cost(self) -> float:
        return float(sum(self.establishment_cost_per_acre.values()))

    @property
    def price_unit(self) -> str:
        return "Rs/nos" if self.unit_kind == "count" else "Rs/quintal"

    def yield_t(self, irrigation: str) -> float:
        """Tonnes/acre (mass crops). For count crops returns pieces/1000 (unused by the model)."""
        return self.yield_units(irrigation) / (10.0 if self.unit_kind == "mass" else 1000.0)

    def yield_units(self, irrigation: str) -> float:
        """Yield per acre (per harvest year for multi-year crops) in the crop's price unit
        (quintals or pieces)."""
        y = self.yield_units_per_acre
        return float(y.get(irrigation, y.get("flood", 0.0)))

    # ---------------- multi-year schedule
    def harvest_offsets_years(self) -> list[float]:
        """Years after planting of each annual harvest (multi-year crops)."""
        if not self.multi_year:
            return [0.0]
        out, k = [], 0
        while self.years_to_first_harvest + k <= self.crop_life_years + 1e-9:
            out.append(self.years_to_first_harvest + k)
            k += 1
        return out

    def ramp(self, k: int) -> float:
        if not self.yield_ramp:
            return 1.0
        return float(self.yield_ramp[min(k, len(self.yield_ramp) - 1)])

    def recurring_schedule(self) -> list[tuple[float, float]]:
        """[(years after planting, fraction of a year's recurring cost)] for multi-year crops."""
        life = self.crop_life_years
        out, j = [], 0
        while j < life - 1e-9:
            out.append((float(j), min(1.0, life - j)))
            j += 1
        return out

    def life_cost(self) -> float:
        if not self.multi_year:
            return self.total_cost_per_acre
        return self.establishment_cost + self.total_cost_per_acre * sum(f for _, f in self.recurring_schedule())

    def life_units(self, irrigation: str) -> float:
        if not self.multi_year:
            return self.yield_units(irrigation)
        return self.yield_units(irrigation) * sum(self.ramp(k) for k in range(len(self.harvest_offsets_years())))

    def breakeven_modal(self, irrigation: str) -> float:
        """Price (Rs per price unit; Rs/quintal for mass crops) at which revenue just covers
        cash cost - per planting, or over the whole life for multi-year crops."""
        units = self.life_units(irrigation)
        if units <= 0:
            return float("nan")
        return self.life_cost() / (units * self.farmgate_discount)

    # ---------------- price floor (MSP / FRP)
    @property
    def has_floor(self) -> bool:
        return bool(self.price_floor)

    def floor_for(self, when: "date | None" = None) -> float:
        """Price floor (Rs per price unit) for a harvest on ``when``: the value of the
        marketing season containing that date, or the latest season in the file if the
        date is later (or None). NaN if the crop has no floor. Future seasons reuse the
        latest known value, which is conservative while MSP/FRP keep rising."""
        if not self.price_floor:
            return float("nan")
        years = sorted(self.price_floor)
        if when is None:
            return float(self.price_floor[years[-1]])
        season = when.year if when.month >= self.price_floor_season_start_month else when.year - 1
        ok = [y for y in years if y <= season]
        return float(self.price_floor[ok[-1] if ok else years[0]])

    def apply_floor(self, prices, when: "date | None" = None):
        """``max(price, floor)`` elementwise (unchanged when there is no floor)."""
        import numpy as _np
        f = self.floor_for(when)
        if not _np.isfinite(f):
            return prices
        return _np.maximum(_np.asarray(prices, dtype=float), f)

    def search_label(self) -> str:
        """'<English> / <Tamil> (<key>)' plus aliases: one string, so a substring search
        on it matches any of the names."""
        lab = f"{self.display_name} / {self.tamil_name} ({self.key})" if self.tamil_name \
            else f"{self.display_name} ({self.key})"
        return lab + (f" · {', '.join(self.aliases)}" if self.aliases else "")

    @property
    def occupancy_days(self) -> int:
        return int(round(self.crop_life_years * 365)) if self.multi_year else self.duration_days


@dataclass
class CropConfig:
    crops: dict[str, Crop]
    farmgate_discount: float = 0.85
    irrigation: str = "flood"
    turnaround_days: int = 15
    harvest_window_pad_days: int = 10
    manual_jitter_sigma: float = 0.25
    max_multi_year_share: float = 0.20

    def enabled(self, include_multi_year: bool = False) -> dict[str, Crop]:
        return {k: c for k, c in self.crops.items()
                if c.enabled and (include_multi_year or not c.multi_year)}


def _req(c: dict, key: str, name: str):
    if key not in c or c[key] is None:
        raise CropConfigError(f"crop {name!r}: missing required field {key!r}")
    return c[key]


def _num_dict(d, name: str, fld: str) -> dict[str, float]:
    if not isinstance(d, dict) or not d:
        raise CropConfigError(f"crop {name!r}: {fld} must be a non-empty mapping")
    out = {}
    for k, v in d.items():
        try:
            out[str(k)] = float(v)
        except (TypeError, ValueError):
            raise CropConfigError(f"crop {name!r}: {fld}.{k} is not a number: {v!r}") from None
    return out


def load_manual_prices(path: Path) -> pd.DataFrame:
    """data/manual/<crop>.csv -> DataFrame(year, price_rs_per_kg, source_url, note).

    Unit convention: **Rs per kg** (farm-gate / first-buyer price). Several rows for one
    year are allowed (different reports); the loader averages them per year.
    """
    df = pd.read_csv(path, comment="#")
    need = {"year", "price_rs_per_kg", "source_url", "note"}
    missing = need - set(df.columns)
    if missing:
        raise CropConfigError(f"{path}: missing columns {sorted(missing)}")
    df = df.dropna(subset=["year", "price_rs_per_kg"])
    df["year"] = df["year"].astype(int)
    df["price_rs_per_kg"] = df["price_rs_per_kg"].astype(float)
    if (df["price_rs_per_kg"] <= 0).any():
        raise CropConfigError(f"{path}: non-positive price")
    return df


def load_floor_series(path: Path) -> dict[int, float]:
    """A price-floor CSV -> {season year: Rs per quintal}.

    Accepts ``price_rs_per_quintal`` or ``price_rs_per_kg`` (x100), plus an optional
    ``bonus_rs_per_quintal`` (state incentive, blank = 0) that is added. Several rows per
    year are averaged. ``#`` lines are comments."""
    df = pd.read_csv(path, comment="#")
    if "year" not in df.columns:
        raise CropConfigError(f"{path}: needs a 'year' column")
    if "price_rs_per_quintal" in df.columns:
        price = pd.to_numeric(df["price_rs_per_quintal"], errors="coerce")
    elif "price_rs_per_kg" in df.columns:
        price = pd.to_numeric(df["price_rs_per_kg"], errors="coerce") * 100.0
    else:
        raise CropConfigError(f"{path}: needs price_rs_per_quintal or price_rs_per_kg")
    if "bonus_rs_per_quintal" in df.columns:
        price = price + pd.to_numeric(df["bonus_rs_per_quintal"], errors="coerce").fillna(0.0)
    out = pd.DataFrame({"year": pd.to_numeric(df["year"], errors="coerce"), "p": price}).dropna()
    if out.empty or (out["p"] <= 0).any():
        raise CropConfigError(f"{path}: empty or non-positive floor prices")
    return {int(y): float(v) for y, v in out.groupby("year")["p"].mean().items()}


def _parse_floor(name: str, spec: str, manual_dir: Path | None) -> dict[int, float]:
    kind, _, fname = str(spec).partition(":")
    if kind != "manual_annual" or not fname:
        raise CropConfigError(f"crop {name!r}: price_floor_source must be 'manual_annual:<file>' (got {spec!r})")
    if manual_dir is None:
        return {}
    path = manual_dir / fname
    if not path.exists():
        raise CropConfigError(f"crop {name!r}: price floor file {path} is missing")
    return load_floor_series(path)


def _parse_crop(key: str, c: dict, disc: float, manual_dir: Path | None, jitter: float) -> Crop:
    name = key
    if not isinstance(c, dict):
        raise CropConfigError(f"crop {name!r}: entry must be a mapping")
    category = c.get("category", "vegetable")
    tier = str(c.get("tier", "B"))
    price_source = c.get("price_source", "agmarknet")
    for fld, val, allowed in (("category", category, CATEGORIES), ("tier", tier, TIERS),
                              ("price_source", price_source, PRICE_SOURCES),
                              ("water_need", c.get("water_need", "med"), LEVELS),
                              ("labour_intensity", c.get("labour_intensity", "med"), LEVELS)):
        if val not in allowed:
            raise CropConfigError(f"crop {name!r}: {fld}={val!r} not in {allowed}")
    if tier == "C" and not c.get("tier_reason"):
        raise CropConfigError(f"crop {name!r}: tier C needs a one-line tier_reason")
    soil = list(c.get("soil_ok", ["red"]))
    if not soil or any(s not in SOILS for s in soil):
        raise CropConfigError(f"crop {name!r}: soil_ok {soil} must be a subset of {SOILS}")
    channels = c.get("market_channel", ["apmc_mandi"])
    channels = [channels] if isinstance(channels, str) else list(channels)
    if not channels or any(m not in MARKET_CHANNELS for m in channels):
        raise CropConfigError(f"crop {name!r}: market_channel {channels} not in {MARKET_CHANNELS}")
    months = [int(m) for m in _req(c, "planting_months", name)]
    if not months or any(m < 1 or m > 12 for m in months):
        raise CropConfigError(f"crop {name!r}: planting_months must be 1-12")
    multi = bool(c.get("multi_year", c.get("perennial", False)))

    # yield: exactly one of the YIELD_FIELDS
    present = [f for f in YIELD_FIELDS if f in c]
    if len(present) != 1:
        raise CropConfigError(f"crop {name!r}: give exactly one of {list(YIELD_FIELDS)}")
    yfield = present[0]
    unit_kind, mult = YIELD_FIELDS[yfield]
    ydict = _num_dict(c[yfield], name, yfield)
    if "flood" not in ydict or any(k not in IRRIGATION for k in ydict):
        raise CropConfigError(f"crop {name!r}: {yfield} needs 'flood' (and optional 'drip')")
    yunits = {k: v * mult for k, v in ydict.items()}
    yt = {k: v / 10.0 for k, v in yunits.items()} if unit_kind == "mass" else {}

    # cost
    cost = c.get("cost_per_acre")
    est: dict[str, float] = {}
    if multi:
        if not isinstance(cost, dict) or "establishment" not in cost or "recurring" not in cost:
            raise CropConfigError(f"crop {name!r}: multi-year cost_per_acre needs "
                                  "'establishment' and 'recurring' (per year) mappings")
        est = _num_dict(cost["establishment"], name, "cost_per_acre.establishment")
        cost = _num_dict(cost["recurring"], name, "cost_per_acre.recurring")
        for fld in ("years_to_first_harvest", "crop_life_years"):
            _req(c, fld, name)
        if float(c["crop_life_years"]) <= float(c["years_to_first_harvest"]):
            raise CropConfigError(f"crop {name!r}: crop_life_years must exceed years_to_first_harvest")
    else:
        cost = _num_dict(cost, name, "cost_per_acre")

    commodity = c.get("commodity")
    scenarios: list[Scenario] = []
    manual: dict[int, float] = {}
    if unit_kind == "count" and price_source != "scenario":
        raise CropConfigError(f"crop {name!r}: count-unit yields need price_source: scenario")
    if price_source == "agmarknet" and not commodity:
        raise CropConfigError(f"crop {name!r}: price_source agmarknet needs a commodity key")
    if price_source == "scenario":
        unit = c.get("scenario_price_unit", "nos" if unit_kind == "count" else "kg")
        if unit not in SCENARIO_PRICE_UNITS or (unit == "nos") != (unit_kind == "count"):
            raise CropConfigError(f"crop {name!r}: scenario_price_unit {unit!r} does not fit the yield unit")
        rows = c.get("scenarios") or []
        if not rows:
            raise CropConfigError(f"crop {name!r}: price_source scenario needs a scenarios: list")
        for r in rows:
            try:
                scenarios.append(Scenario(str(r["name"]), float(r["probability"]),
                                          float(r["price"]) * SCENARIO_PRICE_UNITS[unit],
                                          float(r.get("yield_multiplier", 1.0))))
            except (KeyError, TypeError, ValueError):
                raise CropConfigError(f"crop {name!r}: bad scenario row {r!r}") from None
        tot = sum(s.probability for s in scenarios)
        if abs(tot - 1.0) > 1e-6 or any(s.probability < 0 or s.price <= 0 for s in scenarios):
            raise CropConfigError(f"crop {name!r}: scenario probabilities must sum to 1 (got {tot})")
    if price_source == "manual_annual" and manual_dir is not None:
        path = manual_dir / f"{key}.csv"
        if not path.exists():
            raise CropConfigError(f"crop {name!r}: price_source manual_annual but {path} is missing")
        df = load_manual_prices(path)
        manual = {int(y): float(p) * 100.0 for y, p in df.groupby("year")["price_rs_per_kg"].mean().items()}
        recent = c.get("manual_recent_years")
        if recent:
            keep = sorted(manual)[-int(recent):]
            manual = {y: manual[y] for y in keep}
        if len(manual) < 2:
            raise CropConfigError(f"crop {name!r}: {path} needs at least 2 years")

    return Crop(
        key=key,
        display_name=c.get("display_name", key),
        commodity=commodity,
        duration_days=int(_req(c, "duration_days", name)),
        planting_months=months,
        yield_t_per_acre=yt,
        cost_per_acre=cost,
        soil_ok=soil,
        harvest_span_days=int(c.get("harvest_span_days", 0)),
        variety_filter=list(c.get("variety_filter") or []),
        farmgate_discount=float(c.get("farmgate_discount", disc)),
        enabled=bool(c.get("enabled", True)),
        tamil_name=str(c.get("tamil_name", "")),
        category=category,
        tier=tier,
        tier_reason=str(c.get("tier_reason", "")),
        multi_year=multi,
        years_to_first_harvest=float(c.get("years_to_first_harvest", 0.0)),
        crop_life_years=float(c.get("crop_life_years", 0.0)),
        yield_ramp=[float(x) for x in c.get("yield_ramp") or []],
        harvest_months=[int(m) for m in c.get("harvest_months") or []],
        establishment_cost_per_acre=est,
        water_need=c.get("water_need", "med"),
        labour_intensity=c.get("labour_intensity", "med"),
        labour_note=str(c.get("labour_note", "")),
        market_channel=channels,
        price_source=price_source,
        unit_kind=unit_kind,
        yield_units_per_acre=yunits,
        scenarios=scenarios,
        manual_prices=manual,
        manual_jitter_sigma=float(c.get("manual_jitter_sigma", jitter)),
        notes=str(c.get("notes", "")).strip(),
        sources=dict(c.get("sources") or {}),
        supplementary_series=list(c.get("supplementary_series") or []),
        aliases=[str(a) for a in (c.get("aliases") or [])],
        price_floor_source=str(c.get("price_floor_source") or ""),
        price_floor=(_parse_floor(name, c["price_floor_source"], manual_dir)
                     if c.get("price_floor_source") else {}),
        price_floor_season_start_month=int(c.get("price_floor_season_start_month", 10)),
    )


def load_crops(path: Path, manual_dir: Path | None = None) -> CropConfig:
    """Load and validate config/crops.yaml.

    ``manual_dir`` holds the ``price_source: manual_annual`` CSVs; default is
    ``<project>/data/manual`` (two levels up from config/crops.yaml).
    """
    raw = load_yaml(path)
    d = raw.get("defaults", {})
    disc = float(d.get("farmgate_discount", 0.85))
    jitter = float(d.get("manual_price_jitter_sigma", 0.25))
    if manual_dir is None:
        manual_dir = Path(path).resolve().parent.parent / "data" / "manual"
    crops: dict[str, Crop] = {}
    for key, c in raw["crops"].items():
        crops[key] = _parse_crop(key, c, disc, manual_dir, jitter)
    return CropConfig(
        crops=crops,
        farmgate_discount=disc,
        irrigation=str(d.get("irrigation", "flood")),
        turnaround_days=int(d.get("turnaround_days", 15)),
        harvest_window_pad_days=int(d.get("harvest_window_pad_days", 10)),
        manual_jitter_sigma=jitter,
        max_multi_year_share=float(d.get("max_multi_year_share", 0.20)),
    )


@dataclass
class Plot:
    id: str
    acres: float
    soil: str
    water_source: str | None = None


def load_plots(path: Path) -> list[Plot]:
    raw = load_yaml(path)
    return [
        Plot(id=str(p["id"]), acres=float(p["acres"]), soil=str(p["soil"]),
             water_source=p.get("water_source"))
        for p in raw["plots"]
    ]


@dataclass
class Market:
    state: str
    district: str
    market: str
    aliases: list[str]
    role: str = "local"
    commodities: list[str] | None = None  # None = all configured commodities
    district_id: int | None = None
    market_id: int | None = None


def load_markets(path: Path) -> list[Market]:
    raw = load_yaml(path)
    out = []
    for m in raw["markets"]:
        out.append(Market(
            state=m["state"], district=m["district"], market=m["market"],
            aliases=list(m.get("aliases") or [m["market"]]),
            role=m.get("role", "local"), commodities=m.get("commodities"),
            district_id=m.get("district_id"), market_id=m.get("market_id"),
        ))
    return out


def load_ids(path: Path) -> dict[str, Any]:
    return load_yaml(path)
