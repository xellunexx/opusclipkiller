"""Idea engine: what a Short is about and why anyone would stop for it, decided before a word of script is written.

The library is `ideas.yaml`: lenses (the kind of story a fact becomes) and levers (psychological reasons to stop, stay
or share, each with its source and limits).
- `brief(ledger, channel)`: what the writer may use next, what is resting and why, and how each lens has done here.
- `problems(script, ledger, channel)`: refuses a script that had no competing ideas or repeats recent uploads in
  lens, subject, picture format or way of opening.

Lenses are compared with this channel's own median "stayed to watch" only: there is no universal threshold.
Nothing here writes to the ledger.
"""

from __future__ import annotations

import re
import statistics
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Any

import yaml

from . import diversity
from .ledger import Ledger

IDEAS_FILE = Path(__file__).with_name("ideas.yaml")
STAGES = ("stop", "stay", "share")
HISTORY_LIMIT = 50

_SLOT_RE = re.compile(r"\{[a-z]+:[^}|]*\|([^}]*)\}|\{[^}]*\}")
_SENTENCE_RE = re.compile(r"[^.!?]+[.!?]?")
_WORD_RE = re.compile(r"[a-z0-9]+")
_YOU_RE = re.compile(r"\b(?:you|your|yours|yourself)\b", re.I)
_QUESTION_WORDS = frozenset("why what how who when where which is are does do did can could would will".split())
_COMMANDS = frozenset("ask count drop fall follow hang hold imagine keep listen look picture put say send stand "
                      "stop swap take text throw touch try turn wait watch zoom".split())
_SCENE_WORDS = frozenset("this these here right now tonight tomorrow".split())
_STOPWORDS = frozenset("a an and are as at be been but by for from has have in into is it its of on or that the "
                       "their there they this to was were will with you your".split())


