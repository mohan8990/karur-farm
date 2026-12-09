from datetime import date, timedelta

import pandas as pd
import pytest
import requests

from farm.config import Market
from farm.ingest import agmarknet as A


def read(fixtures, name):
    return (fixtures / name).read_text(encoding="utf-8")


def test_parse_price_grid(fixtures):
    df = A.parse_grid_html(read(fixtures, "agmarknet_price_onion_tn.html"), state="TN")
    # 10 data rows - 1 duplicate - 1 blank date (pager row ignored)
    assert len(df) == 8
    assert set(df["state"]) == {"TN"}
    odd = df[(df["market"] == "Oddanchatram")].sort_values("date")
    assert list(odd["modal_price"]) == [3200, 3300]
    assert odd.iloc[0]["min_price"] == 2800 and odd.iloc[0]["max_price"] == 3600
    assert odd.iloc[0]["date"] == pd.Timestamp("2024-01-02")
    dind = df[df["market"] == "Dindigul"].iloc[0]
    assert dind["min_price"] == 2400  # NR -> modal
    pol = df[df["market"] == "Pollachi"].iloc[0]
    assert pol["min_price"] <= pol["max_price"]
    assert df["arrivals_tonnes"].isna().all()
    assert (df["source"] == "agmarknet").all()


def test_no_data_and_validity(fixtures):
    html = read(fixtures, "agmarknet_nodata.html")
    assert A.is_no_data(html)
    assert A.looks_valid(html)
    assert A.parse_grid_html(html, state="TN").empty
    assert not A.looks_valid("<html><body>Service Unavailable</body></html>")


def test_parse_arrivals_grid(fixtures):
    df = A.parse_grid_html(read(fixtures, "agmarknet_arrivals_tomato_tn.html"), state="TN")
    assert len(df) == 3
    o = df[df["market"] == "Oddanchatram"].sort_values("date")
    assert list(o["arrivals_tonnes"]) == [120.5, 98.0]
    assert df[df["market"] == "Karur"]["arrivals_tonnes"].isna().all()


def test_header_mapping():
    assert A.map_header("Modal Price (Rs./Quintal)") == "modal_price"
    assert A.map_header("Arrivals (Tonnes)") == "arrivals_tonnes"
    assert A.map_header("Arrival Date") == "date"
    assert A.map_header("Reported Date") == "date"
    assert A.map_header("Sl no.") == "_skip"
    assert A.map_header("District Name") == "district"


def test_filter_to_targets_and_merge(fixtures):
    df = A.parse_grid_html(read(fixtures, "agmarknet_price_onion_tn.html"), state="TN")
    mk = [Market("TN", "Karur", "Karur", ["Karur"]), Market("TN", "Trichy", "Trichy", ["Trichy"]),
          Market("TN", "Dindigul", "Oddanchatram", ["Oddanchatram"]),
          Market("MH", "Nashik", "Lasalgaon", ["Lasalgaon"], role="benchmark", commodities=["onion"])]
    f = A.filter_to_targets(df, mk, "onion")
    assert set(f["market"]) == {"Karur", "Trichy", "Oddanchatram"}
    assert "Madurai" not in set(f["market_raw"])
    arr = pd.DataFrame({"date": [pd.Timestamp("2024-01-02")], "state": ["TN"], "market": ["Oddanchatram"],
                        "variety": ["Small"], "arrivals_tonnes": [42.0]})
    m = A.merge_arrivals(f, arr)
    got = m[(m["market"] == "Oddanchatram") & (m["date"] == "2024-01-02")]["arrivals_tonnes"]
    assert list(got) == [42.0]


def test_url_and_windows():
    url = A.build_search_url(commodity_id=23, commodity_name="Onion", state_code="TN",
                             state_name="Tamil Nadu", date_from=date(2024, 1, 1), date_to=date(2024, 3, 30))
    assert "Tx_Commodity=23" in url and "Tx_State=TN" in url and "Tx_District=0" in url
    assert "DateFrom=01-Jan-2024" in url and "To_Date=30-Mar-2024" in url and "Tx_Trend=0" in url
    w = list(A.date_windows(date(2024, 1, 1), date(2024, 12, 31), 90))
    assert w[0] == (date(2024, 1, 1), date(2024, 3, 30))
    assert w[-1][1] == date(2024, 12, 31)
    for (a, b), (c, _) in zip(w, w[1:]):
        assert c == b + timedelta(days=1) and (b - a).days <= 89


