"""SQLite ledger: rights evidence, renders, uploads, channel pins and halts."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import DATA

_ASSET_KEY = re.compile(r'"asset_key":\s*"([^"]+)"')

DEFAULT_DB = DATA / "ledger.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets(
  asset_key TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  source_id TEXT NOT NULL,
  media_type TEXT NOT NULL,
  title TEXT,
  record_json TEXT NOT NULL,
  record_sha256 TEXT NOT NULL,
  verdict TEXT NOT NULL CHECK (verdict IN ('CLEARED','REFUSED')),
  reason TEXT,
  asset_url TEXT,
  local_path TEXT,
  file_sha256 TEXT,
  checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS renders(
  render_id TEXT PRIMARY KEY,
  channel TEXT NOT NULL,
  topic_key TEXT NOT NULL,
  script_sha256 TEXT NOT NULL,
  video_path TEXT NOT NULL,
  video_sha256 TEXT NOT NULL,
  receipt_json TEXT NOT NULL,
  qc_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('QC_PASSED','QC_FAILED')),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS uploads(
  upload_id TEXT PRIMARY KEY,
  render_id TEXT NOT NULL UNIQUE REFERENCES renders(render_id),
  channel TEXT NOT NULL,
  status TEXT NOT NULL,
  video_id TEXT UNIQUE,
  remote_channel_id TEXT,
  claim_owner TEXT NOT NULL,
  claimed_at TEXT NOT NULL,
  uploaded_at TEXT,
  published_at TEXT,
  last_check_json TEXT
);
CREATE TABLE IF NOT EXISTS pins(
  channel TEXT PRIMARY KEY,
  channel_id TEXT NOT NULL UNIQUE,
  channel_title TEXT,
  evidence_json TEXT NOT NULL,
  pinned_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS halts(
  channel TEXT PRIMARY KEY,
  reason TEXT NOT NULL,
  detail_json TEXT,
  halted_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS api_calls(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel TEXT NOT NULL,
  endpoint TEXT NOT NULL,
  units INTEGER NOT NULL,
  called_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS video_telemetry_snapshots(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel TEXT NOT NULL,
  video_id TEXT NOT NULL,
  pulled_at TEXT NOT NULL,
  privacy_status TEXT,
  views_data INTEGER,
  views_analytics INTEGER,
  engaged_views INTEGER,
  stayed_rate_pct REAL,
  avd_sec REAL,
  avp_pct REAL,
  likes INTEGER,
  comments INTEGER,
  shares INTEGER,
  subs_gained INTEGER,
  subs_lost INTEGER,
  shorts_feed_views INTEGER,
  traffic_json TEXT
);
CREATE TABLE IF NOT EXISTS video_retention_drops(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id TEXT NOT NULL,
  pulled_at TEXT NOT NULL,
  from_ratio REAL NOT NULL,
  to_ratio REAL NOT NULL,
  t_start_sec REAL NOT NULL,
  t_end_sec REAL NOT NULL,
  delta REAL NOT NULL,
  words_at_drop TEXT,
  shot_index INTEGER,
  asset_key TEXT
);
CREATE TABLE IF NOT EXISTS experiments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel TEXT NOT NULL,
  video_id TEXT UNIQUE,
  render_id TEXT,
  length_arm TEXT,
  hook_archetype TEXT,
  publish_hour_utc INTEGER,
  score_72h REAL,
  meta_json TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS frame_verdicts(
  asset_key TEXT NOT NULL,
  t_bucket REAL NOT NULL,
  prompt_hash TEXT NOT NULL,
  verdict_json TEXT NOT NULL,
  checked_at TEXT NOT NULL,
  PRIMARY KEY(asset_key, t_bucket, prompt_hash)
);
CREATE TABLE IF NOT EXISTS scout_runs(
  run_id TEXT PRIMARY KEY,
  channel TEXT NOT NULL,
  channels_scanned INTEGER NOT NULL,
  videos_scanned INTEGER NOT NULL,
  quota_units INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scout_videos(
  video_id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  channel TEXT NOT NULL,
  source_handle TEXT NOT NULL,
  source_channel_id TEXT NOT NULL,
  source_channel_title TEXT,
  title TEXT NOT NULL,
  published_at TEXT,
  duration_sec INTEGER,
  views INTEGER NOT NULL,
  likes INTEGER NOT NULL,
  comments INTEGER NOT NULL,
  median_views REAL,
  outlier_ratio REAL,
  mad_z REAL,
  velocity_vph REAL,
  engagement_rate REAL,
  format_fit REAL,
  archetype TEXT,
  scout_score REAL NOT NULL,
  already_covered INTEGER NOT NULL DEFAULT 0,
  tags_json TEXT,
  pulled_at TEXT NOT NULL,
  PRIMARY KEY(video_id, run_id)
);
CREATE TABLE IF NOT EXISTS shot_hashes(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel TEXT NOT NULL,
  render_id TEXT NOT NULL,
  asset_key TEXT NOT NULL,
  dhash INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS channel_archive(
  channel TEXT NOT NULL,
  video_id TEXT NOT NULL,
  title TEXT NOT NULL,
  description TEXT,
  privacy_status TEXT,
  published_at TEXT,
  topic_key TEXT,
  narration_text TEXT,
  quotes_json TEXT,
  source_urls_json TEXT,
  synced_at TEXT NOT NULL,
  PRIMARY KEY(channel, video_id)
);
CREATE INDEX IF NOT EXISTS idx_vts_ch_vid ON video_telemetry_snapshots(channel, video_id, id);
CREATE INDEX IF NOT EXISTS idx_vrd_vid_pulled ON video_retention_drops(video_id, pulled_at);
CREATE INDEX IF NOT EXISTS idx_uploads_ch_status ON uploads(channel, status, claimed_at);
CREATE INDEX IF NOT EXISTS idx_scout_ch_run ON scout_videos(channel, run_id, scout_score DESC);
CREATE INDEX IF NOT EXISTS idx_shot_hashes_ch ON shot_hashes(channel, created_at DESC);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Ledger:
    def __init__(self, path: Path = DEFAULT_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # executescript commits on its own, so it runs on a plain connection, outside connect()'s transaction
        con = sqlite3.connect(self.path, timeout=30)
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            con.execute("PRAGMA busy_timeout=30000")
            con.executescript(SCHEMA)
        finally:
            con.close()

    @contextmanager
    def connect(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=30000")
        try:
            con.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            yield con
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    # ---- assets -------------------------------------------------------------------------------
    def record_asset(self, row: dict[str, Any]) -> None:
        cols = ["asset_key", "source", "source_id", "media_type", "title", "record_json", "record_sha256",
                "verdict", "reason", "asset_url", "local_path", "file_sha256", "checked_at"]
        with self.connect(immediate=True) as con:
            con.execute(
                f"INSERT OR REPLACE INTO assets({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                [row.get(c) for c in cols],
            )

    def record_shot_hash(self, channel: str, render_id: str, asset_key: str, dhash: int) -> None:
        # Store unsigned 64-bit dhash as signed int64 for SQLite INTEGER compatibility.
        signed = dhash - (1 << 64) if dhash >= (1 << 63) else dhash
        with self.connect(immediate=True) as con:
            con.execute(
                "INSERT INTO shot_hashes(channel, render_id, asset_key, dhash, created_at) VALUES(?,?,?,?,?)",
                (channel, render_id, asset_key, int(signed), utc_now()),
            )

    def recent_shot_hashes(self, channel: str, *, limit: int = 500) -> list[int]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT sh.dhash FROM shot_hashes sh "
                "LEFT JOIN renders r ON r.render_id = sh.render_id "
                "WHERE sh.channel=? AND (r.render_id IS NULL OR r.status='QC_PASSED') "
                "ORDER BY sh.created_at DESC, sh.id DESC LIMIT ?",
                (channel, int(limit)),
            )
            return [int(r["dhash"]) & ((1 << 64) - 1) for r in rows]

    # ---- renders ------------------------------------------------------------------------------
    def record_render(self, row: dict[str, Any]) -> None:
        cols = ["render_id", "channel", "topic_key", "script_sha256", "video_path", "video_sha256",
                "receipt_json", "qc_json", "status", "created_at"]
        with self.connect(immediate=True) as con:
            con.execute(f"INSERT INTO renders({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                        [row[c] if not isinstance(row[c], (dict, list)) else json.dumps(row[c]) for c in cols])

    def update_render_receipt(self, render_id: str, receipt: dict[str, Any]) -> None:
        """Only `studio recheck` uses this, to attach evidence; video bytes and script sha never change."""
        with self.connect(immediate=True) as con:
            n = con.execute("UPDATE renders SET receipt_json=? WHERE render_id=?",
                            (json.dumps(receipt), render_id)).rowcount
        if n != 1:
            raise LookupError(f"no render {render_id!r}")

    def get_render(self, render_id: str) -> sqlite3.Row | None:
        with self.connect() as con:
            return con.execute("SELECT * FROM renders WHERE render_id=?", (render_id,)).fetchone()

    def topic_published_or_pending(self, channel: str, topic_key: str) -> bool:
        """True when this topic already has an upload on the channel that did not fail before upload."""
        with self.connect() as con:
            row = con.execute(
                """SELECT 1 FROM uploads u JOIN renders r ON r.render_id=u.render_id
                   WHERE u.channel=? AND r.topic_key=? AND u.status NOT IN ('RELEASED_BEFORE_UPLOAD', 'DELETED_BY_OPERATOR')""",
                (channel, topic_key),
            ).fetchone()
            if row is not None:
                return True
            arch = con.execute(
                "SELECT 1 FROM channel_archive WHERE channel=? AND topic_key=?",
                (channel, topic_key),
            ).fetchone()
            return arch is not None

    def upsert_channel_archive_items(self, channel: str, items: list[dict[str, Any]]) -> int:
        if not items:
            return 0
        now = utc_now()
        with self.connect(immediate=True) as con:
            for it in items:
                quotes = it.get("quotes")
                urls = it.get("source_urls")
                con.execute(
                    """INSERT INTO channel_archive(
                         channel, video_id, title, description, privacy_status, published_at,
                         topic_key, narration_text, quotes_json, source_urls_json, synced_at
                       ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(channel, video_id) DO UPDATE SET
                         title=COALESCE(NULLIF(excluded.title,''), channel_archive.title),
                         description=COALESCE(NULLIF(excluded.description,''), channel_archive.description),
                         privacy_status=COALESCE(excluded.privacy_status, channel_archive.privacy_status),
                         published_at=COALESCE(excluded.published_at, channel_archive.published_at),
                         topic_key=COALESCE(NULLIF(excluded.topic_key,''), channel_archive.topic_key),
                         narration_text=COALESCE(NULLIF(excluded.narration_text,''), channel_archive.narration_text),
                         quotes_json=COALESCE(NULLIF(excluded.quotes_json,'[]'), channel_archive.quotes_json),
                         source_urls_json=COALESCE(NULLIF(excluded.source_urls_json,'[]'), channel_archive.source_urls_json),
                         synced_at=excluded.synced_at""",
                    (
                        channel,
                        str(it["video_id"]),
                        str(it.get("title") or ""),
                        str(it.get("description") or ""),
                        it.get("privacy_status"),
                        it.get("published_at"),
                        it.get("topic_key"),
                        str(it.get("narration_text") or ""),
                        json.dumps(quotes if isinstance(quotes, list) else []),
                        json.dumps(urls if isinstance(urls, list) else []),
                        now,
                    ),
                )
        return len(items)

    def list_channel_archive(self, channel: str) -> list[dict[str, Any]]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM channel_archive WHERE channel=? ORDER BY COALESCE(published_at, synced_at) DESC",
                (channel,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["quotes"] = json.loads(d.get("quotes_json") or "[]")
            d["source_urls"] = json.loads(d.get("source_urls_json") or "[]")
            out.append(d)
        return out

    # ---- pins and halts -----------------------------------------------------------------------
    def get_pin(self, channel: str) -> sqlite3.Row | None:
        with self.connect() as con:
            return con.execute("SELECT * FROM pins WHERE channel=?", (channel,)).fetchone()

    def all_pins(self) -> list[sqlite3.Row]:
        with self.connect() as con:
            return list(con.execute("SELECT * FROM pins"))

    def set_pin(self, channel: str, channel_id: str, title: str, evidence: dict[str, Any]) -> None:
        with self.connect(immediate=True) as con:
            con.execute("INSERT INTO pins(channel, channel_id, channel_title, evidence_json, pinned_at) VALUES(?,?,?,?,?)",
                        (channel, channel_id, title, json.dumps(evidence), utc_now()))

    def update_pin_evidence(self, channel: str, evidence: dict[str, Any]) -> None:
        """Only the evidence changes (e.g. OAuth client rotation); the pinned channel id never does."""
        with self.connect(immediate=True) as con:
            n = con.execute("UPDATE pins SET evidence_json=? WHERE channel=?", (json.dumps(evidence), channel)).rowcount
        if n != 1:
            raise LookupError(f"no pin for {channel!r}")

    def get_halt(self, channel: str) -> sqlite3.Row | None:
        with self.connect() as con:
            return con.execute("SELECT * FROM halts WHERE channel=?", (channel,)).fetchone()

    def halt(self, channel: str, reason: str, detail: dict[str, Any] | None = None) -> None:
        with self.connect(immediate=True) as con:
            con.execute("INSERT OR IGNORE INTO halts(channel, reason, detail_json, halted_at) VALUES(?,?,?,?)",
                        (channel, reason, json.dumps(detail or {}), utc_now()))

    def resume(self, channel: str) -> bool:
        with self.connect(immediate=True) as con:
            return con.execute("DELETE FROM halts WHERE channel=?", (channel,)).rowcount == 1

    def log_api(self, channel: str, endpoint: str, units: int) -> None:
        with self.connect(immediate=True) as con:
            con.execute("INSERT INTO api_calls(channel, endpoint, units, called_at) VALUES(?,?,?,?)",
                        (channel, endpoint, units, utc_now()))

    # ---- telemetry & experiments (Slice 1 additive) -------------------------------------------
    def record_telemetry_snapshot(self, row: dict[str, Any]) -> int:
        cols = [
            "channel", "video_id", "pulled_at", "privacy_status",
            "views_data", "views_analytics", "engaged_views", "stayed_rate_pct",
            "avd_sec", "avp_pct", "likes", "comments", "shares",
            "subs_gained", "subs_lost", "shorts_feed_views", "traffic_json",
        ]
        vals = []
        for c in cols:
            v = row.get(c)
            if c == "traffic_json" and isinstance(v, (dict, list)):
                v = json.dumps(v)
            vals.append(v)
        with self.connect(immediate=True) as con:
            cur = con.execute(
                f"INSERT INTO video_telemetry_snapshots({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                vals,
            )
            return int(cur.lastrowid or 0)

    def latest_telemetry_snapshots(self, channel: str) -> list[sqlite3.Row]:
        with self.connect() as con:
            return list(con.execute(
                """SELECT s.* FROM video_telemetry_snapshots s
                   JOIN (
                     SELECT video_id, MAX(id) AS max_id
                     FROM video_telemetry_snapshots
                     WHERE channel=?
                     GROUP BY video_id
                   ) latest ON latest.max_id = s.id
                   ORDER BY COALESCE(s.views_data, 0) DESC, s.id DESC""",
                (channel,),
            ))

    def record_retention_drops(self, video_id: str, pulled_at: str, drops: list[dict[str, Any]]) -> int:
        if not drops:
            return 0
        cols = [
            "video_id", "pulled_at", "from_ratio", "to_ratio",
            "t_start_sec", "t_end_sec", "delta", "words_at_drop",
            "shot_index", "asset_key",
        ]
        with self.connect(immediate=True) as con:
            for d in drops:
                con.execute(
                    f"INSERT INTO video_retention_drops({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                    [
                        video_id,
                        pulled_at,
                        float(d["from_ratio"]),
                        float(d["to_ratio"]),
                        float(d["t_start_sec"]),
                        float(d["t_end_sec"]),
                        float(d["delta"]),
                        d.get("words_at_drop"),
                        d.get("shot_index"),
                        d.get("asset_key"),
                    ],
                )
        return len(drops)

    def retention_drops_for(self, video_id: str) -> list[sqlite3.Row]:
        with self.connect() as con:
            return list(con.execute(
                """SELECT * FROM video_retention_drops
                   WHERE video_id=? AND pulled_at=(SELECT MAX(pulled_at) FROM video_retention_drops WHERE video_id=?)
                   ORDER BY delta ASC, id ASC""",
                (video_id, video_id),
            ))

    def record_experiment(self, row: dict[str, Any]) -> None:
        now = utc_now()
        meta = row.get("meta_json")
        if isinstance(meta, (dict, list)):
            meta = json.dumps(meta)
        with self.connect(immediate=True) as con:
            con.execute(
                """INSERT INTO experiments(channel, video_id, render_id, length_arm, hook_archetype,
                   publish_hour_utc, score_72h, meta_json, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(video_id) DO UPDATE SET
                     render_id=COALESCE(excluded.render_id, experiments.render_id),
                     length_arm=COALESCE(excluded.length_arm, experiments.length_arm),
                     hook_archetype=COALESCE(excluded.hook_archetype, experiments.hook_archetype),
                     publish_hour_utc=COALESCE(excluded.publish_hour_utc, experiments.publish_hour_utc),
                     score_72h=COALESCE(excluded.score_72h, experiments.score_72h),
                     meta_json=COALESCE(excluded.meta_json, experiments.meta_json),
                     updated_at=excluded.updated_at""",
                (
                    row["channel"],
                    row.get("video_id"),
                    row.get("render_id"),
                    row.get("length_arm"),
                    row.get("hook_archetype"),
                    row.get("publish_hour_utc"),
                    row.get("score_72h"),
                    meta,
                    row.get("created_at") or now,
                    now,
                ),
            )

    def merge_experiment_meta(self, video_id: str, patch: dict[str, Any]) -> None:
        """Add keys to one experiment row's meta_json, keeping the others (no row: nothing happens)."""
        with self.connect(immediate=True) as con:
            row = con.execute("SELECT meta_json FROM experiments WHERE video_id=?", (video_id,)).fetchone()
            if row is None:
                return
            try:
                meta = json.loads(row["meta_json"] or "{}")
            except ValueError:
                meta = {}
            meta = {**(meta if isinstance(meta, dict) else {}), **patch}
            con.execute("UPDATE experiments SET meta_json=?, updated_at=? WHERE video_id=?",
                        (json.dumps(meta), utc_now(), video_id))

    def list_experiments(self, channel: str) -> list[sqlite3.Row]:
        with self.connect() as con:
            return list(con.execute(
                "SELECT * FROM experiments WHERE channel=? ORDER BY created_at DESC",
                (channel,),
            ))

    def settled_experiments(self, channel: str) -> list[dict[str, Any]]:
        """Join experiments with each video's latest telemetry snapshot (newest experiment first)."""
        with self.connect() as con:
            rows = con.execute(
                """SELECT e.id AS exp_id, e.channel, e.video_id, e.render_id, e.length_arm,
                          e.hook_archetype, e.publish_hour_utc, e.score_72h, e.meta_json,
                          e.created_at, e.updated_at,
                          s.views_data, s.views_analytics, s.engaged_views, s.stayed_rate_pct,
                          s.avd_sec, s.avp_pct, s.likes, s.comments, s.shares, s.subs_gained
                   FROM experiments e
                   LEFT JOIN (
                     SELECT t.* FROM video_telemetry_snapshots t
                     JOIN (
                       SELECT video_id, MAX(id) AS max_id
                       FROM video_telemetry_snapshots
                       WHERE channel=?
                       GROUP BY video_id
                     ) latest ON latest.max_id = t.id
                   ) s ON s.video_id = e.video_id
                   WHERE e.channel=?
                   ORDER BY e.created_at DESC, e.id DESC""",
                (channel, channel),
            )
            return [dict(r) for r in rows]

    def settled_video_candidates(self, channel: str, *, min_views: int = 1) -> list[dict[str, Any]]:
        """Latest settled telemetry snapshots (views_analytics >= min_views) joined with upload/render metadata."""
        with self.connect() as con:
            rows = con.execute(
                """SELECT s.*, u.render_id, r.topic_key, r.video_path, r.receipt_json
                   FROM video_telemetry_snapshots s
                   JOIN (
                     SELECT video_id, MAX(id) AS max_id
                     FROM video_telemetry_snapshots
                     WHERE channel=?
                     GROUP BY video_id
                   ) latest ON latest.max_id = s.id
                   LEFT JOIN uploads u ON u.video_id = s.video_id
                   LEFT JOIN renders r ON r.render_id = u.render_id
                   WHERE s.views_analytics IS NOT NULL AND s.views_analytics >= ?
                   ORDER BY s.views_analytics DESC, s.id DESC""",
                (channel, int(min_views)),
            )
            return [dict(r) for r in rows]

    # ---- frame_verdicts cache (Slice 3) -------------------------------------------------------
    def get_frame_verdict(self, asset_key: str, t_bucket: float, prompt_hash: str) -> dict[str, Any] | None:
        with self.connect() as con:
            row = con.execute(
                "SELECT verdict_json FROM frame_verdicts WHERE asset_key=? AND t_bucket=? AND prompt_hash=?",
                (asset_key, round(float(t_bucket), 1), prompt_hash),
            ).fetchone()
        return json.loads(row["verdict_json"]) if row else None

    def put_frame_verdict(self, asset_key: str, t_bucket: float, prompt_hash: str,
                          verdict: dict[str, Any]) -> None:
        with self.connect(immediate=True) as con:
            con.execute(
                """INSERT INTO frame_verdicts(asset_key, t_bucket, prompt_hash, verdict_json, checked_at)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(asset_key, t_bucket, prompt_hash) DO UPDATE SET
                     verdict_json=excluded.verdict_json,
                     checked_at=excluded.checked_at""",
                (
                    asset_key,
                    round(float(t_bucket), 1),
                    prompt_hash,
                    json.dumps(verdict, ensure_ascii=False),
                    utc_now(),
                ),
            )

    # ---- topic & format scout (Viral v3) ------------------------------------------------------
    def previous_scout_snapshots(self, channel: str) -> dict[str, dict[str, Any]]:
        """Most recent previously-scouted row per competitor video_id for delta-velocity computation."""
        with self.connect() as con:
            rows = con.execute(
                """SELECT sv.* FROM scout_videos sv
                   JOIN (
                     SELECT video_id, MAX(pulled_at) AS max_pulled
                     FROM scout_videos
                     WHERE channel=?
                     GROUP BY video_id
                   ) latest ON latest.video_id = sv.video_id AND latest.max_pulled = sv.pulled_at
                   WHERE sv.channel=?""",
                (channel, channel),
            )
            return {r["video_id"]: dict(r) for r in rows}

    def record_scout_run(
        self,
        *,
        run_id: str,
        channel: str,
        channels_scanned: int,
        videos_scanned: int,
        quota_units: int,
        rows: list[dict[str, Any]],
        created_at: str | None = None,
    ) -> None:
        now = created_at or utc_now()
        with self.connect(immediate=True) as con:
            con.execute(
                """INSERT INTO scout_runs(run_id, channel, channels_scanned, videos_scanned, quota_units, created_at)
                   VALUES(?,?,?,?,?,?)""",
                (run_id, channel, channels_scanned, videos_scanned, quota_units, now),
            )
            for row in rows:
                con.execute(
                    """INSERT OR REPLACE INTO scout_videos(
                         video_id, run_id, channel, source_handle, source_channel_id, source_channel_title,
                         title, published_at, duration_sec, views, likes, comments, median_views,
                         outlier_ratio, mad_z, velocity_vph, engagement_rate, format_fit, archetype,
                         scout_score, already_covered, tags_json, pulled_at
                       ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        row["video_id"],
                        run_id,
                        channel,
                        row.get("source_handle") or "",
                        row.get("source_channel_id") or "",
                        row.get("source_channel_title") or "",
                        row.get("title") or "",
                        row.get("published_at"),
                        row.get("duration_sec"),
                        int(row.get("views") or 0),
                        int(row.get("likes") or 0),
                        int(row.get("comments") or 0),
                        float(row.get("median_views") or 0.0),
                        float(row.get("outlier_ratio") or 0.0),
                        float(row.get("mad_z") or 0.0),
                        float(row.get("velocity_vph") or 0.0),
                        float(row.get("engagement_rate") or 0.0),
                        float(row.get("format_fit") or 0.0),
                        row.get("archetype") or "",
                        float(row.get("scout_score") or 0.0),
                        1 if row.get("already_covered") else 0,
                        json.dumps(row.get("tags") or [], ensure_ascii=False),
                        row.get("pulled_at") or now,
                    ),
                )

    def latest_scout_videos(self, channel: str, *, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as con:
            run = con.execute(
                "SELECT run_id, created_at FROM scout_runs WHERE channel=? ORDER BY created_at DESC LIMIT 1",
                (channel,),
            ).fetchone()
            if run is None:
                return []
            rows = con.execute(
                """SELECT * FROM scout_videos
                   WHERE channel=? AND run_id=?
                   ORDER BY scout_score DESC, outlier_ratio DESC
                   LIMIT ?""",
                (channel, run["run_id"], limit),
            )
            return [dict(r) for r in rows]

    def shown_assets(self, channel: str, *, except_topic: str = "") -> set[str]:
        """Footage asset keys in the QC-passed renders of every other topic on this channel: pictures the channel has
        already shown (or has ready to show). Read from the receipts, so hand uploads of these renders count too."""
        with self.connect() as con:
            rows = con.execute("SELECT receipt_json FROM renders WHERE channel=? AND status='QC_PASSED' AND topic_key<>?",
                               (channel, except_topic))
            return {k for r in rows for k in _ASSET_KEY.findall(r["receipt_json"] or "")}

    def known_topic_keys(self, channel: str) -> set[str]:
        with self.connect() as con:
            return {
                r["topic_key"]
                for r in con.execute("SELECT DISTINCT topic_key FROM renders WHERE channel=?", (channel,))
            }
