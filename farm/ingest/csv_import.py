"""Fallback importer for already-downloaded price files.

Supported inputs (auto-detected):

* **Agmarknet export** - the portal's "Export to Excel/CSV". The ``.xls`` export is
  frequently an HTML table in disguise; that case is routed to the HTML grid parser.
  Columns: Sl no., District Name, Market Name, Commodity, Variety, Grade,
  Min/Max/Modal Price (Rs./Quintal), Price Date. No State column - pass ``state``.
* **CEDA-Ashoka** cleaned Agmarknet extracts (ceda.ashoka.edu.in). Their exact
  column names are UNVERIFIED; headers are mapped through a generous alias list
  (``state_name``, ``market_name``, ``modal_price``, ``arrival_quantity`` ...).
* Any CSV/XLSX that already uses the normalised schema column names.

Output: normalised schema, ``commodity`` resolved to the canonical key from
``config/agmarknet_ids.yaml`` (e.g. "Onion" -> "onion") where possible.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from farm.ingest.agmarknet import map_header, parse_grid_html
from farm.schema import COLUMNS, norm_name, normalise_frame

#: Extra exact (normalised) header aliases beyond agmarknet.HEADER_MAP prefixes.
EXTRA_ALIASES: dict[str, str] = {
    "min": "min_price", "max": "max_price", "modal": "modal_price",
    "minpricersquintal": "min_price", "maxpricersquintal": "max_price",
    "modalpricersquintal": "modal_price",
    "mandi": "market", "mandiname": "market", "apmc": "market", "apmcname": "market",
    "commodityname": "commodity", "cropname": "commodity",
    "quantity": "arrivals_tonnes", "arrivalquantity": "arrivals_tonnes",
    "arrivalqty": "arrivals_tonnes", "arrivalstonnes": "arrivals_tonnes",
    "t": "date", "day": "date",
    "statecode": "_skip", "districtcode": "_skip", "marketcode": "_skip",
    "commoditycode": "_skip", "varietycode": "_skip",
    "source": "source",
}


def map_any_header(h: str) -> str | None:
    n = norm_name(h)
    if n in EXTRA_ALIASES:
        return EXTRA_ALIASES[n]
    if n in {c.replace("_", "") for c in COLUMNS}:
        return {c.replace("_", ""): c for c in COLUMNS}[n]
    return map_header(h)


def resolve_commodity(label: str, ids: dict | None) -> str:
    """Map an Agmarknet commodity label to its config key; fallback: slug of the label."""
    if not ids:
        return norm_name(label)
    n = norm_name(label)
    for key, info in ids.get("commodities", {}).items():
        if n == norm_name(info["name"]) or n == norm_name(key):
            return key
    for key, info in ids.get("commodities", {}).items():  # looser: same leading word(s)
        base = norm_name(str(info["name"]).split("(")[0])
        if base and n.startswith(base):
            return key
    return n


def resolve_state(value: str, ids: dict | None) -> str:
    """'Tamil Nadu' -> 'TN' using config/agmarknet_ids.yaml; codes pass through."""
    if not ids or not value:
        return value
    n = norm_name(value)
    for code, info in ids.get("states", {}).items():
        if n in {norm_name(code), norm_name(info.get("name", ""))}:
            return code
    return value


def detect_format(df: pd.DataFrame) -> str:
    heads = {norm_name(c) for c in df.columns}
    if any(h.startswith("modalprice") for h in heads) and any(h.startswith("pricedate") for h in heads):
        return "agmarknet"
    return "ceda"


def read_table(path: Path) -> pd.DataFrame | str:
    """Read CSV/XLS(X). Returns raw HTML text when the file is an HTML table."""
    head = path.read_bytes()[:2048].lstrip().lower()
    if head.startswith(b"<") or b"<table" in head or b"<html" in head:
        return path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in {".xlsx", ".xls"}:
        return pd.read_excel(path, dtype=str)  # needs openpyxl/xlrd if used
    return pd.read_csv(path, dtype=str, encoding_errors="replace")


def import_file(
    path: Path,
    *,
    state: str = "",
    fmt: str = "auto",
    ids: dict | None = None,
    arrivals_unit: str = "tonnes",
) -> pd.DataFrame:
    """Load one file into the normalised schema."""
    raw = read_table(Path(path))
    if isinstance(raw, str):
        df = parse_grid_html(raw, state=state, source="agmarknet_export")
    else:
        fmt = detect_format(raw) if fmt == "auto" else fmt
        mapping = {c: map_any_header(c) for c in raw.columns}
        keep = {c: m for c, m in mapping.items() if m and m != "_skip"}
        # first column wins if two map to the same target
        seen: dict[str, str] = {}
        for c, m in keep.items():
            seen.setdefault(m, c)
        df = raw[list(seen.values())].rename(columns={v: k for k, v in seen.items()})
        if "state" not in df.columns:
            df["state"] = state
        src = "agmarknet_export" if fmt == "agmarknet" else "ceda"
        df["source"] = src
        df = normalise_frame(df, src)
    if arrivals_unit == "quintals":
        df["arrivals_tonnes"] = df["arrivals_tonnes"] / 10.0
    if not df.empty:
        df["commodity"] = [resolve_commodity(c, ids) for c in df["commodity"]]
        df["state"] = [resolve_state(x, ids) for x in df["state"]]
    return df[COLUMNS]
