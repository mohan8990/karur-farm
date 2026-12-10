"""Weather history (Open-Meteo archive = ERA5 reanalysis) and the 16-day forecast.

Archive API (no key, free for non-commercial use)::

    GET https://archive-api.open-meteo.com/v1/archive?latitude=..&longitude=..
        &start_date=1990-01-01&end_date=<today>
        &daily=precipitation_sum,temperature_2m_max,temperature_2m_min,et0_fao_evapotranspiration
        &timezone=Asia/Kolkata
    -> {"latitude", "longitude", "timezone", "daily_units": {...},
        "daily": {"time": ["1990-01-01", ...], "precipitation_sum": [...], ...}}
       (HTTP 400 {"error": true, "reason": "..."} on bad input; recent days can be null)

Design
------
* Points come from ``config/weather_points.yaml``: the farm, the five quick-profile
  district centroids and Nashik (onion benchmark).
* Each point is fetched in decade chunks (1990-1999, 2000-2009, 2010-2019, 2020-<last
  year>) plus one chunk for the current year. Raw JSON is cached per chunk under
  ``data/raw/weather/archive/<point>/<start>_<end>.json`` (atomic writes). A chunk is
  closed once it was fetched more than ``ERA5_LAG_DAYS`` after its end; only open
  chunks (in practice the current year) are fetched again, and only when the cached
  copy is older than ``max_age_hours``. That is the incremental refresh.
* Outputs: ``data/parquet/weather/<point>.parquet`` (daily: date, rain_mm, tmax, tmin,
  et0) and ``data/parquet/weather/monthly.parquet`` (all points; see
  :func:`monthly_aggregate` and :func:`add_anomalies`).
* ``farm dev-synth`` writes the same files with SYNTHETIC weather to
  ``data/parquet/synthetic/weather/``; :func:`load_monthly` / :func:`load_daily` prefer
  real data and fall back to synthetic, like ``build-db --include-synthetic auto``.

NETWORK CAVEAT: written against Open-Meteo's documented response shape; the development
sandbox could not reach open-meteo.com, so parsing is tested with JSON fixtures only.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import requests

from farm.config import Paths, load_yaml

log = logging.getLogger(__name__)

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEZONE = "Asia/Kolkata"
ARCHIVE_VARS = ("precipitation_sum", "temperature_2m_max", "temperature_2m_min",
                "et0_fao_evapotranspiration")
FORECAST_VARS = ("precipitation_sum", "precipitation_probability_max", "temperature_2m_max",
                 "temperature_2m_min", "et0_fao_evapotranspiration", "wind_speed_10m_max")
#: Open-Meteo name -> our column
RENAME = {"time": "date", "precipitation_sum": "rain_mm", "temperature_2m_max": "tmax",
          "temperature_2m_min": "tmin", "et0_fao_evapotranspiration": "et0",
          "precipitation_probability_max": "rain_prob", "wind_speed_10m_max": "wind_max"}
DAILY_COLUMNS = ["date", "rain_mm", "tmax", "tmin", "et0"]
MONTHLY_COLUMNS = ["point", "month", "n_days", "complete", "rain_mm", "rain_days", "tmax_mean",
                   "tmin_mean", "et0_sum", "rain_normal", "tmax_normal", "et0_normal",
                   "normal_years", "rain_anom", "tmax_anom", "et0_anom", "source"]
#: ERA5 (and so the archive API) runs ~5 days behind real time; a chunk fetched less
#: than this many days after its end may still be filling in
ERA5_LAG_DAYS = 10
WEATHER_DIR = "weather"
SYNTH_WEATHER_DIR = Path("synthetic") / "weather"
DEFAULT_HEADERS = {"User-Agent": "karur-farm/0.1 (personal crop-planning research; cached)",
                   "Accept": "application/json"}


class WeatherError(RuntimeError):
    """Open-Meteo answered with an error or an unexpected shape."""


class WeatherUnreachable(RuntimeError):
    """The Open-Meteo host cannot be reached."""


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class WeatherPoint:
    key: str
    name: str
    lat: float
    lon: float
    role: str = "district"
    districts: tuple = ()


@dataclass
class WeatherConfig:
    points: list[WeatherPoint]
    fallback: str = "farm"
    benchmark_onion: str = "nashik"
    start: date = date(1990, 1, 1)
    normal_years: tuple[int, int] = (1991, 2020)
    rainy_day_mm: float = 2.5
    by_key: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.by_key = {p.key: p for p in self.points}

    def point_for_district(self, district: str | None) -> str:
        """Weather point key for a district name (markets.yaml spelling); fallback = farm."""
        d = (district or "").strip().lower()
        for p in self.points:
            if d and d in {x.lower() for x in p.districts}:
                return p.key
        return self.fallback


def load_weather_config(path: Path) -> WeatherConfig:
    raw = load_yaml(path)
    pts = [WeatherPoint(key=str(p["key"]), name=str(p.get("name", p["key"])), lat=float(p["lat"]),
                        lon=float(p["lon"]), role=str(p.get("role", "district")),
                        districts=tuple(p.get("districts") or ())) for p in raw["points"]]
    ny = raw.get("normal_years") or [1991, 2020]
    return WeatherConfig(points=pts, fallback=str(raw.get("fallback", "farm")),
                         benchmark_onion=str(raw.get("benchmark_onion", "nashik")),
                         start=date.fromisoformat(str(raw.get("start", "1990-01-01"))),
                         normal_years=(int(ny[0]), int(ny[1])),
                         rainy_day_mm=float(raw.get("rainy_day_mm", 2.5)))


# --------------------------------------------------------------------------
# Chunks + cache
# --------------------------------------------------------------------------


def archive_chunks(start: date, today: date) -> list[tuple[date, date]]:
    """Decade chunks through 31 Dec of last year, plus [1 Jan this year, today]."""
    out = []
    last_closed = date(today.year - 1, 12, 31)
    y = start.year
    while date(y, 1, 1) <= last_closed:
        s = max(start, date(y, 1, 1))
        e = min(last_closed, date(y - y % 10 + 9, 12, 31))
        out.append((s, e))
        y = e.year + 1
    cur = max(start, date(today.year, 1, 1))
    if cur <= today:
        out.append((cur, today))
    return out


def archive_params(p: WeatherPoint, s: date, e: date) -> dict:
    return {"latitude": p.lat, "longitude": p.lon, "start_date": s.isoformat(),
            "end_date": e.isoformat(), "daily": ",".join(ARCHIVE_VARS), "timezone": TIMEZONE}


def archive_url(p: WeatherPoint, s: date, e: date) -> str:
    """The full GET URL (for logs and --dry-run)."""
    return requests.Request("GET", ARCHIVE_URL, params=archive_params(p, s, e)).prepare().url


def cache_path(raw_root: Path, point: str, s: date, e: date) -> Path:
    return raw_root / "weather" / "archive" / point / f"{s:%Y%m%d}_{e:%Y%m%d}.json"


def needs_fetch(path: Path, end: date, today: date, max_age_hours: float = 20.0,
                force: bool = False, now: float | None = None) -> bool:
    """Missing/empty -> fetch. ``force`` -> fetch. A chunk is still *open* if it ends
    within ``ERA5_LAG_DAYS`` of the day its cache file was written (or of today when
    that is earlier); an open chunk is fetched again once its cache is older than
    ``max_age_hours``. Closed chunks are never fetched again."""
    if force or not path.exists() or path.stat().st_size == 0:
        return True
    mtime = path.stat().st_mtime
    written = datetime.fromtimestamp(mtime).date()
    if written > end + timedelta(days=ERA5_LAG_DAYS):
        return False                                   # fetched after ERA5 caught up
    now = time.time() if now is None else now
    return now - mtime > max_age_hours * 3600


# --------------------------------------------------------------------------
# Parsing + aggregation
# --------------------------------------------------------------------------


def parse_daily(payload: dict, variables=ARCHIVE_VARS) -> pd.DataFrame:
    """Open-Meteo JSON -> daily frame [date, rain_mm, tmax, tmin, et0 (+ forecast vars)]."""
    if not isinstance(payload, dict):
        raise WeatherError(f"unexpected JSON: {str(payload)[:200]}")
    if payload.get("error"):
        raise WeatherError(f"Open-Meteo error: {payload.get('reason', payload)}")
    daily = payload.get("daily")
    if not isinstance(daily, dict) or "time" not in daily:
        raise WeatherError(f"no 'daily' block in response: {str(payload)[:200]}")
    n = len(daily["time"])
    cols = {"time": daily["time"]}
    for v in variables:
        vals = daily.get(v)
        if vals is None:
            vals = [None] * n
        if len(vals) != n:
            raise WeatherError(f"daily.{v} has {len(vals)} values for {n} days")
        cols[v] = vals
    df = pd.DataFrame(cols).rename(columns=RENAME)
    df["date"] = pd.to_datetime(df["date"])
    for c in df.columns:
        if c != "date":
            df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    return df


def combine_chunks(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Concatenate chunk frames; for overlapping dates keep the later chunk's value;
    drop trailing days where every variable is missing (ERA5 not yet available)."""
    if not frames:
        return pd.DataFrame(columns=DAILY_COLUMNS)
    d = pd.concat(frames, ignore_index=True).drop_duplicates("date", keep="last").sort_values("date")
    vals = d[[c for c in DAILY_COLUMNS if c != "date"]]
    has = vals.notna().any(axis=1).to_numpy()
    if has.any():
        d = d.iloc[: int(np.flatnonzero(has)[-1]) + 1]
    else:
        d = d.iloc[:0]
    return d[DAILY_COLUMNS].reset_index(drop=True)


