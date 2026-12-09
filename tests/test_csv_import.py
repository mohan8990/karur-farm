import shutil

import yaml

from farm.ingest.csv_import import import_file, resolve_commodity

from conftest import REPO


def ids():
    return yaml.safe_load((REPO / "config" / "agmarknet_ids.yaml").read_text())


def test_agmarknet_export_csv(fixtures):
    df = import_file(fixtures / "agmarknet_export.csv", state="TN", ids=ids())
    assert len(df) == 3                      # duplicate removed, blank modal dropped
    assert set(df["commodity"]) == {"tomato"}
    assert set(df["state"]) == {"TN"}
    assert set(df["source"]) == {"agmarknet_export"}
    karur = df[df["market"] == "Karur"].iloc[0]
    assert karur["min_price"] == 1150         # NR -> modal


def test_ceda_csv(fixtures):
    df = import_file(fixtures / "ceda_sample.csv", ids=ids())
    assert len(df) == 4
    assert set(df["state"]) == {"TN", "MH"}
    assert set(df["commodity"]) == {"onion", "green_chilli"}
    assert set(df["source"]) == {"ceda"}
    assert df["arrivals_tonnes"].notna().sum() == 3


def test_arrivals_unit_quintals(fixtures):
    df = import_file(fixtures / "ceda_sample.csv", ids=ids(), arrivals_unit="quintals")
    assert df["arrivals_tonnes"].max() == 120.0


def test_html_disguised_xls(fixtures, tmp_path):
    f = tmp_path / "Agmarknet_Price_Report.xls"
    shutil.copy(fixtures / "agmarknet_price_onion_tn.html", f)
    df = import_file(f, state="TN", ids=ids())
    assert len(df) == 8 and set(df["commodity"]) == {"onion"}


def test_resolve_commodity():
    i = ids()
    assert resolve_commodity("Onion", i) == "onion"
    assert resolve_commodity("Bhindi(Ladies Finger)", i) == "bhindi"
    assert resolve_commodity("Green Chilli", i) == "green_chilli"
    assert resolve_commodity("Dragon Fruit", i) == "dragonfruit"
