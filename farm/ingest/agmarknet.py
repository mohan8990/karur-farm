"""Agmarknet HTML-grid parser (live) + LEGACY agmarknet.gov.in scraper (NON-FUNCTIONAL).

STATUS (Dec 2026): agmarknet.gov.in is now "Agmarknet 2.0", a React app whose every
report form is captcha-gated; the ``SearchCmmMkt.aspx`` endpoint this scraper targets is
gone. The live-scraping half of this module (``run_ingest``, ``fetch_all``,
``list_live_ids``, ``AgmarknetClient``) is kept only for reference and refuses to run
unless ``force_legacy=True``. Do NOT try to automate the captcha.

What is still used:
* :func:`parse_grid_html` / :func:`map_header` - the Agmarknet "Export to Excel" file is an
  HTML table in disguise; ``farm ingest --from-csv`` (farm/ingest/csv_import.py) uses
  this parser for the exports the owner downloads by hand after solving a captcha.

The primary source is now the CEDA mirror (farm/ingest/ceda.py).

Original notes (legacy scraper): written against the known legacy ASP.NET portal
structure, never tested against the live site. Parsing is unit-tested against
hand-written fixtures in tests/fixtures/.

Design
------
* Requests go to ``SearchCmmMkt.aspx`` with a query string (see :func:`build_search_url`).
  ``Tx_Trend=0`` returns prices (primary). ``Tx_Trend=1`` is believed to return
  arrivals and ``2`` both (UNVERIFIED) - arrivals are a secondary, best-effort fetch.
* Long date ranges are split into windows (default 90 days); each window's raw
  HTML is cached under ``data/raw/agmarknet/<kind>/<commodity>/<state>-d<id>-m<id>/``
  so re-runs are idempotent and parsing can be redone offline (``--parse-only``).
* Polite: a fixed sleep between live requests, retries with exponential backoff.
* Parsing is header-driven (column names, not positions), so an extra/missing
  column does not silently shift values.
* When district/market IDs are unknown (the default), the scraper asks for the
  whole state (``Tx_District=0&Tx_Market=0``) and filters rows by market name.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Iterable, Iterator
from urllib.parse import urlencode

import pandas as pd
import requests
from bs4 import BeautifulSoup

from farm.config import Market, Paths, load_crops, load_ids, load_markets
from farm.schema import COLUMNS, dedupe, match_market, norm_name, normalise_frame

log = logging.getLogger(__name__)

BASE_URL = "https://agmarknet.gov.in"
SEARCH_PATH = "/SearchCmmMkt.aspx"
HOME_PATH = "/Default.aspx"

#: Table ids seen on the portal. First match wins; otherwise any table whose
#: header contains "Modal Price" or "Arrival" is used.
GRID_IDS = ("cphBody_GridPriceData", "cphBody_GridArrivalData", "cphBody_gridRecords")

NO_DATA_MARKERS = ("no data found", "no records found", "data not available")

TREND = {"price": 0, "arrivals": 1, "both": 2}  # 1 and 2 are UNVERIFIED

DEFAULT_HEADERS = {
    # A plain browser-like UA; some government portals reject library UAs.
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-IN,en;q=0.9",
}

# --------------------------------------------------------------------------
# URL building & windows
# --------------------------------------------------------------------------


def fmt_portal_date(d: date) -> str:
    """Agmarknet query-string date format: 01-Jan-2024."""
    return d.strftime("%d-%b-%Y")


def build_search_url(
    *,
    commodity_id: int,
    commodity_name: str,
    state_code: str,
    state_name: str,
    date_from: date,
    date_to: date,
    district_id: int | None = None,
    district_name: str | None = None,
    market_id: int | None = None,
    market_name: str | None = None,
    kind: str = "price",
) -> str:
    """Build the SearchCmmMkt.aspx URL. ``None`` district/market -> 0 ("all")."""
    f, t = fmt_portal_date(date_from), fmt_portal_date(date_to)
    params = {
        "Tx_Commodity": commodity_id,
        "Tx_State": state_code,
        "Tx_District": district_id or 0,
        "Tx_Market": market_id or 0,
        "DateFrom": f,
        "DateTo": t,
        "Fr_Date": f,
        "To_Date": t,
        "Tx_Trend": TREND[kind],
        "Tx_CommodityHead": commodity_name,
        "Tx_StateHead": state_name,
        "Tx_DistrictHead": district_name if district_id else "--Select--",
        "Tx_MarketHead": market_name if market_id else "--Select--",
    }
    return f"{BASE_URL}{SEARCH_PATH}?{urlencode(params)}"


def date_windows(start: date, end: date, days: int = 90) -> Iterator[tuple[date, date]]:
    """Split [start, end] into consecutive inclusive windows of at most ``days`` days."""
    if days < 1:
        raise ValueError("days must be >= 1")
    cur = start
    while cur <= end:
        stop = min(cur + timedelta(days=days - 1), end)
        yield cur, stop
        cur = stop + timedelta(days=1)


# --------------------------------------------------------------------------
# HTML parsing
# --------------------------------------------------------------------------

#: normalised header prefix -> canonical column. Order matters (first prefix wins).
HEADER_MAP: list[tuple[str, str]] = [
    ("slno", "_skip"),
    ("sno", "_skip"),
    ("statename", "state"),
    ("state", "state"),
    ("districtname", "district"),
    ("district", "district"),
    ("marketname", "market"),
    ("market", "market"),
    ("commodity", "commodity"),
    ("variety", "variety"),
    ("grade", "grade"),
    ("minprice", "min_price"),
    ("minimumprice", "min_price"),
    ("maxprice", "max_price"),
    ("maximumprice", "max_price"),
    ("modalprice", "modal_price"),
    ("pricedate", "date"),
    ("reporteddate", "date"),
    ("arrivaldate", "date"),           # must precede the "arrival" prefix
    ("date", "date"),
    ("arrival", "arrivals_tonnes"),    # "Arrivals (Tonnes)"
]


def map_header(h: str) -> str | None:
    n = norm_name(h)
    for prefix, col in HEADER_MAP:
        if n.startswith(prefix):
            return col
    return None


def _find_grid(soup: BeautifulSoup):
    for gid in GRID_IDS:
        t = soup.find("table", id=gid)
        if t is not None:
            return t
    for t in soup.find_all("table"):
        head = " ".join(th.get_text(" ", strip=True) for th in t.find_all("th")).lower()
        if "modal price" in head or "arrival" in head:
            return t
    return None


def is_no_data(html: str) -> bool:
    low = html.lower()
    return any(m in low for m in NO_DATA_MARKERS)


def looks_valid(html: str) -> bool:
    """A cacheable response either has a data grid or an explicit no-data marker."""
    soup = BeautifulSoup(html, "lxml")
    return _find_grid(soup) is not None or is_no_data(html)


def parse_grid_html(html: str, *, state: str = "", source: str = "agmarknet") -> pd.DataFrame:
    """Parse one Agmarknet result page into the normalised schema.

    ``state`` is injected because the grid has no State column. Rows that do not
    parse (sub-total lines, 'No Data Found', blank rows) are dropped.
    """
    soup = BeautifulSoup(html, "lxml")
    table = _find_grid(soup)
    if table is None:
        return normalise_frame(pd.DataFrame(columns=COLUMNS), source)

    rows = table.find_all("tr")
    header_cells: list[str] = []
    body_start = 0
    for i, tr in enumerate(rows):
        ths = tr.find_all("th")
        if ths:
            header_cells = [th.get_text(" ", strip=True) for th in ths]
            body_start = i + 1
            break
    if not header_cells and rows:  # header rendered as <td>
        header_cells = [td.get_text(" ", strip=True) for td in rows[0].find_all("td")]
        body_start = 1
    cols = [map_header(h) for h in header_cells]

    records = []
    for tr in rows[body_start:]:
        tds = tr.find_all("td")
        if len(tds) != len(cols):
            continue  # pager rows, footers, colspan'd "No Data Found"
        rec: dict[str, str] = {}
        for col, td in zip(cols, tds):
            if col and col != "_skip":
                rec[col] = td.get_text(" ", strip=True)
        records.append(rec)

    df = pd.DataFrame.from_records(records)
    if df.empty:
        return normalise_frame(pd.DataFrame(columns=COLUMNS), source)
    if "state" not in df.columns or (df["state"] == "").all():
        df["state"] = state
    df["source"] = source
    return normalise_frame(df, source)


def parse_select_options(html: str, select_id_suffix: str) -> list[tuple[str, str]]:
    """Return (value, label) pairs of the <select> whose id ends with ``select_id_suffix``.

    Placeholder options ("--Select--", value 0/empty) are skipped.
    """
    soup = BeautifulSoup(html, "lxml")
    sel = soup.find("select", id=re.compile(re.escape(select_id_suffix) + r"$"))
    if sel is None:
        return []
    out = []
    for opt in sel.find_all("option"):
        val = (opt.get("value") or "").strip()
        label = opt.get_text(" ", strip=True)
        if not val or val == "0" or label.lower().startswith("--"):
            continue
        out.append((val, label))
    return out


def hidden_form_fields(html: str) -> dict[str, str]:
    """ASP.NET hidden fields (__VIEWSTATE etc.) for postbacks."""
    soup = BeautifulSoup(html, "lxml")
    return {
        i.get("name"): i.get("value", "")
        for i in soup.find_all("input", type="hidden")
        if i.get("name")
    }


def select_name(html: str, select_id_suffix: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    sel = soup.find("select", id=re.compile(re.escape(select_id_suffix) + r"$"))
    return sel.get("name") if sel is not None else None


# --------------------------------------------------------------------------
# HTTP client with cache, rate limit, retries
# --------------------------------------------------------------------------


@dataclass
class FetchStats:
    fetched: int = 0
    cached: int = 0
    failed: int = 0
    invalid: int = 0


class AgmarknetClient:
    """Polite HTTP client: sleep between live requests, retry with backoff."""

    def __init__(
        self,
        sleep_s: float = 1.5,
        retries: int = 4,
        backoff_s: float = 5.0,
        timeout: tuple[float, float] = (15.0, 180.0),
        session: requests.Session | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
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

    def request(self, method: str, url: str, **kw) -> str:
        last_exc: Exception | None = None
        for attempt in range(self.retries + 1):
            self._throttle()
            try:
                r = self.session.request(method, url, timeout=self.timeout, **kw)
                if r.status_code >= 500 or r.status_code == 429:
                    raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
                r.raise_for_status()
                r.encoding = r.encoding or "utf-8"
                return r.text
            except (requests.RequestException,) as exc:
                last_exc = exc
                if attempt < self.retries:
                    delay = self.backoff_s * (2 ** attempt)
                    log.warning("request failed (%s); retry %d/%d in %.0fs",
                                exc, attempt + 1, self.retries, delay)
                    self._sleep(delay)
        raise RuntimeError(f"giving up on {url}: {last_exc}")

    def get(self, url: str) -> str:
        return self.request("GET", url)

    def post(self, url: str, data: dict[str, str]) -> str:
        return self.request("POST", url, data=data)


# --------------------------------------------------------------------------
# Request planning
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RequestSpec:
    kind: str               # price | arrivals
    commodity_key: str
    commodity_id: int
    commodity_name: str
    state_code: str
    state_name: str
    district_id: int | None
    district_name: str | None
    market_id: int | None
    market_name: str | None
    date_from: date
    date_to: date

    def url(self) -> str:
        return build_search_url(
            commodity_id=self.commodity_id, commodity_name=self.commodity_name,
            state_code=self.state_code, state_name=self.state_name,
            date_from=self.date_from, date_to=self.date_to,
            district_id=self.district_id, district_name=self.district_name,
            market_id=self.market_id, market_name=self.market_name, kind=self.kind,
        )

    def cache_path(self, raw_root: Path) -> Path:
        scope = f"{self.state_code}-d{self.district_id or 0}-m{self.market_id or 0}"
        name = f"{self.date_from:%Y%m%d}_{self.date_to:%Y%m%d}.html"
        return raw_root / "agmarknet" / self.kind / self.commodity_key / scope / name


def commodities_for_markets(markets: list[Market], local_commodities: Iterable[str]) -> dict[str, list[Market]]:
    """commodity_key -> markets that should be scraped for it."""
    local = list(dict.fromkeys(local_commodities))
    out: dict[str, list[Market]] = {c: [] for c in local}
    for m in markets:
        wanted = m.commodities if m.commodities is not None else local
        for c in wanted:
            out.setdefault(c, []).append(m)
    return out


def plan_requests(
    ids: dict,
    commodity_markets: dict[str, list[Market]],
    start: date,
    end: date,
    window_days: int = 90,
    kind: str = "price",
) -> list[RequestSpec]:
    """Expand (commodity x state-or-market x window) into RequestSpecs.

    Per state: if every target market for the commodity has both district_id and
    market_id, request each market separately; otherwise one state-wide request.
    """
    specs: list[RequestSpec] = []
    for ckey, mkts in commodity_markets.items():
        cinfo = ids["commodities"].get(ckey)
        if not cinfo or cinfo.get("id") is None:
            log.warning("no Agmarknet id for commodity %r; skipping", ckey)
            continue
        by_state: dict[str, list[Market]] = {}
        for m in mkts:
            by_state.setdefault(m.state, []).append(m)
        for state, ms in by_state.items():
            sname = ids["states"].get(state, {}).get("name", state)
            if all(m.district_id and m.market_id for m in ms):
                scopes = [(m.district_id, m.district, m.market_id, m.market) for m in ms]
            else:
                scopes = [(None, None, None, None)]
            for d_id, d_name, m_id, m_name in scopes:
                for f, t in date_windows(start, end, window_days):
                    specs.append(RequestSpec(
                        kind=kind, commodity_key=ckey, commodity_id=int(cinfo["id"]),
                        commodity_name=cinfo["name"], state_code=state, state_name=sname,
                        district_id=d_id, district_name=d_name, market_id=m_id,
                        market_name=m_name, date_from=f, date_to=t,
                    ))
    return specs


def needs_fetch(path: Path, date_to: date, today: date, refresh_recent_days: int = 7) -> bool:
    """Closed windows are immutable once cached; windows touching the last
    ``refresh_recent_days`` days are refetched if the cache is older than a day."""
    if not path.exists() or path.stat().st_size == 0:
        return True
    if date_to >= today - timedelta(days=refresh_recent_days):
        age_s = time.time() - path.stat().st_mtime
        return age_s > 86400
    return False


def fetch_all(
    specs: list[RequestSpec],
    raw_root: Path,
    client: AgmarknetClient,
    today: date | None = None,
    progress: Callable[[str], None] | None = None,
) -> FetchStats:
    today = today or date.today()
    stats = FetchStats()
    for i, spec in enumerate(specs, 1):
        path = spec.cache_path(raw_root)
        if not needs_fetch(path, spec.date_to, today):
            stats.cached += 1
            continue
        msg = (f"[{i}/{len(specs)}] {spec.kind} {spec.commodity_key} {spec.state_code} "
               f"{spec.date_from}..{spec.date_to}")
        if progress:
            progress(msg)
        try:
            html = client.get(spec.url())
        except RuntimeError as exc:
            log.error("%s FAILED: %s", msg, exc)
            stats.failed += 1
            continue
        if not looks_valid(html):
            # Not a grid and not "no data": captcha / error page / layout change.
            dbg = raw_root / "agmarknet" / "_debug" / path.relative_to(raw_root / "agmarknet")
            dbg.parent.mkdir(parents=True, exist_ok=True)
            dbg.write_text(html, encoding="utf-8")
            log.error("%s returned an unrecognised page; saved to %s", msg, dbg)
            stats.invalid += 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(html, encoding="utf-8")
        tmp.replace(path)
        stats.fetched += 1
    return stats


# --------------------------------------------------------------------------
# Cache -> Parquet
# --------------------------------------------------------------------------


def parse_cache(raw_root: Path, kind: str = "price") -> dict[str, pd.DataFrame]:
    """Parse every cached HTML page of ``kind`` -> {commodity_key: frame}."""
    base = raw_root / "agmarknet" / kind
    out: dict[str, pd.DataFrame] = {}
    if not base.exists():
        return out
    for cdir in sorted(p for p in base.iterdir() if p.is_dir()):
        frames = []
        for f in sorted(cdir.rglob("*.html")):
            state = f.parent.name.split("-")[0]
            frames.append(parse_grid_html(f.read_text(encoding="utf-8"), state=state,
                                          source=f"agmarknet_{kind}" if kind != "price" else "agmarknet"))
        frames = [x for x in frames if not x.empty]
        if frames:
            out[cdir.name] = dedupe(pd.concat(frames, ignore_index=True))
    return out


def filter_to_targets(df: pd.DataFrame, markets: list[Market], commodity_key: str) -> pd.DataFrame:
    """Keep rows whose (state, market) matches a configured target market."""
    if df.empty:
        return df
    keep = pd.Series(False, index=df.index)
    canon = pd.Series("", index=df.index)
    for m in markets:
        if m.commodities is not None and commodity_key not in m.commodities:
            continue
        hit = (df["state"] == m.state) & df["market"].map(lambda s, a=m.aliases: match_market(s, a))
        canon = canon.mask(hit & ~keep, m.market)
        keep |= hit
    out = df[keep].copy()
    out["market_raw"] = out["market"]
    out["market"] = canon[keep]
    return out


def merge_arrivals(prices: pd.DataFrame, arrivals: pd.DataFrame) -> pd.DataFrame:
    """Fill prices.arrivals_tonnes from a separately-scraped arrivals frame."""
    if arrivals.empty or prices.empty:
        return prices
    key = ["date", "state", "market", "variety"]
    a = (arrivals.dropna(subset=["arrivals_tonnes"])
         .groupby(key, as_index=False)["arrivals_tonnes"].sum())
    m = prices.merge(a, on=key, how="left", suffixes=("", "_arr"))
    m["arrivals_tonnes"] = m["arrivals_tonnes"].fillna(m["arrivals_tonnes_arr"])
    return m.drop(columns=["arrivals_tonnes_arr"])


def write_parquet(frames: dict[str, pd.DataFrame], out_dir: Path) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    for ckey, df in frames.items():
        df = df[[c for c in COLUMNS]]  # drop helper columns
        df.to_parquet(out_dir / f"{ckey}.parquet", index=False)
        counts[ckey] = len(df)
    return counts


def run_ingest(
    paths: Paths,
    start: date,
    end: date,
    *,
    commodities: list[str] | None = None,
    window_days: int = 90,
    sleep_s: float = 1.5,
    with_arrivals: bool = False,
    parse_only: bool = False,
    dry_run: bool = False,
    progress: Callable[[str], None] | None = None,
    force_legacy: bool = False,
) -> dict:
    """LEGACY full ingest: plan -> fetch (cached) -> parse -> filter -> Parquet.

    Non-functional since Agmarknet 2.0 (captcha); refuses to run unless ``force_legacy``.
    ``parse_only=True`` (re-parse an old cache) is still allowed.
    """
    if not (force_legacy or parse_only):
        raise RuntimeError("the agmarknet.gov.in scraper is legacy/non-functional (Agmarknet 2.0 "
                           "is captcha-gated); use `farm ingest` (CEDA) or `--from-csv`")
    ids = load_ids(paths.config / "agmarknet_ids.yaml")
    markets = load_markets(paths.config / "markets.yaml")
    crops = load_crops(paths.config / "crops.yaml")
    local = [c.commodity for c in crops.crops.values() if c.enabled and c.price_source == "agmarknet"]
    cm = commodities_for_markets(markets, local)
    if commodities:
        cm = {k: v for k, v in cm.items() if k in commodities}

    kinds = ["price"] + (["arrivals"] if with_arrivals else [])
    summary: dict = {"requests": {}, "stats": {}, "rows": {}}
    if not parse_only:
        client = AgmarknetClient(sleep_s=sleep_s)
        for kind in kinds:
            specs = plan_requests(ids, cm, start, end, window_days, kind)
            summary["requests"][kind] = len(specs)
            if dry_run:
                for s in specs[:5]:
                    (progress or print)(s.url())
                continue
            summary["stats"][kind] = fetch_all(specs, paths.raw, client, progress=progress).__dict__
    if dry_run:
        return summary

    prices = parse_cache(paths.raw, "price")
    arrivals = parse_cache(paths.raw, "arrivals") if with_arrivals else {}
    final = {}
    for ckey, df in prices.items():
        if ckey not in cm:
            continue
        f = filter_to_targets(df, cm[ckey], ckey)
        if ckey in arrivals:
            f = merge_arrivals(f, filter_to_targets(arrivals[ckey], cm[ckey], ckey))
        # canonical commodity key (e.g. "onion") so every source joins the same way
        f["commodity"] = ckey
        final[ckey] = f
    summary["rows"] = write_parquet(final, paths.parquet / "agmarknet")
    unmatched = {k: sorted(set(prices[k]["market"]) - set(final[k]["market_raw"]))[:15]
                 for k in final if k in prices}
    summary["unmatched_markets_sample"] = unmatched
    (paths.raw / "agmarknet").mkdir(parents=True, exist_ok=True)
    (paths.raw / "agmarknet" / "last_ingest.json").write_text(json.dumps(summary, indent=2, default=str))
    return summary


# --------------------------------------------------------------------------
# --list-ids : refresh IDs from the live dropdowns
# --------------------------------------------------------------------------


def list_live_ids(
    client: AgmarknetClient | None = None,
    states: Iterable[str] = ("TN", "MH", "KK"),
    with_markets: bool = True,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Fetch live <select> options from the portal.

    Commodities and states come from a plain GET. Districts and markets are
    cascading dropdowns populated by ASP.NET postbacks; we emulate them by
    POSTing the form with ``__EVENTTARGET`` set to the dropdown's name.
    The postback emulation is BEST-EFFORT and UNVERIFIED.
    """
    client = client or AgmarknetClient(sleep_s=1.5)
    html = ""
    for path in (HOME_PATH, SEARCH_PATH):
        try:
            html = client.get(BASE_URL + path)
        except RuntimeError as exc:
            log.warning("GET %s failed: %s", path, exc)
            continue
        if parse_select_options(html, "ddlCommodity"):
            page_url = BASE_URL + path
            break
    else:
        raise RuntimeError("could not find ddlCommodity on the portal; layout may have changed")

    result: dict = {
        "commodities": {label: val for val, label in parse_select_options(html, "ddlCommodity")},
        "states": {label: val for val, label in parse_select_options(html, "ddlState")},
        "districts": {},
        "markets": {},
    }
    if not with_markets:
        return result

    sel_state = select_name(html, "ddlState")
    sel_district = select_name(html, "ddlDistrict")
    for st in states:
        if progress:
            progress(f"districts for {st}")
        form = hidden_form_fields(html)
        form.update({"__EVENTTARGET": sel_state or "ddlState", "__EVENTARGUMENT": ""})
        if sel_state:
            form[sel_state] = st
        try:
            st_html = client.post(page_url, form)
        except RuntimeError as exc:
            log.warning("district postback for %s failed: %s", st, exc)
            continue
        dists = parse_select_options(st_html, "ddlDistrict")
        result["districts"][st] = {label: val for val, label in dists}
        for d_val, d_label in dists:
            if progress:
                progress(f"  markets for {st}/{d_label}")
            form2 = hidden_form_fields(st_html)
            form2.update({"__EVENTTARGET": sel_district or "ddlDistrict", "__EVENTARGUMENT": ""})
            if sel_state:
                form2[sel_state] = st
            if sel_district:
                form2[sel_district] = d_val
            try:
                d_html = client.post(page_url, form2)
            except RuntimeError:
                continue
            result["markets"].setdefault(st, {})[d_label] = {
                label: val for val, label in parse_select_options(d_html, "ddlMarket")
            }
    return result


def diff_ids(curated: dict, live: dict) -> list[str]:
    """Human-readable differences between config/agmarknet_ids.yaml and the live dropdown."""
    lines = []
    live_by_norm = {norm_name(k): (k, v) for k, v in live.get("commodities", {}).items()}
    for key, info in curated["commodities"].items():
        hit = live_by_norm.get(norm_name(info["name"]))
        if hit is None:
            # loose match: live label containing curated name's first word
            first = norm_name(info["name"].split("(")[0])
            cands = [(k, v) for n, (k, v) in live_by_norm.items() if n.startswith(first)]
            lines.append(f"{key}: label {info['name']!r} not found live; candidates: {cands[:5]}")
        elif str(info.get("id")) != str(hit[1]):
            lines.append(f"{key}: curated id {info.get('id')} != live id {hit[1]} ({hit[0]!r})")
        else:
            lines.append(f"{key}: OK (id {hit[1]})")
    return lines
