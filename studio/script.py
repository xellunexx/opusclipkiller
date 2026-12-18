"""The script contract the brain writes (studio.script.v2), and its validator.

v2 (evidence gate v3, 2026-12-04): the writer never types a number. Values reach a viewer only through
placeholders the CLI expands: {d:<visual id>.<field>} from the BLS series a visual draws, and
{q:<fact id>|<clause>} copied from a fact's verbatim page quote. Raw length caps here only bound parsing; every
viewer-facing limit is checked on the EXPANDED text by studio.evidence."""

from __future__ import annotations

import hashlib
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, field_validator, model_validator

from .rights import endorsement_hits

# Narration length is estimated from the PHONEMES the voice front end (misaki G2P, the one Kokoro uses) produces, so
# '$1.20' and 'June 2019' count as what is spoken. Least-squares fit on the 4 distinct narrations rendered so far
# (am_michael, speed 1.1; tests/fixtures/voice_lengths.json): 0.0715 s per phoneme, worst error 7.0%. The written-
# word estimate (2.65 words/s, measured 2026-12-03 on a text with few digits) said 54.3 s where Kokoro spoke 67.8 s.
SEC_PER_PHONEME = 0.0715
EST_ERR = 0.08            # the gate allows for the worst measured error (7.0%) plus a margin
WORDS_PER_SEC = 2.65      # kept for the written-word log line only
MIN_SEC, MAX_SEC = 25.0, 62.0
TOPIC_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ID_PATTERN = r"^[a-z][a-z0-9_]{0,23}$"
YM_RE = r"^\d{4}-(0[1-9]|1[0-2])$"
WORD_RE = re.compile(r"[A-Za-z0-9]")
MAX_DESC_BYTES = 4900  # YouTube allows 5000; publish.build_snippet refuses above this
SCHEMA_VERSION = "studio.script.v2"
BLUEPRINT_IDS = (
    "mechanism_to_extreme",
    "unit_breaker_scale",
    "detective_false_lead",
    "thought_experiment_swap",
    "time_capsule_journey",
)
BlueprintId = Literal[
    "mechanism_to_extreme",
    "unit_breaker_scale",
    "detective_false_lead",
    "thought_experiment_swap",
    "time_capsule_journey",
]
BeatRole = Literal["hook", "setup", "twist", "mechanism", "escalation", "climax", "payoff", "loop"]


def _words(v: str, what: str) -> str:
    """Text must carry at least one word (text of spaces crashed the card drawer and the beat timer)."""
    if v is not None and not WORD_RE.search(v):
        raise ValueError(f"{what} must contain at least one word")
    return v


class Mark(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str = Field(pattern=YM_RE)
    text: str = Field(min_length=2, max_length=24)

    @field_validator("text")
    @classmethod
    def _t(cls, v: str) -> str:
        return _words(v, "mark text")


class Visual(BaseModel):
    """Code-drawn visual for the original channel. Every plotted number comes from the BLS series itself.
    A visual may only carry the fields its drawing shows."""
    model_config = ConfigDict(extra="forbid")
    type: Literal["counter", "line", "compare", "card"]
    id: str | None = Field(default=None, pattern=ID_PATTERN)
    series: str | None = Field(default=None, pattern=r"^[A-Z0-9]{8,30}$")
    label: str | None = Field(default=None, max_length=90)
    from_date: str | None = Field(default=None, pattern=YM_RE)
    to_date: str | None = Field(default=None, pattern=YM_RE)
    marks: list[Mark] = Field(default_factory=list, max_length=3)
    text: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _shape(self):
        if self.type == "card":
            if not self.text or not WORD_RE.search(self.text):
                raise ValueError("card needs text")
            if self.id or self.series or self.label or self.from_date or self.to_date or self.marks:
                raise ValueError("a card draws only its text: no id, series, label, dates or marks")
            return self
        if not (self.id and self.series and self.label and self.from_date and self.to_date):
            raise ValueError(f"{self.type} needs id, series, label, from_date and to_date")
        _words(self.label, "label")
        if self.text is not None:
            raise ValueError(f"a {self.type} has no card text")
        if self.from_date >= self.to_date:
            raise ValueError("from_date must be before to_date")
        if self.type in ("counter", "compare") and self.marks:
            raise ValueError(f"a {self.type} draws no marks; use a line for dated marks")
        for m in self.marks:
            if not self.from_date <= m.date <= self.to_date:
                raise ValueError(f"mark {m.date} is outside {self.from_date}..{self.to_date}, so it is never drawn")
        return self


class Listen(BaseModel):
    """A pause after the beat: the voice stops for `sec` seconds, a studio sound (`sound`, a pack sfx id) plays in it
    and `label` sits on screen. The label holds no digits: a number on screen must be a quoted clause of a beat."""
    model_config = ConfigDict(extra="forbid")
    sound: str
    sec: float = Field(ge=1.0, le=3.0)
    label: str = Field(min_length=3, max_length=48)

    @model_validator(mode="after")
    def _known(self):
        from .sfxsynth import PACK

        meta = PACK.get(self.sound)
        if meta is None or meta["kind"] != "sfx":
            raise ValueError(f"listen.sound {self.sound!r} is not a studio sound effect (studio/sfxsynth.py PACK)")
        if self.sec < float(meta.get("sec", 0.0)):
            raise ValueError(f"listen.sec {self.sec} is shorter than the sound ({meta['sec']} s)")
        if any(c.isdigit() for c in self.label):
            raise ValueError("listen.label may not hold digits: say the number in the beat, as a quote")
        return self


class Beat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=3, max_length=1200)
    footage: str | None = Field(default=None, min_length=2, description="footage search query (mode_b)")
    clip: str | None = Field(default=None, description="the operator's own vertical video file for this beat; the "
                                                         "footage query covers what the clip does not (mode_b)")
    visual: Visual | None = Field(default=None, description="code-drawn visual (original channel)")
    # What the beat does in the story. Optional on standard scripts; deep_70s requires two-wave twist + climax roles.
    role: BeatRole | None = None
    insert: SceneInsert | None = Field(default=None, description="Phase-2 Hybrid HyperFrames insert span (mode_b)")
    listen: Listen | None = Field(default=None, description="a pause after the beat with a sound and a note")

    @field_validator("text")
    @classmethod
    def _t(cls, v: str) -> str:
        return _words(v, "beat text")

    @model_validator(mode="after")
    def _one_source(self):
        if (self.footage is None) == (self.visual is None):
            raise ValueError("each beat needs exactly one of footage or visual")
        if self.clip is not None and self.footage is None:
            raise ValueError("clip needs a footage query too: it covers the time the clip does not")
        if self.clip is not None and not Path(self.clip).is_file():
            raise ValueError(f"clip file not found: {self.clip}")
        return self


