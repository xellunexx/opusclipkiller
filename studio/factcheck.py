"""The fact check: a model reads the spoken lines against the verified facts and lists the false claims.

The deterministic gate proves every figure and quote, but not what a sentence claims with them: live contest
2026-12-16 passed "Earth spins through night and morning before replies return" while the cited fact gives 24 hours
one way (a reply takes 48). A finding counts only when it quotes its beat word for word, so a model cannot invent
a line. The check blocks the machines (contest pairs, writers' room); for the operator it is a warning
(operator, 2026-12-16). A failed call blocks nothing and says so."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

CODE = "CLAIM_FALSE"


def _prompt(beats: list[str], facts: list[tuple[str, str]], head: str) -> str:
    fl = "\n".join(f"- [{fid}] {quote}" for fid, quote in facts)
    nl = "\n".join(f"beat {i}: {t}" for i, t in enumerate(beats, 1))
    return (f"STAGE:FACT_CHECK\n{head}You are a physics fact checker. Below are verified facts quoted from NASA pages "
            "and a narration. List every sentence that states or implies something FALSE: wrong arithmetic from the "
            "facts (adding, doubling, one-way versus round-trip), a time, size, distance or order of events that "
            "the facts or well-established physics contradict, cause and effect that is wrong. Do NOT report a true "
            "statement the facts do not mention, a simplification that stays true, a metaphor or figure of speech, "
            "a misconception the narration sets up in order to correct it, or style.\n\n"
            f"VERIFIED FACTS:\n{fl}\n\nNARRATION:\n{nl}\n\n"
            'Return JSON {"errors": [{"beat": <number>, "quote": "<the exact words copied from that beat>", '
            '"verdict": "false" | "true" | "unsure", "contradicts": "<the fact id and the value it gives, or the '
            'physics law; empty if nothing contradicts it>", "why": "<what is false>", "fix": "<a true version>"}]}, '
            'or {"errors": []}. Only a sentence with verdict "false" and a named contradiction counts as an error.')


def check(runner: Any, doc: dict, facts: list[tuple[str, str]], *, head: str = "") -> dict:
    """{"ran", "problems" (CLAIM_FALSE lines), "claims", "dropped" (findings without a word-for-word quote),
    "cleared" (findings the checker itself did not rule false with a named contradiction), "error"}."""
    from .writer import _strip_q_markup

    beats = [" ".join(_strip_q_markup(str(b.get("text", ""))).split()) for b in doc.get("beats") or [] if isinstance(b, dict)]
    out: dict[str, Any] = {"ran": False, "problems": [], "claims": [], "dropped": 0, "cleared": 0, "error": ""}
    try:
        res = runner.complete_json(_prompt(beats, facts, head), system="You check facts and return JSON.", timeout_sec=300)
        errors = res.get("errors")
        if not isinstance(errors, list):
            raise ValueError(f"no errors list in {str(res)[:120]}")
    except Exception as exc:  # fail open: the board shows "facts not checked"
        out["error"] = str(exc)[:300]
        return out
    out["ran"] = True
    for e in errors:
        if not isinstance(e, dict):
            out["dropped"] += 1
            continue
        try:
            b = int(e.get("beat") or 0)
        except (TypeError, ValueError):
            b = 0
        quote = " ".join(str(e.get("quote") or "").split())
        if not (1 <= b <= len(beats) and quote and quote in beats[b - 1]):
            out["dropped"] += 1
            continue
        contra = str(e.get("contradicts") or "").strip()
        if str(e.get("verdict") or "").strip().lower() != "false" or not contra:
            out["cleared"] += 1  # the checker thought aloud ("this matches f_mech, it is not an error"): not a finding
            continue
        why, fix = str(e.get("why") or "")[:300], str(e.get("fix") or "")[:300]
        out["claims"].append({"beat": b, "quote": quote, "contradicts": contra[:200], "why": why, "fix": fix})
        out["problems"].append(f"{CODE}:beat[{b}].text:'{quote[:160]}' | fix: {fix} (why: {why}; contradicts {contra[:120]})")
    return out


def _claude_exe() -> str | None:
    exe = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")
    return exe if Path(exe).is_file() or shutil.which("claude") else None


def checker_for(runner: Any) -> Any:
    """The model that checks the facts: Claude, whatever model wrote the script. Measured on 9 contest scripts
    (2026-12-17): Claude gave 4 findings, all real; the council model gave 12, about 7 of them false alarms. Without
    a Claude CLI the writer's own model checks. A model double that answers STAGE:FACT_CHECK itself (checks_facts)
    keeps the check, so tests never call the real CLI."""
    if getattr(runner, "checks_facts", False):
        return runner
    if _claude_exe():
        from .writer import ClaudeCliRunner

        return ClaudeCliRunner(provider="claude")
    return runner


def pack_facts(pack: Any) -> list[tuple[str, str]]:
    """(id, quote) of every verified fact in a fact pack: the checker sees all of them, cited or not."""
    return [(f.id, f.quote) for f in pack.facts]
