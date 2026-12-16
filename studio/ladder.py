"""mode_b zoom-out ladder (script field `ladder`): one continuous pull-back through the script's rungs, each drawn at
its true size or distance, with a build-up and a hit at every jump in magnitude.

User review of 2026-12-14: "these so close shots of the sun give no notion of the cosmic scale/magnitude ... prep me
something that shows scale and add hype build up on every magnitude of measurement." The prototype of that day is
generalized here: nothing in this file knows what Earth or a galaxy is; the script's rungs say what is shown.

What reaches the screen is limited to what the evidence gate already passed:
- a rung's `figure` must be a piece of its fact's verbatim quote AND be spoken in the narration, in rung order; its
  size in kilometres is read out of that figure (never typed by the writer), so the geometry follows the quotes;
- the big number of a rung is its figure; labels and notes are plain words without digits or number words;
- the scale bar and the running count of a `fill` are computed by this file from those sizes (round bar lengths, a
  count that ends on the quoted figure), the way the original channel's charts draw their own axis ticks.
Not to scale, by necessity: a body or a point never shrinks below a visible dot, bodies stand side by side, and
where a galaxy's body sits inside it (GALAXY_OFFSET) is an illustration.

A body with a `picture` shows that NASA photo (rights gate: studio.rights.assess_nasa_record; shape gate: find_disc).
Every other object is drawn here and tagged ILLUSTRATION on screen; publish names the drawn objects in the
description.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np

from . import media, nasa, rights
from .sfxsynth import LADDER_COUNT_SEC, LADDER_RISER_SEC, LADDER_STEPS, ladder_note_id, ladder_riser_id

W_PX, H_PX, FPS = media.W, media.H, media.FPS
AX, AY = 540, 900                 # where the camera centre sits on screen (the hook is above, the captions below)
BODY_PX = 620                     # a body's width on screen when it is the rung being shown
SPAN_PX = 1000                    # a body and the one before it must fit in this many pixels
ORBIT_PX, RULER_PX, STAR_PX, GALAXY_PX = 300, 700, 400, 780
GAP_OF_NEXT = 0.18                # clear space between two bodies, as a share of the bigger one's width
GALAXY_OFFSET = 0.52              # the last body sits this far out from a galaxy's centre (share of its radius)
CREEP = 0.032                     # a held view still pulls back this share per second: the picture never freezes
MIN_ZOOM_SEC, MAX_ZOOM_SEC, ZOOM_SEC_PER_DECADE = 0.8, 3.4, 0.3
SHORTEST_ZOOM_SEC = 0.45          # under this a jump reads as a cut: the script must leave more room before it
RETURN_SEC = 0.5                  # the snap back to the first rung that closes the loop
MAX_HOLD_SEC = 9.0                # QC: the picture must not look the same for longer than this (qc.ladder_checks)
FONT_BIG = "C:/Windows/Fonts/ariblk.ttf"    # Arial Black, the caption font
FONT_LABEL = "C:/Windows/Fonts/arialbd.ttf"
FONTS = {"big": FONT_BIG, "label": FONT_LABEL}      # the names a drawing step uses for them (Painter.state)
WHOLE_SPRITE_PX = 2600            # a sprite wider than this is scaled only where it is in view (Painter._sprite)
GOLD, ORANGE, WHITE = (255, 212, 0), (255, 90, 31), (255, 255, 255)
TINTS = {"tan": ((232, 214, 186), (168, 112, 74)), "blue": ((170, 205, 255), (52, 96, 190)),
         "red": ((240, 150, 120), (150, 60, 40)), "grey": ((215, 215, 215), (120, 120, 125)),
         "gold": ((255, 226, 150), (200, 140, 50))}
SCALE_WORDS = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
KM_UNITS = frozenset({"km", "kilometer", "kilometers", "kilometre", "kilometres"})
FIGURE_RE = re.compile(r"(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?:\s+(thousand|million|billion|trillion))?\s+"
                       r"([A-Za-z][A-Za-z-]*(?:\s+[A-Za-z][A-Za-z-]*){0,2})", re.IGNORECASE)
ORBIT_ANGLES = (-25.0, 205.0, 95.0, -140.0, 40.0, 160.0)
STAR_ANGLE, GALAXY_ANGLE = -35.0, -38.0


class LadderError(RuntimeError):
    """A ladder that cannot be drawn. The message is the problem line the CLI prints."""


# ---- figures: the size of a rung is read out of its quoted figure ---------------------------------------------------
@dataclass(frozen=True)
class Figure:
    text: str      # as the script quotes it
    number: str    # "12,756", "1.4"
    scale: str     # "", "million", ...
    unit: str      # "kilometers", "light-years", "times", "Earths"
    value: float   # number x scale word


def parse_figure(text: str) -> Figure | None:
    m = FIGURE_RE.fullmatch(" ".join(text.split()))
    if not m:
        return None
    number = m.group(1) + (m.group(2) or "")
    scale = (m.group(3) or "").lower()
    if m.group(4).lower() in SCALE_WORDS:      # "1.4 million" counts nothing: a scale word is not a unit
        return None
    return Figure(text=" ".join(text.split()), number=number, scale=scale, unit=m.group(4),
                  value=float(number.replace(",", "")) * SCALE_WORDS.get(scale, 1.0))


def unit_key(unit: str) -> str:
    """'light-years' and 'light-year' are one unit; every spelling of the kilometre is 'km'."""
    u = unit.strip().lower()
    if u in KM_UNITS:
        return "km"
    return u[:-1] if u.endswith("s") and len(u) > 3 else u


def _norm(tok: str) -> str:
    return re.sub(r"[^a-z0-9.]", "", tok.lower()).strip(".")


def _in_quote(figure: str, quote: str) -> bool:
    pat = r"(?<![\w.,\-−])" + r"\s+".join(re.escape(p) for p in figure.split()) + r"(?!\w)"
    return re.search(pat, " ".join(quote.split()), re.IGNORECASE) is not None


_NON_LINEAR_DIM_RE = re.compile(
    r"\b(?:heavier|lighter|mass|massive|denser|density|hotter|colder|warmer|cooler|"
    r"brighter|luminous|luminosity|older|younger|faster|slower|volume|volumes|energy|weight)\b",
    re.IGNORECASE,
)
_LINEAR_DIM_RE = re.compile(
    r"\b(?:wider|width|diameter|across|radius|radii|tall|taller|long|longer|length|size|bigger|larger)\b",
    re.IGNORECASE,
)


@dataclass
class Step:
    """A rung, resolved: its size in kilometres and where in the narration it is spoken."""
    id: str
    kind: str
    label: str
    note: str
    number: str             # the big text of this rung: its figure, in capitals
    km: float | None        # width (body, galaxy), distance (orbit, star) or length (ruler); None for a fill
    unit: str               # unit_key of the figure: what a change of unit is measured on
    chip: str | None        # the magnitude this rung reaches ("MILLION", "LIGHT-YEARS"); None for fills and ratios
    i_num: int              # index of the narration token that speaks the figure's number
    i_on: int               # index of the token the zoom arrives on
    of: str | None = None
    picture: str | None = None
    draw: str = "plain"
    tint: str = "tan"
    defines: str | None = None
    count: float | None = None   # fill: how many
    noun: str = ""               # fill: of what, as the figure says it ("EARTHS")


def narration_tokens(ex, n_beats: int) -> list[str]:
    """The spoken tokens of every beat in order: cli._caption_words makes one caption word per token, so an index
    here is an index into the caption words and their times."""
    out: list[str] = []
    for i in range(1, n_beats + 1):
        out += ex.surfaces[f"beat[{i}].text"].split()
    return out


def magnitude(km: float) -> str:
    return "KM" if km < 1e3 else "THOUSAND" if km < 1e6 else "MILLION" if km < 1e9 else "BILLION" if km < 1e12 \
        else "TRILLION"


def resolve(script, ex) -> tuple[list[Step], list[str]]:
    """(steps, problems) of script.ladder; ([], []) when the script has none. `script` is the raw script (facts,
    rungs), `ex` its expansion (the narration the voice will speak)."""
    lad = getattr(script, "ladder", None)
    if lad is None:
        return [], []
    from .evidence import NUMBER_WORDS, lemma_forms

    probs: list[str] = []
    facts = {f.id: f.quote for f in script.facts}
    toks = [_norm(t) for t in narration_tokens(ex, len(script.beats))]
    steps: list[Step] = []
    by_id: dict[str, Step] = {}
    units: dict[str, float] = {}       # unit_key -> km, from the rulers that define them
    pos, seen_far = 0, False
    for n, r in enumerate(lad.rungs):
        where = f"rung[{n + 1}]={r.id}"
        for name, text in (("label", r.label), ("note", r.note)):
            bad = [w for w in re.findall(r"[a-z]+", text.lower())
                   if w in NUMBER_WORDS or w == "one" or (lemma_forms(w) & NUMBER_WORDS)]
            if bad:
                probs.append(f"LADDER_NUMBER_WORD:{where}:{name} says {bad[0]!r}: a number reaches the screen only as "
                             f"a quoted figure")
        fig = parse_figure(r.figure)
        if fig is None:
            probs.append(f"LADDER_FIGURE_FORMAT:{where}:{r.figure!r} is not '<number> [million|billion|...] <unit>'")
            continue
        if r.fact not in facts:
            probs.append(f"LADDER_UNKNOWN_FACT:{where}:{r.fact}")
            continue
        if not _in_quote(fig.text, facts[r.fact]):
            probs.append(f"LADDER_FIGURE_NOT_IN_QUOTE:{where}:{fig.text!r} is not in fact {r.fact!r}")
            continue
        want = [_norm(t) for t in fig.text.split()]
        i_num = next((k for k in range(pos, len(toks) - len(want) + 1) if toks[k:k + len(want)] == want), None)
        if i_num is None:
            spoken = any(toks[k:k + len(want)] == want for k in range(len(toks) - len(want) + 1))
            probs.append(f"LADDER_FIGURE_NOT_SPOKEN_IN_ORDER:{where}:{fig.text!r} is spoken before the rung above it"
                         if spoken else f"LADDER_FIGURE_NOT_SPOKEN:{where}:{fig.text!r} is not in the narration")
            continue
        i_on = i_num
        if r.on is not None:
            hit = next((k for k in range(pos, i_num + 1) if toks[k] == _norm(r.on)), None)
            if hit is None:
                probs.append(f"LADDER_ON_WORD_NOT_SPOKEN:{where}:{r.on!r} is not spoken between the rung above and "
                             f"this rung's figure")
                continue
            i_on = hit
        pos = i_num + len(want)

        ukey, km, count, chip = unit_key(fig.unit), None, None, None
        far = r.kind in ("orbit", "ruler", "star", "galaxy")
        if n == 0 and r.kind != "body":
            probs.append(f"LADDER_FIRST_RUNG:{where}:the ladder starts on a body")
        if seen_far and not far:
            probs.append(f"LADDER_ORDER:{where}:bodies and fills come before every distance")
        if r.kind == "galaxy" and n != len(lad.rungs) - 1:
            probs.append(f"LADDER_ORDER:{where}:a galaxy is the last rung")
        seen_far = seen_far or far
        ref = by_id.get(r.of) if r.of else None
        if r.of and (ref is None or ref.kind != "body"):
            probs.append(f"LADDER_OF_UNKNOWN:{where}:`of` must name a body rung above this one, got {r.of!r}")
            continue
        if r.kind == "fill":
            if ref is None:
                probs.append(f"LADDER_FILL_NEEDS_OF:{where}:name the body that is counted")
                continue
            count = fig.value
        elif ukey == "time":
            if r.kind != "body" or ref is None:
                probs.append(f"LADDER_RATIO:{where}:'N times' sizes a body against the body named by `of`")
                continue
            m_q = re.search(r"(?<![\w.,\-−])" + r"\s+".join(re.escape(p) for p in fig.text.split()) + r"(?!\w)",
                            " ".join(facts[r.fact].split()), re.IGNORECASE)
            win = facts[r.fact][max(0, m_q.start() - 40):m_q.end() + 50] if m_q else facts[r.fact]
            if _NON_LINEAR_DIM_RE.search(win) and not _LINEAR_DIM_RE.search(win):
                probs.append(f"LADDER_DIMENSION_MISMATCH:{where}:{fig.text!r} measures mass/density/energy, not diameter")
                continue
            km = fig.value * float(ref.km)
        elif ukey == "km":
            km = fig.value
        elif ukey in units:
            km = fig.value * units[ukey]
        else:
            probs.append(f"LADDER_UNIT_UNDEFINED:{where}:{fig.unit!r} needs a ruler rung above it that `defines` it")
            continue
        if r.kind != "fill" and not (km and km > 0):
            probs.append(f"LADDER_SIZE:{where}:the figure gives no size")
            continue
        if r.defines:
            if r.kind != "ruler" or ukey != "km":
                probs.append(f"LADDER_DEFINES:{where}:only a ruler measured in kilometres defines a unit")
            else:
                units[unit_key(r.defines)] = float(km)
        if r.kind == "fill":
            number = fig.text.upper()
        elif ukey == "time":
            number, chip = f"{fig.number}x {ref.label.upper()}", magnitude(float(km))
        elif ukey == "km":
            number = f"{fig.number}{' ' + fig.scale.upper() if fig.scale else ''} KM"
            chip = magnitude(float(km))
        else:
            number = f"{fig.number}{' ' + fig.scale.upper() if fig.scale else ''} {fig.unit.upper()}"
            chip = fig.unit.upper()
        st = Step(id=r.id, kind=r.kind, label=r.label.upper(), note=r.note.upper(), number=number, km=km,
                  unit=ukey, chip=chip, i_num=i_num, i_on=i_on, of=r.of, picture=r.picture, draw=r.draw,
                  tint=r.tint, defines=r.defines, count=count, noun=fig.unit.upper() if r.kind == "fill" else "")
        steps.append(st)
        by_id[r.id] = st
    if probs:
        return [], probs
    movers = [s for s in steps[1:] if s.kind != "fill"]
    if len(movers) < 3:
        probs.append(f"LADDER_TOO_SHORT:{len(movers)} jump(s); a ladder has at least 3")
    if len(movers) > LADDER_STEPS:
        probs.append(f"LADDER_TOO_LONG:{len(movers)} jumps; the sound pack has build-ups for {LADDER_STEPS}")
    for a, b in zip([steps[0]] + movers, movers):
        if a.kind == "body" and b.kind == "body" and float(b.km) <= float(a.km):
            probs.append(f"LADDER_NOT_BIGGER:{b.id} is not wider than {a.id}: every rung zooms out")
    far = [s for s in movers if s.kind != "body"]
    for a, b in zip(far, far[1:]):
        if float(b.km) <= float(a.km):
            probs.append(f"LADDER_NOT_BIGGER:{b.id} is not farther than {a.id}: every rung zooms out")
    return ([], probs) if probs else (steps, [])


def problems(script, ex) -> list[str]:
    return resolve(script, ex)[1]


# ---- geometry: where everything is, in kilometres, with the last body at the origin ---------------------------------
@dataclass
class Scene:
    steps: list[Step]
    bodies: list[Step]
    x: dict[str, float]                       # body id -> centre (km) on the line-up's axis
    views: dict[str, tuple[float, float, float]]   # mover/first id -> (frame width km, camera x, camera y)
    place: dict[str, tuple[float, float]]     # orbit/star id -> where its dot is; galaxy id -> its centre
    units: list[tuple[str, float]]            # (unit name in capitals, km), smallest first: the scale bar's units

    @property
    def anchor(self) -> Step:
        return self.bodies[-1]


def build_scene(steps: list[Step]) -> Scene:
    bodies = [s for s in steps if s.kind == "body"]
    x: dict[str, float] = {bodies[-1].id: 0.0}
    for a, b in zip(reversed(bodies[:-1]), reversed(bodies[1:])):       # a stands left of b
        x[a.id] = x[b.id] - (float(b.km) / 2 + float(a.km) / 2 + GAP_OF_NEXT * max(float(a.km), float(b.km)))
    views: dict[str, tuple[float, float, float]] = {}
    for k, b in enumerate(bodies):
        ppk = BODY_PX / float(b.km)
        if k == 0:
            views[b.id] = (W_PX / ppk, x[b.id], 0.0)
            continue
        a = bodies[k - 1]
        left, right = x[a.id] - float(a.km) / 2, x[b.id] + float(b.km) / 2
        ppk = min(ppk, SPAN_PX / (right - left))
        # the new body a little right of centre, so the one before it stays in the frame on its left
        cam = x[b.id] - 60 / ppk if (x[b.id] - left) * ppk <= AX + 60 - 40 else (left + right) / 2
        views[b.id] = (W_PX / ppk, cam, 0.0)
    place: dict[str, tuple[float, float]] = {}
    n_orbit = 0
    units: list[tuple[str, float]] = []
    for s in steps:
        km = float(s.km or 0)
        if s.kind == "orbit":
            ang = math.radians(ORBIT_ANGLES[n_orbit % len(ORBIT_ANGLES)])
            n_orbit += 1
            place[s.id] = (km * math.cos(ang), km * math.sin(ang))
            views[s.id] = (W_PX * km / ORBIT_PX, 0.0, 0.0)
        elif s.kind == "ruler":
            views[s.id] = (W_PX * km / RULER_PX, km / 2, 0.0)
            if s.defines:
                units.append((s.defines.upper(), km))
        elif s.kind == "star":
            ang = math.radians(STAR_ANGLE)
            place[s.id] = (km * math.cos(ang), km * math.sin(ang))
            views[s.id] = (W_PX * km / STAR_PX, 0.0, 0.0)
        elif s.kind == "galaxy":
            ang, off = math.radians(GALAXY_ANGLE), GALAXY_OFFSET * km / 2
            place[s.id] = (off * math.cos(ang), off * math.sin(ang))
            views[s.id] = (W_PX * km / GALAXY_PX, place[s.id][0], place[s.id][1])
    return Scene(steps=steps, bodies=bodies, x=x, views=views, place=place, units=sorted(units, key=lambda u: u[1]))


# ---- timeline: every zoom arrives on a spoken word ------------------------------------------------------------------
@dataclass
class Timeline:
    end: float
    frames: int
    moves: list[dict[str, Any]] = field(default_factory=list)      # {"id", "start", "end", "step": 1-based jump}
    numbers: list[dict[str, Any]] = field(default_factory=list)    # {"id", "t", "text", "note", "level"}
    # {"id", "start", "end", "count", "label", "note", "next": when the next zoom starts}
    fills: list[dict[str, Any]] = field(default_factory=list)
    glitches: list[list[float]] = field(default_factory=list)      # [start, end]: the unit breaks
    chips: list[str] = field(default_factory=list)
    levels: list[dict[str, Any]] = field(default_factory=list)     # {"t", "level"}: a chip lights
    top_at: float | None = None                                    # the last rung lands: every chip turns
    back: list[float] | None = None                                # [start, end] of the snap back to the first rung
    here_at: float | None = None                                   # the "you are here" marker pulses

    @property
    def hits(self) -> list[float]:
        return [m["end"] for m in self.moves]

    def picture_events(self) -> list[float]:
        """Every moment the picture visibly changes: a zoom starts or lands, a number appears, a count starts."""
        ev = {0.0, round(self.end, 3)}
        for m in self.moves:
            ev |= {round(m["start"], 3), round(m["end"], 3)}
        ev |= {round(n["t"], 3) for n in self.numbers} | {round(f["start"], 3) for f in self.fills}
        if self.back:
            ev.add(round(self.back[0], 3))
        return sorted(t for t in ev if 0.0 <= t <= self.end)

    def to_json(self) -> dict[str, Any]:
        return {**asdict(self), "hits": self.hits, "picture_events": self.picture_events()}


def build_timeline(scene: Scene, cap_words: list[dict], audio_len: float) -> tuple[Timeline | None, list[str]]:
    """(timeline, problems). cap_words: one {"start", "end"} per narration token (cli._caption_words)."""
    steps = scene.steps
    if max(max(s.i_num, s.i_on) for s in steps) >= len(cap_words):
        return None, ["LADDER_WORDS_MISALIGNED:the narration has fewer timed words than the script has tokens"]
    tl = Timeline(end=float(audio_len), frames=max(1, round(audio_len * FPS)))
    probs: list[str] = []
    width = scene.views[steps[0].id][0]
    free, jump, level = 0.0, 0, -1
    last_body_id = steps[0].id
    for n, s in enumerate(steps):
        t_num, t_on = float(cap_words[s.i_num]["start"]), float(cap_words[s.i_on]["start"])
        if s.kind == "fill":
            start = max(t_num - LADDER_COUNT_SEC, free + 0.2)
            if t_num - start >= 0.5:
                tl.fills.append({"id": s.id, "host": last_body_id, "start": round(start, 3), "end": round(t_num, 3),
                                 "count": s.count, "label": s.noun, "note": s.note, "next": None})
        elif n > 0:
            target = scene.views[s.id][0]
            decades = abs(math.log10(target / width))
            dur = min(MAX_ZOOM_SEC, max(MIN_ZOOM_SEC, MIN_ZOOM_SEC + ZOOM_SEC_PER_DECADE * decades))
            start = max(t_on - dur, free + 0.25)
            if t_on - start < SHORTEST_ZOOM_SEC:
                probs.append(f"LADDER_NO_ROOM_FOR_ZOOM:{s.id}: only {max(0.0, t_on - start):.2f}s between the rung "
                             f"above and the word this zoom lands on; give the line more words before it")
            jump += 1
            if s.defines:      # a new unit is coming: the number in the old one breaks up first
                g0, g1 = max(free + 0.05, start - 0.85), start - 0.1
                if g1 - g0 >= 0.3:
                    tl.glitches.append([round(g0, 3), round(g1, 3)])
            tl.moves.append({"id": s.id, "start": round(start, 3), "end": round(t_on, 3), "step": jump})
            for f in tl.fills:
                if f["next"] is None:
                    f["next"] = round(start, 3)
            width = target
            free = t_on
        if s.kind == "body":
            last_body_id = s.id
        if s.chip is not None:
            if s.chip not in tl.chips:
                tl.chips.append(s.chip)
            lv = tl.chips.index(s.chip)
            if lv > level:
                level = lv
                tl.levels.append({"t": round(t_num, 3), "level": lv})
        tl.numbers.append({"id": s.id, "t": round(t_num, 3), "text": s.number, "note": s.note, "level": level})
        free = max(free, t_num)
    tl.top_at = tl.numbers[-1]["t"]
    last_word = float(cap_words[-1]["start"])
    back0 = max(min(last_word, tl.end - RETURN_SEC), free + 0.6)
    if tl.end - 0.07 - back0 >= 0.3:
        tl.back = [round(back0, 3), round(tl.end - 0.07, 3)]
        if steps[-1].kind == "galaxy" and back0 - 0.3 > tl.top_at:
            tl.here_at = round(back0 - 0.3, 3)
    return (None, probs) if probs else (tl, [])


# ---- pictures -------------------------------------------------------------------------------------------------------
def fetch_picture(nasa_id: str, cache: Path) -> dict[str, Any]:
    """A NASA Image and Video Library photo by id, through the rights gate. The record and the file are kept in
    `cache`, so a second render of the same script needs no network; the rights gate runs on the record every time.
    Returns {"path", "asset_key", "title", "url", "record_sha256"}; raises LadderError when it is refused."""
    meta, jpg = cache / f"ladder_{nasa_id}.json", cache / f"ladder_{nasa_id}.jpg"
    if meta.is_file() and jpg.is_file():
        saved = json.loads(meta.read_text(encoding="utf-8"))
        record, url = saved["record"], saved["url"]
    else:
        try:
            hit = next((it for it in nasa.search(nasa_id, "image") if it["record"].get("nasa_id") == nasa_id), None)
        except Exception as exc:
            raise LadderError(f"LADDER_PICTURE_FETCH:{nasa_id}:{type(exc).__name__}:{str(exc)[:120]}") from exc
        if hit is None:
            raise LadderError(f"LADDER_PICTURE_NOT_FOUND:{nasa_id}: no image with this id in the NASA library")
        record, url = hit["record"], None
    verdict = rights.assess_nasa_record(record)
    if not verdict.cleared:
        raise LadderError(f"LADDER_PICTURE_RIGHTS:{nasa_id}:{verdict.reason}")
    if url is None:
        try:
            url = nasa.pick_rendition(nasa.collection_urls(hit["href"]), "image")
            if url is None:
                raise LadderError(f"LADDER_PICTURE_NOT_FOUND:{nasa_id}: the record lists no JPEG")
            nasa.download(url, jpg)
        except LadderError:
            raise
        except Exception as exc:
            raise LadderError(f"LADDER_PICTURE_FETCH:{nasa_id}:{type(exc).__name__}:{str(exc)[:120]}") from exc
        meta.write_text(json.dumps({"record": record, "url": url}, ensure_ascii=False), encoding="utf-8")
    return {"path": jpg, "asset_key": f"nasa_images:{nasa_id}", "title": str(record.get("title") or nasa_id),
            "url": url, "record_sha256": rights.record_sha256(record), "file_sha256": media.sha256_file(jpg)}


def find_disc(gray: np.ndarray) -> dict[str, float]:
    """The bright disc of a picture on a dark sky: centre, radius (pixels of `gray`), and how sure the shape is.
    The radius is where the brightness, averaged around the centre, falls fastest (the limb): a threshold alone
    takes a glowing corona for part of the disc. Raises LadderError when the picture is not one whole disc."""
    h, w = gray.shape
    g = gray.astype(np.float32)
    bg, hi = float(np.percentile(g, 5)), float(np.percentile(g, 99.5))
    if hi - bg < 40:
        raise LadderError("LADDER_PICTURE_NOT_A_DISC: no bright object on a dark background")
    ys, xs = np.nonzero(g > bg + 0.08 * (hi - bg))
    if len(xs) < 0.02 * h * w:
        raise LadderError("LADDER_PICTURE_NOT_A_DISC: the bright object is too small in the picture")
    x0, x1 = np.percentile(xs, [0.5, 99.5])
    y0, y1 = np.percentile(ys, [0.5, 99.5])
    # centre: the middle of the lit area (a prominence or a flare off one edge moves a bounding box, not this)
    cx, cy, r0 = float(xs.mean()), float(ys.mean()), max(x1 - x0, y1 - y0) / 2
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.hypot(xx - cx, yy - cy)
    step = max(1.0, r0 / 160)
    edges = np.arange(0.45 * r0, 1.12 * r0, step)
    idx = np.clip(((d - edges[0]) / step).astype(int), -1, len(edges) - 1)
    ok = (d >= edges[0]) & (d < edges[-1])
    sums = np.bincount(idx[ok], weights=g[ok], minlength=len(edges))[:len(edges) - 1]
    cnts = np.bincount(idx[ok], minlength=len(edges))[:len(edges) - 1]
    prof = sums / np.maximum(cnts, 1)
    smooth = np.convolve(prof, np.ones(5) / 5, mode="same")
    drop = smooth[:-4] - smooth[4:]
    k = int(np.argmax(drop[2:-2])) + 2
    r = float(edges[k + 2])
    inside = float(g[d < 0.9 * r].mean())
    ring = g[(d > 1.08 * r) & (d < 1.25 * r)]
    outside = float(ring.mean()) if ring.size else 0.0
    aspect = float((x1 - x0) / max(1.0, y1 - y0))
    info = {"cx": float(cx), "cy": float(cy), "r": r, "aspect": round(aspect, 3), "inside": round(inside, 1),
            "outside": round(outside, 1), "limb_drop": round(float(drop[k]), 1)}
    if cx - r < -0.03 * r or cy - r < -0.03 * r or cx + r > w + 0.03 * r or cy + r > h + 0.03 * r:
        raise LadderError(f"LADDER_PICTURE_NOT_A_DISC: the disc is cut off by the picture's edge {info}")
    if inside < 2.0 * max(outside, 1.0) or drop[k] < 0.15 * (hi - bg):
        raise LadderError(f"LADDER_PICTURE_NOT_A_DISC: no clear edge around the object {info}")
    return info


def photo_sprite(path: Path, size: int = 1280) -> tuple["Any", float, dict[str, float]]:
    """(RGBA square sprite, the disc's width as a share of the sprite, what find_disc measured). A glow outside the
    disc (a corona) is kept and fades to nothing at the sprite's edge; a hard-edged disc is cut at its limb."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(path).convert("RGB")
    if max(im.size) > 3000:
        im.thumbnail((3000, 3000), Image.LANCZOS)
    k = max(1.0, max(im.size) / 1200)          # the disc is found on a reduced copy, then scaled back
    small = im.convert("L")
    if k > 1:
        small = small.resize((round(im.width / k), round(im.height / k)), Image.LANCZOS)
    info = find_disc(np.asarray(small))
    info = {**info, "cx": info["cx"] * k, "cy": info["cy"] * k, "r": info["r"] * k}
    pad = 1.22 if info["outside"] >= 14.0 else 1.0
    half = info["r"] * pad
    box = tuple(int(round(v)) for v in (info["cx"] - half, info["cy"] - half, info["cx"] + half, info["cy"] + half))
    sq = im.crop(box).resize((size, size), Image.LANCZOS).convert("RGBA")
    yy, xx = np.mgrid[0:size, 0:size]
    d = np.hypot(xx - size / 2 + 0.5, yy - size / 2 + 0.5) / (size / 2)
    if pad > 1.0:
        lum = np.asarray(sq.convert("L"), dtype=float) / 255.0
        alpha = np.clip((1.0 - d) / (1.0 - 1.0 / pad), 0, 1) * np.clip(lum * 3.0, 0, 1)
        alpha = np.where(d <= 1.0 / pad, 1.0, alpha)
    else:
        alpha = np.clip((1.0 - d) * size / 3.0, 0, 1)
    sq.putalpha(Image.fromarray((alpha * 255).astype(np.uint8)))
    return sq, 1.0 / pad, info


def drawn_sprite(draw: str, tint: str, size: int = 1024) -> "Any":
    """A sphere/astrophysical object drawn here: `banded`, `plain`, `black_hole`, `pulsar`, `star`, or `ringed`."""
    from PIL import Image

    light, dark = (np.array(c, dtype=float) for c in TINTS[tint])
    yy, xx = np.mgrid[0:size, 0:size]
    x, y = (xx - size / 2 + 0.5) / (size / 2), (yy - size / 2 + 0.5) / (size / 2)
    d = np.hypot(x, y)
    if draw == "black_hole":
        # Tilted accretion disk around dark event horizon + bright photon ring
        c_ang, s_ang = math.cos(-0.28), math.sin(-0.28)
        rx, ry = c_ang * x - s_ang * y, (s_ang * x + c_ang * y) * 3.1
        rd = np.hypot(rx, ry)
        horizon = d < 0.52
        photon = np.exp(-((d - 0.54) / 0.035) ** 2)
        disk = np.exp(-((rd - 0.80) / 0.16) ** 2) * (~((ry < 0) & horizon))
        rgb = (
            disk[..., None] * np.array([255.0, 155.0, 55.0]) * (0.7 + 0.3 * np.clip(-rx, -0.5, 1.0))[..., None]
            + photon[..., None] * np.array([255.0, 235.0, 180.0])
        )
        alpha = np.clip(np.maximum(horizon.astype(float), np.maximum(photon, disk * 0.95)), 0.0, 1.0)
        return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8), "RGBA")
    if draw == "pulsar":
        core = np.clip((0.46 - d) * size / 4.0, 0.0, 1.0)
        halo = np.exp(-((np.maximum(d - 0.42, 0.0)) / 0.18) ** 2)
        bx, by = (0.88 * x - 0.47 * y), (0.47 * x + 0.88 * y)
        beam = np.exp(-(bx / (0.09 + 0.16 * np.abs(by))) ** 2) * np.clip(1.0 - d, 0.0, 1.0) * (d > 0.35)
        rgb = core[..., None] * np.array([235.0, 248.0, 255.0]) + np.maximum(halo, beam)[..., None] * np.array([95.0, 210.0, 255.0])
        alpha = np.clip(np.maximum(core, np.maximum(halo * 0.7, beam * 0.85)), 0.0, 1.0)
        return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8), "RGBA")
    if draw == "ringed":
        r_body = 0.62
        inside = d <= r_body
        xb, yb = x / r_body, y / r_body
        zb = np.sqrt(np.clip(1 - xb * xb - yb * yb, 0, 1))
        latb = np.arcsin(np.clip(yb, -1, 1))
        mixb = 0.5 + 0.5 * np.sin(10.0 * latb)
        body_rgb = (dark + (light - dark) * mixb[..., None]) * np.clip(0.3 + 0.8 * zb[..., None], 0, 1.1)
        c_ang, s_ang = math.cos(-0.24), math.sin(-0.24)
        rx, ry = c_ang * x - s_ang * y, (s_ang * x + c_ang * y) * 3.0
        rd = np.hypot(rx, ry)
        ring_mask = (rd > 0.74) & (rd < 0.99) & (~((ry < 0) & inside))
        ring_rgb = light * (0.75 + 0.25 * np.sin(rd * 45.0))[..., None]
        rgb = np.where(inside[..., None], body_rgb, np.where(ring_mask[..., None], ring_rgb, 0.0))
        alpha = np.where(inside, 1.0, np.where(ring_mask, 0.82, 0.0))
        return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8), "RGBA")
    z = np.sqrt(np.clip(1 - d * d, 0, 1))
    lat, lon = np.arcsin(np.clip(y, -1, 1)), np.arctan2(x, z + 1e-6)
    if draw == "banded":
        wob = 0.035 * np.sin(9 * lon + 3 * lat) + 0.02 * np.sin(23 * lon - 5 * lat)
        mix = 0.75 * (np.sin(11.5 * (lat + wob)) * 0.5 + 0.5) + 0.25 * (np.sin(47 * (lat + 0.5 * wob)) * 0.5 + 0.5)
        rgb = dark + (light - dark) * mix[..., None]
        spot = np.exp(-(((lon - 0.35) / 0.2) ** 2 + ((lat - 0.38) / 0.09) ** 2))[..., None]
        rgb = rgb * (1 - 0.75 * spot) + (0.8 * dark + np.array([40.0, -20.0, -20.0])) * 0.75 * spot
    elif draw == "star":
        gran = 0.5 + 0.5 * np.sin(19 * lon + 5 * np.sin(11 * lat)) * np.cos(17 * lat)
        rgb = dark + (light - dark) * gran[..., None]
        shade = np.clip(0.65 + 0.45 * z, 0.65, 1.1)[..., None]
        alpha = np.clip((1.0 - d) * size / 3.0, 0, 1)
        return Image.fromarray(np.dstack([np.clip(rgb * shade, 0, 255), alpha * 255]).astype(np.uint8), "RGBA")
    else:
        mottle = 0.5 + 0.5 * np.sin(7 * lon + 4 * np.sin(5 * lat)) * np.cos(6 * lat)
        rgb = dark + (light - dark) * (0.55 + 0.45 * mottle)[..., None]
    shade = np.clip(0.25 + 0.95 * (0.55 * z + 0.45 * np.clip(z - 0.35 * x - 0.2 * y, 0, 1)), 0, 1.15)[..., None]
    alpha = np.clip((1.0 - d) * size / 3.0, 0, 1)
    return Image.fromarray(np.dstack([np.clip(rgb * shade, 0, 255), alpha * 255]).astype(np.uint8), "RGBA")


