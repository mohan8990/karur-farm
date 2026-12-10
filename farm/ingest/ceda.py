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
  once a day. Cache files are written atomically (temp file + rename), so an
  interrupted run never leaves a half-written chunk and simply resumes next time.
* Requests run on a thread pool (``workers``, default 4) under ONE global token-bucket
  rate limit (``rate`` requests/second across all workers, default 6); each request
  retries with exponential backoff. Fetching (concurrent) is separated from
  normalising (serial, in plan order), so the Parquet output is identical to a serial
  run. Ctrl-C stops new requests, lets in-flight ones finish writing, records the
  interruption in ``last_ingest.json`` and re-raises; re-running resumes from the cache.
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
import os
import tempfile
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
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


#: defaults for `farm ingest` / `farm refresh`
DEFAULT_WORKERS = 4
DEFAULT_RATE = 6.0             # requests per second, across all workers
#: assumed server round trip per request, used only for the dry-run ETA
ASSUMED_LATENCY_S = 0.8


class RateLimiter:
    """Thread-safe token bucket: at most ``rate`` acquisitions per second on average, with
    bursts of up to ``burst``. Shared by every worker, so the limit is global.

    ``acquire()`` reserves the next slot under a lock and sleeps outside it, so waiting
    threads queue in order. ``rate`` <= 0 or None disables limiting.
    """

    def __init__(self, rate: float | None, burst: float = 1.0,
                 clock: Callable[[], float] = time.monotonic,
                 sleeper: Callable[[float], None] = time.sleep) -> None:
        self.rate = float(rate) if rate else 0.0
        self.burst = max(1.0, float(burst))
        self._clock = clock
        self._sleep = sleeper
        self._lock = threading.Lock()
        self._tokens = self.burst
        self._last = clock()

    def acquire(self) -> float:
        """Block until a token is available; returns the seconds waited."""
        if self.rate <= 0:
            return 0.0
        with self._lock:
            now = self._clock()
            self._tokens = min(self.burst, self._tokens + (now - self._last) * self.rate)
            self._last = now
            self._tokens -= 1.0
            wait_s = 0.0 if self._tokens >= 0 else -self._tokens / self.rate
        if wait_s > 0:
            self._sleep(wait_s)
        return wait_s


def rate_from_args(rate: float | None, sleep_s: float | None) -> float:
    """``--sleep`` (deprecated) is an alias for ``--rate 1/sleep``; ``--rate`` wins if both."""
    if rate is not None:
        return float(rate)
    if sleep_s is not None:
        return 1.0 / sleep_s if sleep_s > 0 else 0.0
    return DEFAULT_RATE


def eta_minutes(n_requests: int, workers: int = DEFAULT_WORKERS, rate: float = DEFAULT_RATE,
                latency_s: float = ASSUMED_LATENCY_S) -> float:
    """Dry-run ETA: throughput is the lower of the rate limit and what ``workers`` threads
    can do at ``latency_s`` per request."""
    cap = workers / latency_s if latency_s > 0 else float("inf")
    thr = min(rate, cap) if rate and rate > 0 else cap
    return round(n_requests / thr / 60, 1) if thr > 0 else float("inf")


class CedaClient:
    """Polite JSON client: global token-bucket rate limit, retries with exponential backoff.

    Thread-safe: each thread gets its own ``requests.Session`` unless one is injected.
    ``sleep_s`` is the deprecated spacing argument (rate = 1/sleep_s; 0 = no limit).
    """

    def __init__(self, sleep_s: float | None = None, retries: int = 4, backoff_s: float = 3.0,
                 timeout: tuple[float, float] = (15.0, 120.0),
                 session: requests.Session | None = None,
                 sleeper: Callable[[float], None] = time.sleep,
                 limiter: RateLimiter | None = None, rate: float | None = None,
                 stop: threading.Event | None = None) -> None:
        self.retries = retries
        self.backoff_s = backoff_s
        self.timeout = timeout
        self._session = session
        if session is not None:
            session.headers.update(DEFAULT_HEADERS)
        self._local = threading.local()
        self._sleep = sleeper
        self.limiter = limiter or RateLimiter(rate_from_args(rate, sleep_s), sleeper=sleeper)
        self.stop = stop

    @property
    def session(self) -> requests.Session:
        if self._session is not None:
            return self._session
        s = getattr(self._local, "session", None)
        if s is None:
            s = requests.Session()
            s.headers.update(DEFAULT_HEADERS)
            self._local.session = s
        return s

    def post_json(self, url: str, body: dict) -> dict:
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            if self.stop is not None and self.stop.is_set():
                raise Interrupted("ingest interrupted")
            self.limiter.acquire()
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


