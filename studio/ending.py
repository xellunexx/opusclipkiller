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


SEAM_CODES = (("standalone", "LOOP_SEAM_STANDALONE", "line 1 is not complete, or makes no sense to someone who never heard the end"),
              ("grammatical", "LOOP_SEAM_GRAMMAR", "the last clause + line 1 is not one grammatical sentence"),
              ("logical", "LOOP_SEAM_LOGIC", "the last clause does not really lead into line 1"),
              ("link_real", "LOOP_SEAM_UNSUPPORTED", "the link between the last clause and line 1 is not supported"))


def _judge_prompt(beats: list[str], facts: list[tuple[str, str]], seam_text: str, head: str) -> str:
    fl = "\n".join(f"- [{fid}] {quote}" for fid, quote in facts)
    line1 = re.split(r"(?<=[.!?])\s+", _spoken(beats[0]))[0]
    return (f"STAGE:LOOP_SEAM\n{head}A YouTube Short loops: when it ends, it starts again at once. Its last line stops "
            "on an open clause, so the last clause and line 1 are heard as ONE sentence (the seam). Most viewers "
            "never reach the end, so line 1 must also work alone.\n\n"
            f"VERIFIED FACTS:\n{fl}\n\nLINE 1: {line1}\nLAST LINE: {_spoken(beats[-1])}\nSEAM: {seam_text}\n\n"
            "Judge, strictly:\n"
            "- standalone: is line 1 complete and understandable to someone who never heard the end?\n"
            "- grammatical: is the seam one grammatical English sentence?\n"
            "- logical: does the clause really lead into line 1 (cause, condition, contrast), not just sit next to it?\n"
            "- link_real: is that link supported by the facts above or by established physics, not invented?\n"
            "- provocative: 0-10, does the seam make a viewer want to hear it again from the start?\n"
            "- strong: would line 1 stop a scrolling viewer?\n"
            'Return JSON {"standalone": true|false, "grammatical": true|false, "logical": true|false, '
            '"link_real": true|false, "provocative": <0-10>, "strong": true|false, "why": "<one sentence>", '
            '"fix": "<a better last clause or line 1, if any check failed>"}.')


def judge_seam(runner: Any, beats: list[str], facts: list[tuple[str, str]], *, head: str = "") -> dict:
    """Checks 2-6 of the spec in one call of `runner` (the checker the caller chose, as factcheck.check takes it).
    Fit and truth block (problems); provocative and strong are advice. Fails open: an error blocks nothing."""
    s = seam(beats)
    out: dict[str, Any] = {"ran": False, "seam": s, "problems": [], "provocative": None, "strong": None,
                           "why": "", "fix": "", "error": ""}
    if s is None:
        return out
    try:
        res = runner.complete_json(_judge_prompt(beats, facts, s, head), system="You judge a loop seam and return JSON.",
                                   timeout_sec=300)
        if not isinstance(res, dict) or any(not isinstance(res.get(k), bool) for k, _c, _w in SEAM_CODES):
            raise ValueError(f"no verdicts in {str(res)[:120]}")
    except Exception as exc:  # fail open: the board shows "шевът не е проверен"
        out["error"] = str(exc)[:300]
        return out
    out["ran"] = True
    out["why"], out["fix"] = str(res.get("why") or "")[:300], str(res.get("fix") or "")[:300]
    try:
        out["provocative"] = max(0, min(10, int(res.get("provocative"))))
    except (TypeError, ValueError):
        pass
    out["strong"] = res.get("strong") if isinstance(res.get("strong"), bool) else None
    for key, code, what in SEAM_CODES:
        if res[key] is False:
            out["problems"].append(f"{code}:{what} (seam: '{s[:160]}') | fix: {out['fix'] or 'rewrite the last clause'}"
                                   f" (why: {out['why']})")
    return out


def judge_doc(checker: Any, doc: dict, facts: list[tuple[str, str]], *, head: str = "") -> dict:
    """judge_seam for a script doc: a loop script is judged, any other returns ran False without a call."""
    beats = [str(b.get("text", "")) for b in doc.get("beats") or [] if isinstance(b, dict)]
    return judge_seam(checker, beats if doc.get("ending_arm") == "loop" else [], facts, head=head)


LOOP_NOTE = ("LOOP SHORT: the last beat is an open clause ending in '…' that leads straight into Beat 1; it is the ONE "
             "allowed fragment. Judge it by reading the last line and Beat 1 aloud as one sentence.")


def loop_note(arm: str | None) -> str:
    """LOOP_NOTE for a loop script, '' for any other: every rule that demands complete sentences carries it."""
    return LOOP_NOTE if arm == "loop" else ""


def doc_with_seam(doc: dict) -> dict:
    """A copy of `doc` with the seam as one more beat, so the fact check reads it like any spoken line."""
    beats = [str(b.get("text", "")) for b in doc.get("beats") or [] if isinstance(b, dict)]
    s = seam(beats)
    if s is None:
        return doc
    return {**doc, "beats": [*doc["beats"], {"text": s}]}
