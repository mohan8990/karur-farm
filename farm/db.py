"""Build and query the DuckDB analysis database from Parquet."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import duckdb
import pandas as pd

from farm.config import Paths

SYNTHETIC_SOURCE = "synthetic"
#: market-name suffix of district aggregates (CEDA) - see farm/ingest/ceda.py
AGGREGATE_SUFFIX = "(all markets)"


def _norm_sql(col: str) -> str:
    """SQL expression: lowercase alphanumerics only (matches farm.schema.norm_name)."""
    return f"regexp_replace(lower(coalesce({col}, '')), '[^a-z0-9]', '', 'g')"


#: directories under data/parquet/ that are not price sources (weather history)
NON_PRICE_DIRS = {"weather"}


def parquet_sources(paths: Paths) -> dict[str, list[str]]:
    """{source_dir: [parquet files]} under data/parquet/ (top level of each directory only,
    so data/parquet/synthetic/weather/ is not read as prices; data/parquet/weather/ is
    skipped explicitly)."""
    out: dict[str, list[str]] = {}
    if not paths.parquet.exists():
        return out
    for d in sorted(p for p in paths.parquet.iterdir() if p.is_dir() and p.name not in NON_PRICE_DIRS):
        files = sorted(str(f) for f in d.glob("*.parquet"))
        if files:
            out[d.name] = files
    return out


def build_db(paths: Paths, include_synthetic: str = "auto") -> dict:
    """(Re)create data/karur.duckdb with table ``prices`` and ``meta``.

    include_synthetic: "auto" (only if no real source exists), "yes", "no".
    """
    srcs = parquet_sources(paths)
    real = {k: v for k, v in srcs.items() if k != SYNTHETIC_SOURCE}
    if include_synthetic == "yes" or (include_synthetic == "auto" and not real):
        chosen = srcs
    else:
        chosen = real
    files = [f for fs in chosen.values() for f in fs]
    if not files:
        raise FileNotFoundError(
            f"no Parquet files under {paths.parquet}. Run `farm ingest`, "
            "`farm ingest --from-csv`, or `farm dev-synth` first.")
    paths.duckdb.parent.mkdir(parents=True, exist_ok=True)
    if paths.duckdb.exists():
        paths.duckdb.unlink()
    con = duckdb.connect(str(paths.duckdb))
    try:
        con.execute(
            "CREATE TABLE prices AS SELECT CAST(date AS DATE) AS date, state, district, market, "
            "commodity, variety, grade, CAST(min_price AS DOUBLE) AS min_price, "
            "CAST(max_price AS DOUBLE) AS max_price, CAST(modal_price AS DOUBLE) AS modal_price, "
            "CAST(arrivals_tonnes AS DOUBLE) AS arrivals_tonnes, source "
            "FROM read_parquet(?, union_by_name=true)", [files])
        # duplicate observations within a source (e.g. overlapping CSV exports): keep one.
        # grade is part of the key because CEDA stores each of a crop's commodity ids as
        # its own row (grade "ceda:<id>").
        con.execute("""
            CREATE OR REPLACE TABLE prices AS
            SELECT * EXCLUDE (rn) FROM (
              SELECT *, row_number() OVER (
                PARTITION BY date, state, district, market, commodity, variety, grade, source
                ORDER BY (arrivals_tonnes IS NOT NULL) DESC) AS rn
              FROM prices) WHERE rn = 1""")
        # Prefer per-market rows (Agmarknet CSV exports) over CEDA district aggregates
        # ("<district> (all markets)") for the same date, state, district and commodity.
        n_before = con.execute("SELECT count(*) FROM prices").fetchone()[0]
        con.execute(f"""
            CREATE OR REPLACE TABLE prices AS
            SELECT p.* FROM prices p
            WHERE NOT (p.market LIKE '%{AGGREGATE_SUFFIX}' AND EXISTS (
              SELECT 1 FROM prices q
              WHERE q.market NOT LIKE '%{AGGREGATE_SUFFIX}' AND q.source <> '{SYNTHETIC_SOURCE}'
                AND q.date = p.date AND q.state = p.state AND q.commodity = p.commodity
                AND {_norm_sql('q.district')} = {_norm_sql('p.district')}))""")
        n_after = con.execute("SELECT count(*) FROM prices").fetchone()[0]
        long_files = sorted(str(f) for f in paths.parquet_long.glob("*/*.parquet")) \
            if paths.parquet_long.exists() else []
        if long_files:
            con.execute(
                "CREATE TABLE prices_monthly AS SELECT CAST(date AS DATE) AS month, state, district, "
                "market, commodity, variety, grade, CAST(min_price AS DOUBLE) AS min_price, "
                "CAST(max_price AS DOUBLE) AS max_price, CAST(modal_price AS DOUBLE) AS modal_price, "
                "CAST(arrivals_tonnes AS DOUBLE) AS arrivals_tonnes, source "
                "FROM read_parquet(?, union_by_name=true)", [long_files])
        con.execute("CREATE TABLE meta AS SELECT ? AS built_at, ? AS sources",
                    [datetime.now().isoformat(timespec="seconds"), ",".join(sorted(chosen))])
        n, lo, hi = con.execute("SELECT count(*), min(date), max(date) FROM prices").fetchone()
        by_src = dict(con.execute("SELECT source, count(*) FROM prices GROUP BY 1").fetchall())
    finally:
        con.close()
    return {"rows": n, "from": lo, "to": hi, "by_source": by_src, "skipped_sources":
            sorted(set(srcs) - set(chosen)), "ceda_aggregates_replaced": int(n_before - n_after),
            "monthly_files": len(long_files)}


@dataclass
class PriceData:
    df: pd.DataFrame
    sources: list[str]

    @property
    def is_synthetic(self) -> bool:
        return SYNTHETIC_SOURCE in self.sources


def load_prices(paths: Paths) -> PriceData:
    if not paths.duckdb.exists():
        raise FileNotFoundError(f"{paths.duckdb} missing - run `farm build-db` first")
    con = duckdb.connect(str(paths.duckdb), read_only=True)
    try:
        df = con.execute("SELECT * FROM prices").df()
        sources = sorted(df["source"].dropna().unique().tolist())
    finally:
        con.close()
    df["date"] = pd.to_datetime(df["date"])
    return PriceData(df=df, sources=sources)


SYNTH_BANNER = ("SYNTHETIC DATA - generated by `farm dev-synth` for development. "
                "Not real mandi prices. Do not make planting decisions from these numbers.")