class Fact(BaseModel):
    """A verbatim quote of 1-3 whole sentences of one prose block of the page at source_url."""
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=ID_PATTERN)
    quote: str = Field(min_length=10, max_length=700)
    source_url: HttpUrl

    @field_validator("quote")
    @classmethod
    def _q(cls, v: str) -> str:
        n = len(v.split())
        if not 3 <= n <= 80:
            raise ValueError(f"quote must be 3-80 words, got {n}")
        return v


class Compare(BaseModel):
    """mode_b scale picture the pipeline draws (review of 2026-12-04: "nothing in the video shows a sugar cube next to
    a mountain"): a small thing on one pan of a balance, a big thing on the other, and one figure above them. Shown
    over the first seconds and over the closing line. The figure is a {q:<fact id>|<excerpt>} of a clause spoken in
    beat 1 and the labels are words spoken in beat 1; studio.scale checks both, so it says nothing the voice and
    the evidence gate have not already said."""
    model_config = ConfigDict(extra="forbid")
    small: Literal["cube", "sphere"]
    small_label: str = Field(min_length=2, max_length=24)
    big: Literal["mountain", "city"]
    big_label: str = Field(min_length=2, max_length=24)
    figure: str = Field(min_length=5, max_length=120)

    @field_validator("small_label", "big_label")
    @classmethod
    def _l(cls, v: str) -> str:
        if not re.fullmatch(r"[A-Za-z][A-Za-z' -]*", v):
            raise ValueError("labels are plain words")
        return v


PLAIN_WORDS_RE = re.compile(r"[A-Za-z][A-Za-z' ,-]*")


SILHOUETTES = ("ant", "dog", "baby", "adult", "elephant", "truck", "whale", "ship")


class Rung(BaseModel):
    """One rung of a zoom-out ladder (studio.ladder). The script types no size: `figure` is a piece of the fact's
    verbatim quote (a number and its unit, "1.4 million kilometers") that the voice also speaks, and the pipeline
    reads the size out of it.
      body    an object `figure` wide (kilometres, or "N times" the body named by `of`), shown side by side with the
              bodies before it. `picture`: a NASA Image and Video Library id of a photo of the whole disc on black;
              without one the pipeline draws it (`draw`, `tint`) and tags it as an illustration.
      fill    a count ("1.3 million Earths") of the body named by `of`, poured into the last body.
      orbit   something `figure` away from the last body: a ring and a labelled dot.
      ruler   a length drawn as a ruler. `defines` names the unit it is ("light-year"), for later rungs in that unit.
      star    a labelled point `figure` away.
      galaxy  a disc `figure` across with the last body inside it; the last rung unless structures follow it.
      structure  a length `figure` long drawn as a thin arc or wall (the Giant Arc); may follow a galaxy.
    `on`: the spoken word the zoom arrives on (default: the figure's number). A figure the voice does not speak is
    shown only, and then `on` is required.
    `draw`: "cloud" draws a structure as a crowd of galaxy dots, not an arc (a group, a supercluster);
    "grid" is the Planck-length card; a name in SILHOUETTES is a drawn side-view silhouette (ILLUSTRATION).
    `inset`: a NASA Image and Video Library id shown as an inset during a structure's or galaxy's story.
    `measure`: "radius" when the quoted figure is a body's radius: it is drawn twice as wide (the quote must say so).
    `map`: a structure drawn from a real galaxy map shipped in studio/ladder_maps ("sdss_equatorial"): it stands where
    the map puts it (a cloud centred on us, a wall at its measured distance) and its dots are real galaxies."""
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=ID_PATTERN)
    kind: Literal["body", "fill", "orbit", "ruler", "star", "galaxy", "structure"]
    label: str = Field(min_length=2, max_length=24)
    fact: str = Field(pattern=ID_PATTERN)
    figure: str = Field(min_length=3, max_length=60)
    note: str = Field(min_length=2, max_length=34)
    of: str | None = Field(default=None, pattern=ID_PATTERN)
    on: str | None = Field(default=None, min_length=1, max_length=24)
    picture: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,79}$")
    draw: Literal["banded", "plain", "black_hole", "pulsar", "star", "ringed", "grid",
                  "ant", "dog", "baby", "adult", "elephant", "truck", "whale", "ship", "cloud"] = "plain"
    tint: Literal["tan", "blue", "red", "grey", "gold"] = "tan"
    defines: str | None = Field(default=None, min_length=2, max_length=20)
    inset: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,79}$")
    measure: Literal["across", "radius"] = "across"
    map: str | None = Field(default=None, pattern=r"^[a-z0-9_]{2,40}$")

    @model_validator(mode="after")
    def _inset_on_giants(self):
        if self.map is not None and self.kind != "structure":
            raise ValueError("map: a real galaxy map belongs to a structure rung, not to a " + self.kind)
        if self.inset is not None and self.kind not in ("structure", "galaxy"):
            raise ValueError("an inset belongs to a structure or galaxy rung (its story), not to a " + self.kind)
        if self.draw == "cloud" and self.kind != "structure":
            raise ValueError("draw: cloud is a structure drawn as dots, not a " + self.kind)
        return self

    @field_validator("label", "note", "defines")
    @classmethod
    def _plain(cls, v: str | None) -> str | None:
        if v is not None and not PLAIN_WORDS_RE.fullmatch(v):
            raise ValueError("labels, notes and unit names are plain words (no digits)")
        return v


