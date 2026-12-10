"""CEDA ingest concurrency: token-bucket rate limit, atomic cache writes, concurrent fetch
gives byte-identical Parquet to the serial path, Ctrl-C leaves a consistent cache."""

from __future__ import annotations

import json
import os
import random
import threading
import time
from datetime import date, timedelta

import pandas as pd
import pytest
from typer.testing import CliRunner

from conftest import copy_project
from farm.ingest import ceda as C


# ------------------------------------------------------------------ rate limiter
def test_rate_limiter_fake_clock_is_exact():
    now = [0.0]
    slept = []

    def sleep(s):
        slept.append(s)
        now[0] += s
    rl = C.RateLimiter(4.0, clock=lambda: now[0], sleeper=sleep)
    for _ in range(9):
        rl.acquire()
    # first token is free (burst 1), then one every 0.25 s
    assert now[0] == pytest.approx(2.0) and len(slept) == 8
    assert C.RateLimiter(0).acquire() == 0.0 and C.RateLimiter(None).acquire() == 0.0


def test_rate_limiter_global_across_threads_coarse_timing():
    rl = C.RateLimiter(20.0)              # 20 req/s shared by 4 threads
    stamps = []
    lock = threading.Lock()

    def worker():
        for _ in range(10):
            rl.acquire()
            with lock:
                stamps.append(time.monotonic())
    t0 = time.monotonic()
    ts = [threading.Thread(target=worker) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    elapsed = time.monotonic() - t0
    assert len(stamps) == 40
    assert 1.7 <= elapsed <= 4.0, elapsed           # (40 - 1) / 20 = 1.95 s; coarse bounds
    stamps.sort()
    # no 1-second window ever holds more than rate + burst acquisitions
    j = 0
    for i, s in enumerate(stamps):
        while stamps[j] < s - 1.0:
            j += 1
        assert i - j + 1 <= 21 + 1


def test_rate_args_and_eta():
    assert C.rate_from_args(None, None) == C.DEFAULT_RATE
    assert C.rate_from_args(None, 0.75) == pytest.approx(1 / 0.75)       # deprecated --sleep
    assert C.rate_from_args(3.0, 0.75) == 3.0                             # --rate wins
    assert C.rate_from_args(None, 0) == 0.0
    # 4 workers at 0.8 s latency can do 5 req/s, so rate 6 is not binding
    assert C.eta_minutes(3000, workers=4, rate=6.0, latency_s=0.8) == pytest.approx(10.0)
    assert C.eta_minutes(3000, workers=8, rate=6.0, latency_s=0.8) == pytest.approx(round(3000 / 6 / 60, 1))
    assert C.eta_minutes(3000, workers=1, rate=6.0, latency_s=0.8) == pytest.approx(40.0)


# ------------------------------------------------------------------ atomic cache write
def test_atomic_write_never_leaves_partial_files(tmp_path, monkeypatch):
    p = tmp_path / "a" / "b.json"
    C.atomic_write_text(p, '{"data": [1]}')
    assert json.loads(p.read_text()) == {"data": [1]}
    assert [f.name for f in p.parent.iterdir()] == ["b.json"]

    def boom(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(C.os, "replace", boom)
    with pytest.raises(OSError):
        C.atomic_write_text(p, '{"data": [2, 3]}')
    monkeypatch.undo()
    assert json.loads(p.read_text()) == {"data": [1]}                    # old content intact
    assert [f.name for f in p.parent.iterdir()] == ["b.json"]            # temp file removed
    # a truncated cache file from an older version is treated as missing, not crashed on
    p.write_text('{"data": [1, 2')
    assert C.read_cache(p) is None
    # concurrent writers to different chunks of the same directory do not collide
    paths = [tmp_path / "c" / f"{i}.json" for i in range(40)]
    ts = [threading.Thread(target=C.atomic_write_text, args=(q, json.dumps({"data": [i]})))
          for i, q in enumerate(paths)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert all(json.loads(q.read_text()) == {"data": [i]} for i, q in enumerate(paths))
    assert len(list((tmp_path / "c").iterdir())) == 40


# ------------------------------------------------------------------ concurrent == serial
class SlowFake:
    """Deterministic answers, random latency (shuffles completion order), thread-safe log."""

    def __init__(self, jitter: float = 0.004, seed: int = 0, fail_after: int | None = None):
        self.calls: list[dict] = []
        self.lock = threading.Lock()
        self.rng = random.Random(seed)
        self.jitter = jitter
        self.fail_after = fail_after

    def post_json(self, url, body):
        with self.lock:
            self.calls.append(body)
            n = len(self.calls)
            d = self.rng.random() * self.jitter
        if self.fail_after is not None and n > self.fail_after:
            raise KeyboardInterrupt
        time.sleep(d)
        return answer(url, body)


def answer(url, body):
    s, e = date.fromisoformat(body["start_date"]), date.fromisoformat(body["end_date"])
    cid, did = body["commodity_id"], body["district_id"]
    if body["calculation_type"] == "m":
        months = pd.date_range(s, e, freq="MS")
        if url.endswith("/api/quantities"):
            return {"data": []}
        return {"data": [{"t": m.strftime("%Y-%m"), "p_min": 1000 + cid, "p_max": 1500 + cid,
                          "p_modal": 1200 + cid + m.month} for m in months]}
    days = [s + timedelta(days=i) for i in range((e - s).days + 1)]
    if (e - s).days > 200 and cid == 23 and did == 612:              # forces a 500-row split
        days = [days[i % len(days)] for i in range(C.ROW_CAP)]
    else:
        days = days[::3]
    if url.endswith("/api/quantities"):
        return {"data": [{"t": d.isoformat(), "qty": round(0.1 * (d.day + cid), 2)} for d in days]}
    return {"data": [{"t": d.isoformat(), "district": "X", "p_min": 900 + did % 7, "p_max": 1900 + cid,
                      "p_modal": 1000 + (d.toordinal() + cid + did) % 500} for d in days]}


def _ingest(tmp_path, name, workers, client):
    paths = copy_project(tmp_path / name)
    s = C.run_ingest(paths, date(2023, 1, 1), date(2024, 12, 31), commodities=["onion", "tomato", "bhindi"],
                     client=client, workers=workers, today=date(2026, 12, 9), rate=0)
    return paths, s


def test_concurrent_fetch_gives_identical_parquet_to_serial(tmp_path):
    p1, s1 = _ingest(tmp_path, "serial", 1, SlowFake(seed=1))
    p8, s8 = _ingest(tmp_path, "parallel", 8, SlowFake(seed=2))
    assert s1["rows"] == s8["rows"] and s1["rows_monthly"] == s8["rows_monthly"]
    assert s1["stats"]["fetched"] == s8["stats"]["fetched"] > 50
    assert s1["stats"]["split"] == s8["stats"]["split"] >= 1           # 500-row split still happens
    assert s1["stats"]["capped_chunks"] and sorted(s1["stats"]["capped_chunks"]) == sorted(s8["stats"]["capped_chunks"])
    for sub in ("parquet/ceda", "parquet_long/ceda_monthly"):
        files = sorted(f.name for f in (p1.data / sub).glob("*.parquet"))
        assert files and files == sorted(f.name for f in (p8.data / sub).glob("*.parquet"))
        for f in files:
            a = pd.read_parquet(p1.data / sub / f)
            b = pd.read_parquet(p8.data / sub / f)
            pd.testing.assert_frame_equal(a, b)                         # same rows, same order
    assert not list((p8.raw / "ceda").rglob("*.tmp"))
    # a second parallel run is fully cached
    c = SlowFake()
    C.run_ingest(p8, date(2023, 1, 1), date(2024, 12, 31), commodities=["onion", "tomato", "bhindi"],
                 client=c, workers=8, today=date(2026, 12, 9), rate=0)
    assert c.calls == []


def test_ctrl_c_leaves_consistent_cache_and_resumes(tmp_path):
    paths = copy_project(tmp_path)
    kw = dict(commodities=["onion", "tomato"], workers=4, today=date(2026, 12, 9), rate=0)
    with pytest.raises(KeyboardInterrupt):
        C.run_ingest(paths, date(2023, 1, 1), date(2024, 12, 31), client=SlowFake(fail_after=15), **kw)
    last = json.loads((paths.raw / "ceda" / "last_ingest.json").read_text())
    assert last["interrupted"] is True and last["stats"]["fetched"] >= 1
    cached = [f for f in (paths.raw / "ceda").rglob("*.json") if f.name != "last_ingest.json"]
    assert cached and all(isinstance(json.loads(f.read_text()), dict) for f in cached)   # no partial files
    assert not list((paths.raw / "ceda").rglob("*.tmp"))
    assert not (paths.parquet / "ceda").exists()                        # Parquet not written half-way
    n_cached = len(cached)
    c = SlowFake()
    s = C.run_ingest(paths, date(2023, 1, 1), date(2024, 12, 31), client=c, **kw)   # resume
    assert s["stats"]["cached"] >= n_cached and len(c.calls) == s["stats"]["fetched"]
    full = SlowFake()
    p2 = copy_project(tmp_path / "fresh")
    s2 = C.run_ingest(p2, date(2023, 1, 1), date(2024, 12, 31), client=full, **kw)
    assert s["rows"] == s2["rows"]
    assert len(c.calls) + n_cached >= len(full.calls)


def test_cli_dry_run_eta_uses_workers_and_rate(tmp_path, monkeypatch):
    from farm.cli import app
    copy_project(tmp_path)
    monkeypatch.setenv("KARUR_FARM_ROOT", str(tmp_path))
    r = CliRunner().invoke(app, ["ingest", "--dry-run", "--no-weather", "-c", "onion", "--start", "2024-01-01",
                                 "--end", "2024-12-31", "--no-monthly", "--workers", "2", "--rate", "1.5"])
    assert r.exit_code == 0, r.output
    assert "2 workers" in r.output and "1.5 req/s" in r.output and "serial run" in r.output
    r = CliRunner().invoke(app, ["ingest", "--dry-run", "--no-weather", "-c", "onion", "--start", "2024-01-01",
                                 "--end", "2024-12-31", "--no-monthly", "--sleep", "0.5"])
    assert r.exit_code == 0 and "deprecated" in r.output and "2 req/s" in r.output