def galaxy_sprite(size: int = 1400) -> "Any":
    """A face-on spiral drawn here: two arms, a bulge, star grain."""
    from PIL import Image, ImageFilter

    rng = np.random.default_rng(20261214)
    yy, xx = np.mgrid[0:size, 0:size]
    x, y = (xx - size / 2 + 0.5) / (size / 2), (yy - size / 2 + 0.5) / (size / 2)
    r = np.hypot(x, y) + 1e-6
    arms = (0.5 + 0.5 * np.cos(2 * (np.arctan2(y, x) - 3.4 * np.log(r + 0.04)))) ** 2.2
    bulge = np.exp(-(r / 0.11) ** 1.4)
    dens = np.exp(-r / 0.44) * (0.25 + 1.5 * arms) + 1.6 * bulge
    dens = dens * (0.75 + 0.9 * rng.random((size, size)) ** 6) * np.clip((1.0 - r) / 0.25, 0, 1)
    dens = dens / dens.max()
    warm, cool = np.array([255, 226, 170.0]), np.array([150, 180, 255.0])
    rgb = cool + (warm - cool) * np.clip(bulge * 1.8 + 0.15, 0, 1)[..., None]
    a = np.clip(dens * 4.2, 0, 1) ** 0.8
    out = np.dstack([np.clip(rgb * (0.55 + 0.6 * a[..., None]), 0, 255), a * 255]).astype(np.uint8)
    return Image.fromarray(out, "RGBA").filter(ImageFilter.GaussianBlur(0.8))