class HfScaleInsert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["hf_scale"]
    insert_id: str = Field(pattern=ID_PATTERN)
    rungs: list[Rung] = Field(min_length=2, max_length=8)
    ebbinghaus_swarm: bool = False


class HfCompareInsert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["hf_compare"]
    insert_id: str = Field(pattern=ID_PATTERN)
    compare: Compare


class HfDiagramInsert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["hf_diagram"]
    insert_id: str = Field(pattern=ID_PATTERN)
    diagram: Literal["magnetic_snap", "gravity_well", "light_delay", "shield_impact"]
    fact: str = Field(pattern=ID_PATTERN)
    figures: list[str] = Field(min_length=1, max_length=3)
    labels: list[str] = Field(min_length=1, max_length=4)

    @field_validator("labels")
    @classmethod
    def _plain_labels(cls, vals: list[str]) -> list[str]:
        for v in vals:
            if not (2 <= len(v) <= 24 and PLAIN_WORDS_RE.fullmatch(v)):
                raise ValueError("diagram labels must be 2-24 plain letters/spaces (no digits)")
        return vals


SceneInsert = Annotated[HfScaleInsert | HfCompareInsert | HfDiagramInsert, Field(discriminator="kind")]
Beat.model_rebuild()


class HomeStop(BaseModel):
    """A rung the way home stops on: the camera lands on its view on the spoken word `on`."""
    model_config = ConfigDict(extra="forbid")
    rung: str = Field(pattern=ID_PATTERN)
    on: str = Field(min_length=1, max_length=24)


class Ladder(BaseModel):
    """mode_b zoom-out (the scale prototype of 2026-12-14): one continuous pull-back through the rungs, each drawn at
    its true size or distance. studio.ladder checks every figure against its fact and the narration, draws the
    picture, and plans the build-up and the hit of every jump."""
    model_config = ConfigDict(extra="forbid")
    rungs: list[Rung] = Field(min_length=4, max_length=20)
    # "dive": the camera pushes in from frame 0 through a drawn atom (no size, not a rung) onto rung 1, the Planck grid
    # card, landing on its `on` word; the climb starts at the next rung (operator O1(a), clinic round 8).
    # "drift" (operator 2026-12-18): the camera pulls back from a close view of rung 1 from frame 0, landing on rung 1's
    # usual framing as its number is spoken, so an opening that talks before the climb never shows a still picture
    opening: Literal["dive", "drift"] | None = None
    # the spoken word the camera starts home on: it turns back to YOU ARE HERE, then descends through the whole ladder
    # to the first frame, so the loop closes on the hook (operator, 2026-12-18); without it, a 0.5 s snap back
    home_on: str | None = Field(default=None, min_length=1, max_length=24)
    # the rungs the descent stops on, smallest last, each landing on its spoken word (the voice names what is shown)
    home_stops: list[HomeStop] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def _unique(self):
        ids = [r.id for r in self.rungs]
        dup = sorted({x for x in ids if ids.count(x) > 1})
        if dup:
            raise ValueError(f"rung ids must be unique: {dup}")
        if self.home_stops and not self.home_on:
            raise ValueError("home_stops are stops on the way home: set home_on, the word the camera turns home on")
        if self.opening == "dive" and (self.rungs[0].draw != "grid" or not self.rungs[0].on):
            raise ValueError("opening 'dive' lands on rung 1: it must be the grid card (draw 'grid') with an `on` word")
        return self