def monthly_aggregate(daily: pd.DataFrame, point: str, rainy_day_mm: float = 2.5,
                      source: str = "open-meteo") -> pd.DataFrame:
    """Daily -> monthly: rain_mm (sum), rain_days (days >= ``rainy_day_mm``), tmax_mean,
    tmin_mean, et0_sum, n_days (days with rain data) and ``complete`` (every day of the
    month has rain, tmax and et0). Incomplete months are kept but get no anomalies."""
    if daily.empty:
        return pd.DataFrame(columns=MONTHLY_COLUMNS)
    d = daily.assign(month=daily["date"].dt.to_period("M").dt.to_timestamp(),
                     _ok=daily[["rain_mm", "tmax", "et0"]].notna().all(axis=1),
                     _wet=(daily["rain_mm"] >= rainy_day_mm).astype(int))
    g = d.groupby("month")
    m = pd.DataFrame({
        "n_days": g["rain_mm"].count(),
        "rain_mm": g["rain_mm"].sum(min_count=1),
        "rain_days": g["_wet"].sum(),
        "tmax_mean": g["tmax"].mean(),
        "tmin_mean": g["tmin"].mean(),
        "et0_sum": g["et0"].sum(min_count=1),
        "_full": g["_ok"].all(),
    }).reset_index()
    dim = m["month"].dt.days_in_month
    m["complete"] = (m["n_days"] == dim) & m["_full"]
    m["point"] = point
    m["source"] = source
    return m.drop(columns="_full")


