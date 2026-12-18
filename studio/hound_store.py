"""Storage for the hound and the board: cards (never deleted), events, and the operator's decisions."""
from __future__ import annotations

import json
import uuid
from typing import Any

from .ledger import Ledger, utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS board_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, source TEXT NOT NULL, kind TEXT NOT NULL,
  ref TEXT NOT NULL DEFAULT '', payload_json TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS hound_cards (
  card_id TEXT PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
  topic TEXT NOT NULL, angle TEXT NOT NULL DEFAULT '', score REAL NOT NULL DEFAULT 0, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS operator_decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, target_kind TEXT NOT NULL, target_id TEXT NOT NULL,
  action TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
"""
STATUSES = ("chosen", "reserve", "used", "rejected")


def ensure(ledger: Ledger) -> None:
    with ledger.connect() as con:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                con.execute(stmt)


def event(ledger: Ledger, source: str, kind: str, ref: str = "", **payload: Any) -> None:
    with ledger.connect() as con:
        con.execute("INSERT INTO board_events(ts, source, kind, ref, payload_json) VALUES (?,?,?,?,?)",
                    (utc_now(), source, kind, ref, json.dumps(payload, ensure_ascii=False, default=str)))


def recent_events(ledger: Ledger, limit: int = 30, skip_kinds: tuple[str, ...] = ()) -> list[dict]:
    """The newest events; `skip_kinds` leaves out noise such as the hound's `later` notes (half the log, 2026-12-18)."""
    where = f"WHERE kind NOT IN ({','.join('?' * len(skip_kinds))})" if skip_kinds else ""
    with ledger.connect() as con:
        rows = con.execute(f"SELECT * FROM board_events {where} ORDER BY id DESC LIMIT ?", (*skip_kinds, limit)).fetchall()
    return [{**{k: r[k] for k in ("id", "ts", "source", "kind", "ref")}, "payload": json.loads(r["payload_json"])} for r in rows]


def event_refs(ledger: Ledger, kind: str) -> set[str]:
    with ledger.connect() as con:
        return {r["ref"] for r in con.execute("SELECT DISTINCT ref FROM board_events WHERE kind=?", (kind,))}


def _row(r) -> dict:
    return {**json.loads(r["payload_json"]), "card_id": r["card_id"], "ts": r["ts"], "kind": r["kind"],
            "status": r["status"], "topic": r["topic"], "angle": r["angle"], "score": r["score"]}


def add_card(ledger: Ledger, card: dict) -> str:
    cid = "hc-" + uuid.uuid4().hex[:12]
    with ledger.connect() as con:
        con.execute("INSERT INTO hound_cards(card_id, ts, kind, status, topic, angle, score, payload_json) VALUES (?,?,?,?,?,?,?,?)",
                    (cid, utc_now(), card.get("kind", "hound"), "reserve", str(card.get("topic") or ""),
                     str(card.get("angle") or ""), float(card.get("score") or 0), json.dumps(card, ensure_ascii=False, default=str)))
    return cid


def update_payload(ledger: Ledger, card_id: str, **fields: Any) -> None:
    with ledger.connect(immediate=True) as con:
        r = con.execute("SELECT payload_json FROM hound_cards WHERE card_id=?", (card_id,)).fetchone()
        if r is None:
            raise KeyError(card_id)
        payload = {**json.loads(r["payload_json"]), **fields}
        con.execute("UPDATE hound_cards SET payload_json=? WHERE card_id=?", (json.dumps(payload, ensure_ascii=False, default=str), card_id))


def get_card(ledger: Ledger, card_id: str) -> dict | None:
    with ledger.connect() as con:
        r = con.execute("SELECT * FROM hound_cards WHERE card_id=?", (card_id,)).fetchone()
    return _row(r) if r else None


def cards(ledger: Ledger) -> dict[str, list[dict]]:
    with ledger.connect() as con:
        rows = con.execute("SELECT * FROM hound_cards ORDER BY score DESC, ts DESC").fetchall()
    out: dict[str, list[dict]] = {s: [] for s in STATUSES}
    for r in rows:
        out.setdefault(r["status"], []).append(_row(r))
    return out


def decide(ledger: Ledger, target_kind: str, target_id: str, action: str, note: str = "") -> None:
    with ledger.connect() as con:
        con.execute("INSERT INTO operator_decisions(ts, target_kind, target_id, action, note) VALUES (?,?,?,?,?)",
                    (utc_now(), target_kind, target_id, action, note))


def decisions(ledger: Ledger, limit: int = 30) -> list[dict]:
    with ledger.connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM operator_decisions ORDER BY id DESC LIMIT ?", (limit,))]


def set_status(ledger: Ledger, card_id: str, status: str, note: str = "") -> None:
    if status not in STATUSES:
        raise ValueError(f"unknown card status {status!r}")
    with ledger.connect() as con:
        if con.execute("UPDATE hound_cards SET status=? WHERE card_id=?", (status, card_id)).rowcount != 1:
            raise KeyError(card_id)
    decide(ledger, "card", card_id, status, note)


def next_topic(ledger: Ledger) -> dict | None:
    """The operator's chosen card first, then the best card in the reserve; rejected and used cards never."""
    by = cards(ledger)
    return (by["chosen"] or by["reserve"] or [None])[0]