class FlightScene(BaseModel):
    """One scene of a flight path (studio.flight, which says what each kind draws). It starts with its beat, or on the
    spoken word `on` of that beat. `labels` are plain words; `years` are pieces of the quote of `fact`, spoken in the
    scene (history only)."""
    model_config = ConfigDict(extra="forbid")
    kind: Literal["silence", "route", "signal", "bubble", "relay", "history", "return"]
    beat: int = Field(ge=1, le=14)
    on: str | None = Field(default=None, min_length=1, max_length=24)
    labels: list[str] = Field(default_factory=list, max_length=2)
    fact: str | None = Field(default=None, pattern=ID_PATTERN)
    years: list[str] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def _fits(self):
        for v in self.labels:
            if not (2 <= len(v) <= 18 and PLAIN_WORDS_RE.fullmatch(v)):
                raise ValueError("flight labels are 2-18 letters of plain words (no digits)")
        if any(not re.fullmatch(r"(19|20)\d\d", y) for y in self.years):
            raise ValueError("years are four digits")
        if (self.kind == "history") != bool(self.years) or bool(self.years) != (self.fact is not None):
            raise ValueError("a history scene, and only it, names its years and the fact that quotes them")
        return self


class Flight(BaseModel):
    """mode_b flight path: a spacecraft's real route and its radio signal, drawn by studio.flight."""
    model_config = ConfigDict(extra="forbid")
    craft: Literal["voyager-1"]
    scenes: list[FlightScene] = Field(min_length=4, max_length=12)


