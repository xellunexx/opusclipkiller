"""What refuses a script and what is only advice (operator, 2026-12-16: "the creative end of the pipe must have no such
rules; the script is approved by the panel and me, then goes to visualization").

The gate refuses on truth (evidence, sources, policy) and fit (schema, length, screen, flashes), plus the operator's
own format rule LOOP_FRAGMENT (never end mid-sentence). Taste findings (repeat subject or quote, the idea block,
style tells, craft scores, beat structure, and since the recipe of 2026-12-19 length and pacing) are advice shown
to the panel and the operator, never a refusal."""
from __future__ import annotations

TASTE_PREFIXES = ("ARCHIVE_", "IDEA_", "CLONE_", "BIBLE_", "CRAFT_")
TASTE_CODES = frozenset({"TOPIC_ALREADY_USED", "BEAT1_TOO_LONG", "DEEP70S_BEATS", "DEEP70S_WAVE_ORDER",
                         "LOOP_SEAM_TOO_LONG", "LOOP_SEAM_SIGNOFF", "LADDER_JUMP",
                         # operator's recipe, 2026-12-19: "no duration frame"; pacing is a guess, not a rule
                         "DURATION_MODE", "NARRATION_LENGTH", "NARRATION_MEASURED", "VISUAL_HOLD", "SHOT_TOO_LONG",
                         "LADDER_HOLD", "LADDER_MOTION_FREEZE", "LADDER_TOO_SHORT"})


def is_taste(problem: str) -> bool:
    code = str(problem).split(":", 1)[0].strip()
    return code in TASTE_CODES or code.startswith(TASTE_PREFIXES)


# Operator, 2026-12-18: rules that are only our guess about what the feed rewards (length, the ending, pacing). A test
# render (`--test`) turns them into advice so the guess itself can be tested on YouTube; truth and fit still refuse.
FEED_GUESS_CODES = frozenset({"LOOP_FRAGMENT"})  # the length and pacing guesses became taste (recipe, 2026-12-19)


def is_feed_guess(problem: str) -> bool:
    return str(problem).split(":", 1)[0].strip() in FEED_GUESS_CODES


def split(problems: list[str], test: bool = False) -> tuple[list[str], list[str]]:
    """(blocking, advice), each in the order given. With `test`, a feed guess is advice marked TEST_BYPASS."""
    blocking = [p for p in problems if not is_taste(p) and not (test and is_feed_guess(p))]
    advice = [p for p in problems if is_taste(p)] + [f"TEST_BYPASS:{p}" for p in problems if test and is_feed_guess(p)]
    return blocking, advice