def add_anomalies(m: pd.DataFrame, normal_years: tuple[int, int] = (1991, 2020),
                  min_years: int = 10) -> pd.DataFrame:
    """Add per-calendar-month normals and anomalies, per point.

    * ``rain_normal`` / ``tmax_normal`` / ``et0_normal``: mean over the complete months
      of ``normal_years`` (1991-2020); if fewer than ``min_years`` such years exist for a
      calendar month, the mean over every complete year available (``normal_years`` column
      = years used).
    * ``rain_anom = log((rain_mm + 1) / (rain_normal + 1))`` (0 = normal, -0.69 = half)
    * ``tmax_anom = tmax_mean - tmax_normal`` (deg C)
    * ``et0_anom  = log((et0_sum + 1) / (et0_normal + 1))``
    Anomalies are NaN for incomplete months.
    """
    if m.empty:
        return m.reindex(columns=MONTHLY_COLUMNS)
    out = []
    lo, hi = normal_years
    for pt, g in m.groupby("point", sort=False):
        g = g.copy()
        g["cal"] = g["month"].dt.month
        ok = g[g["complete"]]
        win = ok[(ok["month"].dt.year >= lo) & (ok["month"].dt.year <= hi)]
        nwin = win.groupby("cal")["rain_mm"].size()
        norms = []
        for cal in range(1, 13):
            base = win if nwin.get(cal, 0) >= min_years else ok
            b = base[base["cal"] == cal]
            norms.append({"cal": cal, "rain_normal": b["rain_mm"].mean(), "tmax_normal": b["tmax_mean"].mean(),
                          "et0_normal": b["et0_sum"].mean(), "normal_years": int(len(b))})
        g = g.merge(pd.DataFrame(norms), on="cal", how="left")
        c = g["complete"].astype(bool)
        g["rain_anom"] = np.log((g["rain_mm"] + 1) / (g["rain_normal"] + 1)).where(c)
        g["tmax_anom"] = (g["tmax_mean"] - g["tmax_normal"]).where(c)
        g["et0_anom"] = np.log((g["et0_sum"] + 1) / (g["et0_normal"] + 1)).where(c)
        out.append(g.drop(columns="cal"))
    r = pd.concat(out, ignore_index=True)
    return r.reindex(columns=MONTHLY_COLUMNS)


