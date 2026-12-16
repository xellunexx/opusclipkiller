"""What refuses a script and what is only advice (operator, 2026-12-16: "the creative end of the pipe must have no such
rules; the script is approved by the panel and me, then goes to visualization").

The gate refuses on truth (evidence, sources, policy) and fit (schema, length, screen, flashes), plus the operator's
own two format rules: LOOP_FRAGMENT (never end mid-sentence) and DURATION_MODE (70 s Shorts). Taste findings (repeat
subject or quote, the idea block, style tells, craft scores, beat structure) are advice shown to the panel and the
operator, never a refusal."""
from __future__ import annotations

TASTE_PREFIXES = ("ARCHIVE_", "IDEA_", "CLONE_", "BIBLE_", "CRAFT_")
TASTE_CODES = frozenset({"TOPIC_ALREADY_USED", "BEAT1_TOO_LONG", "DEEP70S_BEATS", "DEEP70S_WAVE_ORDER",
                         "LOOP_SEAM_TOO_LONG", "LOOP_SEAM_SIGNOFF"})


def is_taste(problem: str) -> bool:
    code = str(problem).split(":", 1)[0].strip()
    return code in TASTE_CODES or code.startswith(TASTE_PREFIXES)


def split(problems: list[str]) -> tuple[list[str], list[str]]:
    """(blocking, advice), each in the order given."""
    return [p for p in problems if not is_taste(p)], [p for p in problems if is_taste(p)]