class IdeaOpening(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lens: str
    text: str = Field(min_length=8, max_length=160)


class Idea(BaseModel):
    """Why this Short exists (studio.ideas). Never spoken and never shown."""
    model_config = ConfigDict(extra="forbid")
    lens: str
    levers: list[str] = Field(min_length=2, max_length=3)
    viewer: str = Field(min_length=8, max_length=160, description="who stops for this, and why them")
    promise: str = Field(min_length=8, max_length=160, description="what the first second promises")
    payoff: str = Field(min_length=8, max_length=200, description="what keeps that promise")
    openings: list[IdeaOpening] = Field(min_length=1, max_length=12)
    chosen: int = Field(ge=0)

    @model_validator(mode="after")
    def _chosen(self):
        if self.chosen >= len(self.openings):
            raise ValueError("chosen must be the index of one of the openings")
        if len(set(self.levers)) != len(self.levers):
            raise ValueError("levers must be different")
        return self

    @property
    def chosen_text(self) -> str:
        return self.openings[self.chosen].text


class Script(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["studio.script.v2"]
    channel: str
    duration_mode: Literal["standard", "deep_70s"] = "standard"
    ending_arm: Literal["loop", "closed"] | None = None  # loop-ending experiment (studio/ending.py)
    # operator 2026-12-18: no voice is heard (music, effects and the picture's own text); the narration is still
    # synthesized, as the clock the pictures run on (narration.txt keeps it)
    silent: bool = False
    # operator 2026-12-18: the mood of the music bed, chosen for the story; None = the channel's music_mood
    music_mood: Literal["cosmic", "mystery", "tension", "wonder"] | None = None
    # operator 2026-12-18: a script may name its own narrator (e.g. a female version); None = the channel voice
    voice: str | None = None
    # operator 2026-12-18: a recorded narration (a path) the render uses as it is, instead of synthesizing one
    voice_take: str | None = None
    blueprint_id: BlueprintId | None = None
    topic_key: str
    title: str = Field(min_length=10, max_length=300)
    hook_text: str = Field(min_length=2, max_length=120, description="on-screen text for the first seconds")
    # operator 2026-12-18: a question with two real next topics, on screen for the last seconds, the description's
    # first line and the channel's first comment: it turns a watcher into a voter
    ask: str | None = Field(default=None, min_length=2, max_length=120)
    beats: list[Beat] = Field(min_length=4, max_length=14)
    facts: list[Fact] = Field(default_factory=list, max_length=24)
    description: str = Field(min_length=20, max_length=4500)
    tags: list[str] = Field(default_factory=list, max_length=15)
    compare: Compare | None = Field(default=None, description="scale picture drawn by the pipeline (mode_b only)")
    ladder: Ladder | None = Field(default=None, description="zoom-out ladder drawn by the pipeline (mode_b only)")
    flight: Flight | None = Field(default=None, description="flight path drawn by the pipeline (mode_b only)")
    idea: Idea | None = Field(default=None, description="lens, levers and rejected openings (studio.ideas)")

    @field_validator("topic_key")
    @classmethod
    def _topic(cls, v: str) -> str:
        if not TOPIC_RE.match(v):
            raise ValueError("topic_key must be kebab-case a-z0-9")
        return v

    @field_validator("title", "hook_text", "description", "ask")
    @classmethod
    def _text(cls, v: str | None) -> str | None:
        return v if v is None else _words(v, "text")

    @model_validator(mode="after")
    def _ids(self):
        vids = [b.visual.id for b in self.beats if b.visual is not None and b.visual.id]
        fids = [f.id for f in self.facts]
        dup = {x for x in vids + fids if (vids + fids).count(x) > 1}
        if dup:
            raise ValueError(f"ids must be unique across visuals and facts: {sorted(dup)}")
        if self.beats and self.beats[-1].listen is not None:
            raise ValueError("the last beat cannot hold a listen pause: the Short would end in silence")
        return self

    @property
    def narration(self) -> str:
        return " ".join(b.text.strip() for b in self.beats)


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", text))


@lru_cache(maxsize=1)
def _g2p():
    from misaki import en

    return en.G2P(trf=False, british=False, fallback=None)


def phoneme_count(text: str) -> int:
    ps, _ = _g2p()(text)
    return len(re.sub(r"\s", "", ps))


def estimate_seconds(text: str) -> float:
    """Seconds Kokoro will take to speak `text` (see SEC_PER_PHONEME; error up to EST_ERR)."""
    return phoneme_count(text) * SEC_PER_PHONEME if text.strip() else 0.0


CAL_SPEED = 1.1          # the voice speed SEC_PER_PHONEME was measured at
# Measured 2026-12-13 on the Sun script (6 beats, 86 words, am_michael): whole-script speech at 1.1 took 32.50 s
# (estimate 32.39 s); beat by beat with the dead air cut it took 28.72 s at 1.1 and 28.07 s at 1.15. Kokoro's speed
# is not linear in the spoken length (4.5% more speed gave 2.3% less time), hence the square root. Two speeds of
# one script: the estimate's own error band (EST_ERR) still applies on top.
VO_CHAIN_PACE = 0.887
# deep_70s keeps Kokoro's own sentence and comma pauses (voice.DEEP70S_GAP_MAX_SEC) that SEC_PER_PHONEME's dead-air
# calibration cut to 0.09 s. Measured 2026-12-16 on three 70 s takes (two scripts, speed 0.93 and 1.05): spoken
# length without the beat gaps = 1.17-1.18 x the speech estimate.
DEEP70S_PAUSE_FACTOR = 1.18
ELEVENLABS_VO_PACE = 0.845


def pace(speed: float, vo_chain: bool, *, tts_engine: str = "kokoro", deep_70s: bool = False) -> float:
    """Factor on estimate_seconds for within-beat speech."""
    if not vo_chain:
        return 1.0
    if tts_engine == "elevenlabs":
        return ELEVENLABS_VO_PACE * (1.05 / speed) ** 0.5
    return VO_CHAIN_PACE * (CAL_SPEED / speed) ** 0.5


def total_estimated_seconds(script: Any, pace_val: float) -> float:
    """Whole-script spoken estimate including extra documentary breathing gaps between `deep_70s` beats."""
    text = getattr(script, "narration", None) or " ".join(b.text.strip() for b in (getattr(script, "beats", ()) or ()))
    base = estimate_seconds(text) * pace_val
    holds = beat_holds(script)
    if getattr(script, "duration_mode", "standard") == "deep_70s":
        from .voice import beat_gaps  # the same gaps the voice puts between beats

        roles = [getattr(b, "role", None) for b in (getattr(script, "beats", ()) or ())]
        twist = roles.index("twist") if "twist" in roles else None
        climax = roles.index("climax") if "climax" in roles else None
        return base * DEEP70S_PAUSE_FACTOR + sum(beat_gaps(len(roles), twist, climax=climax, deep_70s=True,
                                                           holds=holds))
    return base + sum(holds)


def beat_holds(script: Any) -> list[float]:
    """Seconds of listen pause after each beat (0.0 where there is none)."""
    return [float(b.listen.sec) if getattr(b, "listen", None) is not None else 0.0
            for b in (getattr(script, "beats", ()) or ())]


def duration_bounds(script: Any, ch: Any = None) -> tuple[float, float]:
    """Allowed [min_sec, max_sec] spoken duration for `script` (`deep_70s` vs legacy `standard`)."""
    if getattr(script, "duration_mode", "standard") == "deep_70s":
        d70 = getattr(ch, "deep_70s", None) if ch is not None else None
        if d70 is not None:
            return float(d70.min_sec), float(d70.max_sec)
        return 58.0, 78.0
    return MIN_SEC, MAX_SEC


def length_problems(est: float, *, min_sec: float = MIN_SEC, max_sec: float = MAX_SEC, words: int | None = None) -> list[str]:
    """Refuse an estimate whose error band reaches outside [min_sec, max_sec]: a render that fails QC on length wastes
    the whole picture step (measured 2026-12-04). With the script's word count the fix names a word target measured
    on that script's own pace: the same word count is 77 s for one topic and 66 s for another (numbers, long words)."""
    lo, hi = min_sec / (1 - EST_ERR), max_sec / (1 + EST_ERR)
    if lo <= est <= hi:
        return []
    fix = f"cut about {math.ceil(est - hi)} s of narration" if est > hi else f"add about {math.ceil(lo - est)} s of narration"
    if words and est > 0:
        fix += (f": this script is {words} spoken words at {est:.1f} s, so write about {round(words * (lo + hi) / 2 / est)} "
                "spoken words (measured on this script; a number is read as several words)")
    return [f"NARRATION_LENGTH:{est:.1f}s estimated, allowed {lo:.1f}-{hi:.1f}s | fix: {fix}"]


def word_budget(sample_text: str, pace_val: float, roles: list, min_sec: float, max_sec: float) -> tuple[int, int]:
    """Spoken words that fit the deep_70s window under this gate's own model: the seconds per word of `sample_text`
    (the channel's own 70 s scripts) as total_estimated_seconds counts them, after the beat gaps. A word budget written
    by hand went stale when the model gained DEEP70S_PAUSE_FACTOR (live contest 2026-12-16: 5 of 5 drafts too long)."""
    from .voice import beat_gaps

    n = len(sample_text.split())
    spw = estimate_seconds(sample_text) * pace_val * DEEP70S_PAUSE_FACTOR / n
    twist = roles.index("twist") if "twist" in roles else None
    climax = roles.index("climax") if "climax" in roles else None
    gaps = sum(beat_gaps(len(roles), twist, climax=climax, deep_70s=True))
    lo, hi = min_sec / (1 - EST_ERR), max_sec / (1 + EST_ERR)
    return math.ceil((lo - gaps) / spw), math.floor((hi - gaps) / spw)


def measured_length_problems(audio_s: float, *, min_sec: float = MIN_SEC, max_sec: float = MAX_SEC) -> list[str]:
    """The render's gate on the REAL voice length, checked before any picture is drawn."""
    if min_sec <= audio_s <= max_sec:
        return []
    fix = (f"cut about {math.ceil(audio_s - max_sec)} s" if audio_s > max_sec
           else f"add about {math.ceil(min_sec - audio_s)} s")
    return [f"NARRATION_MEASURED:{audio_s:.1f}s spoken, allowed {min_sec:.0f}-{max_sec:.0f}s | fix: {fix} of narration"]


def load_script(path: Path) -> tuple[Script | None, str, list[str]]:
    """(script, sha256 of the file bytes, problems). Never raises on a bad file: a v1 file or a schema error is a
    SCRIPT_SCHEMA problem the writer can act on, not a traceback."""
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    try:
        return Script.model_validate_json(raw), sha, []
    except ValidationError as exc:
        hint = ""
        try:
            if json.loads(raw).get("schema_version") == "studio.script.v1":
                hint = " | fix: rewrite as studio.script.v2 (placeholders and verbatim quotes; see the brief)"
        except (ValueError, AttributeError):
            pass
        msgs = "; ".join(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()[:6])
        return None, sha, [f"SCRIPT_SCHEMA:{msgs[:400]}{hint}"]


ADVICE_POLITICS = ("you should buy", "you should sell", "invest in", "investment advice", "financial advice",
                   "buy now", "stock tip", "democrat", "republican", "biden", "trump", "harris", "vance",
                   "left-wing", "right-wing", "liberal", "conservative", "election", "vote for")

# Slice 4 retention gates (measured 2026-12-13: Beat-1 cliff at 4.2s on l8LWu_8ww0w & f5maPLp4XdI)
BEAT1_MAX_SEC = 4.2
BEAT1_MAX_WORDS = 14
DEEP70S_BEAT1_PROSE_MAX_SEC = 4.6
DEEP70S_BEAT1_PROSE_MAX_WORDS = 16
DEEP70S_BEAT1_SHOCK_MAX_SEC = 6.8
DEEP70S_BEAT1_SHOCK_MAX_WORDS = 26
LOOP_SEAM_MAX_WORDS = 10
SIGNOFF_PHRASES = (
    "thanks for watching",
    "thank you for watching",
    "subscribe for more",
    "hit subscribe",
    "like and subscribe",
    "see you next time",
    "follow for more",
    "leave a comment",
    "drop a comment",
)


def beat1_punch_problems(script: Script, pace: float = 1.0, *, raw_beat1: str | None = None) -> list[str]:
    """Flag Beat 1 when estimated duration or word count exceeds the hook window.
    On `deep_70s`, allows up to 26 expanded words (5.4s) when Beat 1 embeds a `{q:...}` / numeric magnitude shock
    (re-legalizing l8LWu_8ww0w's 99.25% APV opening), or 16 words (4.5s) for pure free-prose hooks."""
    if not getattr(script, "beats", None):
        return []
    b1 = script.beats[0].text.strip()
    est = estimate_seconds(b1) * pace
    wc = word_count(b1)
    max_sec, max_words = BEAT1_MAX_SEC, BEAT1_MAX_WORDS
    if getattr(script, "duration_mode", "standard") == "deep_70s":
        has_shock = ("{q:" in (raw_beat1 or "")) or bool(re.search(r"\d", b1))
        if has_shock:
            max_sec, max_words = DEEP70S_BEAT1_SHOCK_MAX_SEC, DEEP70S_BEAT1_SHOCK_MAX_WORDS
        else:
            max_sec, max_words = DEEP70S_BEAT1_PROSE_MAX_SEC, DEEP70S_BEAT1_PROSE_MAX_WORDS
    if est > max_sec or wc > max_words:
        return [
            f"BEAT1_TOO_LONG:beat 1 is {est:.1f}s ({wc} words), max {max_sec:.1f}s / {max_words} words "
            f"| fix: cut beat 1 to <= {max_words} words (<= {max_sec:.1f}s) before the retention cliff"
        ]
    return []


def ends_closed(text: str) -> bool:
    """The text ends as a whole sentence: . ! or ? (quotes and brackets after it allowed), never a trailing "..." or
    "…", which hand the thought to the next line."""
    t = re.sub(r"[\"'”’)\]]+$", "", text.strip())
    return bool(re.search(r"[.!?]$", t)) and not t.endswith("..")


def duration_mode_problems(script: Script, ch: Any, *, kind: str) -> list[str]:
    """A mode_b channel with 70 s mode on makes 70 s Shorts: a standard (28-38 s) script is refused."""
    d70 = getattr(ch, "deep_70s", None)
    if kind != "mode_b" or d70 is None or not d70.enabled or getattr(script, "duration_mode", "standard") == "deep_70s":
        return []
    return [f"DURATION_MODE:{script.duration_mode} | fix: this channel makes {d70.target_sec[0]:.0f}-"
            f"{d70.target_sec[1]:.0f} s Shorts; set \"duration_mode\": \"deep_70s\" (8-14 beats, a twist and a climax)"]


def fragment_problems(script: Script) -> list[str]:
    """The Short's last line ends as a whole sentence (operator 2026-12-16: never leave a half sentence hanging)."""
    last = script.beats[-1].text.strip() if getattr(script, "beats", None) else ""
    if not last or ends_closed(last):
        return []
    return [f"LOOP_FRAGMENT:the Short ends mid-sentence ({last[-40:]!r}) | fix: end on a complete sentence that "
            "echoes a key word of beat 1"]


LOOP_TAIL_MAX_WORDS = 8  # loop-ending experiment (2026-12-17): the open clause that leads back into line 1


def loop_tail_problems(script: Script) -> list[str]:
    """A LOOP Short (ending_arm="loop") ends on a short open clause, "..." or "…", that leads back into line 1."""
    from .ending import seam

    last = script.beats[-1].text.strip() if getattr(script, "beats", None) else ""
    if seam([b.text for b in script.beats] if last else []) is None:
        return [f"LOOP_TAIL:this loop Short ends closed ({last[-40:]!r}) | fix: end on an open clause of <= "
                f"{LOOP_TAIL_MAX_WORDS} words with '…' that reads, with line 1, as one sentence "
                "(\"...a single dot. Because…\" + \"This is everything you have ever known.\")"]
    clause = re.split(r"(?<=[.!?])\s+", re.sub(r"(?:\.\.\.|…)\s*$", "", last).strip())[-1]
    wc = word_count(clause)
    if wc > LOOP_TAIL_MAX_WORDS:
        return [f"LOOP_TAIL:the open clause is {wc} words, max {LOOP_TAIL_MAX_WORDS} | fix: cut it to a short "
                "lead-in like 'Because…' or 'Until…' that flows into line 1"]
    return []


def loop_seam_problems(script: Script) -> list[str]:
    """Flag sign-off phrases or long closing sentences (> 10 words) on the final beat to preserve seamless loops."""
    if not getattr(script, "beats", None):
        return []
    last = script.beats[-1].text.strip()
    low = last.lower()
    probs: list[str] = []
    for phrase in SIGNOFF_PHRASES:
        if re.search(rf"\b{re.escape(phrase)}\b", low):
            probs.append(
                f"LOOP_SEAM_SIGNOFF:{phrase} | fix: remove sign-off and end with a <= {LOOP_SEAM_MAX_WORDS}-word loop trigger"
            )
    parts = [p.strip() for p in re.split(r"[.!?]+", last) if p.strip()]
    ending = parts[-1] if parts else last
    wc = word_count(ending)
    if wc > LOOP_SEAM_MAX_WORDS:
        probs.append(
            f"LOOP_SEAM_TOO_LONG:ending sentence is {wc} words, max {LOOP_SEAM_MAX_WORDS} "
            f"| fix: end with a punchy <= {LOOP_SEAM_MAX_WORDS}-word loop trigger or curiosity line"
        )
    return probs


def _insert_problems(script: Any, kind: str, *, raw_script: Any = None) -> list[str]:
    from .sources import norm

    probs: list[str] = []
    beats = getattr(script, "beats", None) or []
    raw_beats = getattr(raw_script, "beats", None) or []
    if any(getattr(b, "insert", None) is not None for b in beats) and kind != "mode_b":
        return ["INSERT_IS_MODE_B_ONLY"]
    facts_by_id = {f.id: norm(f.quote)[0] for f in (getattr(script, "facts", None) or [])}
    seen_insert_ids: set[str] = set()
    i = 0
    while i < len(beats):
        ins = getattr(beats[i], "insert", None)
        if ins is None:
            i += 1
            continue
        if ins.insert_id in seen_insert_ids:
            probs.append(f"INSERT_NON_CONTIGUOUS:beat[{i + 1}].insert({ins.insert_id})")
        seen_insert_ids.add(ins.insert_id)
        j = i + 1
        while j < len(beats) and getattr(beats[j], "insert", None) is not None and beats[j].insert.insert_id == ins.insert_id:
            if beats[j].insert != ins:
                probs.append(f"INSERT_MISMATCH:beat[{j + 1}].insert({ins.insert_id}) differs from beat[{i + 1}]")
            j += 1
        span_norm = norm(" ".join(b.text for b in beats[i:j]))[0]
        where = f"beat[{i + 1}..{j}].insert({ins.insert_id})"
        if ins.kind == "hf_diagram":
            q_norm = facts_by_id.get(ins.fact)
            if q_norm is None:
                probs.append(f"INSERT_FACT_UNKNOWN:{where}:{ins.fact}")
            else:
                for fig in ins.figures:
                    fn = norm(fig)[0]
                    if not fn or fn not in q_norm:
                        probs.append(f"INSERT_FIGURE_NOT_IN_QUOTE:{where}:{fig!r}")
                    elif fn not in span_norm:
                        probs.append(f"INSERT_FIGURE_NOT_SPOKEN:{where}:{fig!r}")
        elif ins.kind == "hf_scale":
            seen_rungs: set[str] = set()
            for r in ins.rungs:
                if r.id in seen_rungs:
                    probs.append(f"INSERT_DUPLICATE_RUNG:{where}:{r.id}")
                seen_rungs.add(r.id)
                q_norm = facts_by_id.get(r.fact)
                if q_norm is None:
                    probs.append(f"INSERT_FACT_UNKNOWN:{where}:{r.fact}")
                else:
                    fn = norm(r.figure)[0]
                    if not fn or fn not in q_norm:
                        probs.append(f"INSERT_FIGURE_NOT_IN_QUOTE:{where}:{r.figure!r}")
                    elif fn not in span_norm:
                        probs.append(f"INSERT_FIGURE_NOT_SPOKEN:{where}:{r.figure!r}")
        elif ins.kind == "hf_compare":
            raw_ins = getattr(raw_beats[i], "insert", None) if i < len(raw_beats) else ins
            raw_fig = getattr(getattr(raw_ins, "compare", None), "figure", "") if raw_ins is not None else ""
            if "{q:" not in str(raw_fig):
                probs.append(f"INSERT_FIGURE_UNQUOTED:{where}:compare.figure must cite {{q:<fact_id>|<excerpt>}}")
            for lbl_name, lbl_val in (("small_label", ins.compare.small_label), ("big_label", ins.compare.big_label)):
                ln = norm(lbl_val)[0]
                if not ln or ln not in span_norm:
                    probs.append(f"INSERT_LABEL_UNSPOKEN:{where}:{lbl_name}={lbl_val!r}")
        i = j
    return probs


def validate(script, *, expected_channel: str, kind: str = "mode_b",
             enforce_beat1_punch: bool = False, pace: float = 1.0,
             ch: Any = None, raw_script: Any = None, new_short: bool = True) -> list[str]:
    """Problems of an EXPANDED script (studio.evidence.expand): lexicons and length run on what the viewer gets.
    `pace` (script.pace): the channel's voice against the one the length estimate was measured on.
    `new_short=False` (recheck of an existing render): the 2026-12-16 format rules for new Shorts are not applied."""
    problems: list[str] = []
    if script.channel != expected_channel:
        problems.append(f"CHANNEL_MISMATCH:{script.channel}!={expected_channel}")
    lad = getattr(script, "ladder", None)
    need = "footage" if kind == "mode_b" else "visual"
    for i, b in enumerate(script.beats, 1):
        if getattr(b, need) is None:
            problems.append(f"BEAT_{i}_NEEDS_{need.upper()}")
    if lad is not None and kind != "mode_b":
        problems.append("LADDER_IS_MODE_B_ONLY")
    if lad is not None and getattr(script, "compare", None) is not None:
        problems.append("LADDER_AND_COMPARE:a script carries one drawn scale picture, not both")
    if kind == "original":
        low = " ".join([script.title, script.narration, script.description]).lower()
        problems += [f"ADVICE_OR_POLITICS:{w}" for w in ADVICE_POLITICS if re.search(rf"\b{re.escape(w)}\b", low)]
    cmp = getattr(script, "compare", None)
    if cmp is not None and kind != "mode_b":
        problems.append("COMPARE_IS_MODE_B_ONLY")
    if getattr(script, "duration_mode", "standard") == "deep_70s":
        if kind != "mode_b":
            problems.append("DEEP70S_IS_MODE_B_ONLY")
        if not (8 <= len(script.beats) <= 14):
            problems.append(f"DEEP70S_BEATS:got {len(script.beats)} beats, need 8-14 for Two-Wave 70s structure")
        twist_idx = next((i for i, b in enumerate(script.beats) if getattr(b, "role", None) == "twist"), None)
        climax_idx = next((i for i, b in enumerate(script.beats) if getattr(b, "role", None) == "climax"), None)
        if (
            twist_idx is None
            or climax_idx is None
            or twist_idx <= 0
            or climax_idx < twist_idx + 2
            or climax_idx >= len(script.beats) - 1
        ):
            problems.append(
                f"DEEP70S_WAVE_ORDER:twist={twist_idx}, climax={climax_idx} | fix: place role='twist' after hook and "
                "role='climax' at least 2 beats after twist and before the final loop beat"
            )
    problems += _insert_problems(script, kind, raw_script=raw_script)
    if new_short:
        problems += duration_mode_problems(script, ch, kind=kind)
    min_s, max_s = duration_bounds(script, ch)
    spoken = getattr(script, "narration", None) or " ".join(b.text for b in script.beats)
    problems += length_problems(total_estimated_seconds(script, pace), min_sec=min_s, max_sec=max_s,
                                words=len(spoken.split()))
    if enforce_beat1_punch:
        raw_b1 = raw_script.beats[0].text if (raw_script is not None and getattr(raw_script, "beats", None)) else None
        problems += beat1_punch_problems(script, pace, raw_beat1=raw_b1)
        problems += loop_seam_problems(script)
        if new_short:
            loop = getattr(script, "ending_arm", None) == "loop"
            problems += loop_tail_problems(script) if loop else fragment_problems(script)
    insert_texts: list[str] = []
    for b in script.beats:
        ins = getattr(b, "insert", None)
        if ins is None:
            continue
        if ins.kind == "hf_diagram":
            insert_texts.extend(ins.labels)
        elif ins.kind == "hf_scale":
            insert_texts.extend(t for r in ins.rungs for t in (r.label, r.note))
        elif ins.kind == "hf_compare":
            insert_texts.extend([ins.compare.small_label, ins.compare.big_label])
    everything = " ".join([script.title, script.hook_text, script.narration, script.description,
                           *([cmp.small_label, cmp.big_label] if cmp is not None else []),
                           *([t for r in lad.rungs for t in (r.label, r.note)] if lad is not None else []),
                           *insert_texts])
    for hit in endorsement_hits(everything):
        problems.append(f"ENDORSEMENT_LEXICON:{hit}")
    return problems
