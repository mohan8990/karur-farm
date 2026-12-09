from datetime import date

import pandas as pd

from farm.schema import clean_number, dedupe, match_market, normalise_frame, parse_date


def test_parse_date_variants():
    assert parse_date("02 Jan 2024") == date(2024, 1, 2)
    assert parse_date("02-Jan-2024") == date(2024, 1, 2)
    assert parse_date("02/01/2024") == date(2024, 1, 2)
    assert parse_date("2024-01-02") == date(2024, 1, 2)
    assert parse_date("2024-01-02 00:00:00") == date(2024, 1, 2)
    assert parse_date("  02   Jan 2024 ") == date(2024, 1, 2)
    assert parse_date("") is None
    assert parse_date("garbage") is None
    assert parse_date(None) is None


def test_clean_number():
    assert clean_number("1,250") == 1250.0
    assert clean_number(" 3,200.50 ") == 3200.5
    assert clean_number("Rs. 900") == 900.0
    assert clean_number(1200) == 1200.0
    for junk in ("NR", "", "-", "N/A", None, float("nan")):
        assert clean_number(junk) is None


def test_normalise_drops_and_repairs():
    df = pd.DataFrame({
        "date": ["02 Jan 2024", "", "03 Jan 2024", "04 Jan 2024"],
        "market": ["A", "A", "A", "A"], "commodity": ["Onion"] * 4, "variety": ["Small"] * 4,
        "min_price": ["NR", "1", "3,600", "1"], "max_price": ["3000", "1", "3,000", "1"],
        "modal_price": ["2800", "1", "3,300", "0"],
    })
    out = normalise_frame(df, "test")
    assert len(out) == 2                         # blank date & zero modal dropped
    r0 = out.iloc[0]
    assert r0["min_price"] == 2800               # NR min filled with modal
    r1 = out.iloc[1]
    assert (r1["min_price"], r1["max_price"]) == (3000, 3600)  # swapped
    assert (out["source"] == "test").all()


def test_dedupe_prefers_arrivals():
    base = dict(date=pd.Timestamp("2024-01-02"), state="TN", district="D", market="M",
                commodity="onion", variety="Small", grade="FAQ", min_price=1.0, max_price=2.0,
                modal_price=1.5, source="x")
    df = pd.DataFrame([{**base, "arrivals_tonnes": 5.0}, {**base, "arrivals_tonnes": None}])
    out = dedupe(df)
    assert len(out) == 1 and out.iloc[0]["arrivals_tonnes"] == 5.0


def test_match_market():
    assert match_market("Trichy(Thiruverumbur)", ["Trichy"])
    assert match_market("Karur(Uzhavar Sandhai )", ["Karur"])
    assert match_market("Pimpalgaon Baswant(Saykheda)", ["Pimpalgaon"])
    assert not match_market("Madurai", ["Karur", "Trichy"])