class Interrupted(RuntimeError):
    """Raised inside workers after Ctrl-C so they stop issuing requests."""


def atomic_write_text(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` atomically: unique temp file in the same directory,
    fsync, then ``os.replace``. Readers see the old file or the new one, never a partial
    one, and concurrent writers never share a temp file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_cache(path: Path) -> dict | None:
    """The cached payload, or None if missing, empty or unreadable (then it is refetched)."""
    try:
        if path.stat().st_size == 0:
            return None
        out = json.loads(path.read_text(encoding="utf-8"))
        return out if isinstance(out, dict) else None
    except (OSError, ValueError):
        return None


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

    def __post_init__(self) -> None:
        self._lock = threading.Lock()

    def add(self, **kw) -> None:
        """Thread-safe increment (``capped=label`` appends to capped_chunks)."""
        with self._lock:
            for k, v in kw.items():
                if k == "capped":
                    self.capped_chunks.append(v)
                else:
                    setattr(self, k, getattr(self, k) + v)

    def as_dict(self) -> dict:
        with self._lock:
            return {"fetched": self.fetched, "cached": self.cached, "failed": self.failed,
                    "split": self.split, "rows": self.rows, "capped_chunks": list(self.capped_chunks)}


def fetch(
    spec: CedaRequest, cc: CedaConfig, raw_root: Path, client: PostClient | None,
    stats: FetchStats, today: date, progress: Callable[[str], None] | None = None,
    depth: int = 0, policy: CachePolicy | None = None,
    on_done: Callable[[int, bool], None] | None = None,
    on_split: Callable[[int], None] | None = None,
) -> list[dict]:
    """Rows for one request, from cache or network. Splits chunks that hit ROW_CAP.

    With ``client=None`` (parse-only, or a chunk outside the current fetch scope) a cached
    file is always used, however old, and a missing one yields no rows.
    Thread-safe: ``stats`` is updated under its lock and the cache write is atomic.
    ``on_done(rows, live)`` is called once per request handled; ``on_split(n)`` when a
    capped chunk adds ``n`` more requests (progress bar).
    """
    path = spec.cache_path(raw_root)
    payload = read_cache(path)
    live = False
    if payload is not None and (client is None or not needs_fetch(path, spec.end, today, policy=policy)):
        stats.add(cached=1)
    elif client is None:
        log.info("%s: not cached and no network client; skipped", spec.label())
        return []
    else:
        try:
            payload = client.post_json(cc.base_url + ENDPOINTS[spec.endpoint], spec.body())
        except Interrupted:
            raise
        except RuntimeError as exc:
            log.error("%s FAILED: %s", spec.label(), exc)
            stats.add(failed=1)
            if on_done:
                on_done(0, True)
            return []
        atomic_write_text(path, json.dumps(payload))
        stats.add(fetched=1)
        live = True
    rows = payload.get("data") or []
    msg = f"{spec.label()}: {len(rows)} rows"
    log.info(msg)
    if progress:
        progress(msg)
    if on_done:
        on_done(len(rows), live)
    if len(rows) == ROW_CAP and spec.end > spec.start and depth < 8:
        log.warning("%s returned exactly %d rows - possible row cap; splitting the chunk",
                    spec.label(), ROW_CAP)
        stats.add(split=1, capped=spec.label())
        if on_split:
            on_split(2)
        a, b = spec.halves()
        kw = dict(policy=policy, on_done=on_done, on_split=on_split)
        return (fetch(a, cc, raw_root, client, stats, today, progress, depth + 1, **kw)
                + fetch(b, cc, raw_root, client, stats, today, progress, depth + 1, **kw))
    stats.add(rows=len(rows))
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


class _Progress:
    """Rich progress bar: requests done / total, rows, ETA. No-op when disabled."""

    def __init__(self, total: int, enabled: bool) -> None:
        self.enabled = enabled and total > 0
        self.rows = 0
        self._lock = threading.Lock()
        if not self.enabled:
            return
        from rich.progress import (BarColumn, MofNCompleteColumn, Progress, TextColumn,
                                   TimeElapsedColumn, TimeRemainingColumn)
        self.bar = Progress(TextColumn("[bold]CEDA[/bold]"), BarColumn(), MofNCompleteColumn(),
                            TextColumn("requests"), TextColumn("{task.fields[rows]:,} rows"),
                            TimeElapsedColumn(), TextColumn("ETA"), TimeRemainingColumn(),
                            transient=False)
        self.task = self.bar.add_task("fetch", total=total, rows=0)

    def __enter__(self):
        if self.enabled:
            self.bar.__enter__()
        return self

    def __exit__(self, *exc):
        if self.enabled:
            self.bar.__exit__(*exc)

    def done(self, rows: int, live: bool) -> None:
        if not self.enabled or not live:
            return
        with self._lock:
            self.rows += rows
            self.bar.update(self.task, advance=1, rows=self.rows)

    def split(self, n: int) -> None:
        if self.enabled:
            with self._lock:
                self.bar.update(self.task, total=self.bar.tasks[0].total + n)


def fetch_all(
    specs: list[CedaRequest], cc: CedaConfig, raw_root: Path, client: PostClient | None,
    stats: FetchStats, today: date, *, workers: int = DEFAULT_WORKERS,
    live: Callable[[CedaRequest], bool] = lambda s: True,
    policy: CachePolicy | None = None, progress: Callable[[str], None] | None = None,
    bar: "_Progress | None" = None, stop: threading.Event | None = None,
) -> dict[CedaRequest, list[dict]]:
    """Fetch every spec (cache or network) on a thread pool; returns {spec: rows}.

    Specs that will be served from the cache are read inline (no thread needed); only
    the ones that need the network go to the pool. On KeyboardInterrupt the stop event
    is set, queued requests are cancelled, in-flight ones finish (their cache writes are
    atomic) and the interrupt is re-raised.
    """
    out: dict[CedaRequest, list[dict]] = {}
    net: list[CedaRequest] = []
    kw = dict(policy=policy, on_done=bar.done if bar else None, on_split=bar.split if bar else None)
    for s in specs:
        use = client if live(s) else None
        if use is not None and needs_fetch(s.cache_path(raw_root), s.end, today, policy=policy):
            net.append(s)
        else:
            out[s] = fetch(s, cc, raw_root, use, stats, today, progress if use is None else None, **kw)
    if not net:
        return out
    if workers <= 1:
        for s in net:
            out[s] = fetch(s, cc, raw_root, client, stats, today, progress, **kw)
        return out
    stop = stop or threading.Event()
    ex = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ceda")
    futs = {ex.submit(fetch, s, cc, raw_root, client, stats, today, progress, **kw): s for s in net}
    try:
        pending = set(futs)
        while pending:
            done, pending = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
            for f in done:
                out[futs[f]] = f.result()
    except BaseException:
        stop.set()
        ex.shutdown(wait=True, cancel_futures=True)
        raise
    ex.shutdown(wait=True)
    return out


def run_ingest(
    paths: Paths,
    start: date,
    end: date,
    *,
    commodities: list[str] | None = None,
    arrivals: bool = True,
    monthly: bool = True,
    sleep_s: float | None = None,
    rate: float | None = None,
    workers: int = DEFAULT_WORKERS,
    parse_only: bool = False,
    dry_run: bool = False,
    client: PostClient | None = None,
    today: date | None = None,
    progress: Callable[[str], None] | None = None,
    specs: list[CedaRequest] | None = None,
    fetch_scope: Callable[[CedaRequest], bool] | None = None,
    policy: CachePolicy | None = None,
    show_progress: bool = False,
    stop: threading.Event | None = None,
) -> dict:
    """Plan -> fetch (cached, concurrent) -> normalise (serial) -> Parquet. Returns a summary.

    ``specs`` overrides the plan (default: :func:`plan_requests` from the arguments).
    ``fetch_scope`` limits which specs may go to the network; the others are parsed from
    the cache only. This keeps the Parquet files complete when ``farm refresh --profile
    quick`` updates part of a cache that an earlier full ingest filled, because each
    ``<commodity>.parquet`` is rewritten from every cached chunk of the plan.
    ``rate`` (requests/second, global) and ``workers`` govern live fetching; ``sleep_s``
    is the deprecated spacing (rate = 1/sleep_s) and is ignored when ``rate`` is given.
    ``stop`` (optional) is the interrupt flag: setting it from another thread (the web UI's
    Cancel button) stops the workers like Ctrl-C does - the cache stays consistent.
    """
    cc = load_ceda_config(paths.config / "ceda_ids.yaml")
    if specs is None:
        specs = plan_requests(cc, crop_commodities(paths), start, end, commodities=commodities,
                              arrivals=arrivals, monthly=monthly)
    today = today or date.today()
    rate_v = rate_from_args(rate, sleep_s)
    workers = max(1, int(workers))
    in_scope = (lambda s: True) if fetch_scope is None else fetch_scope
    scoped = [s for s in specs if in_scope(s)]
    n_live = sum(1 for s in scoped if needs_fetch(s.cache_path(paths.raw), s.end, today, policy=policy))
    serial_s = 1.0 / rate_v if rate_v > 0 else 0.0
    summary: dict = {"requests": len(scoped), "requests_not_cached": n_live,
                     "workers": workers, "rate_per_s": rate_v,
                     "estimated_minutes": eta_minutes(n_live, workers, rate_v),
                     "estimated_minutes_serial": round(n_live * max(serial_s, ASSUMED_LATENCY_S) / 60, 1),
                     "by_endpoint": {}, "rows": {}, "rows_monthly": {}}
    for s in scoped:
        k = f"{s.endpoint}/{s.calc}"
        summary["by_endpoint"][k] = summary["by_endpoint"].get(k, 0) + 1
    if dry_run:
        out = progress or print
        out(f"CEDA plan: {len(scoped)} requests ({n_live} to fetch, ~{summary['estimated_minutes']} min "
            f"with {workers} workers at <= {rate_v:g} req/s; a serial run would take "
            f"~{summary['estimated_minutes_serial']} min) to {cc.base_url}")
        for k, v in sorted(summary["by_endpoint"].items()):
            out(f"  {k}: {v}")
        for s in scoped[:8]:
            out(f"  POST {cc.base_url}{ENDPOINTS[s.endpoint]} {json.dumps(s.body())}")
        if len(scoped) > 8:
            out(f"  ... {len(scoped) - 8} more")
        return summary

    stop = stop if stop is not None else threading.Event()
    if client is None and not parse_only and n_live:
        client = CedaClient(rate=rate_v, stop=stop)
    elif isinstance(client, CedaClient) and client.stop is None:
        client.stop = stop
    stats = FetchStats()
    live = (lambda s: False) if parse_only else in_scope
    ingest_dir = paths.raw / "ceda"
    ingest_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    try:
        with _Progress(n_live if client is not None else 0, show_progress) as bar:
            got = fetch_all(specs, cc, paths.raw, client, stats, today, workers=workers, live=live,
                            policy=policy, progress=None if show_progress else progress,
                            bar=bar, stop=stop)
    except (KeyboardInterrupt, Interrupted):
        summary["stats"] = stats.as_dict()
        summary["interrupted"] = True
        summary["seconds"] = round(time.monotonic() - t0, 1)
        atomic_write_text(ingest_dir / "last_ingest.json", json.dumps(summary, indent=2, default=str))
        log.warning("interrupted after %d fetched requests; the cache is consistent - re-run to resume",
                    stats.fetched)
        raise KeyboardInterrupt from None
    summary["seconds"] = round(time.monotonic() - t0, 1)

    prices = [s for s in specs if s.endpoint == "prices"]
    qty_by_scope = {_scope(s): s for s in specs if s.endpoint == "quantities"}
    daily: dict[str, list[pd.DataFrame]] = {}
    mon: dict[str, list[pd.DataFrame]] = {}
    for s in prices:                               # serial, plan order -> deterministic output
        prow = got.get(s, [])
        qs = qty_by_scope.get(_scope(s))
        qrow = got.get(qs, []) if qs is not None else []
        df = normalise_rows(prow, qrow, s, cc)
        if not df.empty:
            (mon if s.calc == "m" else daily).setdefault(s.commodity_key, []).append(df)
    summary["rows"] = _write(daily, paths.parquet / "ceda")
    summary["rows_monthly"] = _write(mon, paths.data / "parquet_long" / "ceda_monthly")
    summary["stats"] = stats.as_dict()
    if stats.capped_chunks:
        log.warning("%d chunk(s) hit the %d-row cap and were split", len(stats.capped_chunks), ROW_CAP)
    atomic_write_text(ingest_dir / "last_ingest.json", json.dumps(summary, indent=2, default=str))
    return summary


def _write(frames: dict[str, list[pd.DataFrame]], out_dir: Path) -> dict[str, int]:
    counts = {}
    if not frames:
        return counts
    out_dir.mkdir(parents=True, exist_ok=True)
    for key, fs in frames.items():
        df = pd.concat(fs, ignore_index=True)[COLUMNS]
        dest = out_dir / f"{key}.parquet"
        tmp = out_dir / f".{key}.parquet.tmp"
        df.to_parquet(tmp, index=False)
        os.replace(tmp, dest)
        counts[key] = len(df)
    return counts