def test_plan_requests_statewide_vs_market():
    ids = {"commodities": {"onion": {"id": 23, "name": "Onion"}, "carrot": {"id": None, "name": "Carrot"}},
           "states": {"TN": {"name": "Tamil Nadu"}, "MH": {"name": "Maharashtra"}}}
    tn = [Market("TN", "Karur", "Karur", ["Karur"]), Market("TN", "Dindigul", "Dindigul", ["Dindigul"])]
    mh = [Market("MH", "Nashik", "Lasalgaon", ["Lasalgaon"], district_id=5, market_id=77)]
    specs = A.plan_requests(ids, {"onion": tn + mh, "carrot": tn}, date(2024, 1, 1), date(2024, 6, 30), 90)
    tn_specs = [s for s in specs if s.state_code == "TN"]
    mh_specs = [s for s in specs if s.state_code == "MH"]
    assert len(tn_specs) == 3 and all(s.market_id is None for s in tn_specs)   # state-wide, 3 windows
    assert len(mh_specs) == 3 and all(s.market_id == 77 for s in mh_specs)     # per-market
    assert not [s for s in specs if s.commodity_key == "carrot"]               # null id skipped


class FakeClient:
    def __init__(self, html):
        self.html = html
        self.calls = 0

    def get(self, url):
        self.calls += 1
        return self.html


def test_fetch_all_caches(tmp_path, fixtures):
    ids = {"commodities": {"onion": {"id": 23, "name": "Onion"}}, "states": {"TN": {"name": "Tamil Nadu"}}}
    specs = A.plan_requests(ids, {"onion": [Market("TN", "Karur", "Karur", ["Karur"])]},
                            date(2023, 1, 1), date(2023, 6, 30), 90)
    client = FakeClient(read(fixtures, "agmarknet_price_onion_tn.html"))
    s1 = A.fetch_all(specs, tmp_path, client, today=date(2024, 6, 1))
    assert s1.fetched == len(specs) and client.calls == len(specs)
    s2 = A.fetch_all(specs, tmp_path, client, today=date(2024, 6, 1))
    assert s2.fetched == 0 and s2.cached == len(specs) and client.calls == len(specs)
    parsed = A.parse_cache(tmp_path, "price")
    assert len(parsed["onion"]) == 8  # identical pages dedupe to the same rows


def test_fetch_all_rejects_unknown_pages(tmp_path):
    ids = {"commodities": {"onion": {"id": 23, "name": "Onion"}}, "states": {"TN": {"name": "Tamil Nadu"}}}
    specs = A.plan_requests(ids, {"onion": [Market("TN", "Karur", "Karur", ["Karur"])]},
                            date(2023, 1, 1), date(2023, 1, 31), 90)
    st = A.fetch_all(specs, tmp_path, FakeClient("<html>captcha</html>"), today=date(2024, 1, 1))
    assert st.invalid == 1 and not specs[0].cache_path(tmp_path).exists()


class FlakySession(requests.Session):
    def __init__(self, fail_times):
        super().__init__()
        self.fail_times = fail_times
        self.n = 0

    def request(self, method, url, **kw):
        self.n += 1
        r = requests.Response()
        r.status_code = 503 if self.n <= self.fail_times else 200
        r._content = b"<html>ok</html>"
        return r


def test_client_retries_with_backoff():
    sleeps = []
    c = A.AgmarknetClient(sleep_s=0, retries=3, backoff_s=1, session=FlakySession(2), sleeper=sleeps.append)
    assert c.get("http://x") == "<html>ok</html>"
    assert [s for s in sleeps if s >= 1] == [1, 2]
    c2 = A.AgmarknetClient(sleep_s=0, retries=1, backoff_s=1, session=FlakySession(5), sleeper=lambda s: None)
    with pytest.raises(RuntimeError):
        c2.get("http://x")


def test_select_options_and_diff(fixtures):
    html = read(fixtures, "agmarknet_home_selects.html")
    com = A.parse_select_options(html, "ddlCommodity")
    assert ("23", "Onion") in com and all(v != "0" for v, _ in com)
    assert A.parse_select_options(html, "ddlState")[0] == ("TN", "Tamil Nadu")
    assert A.select_name(html, "ddlState") == "ctl00$ddlState"
    assert A.hidden_form_fields(html)["__VIEWSTATE"] == "abc123"
    live = {"commodities": {label: v for v, label in com}}
    curated = {"commodities": {"onion": {"id": 23, "name": "Onion"},
                               "sesamum": {"id": 11, "name": "Sesamum(Sesame,Gingelly,Til)"},
                               "maize": {"id": 4, "name": "Maize"}}}
    d = A.diff_ids(curated, live)
    assert d[0].startswith("onion: OK")
    assert "999" in d[1]
    assert "not found live" in d[2]
