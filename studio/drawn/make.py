"""A drawn film from its document to a render the board can upload: check, voice, draw, mix, import.

The document (written by `writer.write` or by hand):
  {"topic_key", "idea", "narration": [beat, ...], "facts": [{"id", "url", "quote"}],
   "claims": [{"says", "fact"} | {"says", "exempt"}], "surfaces": {"title", "description", "tags", "ask"},
   "thumb_at": spoken phrase (optional), "film": <spec.Film>}
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Callable

from pydantic import ValidationError

from .clock import Clock, NotSpoken, norm
from .spec import FORMATS, load

PROFILE = {"short_9x16": "short_9x16", "long_16x9": "classroom_16x9"}


class DrawnError(RuntimeError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems[:6]))
        self.problems = problems


def _words(text: str) -> list[str]:
    return [w for w in (norm(x) for x in re.split(r"[\s—–-]+", text)) if w]


def _said(phrase: str, words: list[str]) -> bool:
    want = _words(phrase)
    return bool(want) and any(words[i:i + len(want)] == want for i in range(len(words) - len(want) + 1))


def check(doc: dict, fetch: Callable[[str], object] | None, *, require_rewards: bool = False) -> list[str]:
    """Everything that can be known before the voice is made: the film parses, every cue is a phrase of the
    narration, the surfaces are there, the reward map closes every gap it opens, and (with `fetch`) every number
    spoken or drawn is proven by a quote. The writer's documents must carry a reward map; older ones may not."""
    from . import director, rewards
    problems: list[str] = []
    narration = doc.get("narration") or []
    if not narration or not all(isinstance(b, str) and b.strip() for b in narration):
        problems.append("NARRATION: a list of spoken beats is required")
    if doc.get("rewards") is not None:
        problems += rewards.check(doc["rewards"], [b for b in narration if isinstance(b, str)])
    elif require_rewards:
        problems.append("REWARDS_MISSING: the film's reward map (`rewards`) is required")
    problems += director.check(doc, [b for b in narration if isinstance(b, str)], said_fn=_said)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,80}", str(doc.get("topic_key") or "")):
        problems.append("TOPIC_KEY: lowercase letters, digits and dashes, 3-81 characters")
    surf = doc.get("surfaces") or {}
    for k in ("title", "description"):
        if not str(surf.get(k) or "").strip():
            problems.append(f"SURFACES: {k} is required")
    if (doc.get("film") or {}).get("format", "short_9x16") == "short_9x16":
        from ..values import has_link
        for k in ("title", "description", "ask"):
            if link := has_link(str(surf.get(k) or "")):
                problems.append(f"SURFACES: {k} has a link ({link!r}); a Short's description has no links, name the "
                                "source in words")
    try:
        film = load(doc.get("film") or {})
    except ValidationError as e:
        return problems + [f"FILM: {x['loc']}: {x['msg']}" for x in e.errors()[:12]]
    words = _words(" ".join(narration))
    problems += [f"CUE_NOT_SPOKEN: {c!r} is not a phrase of the narration" for c in film.cues() if not _said(c, words)]
    if doc.get("thumb_at") and not _said(str(doc["thumb_at"]), words):
        problems.append(f"CUE_NOT_SPOKEN: thumb_at {doc['thumb_at']!r}")
    if fetch is not None and not problems:
        from .. import classroom
        # the import checks the caption chunks as they are drawn, so the check reads them too
        spoken = [{"word": w, "start": k * 0.3, "end": k * 0.3 + 0.25}
                  for k, w in enumerate(" ".join(narration).split())]
        caps = [" ".join(spoken[i]["word"] for i in idx) for _, _, idx in Clock(spoken).chunks()]
        res = classroom.verify({"texts": list(narration) + film.texts() + caps, "facts": doc.get("facts") or [],
                                "claims": doc.get("claims") or []}, fetch)
        problems += res["problems"]
    return problems


def voice_film(narration: list[str], work: Path, ch) -> list[dict]:
    """The channel's voice speaks the beats (dead air cut, as every Short); the words are force-aligned to the text."""
    from .. import voice
    work.mkdir(parents=True, exist_ok=True)
    wav, _info = voice.make_voice_beats(list(narration), work, voice=ch.voice, speed=ch.speed, engine=ch.tts_engine,
                                        model=ch.tts_model, instruct=ch.tts_instruct)
    if wav.name != "vo.wav":
        shutil.move(str(wav), work / "vo.wav")
    (work / "narration.txt").write_text(" ".join(narration), encoding="utf-8")
    _, words = voice.make_captions(work / "vo.wav", work, align_text=work / "narration.txt")
    return words