def daily_normal(monthly: pd.DataFrame, point: str, dates: pd.DatetimeIndex) -> pd.Series:
    """Normal rain per day for ``dates`` (monthly normal / days in month)."""
    m = monthly[monthly["point"] == point]
    if m.empty:
        return pd.Series(np.nan, index=dates)
    nm = m.assign(cal=m["month"].dt.month).groupby("cal")["rain_normal"].first()
    return pd.Series(nm.reindex(dates.month).to_numpy() / dates.days_in_month.to_numpy(), index=dates)


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------


class GetClient:
    """GET JSON with polite spacing and retries (exponential backoff)."""

    def __init__(self, sleep_s: float = 0.5, retries: int = 3, backoff_s: float = 2.0,
                 timeout: tuple[float, float] = (10.0, 60.0), session: requests.Session | None = None,
                 sleeper: Callable[[float], None] = time.sleep) -> None:
        self.sleep_s, self.retries, self.backoff_s, self.timeout = sleep_s, retries, backoff_s, timeout
        self.session = session or requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self._sleep = sleeper
        self._last = 0.0

    def get_json(self, url: str, params: dict) -> dict:
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            wait_s = self.sleep_s - (time.monotonic() - self._last)
            if wait_s > 0:
                self._sleep(wait_s)
            self._last = time.monotonic()
            try:
                r = self.session.get(url, params=params, timeout=self.timeout)
                if r.status_code == 400:            # bad request: retrying will not help
                    try:
                        body = r.json()
                    except ValueError:
                        body = {"reason": r.text[:200]}
                    raise WeatherError(f"HTTP 400: {body.get('reason', body)}")
                if r.status_code >= 500 or r.status_code == 429:
                    raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
                r.raise_for_status()
                return r.json()
            except WeatherError:
                raise
            except (requests.RequestException, ValueError) as exc:
                last = exc
                if attempt < self.retries:
                    self._sleep(self.backoff_s * (2 ** attempt))
        raise WeatherError(f"giving up on {url}: {last}")


def preflight(url: str = ARCHIVE_URL, timeout: float = 10.0, session: requests.Session | None = None) -> None:
    """One cheap request so an offline machine fails in seconds."""
    sess = session or requests.Session()
    try:
        sess.get(url, timeout=timeout, headers=DEFAULT_HEADERS)
    except requests.RequestException as exc:
        raise WeatherUnreachable(f"cannot reach {url}: {exc}") from exc


def _write_atomic(path: Path, text: str) -> None:
    from farm.ingest.ceda import atomic_write_text
    atomic_write_text(path, text)


def _write_parquet(df: pd.DataFrame, dest: Path) -> None:
    import os
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.tmp")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, dest)


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------


def weather_dir(paths: Paths, synthetic: bool = False) -> Path:
    return paths.parquet / (SYNTH_WEATHER_DIR if synthetic else WEATHER_DIR)