@lru_cache(maxsize=1)
def library() -> dict[str, Any]:
    data = yaml.safe_load(IDEAS_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != "studio.ideas.v1":
        raise ValueError(f"invalid idea library in {IDEAS_FILE}")
    for name, lens in data["lenses"].items():
        unknown = [x for x in lens["levers"] if x not in data["levers"]]
        if unknown:
            raise ValueError(f"lens {name} names unknown levers {unknown}")
    for name, lever in data["levers"].items():
        if lever["stage"] not in STAGES:
            raise ValueError(f"lever {name} has unknown stage {lever['stage']!r}")
    return data


def plain(text: str) -> str:
    """Narration with each `{q:id|clause}` slot replaced by its clause, as it will be spoken."""
    return re.sub(r"\s+", " ", _SLOT_RE.sub(lambda m: m.group(1) or "", text or "")).strip()


def first_sentence(text: str) -> str:
    m = _SENTENCE_RE.search(plain(text))
    return m.group(0).strip() if m else ""


def opening_kind(text: str) -> str:
    """How a Short opens: question, command, you, scene or statement."""
    s = first_sentence(text)
    words = _WORD_RE.findall(s.lower())
    if not words:
        return "statement"
    if s.endswith("?") or (words[0] in ("why", "what", "how") and not s.endswith((".", "!"))):
        return "question"
    if words[0] in _COMMANDS:
        return "command"
    if _YOU_RE.search(s):
        return "you"
    if words[0] in _SCENE_WORDS:
        return "scene"
    return "statement"


def _tokens(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(plain(text).lower()) if w not in _STOPWORDS}


def similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def picture_format(doc: dict[str, Any]) -> str:
    return "ladder" if doc.get("ladder") else "flight" if doc.get("flight") else "compare" if doc.get("compare") else "footage"


def _opening(doc: dict[str, Any]) -> str:
    beats = doc.get("beats") or []
    return first_sentence(str(beats[0].get("text") or "")) if beats and isinstance(beats[0], dict) else ""


def history(ledger: Ledger, channel: str) -> list[dict[str, Any]]:
    """Uploads, newest first, with what each one spent: lens, subject, picture format, way of opening."""
    stayed = {r["video_id"]: r for r in ledger.latest_telemetry_snapshots(channel)}
    min_views = library()["rotation"]["min_views"]
    out = []
    for h in diversity._recent_uploaded_history(ledger, channel, limit=HISTORY_LIMIT):
        doc = h["script"]
        opening = _opening(doc)
        snap = stayed.get(h["video_id"])
        rate = None
        if snap is not None and int(snap["views_analytics"] or 0) >= min_views:
            rate = snap["stayed_rate_pct"]
        out.append({
            "topic_key": h["topic_key"],
            "blueprint_id": doc.get("blueprint_id") if doc else None,
            "lens": (doc.get("idea") or {}).get("lens") or ("zoom_out" if h["has_ladder"] else None),
            "levers": sorted((doc.get("idea") or {}).get("levers") or []),
            "pillar": h["pillar"],
            "format": picture_format(doc) if doc else None,
            "opening": opening,
            "opening_kind": opening_kind(opening) if opening else None,
            "stayed_rate_pct": rate,
        })
    return out


def lens_results(hist: list[dict[str, Any]]) -> dict[str, Any]:
    """Each lens against the channel's own median. `untested` and `too_early` are honest answers, not failures."""
    lib = library()
    rates = [h["stayed_rate_pct"] for h in hist if h["stayed_rate_pct"] is not None]
    median = round(statistics.median(rates), 1) if rates else None
    lenses: dict[str, Any] = {}
    for name in lib["lenses"]:
        got = [h["stayed_rate_pct"] for h in hist if h["lens"] == name and h["stayed_rate_pct"] is not None]
        if not got:
            verdict = "untested"
        elif len(got) < lib["rotation"]["min_videos"]:
            verdict = "too_early"
        elif min(got) > median:
            verdict = "promising"
        elif max(got) < median:
            verdict = "weak"
        else:
            verdict = "mixed"
        lenses[name] = {"videos": len(got), "stayed_rate_pct": [round(x, 1) for x in got], "verdict": verdict}
    return {"channel_median_stayed_pct": median, "videos_measured": len(rates), "lenses": lenses}


def resting_lenses(hist: list[dict[str, Any]], results: dict[str, Any]) -> dict[str, int]:
    """Lens -> how many more uploads it rests."""
    rot = library()["rotation"]
    out: dict[str, int] = {}
    for name in library()["lenses"]:
        weak = results["lenses"][name]["verdict"] == "weak"
        window = rot["weak_lens_window"] if weak else rot["lens_window"]
        ago = next((i for i, h in enumerate(hist) if h["lens"] == name), None)
        if ago is not None and ago < window:
            out[name] = window - ago
    return out


def _barred_opening(hist: list[dict[str, Any]]) -> str | None:
    run = library()["rotation"]["opening_run"]
    kinds = [h["opening_kind"] for h in hist[:run]]
    return kinds[0] if len(kinds) == run and kinds[0] and len(set(kinds)) == 1 else None


def _ladder_rests(hist: list[dict[str, Any]]) -> bool:
    return any(h["format"] == "ladder" for h in hist[:library()["rotation"]["ladder_window"]])


def brief(ledger: Ledger, channel: str) -> dict[str, Any]:
    from . import blueprints

    lib, hist = library(), history(ledger, channel)
    bp_lib = blueprints.library()
    rest_bps = blueprints.resting_blueprints(hist)
    results = lens_results(hist)
    resting = resting_lenses(hist, results)
    if _ladder_rests(hist):
        resting.setdefault("zoom_out", 1)
    order = {"promising": 0, "untested": 1, "too_early": 2, "mixed": 3, "weak": 4}
    free = sorted((n for n in lib["lenses"] if n not in resting),
                  key=lambda n: order[results["lenses"][n]["verdict"]])
    rot = lib["rotation"]
    return {
        "channel": channel,
        "blueprints": [{"id": bid, **bp_lib["blueprints"][bid]} for bid in bp_lib["blueprints"] if bid not in rest_bps],
        "resting_blueprints": rest_bps,
        "lenses": [{"id": n, **lib["lenses"][n], "result": results["lenses"][n]["verdict"]} for n in free],
        "resting_lenses": resting,
        "levers": lib["levers"],
        "results": results,
        "avoid": {
            "pillars": sorted({h["pillar"] for h in hist[:diversity.RECENT_PILLAR_COOLDOWN]}),
            "opening_kind": _barred_opening(hist),
            "ladder": _ladder_rests(hist),
            "lever_set": hist[0]["levers"] if hist and hist[0]["levers"] else None,
            "recent_openings": [h["opening"] for h in hist[:8] if h["opening"]],
        },
        "task": [
            "1. Start from a fact on a NASA page that surprised you, not from a topic name.",
            f"2. Write at least {rot['min_openings']} first sentences for it through at least {rot['min_lenses']} "
            f"lenses, opening in at least {rot['min_opening_kinds']} different ways. The examples show the angle; "
            "never reuse their wording.",
            "3. Kill every one that fails: is the viewer or something they know in it? Is it clear in two seconds "
            "without sound? Would somebody repeat it to a friend? Does the page prove it?",
            "4. Choose one lens that is not resting. Pick two or three levers, one of them of stage 'stop' and one "
            "of stage 'stay' or 'share'. More than three at once and none stands out.",
            "5. Put it all in the script's `idea` block. `studio check` refuses a script without it.",
        ],
    }


def problems(script: Any, ledger: Ledger, channel: str) -> list[str]:
    """Why this script's idea may not go on. Empty = it may."""
    how = f"run `studio ideas --channel {channel}`"
    idea = getattr(script, "idea", None)
    if idea is None:
        return [f"IDEA_MISSING:the script has no `idea` block | fix: {how} and write one"]
    lib = library()
    rot, lenses, levers = lib["rotation"], lib["lenses"], lib["levers"]
    probs: list[str] = []

    used = [idea.lens, *(o.lens for o in idea.openings)]
    unknown = sorted({x for x in used if x not in lenses})
    if unknown:
        probs.append(f"IDEA_LENS_UNKNOWN:{unknown} | fix: use one of {sorted(lenses)}")
    unknown = sorted({x for x in idea.levers if x not in levers})
    if unknown:
        probs.append(f"IDEA_LEVER_UNKNOWN:{unknown} | fix: use {sorted(levers)}")
    if probs:
        return probs

    stages = {levers[x]["stage"] for x in idea.levers}
    if "stop" not in stages or not stages & {"stay", "share"}:
        probs.append(f"IDEA_LEVERS:stages {sorted(stages)} | fix: one lever of stage 'stop' and one of 'stay' or "
                     "'share'")

    texts = [o.text for o in idea.openings]
    kinds = {opening_kind(t) for t in texts}
    n_lenses = len({o.lens for o in idea.openings})
    bp_id = getattr(script, "blueprint_id", None)
    if bp_id is not None:
        min_open, min_lens, min_kinds = 3, 3, 3
    else:
        min_open, min_lens, min_kinds = rot["min_openings"], rot["min_lenses"], rot["min_opening_kinds"]
    if len(texts) < min_open or n_lenses < min_lens or len(kinds) < min_kinds:
        probs.append(f"IDEA_TOO_FEW:{len(texts)} openings, {n_lenses} lenses, ways of opening {sorted(kinds)} | fix: "
                     f"at least {min_open} openings, {min_lens} lenses and "
                     f"{min_kinds} ways of opening")
    for a, b in combinations(texts, 2):
        if similarity(a, b) > rot["max_similarity"]:
            probs.append(f"IDEA_SAME_OPENING:{a!r} and {b!r} | fix: these are one idea; replace one")
            break
    for name, lens in lenses.items():
        if any(similarity(idea.chosen_text, s) > rot["max_similarity"]
               for s in _SENTENCE_RE.findall(lens["example"])):
            probs.append(f"IDEA_COPIES_EXAMPLE:{idea.chosen_text!r} is the library's example for {name!r} | fix: "
                         "keep the angle, find your own fact and words")
            break
    if idea.openings[idea.chosen].lens != idea.lens:
        probs.append(f"IDEA_CHOSEN:opening {idea.chosen} uses lens {idea.openings[idea.chosen].lens!r}, the idea says "
                     f"{idea.lens!r} | fix: make them the same")
    beat1 = script.beats[0].text
    want = _tokens(idea.chosen_text)
    if want and len(want & _tokens(beat1)) / len(want) < 0.5:
        probs.append(f"IDEA_NOT_SPOKEN:the chosen opening {idea.chosen_text!r} is not what beat 1 says | fix: open "
                     "beat 1 with it")

    hist = history(ledger, channel)
    if bp_id is not None:
        from . import blueprints

        bp_lib = blueprints.library()["blueprints"]
        if bp_id not in bp_lib:
            probs.append(f"IDEA_BLUEPRINT_UNKNOWN:{bp_id!r} | fix: use one of {sorted(bp_lib)}")
        else:
            rest_bps = blueprints.resting_blueprints(hist)
            if bp_id in rest_bps:
                probs.append(
                    f"IDEA_BLUEPRINT_RESTING:{bp_id!r} ran recently and rests for {rest_bps[bp_id]} more upload(s) | "
                    f"fix: {how} and pick a non-resting blueprint"
                )
            allowed_lenses = bp_lib[bp_id]["allowed_lenses"]
            if idea.lens not in allowed_lenses:
                probs.append(
                    f"IDEA_BLUEPRINT_LENS_MISMATCH:blueprint {bp_id!r} allows lenses {allowed_lenses}, got {idea.lens!r}"
                )
    resting = resting_lenses(hist, lens_results(hist))
    if idea.lens in resting:
        probs.append(f"IDEA_LENS_RESTING:{idea.lens!r} was used recently and rests for {resting[idea.lens]} more "
                     f"upload(s) | fix: {how} and take a free lens")
    if script.ladder is not None and _ladder_rests(hist):
        probs.append(f"IDEA_FORMAT_REPEAT:a zoom-out ladder ran in the last {rot['ladder_window']} uploads | fix: "
                     "tell it with footage or `compare`")
    doc = script.model_dump(mode="json")
    text = f"{doc['title']} " + " ".join(b["text"] for b in doc["beats"])
    if diversity.pillar_hits(script.topic_key, text):
        pillar = diversity.classify_pillar(script.topic_key, text)
        if pillar in {h["pillar"] for h in hist[:diversity.RECENT_PILLAR_COOLDOWN]}:
            probs.append(f"IDEA_SUBJECT_REPEAT:{pillar!r} was the subject of one of the last "
                         f"{diversity.RECENT_PILLAR_COOLDOWN} uploads | fix: pick another subject")
    if opening_kind(beat1) == _barred_opening(hist):
        probs.append(f"IDEA_OPENS_THE_SAME:the last {rot['opening_run']} uploads also opened with a "
                     f"{opening_kind(beat1)} | fix: open another way")
    if hist and hist[0]["levers"] and sorted(idea.levers) == hist[0]["levers"]:
        probs.append(f"IDEA_LEVERS_REPEAT:{hist[0]['levers']} drove the previous upload too | fix: change one lever")
    for h in hist:
        if h["opening"] and similarity(first_sentence(beat1), h["opening"]) > rot["max_similarity"]:
            probs.append(f"IDEA_OPENING_USED:{h['opening']!r} opened {h['topic_key']!r} | fix: write a new first "
                         "sentence")
            break
    return probs
