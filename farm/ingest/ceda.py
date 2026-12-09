"""CEDA (Ashoka University) Agmarknet mirror - the PRIMARY price ingest.

Why: agmarknet.gov.in is now "Agmarknet 2.0", a React app whose every report form is
captcha-gated (we do not automate captchas). CEDA republishes the Agmarknet archive
through a small JSON API with no captcha and no auth.

API (captured live 2026-12-09; see config/ceda_ids.yaml):

    POST {base}/api/prices      body {"state_id", "commodity_id", "district_id",
    POST {base}/api/quantities         "calculation_type": "d"|"m", "start_date", "end_date"}
    -> {"data": [{"t": "2025-10-30", "cmdty": "Onion", "state_id": 33, "state": "Tamil Nadu",
                  "district_id": 612, "district": "Dindigul",
                  "p_min": 2500, "p_max": 3000, "p_modal": 3000}, ...]}     (prices, Rs/quintal)
       {"data": [{..., "qty": 2.56}]}                                      (quantities, tonnes?)

Design
------
* One request per (endpoint, commodity id, state/district, calendar-year chunk) for
  daily ("d") data; monthly ("m") state-level history from 2006 in 5-year chunks.
* Raw JSON is cached per request under ``data/raw/ceda/`` so re-runs are idempotent;
  closed chunks are never refetched; chunks touching the last 7 days are refetched
  once a day. Polite fixed delay between live requests and retries with backoff.
* Row counts are logged per chunk. A chunk that returns exactly ``ROW_CAP`` (500) rows
  may have been truncated: we warn and split it in half (recursively).
* Normalisation: market = "<district> (all markets)" (CEDA averages over markets),
  variety = "" (no variety split), grade = "ceda:<commodity_id>" (a crop may map to
  several ids), source = "ceda". Daily rows -> data/parquet/ceda/<key>.parquet;
  monthly rows -> data/parquet_long/ceda_monthly/<key>.parquet.

NETWORK CAVEAT: written against the API shape captured in a browser; NOT run against the
live service from the development sandbox (unreachable). Parsing and planning are tested
with JSON fixtures in tests/fixtures/ceda_*.json.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Iterable, Protocol

import pandas as pd
import requests

from farm.config import Paths, load_crops, load_yaml
from farm.schema import COLUMNS, normalise_frame

log = logging.getLogger(__name__)

ROW_CAP = 500
ENDPOINTS = {"prices": "/api/prices", "quantities": "/api/quantities"}
DEFAULT_HEADERS = {
    "User-Agent": "karur-farm/0.1 (personal crop-planning research; polite, cached)",
    "Accept": "application/json",
    "Content-Type": "application/json",
}
SOURCE = "ceda"


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------


@dataclass
class District:
    state_id: int
    district_id: int
    name: str
    district: str
    role: str = "local"
    commodities: list[str] | None = None


@dataclass
class CedaConfig:
    base_url: str
    states: dict[int, dict]
    districts: list[District]
    commodities: dict[str, list[int]]
    supplementary: dict[str, dict] = field(default_factory=dict)
    monthly_start: date = date(2006, 1, 1)
    monthly_state_ids: list[int] = field(default_factory=lambda: [33])
    monthly_benchmark: dict[int, list[str]] = field(default_factory=dict)

    def state_code(self, state_id: int) -> str:
        return str(self.states.get(int(state_id), {}).get("code", state_id))

    def state_name(self, state_id: int) -> str:
        return str(self.states.get(int(state_id), {}).get("name", state_id))


def load_ceda_config(path: Path) -> CedaConfig:
    raw = load_yaml(path)
    mh = raw.get("monthly_history") or {}
    return CedaConfig(
        base_url=str(raw["base_url"]).rstrip("/"),
        states={int(k): v for k, v in raw["states"].items()},
        districts=[District(**d) for d in raw["districts"]],
        commodities={k: [int(x) for x in v] for k, v in raw["commodities"].items()},
        supplementary=raw.get("supplementary") or {},
        monthly_start=date.fromisoformat(str(mh.get("start", "2006-01-01"))),
        monthly_state_ids=[int(x) for x in mh.get("state_ids", [33])],
        monthly_benchmark={int(k): list(v) for k, v in (mh.get("benchmark") or {}).items()},
    )


# --------------------------------------------------------------------------
# Request planning
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class CedaRequest:
    endpoint: str            # prices | quantities
    calc: str                # d | m
    commodity_key: str
    commodity_id: int
    state_id: int
    district_id: int         # 0 = whole state
    start: date
    end: date

    def body(self) -> dict:
        return {"state_id": self.state_id, "commodity_id": self.commodity_id,
                "district_id": self.district_id, "calculation_type": self.calc,
                "start_date": self.start.isoformat(), "end_date": self.end.isoformat()}

    def cache_path(self, raw_root: Path) -> Path:
        scope = f"c{self.commodity_id}-s{self.state_id}-d{self.district_id}"
        return (raw_root / "ceda" / self.endpoint / self.calc / self.commodity_key / scope
                / f"{self.start:%Y%m%d}_{self.end:%Y%m%d}.json")

    def halves(self) -> tuple["CedaRequest", "CedaRequest"]:
        mid = self.start + timedelta(days=(self.end - self.start).days // 2)
        return replace(self, end=mid), replace(self, start=mid + timedelta(days=1))

    def label(self) -> str:
        return (f"{self.endpoint}/{self.calc} {self.commodity_key}#{self.commodity_id} "
                f"s{self.state_id}/d{self.district_id} {self.start}..{self.end}")


def year_chunks(start: date, end: date, years: int = 1) -> list[tuple[date, date]]:
    """Calendar-aligned chunks of ``years`` years covering [start, end]."""
    out = []
    y = start.year
    while True:
        s = max(start, date(y, 1, 1))
        e = min(end, date(y + years - 1, 12, 31))
        if s > end:
            break
        out.append((s, e))
        y += years
    return out


def crop_commodities(paths: Paths) -> list[str]:
    """Commodity keys of every mandi-priced crop in crops.yaml (enabled or not)."""
    cfg = load_crops(paths.config / "crops.yaml")
    keys = []
    for c in cfg.crops.values():
        if c.commodity and c.commodity not in keys and c.price_source == "agmarknet":
            keys.append(c.commodity)
    return keys


def plan_requests(
    cc: CedaConfig,
    crop_keys: list[str],
    start: date,
    end: date,
    *,
    commodities: list[str] | None = None,
    arrivals: bool = True,
    monthly: bool = True,
    supplementary: bool = True,
) -> list[CedaRequest]:
    """Expand the config into individual POST requests (before any 500-row splitting)."""
    endpoints = ["prices"] + (["quantities"] if arrivals else [])
    want = (lambda k: k in commodities) if commodities else (lambda k: True)
    specs: list[CedaRequest] = []

    def add(key: str, ids: Iterable[int], state_id: int, district_id: int, calc: str,
            s: date, e: date, chunk_years: int) -> None:
        for cid in ids:
            for ep in endpoints:
                for cs, ce in year_chunks(s, e, chunk_years):
                    specs.append(CedaRequest(ep, calc, key, int(cid), state_id, district_id, cs, ce))

    for d in cc.districts:
        keys = d.commodities if d.commodities is not None else crop_keys
        for key in keys:
            if want(key) and key in cc.commodities:
                add(key, cc.commodities[key], d.state_id, d.district_id, "d", start, end, 1)
            elif want(key):
                log.warning("no CEDA id for commodity %r; skipping", key)
    if supplementary:
        for key, sup in cc.supplementary.items():
            if want(key):
                for sid in sup.get("state_ids", [33]):
                    add(key, sup["ids"], int(sid), 0, "d", start, end, 1)
    if monthly:
        for sid in cc.monthly_state_ids:
            for key in crop_keys:
                if want(key) and key in cc.commodities:
                    add(key, cc.commodities[key], sid, 0, "m", cc.monthly_start, end, 5)
        for sid, keys in cc.monthly_benchmark.items():
            for key in keys:
                if want(key) and key in cc.commodities:
                    add(key, cc.commodities[key], sid, 0, "m", cc.monthly_start, end, 5)
    return specs


# --------------------------------------------------------------------------
# HTTP + cache
# --------------------------------------------------------------------------


class PostClient(Protocol):
    def post_json(self, url: str, body: dict) -> dict: ...


class CedaClient:
    """Polite JSON client: fixed delay between live requests, retries with backoff."""

    def __init__(self, sleep_s: float = 0.75, retries: int = 4, backoff_s: float = 3.0,
                 timeout: tuple[float, float] = (15.0, 120.0),
                 session: requests.Session | None = None,
                 sleeper: Callable[[float], None] = time.sleep) -> None:
        self.sleep_s = sleep_s
        self.retries = retries
        self.backoff_s = backoff_s
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self._sleep = sleeper
        self._last = 0.0

    def _throttle(self) -> None:
        wait = self.sleep_s - (time.monotonic() - self._last)
        if wait > 0:
            self._sleep(wait)
        self._last = time.monotonic()

    def post_json(self, url: str, body: dict) -> dict:
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            self._throttle()
            try:
                r = self.session.post(url, json=body, timeout=self.timeout)
                if r.status_code >= 500 or r.status_code == 429:
                    raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
                r.raise_for_status()
                out = r.json()
                if not isinstance(out, dict) or "data" not in out:
                    raise ValueError(f"unexpected JSON shape: {str(out)[:200]}")
                return out
            except (requests.RequestException, ValueError) as exc:
                last = exc
                if attempt < self.retries:
                    delay = self.backoff_s * (2 ** attempt)
                    log.warning("CEDA request failed (%s); retry %d/%d in %.0fs",
                                exc, attempt + 1, self.retries, delay)
                    self._sleep(delay)
        raise RuntimeError(f"giving up on {url} {body}: {last}")


@dataclass(frozen=True)
class CachePolicy:
    """When a cached chunk is fetched again.

    * missing/empty cache file -> always fetch
    * ``force`` (``farm refresh --full``) -> always fetch
    * chunk ends within ``recent_days`` of today and the cache file is older than
      ``max_age_hours`` -> fetch again (the archive is still being filled in there)
    * otherwise the chunk is closed: never fetched again
    """

    recent_days: int = 7
    max_age_hours: float = 24.0
    force: bool = False


#: ``farm refresh`` re-fetches every chunk that ends within this many days of today.
#: CEDA lags ~13 months (latest date 2025-10-30 on 2026-12-09), so the chunk that is
#: still being filled in is last year's, not this year's (which is still empty).
REFRESH_RECENT_DAYS = 400


def needs_fetch(path: Path, end: date, today: date, refresh_recent_days: int = 7,
                policy: CachePolicy | None = None) -> bool:
    pol = policy or CachePolicy(recent_days=refresh_recent_days)
    if not path.exists() or path.stat().st_size == 0:
        return True
    if pol.force:
        return True
    if end >= today - timedelta(days=pol.recent_days):
        return time.time() - path.stat().st_mtime > pol.max_age_hours * 3600
    return False


@dataclass
class FetchStats:
    fetched: int = 0
    cached: int = 0
    failed: int = 0
    split: int = 0
    rows: int = 0
    capped_chunks: list[str] = field(default_factory=list)


def fetch(
    spec: CedaRequest, cc: CedaConfig, raw_root: Path, client: PostClient | None,
    stats: FetchStats, today: date, progress: Callable[[str], None] | None = None,
    depth: int = 0, policy: CachePolicy | None = None,
) -> list[dict]:
    """Rows for one request, from cache or network. Splits chunks that hit ROW_CAP.

    With ``client=None`` (parse-only, or a chunk outside the current fetch scope) a cached
    file is always used, however old, and a missing one yields no rows.
    """
    path = spec.cache_path(raw_root)
    cached_ok = path.exists() and path.stat().st_size > 0
    if cached_ok and (client is None or not needs_fetch(path, spec.end, today, policy=policy)):
        payload = json.loads(path.read_text(encoding="utf-8"))
        stats.cached += 1
    elif client is None:
        log.info("%s: not cached and no network client; skipped", spec.label())
        return []
    else:
        try:
            payload = client.post_json(cc.base_url + ENDPOINTS[spec.endpoint], spec.body())
        except RuntimeError as exc:
            log.error("%s FAILED: %s", spec.label(), exc)
            stats.failed += 1
            return []
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(path)
        stats.fetched += 1
    rows = payload.get("data") or []
    msg = f"{spec.label()}: {len(rows)} rows"
    log.info(msg)
    if progress:
        progress(msg)
    if len(rows) == ROW_CAP and spec.end > spec.start and depth < 8:
        log.warning("%s returned exactly %d rows - possible row cap; splitting the chunk",
                    spec.label(), ROW_CAP)
        stats.split += 1
        stats.capped_chunks.append(spec.label())
        a, b = spec.halves()
        return (fetch(a, cc, raw_root, client, stats, today, progress, depth + 1, policy)
                + fetch(b, cc, raw_root, client, stats, today, progress, depth + 1, policy))
    stats.rows += len(rows)
    return rows


# --------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------


def _parse_t(t: str, calc: str) -> str:
    t = str(t).strip()
    return f"{t}-01" if calc == "m" and len(t) == 7 else t


def normalise_rows(
    price_rows: list[dict], qty_rows: list[dict], spec: CedaRequest, cc: CedaConfig,
) -> pd.DataFrame:
    """CEDA JSON rows (prices + optional quantities, same scope) -> normalised schema."""
    if not price_rows:
        return pd.DataFrame(columns=COLUMNS)
    canon = {d.district_id: d.district for d in cc.districts if d.state_id == spec.state_id}
    p = pd.DataFrame(price_rows)
    p["t"] = [_parse_t(t, spec.calc) for t in p["t"]]
    if qty_rows:
        q = pd.DataFrame(qty_rows)
        q["t"] = [_parse_t(t, spec.calc) for t in q["t"]]
        q = q.groupby("t", as_index=False)["qty"].sum()
        p = p.merge(q, on="t", how="left")
    else:
        p["qty"] = None
    if spec.district_id:
        district = canon.get(spec.district_id) or str(p.get("district", pd.Series([""])).iloc[0])
        market = f"{district} (all markets)"
    else:
        district = ""
        market = f"{cc.state_name(spec.state_id)} (all markets)"
    df = pd.DataFrame({
        "date": p["t"], "state": cc.state_code(spec.state_id), "district": district,
        "market": market, "commodity": spec.commodity_key, "variety": "",
        "grade": f"ceda:{spec.commodity_id}",
        "min_price": p.get("p_min"), "max_price": p.get("p_max"), "modal_price": p.get("p_modal"),
        "arrivals_tonnes": p["qty"], "source": SOURCE,
    })
    return normalise_frame(df, SOURCE)


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------


def _scope(s: CedaRequest) -> tuple:
    return (s.calc, s.commodity_key, s.commodity_id, s.state_id, s.district_id, s.start, s.end)


#: ``farm refresh --profile quick``: the districts whose mandis price the farm's output.
QUICK_DISTRICTS = ("Karur", "Dindigul", "Tiruppur", "Tiruchirappalli", "Coimbatore")
#: ... plus these benchmark (district name, commodity) daily series.
QUICK_BENCHMARKS = (("Nashik", "onion"),)
PROFILES = ("quick", "full")


def tier_commodities(paths: Paths, tiers: Iterable[str] = ("A", "B")) -> list[str]:
    """Commodity keys of the mandi-priced crops in the given tiers (enabled or not)."""
    cfg = load_crops(paths.config / "crops.yaml")
    want = set(tiers)
    keys: list[str] = []
    for c in cfg.crops.values():
        if c.tier in want and c.price_source == "agmarknet" and c.commodity and c.commodity not in keys:
            keys.append(c.commodity)
    return keys


def plan_profile(
    cc: CedaConfig, paths: Paths, profile: str, start: date, end: date,
) -> list[CedaRequest]:
    """Request plan for ``farm refresh --profile``.

    * ``full``  - everything ``farm ingest`` plans (daily prices + arrivals for every
      district, supplementary series, monthly history).
    * ``quick`` - daily PRICES only for the 5 core districts x tier A/B mandi-priced crops,
      Nashik onion, and the monthly state-level history (prices only) for all crops.
    """
    crop_keys = crop_commodities(paths)
    if profile == "full":
        return plan_requests(cc, crop_keys, start, end)
    if profile != "quick":
        raise ValueError(f"profile must be one of {PROFILES}, got {profile!r}")
    core = [d for d in cc.districts if d.name in QUICK_DISTRICTS]
    missing = set(QUICK_DISTRICTS) - {d.name for d in core}
    if missing:
        log.warning("quick profile: districts %s not in ceda_ids.yaml", sorted(missing))
    ab = tier_commodities(paths)
    daily = plan_requests(replace(cc, districts=[replace(d, commodities=None) for d in core]),
                          ab, start, end, arrivals=False, monthly=False, supplementary=False)
    for name, key in QUICK_BENCHMARKS:
        bench = [d for d in cc.districts if d.name == name]
        daily += plan_requests(replace(cc, districts=[replace(d, commodities=[key]) for d in bench]),
                               [key], start, end, arrivals=False, monthly=False, supplementary=False)
    monthly = plan_requests(replace(cc, districts=[]), crop_keys, start, end, arrivals=False,
                            monthly=True, supplementary=False)
    return daily + monthly


class CedaUnreachable(RuntimeError):
    """The CEDA host cannot be reached (no network, DNS, proxy...)."""


def preflight(base_url: str, timeout: float = 10.0, session: requests.Session | None = None) -> None:
    """One cheap GET to the CEDA host so a machine without network fails in seconds,
    not after thousands of retried requests. Any HTTP answer counts as reachable."""
    sess = session or requests.Session()
    try:
        sess.get(base_url, timeout=timeout, headers={"User-Agent": DEFAULT_HEADERS["User-Agent"]})
    except requests.RequestException as exc:
        raise CedaUnreachable(f"cannot reach {base_url}: {exc}") from exc


def run_ingest(
    paths: Paths,
    start: date,
    end: date,
    *,
    commodities: list[str] | None = None,
    arrivals: bool = True,
    monthly: bool = True,
    sleep_s: float = 0.75,
    parse_only: bool = False,
    dry_run: bool = False,
    client: PostClient | None = None,
    today: date | None = None,
    progress: Callable[[str], None] | None = None,
    specs: list[CedaRequest] | None = None,
    fetch_scope: Callable[[CedaRequest], bool] | None = None,
    policy: CachePolicy | None = None,
) -> dict:
    """Plan -> fetch (cached) -> normalise -> Parquet. Returns a summary dict.

    ``specs`` overrides the plan (default: :func:`plan_requests` from the arguments).
    ``fetch_scope`` limits which specs may go to the network; the others are parsed from
    the cache only. This keeps the Parquet files complete when ``farm refresh --profile
    quick`` updates part of a cache that an earlier full ingest filled, because each
    ``<commodity>.parquet`` is rewritten from every cached chunk of the plan.
    """
    cc = load_ceda_config(paths.config / "ceda_ids.yaml")
    if specs is None:
        specs = plan_requests(cc, crop_commodities(paths), start, end, commodities=commodities,
                              arrivals=arrivals, monthly=monthly)
    today = today or date.today()
    in_scope = (lambda s: True) if fetch_scope is None else fetch_scope
    scoped = [s for s in specs if in_scope(s)]
    n_live = sum(1 for s in scoped if needs_fetch(s.cache_path(paths.raw), s.end, today, policy=policy))
    summary: dict = {"requests": len(scoped), "requests_not_cached": n_live,
                     "estimated_minutes": round(n_live * sleep_s / 60, 1),
                     "by_endpoint": {}, "rows": {}, "rows_monthly": {}}
    for s in scoped:
        k = f"{s.endpoint}/{s.calc}"
        summary["by_endpoint"][k] = summary["by_endpoint"].get(k, 0) + 1
    if dry_run:
        out = progress or print
        out(f"CEDA plan: {len(scoped)} requests ({n_live} to fetch, ~{summary['estimated_minutes']} min "
            f"at {sleep_s}s/request) to {cc.base_url}")
        for k, v in sorted(summary["by_endpoint"].items()):
            out(f"  {k}: {v}")
        for s in scoped[:8]:
            out(f"  POST {cc.base_url}{ENDPOINTS[s.endpoint]} {json.dumps(s.body())}")
        if len(scoped) > 8:
            out(f"  ... {len(scoped) - 8} more")
        return summary

    if client is None and not parse_only and n_live:
        client = CedaClient(sleep_s=sleep_s)
    stats = FetchStats()
    prices = [s for s in specs if s.endpoint == "prices"]
    qty_by_scope = {_scope(s): s for s in specs if s.endpoint == "quantities"}
    daily: dict[str, list[pd.DataFrame]] = {}
    mon: dict[str, list[pd.DataFrame]] = {}

    def get(spec: CedaRequest) -> list[dict]:
        live = not parse_only and in_scope(spec)
        return fetch(spec, cc, paths.raw, client if live else None, stats, today,
                     progress if (live or parse_only) else None, policy=policy)

    for s in prices:
        prow = get(s)
        qs = qty_by_scope.get(_scope(s))
        qrow = get(qs) if qs is not None else []
        df = normalise_rows(prow, qrow, s, cc)
        if not df.empty:
            (mon if s.calc == "m" else daily).setdefault(s.commodity_key, []).append(df)
    summary["rows"] = _write(daily, paths.parquet / "ceda")
    summary["rows_monthly"] = _write(mon, paths.data / "parquet_long" / "ceda_monthly")
    summary["stats"] = stats.__dict__
    if stats.capped_chunks:
        log.warning("%d chunk(s) hit the %d-row cap and were split", len(stats.capped_chunks), ROW_CAP)
    (paths.raw / "ceda").mkdir(parents=True, exist_ok=True)
    (paths.raw / "ceda" / "last_ingest.json").write_text(json.dumps(summary, indent=2, default=str))
    return summary


def _write(frames: dict[str, list[pd.DataFrame]], out_dir: Path) -> dict[str, int]:
    counts = {}
    if not frames:
        return counts
    out_dir.mkdir(parents=True, exist_ok=True)
    for key, fs in frames.items():
        df = pd.concat(fs, ignore_index=True)[COLUMNS]
        df.to_parquet(out_dir / f"{key}.parquet", index=False)
        counts[key] = len(df)
    return counts
