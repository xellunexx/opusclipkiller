"""U.S. Bureau of Labor Statistics public API v1 (no key; about 25 queries/day). Series are cached in the ledger
for 7 days so a daily run makes at most a few queries. BLS data is public domain; credit BLS
(https://www.bls.gov/opub/copyright-information.htm)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

import requests

from .ledger import Ledger, utc_now

API = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
CACHE_DAYS = 7
# BLS series-id convention (https://www.bls.gov/help/hlpforma.htm): "AP" = Average Price data in US dollars;
# "CU"/"CW" = CPI index levels. Unknown prefixes are refused by the evidence gate (SERIES_UNIT_UNKNOWN): the
# unit of a series cannot be read from its id, and a guessed unit let a rate prove a dollar price.
SERIES_UNITS = {"AP": "currency", "CU": "index", "CW": "index"}


def meta(ledger: Ledger, series_id: str) -> dict:
    """Provenance of the cached series used for a render (for the receipt)."""
    _ensure(ledger)
    with ledger.connect() as con:
        row = con.execute("SELECT raw_sha256, fetched_at FROM bls_series WHERE series_id=?", (series_id,)).fetchone()
    return {"raw_sha256": row["raw_sha256"], "fetched_at": row["fetched_at"]} if row else {}

SCHEMA = """CREATE TABLE IF NOT EXISTS bls_series(
  series_id TEXT PRIMARY KEY, title TEXT, raw_json TEXT NOT NULL, raw_sha256 TEXT NOT NULL, fetched_at TEXT NOT NULL)"""
# append-only copies of every API answer a render used, so `studio recheck` re-proves from the same bytes and never
# refetches (the cache row above is replaced every 7 days)
SNAP_SCHEMA = """CREATE TABLE IF NOT EXISTS bls_snapshots(
  series_id TEXT NOT NULL, raw_sha256 TEXT NOT NULL, raw_json TEXT NOT NULL, fetched_at TEXT NOT NULL,
  PRIMARY KEY(series_id, raw_sha256))"""


def _ensure(ledger: Ledger) -> None:
    with ledger.connect() as con:
        con.execute(SCHEMA)
        con.execute(SNAP_SCHEMA)


def points_from_raw(raw: dict, series_id: str) -> list[tuple[str, float]]:
    """Monthly points [('2019-06', 1.203), ...] oldest first. Missing months ('-') are dropped."""
    series = raw["Results"]["series"]
    if not series or not series[0].get("data"):
        raise LookupError(f"BLS returned no data for {series_id}")
    pts = []
    for d in series[0]["data"]:
        if not d["period"].startswith("M") or d["period"] == "M13":
            continue
        try:
            pts.append((f"{d['year']}-{d['period'][1:]}", float(d["value"])))
        except ValueError:
            continue  # '-' = not published that month
    return sorted(pts)


def fetch_snapshot(ledger: Ledger, series_id: str) -> tuple[list[tuple[str, float]], str]:
    """(points, raw_sha256) of today's cached series, with an append-only snapshot of those exact bytes."""
    fetch(ledger, series_id)
    with ledger.connect(immediate=True) as con:
        row = con.execute("SELECT raw_json, raw_sha256, fetched_at FROM bls_series WHERE series_id=?",
                          (series_id,)).fetchone()
        con.execute("INSERT OR IGNORE INTO bls_snapshots(series_id, raw_sha256, raw_json, fetched_at) VALUES(?,?,?,?)",
                    (series_id, row["raw_sha256"], row["raw_json"], row["fetched_at"]))
    return points_from_raw(json.loads(row["raw_json"]), series_id), row["raw_sha256"]


def snapshot_points(ledger: Ledger, series_id: str, raw_sha256: str) -> list[tuple[str, float]] | None:
    _ensure(ledger)
    with ledger.connect() as con:
        row = con.execute("SELECT raw_json FROM bls_snapshots WHERE series_id=? AND raw_sha256=?",
                          (series_id, raw_sha256)).fetchone()
    return points_from_raw(json.loads(row["raw_json"]), series_id) if row else None


def fetch(ledger: Ledger, series_id: str, *, start_year: int | None = None) -> list[tuple[str, float]]:
    """Monthly points [('2019-06', 1.203), ...] oldest first. Missing months ('-') are dropped."""
    _ensure(ledger)
    with ledger.connect() as con:
        row = con.execute("SELECT raw_json, fetched_at FROM bls_series WHERE series_id=?", (series_id,)).fetchone()
    fresh = row and datetime.fromisoformat(row["fetched_at"]) > datetime.now(timezone.utc) - timedelta(days=CACHE_DAYS)
    if fresh:
        raw = json.loads(row["raw_json"])
    else:
        end = datetime.now(timezone.utc).year
        start = start_year or end - 9
        r = requests.post(API, json={"seriesid": [series_id], "startyear": str(start), "endyear": str(end)},
                          timeout=60)
        r.raise_for_status()
        raw = r.json()
        if raw.get("status") != "REQUEST_SUCCEEDED":
            raise RuntimeError(f"BLS: {raw.get('status')} {raw.get('message')}")
        text = json.dumps(raw, sort_keys=True)
        with ledger.connect() as con:
            con.execute("INSERT OR REPLACE INTO bls_series(series_id, title, raw_json, raw_sha256, fetched_at) "
                        "VALUES(?,?,?,?,?)", (series_id, None, text, hashlib.sha256(text.encode()).hexdigest(),
                                              utc_now()))
    return points_from_raw(raw, series_id)


def value_at(points: list[tuple[str, float]], ym: str) -> float:
    for k, v in points:
        if k == ym:
            return v
    raise LookupError(f"no BLS value for {ym}")


def month_label(ym: str) -> str:
    return datetime.strptime(ym, "%Y-%m").strftime("%b %Y")
