"""What a writer hands the drawing engine: a film as scenes of items, every one timed to a spoken word.

A film is JSON (see `docs/drawn-films.md` for the vocabulary and a worked example). `compile_film` resolves every
spoken cue against the voice's word timings and fails, naming each one, if a cue was never said.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .clock import Clock, NotSpoken

FORMATS = {"short_9x16": (1080, 1920), "long_16x9": (1920, 1080)}
Kind = Literal["body", "emoji", "text", "card", "row", "swarm", "particles", "shock", "line", "meter", "counter",
               "ring", "darken", "glow", "grid", "source"]
Enter = Literal["pop", "fade", "fly_left", "fly_right", "fly_up", "drop", "slam", "grow", "none"]
Motion = Literal["none", "bob", "spin", "shake", "wobble", "orbit", "across", "fall", "pulse", "drift", "rise"]
RGB = tuple[float, float, float]

# fields each kind must have; everything else is optional
REQUIRED: dict[str, tuple[str, ...]] = {
    "body": ("body",), "emoji": ("ch",), "text": ("text",), "card": ("title", "lines"), "row": ("cells",),
    "swarm": (), "particles": (), "shock": (), "line": ("x2", "y2"), "meter": (), "counter": ("to",),
    "ring": (), "darken": (), "glow": (), "grid": ("cells",), "source": ("text",),
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Line(Strict):
    text: str
    at: str | None = None
    mark: str = "✅"


class Cell(Strict):
    ch: str | None = None
    body: str | dict | None = None
    label: str = ""


class Item(Strict):
    kind: Kind
    at: str | None = None  # a spoken phrase; None = when the scene starts
    delay: float = 0.0
    until: str | None = None  # a spoken phrase after which it leaves; None = with its scene
    x: float | None = None
    y: float | None = None
    enter: Enter = "pop"
    motion: Motion = "none"
    dur: float = 0.6
    size: float | None = None
    rot: float = 0.0
    color: RGB | None = None
    # kind-specific
    body: str | dict | None = None
    spin: float = 0.2
    tilt: float = 0.0
    ch: str | None = None
    flip: bool = False  # emoji: mirrored left to right
    text: str | None = None
    style: Literal["title", "plain", "pill", "stamp", "big"] = "pill"
    bg: RGB | None = None
    title: str | None = None
    lines: list[Line] | None = None
    cells: list[Cell] | None = None
    step: float = 0.15
    cols: int = 2
    n: int = 40
    radius: float = 300
    x2: float | None = None
    y2: float | None = None
    width: float = 18
    level_from: float = 0.0
    level_to: float = 1.0
    frm: float = 0.0
    to: float | None = None
    decimals: int = 0
    prefix: str = ""
    suffix: str = ""
    amount: float = 0.55
    particles: Literal["streaks", "rain", "sideways", "snow", "sparks", "bubbles"] = "streaks"

    @model_validator(mode="after")
    def _has_required(self):
        missing = [f for f in REQUIRED[self.kind] if getattr(self, f) in (None, [], "")]
        if missing:
            raise ValueError(f"{self.kind} needs {missing}")
        return self


class Title(Strict):
    text: str
    sub: str | None = None
    rank: str | None = None
    until: str | None = None  # a spoken phrase after which the title leaves


class Scene(Strict):
    at: str | float  # the first spoken words of the scene, or a time in seconds
    tint: RGB = (0.10, 0.12, 0.30)
    stars: bool = True
    transition: Literal["slide", "fade", "cut"] = "slide"
    title: Title | None = None
    items: list[Item] = Field(default_factory=list)


class Ask(Strict):
    text: str
    sec: float = 4.0


class Film(Strict):
    format: Literal["short_9x16", "long_16x9"] = "short_9x16"
    fps: float = 30.0
    scenes: list[Scene]
    ask: Ask | None = None
    end_pad: float = 1.6
    caption_y: float | None = None
    music: str | None = None  # a file name from the studio's music library; None = the channel's default bed

    @property
    def size(self) -> tuple[int, int]:
        return FORMATS[self.format]

    def texts(self) -> list[str]:
        """Every string the picture can show, captions excluded: what the evidence check reads for numbers."""
        out: list[str] = []
        for sc in self.scenes:
            if sc.title:
                out += [x for x in (sc.title.text, sc.title.sub, sc.title.rank) if x]
            for it in sc.items:
                out += [x for x in (it.text, it.title) if x]
                out += [ln.text for ln in it.lines or []]
                out += [c.label for c in it.cells or [] if c.label]
                if it.kind == "counter":
                    out.append(counter_text(it, 1.0))
        if self.ask:
            out.append(self.ask.text)
        return out

    def cues(self) -> list[str]:
        """Every spoken phrase the film waits for."""
        out = [sc.at for sc in self.scenes if isinstance(sc.at, str)]
        out += [sc.title.until for sc in self.scenes if sc.title and sc.title.until]
        for sc in self.scenes:
            for it in sc.items:
                out += [x for x in (it.at, it.until) if x]
                out += [ln.at for ln in it.lines or [] if ln.at]
        return out


# ---------------------------------------------------------------- compiled: every cue a time
@dataclass
class Cue:
    item: Item
    t0: float
    t1: float | None  # None = leaves with its scene
    line_times: list[float] = field(default_factory=list)


@dataclass
class Shot:
    scene: Scene
    start: float
    end: float  # the next scene's start, or the film's end
    cues: list[Cue]
    title_until: float | None = None


@dataclass
class Compiled:
    film: Film
    clock: Clock
    shots: list[Shot]
    end: float

    def texts(self) -> list[str]:
        return self.film.texts()


def counter_text(it: Item, k: float) -> str:
    v = it.frm + (float(it.to) - it.frm) * k
    return f"{it.prefix}{v:,.{it.decimals}f}{it.suffix}"


def compile_film(film: Film, clock: Clock) -> Compiled:
    errors: list[str] = []
    starts: list[float] = []
    for n, sc in enumerate(film.scenes):
        try:
            t = float(sc.at) if not isinstance(sc.at, str) else clock.at(sc.at, starts[-1] if starts else 0.0)
            starts.append(max(0.0, t - 0.25))  # a cut lands a little before its first word
        except NotSpoken as e:
            errors.append(f"scene {n}: {e.args[0]}")
            starts.append(starts[-1] if starts else 0.0)
    end = clock.end + film.end_pad
    shots = []
    for n, sc in enumerate(film.scenes):
        s0 = starts[n]
        s1 = starts[n + 1] if n + 1 < len(starts) else end
        cues = []
        for k, it in enumerate(sc.items):
            try:
                t0 = (clock.at(it.at, s0) if it.at else s0) + it.delay
                t1 = clock.at(it.until, t0) if it.until else None
                lt = [clock.at(ln.at, s0) if ln.at else t0 + 0.3 * j for j, ln in enumerate(it.lines or [])]
                cues.append(Cue(it, t0, t1, lt))
            except NotSpoken as e:
                errors.append(f"scene {n} item {k} ({it.kind}): {e.args[0]}")
        tu = None
        if sc.title and sc.title.until:
            try:
                tu = clock.at(sc.title.until, s0)
            except NotSpoken as e:
                errors.append(f"scene {n} title: {e.args[0]}")
        shots.append(Shot(sc, s0, s1, cues, tu))
    if errors:
        raise ValueError("cues the voice never says:\n  " + "\n  ".join(errors))
    return Compiled(film, clock, shots, end)


def load(doc: dict[str, Any]) -> Film:
    return Film.model_validate(doc)