def voiced_length(doc: dict, work: Path, ch) -> float:
    """The film's length as the voice speaks it: last word plus the end pad (pauses between beats included)."""
    words = voice_film(doc["narration"], work, ch)
    return round(float(words[-1]["end"]) + load(doc["film"]).end_pad, 2)


def fit_length(doc: dict, seconds: float, work: Path, *, ch, rewrite: Callable[[str, dict], dict | None],
               log: Callable[[str], None] = print, tol: float = 1.5, rounds: int = 3,
               measure: Callable[[dict, Path], float] | None = None) -> tuple[dict, float]:
    """Voice the narration, measure it, and have the writer cut or extend the same document until the film runs
    `seconds` ± `tol`. Words per second is not a constant (15 short beats ran 210 words to 78.5 s; 11 beats ran 211
    words to 67.3 s), so the length is measured, never estimated. Returns the closest document and its length."""
    measure = measure or (lambda d, w: voiced_length(d, w, ch))
    best: tuple[float, dict, float] | None = None
    for n in range(rounds + 1):
        dur = measure(doc, work / f"length{n}")
        log(f"length: {dur:.1f} s voiced, want {seconds:.0f} s")
        if best is None or abs(dur - seconds) < best[0]:
            best = (abs(dur - seconds), doc, dur)
        if abs(dur - seconds) <= tol or n == rounds:
            break
        n_words = sum(len(b.split()) for b in doc["narration"])
        new = rewrite(f"LENGTH: this film, voiced, runs {dur:.1f} s with {n_words} spoken words. It must run "
                      f"{seconds:.0f} s: make the narration about {round(n_words * seconds / dur)} words. "
                      + ("Drop or trim whole lines" if dur > seconds else "Add a line or two in the same voice")
                      + ", keep every other line, fact, quote and drawing word for word, and keep every cue a phrase "
                      "of the narration.", doc)
        if new is None:  # the writer's version failed its check: keep the last good one
            break
        doc = new
    return best[1], best[2]


def build(doc: dict, work: Path, *, ch, ch_name: str, ledger, renders_dir: Path, fetch: Callable,
          workers: int = 8, log: Callable[[str], None] = print) -> dict:
    """The film as a render row (QC_PASSED or QC_FAILED, with reasons), ready for the board's upload button."""
    from .. import audio, classroom
    from . import render

    problems = check(doc, fetch)
    if problems:
        raise DrawnError(problems)
    work.mkdir(parents=True, exist_ok=True)
    (work / "film.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    log("[1/4] voice")
    words = voice_film(doc["narration"], work, ch)
    try:
        comp = render.compile_doc(doc["film"], words)
    except ValueError as e:  # a cue the recognizer did not hear as written
        raise DrawnError(str(e).splitlines()) from e
    log("[2/4] picture")
    picture = render.movie(doc["film"], words, work / "picture.mp4", workers=workers, log=log)
    log("[3/4] sound")
    track = audio.select_track(comp.film.music or ch.music_mood or "cosmic", seed=doc["topic_key"])
    film = render.mux(picture, work / "vo.wav", work / "film.mp4", music=track.path if track else None)
    thumb_t = 2.0
    if doc.get("thumb_at"):
        try:
            thumb_t = Clock(words).at(str(doc["thumb_at"])) + 0.6
        except NotSpoken:
            pass
    subs = [{"t0": round(t0, 3), "t1": round(t1, 3), "speaker": "narrator",
             "text": " ".join(words[i]["word"] for i in idx)} for t0, t1, idx in comp.clock.chunks()]
    log("[4/4] check and import")
    res = classroom.import_film(
        ledger, ch_name, video=film, source=work, claims_doc={"facts": doc["facts"], "claims": doc["claims"]},
        surfaces=doc["surfaces"], topic_key=doc["topic_key"], renders_dir=renders_dir, fetch=fetch, thumb_at=thumb_t,
        profile=PROFILE[comp.film.format], engine={"subs": subs, "labels": comp.texts()})
    if doc.get("rewards") is not None:  # the map at the voice's seconds, kept with the render for the analysis
        from . import rewards
        tl = rewards.timeline(doc["rewards"], words, duration=round(comp.clock.end + comp.film.end_pad, 2))
        (Path(res["folder"]) / "rewards.json").write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
        res["reward_advice"] = tl["advice"]
        for a in tl["advice"]:
            log(f"rewards: {a}")
    res["music"] = {"id": track.id, "license": track.license} if track else None
    res["size"] = FORMATS[comp.film.format]
    return res
