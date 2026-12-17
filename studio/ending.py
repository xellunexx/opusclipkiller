"""Loop-ending experiment (operator 2026-12-17, spec docs/superpowers/specs/2026-12-17-loop-ending-experiment-design.md).

Consecutive mode_b Shorts alternate two endings:
  loop    the last line stops on an open clause ("...a single dot. Because…") that reads, with line 1, as one sentence;
  closed  a complete short sentence that echoes line 1 (the rule before the experiment).
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

ARMS = ("loop", "closed")
LOOP_OPENINGS_BARRED = ("question", "command")  # a clause cannot lead into a question or an order
_DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})")
_OPEN_TAIL = re.compile(r"(?:\.\.\.|…)\s*$")


def _experiment(ch: Any):
    ee = getattr(ch, "ending_experiment", None)
    return ee if ee is not None and getattr(ee, "enabled", False) else None


def _arms_since(ch: Any, scripts_dir: Path) -> list[tuple[str, float, str]]:
    """(date prefix, mtime, arm) of every script in `scripts_dir` written on or after the experiment's start."""
    ee = _experiment(ch)
    if ee is None or not Path(scripts_dir).is_dir():
        return []
    out = []
    for p in Path(scripts_dir).glob("*.json"):
        m = _DATE_PREFIX.match(p.name)
        if not m or date.fromisoformat(m.group(1)) < ee.since:
            continue
        try:
            arm = json.loads(p.read_text(encoding="utf-8")).get("ending_arm")
        except (OSError, ValueError, AttributeError):
            continue
        if arm in ARMS:
            out.append((m.group(1), p.stat().st_mtime, arm))
    return out


def counts(ch: Any, scripts_dir: Path) -> dict[str, int]:
    rows = _arms_since(ch, scripts_dir)
    return {a: sum(1 for r in rows if r[2] == a) for a in ARMS}


def choose_arm(ch: Any, scripts_dir: Path, *, override: str | None = None) -> str | None:
    """None while the experiment is off. Otherwise the override, else the arm with fewer accepted scripts since the
    start; on a tie the opposite of the latest one; the first is loop. A rejected contest writes no script, so the
    next contest gets the same arm."""
    if _experiment(ch) is None:
        return None
    if override in ARMS:
        return override
    rows = _arms_since(ch, scripts_dir)
    n = {a: sum(1 for r in rows if r[2] == a) for a in ARMS}
    if n["loop"] != n["closed"]:
        return min(ARMS, key=lambda a: n[a])
    if not rows:
        return "loop"
    latest = max(rows)[2]
    return "closed" if latest == "loop" else "loop"


def _spoken(text: str) -> str:
    from .writer import _strip_q_markup

    return " ".join(_strip_q_markup(str(text or "")).split())


def seam(beats: list[str]) -> str | None:
    """The last clause of the last beat joined to the first sentence of beat 1, or None when the Short does not end
    on an open clause ("..." or "…")."""
    if not beats:
        return None
    last = _spoken(beats[-1])
    if not _OPEN_TAIL.search(last):
        return None
    clause = _OPEN_TAIL.sub("", last).strip()
    clause = re.split(r"(?<=[.!?])\s+", clause)[-1].strip()
    first = _spoken(beats[0])
    line1 = re.split(r"(?<=[.!?])\s+", first)[0].strip()
    if not clause or not line1:
        return None
    word = line1.split()[0].strip("\"'“‘")
    others = " ".join(_spoken(b) for b in beats[1:])
    # a name stays capital: "I", or a word written capitalized mid-sentence elsewhere in the Short
    named = word == "I" or re.search(rf"[^.!?\s]\s+{re.escape(word)}\b", others) is not None
    if not named:
        line1 = line1[:1].lower() + line1[1:]
    return f"{clause} {line1}"


def fit_slot(slot: dict, arm: str | None) -> dict:
    """A loop Short opens with a statement, a scene or "you": a question or an order cannot follow the last clause."""
    if arm == "loop" and slot.get("opening_kind") in LOOP_OPENINGS_BARRED:
        return {**slot, "opening_kind": "statement"}
    return slot