def load_sprites(scene: Scene, cache: Path, *, skip_cpu_sprites: bool = False) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[str]]:
    """(sprites by rung id, photo credits for the receipt, labels of the objects drawn here). Raises LadderError."""
    sprites: dict[str, dict[str, Any]] = {}
    photos: list[dict[str, Any]] = []
    drawn: list[str] = []
    for s in scene.steps:
        if s.kind == "body" and s.picture:
            pic = fetch_picture(s.picture, cache)
            try:
                im, fill, info = photo_sprite(pic["path"])
            except LadderError as exc:
                raise LadderError(f"{exc} (rung {s.id}, picture {s.picture})") from exc
            mean = np.asarray(im.convert("RGB").resize((8, 8)), dtype=float)[2:6, 2:6].reshape(-1, 3).mean(axis=0)
            # the dot it becomes when it is tiny: its own colour, lifted half-way to white so it reads as a light
            dot = tuple(int(v) for v in np.clip((mean * 255.0 / max(1.0, mean.max()) + 255.0) / 2, 0, 255))
            sprites[s.id] = {"mips": ([] if skip_cpu_sprites else _mips(im)), "fill": fill, "dot": dot, "drawn": False}
            photos.append({**{k: (str(v) if k == "path" else v) for k, v in pic.items()}, "rung": s.id,
                           "label": s.label, "disc": info})
        elif s.kind == "body":
            sprites[s.id] = {"mips": ([] if skip_cpu_sprites else _mips(drawn_sprite(s.draw, s.tint))), "fill": 1.0,
                             "dot": TINTS[s.tint][0], "drawn": True}
            drawn.append(s.label.title())
        elif s.kind == "galaxy":
            sprites[s.id] = {"image": (None if skip_cpu_sprites else galaxy_sprite()), "drawn": True}
            drawn.append(s.label.title())
    return sprites, photos, drawn


