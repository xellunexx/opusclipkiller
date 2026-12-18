"""Ask Studio (operator, 2026-12-18): the operator pastes what YouTube Studio's assistant said about a video and decides,
note by note: fix the live title / description (videos.update, behind verify()), send it to the writers (every new
contest brief carries it until the operator closes it), or reject it. Nothing reaches YouTube without that click.

A fix keeps every other snippet field as YouTube has it (videos.update replaces the whole snippet: a field left out
is wiped), and a number in the new text must already be in the live text or the video's proven script."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import classroom, values
from .ledger import Ledger

SCHEMA = """CREATE TABLE IF NOT EXISTS ask_studio_notes(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel TEXT NOT NULL,
  video_id TEXT NOT NULL,
  note TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','writers','fixed','rejected','closed')),
  created_at TEXT NOT NULL,
  decided_at TEXT,
  result_json TEXT
)"""
ACTIONS = {"writers": "writers", "reject": "rejected", "close": "closed", "reopen": "open"}
NOTE_MAX, TITLE_MAX, DESC_MAX = 4000, 100, 5000
FIX_UNITS = 1 + 1 + 50  # channels.list (verify) + videos.list (the live snippet) + videos.update


class Refused(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure(ledger: Ledger) -> None:
    with ledger.connect() as con:
        con.execute(SCHEMA)


def _known_video(con, channel: str, video_id: str) -> bool:
    return any(con.execute(q, (channel, video_id)).fetchone() for q in (
        "SELECT 1 FROM channel_archive WHERE channel=? AND video_id=?",
        "SELECT 1 FROM uploads WHERE channel=? AND video_id=?",
        "SELECT 1 FROM video_telemetry_snapshots WHERE channel=? AND video_id=?"))


def add(ledger: Ledger, channel: str, video_id: str, note: str) -> int:
    note = (note or "").strip()
    if not note or len(note) > NOTE_MAX:
        raise Refused(f"NOTE_LENGTH: a note is 1-{NOTE_MAX} characters")
    ensure(ledger)
    with ledger.connect() as con:
        if not _known_video(con, channel, video_id):
            raise Refused(f"UNKNOWN_VIDEO: {video_id} is not a video of {channel!r} in the ledger")
        return con.execute("INSERT INTO ask_studio_notes(channel, video_id, note, created_at) VALUES (?,?,?,?)",
                           (channel, video_id, note, _now())).lastrowid


def get(ledger: Ledger, channel: str, nid: int) -> dict[str, Any]:
    ensure(ledger)
    with ledger.connect() as con:
        r = con.execute("SELECT * FROM ask_studio_notes WHERE id=? AND channel=?", (nid, channel)).fetchone()
    if r is None:
        raise Refused(f"NO_NOTE: {nid}")
    return {**dict(r), "result": json.loads(r["result_json"]) if r["result_json"] else None}


def notes(ledger: Ledger, channel: str) -> list[dict[str, Any]]:
    ensure(ledger)
    with ledger.connect() as con:
        rows = con.execute("SELECT * FROM ask_studio_notes WHERE channel=? ORDER BY id DESC", (channel,)).fetchall()
    return [{**dict(r), "result": json.loads(r["result_json"]) if r["result_json"] else None} for r in rows]


def decide(ledger: Ledger, channel: str, nid: int, action: str) -> dict[str, Any]:
    if action not in ACTIONS:
        raise Refused(f"ACTION: one of {sorted(ACTIONS)}")
    n = get(ledger, channel, nid)
    if n["status"] == "fixed":
        raise Refused("FIXED: this note already changed the video on YouTube")
    with ledger.connect() as con:
        con.execute("UPDATE ask_studio_notes SET status=?, decided_at=? WHERE id=?", (ACTIONS[action], _now(), nid))
    return get(ledger, channel, nid)


def live_text(ledger: Ledger, channel: str, video_id: str) -> dict[str, str]:
    """The title and description as last synced from the channel (`studio sync`)."""
    with ledger.connect() as con:
        r = con.execute("SELECT title, description FROM channel_archive WHERE channel=? AND video_id=?",
                        (channel, video_id)).fetchone()
    return {"title": (r["title"] if r else "") or "", "description": (r["description"] if r else "") or ""}


def writer_notes(ledger: Ledger, channel: str) -> list[str]:
    """Notes the operator sent to the writers and has not closed: every new contest brief carries them."""
    ensure(ledger)
    with ledger.connect() as con:
        rows = con.execute("SELECT n.video_id, n.note, a.title FROM ask_studio_notes n LEFT JOIN channel_archive a "
                           "ON a.channel=n.channel AND a.video_id=n.video_id WHERE n.channel=? AND n.status='writers' "
                           "ORDER BY n.id", (channel,)).fetchall()
    return [f"Ask Studio on \"{r['title'] or r['video_id']}\": {r['note']}" for r in rows]


def _proven_strings(ledger: Ledger, channel: str, video_id: str) -> list[str]:
    """The checked script of the render this video was uploaded from (none for a video made before the ledger)."""
    from .publish import _strings

    with ledger.connect() as con:
        r = con.execute("SELECT r.video_path FROM uploads u JOIN renders r ON r.render_id=u.render_id "
                        "WHERE u.channel=? AND u.video_id=?", (channel, video_id)).fetchone()
    if r is None:
        return []
    work = Path(r["video_path"]).parent
    out: list[str] = []
    for name in ("expanded.json", "script.json"):
        p = work / name
        if p.exists():
            out += list(_strings(json.loads(p.read_text(encoding="utf-8"))))
    return out


def check_fix(ledger: Ledger, channel: str, video_id: str, title: str, description: str,
              live: dict[str, str] | None = None) -> list[str]:
    """Why this title / description may not go to the live video (empty: it may)."""
    live = live or live_text(ledger, channel, video_id)
    title, description = (title or "").strip(), (description or "").strip()
    out = []
    if not 1 <= len(title) <= TITLE_MAX:
        out.append(f"TITLE_LENGTH: 1-{TITLE_MAX} characters (now {len(title)})")
    if len(description) > DESC_MAX:
        out.append(f"DESCRIPTION_LENGTH: at most {DESC_MAX} characters (now {len(description)})")
    if re.search(r"[<>]", title + description):
        out.append("ANGLE_BRACKETS: YouTube refuses < and > in a title or description")
    try:
        values.guard(title, description)
    except values.ExpansionGuard:
        out.append("PLACEHOLDER: a { or } is left in the text")

    def key(s: str) -> str:
        return re.sub(r"\s+", " ", s.strip().lower())

    known = {key(n["says"]) for s in [live.get("title", ""), live.get("description", ""),
                                      *_proven_strings(ledger, channel, video_id)] for n in classroom.numbers_in(s)}
    typed = sorted({n["says"] for s in (title, description) for n in classroom.numbers_in(s) if key(n["says"]) not in known})
    if typed:
        out.append(f"NUMBER_UNPROVEN:{typed}: a number must already be in the video's text or its checked script")
    if title == live.get("title", "").strip() and description == live.get("description", "").strip():
        out.append("NOTHING_CHANGED: the text is the same as the video's")
    return out


def apply_fix(api, ledger: Ledger, channel: str, nid: int, title: str, description: str) -> dict[str, Any]:
    """The operator's click: verify the channel, read the live snippet, check, then change only title and description."""
    n = get(ledger, channel, nid)
    if n["status"] == "fixed":
        raise Refused("FIXED: this note already changed the video")
    if ledger.get_halt(channel):
        raise Refused(f"{channel!r} is halted")
    seen = api.verify()
    item = api.videos_status([n["video_id"]]).get(n["video_id"])
    if item is None or item.get("snippet", {}).get("channelId") != seen:
        raise Refused(f"WRONG_CHANNEL: {n['video_id']} is not a video of the verified channel")
    snip = item["snippet"]
    before = {"title": snip.get("title", ""), "description": snip.get("description", "")}
    problems = check_fix(ledger, channel, n["video_id"], title, description, live=before)
    if problems:
        raise Refused("; ".join(problems))
    after = {"title": title.strip(), "description": description.strip()}
    api.update_snippet(n["video_id"], snip, **after)
    result = {"before": before, "after": after, "at": _now(), "units": FIX_UNITS}
    with ledger.connect() as con:
        con.execute("UPDATE ask_studio_notes SET status='fixed', decided_at=?, result_json=? WHERE id=?",
                    (result["at"], json.dumps(result, ensure_ascii=False), nid))
        con.execute("UPDATE channel_archive SET title=?, description=? WHERE channel=? AND video_id=?",
                    (after["title"], after["description"], channel, n["video_id"]))
    return result
