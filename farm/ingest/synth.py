"""SYNTHETIC daily mandi data for development and CI.

NOTHING PRODUCED HERE IS REAL. It exists so the whole pipeline (build-db ->
seasonality -> harvest-dist -> simulate -> report) can run without network
access. Rows carry ``source = "synthetic"`` and every downstream output says so.

Model (log price, per commodity, shared across markets):
    base * inflation trend
    + seasonal cosine peaking in ``peak_month``
    + multi-year cycle (strong cobweb cycle for onion)
    + AR(1) common shock
    + occasional upward spikes that decay (supply shocks)
    + per-market level offset and iid noise
Arrivals move inversely to the seasonal/cycle component.

SYNTHETIC WEATHER (``generate_weather``): daily rain / tmax / tmin / ET0 for every point in
config/weather_points.yaml from 1990, with a seasonal rain climatology (NE monsoon
Oct-Dec main season and SW monsoon Jun-Sep secondary for the Tamil Nadu points; SW
monsoon for Nashik), year-to-year season factors shared by the Tamil Nadu points and an
occasional FAILED NE monsoon (~25% of years at ~30-50% of normal).

INVENTED COUPLING: for VEGETABLE commodities, the NE monsoon of year Y moves prices in
Feb-Apr of Y+1 (2-4 months after the season ends): a log-price bump centred on 15 March
of size ``0.6 * (1 - ratio)`` clipped to [-0.25, 0.7], where ``ratio`` = farm-point
Oct-Dec rain / its synthetic normal. A failed monsoon (ratio ~0.3) gives about +0.4
(+50%); a wet one a mild dip. This link is made up so the weather features have
something to find in the backtest; it is NOT an estimate of how real prices respond to
rain.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from farm.config import Paths, load_crops, load_markets
from farm.schema import COLUMNS


@dataclass(frozen=True)
class SynthParams:
    base: float            # Rs/quintal level at the start of the series
    peak_month: int        # month of the seasonal price peak
    seasonal_amp: float    # log amplitude of the seasonal cosine
    cycle_years: float = 0.0
    cycle_amp: float = 0.0
    vol: float = 0.02      # daily AR(1) shock sigma (log)
    spikes_per_year: float = 0.3
    base_arrivals_t: float = 20.0


#: Made-up but order-of-magnitude-plausible parameters (Rs/quintal).
PARAMS: dict[str, SynthParams] = {
    "onion":            SynthParams(2200, 10, 0.30, cycle_years=3.0, cycle_amp=0.35, vol=0.03, spikes_per_year=0.5, base_arrivals_t=60),
    "tomato":           SynthParams(1000, 7, 0.60, cycle_years=2.0, cycle_amp=0.25, vol=0.05, spikes_per_year=0.8, base_arrivals_t=80),
    "green_chilli":     SynthParams(3000, 8, 0.30, vol=0.03, base_arrivals_t=15),
    "brinjal":          SynthParams(2000, 6, 0.30, vol=0.03, base_arrivals_t=25),
    "bhindi":           SynthParams(2200, 5, 0.30, vol=0.03, base_arrivals_t=15),
    "cluster_beans":    SynthParams(2500, 5, 0.30, vol=0.03, base_arrivals_t=8),
    "coriander_leaves": SynthParams(2500, 5, 0.55, vol=0.05, spikes_per_year=0.6, base_arrivals_t=5),
    "bitter_gourd":     SynthParams(2600, 6, 0.25, vol=0.03, base_arrivals_t=8),
    "ridge_gourd":      SynthParams(2100, 6, 0.25, vol=0.03, base_arrivals_t=8),
    "snake_gourd":      SynthParams(1800, 6, 0.25, vol=0.03, base_arrivals_t=8),
    "water_melon":      SynthParams(1100, 5, 0.35, vol=0.03, base_arrivals_t=30),
    "maize":            SynthParams(1900, 8, 0.10, cycle_years=4.0, cycle_amp=0.08, vol=0.01, spikes_per_year=0.1, base_arrivals_t=100),
    "groundnut":        SynthParams(5800, 8, 0.10, vol=0.01, spikes_per_year=0.1, base_arrivals_t=40),
    "black_gram":       SynthParams(6800, 9, 0.08, cycle_years=3.0, cycle_amp=0.10, vol=0.01, spikes_per_year=0.1, base_arrivals_t=10),
    "green_gram":       SynthParams(7200, 9, 0.08, cycle_years=3.0, cycle_amp=0.10, vol=0.01, spikes_per_year=0.1, base_arrivals_t=10),
    "sesamum":          SynthParams(10500, 9, 0.08, vol=0.01, spikes_per_year=0.1, base_arrivals_t=8),
    "marigold_loose":   SynthParams(4000, 10, 0.50, vol=0.05, spikes_per_year=1.0, base_arrivals_t=5),
    "jasmine":          SynthParams(30000, 1, 0.70, vol=0.05, spikes_per_year=1.0, base_arrivals_t=2),
    # --- added with the crop-catalog expansion (all made up, order of magnitude only)
    "dry_chillies":     SynthParams(14000, 9, 0.15, cycle_years=3.0, cycle_amp=0.15, vol=0.015, base_arrivals_t=10),
    "bottle_gourd":     SynthParams(1200, 6, 0.25, vol=0.03, base_arrivals_t=8),
    "ash_gourd":        SynthParams(1300, 8, 0.20, vol=0.03, base_arrivals_t=8),
    "pumpkin":          SynthParams(1300, 7, 0.25, vol=0.03, base_arrivals_t=10),
    "cucumber":         SynthParams(1800, 5, 0.30, vol=0.03, base_arrivals_t=8),
    "musk_melon":       SynthParams(1800, 5, 0.30, vol=0.03, base_arrivals_t=5),
    "amaranthus":       SynthParams(2000, 6, 0.30, vol=0.04, base_arrivals_t=3),
    "cowpea_veg":       SynthParams(3000, 6, 0.25, vol=0.03, base_arrivals_t=5),
    "lablab":           SynthParams(3500, 5, 0.30, vol=0.03, base_arrivals_t=6),
    "sweet_potato":     SynthParams(1800, 8, 0.20, vol=0.02, base_arrivals_t=5),
    "tapioca":          SynthParams(1000, 3, 0.15, cycle_years=3.0, cycle_amp=0.25, vol=0.015, base_arrivals_t=40),
    "drumstick":        SynthParams(4000, 11, 0.60, vol=0.05, spikes_per_year=0.8, base_arrivals_t=10),
    "turmeric":         SynthParams(8000, 7, 0.08, cycle_years=4.0, cycle_amp=0.30, vol=0.01, spikes_per_year=0.1, base_arrivals_t=20),
    "jowar":            SynthParams(2800, 9, 0.08, vol=0.01, spikes_per_year=0.1, base_arrivals_t=10),
    "bajra":            SynthParams(2300, 9, 0.08, vol=0.01, spikes_per_year=0.1, base_arrivals_t=10),
    "paddy":            SynthParams(2000, 9, 0.05, vol=0.008, spikes_per_year=0.05, base_arrivals_t=50),
    "red_gram":         SynthParams(7000, 10, 0.08, cycle_years=3.0, cycle_amp=0.12, vol=0.01, spikes_per_year=0.1, base_arrivals_t=8),
    "horse_gram":       SynthParams(4500, 10, 0.08, vol=0.01, spikes_per_year=0.1, base_arrivals_t=3),
    "cowpea_grain":     SynthParams(6000, 9, 0.08, vol=0.01, spikes_per_year=0.1, base_arrivals_t=4),
    "sunflower":        SynthParams(5500, 9, 0.06, vol=0.01, spikes_per_year=0.1, base_arrivals_t=5),
    "castor_seed":      SynthParams(5800, 9, 0.06, vol=0.01, spikes_per_year=0.1, base_arrivals_t=5),
    "cotton":           SynthParams(6500, 9, 0.06, cycle_years=3.0, cycle_amp=0.10, vol=0.01, spikes_per_year=0.1, base_arrivals_t=20),
    "chrysanthemum":    SynthParams(6000, 10, 0.50, vol=0.05, spikes_per_year=1.0, base_arrivals_t=3),
    "crossandra":       SynthParams(25000, 1, 0.50, vol=0.05, spikes_per_year=1.0, base_arrivals_t=1),
    "tuberose":         SynthParams(8000, 10, 0.50, vol=0.05, spikes_per_year=1.0, base_arrivals_t=2),
    "curry_leaf":       SynthParams(3000, 7, 0.30, vol=0.04, base_arrivals_t=3),
    "mango":            SynthParams(3500, 2, 0.30, vol=0.03, base_arrivals_t=20),
    "banana":           SynthParams(2000, 10, 0.20, vol=0.02, base_arrivals_t=30),
    "papaya":           SynthParams(1500, 6, 0.20, vol=0.03, base_arrivals_t=10),
    "guava":            SynthParams(3000, 6, 0.30, vol=0.03, base_arrivals_t=6),
    "sapota":           SynthParams(2500, 8, 0.25, vol=0.03, base_arrivals_t=6),
    "amla":             SynthParams(3000, 9, 0.20, vol=0.02, base_arrivals_t=3),
    "lime":             SynthParams(5000, 4, 0.60, vol=0.04, spikes_per_year=0.5, base_arrivals_t=5),
    "pomegranate":      SynthParams(7000, 8, 0.25, vol=0.03, base_arrivals_t=3),
    "tamarind":         SynthParams(9000, 8, 0.10, cycle_years=3.0, cycle_amp=0.15, vol=0.01, base_arrivals_t=5),
}
DEFAULT_PARAMS = SynthParams(2000, 6, 0.25)

SOURCE = "synthetic"
INFLATION = 0.04

#: monthly mean rain (mm) of the synthetic climatology (made up, order of magnitude only)
RAIN_CLIM_TN = [10, 8, 12, 45, 70, 35, 40, 60, 100, 170, 140, 50]
RAIN_CLIM_NASHIK = [2, 1, 2, 3, 15, 150, 230, 190, 160, 60, 15, 5]
NE_FAIL_PROB = 0.25
#: vegetable price response to the NE monsoon (INVENTED, see module docstring)
COUPLING_SLOPE = 0.6
COUPLING_CLIP = (-0.25, 0.7)
COUPLING_PEAK = (3, 15)          # month, day of year Y+1
COUPLING_SD_DAYS = 30.0


def _season_factors(years: list[int], rng: np.random.Generator) -> dict[str, dict[int, float]]:
    ne, sw = {}, {}
    for y in years:
        ne[y] = (rng.uniform(0.3, 0.5) if rng.random() < NE_FAIL_PROB
                 else float(np.exp(rng.normal(0.05, 0.28))))
        sw[y] = rng.uniform(0.5, 0.7) if rng.random() < 0.1 else float(np.exp(rng.normal(0, 0.22)))
    return {"ne": ne, "sw": sw}


def _point_weather(dates: pd.DatetimeIndex, clim: list[float], ne: dict, sw: dict,
                   rng: np.random.Generator, tmax_mean: float, tmax_amp: float, peak_doy: int,
                   jitter: float = 0.12) -> pd.DataFrame:
    n = len(dates)
    mo = dates.month.to_numpy()
    yr = dates.year.to_numpy()
    mean_mm = np.array(clim, dtype=float)[mo - 1] / dates.days_in_month.to_numpy()
    fac = np.ones(n)
    pj = {y: float(np.exp(rng.normal(0, jitter))) for y in np.unique(yr)}
    for i, (m, y) in enumerate(zip(mo, yr)):
        if m in (10, 11, 12):
            fac[i] = ne[y] * pj[y]
        elif m in (6, 7, 8, 9):
            fac[i] = sw[y] * pj[y]
    wet_amount = 14.0
    p_wet = np.clip(mean_mm * fac / wet_amount, 0, 0.75)
    wet = rng.random(n) < p_wet
    amt = rng.exponential(np.maximum(mean_mm * fac / np.maximum(p_wet, 1e-6), 0.1))
    rain = np.where(wet, amt, 0.0)
    doy = dates.day_of_year.to_numpy()
    seas = np.cos(2 * np.pi * (doy - peak_doy) / 365.25)
    dry = np.array([1.0 if (m in (10, 11, 12, 1, 2) and ne.get(y if m >= 10 else y - 1, 1) < 0.6) else 0.0
                    for m, y in zip(mo, yr)])
    tmax = tmax_mean + tmax_amp * seas + 1.0 * dry - 1.5 * wet + rng.normal(0, 1.1, n)
    tmin = tmax - 9.0 + rng.normal(0, 1.0, n)
    et0 = np.clip(4.6 + 1.4 * seas + 0.4 * dry - 1.6 * wet + rng.normal(0, 0.5, n), 0.8, None)
    return pd.DataFrame({"date": dates, "rain_mm": np.round(rain, 1), "tmax": np.round(tmax, 1),
                         "tmin": np.round(tmin, 1), "et0": np.round(et0, 2)})


def generate_weather(paths: Paths, end: date, seed: int = 42,
                     start: date = date(1990, 1, 1)) -> dict:
    """SYNTHETIC daily weather for every point -> data/parquet/synthetic/weather/.

    Returns {"ne_ratio": {year: farm Oct-Dec rain / synthetic normal}, "monthly": frame}.
    """
    from farm.ingest import weather as W
    rng = np.random.default_rng(seed + 7919)
    wc = W.load_weather_config(paths.config / "weather_points.yaml")
    dates = pd.date_range(start, end, freq="D")
    years = list(range(start.year, end.year + 1))
    tn = _season_factors(years, rng)
    nk = _season_factors(years, rng)
    daily = {}
    for p in wc.points:
        if p.key == wc.benchmark_onion:
            daily[p.key] = _point_weather(dates, RAIN_CLIM_NASHIK, nk["ne"], nk["sw"], rng,
                                          tmax_mean=31.0, tmax_amp=4.5, peak_doy=125)
        else:
            daily[p.key] = _point_weather(dates, RAIN_CLIM_TN, tn["ne"], tn["sw"], rng,
                                          tmax_mean=32.5, tmax_amp=3.5, peak_doy=120,
                                          jitter=0.04 if p.key == wc.fallback else 0.12)
    monthly = W.write_weather(paths, daily, synthetic=True, source=SOURCE)
    (W.weather_dir(paths, True) / "_THIS_DATA_IS_SYNTHETIC.txt").write_text(
        "Generated by `farm dev-synth`. Not real weather. Includes an occasional failed NE "
        "monsoon; vegetable prices are coupled to it by an INVENTED rule (see farm/ingest/synth.py).\n")
    f = monthly[(monthly["point"] == wc.fallback) & monthly["month"].dt.month.isin([10, 11, 12])]
    ratio = {}
    for y, g in f.groupby(f["month"].dt.year):
        if len(g) == 3 and g["complete"].all():
            ratio[int(y)] = float(g["rain_mm"].sum() / g["rain_normal"].sum())
    return {"ne_ratio": ratio, "monthly": monthly}


def coupling_bump(dates: pd.DatetimeIndex, ne_ratio: dict[int, float]) -> np.ndarray:
    """INVENTED log-price bump for vegetables after the NE monsoon (see docstring)."""
    out = np.zeros(len(dates))
    for y, r in ne_ratio.items():
        mag = float(np.clip(COUPLING_SLOPE * (1.0 - r), *COUPLING_CLIP))
        if mag == 0:
            continue
        peak = pd.Timestamp(y + 1, *COUPLING_PEAK)
        d = (dates - peak).days.to_numpy()
        out += mag * np.exp(-0.5 * (d / COUPLING_SD_DAYS) ** 2)
    return out


def _commodity_series(
    p: SynthParams, dates: pd.DatetimeIndex, rng: np.random.Generator
) -> tuple[np.ndarray, np.ndarray]:
    """Shared (log-price path, seasonal+cycle driver) for one commodity."""
    n = len(dates)
    t_years = (dates - dates[0]).days.values / 365.25
    doy = dates.day_of_year.values
    peak_doy = (p.peak_month - 1) * 30.4 + 15
    seasonal = p.seasonal_amp * np.cos(2 * np.pi * (doy - peak_doy) / 365.25)
    cycle = 0.0
    if p.cycle_years > 0:
        phase = rng.uniform(0, 2 * np.pi)
        # slightly irregular period, as real cobweb cycles are
        period = p.cycle_years * (1 + 0.15 * np.sin(2 * np.pi * t_years / 7.3))
        cycle = p.cycle_amp * np.sin(2 * np.pi * t_years / period + phase)
    ar = np.zeros(n)
    eps = rng.normal(0, p.vol, n)
    for i in range(1, n):
        ar[i] = 0.97 * ar[i - 1] + eps[i]
    spikes = np.zeros(n)
    n_spikes = rng.poisson(p.spikes_per_year * t_years[-1])
    for _ in range(n_spikes):
        s = rng.integers(0, n)
        mag = rng.uniform(0.3, 0.9)
        tau = rng.uniform(15, 45)
        k = np.arange(n - s)
        spikes[s:] += mag * (1 - np.exp(-k / 5)) * np.exp(-k / tau)
    return np.log(p.base) + INFLATION * t_years + seasonal + cycle + ar + spikes, seasonal + cycle


def generate(
    paths: Paths,
    years: int = 10,
    end: date | None = None,
    seed: int = 42,
) -> dict[str, int]:
    """Write SYNTHETIC Parquet files to data/parquet/synthetic/ (prices) and
    data/parquet/synthetic/weather/ (weather). Returns price row counts per commodity."""
    rng = np.random.default_rng(seed)
    crops = load_crops(paths.config / "crops.yaml")
    markets = load_markets(paths.config / "markets.yaml")
    end = end or date(date.today().year - 1, 12, 31)
    start = date(end.year - years + 1, 1, 1)
    dates = pd.date_range(start, end, freq="D")
    dates = dates[dates.day_of_week != 6]  # mandis mostly closed Sundays
    wx = generate_weather(paths, end=end, seed=seed)
    veg = {c.commodity for c in crops.crops.values()
           if c.category == "vegetable" and c.commodity and c.price_source == "agmarknet"}
    bump = coupling_bump(dates, wx["ne_ratio"])

    variety_for: dict[str, str] = {}
    commodities: list[str] = []
    for c in crops.crops.values():
        if c.price_source != "agmarknet" or not c.commodity:
            continue  # manual_annual / scenario crops have no mandi series
        if c.commodity not in commodities:
            commodities.append(c.commodity)
        if c.variety_filter and c.commodity not in variety_for:
            variety_for[c.commodity] = c.variety_filter[0].title()
    for m in markets:
        for c in m.commodities or []:
            if c not in commodities:
                commodities.append(c)

    out_dir = paths.parquet / SOURCE
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "_THIS_DATA_IS_SYNTHETIC.txt").write_text(
        "Generated by `farm dev-synth`. Not real market data. Delete this folder "
        "once real Agmarknet data is ingested.\n")
    counts: dict[str, int] = {}
    for ckey in commodities:
        p = PARAMS.get(ckey, DEFAULT_PARAMS)
        logp, driver = _commodity_series(p, dates, rng)
        if ckey in veg:
            logp = logp + bump          # INVENTED weather coupling (vegetables only)
        local = [m for m in markets if m.role == "local" and (m.commodities is None or ckey in m.commodities)]
        bench = [m for m in markets if m.role == "benchmark" and m.commodities and ckey in m.commodities]
        # 3-5 local markets per commodity keeps ~45 commodities x 10 years fast
        k = int(rng.integers(min(3, len(local)), min(5, len(local)) + 1)) if local else 0
        chosen = list(rng.choice(np.array(local, dtype=object), size=k, replace=False)) if k else []
        frames = []
        for m in chosen + bench:
            is_bench = m.role == "benchmark"
            offset = rng.normal(-0.15 if is_bench else 0.0, 0.05)
            noise = rng.normal(0, 0.06, len(dates))
            modal = np.exp(logp + offset + noise)
            present = rng.random(len(dates)) > 0.12
            spread_lo = rng.uniform(0.70, 0.92, len(dates))
            spread_hi = rng.uniform(1.08, 1.30, len(dates))
            scale = (8.0 if is_bench else 1.0) * p.base_arrivals_t
            arrivals = scale * np.exp(-1.2 * driver + rng.normal(0, 0.25, len(dates)))
            variety = ("Red" if is_bench else variety_for.get(ckey, "Local"))
            frames.append(pd.DataFrame({
                "date": dates[present],
                "state": m.state, "district": m.district, "market": m.market,
                "commodity": ckey, "variety": variety, "grade": "FAQ",
                "min_price": np.round(modal * spread_lo)[present],
                "max_price": np.round(modal * spread_hi)[present],
                "modal_price": np.round(modal)[present],
                "arrivals_tonnes": np.round(arrivals, 1)[present],
                "source": SOURCE,
            }))
        if not frames:
            continue
        df = pd.concat(frames, ignore_index=True)[COLUMNS]
        df.to_parquet(out_dir / f"{ckey}.parquet", index=False)
        counts[ckey] = len(df)
    return counts