def plan(paths: Paths, today: date | None = None, points: list[str] | None = None,
         max_age_hours: float = 20.0, force: bool = False) -> list[dict]:
    """Every (point, chunk) request with whether it needs the network."""
    wc = load_weather_config(paths.config / "weather_points.yaml")
    today = today or date.today()
    out = []
    for p in wc.points:
        if points and p.key not in points:
            continue
        for s, e in archive_chunks(wc.start, today):
            cp = cache_path(paths.raw, p.key, s, e)
            out.append({"point": p, "start": s, "end": e, "cache": cp,
                        "fetch": needs_fetch(cp, e, today, max_age_hours, force)})
    return out


def run_weather_ingest(paths: Paths, *, today: date | None = None, client=None,
                       points: list[str] | None = None, force: bool = False,
                       max_age_hours: float = 20.0, dry_run: bool = False, parse_only: bool = False,
                       log_fn: Callable[[str], None] | None = None) -> dict:
    """Fetch (cached, incremental) -> daily Parquet per point -> monthly.parquet."""
    out = log_fn or (lambda m: None)
    wc = load_weather_config(paths.config / "weather_points.yaml")
    today = today or date.today()
    reqs = plan(paths, today, points, max_age_hours, force)
    n_live = sum(r["fetch"] for r in reqs) if not parse_only else 0
    summary: dict = {"requests": len(reqs), "requests_to_fetch": n_live, "points": {},
                     "failed": 0, "fetched": 0, "cached": 0}
    if dry_run:
        out(f"weather plan: {len(reqs)} archive requests ({n_live} to fetch) to {ARCHIVE_URL}")
        for r in reqs[:3]:
            out(f"  GET {archive_url(r['point'], r['start'], r['end'])}")
        return summary
    if n_live and client is None:
        client = GetClient()
    frames: dict[str, list[pd.DataFrame]] = {}
    for r in reqs:
        p, cp = r["point"], r["cache"]
        payload = None
        if r["fetch"] and not parse_only:
            try:
                payload = client.get_json(ARCHIVE_URL, archive_params(p, r["start"], r["end"]))
                parse_daily(payload)                          # validate before caching
                _write_atomic(cp, json.dumps(payload))
                summary["fetched"] += 1
            except WeatherError as exc:
                log.error("weather %s %s..%s FAILED: %s", p.key, r["start"], r["end"], exc)
                summary["failed"] += 1
                payload = None
        if payload is None and cp.exists() and cp.stat().st_size > 0:
            try:
                payload = json.loads(cp.read_text(encoding="utf-8"))
                summary["cached"] += 1
            except ValueError:
                payload = None
        if payload is not None:
            frames.setdefault(p.key, []).append(parse_daily(payload))
    wdir = weather_dir(paths)
    monthly = []
    for key, fs in frames.items():
        d = combine_chunks(fs)
        _write_parquet(d, wdir / f"{key}.parquet")
        monthly.append(monthly_aggregate(d, key, wc.rainy_day_mm))
        summary["points"][key] = {"days": int(len(d)),
                                  "first": str(d["date"].min().date()) if len(d) else None,
                                  "last": str(d["date"].max().date()) if len(d) else None}
    if monthly:
        m = add_anomalies(pd.concat(monthly, ignore_index=True), wc.normal_years)
        _write_parquet(m, wdir / "monthly.parquet")
        summary["monthly_rows"] = int(len(m))
    out(f"weather: {summary['fetched']} fetched, {summary['cached']} cached, {summary['failed']} failed; "
        f"{len(frames)} points -> {wdir}")
    return summary


def write_weather(paths: Paths, daily_by_point: dict[str, pd.DataFrame], synthetic: bool,
                  source: str) -> pd.DataFrame:
    """Write daily Parquet per point + monthly.parquet (used by the synthetic generator)."""
    wc = load_weather_config(paths.config / "weather_points.yaml")
    wdir = weather_dir(paths, synthetic)
    monthly = []
    for key, d in daily_by_point.items():
        _write_parquet(d[DAILY_COLUMNS], wdir / f"{key}.parquet")
        monthly.append(monthly_aggregate(d, key, wc.rainy_day_mm, source=source))
    m = add_anomalies(pd.concat(monthly, ignore_index=True), wc.normal_years)
    _write_parquet(m, wdir / "monthly.parquet")
    return m


