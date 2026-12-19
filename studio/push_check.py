"""Push check (operator, 2026-12-19): does YouTube push the videos where >=70% stayed to watch?

YouTube Studio's "Stayed to watch" is not in the API, so the operator types it per video (best before any push, at
~5-8 h: a push changes the audience the % is measured on). Where none is typed, the API proxy stands in, labelled:
engaged views / views, which runs lower than Studio's number, arrives ~2 days late and covers the whole life.

A video is pushed when its views reach FACTOR x the channel's usual ceiling: the 75th percentile of the views of its
settled public videos (>= MIN_AGE_H old). Younger videos are pending; private ones are not in the feed."""

from __future__ import annotations

import statistics
from datetime import datetime, timezone
from typing import Any

from .ask_studio import _known_video
from .ledger import Ledger

SCHEMA = """CREATE TABLE IF NOT EXISTS studio_stayed(
  channel TEXT NOT NULL,
  video_id TEXT NOT NULL,
  stayed_pct REAL NOT NULL,
  hours_after_publish REAL,
  entered_at TEXT NOT NULL,
  PRIMARY KEY(channel, video_id)
)"""
THRESHOLD, FACTOR, MIN_AGE_H, MIN_SETTLED = 70.0, 1.5, 24.0, 3


class Refused(RuntimeError):
    pass


def _ts(s: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None
    except ValueError:
        return None


def _published(con, channel: str) -> dict[str, datetime | None]:
    return {r["video_id"]: _ts(r["published_at"])
            for r in con.execute("SELECT video_id, published_at FROM channel_archive WHERE channel=?", (channel,))}


def ensure(ledger: Ledger) -> None:
    with ledger.connect() as con:
        con.execute(SCHEMA)


def enter(ledger: Ledger, channel: str, video_id: str, pct: Any, *, now: datetime | None = None) -> dict[str, Any]:
    """Store the Studio "Stayed to watch" % the operator read for a video; a later entry replaces it."""
    try:
        pct = float(pct)
    except (TypeError, ValueError):
        raise Refused("PCT: a number from 0 to 100") from None
    if not 0 <= pct <= 100:
        raise Refused("PCT: a number from 0 to 100")
    ensure(ledger)
    now = now or datetime.now(timezone.utc)
    with ledger.connect() as con:
        if not _known_video(con, channel, video_id):
            raise Refused(f"UNKNOWN_VIDEO: {video_id} is not a video of {channel!r} in the ledger")
        pub = _published(con, channel).get(video_id)
        hours = round((now - pub).total_seconds() / 3600, 1) if pub else None
        con.execute("INSERT INTO studio_stayed VALUES (?,?,?,?,?) ON CONFLICT(channel, video_id) DO UPDATE SET "
                    "stayed_pct=excluded.stayed_pct, hours_after_publish=excluded.hours_after_publish, "
                    "entered_at=excluded.entered_at", (channel, video_id, pct, hours, now.isoformat()))
    return {"video_id": video_id, "stayed_pct": pct, "hours_after_publish": hours}


def entries(ledger: Ledger, channel: str) -> dict[str, dict[str, Any]]:
    ensure(ledger)
    with ledger.connect() as con:
        return {r["video_id"]: dict(r) for r in con.execute("SELECT * FROM studio_stayed WHERE channel=?", (channel,))}


def check(ledger: Ledger, channel: str, *, threshold: float = THRESHOLD, factor: float = FACTOR,
          min_age_h: float = MIN_AGE_H, now: datetime | None = None) -> dict[str, Any]:
    """Every public video with its stayed % (Studio's if typed, else the API proxy), views and pushed yes/no, and
    the push rate at or above vs below the threshold, counted apart for each source (the two scales differ)."""
    now = now or datetime.now(timezone.utc)
    typed = entries(ledger, channel)
    with ledger.connect() as con:
        pub = _published(con, channel)
    rows = []
    for s in ledger.latest_telemetry_snapshots(channel):
        if s["privacy_status"] != "public":
            continue
        p = pub.get(s["video_id"])
        if p is None:  # every pull refreshes the archive, so no publish time = deleted before that refresh
            continue
        age = (now - p).total_seconds() / 3600 if p else None
        t = typed.get(s["video_id"])
        rows.append({"video_id": s["video_id"], "views": s["views_data"] or 0,
                     "age_hours": round(age, 1) if age is not None else None,
                     "status": "settled" if age is not None and age >= min_age_h else "pending",
                     "stayed_pct": t["stayed_pct"] if t else s["stayed_rate_pct"],
                     "stayed_source": "studio" if t else ("api_proxy" if s["stayed_rate_pct"] is not None else None),
                     "studio_entered_at_hours": t["hours_after_publish"] if t else None})
    settled = sorted(r["views"] for r in rows if r["status"] == "settled")
    ceiling = (round(statistics.quantiles(settled, n=4, method="inclusive")[2])
               if len(settled) >= MIN_SETTLED else None)
    bar = round(ceiling * factor) if ceiling is not None else None
    buckets = {src: {k: {"videos": 0, "pushed": 0} for k in ("at_or_above", "below")} for src in ("studio", "api_proxy")}
    for r in rows:
        r["pushed"] = (r["views"] >= bar) if bar is not None and r["status"] == "settled" else None
        if r["pushed"] is None or r["stayed_pct"] is None:
            continue
        b = buckets[r["stayed_source"]]["at_or_above" if r["stayed_pct"] >= threshold else "below"]
        b["videos"] += 1
        b["pushed"] += int(r["pushed"])
    rows.sort(key=lambda r: (r["age_hours"] is None, r["age_hours"] or 0))  # youngest first
    return {"channel": channel, "threshold": threshold, "factor": factor, "min_age_hours": min_age_h,
            "ceiling_views": ceiling, "pushed_from_views": bar, "settled_videos": len(settled),
            "videos": rows, "buckets": buckets}