def _mips(im: "Any") -> list["Any"]:
    from PIL import Image

    out = [im]
    while out[-1].width > 24:
        out.append(out[-1].resize((out[-1].width // 2, out[-1].height // 2), Image.LANCZOS))
    return out


# ---- the frame ------------------------------------------------------------------------------------------------------
def _smooth(x: float, a: float, b: float) -> float:
    if a == b:
        return 1.0 if x >= a else 0.0
    u = min(1.0, max(0.0, (x - a) / (b - a)))
    return u * u * (3 - 2 * u)


def bar_label(width_km: float, units: list[tuple[str, float]]) -> tuple[float, str]:
    """(length km, label) of the map-style scale bar: a round 1-2-5 length near 30% of the frame, in the biggest
    unit that half fits (kilometres until a ruler has defined a bigger one)."""
    target = width_km * 0.30
    for name, km in reversed(units):
        if target >= 0.5 * km:
            v = target / km
            e = math.floor(math.log10(v))
            n = max(m for m in (1, 2, 5) if m * 10 ** e <= v) * 10 ** e
            return n * km, f"{n:,.0f} {name}S" if n >= 2 else f"{n:g} {name}{'' if n == 1 else 'S'}"
    e = math.floor(math.log10(target))
    n = max(m for m in (1, 2, 5) if m * 10 ** e <= target) * 10 ** e
    for div, word in ((1e12, "TRILLION"), (1e9, "BILLION"), (1e6, "MILLION")):
        if n >= div:
            return n, f"{n / div:,.0f} {word} KM"
    return n, f"{n:,.0f} KM" if n >= 1 else f"{n:g} KM"


class Painter:
    """Draws any frame of a ladder. camera(t) and frame(t) are pure functions of the scene and the timeline."""

    def __init__(self, scene: Scene, tl: Timeline, sprites: dict[str, dict[str, Any]], *, hud_from: float):
        self.scene, self.tl, self.sprites, self.hud_from = scene, tl, sprites, float(hud_from)
        first = scene.steps[0]
        self.first_view = scene.views[first.id]
        self.plan = [(m["start"], m["end"], scene.views[m["id"]], "io") for m in tl.moves]
        if tl.back:
            self.plan.append((tl.back[0], tl.back[1], self.first_view, "in"))
        self.hit_times = [0.0] + tl.hits
        self.arrived = {first.id: 0.0, **{m["id"]: m["end"] for m in tl.moves}}
        rng = np.random.default_rng(20261214)
        self.bg_stars = [(int(rng.integers(0, W_PX)), int(rng.integers(0, H_PX)), float(rng.random()))
                         for _ in range(420)]
        yy, xx = np.mgrid[0:H_PX, 0:W_PX]
        glow = np.clip(1 - np.hypot((xx - AX) / 900.0, (yy - AY) / 1100.0), 0, 1) ** 2
        self.bg = (glow[..., None] * np.array([10.0, 16.0, 34.0])).astype(np.float32)
        # the star field the view flies out through: from well past the last orbit to the widest view
        far = [float(s.km) for s in scene.steps if s.kind in ("orbit",)] or [float(scene.anchor.km) * 3e3]
        widest = max(v[0] for v in scene.views.values())
        self.field_lo = math.log10(max(far) * 30)
        hi = max(self.field_lo + 1.0, math.log10(widest * 0.6))
        self.field_l = rng.uniform(self.field_lo, hi, 2600)
        self.field_t = rng.uniform(0, 2 * math.pi, 2600)
        self.field_b = rng.random(2600) ** 2.2
        self.has_field = any(s.kind in ("ruler", "star", "galaxy") for s in scene.steps)
        self.fill_pts = [(math.sqrt(a) * math.cos(b), math.sqrt(a) * math.sin(b))
                         for a, b in zip(rng.random(3200), rng.uniform(0, 2 * math.pi, 3200))]
        self.galaxy = next((s for s in scene.steps if s.kind == "galaxy"), None)
        self._fonts: dict[tuple[str, int], Any] = {}

    # -- camera
    def camera(self, t: float) -> tuple[float, float, float]:
        """(frame width km, camera x, camera y). A held view creeps outward; a move zooms about the one point that
        maps the view it leaves onto the view it lands on, so nothing swings across the frame."""
        state, since = self.first_view, 0.0
        for start, end, target, kind in self.plan:
            if t < start:
                break
            a = (state[0] * (1 + CREEP * (start - since)), state[1], state[2])
            if t >= end:
                state, since = target, end
                continue
            u = min(1.0, max(0.0, (t - start) / (end - start)))
            u = u * u if kind == "in" else u * u * (3 - 2 * u)
            w = 10 ** (math.log10(a[0]) + (math.log10(target[0]) - math.log10(a[0])) * u)
            pa, pb, p = W_PX / a[0], W_PX / target[0], W_PX / w
            cam = []
            for ca, cb in ((a[1], target[1]), (a[2], target[2])):
                if abs(pa - pb) <= 1e-12 * max(pa, pb):
                    cam.append(ca + (cb - ca) * u)
                else:
                    fixed = (ca * pa - cb * pb) / (pa - pb)
                    cam.append(fixed - (fixed - ca) * pa / p)
            return w, cam[0], cam[1]
        return state[0] * (1 + CREEP * (t - since)), state[1], state[2]

    # -- helpers
    def _font(self, path: str, size: int):
        from PIL import ImageFont

        key = (path, size)
        if key not in self._fonts:
            self._fonts[key] = ImageFont.truetype(path, size)
        return self._fonts[key]

    def _size(self, s: str, path: str, size: int, width: int) -> int:
        """The font size at which `s` fits `width` pixels, starting from `size`."""
        while size > 14 and self._font(path, size).getlength(s) > width:
            size -= 4
        return size

    def _sprite(self, frame, sid: str, sx: float, sy: float, d_px: float, alpha: float = 1.0) -> None:
        from PIL import Image, ImageDraw

        sp = self.sprites[sid]
        if alpha <= 0.01:
            return
        if d_px < 5.0:
            r = max(1.6, d_px / 2)
            ImageDraw.Draw(frame, "RGBA").ellipse((sx - r, sy - r, sx + r, sy + r), fill=(*sp["dot"], int(255 * alpha)))
            return
        side = d_px / sp["fill"]
        if sx + side / 2 < 0 or sx - side / 2 > W_PX or sy + side / 2 < 0 or sy - side / 2 > H_PX:
            return
        if side <= WHOLE_SPRITE_PX:
            src = next((m for m in reversed(sp["mips"]) if m.width >= side), sp["mips"][0])
            n = max(2, int(round(side)))
            im = src.resize((n, n), Image.BILINEAR)
            at = (int(round(sx - n / 2)), int(round(sy - n / 2)))
        else:
            # far wider than the frame (the next body at the start of the zoom that reveals it): only the part in
            # view is scaled. Until 2026-12-15 such a body was skipped, so it popped in late instead of sliding in.
            src = sp["mips"][0]
            k = side / src.width                              # screen pixels per pixel of the sprite
            x0, y0 = sx - side / 2, sy - side / 2
            ox, oy = int(math.floor(max(0.0, x0))), int(math.floor(max(0.0, y0)))
            ex, ey = int(math.ceil(min(float(W_PX), x0 + side))), int(math.ceil(min(float(H_PX), y0 + side)))
            if ex - ox < 1 or ey - oy < 1:
                return
            box = (max(0.0, (ox - x0) / k), max(0.0, (oy - y0) / k),
                   min(float(src.width), (ex - x0) / k), min(float(src.height), (ey - y0) / k))
            if box[2] - box[0] <= 0 or box[3] - box[1] <= 0:
                return
            im = src.resize((ex - ox, ey - oy), Image.BILINEAR, box=box)
            at = (ox, oy)
        if alpha < 0.999:
            im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
        frame.paste(im, at, im)

    def _draw(self, image, ops: list[dict[str, Any]]) -> None:
        """Draw a list of drawing steps (see state) onto an RGBA image."""
        from PIL import ImageDraw

        dr = ImageDraw.Draw(image, "RGBA")
        for o in ops:
            kind = o["op"]
            if kind == "text":
                a = o["a"]
                dr.text(tuple(o["xy"]), o["s"], font=self._font(FONTS[o["font"]], o["size"]), fill=(*o["rgb"], a),
                        anchor="mm", stroke_width=o["stroke"], stroke_fill=(0, 0, 0, a))
            elif kind == "oval":
                dr.ellipse(tuple(o["box"]), fill=tuple(o["fill"]) if o["fill"] else None,
                           outline=tuple(o["line"]) if o["line"] else None, width=o["w"])
            elif kind == "line":
                dr.line(tuple(o["xy"]), fill=tuple(o["rgba"]), width=o["w"])
            elif kind == "rrect":
                dr.rounded_rectangle(tuple(o["box"]), o["r"], fill=tuple(o["fill"]) if o["fill"] else None,
                                     outline=tuple(o["line"]) if o["line"] else None, width=o["w"])
            elif kind == "dots":
                (hx, hy), rr, col = o["xy"], o["r"], tuple(o["rgba"])
                for px_, py_ in self.fill_pts[:o["n"]]:
                    x, y = hx + px_ * rr, hy + py_ * rr
                    dr.ellipse((x - 2.6, y - 2.6, x + 2.6, y + 2.6), fill=col)
            else:
                raise LadderError(f"LADDER_STATE:unknown drawing step {kind!r}")

    # -- one frame, as data
    def state(self, t: float) -> dict[str, Any]:
        """Everything one frame shows, as plain data in screen pixels. frame() draws exactly this, and studio.hf hands
        the same data to the hyperframes composition: both renderers show one set of numbers, positions and timings.

        `bodies` are the spheres; `under` / `over` are drawing steps below and above them; `hud` is drawn after the
        hit's shake and flash. A step is {"op": "text" | "oval" | "line" | "rrect" | "dots", ...}; colours are 0-255
        and carry their own alpha. `fx` and a step's `glow` are hints for a richer look that frame() does not use."""
        sc, tl = self.scene, self.tl
        w, camx, camy = self.camera(t)
        p = W_PX / w
        lw = math.log10(w)

        def scr(x: float, y: float) -> tuple[float, float]:
            return AX + (x - camx) * p, AY + (y - camy) * p

        def text(ops: list, xy, s: str, font: str, size: int, rgb, stroke: int = 0, alpha: float = 1.0, **more) -> None:
            a = int(255 * max(0.0, min(1.0, alpha)))
            if a > 2:
                ops.append({"op": "text", "xy": [xy[0], xy[1]], "s": s, "font": font, "size": size, "rgb": list(rgb),
                            "a": a, "stroke": stroke, **more})

        def oval(ops: list, box, fill=None, line=None, w: int = 1, **more) -> None:
            ops.append({"op": "oval", "box": list(box), "fill": list(fill) if fill else None,
                        "line": list(line) if line else None, "w": w, **more})

        def line(ops: list, xy, rgba, w: int, **more) -> None:
            ops.append({"op": "line", "xy": list(xy), "rgba": list(rgba), "w": w, **more})

        org = scr(0.0, 0.0)
        gal_px = float(self.galaxy.km) * p if self.galaxy is not None else 0.0
        gal_a = 1 - _smooth(math.log10(max(gal_px, 1.0)), math.log10(4100), math.log10(5e5)) if gal_px else 0.0
        field_on = _smooth(lw, self.field_lo - 0.4, self.field_lo + 0.6) if self.has_field else 0.0

        under: list[dict[str, Any]] = []
        over: list[dict[str, Any]] = []
        galaxy = None
        if self.galaxy is not None and gal_a > 0.01:
            gs = scr(*sc.place[self.galaxy.id])
            galaxy = {"xy": [gs[0], gs[1]], "d": gal_px, "a": gal_a}
            if gal_px <= 1400:
                text(under, (min(gs[0] + 0.33 * gal_px, 790.0), gs[1] + 0.37 * gal_px), "ILLUSTRATION", "label", 26,
                     (190, 190, 190), stroke=3, alpha=gal_a)

        # true distances from the last body: orbits, rulers, far points
        for s in sc.steps:
            km = float(s.km or 0)
            if s.kind == "orbit":
                r = km * p
                a = _smooth(r, 3, 14) * (1 - _smooth(r, 1500, 2600))
                if a > 0.02:
                    oval(under, (org[0] - r, org[1] - r, org[0] + r, org[1] + r),
                         line=(140, 190, 255, int(200 * a)), w=3, glow=0.8)
                a = _smooth(r, 40, 120) * (1 - _smooth(r, 1300, 2200))
                if a > 0.02:
                    x, y = scr(*sc.place[s.id])
                    line(under, (org[0], org[1], x, y), (255, 255, 255, int(120 * a)), 2)
                    oval(under, (x - 9, y - 9, x + 9, y + 9), fill=(120, 190, 255, int(255 * a)),
                         line=(255, 255, 255, int(255 * a)), w=2, glow=1.0)
                    half_w = max(120.0, len(s.label) * 13.0)
                    lx = min(max(x, 48.0 + half_w), 888.0 - half_w)
                    ly = min(1210.0, max(655.0, y - 34))
                    text(over, (lx, ly), s.label, "label", 38, WHITE, stroke=4, alpha=a)
            elif s.kind == "ruler":
                n = km * p
                a = _smooth(n, 60, 220) * (1 - _smooth(n, 900, 1500))
                if a > 0.02:
                    y = org[1] + 55
                    line(under, (org[0], y, org[0] + n, y), (*GOLD, int(255 * a)), 6, glow=0.8)
                    for x in (org[0], org[0] + n):
                        line(under, (x, y - 26, x, y + 26), (*GOLD, int(255 * a)), 6)
                    text(under, (org[0] + n / 2, y + 45), s.label, "big",
                         self._size(s.label, FONT_BIG, 46, int(max(n, 240))), GOLD, stroke=5, alpha=a)
            elif s.kind == "star":
                n = km * p
                a = _smooth(n, 60, 200) * (1 - _smooth(n, 1500, 2600))
                if a > 0.02:
                    x, y = scr(*sc.place[s.id])
                    line(under, (org[0], org[1], x, y), (255, 255, 255, int(110 * a)), 2)
                    oval(under, (x - 11, y - 11, x + 11, y + 11), fill=(255, 120, 80, int(255 * a)), glow=1.0)
                    half_w = max(120.0, len(s.label) * 13.0)
                    lx = min(max(x, 48.0 + half_w), 888.0 - half_w)
                    text(over, (lx, min(1210.0, max(655.0, y - 44))), s.label, "label", 36, WHITE, stroke=4, alpha=a)

        # the bodies: the last one stays as the centre of everything after, the others fade once it is small
        anchor = sc.anchor
        d_anchor = float(anchor.km) * p
        line_up = _smooth(d_anchor, 68, 270)
        bodies: list[dict[str, Any]] = []
        for b in sc.bodies:
            x, y = scr(sc.x[b.id], 0.0)
            d_px = float(b.km) * p
            alpha = 1.0 if b is anchor else line_up
            bodies.append({"id": b.id, "xy": [x, y], "d": d_px, "a": alpha})
            if self.sprites[b.id]["drawn"] and d_px >= 220 and alpha > 0.02:
                text(over, (min(x + 0.36 * d_px, 790.0), y + 0.40 * d_px), "ILLUSTRATION", "label", 26,
                     (190, 190, 190), stroke=3, alpha=alpha * (1 - _smooth(d_px, 900, 1400)))
        if d_anchor < 26:   # a glow, so the centre stays findable once it is a point
            a = 1 - _smooth(gal_a, 0.05, 0.5)
            for r, k in ((22, 40), (13, 90), (7, 255)):
                oval(over, (org[0] - r, org[1] - r, org[0] + r, org[1] + r),
                     fill=(*self.sprites[anchor.id]["dot"], int(k * a)), glow=1.0)
        if line_up > 0.01:
            for n, b in enumerate(sc.bodies):
                x, y = scr(sc.x[b.id], 0.0)
                d_px = float(b.km) * p
                since = self.arrived.get(b.id, 0.0) if n else 1.0
                a = line_up * _smooth(t, since, since + 0.25) * (1 - _smooth(d_px, 220, 320))
                if a > 0.02 and -200 < x < W_PX + 200:
                    half = max(d_px / 2, 4)
                    side = 1 if n % 2 == 0 else -1   # labels alternate below and above: neighbours never collide
                    ly = y + side * (half + 46)
                    if d_px < 60:
                        line(over, (x, y + side * (half + 6), x, ly - side * 22), (255, 255, 255, int(200 * a)), 2)
                    half_w = max(90.0, len(b.label) * 13.5)
                    text(over, (min(max(x, 48.0 + half_w), 888.0 - half_w), min(1210.0, max(655.0, ly))), b.label, "label", 40, WHITE, stroke=4, alpha=a)

        fill_now = None
        for f in tl.fills:
            nxt = f["next"] if f["next"] is not None else tl.end
            host = next((b for b in sc.bodies if b.id == f.get("host")), None)
            if host is None:
                host = next((b for b in reversed(sc.bodies) if self.arrived.get(b.id, 0.0) <= f["start"]), anchor)
            hx, hy = scr(sc.x[host.id], 0.0)
            d_host = float(host.km) * p
            if f["start"] <= t < nxt + 0.5 and d_host > 200:
                u = _smooth(t, f["start"], f["end"] + 0.5)
                fade = 1 - _smooth(t, nxt, nxt + 0.5)
                over.append({"op": "dots", "xy": [hx, hy], "r": d_host / 2 * 0.95,
                             "n": int(len(self.fill_pts) * u ** 1.6), "rgba": [130, 205, 255, int(235 * fade)]})
            if f["start"] <= t < f["end"]:
                fill_now = f

        if self.galaxy is not None:
            here = 1 - _smooth(math.log10(max(gal_px, 1.0)), math.log10(2200), math.log10(2.2e4))
            if here > 0.02 and gal_px:
                at = tl.here_at if tl.here_at is not None else tl.end + 9
                pulse = 1 + 0.35 * math.sin(max(0.0, t - at) * 9.0) * _smooth(t, at - 0.2, at)
                r = 7 * (1 + 1.6 * _smooth(t, at - 0.25, at + 0.1)) * pulse
                oval(over, (org[0] - r * 2.4, org[1] - r * 2.4, org[0] + r * 2.4, org[1] + r * 2.4),
                     line=(*GOLD, int(255 * here)), w=4, glow=0.6)
                oval(over, (org[0] - r, org[1] - r, org[0] + r, org[1] + r), fill=(255, 255, 255, int(255 * here)))
                text(over, (org[0], org[1] - 64), "YOU ARE HERE", "big", 44, GOLD, stroke=6, alpha=here)

        # every arrival hits: a flash and a shake, stronger at every step
        flash = shake = 0.0
        ring = None
        for k, h in enumerate(self.hit_times):
            dt = t - h
            if 0 <= dt < 0.4:
                flash = max(flash, (0.30 + 0.06 * k) * max(0.0, 1 - dt / 0.13))
                shake = max(shake, (5 + 3.0 * k) * math.exp(-dt / 0.09))
            came = next(s for s in sc.steps if s.id == tl.moves[k - 1]["id"]) if k else None
            if came is not None and came.kind == "body" and 0 <= dt < 0.7:      # hint: a ring of light leaves it
                u = dt / 0.7
                at_xy = scr(sc.x[came.id], 0.0)
                ring = {"xy": [at_xy[0], at_xy[1]], "d": float(came.km) * p * (1.0 + 1.3 * (1 - (1 - u) ** 3)),
                        "a": 0.85 * (1 - u) ** 2}
        shift = [int(round(shake * math.sin(t * 97))), int(round(shake * math.cos(t * 131)))] if shake > 0.4 else [0, 0]

        hud: list[dict[str, Any]] = []
        leaving = 1 - _smooth(t, tl.back[0], tl.back[0] + 0.2) if tl.back else 1.0
        show = _smooth(t, self.hud_from, self.hud_from + 0.25) * leaving
        level, lit_at = -1, 0.0
        for lv in tl.levels:
            if t >= lv["t"]:
                level, lit_at = lv["level"], lv["t"]
        top = tl.top_at is not None and t >= tl.top_at
        if top:
            lit_at = max(lit_at, float(tl.top_at))
        n_chips = len(tl.chips)
        if show > 0.02 and n_chips:
            gap, cy, ch = 8, 362, 58
            cw = (840 - gap * (n_chips - 1)) / n_chips
            for i, name in enumerate(tl.chips):
                x0 = 48 + i * (cw + gap)
                on, newest = i <= level, i == level
                amp = 0.035 if top else 0.28      # at the top every chip pulses together: keep them apart
                k = 1.0 + (amp * math.exp(-(t - lit_at) / 0.12) if on and (newest or top) and t >= lit_at else 0.0)
                ww, hh = cw * k, ch * k
                box = [x0 + cw / 2 - ww / 2, cy - hh / 2, x0 + cw / 2 + ww / 2, cy + hh / 2]
                if on:
                    hot = bool(top or newest and t - lit_at < 0.5)
                    hud.append({"op": "rrect", "box": box, "r": 12, "fill": [*(ORANGE if hot else GOLD), int(255 * show)],
                                "line": None, "w": 1, "glow": 1.0 if hot else 0.0})
                    text(hud, (x0 + cw / 2, cy), name, "big", self._size(name, FONT_BIG, int(27 * k), int(ww - 14)),
                         (0, 0, 0), alpha=show)
                else:
                    hud.append({"op": "rrect", "box": box, "r": 12, "fill": [0, 0, 0, int(150 * show)],
                                "line": [255, 255, 255, int(90 * show)], "w": 2})
                    text(hud, (x0 + cw / 2, cy), name, "big", self._size(name, FONT_BIG, 27, int(cw - 14)),
                         (150, 150, 150), alpha=show)
        glitch = any(a <= t < b for a, b in tl.glitches)
        cur = None
        for i, n in enumerate(tl.numbers):
            nxt = tl.numbers[i + 1]["t"] if i + 1 < len(tl.numbers) else tl.end + 9
            if n["t"] <= t < nxt:
                cur = (n, nxt)
        if fill_now is not None and show > 0.02:      # the running count has the stage to itself
            u = _smooth(t, fill_now["start"], fill_now["end"]) ** 2
            unit = 10 ** max(0, int(math.floor(math.log10(max(1.0, fill_now["count"])))) - 3)
            shown = int(fill_now["count"] * u / unit) * unit
            full = f"{int(fill_now['count']):,} {fill_now['label']}"
            text(hud, (468, 478), f"{shown:,} {fill_now['label']}", "big", self._size(full, FONT_BIG, 104, 820), GOLD,
                 stroke=9, alpha=show, glow=0.25)
            text(hud, (468, 592), fill_now["note"], "label", self._size(fill_now["note"], FONT_LABEL, 44, 820), WHITE,
                 stroke=5, alpha=show)
        elif cur is not None and show > 0.02:
            n, nxt = cur
            a = min(1.0, (t - n["t"]) / 0.05) * (1 - _smooth(t, nxt - 0.25, nxt - 0.05)) * show
            k = 1 + 0.32 * math.exp(-(t - n["t"]) / 0.09)
            s, col = n["text"], GOLD
            if glitch:
                j = int(t * FPS)
                s = "".join(c if ((j * 31 + q * 17) % 3) else "#" for q, c in enumerate(s))
                col = ORANGE if j % 2 else GOLD
            dx = int(6 * math.sin(t * 190)) if glitch else 0
            text(hud, (468 + dx, 478), s, "big", self._size(s, FONT_BIG, int(118 * k), 820), col, stroke=9, alpha=a,
                 glow=math.exp(-(t - n["t"]) / 0.35))
            text(hud, (468, 592), n["note"], "label", self._size(n["note"], FONT_LABEL, 44, 820), WHITE, stroke=5,
                 alpha=a)
            if glitch:
                line(hud, (48, 478, 888, 478), (*ORANGE, 230), 10)
        if show > 0.02:
            km, label = bar_label(w, sc.units)
            if glitch and int(t * FPS) % 2:
                label = label[:-1] + "#"
            bw = min(km * p, 820.0)
            x0, y0 = 468 - bw / 2, 1110
            line(hud, (x0, y0, x0 + bw, y0), (255, 255, 255, int(235 * show)), 5)
            for x in (x0, x0 + bw):
                line(hud, (x, y0 - 16, x, y0 + 16), (255, 255, 255, int(235 * show)), 5)
            text(hud, (468, y0 - 30), label, "label", 38, WHITE, stroke=4, alpha=show)
        # the snap back burns out, and frame 0 opens on its own hit flash: the seam is hidden
        burn = _smooth(t, tl.end - 0.10, tl.end) if tl.back else 0.0
        before = self.camera(max(0.0, t - 1.0 / FPS))[0]
        return {"t": t, "view": [w, camx, camy], "org": [org[0], org[1]],
                "sky": {"dim": 0.55 * (1 - field_on) + 0.12,
                        "field": field_on * (1 - 0.65 * gal_a) if field_on > 0.01 else 0.0},
                "galaxy": galaxy, "bodies": bodies, "under": under, "over": over,
                "shake": shift, "flash": min(0.7, flash) if flash > 0.01 else 0.0, "hud": hud,
                "white": 0.55 * burn if burn > 0.01 else 0.0,
                "fx": {"speed": abs(lw - math.log10(before)) * FPS, "ring": ring}}

    # -- one frame, as a picture
    def frame(self, t: float):
        from PIL import Image, ImageChops

        st = self.state(t)
        p = W_PX / st["view"][0]
        org, sky = st["org"], st["sky"]

        arr = self.bg.copy()
        for x, y, b in self.bg_stars:
            v = 255 * sky["dim"] * (0.25 + 0.75 * b) * (0.8 + 0.2 * math.sin(t * 2.0 + x))
            arr[y, x] = v
            if b > 0.82:
                arr[y, min(W_PX - 1, x + 1)] = v * 0.6
                arr[min(H_PX - 1, y + 1), x] = v * 0.6
        if self.has_field and sky["field"] > 0.0:
            rpx = 10 ** self.field_l * p
            a = np.clip((rpx - 5) / 22, 0, 1) * np.clip((1500 - rpx) / 400, 0, 1) * sky["field"]
            xs = (org[0] + rpx * np.cos(self.field_t)).astype(int)
            ys = (org[1] + rpx * np.sin(self.field_t)).astype(int)
            ok = (rpx > 5) & (rpx < 1500) & (xs >= 0) & (xs < W_PX - 1) & (ys >= 0) & (ys < H_PX - 1)
            val = (255 * a * (0.3 + 0.7 * self.field_b))[ok]
            xo, yo = xs[ok], ys[ok]
            col = np.stack([val, val * 0.96, val * 0.88], axis=1)
            np.maximum.at(arr, (yo, xo), col)
            big = self.field_b[ok] > 0.45
            np.maximum.at(arr, (yo[big], xo[big] + 1), col[big] * 0.7)
            np.maximum.at(arr, (yo[big] + 1, xo[big]), col[big] * 0.7)
        frame = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

        gal = st["galaxy"]
        if gal is not None:
            img = self.sprites[self.galaxy.id]["image"]
            k = gal["d"] / img.width
            layer = img.transform((W_PX, H_PX), Image.AFFINE, (1 / k, 0, img.width / 2 - gal["xy"][0] / k,
                                                               0, 1 / k, img.height / 2 - gal["xy"][1] / k),
                                  resample=Image.BILINEAR)
            if gal["a"] < 0.999:
                layer.putalpha(layer.getchannel("A").point(lambda v: int(v * gal["a"])))
            frame.alpha_composite(layer)
        self._draw(frame, st["under"])
        for b in st["bodies"]:
            self._sprite(frame, b["id"], b["xy"][0], b["xy"][1], b["d"], alpha=b["a"])
        self._draw(frame, st["over"])

        out = frame.convert("RGB")
        if st["shake"] != [0, 0]:
            out = ImageChops.offset(out, st["shake"][0], st["shake"][1])
        if st["flash"] > 0.0:
            out = Image.blend(out, Image.new("RGB", out.size, WHITE), st["flash"])
        hud = Image.new("RGBA", out.size, (0, 0, 0, 0))
        self._draw(hud, st["hud"])
        out = Image.alpha_composite(out.convert("RGBA"), hud).convert("RGB")
        if st["white"] > 0.0:
            out = Image.blend(out, Image.new("RGB", out.size, WHITE), st["white"])
        return out


def render(painter: Painter, out: Path, *, log: Callable[[str], None] | None = None) -> int:
    """Draw every frame into `out` (H.264, no sound). Returns the number of frames written."""
    n_frames = painter.tl.frames
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                           f"{W_PX}x{H_PX}", "-r", str(FPS), "-i", "-", "-frames:v", str(n_frames), "-c:v", "libx264",
                           "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    try:
        for n in range(n_frames):
            ff.stdin.write(painter.frame(n / FPS).tobytes())
            if log is not None and n % 300 == 0:
                log(f"  frame {n}/{n_frames}")
        ff.stdin.close()
        rc = ff.wait()
    except BaseException:
        ff.kill()
        ff.wait()
        raise
    if rc != 0:
        raise LadderError(f"LADDER_RENDER:ffmpeg exited with {rc}")
    return n_frames


def contact_sheet(final: Path, tl: Timeline, out: Path) -> Path:
    """One still of the finished video 0.45 s after the start and after every arrival: what a reviewer checks."""
    from io import BytesIO

    from PIL import Image

    times = [min(tl.end - 0.05, h + 0.45) for h in [0.0] + tl.hits]
    cols = min(6, len(times))
    rows = (len(times) + cols - 1) // cols
    sheet = Image.new("RGB", (360 * cols, 640 * rows))
    for i, t in enumerate(times):
        jpg = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(final), "-frames:v", "1", "-vf",
                              "scale=360:640", "-f", "image2pipe", "-c:v", "mjpeg", "-"], stdin=subprocess.DEVNULL,
                             capture_output=True, timeout=120, check=True)
        sheet.paste(Image.open(BytesIO(jpg.stdout)), (360 * (i % cols), 640 * (i // cols)))
    sheet.save(out, quality=86)
    return out


# ---- sound: a build-up into every jump, a hit on it, a note for every new magnitude ---------------------------------
def plan_cues(tl: Timeline) -> list:
    """The cue sheet of a ladder (mixer.Cue list):
      frame 0        sub drop (the hook lands with a hit)
      every jump     a whoosh as the zoom starts, its step's riser ENDING on the arrival, a sub drop on it; the
                     riser and the drop get louder at every step
      new magnitude  the step's note, one scale step higher each time; the last rung strikes the highest
      other numbers  a small tick
      a fill         the counter roll, ending on the number it stops at
      unit breaks    two snaps while the old unit's number breaks up, heartbeats around them
      the snap back  a heartbeat on the "you are here" pulse, a whoosh on the way back."""
    from .mixer import GAINS_DB as G, Cue

    cues = [Cue("sfx_sub_drop", 0.02, G["sfx_sub_drop"], "hook")]
    n = len(tl.moves)
    for k, m in enumerate(tl.moves):
        up = k / (n - 1) if n > 1 else 1.0
        at = m["end"] - LADDER_RISER_SEC[k]
        if at >= 0.3:
            cues.append(Cue(ladder_riser_id(k + 1), at, -10.0 + 5.0 * up, f"build-up into jump {k + 1}"))
        cues.append(Cue("sfx_sub_drop", m["end"], -11.0 + 4.5 * up, f"hit of jump {k + 1}"))
        cues.append(Cue("sfx_whoosh_fast", max(0.0, m["start"] - 0.05), G["sfx_whoosh_fast"] - 1.0,
                        f"zoom {k + 1} starts"))
    noted = set()
    for lv in tl.levels:
        if lv["level"] < LADDER_STEPS:
            cues.append(Cue(ladder_note_id(lv["level"] + 1), lv["t"], -12.0 + 0.9 * lv["level"],
                            f"magnitude {lv['level'] + 1}: {tl.chips[lv['level']]}"))
            noted.add(round(lv["t"], 3))
    if tl.top_at is not None and round(tl.top_at, 3) not in noted and len(tl.chips) < LADDER_STEPS:
        cues.append(Cue(ladder_note_id(len(tl.chips) + 1), tl.top_at, -12.0 + 0.9 * len(tl.chips), "the last rung"))
        noted.add(round(tl.top_at, 3))
    for num in tl.numbers:
        if round(num["t"], 3) not in noted and all(abs(num["t"] - h) > 0.15 for h in tl.hits):
            cues.append(Cue("sfx_text_pop", num["t"], G["sfx_text_pop"], f"number: {num['text']}"))
    for f in tl.fills:
        if f["end"] - f["start"] >= LADDER_COUNT_SEC - 0.3:
            cues.append(Cue("sfx_ladder_count", f["end"] - LADDER_COUNT_SEC, -15.0, "the count runs up"))
    for g0, _ in tl.glitches:
        cues += [Cue("sfx_glitch_snap", g0, G["sfx_glitch_snap"], "the unit breaks"),
                 Cue("sfx_glitch_snap", g0 + 0.33, G["sfx_glitch_snap"] - 2.0, "the unit breaks"),
                 Cue("sfx_heartbeat_thump", g0 - 0.65, G["sfx_heartbeat_thump"], "before the new unit"),
                 Cue("sfx_heartbeat_thump", g0 + 0.25, G["sfx_heartbeat_thump"], "before the new unit")]
    if tl.here_at is not None:
        cues.append(Cue("sfx_heartbeat_thump", tl.here_at - 0.05, G["sfx_heartbeat_thump"] + 2.0, "you are here"))
    if tl.back:
        cues.append(Cue("sfx_whoosh_fast", tl.back[0] - 0.05, G["sfx_whoosh_fast"] + 2.0, "the snap back (loop)"))
    return sorted((Cue(c.id, round(max(0.0, c.t), 3), round(c.gain_db, 2), c.why) for c in cues
                   if c.t < tl.end - 0.05), key=lambda c: (c.t, c.id))


def hold_seconds(video: Path, end: float, *, step: float = 0.5) -> dict[str, Any]:
    """How long the picture looks the same, measured on the rendered video: frames every `step` seconds, compared
    with media.look_similarity (the measure QC's VISUAL_HOLD uses on footage). A hold runs from a frame for as long
    as every later frame still looks like it. Only what the file holds is sampled (`end` is capped by its length)."""
    end = min(end, media.duration(video))
    times = [round(k * step, 3) for k in range(int(max(0.0, end - 0.1) / step) + 1)]
    feats = [media.look_features(media.video_band_jpeg(video, t)) for t in times]
    longest, at = 0.0, 0.0
    for i in range(len(feats)):
        j = i
        while j + 1 < len(feats):
            corr, colour = media.look_similarity(feats[i], feats[j + 1])
            if not (corr >= media.SAME_LOOK_CORR and colour >= media.SAME_LOOK_COLOUR):
                break
            j += 1
        if times[j] - times[i] > longest:
            longest, at = times[j] - times[i], times[i]
    return {"longest_hold": round(longest, 2), "from": at, "samples": len(times), "step": step}