def load_monthly(paths: Paths, prefer: str = "auto") -> tuple[pd.DataFrame, str]:
    """(monthly weather table, source): real data if present, else synthetic, else empty.
    ``prefer`` = auto | real | synthetic."""
    real = weather_dir(paths) / "monthly.parquet"
    syn = weather_dir(paths, True) / "monthly.parquet"
    order = {"auto": [(real, "real"), (syn, "synthetic")], "real": [(real, "real")],
             "synthetic": [(syn, "synthetic")]}[prefer]
    for p, src in order:
        if p.exists():
            df = pd.read_parquet(p)
            df["month"] = pd.to_datetime(df["month"])
            return df, src
    return pd.DataFrame(columns=MONTHLY_COLUMNS), "none"


def load_daily(paths: Paths, point: str, prefer: str = "auto") -> tuple[pd.DataFrame, str]:
    for p, src in ((weather_dir(paths) / f"{point}.parquet", "real"),
                   (weather_dir(paths, True) / f"{point}.parquet", "synthetic")):
        if prefer != "auto" and src != prefer:
            continue
        if p.exists():
            df = pd.read_parquet(p)
            df["date"] = pd.to_datetime(df["date"])
            return df, src
    return pd.DataFrame(columns=DAILY_COLUMNS), "none"


# --------------------------------------------------------------------------
# 16-day forecast (UI)
# --------------------------------------------------------------------------


def forecast_params(lat: float, lon: float, days: int = 16) -> dict:
    return {"latitude": lat, "longitude": lon, "daily": ",".join(FORECAST_VARS),
            "forecast_days": days, "timezone": TIMEZONE}


def fetch_forecast(paths: Paths, lat: float, lon: float, *, max_age_hours: float = 3.0,
                   client=None, now: float | None = None) -> tuple[pd.DataFrame, dict]:
    """16-day daily forecast, cached for ``max_age_hours`` in data/raw/weather/forecast_*.json.

    Returns (frame, meta) where meta = {fetched_at, from_cache, stale, error}. Offline:
    the last cached forecast (``stale`` = True) or an empty frame with ``error`` set.
    """
    now = time.time() if now is None else now
    cp = paths.raw / "weather" / f"forecast_{lat:.4f}_{lon:.4f}.json"
    meta = {"fetched_at": None, "from_cache": False, "stale": False, "error": None, "cache": str(cp)}
    fresh = cp.exists() and now - cp.stat().st_mtime < max_age_hours * 3600
    payload = None
    if not fresh:
        try:
            client = client or GetClient(sleep_s=0, retries=1, timeout=(5.0, 20.0))
            payload = client.get_json(FORECAST_URL, forecast_params(lat, lon))
            parse_daily(payload, FORECAST_VARS)
            _write_atomic(cp, json.dumps(payload))
            meta["fetched_at"] = datetime.fromtimestamp(now).isoformat(timespec="minutes")
        except (WeatherError, requests.RequestException, OSError) as exc:
            meta["error"] = f"{type(exc).__name__}: {exc}"
            payload = None
    if payload is None and cp.exists():
        try:
            payload = json.loads(cp.read_text(encoding="utf-8"))
            meta["from_cache"] = True
            meta["stale"] = not fresh
            meta["fetched_at"] = datetime.fromtimestamp(cp.stat().st_mtime).isoformat(timespec="minutes")
        except ValueError:
            payload = None
    if payload is None:
        return pd.DataFrame(columns=["date"] + [RENAME[v] for v in FORECAST_VARS]), meta
    return parse_daily(payload, FORECAST_VARS), meta


__all__ = ["WeatherConfig", "WeatherPoint", "load_weather_config", "archive_chunks", "needs_fetch",
           "parse_daily", "combine_chunks", "monthly_aggregate", "add_anomalies", "run_weather_ingest",
           "load_monthly", "load_daily", "fetch_forecast", "write_weather", "daily_normal",
           "WeatherError", "WeatherUnreachable", "preflight"]
