"""Validated 6-field render-intent contract (`director`) coupled directly inside a drawn film JSON.

Enforces the 4-model Shared Critic Board consensus (2026-12-21):
  1. asset / body manifest check against `bodies.PRESETS` (hard-fails unknown sprites before frame 0)
  2. at: spoken cue phrase present in narration
  3. role: hook | escalate | proof | payoff | loop_bridge
  4. level: 1..5, never drops on the way to payoff (prevents flat/sagging middles)
  5. contrast: scale_jump | palette_flip | zoom_cut | hold  +  sfx: riser | hit | silence | none
  6. payoff_proof + loop_end (blocks ending with '?' when loop_end == 'statement')
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .bodies import PRESETS

ROLES = ("hook", "escalate", "proof", "payoff", "loop_bridge")
CONTRASTS = ("scale_jump", "palette_flip", "zoom_cut", "hold")
SFX_CUES = ("riser", "hit", "silence", "none")


class DirectorBeat(BaseModel):
    model_config = ConfigDict(extra="forbid")

    at: str = Field(min_length=1)
    role: Literal["hook", "escalate", "proof", "payoff", "loop_bridge"]
    level: int = Field(ge=1, le=5)
    contrast: Literal["scale_jump", "palette_flip", "zoom_cut", "hold"]
    sfx: Literal["riser", "hit", "silence", "none"]
    asset: str | None = None


class DirectorContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    promise: str = Field(min_length=5)
    beats: list[DirectorBeat] = Field(min_length=2)
    payoff_proof: str = Field(min_length=5)
    loop_end: Literal["statement", "open"] = "statement"


def check_bodies(film_doc: dict) -> list[str]:
    """Validate every `kind='body'` sprite in `film.scenes` against `bodies.PRESETS` before rendering."""
    problems: list[str] = []
    for si, sc in enumerate((film_doc or {}).get("scenes") or []):
        for ii, it in enumerate(sc.get("items") or []):
            if it.get("kind") == "body":
                b = it.get("body")
                if isinstance(b, str) and b not in PRESETS:
                    problems.append(
                        f"BODY_UNKNOWN: scene[{si}].items[{ii}] uses unknown body {b!r}; "
                        f"allowed: {sorted(PRESETS)}"
                    )
    return problems


def check(doc: dict, narration: list[str], *, said_fn) -> list[str]:
    """Validate `doc['director']` (when present) and always validate body sprites in `doc['film']`."""
    from .make import _words

    problems = check_bodies(doc.get("film") or {})
    raw = doc.get("director")
    if raw is None:
        return problems
    try:
        d = DirectorContract.model_validate(raw)
    except ValidationError as e:
        return problems + [f"DIRECTOR: {x['loc']}: {x['msg']}" for x in e.errors()[:10]]

    words = _words(" ".join(narration))
    payoff_seen = False
    prev_level = 0
    for idx, beat in enumerate(d.beats):
        if not said_fn(beat.at, words):
            problems.append(f"DIRECTOR_CUE_NOT_SPOKEN: beat[{idx}] {beat.at!r} is not in narration")
        if beat.asset is not None and beat.asset not in PRESETS:
            problems.append(f"DIRECTOR_ASSET_UNKNOWN: beat[{idx}] {beat.asset!r}; allowed: {sorted(PRESETS)}")
        if not payoff_seen and beat.level < prev_level:
            problems.append(
                f"DIRECTOR_LEVEL_DROP: beat[{idx}] ({beat.role}) level {beat.level} < prior {prev_level} before payoff"
            )
        prev_level = beat.level
        if beat.role == "payoff":
            payoff_seen = True

    if not any(b.role == "hook" for b in d.beats):
        problems.append("DIRECTOR_NO_HOOK: at least one beat with role='hook' is required")
    if not payoff_seen:
        problems.append("DIRECTOR_NO_PAYOFF: at least one beat with role='payoff' is required")

    if d.loop_end == "statement" and narration and narration[-1].strip().endswith("?"):
        problems.append("DIRECTOR_LOOP_QUESTION: loop_end='statement' forbids ending the last spoken line with '?'")

    return problems
