"""mode_b flight path: a spacecraft's real route and its radio signal, drawn scene by scene (2026-12-16).

The route and the planets' places come from JPL Horizons positions (studio/flight_data, scripts/fetch_flight_data.py).
Illustrated, not measured: planet sizes, the round bubble, the craft's drawing, and the signal scenes, which are not
to scale. The script types no number: a year on screen is a piece of a fact's quote that the voice also speaks.

Scenes (script.FlightScene.kind), each starting with its beat or on a spoken word of it:
  silence  the craft's strong signal runs out and only a thin hum is left; a last `silence` scene runs towards the
           first frame of the Short, so the loop closes
  route    the craft leaves Earth and swings past Jupiter and Saturn
  signal   the hum arrives at Earth
  bubble   the view pulls back and the craft leaves the Sun's bubble
  relay    a light goes out to the craft and comes back, at the same speed both ways
  history  the route with the years of the script's fact marked where the craft was
  return   a command goes out and the strong signal comes back
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from . import media
from .ladder import FONTS, narration_tokens

W, H, FPS = 1080, 1920, media.FPS
DATA_DIR = Path(__file__).with_name("flight_data")
TEAL, GOLD, WARM, ICE, RED = (70, 235, 215), (255, 205, 60), (255, 170, 80), (120, 165, 255), (255, 120, 90)
WHITE = (255, 255, 255)
FADE_SEC = 0.28                 # one scene dissolves into the next
MIN_SCENE_SEC = 1.2             # under this a scene is a flicker: the script must leave it more room
MAX_HOLD_SEC = 9.0              # QC: the picture must not look the same for longer (as the zoom-outs)
WORKERS = max(1, min(10, (os.cpu_count() or 2) // 2))
JD_2000 = 2451544.5             # 2000-01-01
CROSSED = {"voyager-1": JD_2000 + 4620}      # 2012-08-25, the day it left the bubble (NASA)
NAMES = {"voyager-1": "Voyager 1"}


class FlightError(RuntimeError):
    """The flight could not be drawn."""


def _year_jd(year: int) -> float:
    """The middle of a year: where the craft was "in 1981"."""
    return JD_2000 + (year - 2000 + 0.5) * 365.25


def _norm(tok: str) -> str:
    return re.sub(r"[^a-z0-9]", "", tok.lower())


# ---- the script's flight, checked and timed ----------------------------------------------------------------------
@dataclass
class Scene:
    kind: str
    i_on: int                                   # narration token the scene starts on
    labels: tuple[str, ...] = ()
    years: tuple[tuple[str, int], ...] = ()     # (year, narration token that speaks it)
    t0: float = 0.0
    t1: float = 0.0
    marks: tuple[tuple[str, float], ...] = ()   # (year, second it appears)
    last: bool = False


def resolve(script, ex) -> tuple[list[Scene], list[str]]:
    """(scenes, problems) of script.flight; ([], []) when the script has none."""
    fl = getattr(script, "flight", None)
    if fl is None:
        return [], []
    from .evidence import NUMBER_WORDS, lemma_forms

    probs: list[str] = []
    if getattr(script, "ladder", None) is not None or getattr(script, "compare", None) is not None:
        probs.append("FLIGHT_TWO_PICTURES:a flight fills the frame | fix: drop `ladder` / `compare`")
    facts = {f.id: " ".join(f.quote.split()) for f in script.facts}
    toks = [_norm(t) for t in narration_tokens(ex, len(script.beats))]
    starts = [0]
    for i in range(1, len(script.beats) + 1):
        starts.append(starts[-1] + len(ex.surfaces[f"beat[{i}].text"].split()))
    out: list[Scene] = []
    for n, s in enumerate(fl.scenes):
        where = f"scene[{n + 1}]={s.kind}"
        if s.beat > len(script.beats):
            probs.append(f"FLIGHT_BEAT:{where}: there is no beat {s.beat}")
            continue
        a, b = starts[s.beat - 1], starts[s.beat]
        i_on = a
        if s.on is not None:
            i_on = next((i for i in range(a, b) if toks[i] == _norm(s.on)), -1)
            if i_on < 0:
                probs.append(f"FLIGHT_ON:{where}: beat {s.beat} never says {s.on!r}")
                continue
        for text in s.labels:
            bad = [w for w in re.findall(r"[a-z]+", text.lower())
                   if w in NUMBER_WORDS or w == "one" or lemma_forms(w) & NUMBER_WORDS]
            if bad:
                probs.append(f"FLIGHT_NUMBER_WORD:{where}: label says {bad[0]!r}: a number reaches the screen only "
                             f"as a quoted year")
        years = []
        for y in s.years:
            if not re.search(rf"(?<!\d){y}(?!\d)", facts.get(s.fact or "", "")):
                probs.append(f"FLIGHT_YEAR:{where}: {y} is not in the quote of fact {s.fact!r}")
                continue
            at = next((i for i in range(i_on, b) if toks[i] == y), -1)
            if at < 0:
                probs.append(f"FLIGHT_YEAR:{where}: the voice does not say {y} in that scene")
                continue
            years.append((y, at))
        if out and i_on <= out[-1].i_on:
            probs.append(f"FLIGHT_ORDER:{where}: starts before the scene in front of it")
        out.append(Scene(s.kind, i_on, tuple(s.labels), tuple(years)))
    if out and out[0].i_on != 0:
        probs.append("FLIGHT_ORDER:the first scene must start with beat 1")
    if out:
        out[-1].last = True
    return out, probs


def problems(script, ex) -> list[str]:
    return resolve(script, ex)[1]


@dataclass
class Timeline:
    scenes: list[Scene]
    end: float
    frames: int
    hits: list[float] = field(default_factory=list)     # scene changes
    moves: list[dict[str, Any]] = field(default_factory=list)

    def picture_events(self) -> list[float]:
        """The times the picture visibly changes: a scene starts, the craft crosses, a light turns, a year appears."""
        out = {0.0, round(self.end, 3), *self.hits}
        for s in self.scenes:
            out |= {round(t, 3) for t in scene_events(s)}
        return sorted(t for t in out if 0.0 <= t <= self.end)

    def to_json(self) -> dict[str, Any]:
        return {"end": round(self.end, 3), "frames": self.frames,
                "scenes": [{"kind": s.kind, "start": round(s.t0, 3), "end": round(s.t1, 3), "labels": list(s.labels),
                            "years": [{"year": y, "t": round(t, 3)} for y, t in s.marks]} for s in self.scenes]}


# when things happen inside a scene, as a share of it
PULL_BACK, CROSS_AT, TURN_AT = 0.45, 0.72, 0.5
GAP_PASSED, COMMAND_LANDS, SPEECH_LANDS = 0.6, 0.34, 0.72


def scene_events(s: Scene) -> list[float]:
    def at(u: float) -> float:
        return s.t0 + u * (s.t1 - s.t0)
    return {"bubble": [at(CROSS_AT)], "relay": [at(TURN_AT)], "return": [at(COMMAND_LANDS), at(SPEECH_LANDS)],
            "silence": [] if s.last else [at(GAP_PASSED)], "history": [t for _, t in s.marks]}.get(s.kind, [])


def build_timeline(scenes: list[Scene], cap_words: list[dict], audio_len: float) -> tuple[Timeline | None, list[str]]:
    """The scenes on the voice's clock. cap_words: one entry per narration token (cli._caption_words)."""
    probs: list[str] = []
    for n, s in enumerate(scenes):
        s.t0 = 0.0 if n == 0 else float(cap_words[s.i_on]["start"])
        s.marks = tuple((y, float(cap_words[i]["start"])) for y, i in s.years)
    for n, s in enumerate(scenes):
        s.t1 = scenes[n + 1].t0 if n + 1 < len(scenes) else audio_len
        if s.t1 - s.t0 < MIN_SCENE_SEC:
            probs.append(f"FLIGHT_SCENE_SHORT:scene[{n + 1}]={s.kind} lasts {s.t1 - s.t0:.2f}s, min {MIN_SCENE_SEC}s "
                         f"| fix: start it on an earlier word, or drop a scene")
    if probs:
        return None, probs
    return Timeline(scenes, audio_len, media.frame_count(audio_len), [round(s.t0, 3) for s in scenes[1:]]), []


def plan_cues(tl: Timeline) -> list:
    """Sound on what is seen: a drop on frame 0 and on the crossing, a whoosh into each scene, a tick on each year and
    on the light's turn, heartbeats under the hum."""
    from .mixer import GAINS_DB as G, RISER_SEC, Cue

    cues = [Cue("sfx_sub_drop", 0.02, G["sfx_sub_drop"], "hook")]
    for s in tl.scenes[1:]:
        cues.append(Cue("sfx_whoosh_fast", max(0.0, s.t0 - 0.12), G["sfx_whoosh_fast"], f"scene {s.kind}"))
    for s in tl.scenes:
        ev = scene_events(s)
        if s.kind == "bubble":
            if ev[0] - RISER_SEC >= 0.3:
                cues.append(Cue("sfx_riser_tension", ev[0] - RISER_SEC, G["sfx_riser_tension"], "towards the edge"))
            cues.append(Cue("sfx_sub_drop", ev[0], G["sfx_sub_drop"], "it leaves the bubble"))
        elif s.kind in ("relay", "history"):
            cues += [Cue("sfx_text_pop", t, G["sfx_text_pop"], s.kind) for t in ev]
        elif s.kind == "return":
            cues.append(Cue("sfx_text_pop", ev[0], G["sfx_text_pop"], "the command lands"))
            cues.append(Cue("sfx_sub_drop", ev[1], G["sfx_sub_drop"] - 2.0, "it speaks again"))
        elif s.kind == "signal":
            cues += [Cue("sfx_heartbeat_thump", s.t0 + 0.5 + 0.9 * k, G["sfx_heartbeat_thump"], "the hum")
                     for k in range(3) if s.t0 + 0.9 * k + 1.0 < s.t1]
    return sorted((Cue(c.id, round(c.t, 3), c.gain_db, c.why) for c in cues if c.t < tl.end - 0.05),
                  key=lambda c: (c.t, c.id))


# ---- positions ---------------------------------------------------------------------------------------------------
class Route:
    """Where the craft and the planets were, in AU."""

    def __init__(self, craft: str):
        doc = json.loads((DATA_DIR / f"{craft}.json").read_text(encoding="utf-8"))
        rows = np.array(doc["path"])
        self.jd, self.xyz = rows[:, 0], rows[:, 1:]
        self.planets = {k: (v["period"], np.array(v["rows"])) for k, v in doc["planets"].items()}
        self.crossed = CROSSED[craft]
        self.edge = float(np.linalg.norm(self.at(self.crossed)))
        self.out = self.xyz[-1] / np.linalg.norm(self.xyz[-1])

    def at(self, jd: float) -> np.ndarray:
        return np.array([np.interp(jd, self.jd, self.xyz[:, k]) for k in range(3)])

    def until(self, jd: float) -> np.ndarray:
        return np.vstack([self.xyz[self.jd < jd], self.at(jd)])

    def planet(self, name: str, jd: float) -> np.ndarray:
        period, rows = self.planets[name]
        t = rows[0, 0] + (jd - rows[0, 0]) % period
        return np.array([np.interp(t, rows[:, 0], rows[:, 1 + k], period=period) for k in range(3)])

    def orbit(self, name: str) -> np.ndarray:
        rows = self.planets[name][1][:, 1:]
        return np.vstack([rows, rows[:1]])


@dataclass
class Camera:
    az: float
    el: float
    roll: float
    scale: float                    # pixels per AU
    origin: tuple[float, float]     # where the Sun is on screen

    def axes(self) -> tuple[np.ndarray, np.ndarray]:
        a, e, r = map(math.radians, (self.az, self.el, self.roll))
        right = np.array([-math.sin(a), math.cos(a), 0.0])
        up = np.array([-math.sin(e) * math.cos(a), -math.sin(e) * math.sin(a), math.cos(e)])
        return right * math.cos(r) + up * math.sin(r), up * math.cos(r) - right * math.sin(r)

    def project(self, p: np.ndarray) -> np.ndarray:
        q = np.atleast_2d(p)
        x, y = self.axes()
        return np.stack([self.origin[0] + self.scale * (q @ x), self.origin[1] - self.scale * (q @ y)], 1)


def blend(a: Camera, b: Camera, u: float) -> Camera:
    def turn(p: float, q: float) -> float:
        return p + ((q - p + 180.0) % 360.0 - 180.0) * u
    # the Sun slides in step with the zoom, so it does not swing across the frame
    k = u if abs(a.scale - b.scale) < 1e-9 else (a.scale ** (1 - u) * b.scale ** u - a.scale) / (b.scale - a.scale)
    return Camera(turn(a.az, b.az), a.el + (b.el - a.el) * u, turn(a.roll, b.roll),
                  a.scale ** (1 - u) * b.scale ** u,
                  (a.origin[0] + (b.origin[0] - a.origin[0]) * k, a.origin[1] + (b.origin[1] - a.origin[1]) * k))


def far_camera(route: Route, lean: float = 30.0) -> Camera:
    """The whole way out in the picture plane, leaning `lean` degrees to the right of straight up."""
    az = math.degrees(math.atan2(route.out[1], route.out[0])) - 90.0
    x, y = Camera(az, 12.0, 0.0, 1.0, (0, 0)).axes()
    now = math.degrees(math.atan2(route.out @ x, route.out @ y))
    return Camera(az, 12.0, lean - now, 4.6, (330.0, 1060.0))


NEAR = Camera(-62.0, 38.0, 20.0, 54.0, (600.0, 800.0))


def smooth(x: float, a: float = 0.0, b: float = 1.0) -> float:
    u = min(1.0, max(0.0, (x - a) / (b - a))) if b > a else float(x >= b)
    return u * u * (3 - 2 * u)


# ---- drawing -----------------------------------------------------------------------------------------------------
def _noise(rng: np.random.Generator, h: int, w: int, cells: tuple[tuple[int, float], ...]) -> np.ndarray:
    from PIL import Image
    out = np.zeros((h, w), np.float32)
    for n, weight in cells:
        g = Image.fromarray((rng.random((max(2, n * h // w), n)) * 255).astype("uint8"))
        out += weight * np.asarray(g.resize((w, h), Image.BICUBIC), np.float32) / 255
    return out


class Canvas:
    """Light added on black, toned down to 8 bits at the end."""

    def __init__(self, base: np.ndarray):
        self.a = base

    def add(self, mask: np.ndarray, color, power: float = 1.0, at: tuple[int, int] = (0, 0)) -> None:
        y, x = at
        view = self.a[y:y + mask.shape[0], x:x + mask.shape[1]]
        for k in range(3):
            if color[k]:
                view[..., k] += mask * (color[k] * power)

    def glow(self, c, radius: float, color, power: float = 1.0) -> None:
        R = int(radius * 3.6) + 1
        xa, xb = max(0, int(c[0]) - R), min(W, int(c[0]) + R)
        ya, yb = max(0, int(c[1]) - R), min(H, int(c[1]) + R)
        if xa >= xb or ya >= yb or power <= 0:
            return
        gx = np.exp(-((np.arange(xa, xb, dtype=np.float32) - c[0]) ** 2) / (2 * radius ** 2))
        gy = np.exp(-((np.arange(ya, yb, dtype=np.float32) - c[1]) ** 2) / (2 * radius ** 2))
        self.add(gy[:, None] * gx[None, :], color, power, (ya, xa))

    def ring(self, c, r: float, color, power: float, width: float = 2.5) -> None:
        if power > 0.01 and r > 1:
            t = np.linspace(0, 2 * np.pi, 90)
            self.line(np.stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t)], 1), color, width, power)

    def line(self, pts, color, width: float = 3.0, power: float = 1.0, halo: float = 0.0,
             fade: np.ndarray | None = None) -> None:
        """fade: brightness 0..1 per point. halo: how strongly the line glows."""
        from PIL import Image, ImageDraw, ImageFilter
        pts = np.asarray(pts, float)
        pad = 90 if halo else 8
        x0, y0 = np.floor(np.maximum(pts.min(0) - pad, 0)).astype(int)
        x1, y1 = np.ceil(np.minimum(pts.max(0) + pad, (W, H))).astype(int)
        if x1 - x0 < 2 or y1 - y0 < 2 or power <= 0:
            return
        w4, h4 = (x1 - x0 + 3) // 4 * 4, (y1 - y0 + 3) // 4 * 4
        m = Image.new("L", (w4 * 2, h4 * 2), 0)
        d = ImageDraw.Draw(m)
        q = [tuple(p) for p in (pts - (x0, y0)) * 2]
        if fade is None:
            d.line(q, fill=255, width=max(1, round(width * 2)), joint="curve")
        else:
            for k in range(len(q) - 1):
                d.line(q[k:k + 2], fill=int(255 * min(1.0, max(0.0, float(fade[k])))), width=max(1, round(width * 2)))
        m = m.reduce(2)
        cut = (min(h4, H - y0), min(w4, W - x0))
        self.add(np.asarray(m, np.float32)[:cut[0], :cut[1]] / 255, color, power, (y0, x0))
        if halo:
            small = m.reduce(4)
            for sigma, k in ((1.6, 1.3), (5.5, 1.6)):
                b = small.filter(ImageFilter.GaussianBlur(sigma)).resize((w4, h4), Image.BILINEAR)
                self.add(np.asarray(b, np.float32)[:cut[0], :cut[1]] / 255, color, power * halo * k, (y0, x0))

    def sprite(self, im, c, scale: float = 1.0, alpha: float = 1.0) -> None:
        """An RGBA sprite centred at c, placed between pixels so slow moves do not jump."""
        from PIL import Image
        w, h = int(im.width * scale) + 4, int(im.height * scale) + 4
        x0, y0 = int(math.floor(c[0] - w / 2)), int(math.floor(c[1] - h / 2))
        fx, fy = c[0] - w / 2 - x0, c[1] - h / 2 - y0
        s = 1 / scale
        out = im.transform((w, h), Image.AFFINE, (s, 0, im.width / 2 - (w / 2 + fx) * s, 0, s,
                                                  im.height / 2 - (h / 2 + fy) * s), Image.BICUBIC)
        xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        if xa >= xb or ya >= yb:
            return
        px = np.asarray(out, np.float32)[ya - y0:yb - y0, xa - x0:xb - x0]
        m = px[..., 3:] / 255 * alpha
        view = self.a[ya:yb, xa:xb]
        view *= 1 - m
        view += px[..., :3] * m * 1.7

    def image(self):
        from PIL import Image
        return Image.fromarray((255 * (1 - np.exp(-np.clip(self.a, 0, None) / 190))).astype("uint8"))


def craft_sprite(size: float, angle: float):
    """A simple Voyager, our own drawing: dish towards `angle`, body, booms, long antenna."""
    from PIL import Image, ImageDraw
    S, half = 3, int(size * 3.0)
    im = Image.new("RGBA", (2 * half * S, 2 * half * S))
    d = ImageDraw.Draw(im)
    ca, sa = math.cos(angle), math.sin(angle)

    def P(x: float, y: float) -> tuple[float, float]:
        return (S * (half + size * (x * ca - y * sa)), S * (half + size * (x * sa + y * ca)))

    grey = (150, 160, 175, 255)
    d.line([P(0.1, 0), P(0.2, 2.6)], fill=grey, width=int(2.4 * S))
    for x, y in ((0.9, -1.5), (0.9, 1.1)):
        d.line([P(0.1, 0), P(x, y)], fill=grey, width=int(3.5 * S))
        d.line([P(x - 0.12, y), P(x + 0.18, y)], fill=(205, 195, 170, 255), width=int(0.13 * size * S))
    d.line([P(0.12, -0.32), P(0.12, 0.32)], fill=(205, 170, 90, 255), width=int(0.24 * size * S))
    t = np.linspace(0, 2 * np.pi, 120)
    steps = 26
    for j in range(steps + 1):      # the dish, shaded from rim to centre
        k = 1.0 - 0.93 * j / steps
        g = 150 + 95 * min(1.0, j / 4) - 70 * (j / steps) ** 1.6
        d.polygon([P(-0.25 + 0.36 * k * math.cos(u) + 0.12 * (1 - k), 0.95 * k * math.sin(u)) for u in t],
                  fill=(int(g * 0.97), int(g), int(min(255, g * 1.05)), 255))
    for y in (-0.42, 0.0, 0.42):
        d.line([P(-0.25, y), P(-0.78, 0)], fill=(215, 220, 230, 255), width=int(2 * S))
    d.ellipse([*[v - 5 * S for v in P(-0.78, 0)], *[v + 5 * S for v in P(-0.78, 0)]], fill=(235, 238, 245, 255))
    return im.resize((2 * half, 2 * half), Image.LANCZOS)


def ball_sprite(r: int, kind: str, light: tuple[float, float]):
    """A planet, lit from `light` (screen direction). Illustration."""
    from PIL import Image
    n = 2 * r + 8
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    dx, dy = (xx - n / 2 + 0.5) / r, (yy - n / 2 + 0.5) / r
    q = dx ** 2 + dy ** 2
    z = np.sqrt(np.clip(1 - q, 0, 1))
    rng = np.random.default_rng(12)
    if kind == "earth":
        g = _noise(rng, n, n, ((4, 0.55), (8, 0.3), (18, 0.15)))
        land = np.clip((g - 0.52) * 14, 0, 1)[..., None]
        cloud = np.clip((_noise(rng, n, n, ((7, 0.5), (15, 0.3), (34, 0.2))) - 0.55) * 7, 0, 0.85)[..., None]
        col = np.array([30, 92, 190]) * (1 - land) + np.array([70, 125, 70]) * land
        col = col * (1 - cloud) + 235 * cloud
    else:
        bands = np.sin(dy * (9 if kind == "jupiter" else 6) + 0.5 * np.sin(dx * 3 + dy * 7))[..., None]
        a, b = ((238, 200, 160), (172, 116, 80)) if kind == "jupiter" else ((244, 222, 168), (206, 172, 112))
        col = np.array(a) * (0.5 + 0.5 * bands) + np.array(b) * (0.5 - 0.5 * bands)
    norm = math.hypot(*light) or 1.0
    lit = np.clip(0.8 * (dx * light[0] + dy * light[1]) / norm + 0.62 * z, 0.05, 1.0)[..., None]
    rgb = np.clip(col * lit, 0, 255)
    alpha = np.clip((1 - np.sqrt(q)) * r + 0.5, 0, 1)[..., None] * 255
    return Image.fromarray(np.concatenate([rgb, alpha], 2).astype("uint8"), "RGBA")


def saturn_sprite(r: int, light: tuple[float, float]):
    from PIL import Image, ImageDraw
    ball, n = ball_sprite(r, "saturn", light), int(5.2 * r)
    im = Image.new("RGBA", (n, n))
    rings = Image.new("RGBA", (n * 3, n * 3))
    d = ImageDraw.Draw(rings)
    for k, shade in ((2.3, 205), (2.05, 235), (1.75, 185)):
        box = [3 * (n / 2 - k * r), 3 * (n / 2 - 0.3 * k * r), 3 * (n / 2 + k * r), 3 * (n / 2 + 0.3 * k * r)]
        d.ellipse(box, outline=(shade, int(shade * 0.9), int(shade * 0.7), 255), width=int(0.16 * r * 3))
    rings = rings.resize((n, n), Image.LANCZOS)
    im.alpha_composite(rings)
    im.alpha_composite(ball, ((n - ball.width) // 2, (n - ball.height) // 2))
    front = rings.crop((0, n // 2, n, n))
    im.alpha_composite(front, (0, n // 2))
    return im


@lru_cache(maxsize=4)
def _font(name: str, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(FONTS[name], size)


class Painter:
    """frame(t): the picture at second t. Every frame is a function of t alone, so frames can be drawn in parallel."""

    SKY_PAD = 130

    def __init__(self, craft: str, tl: Timeline):
        self.craft, self.tl, self.route = craft, tl, Route(craft)
        self.far = far_camera(self.route)
        self.sky = self._sky()
        rng = np.random.default_rng(8)
        self.cloud = _noise(rng, H // 2, W // 2, ((6, 0.6), (14, 0.4)))
        self.orbits = {k: self.route.orbit(k) for k in self.route.planets}
        self.jupiter, self.saturn = ball_sprite(40, "jupiter", (0, 1)), saturn_sprite(30, (1, 0.6))
        self.earth_small, self.earth_big = ball_sprite(11, "earth", (-1, -0.5)), ball_sprite(165, "earth", (-0.5, -1))
        self.sprites = {k: craft_sprite(size, math.atan2(home[1] - ship[1], home[0] - ship[0]) + math.pi)
                        for k, (home, ship, size) in self.SETS.items()}

    # (where home is, where the craft is, craft size) in the signal scenes; the hook box covers y 396-644 at first
    SETS = {"silence": ((120.0, 1085.0), (710.0, 830.0), 132.0), "signal": ((205.0, 985.0), (770.0, 425.0), 34.0),
            "return": ((125.0, 1085.0), (720.0, 520.0), 104.0)}

    def _sky(self) -> np.ndarray:
        rng, p = np.random.default_rng(3), self.SKY_PAD
        h, w = H + 2 * p, W + 2 * p
        cloud = np.clip((_noise(rng, h, w, ((4, 1.0), (8, 0.5), (16, 0.25))) - 0.85) / 0.9, 0, 1) ** 1.5
        a = cloud[..., None] * np.array([13, 25, 46], np.float32)
        yy, xx = np.mgrid[-6:7, -6:7]
        for _ in range(1150):
            x, y, b = rng.integers(8, w - 8), rng.integers(8, h - 8), rng.random() ** 5
            s = 0.75 + 1.3 * b
            g = np.exp(-(xx ** 2 + yy ** 2) / (2 * s * s))[..., None]
            a[y - 6:y + 7, x - 6:x + 7] += g * np.array([205, 218, 255], np.float32) * (0.22 + 0.9 * b)
        return a.astype(np.float32)

    def _base(self, t: float) -> Canvas:
        """The stars, drifting slowly and closing on themselves over the whole Short."""
        p, w = self.SKY_PAD, 2 * math.pi * t / self.tl.end
        x, y = p + 95 * math.sin(w), p - 95 * math.cos(w)
        x0, y0 = int(x), int(y)
        fx, fy = np.float32(x - x0), np.float32(y - y0)
        s = self.sky[y0:y0 + H + 1, x0:x0 + W + 1]
        row = s[:, :-1] * (1 - fx) + s[:, 1:] * fx
        return Canvas(row[:-1] * (1 - fy) + row[1:] * fy)

    def _bubble(self, c: Canvas, origin, R: float, power: float = 1.0) -> None:
        from PIL import Image
        yy, xx = np.ogrid[0:H // 2, 0:W // 2]
        r = np.sqrt((2 * xx - origin[0]) ** 2 + (2 * yy - origin[1]) ** 2).astype(np.float32) / R
        inside = r < 1
        shell = np.where(inside, 1 / np.sqrt(np.clip(1 - r * r, 0.004, 1)) - 1, 0)
        shell = np.clip(shell / 7, 0, 1) ** 0.75 + np.where(inside, 0, np.exp(-np.clip(r - 1, 0, 1) * 60) * 0.75)
        v = shell * (0.55 + 0.9 * self.cloud) * power
        fill = np.where(inside, 0.13 * (0.4 + self.cloud), 0) * power
        for m, col in ((v, (95, 110, 235)), (fill, (70, 85, 190))):
            up = Image.fromarray(m.astype(np.float32), "F").resize((W, H), Image.BILINEAR)
            c.add(np.asarray(up), col)

    # -- scenes: u is the share of the scene that has passed, dt the seconds since its start
    def _sun(self, c: Canvas, at, size: float) -> None:
        c.glow(at, 46 * size, WARM, 0.85)
        c.glow(at, 13 * size, (255, 240, 200), 3.0)

    def _route(self, c: Canvas, s: Scene, u: float, dt: float) -> None:
        cam = Camera(NEAR.az + 5 * u, NEAR.el, NEAR.roll, NEAR.scale * (1.1 - 0.1 * smooth(u)), NEAR.origin)
        a, b = self.route.jd[0], self.route.jd[0] + 1340
        self._near(c, cam, a + (b - a) * (0.06 + 0.94 * u), 1.0)

    def _near(self, c: Canvas, cam: Camera, jd: float, k: float) -> None:
        """The inner route: planets where they were on day `jd`. k fades the planets' discs as the view pulls back."""
        for name in ("earth", "jupiter", "saturn", "uranus", "neptune"):
            c.line(cam.project(self.orbits[name]), ICE, 2.0, 0.42)
        self._sun(c, cam.origin, 0.35 + 0.65 * k)
        size = max(0.12, k)
        if k > 0.15:
            for name, im in (("jupiter", self.jupiter), ("saturn", self.saturn), ("earth", self.earth_small)):
                c.sprite(im, cam.project(self.route.planet(name, jd))[0], size, min(1.0, 1.6 * (k - 0.15)))

    def _path(self, c: Canvas, cam: Camera, jd: float, power: float = 1.0, head: bool = True, color=TEAL) -> np.ndarray:
        pts = cam.project(self.route.until(jd))
        keep = np.concatenate([[True], np.linalg.norm(np.diff(pts, axis=0), axis=1) > 0.4])
        keep[-1] = True
        pts = pts[keep]
        c.line(pts, color, 5.5, power, 0.75, np.linspace(0.4, 1, len(pts)))
        if head:
            c.glow(pts[-1], 11, WHITE, 2.2)
            c.glow(pts[-1], 34, color, 0.9)
        return pts[-1]

    def _draw_route(self, c, s, u, dt):
        self._route(c, s, u, dt)
        cam = Camera(NEAR.az + 5 * u, NEAR.el, NEAR.roll, NEAR.scale * (1.1 - 0.1 * smooth(u)), NEAR.origin)
        a = self.route.jd[0]
        self._path(c, cam, a + 1340 * (0.06 + 0.94 * u))

    def _draw_bubble(self, c, s, u, dt):
        start = Camera(NEAR.az + 5, NEAR.el, NEAR.roll, NEAR.scale, NEAR.origin)
        k = smooth(u, 0.0, PULL_BACK)
        cam = blend(start, self._far(0.0), k)
        j0, jx, j1 = self.route.jd[0] + 1340, self.route.crossed, self.route.jd[-1]
        jd = j0 + (jx - j0) * (u / CROSS_AT) ** 1.7 if u < CROSS_AT else jx + (j1 - jx) * (u - CROSS_AT) / (1 - CROSS_AT)
        self._bubble(c, cam.origin, self.route.edge * cam.scale, smooth(k, 0.1, 0.8))
        self._near(c, cam, jd, 1 - smooth(k, 0.0, 0.6))
        hole = cam.project(self.route.at(jx))[0]
        self._path(c, cam, jd)
        if u >= CROSS_AT:
            age = (u - CROSS_AT) * (s.t1 - s.t0)
            c.glow(hole, 60 + 50 * age, (150, 255, 240), 1.5 * math.exp(-2.6 * age))
            for lag in (0.0, 0.22):
                if age > lag:
                    c.ring(hole, 300 * (1 - math.exp(-1.9 * (age - lag))), TEAL, 0.9 * math.exp(-2.0 * (age - lag)), 4)

    def _far(self, creep: float) -> Camera:
        f = self.far
        return Camera(f.az + 4 * creep, f.el, f.roll, f.scale * (1 + 0.05 * creep), f.origin)

    def _far_view(self, c, cam: Camera, power: float, jd: float | None = None, near: float = 0.0) -> np.ndarray:
        self._bubble(c, cam.origin, self.route.edge * cam.scale)
        self._near(c, cam, jd or self.route.jd[-1], near)
        return self._path(c, cam, self.route.jd[-1], power)

    def _follow(self, u: float) -> tuple[Camera, float]:
        """The relay's camera goes with the light, closer in than the far view; (camera, the light's share of the way)."""
        k = u / TURN_AT if u < TURN_AT else 1 - (u - TURN_AT) / (1 - TURN_AT)
        f = self.far
        cam = Camera(f.az, f.el, f.roll, f.scale * 2.1, (0.0, 0.0))
        at = cam.project(self.route.xyz[-1] * k)[0]
        return Camera(cam.az, cam.el, cam.roll, cam.scale, (float(430 - at[0]), float(760 - at[1]))), k

    def _years_camera(self, s: Scene, t: float) -> tuple[Camera, float]:
        """History starts close to the first year's place and pulls back to show the others; (camera, pull-back 0..1)."""
        first = s.marks[0][1] if s.marks else s.t0
        k = smooth(t, first + 0.3, max(first + 1.2, s.marks[-1][1] + 0.2 if len(s.marks) > 1 else 0.0))
        f = self._far((t - s.t0) / (s.t1 - s.t0))
        drift = 1 + 0.06 * (t - s.t0)
        return blend(Camera(f.az, 34.0, f.roll, 34.0 * drift, (330.0, 930.0)), f, k), k

    def _draw_relay(self, c, s, u, dt):
        cam, _ = self._follow(u)
        ship = self._far_view(c, cam, 0.3)
        sun = np.array(cam.origin)
        out = u < TURN_AT
        k = u / TURN_AT if out else (u - TURN_AT) / (1 - TURN_AT)
        a, b, col = (sun, ship, GOLD) if out else (ship, sun, TEAL)
        at = a + (b - a) * k
        tail = a + (b - a) * max(0.0, k - 0.22)
        c.line(np.linspace(tail, at, 24), col, 7, 1.0, 0.9, np.linspace(0, 1, 24))
        c.glow(at, 13, WHITE, 3.0)
        c.glow(at, 40, col, 1.2)
        land, age = (ship, u - TURN_AT) if not out else (sun, u)
        age *= s.t1 - s.t0
        c.ring(land, 170 * (1 - math.exp(-2.2 * age)), GOLD, 0.9 * math.exp(-2.2 * age), 4)

    def _draw_history(self, c, s, u, dt):
        cam, back = self._years_camera(s, s.t0 + dt)
        self._far_view(c, cam, 0.6, _year_jd(int(s.marks[0][0])) if s.marks and back < 1 else None, 1 - back)
        for year, at in s.marks:
            age = s.t0 + dt - at
            if age < 0:
                continue
            p = cam.project(self.route.at(_year_jd(int(year))))[0]
            c.glow(p, 9, WHITE, 2.4)
            c.glow(p, 30, RED, 1.3)
            for lag in (0.0, 0.35):
                k = (age - lag) % 1.5
                if age > lag:
                    c.ring(p, 22 + 105 * k / 1.5, RED, 1.1 * (1 - k / 1.5), 3.5)

    def _wave(self, c: Canvas, home, ship, speech, clock: float, *, hum: float = 1.0, waves: float = 30.0,
              big: float = 40.0) -> None:
        """The radio line from craft to home. speech(v): 0..1, how much of the strong signal is at v (0 = home)."""
        home, ship = np.asarray(home), np.asarray(ship)
        n = 900
        v = np.linspace(0, 1, n)
        d = ship - home
        nrm = np.array([-d[1], d[0]]) / np.linalg.norm(d)
        live = speech(v)
        slot = np.floor((v + clock * 0.16) * 26).astype(int)      # the strong signal's "words" travel with it
        bits = np.array([0.35, 1.0, 0.6, 0.85, 0.3, 0.95, 0.5])[(slot * 5 + slot // 3) % 7]
        bits = np.convolve(np.pad(bits, 9, "edge"), np.ones(19) / 19, "valid")
        env = np.clip((1 - v) * 14, 0, 1) * np.clip(v * 12, 0, 1)
        amp = (big * live * bits + 4.5 * (1 - live)) * env
        pts = home + v[:, None] * d + (amp * np.sin(2 * np.pi * (v * waves + clock * waves * 0.16)))[:, None] * nrm
        strong = live > 0.5
        edges = np.flatnonzero(np.diff(strong.astype(int))) + 1
        for run in np.split(np.arange(n), edges):
            if len(run) > 2:
                run = np.append(run, min(n - 1, run[-1] + 1))
                if strong[run[0]]:
                    c.line(pts[run], TEAL, 4.5, 1.0, 0.6)
                else:
                    c.line(pts[run], RED, 3.5, 0.95 * hum, 0.45)

    def _stage(self, c: Canvas, kind: str, dt: float, bubble: float = 0.7):
        home, ship, _ = self.SETS[kind]
        ship = (ship[0] + 7 * math.sin(0.9 * dt), ship[1] + 9 * math.cos(0.7 * dt))
        return home, ship

    def _draw_silence(self, c, s, u, dt):
        # the closing scene counts towards the first frame, so the last frame runs into it
        clock = dt - (s.t1 - s.t0) if s.last else dt
        home, ship = self._stage(c, "silence", clock)
        self._bubble(c, (-60.0, 1420.0), 800, 1.75)
        self._sun(c, home, 0.6)
        front = 1.06 - 0.5 * smooth(u) if s.last else 0.56 - 0.66 * min(1.0, u / GAP_PASSED)
        self._wave(c, home, ship, lambda v: 1 / (1 + np.exp((v - front) * 70)), clock, waves=26)
        c.glow(ship, 200, (90, 125, 235), 0.62)
        c.sprite(self.sprites["silence"], ship)

    def _draw_signal(self, c, s, u, dt):
        home, ship = self._stage(c, "signal", dt)
        edge = np.array(home) + (np.array(ship) - home) / np.linalg.norm(np.array(ship) - home) * 172
        self._wave(c, edge, ship, lambda v: np.zeros_like(v), dt, waves=34)
        c.glow(home, 190, (60, 120, 255), 0.4)
        c.sprite(self.earth_big, home, 1.0 + 0.05 * u)
        for lag in (0.0, 0.5, 1.0):
            k = (dt - lag) % 1.5 / 1.5
            if dt > lag:
                c.ring(edge, 12 + 120 * k, RED, 1.1 * (1 - k), 4)
        c.glow(ship, 46, (90, 120, 200), 0.35)
        c.sprite(self.sprites["signal"], ship)

    def _draw_return(self, c, s, u, dt):
        home, ship = self._stage(c, "return", dt)
        self._bubble(c, (-260.0, 1520.0), 800, 0.8)
        self._sun(c, home, 0.42)
        if u < COMMAND_LANDS:
            self._wave(c, home, ship, lambda v: np.zeros_like(v), dt)
            k = u / COMMAND_LANDS
            a, b = np.array(home), np.array(ship)
            at = a + (b - a) * k
            c.line(np.linspace(a + (b - a) * max(0, k - 0.25), at, 24), GOLD, 7, 1.0, 0.9, np.linspace(0, 1, 24))
            c.glow(at, 14, WHITE, 3.0)
            c.glow(at, 42, GOLD, 1.2)
        else:
            front = 1.05 - 1.15 * (u - COMMAND_LANDS) / (SPEECH_LANDS - COMMAND_LANDS)
            self._wave(c, home, ship, lambda v: 1 / (1 + np.exp(-(v - front) * 70)), dt, big=46)
            age = (u - COMMAND_LANDS) * (s.t1 - s.t0)
            c.ring(ship, 330 * (1 - math.exp(-2.0 * age)), TEAL, math.exp(-1.9 * age), 5)
            if u > SPEECH_LANDS:
                age = (u - SPEECH_LANDS) * (s.t1 - s.t0)
                c.glow(home, 40 + 30 * age, TEAL, 1.2 * math.exp(-1.2 * age))
                c.ring(home, 260 * (1 - math.exp(-1.8 * age)), TEAL, math.exp(-1.6 * age), 5)
        c.glow(ship, 120, TEAL if u >= COMMAND_LANDS else (90, 120, 200), 0.3)
        c.sprite(self.sprites["return"], ship)

    # -- frames
    def _active(self, t: float) -> tuple[Scene, Scene | None, float]:
        """(scene, the one it dissolves from, share of the new one)."""
        i = max(k for k, s in enumerate(self.tl.scenes) if s.t0 <= t + 1e-6)
        s = self.tl.scenes[i]
        mix = smooth(t - s.t0, 0.0, FADE_SEC) if i else 1.0
        return s, (self.tl.scenes[i - 1] if mix < 1 else None), mix

    def _scene(self, s: Scene, t: float):
        c = self._base(t)
        getattr(self, f"_draw_{s.kind}")(c, s, min(1.0, (t - s.t0) / (s.t1 - s.t0)), t - s.t0)
        return c.image()

    def _labels(self, s: Scene, t: float) -> list[dict[str, Any]]:
        dt, u = t - s.t0, (t - s.t0) / (s.t1 - s.t0)

        def op(text: str, xy, a: float, rgb=WHITE, size: int = 46) -> dict[str, Any]:
            return {"op": "text", "s": text.upper(), "xy": (float(xy[0]), float(xy[1])), "a": int(255 * a), "font": "big",
                    "size": size, "rgb": rgb}
        out = []
        near = smooth(s.t1 - t, 0.0, 0.2)
        if s.kind == "relay":
            for k, text in enumerate(s.labels[:2]):
                at = s.t0 + k * TURN_AT * (s.t1 - s.t0)
                gone = smooth(s.t0 + TURN_AT * (s.t1 - s.t0) - t, 0.0, 0.2) if k == 0 else near
                if t >= at:
                    out.append(op(text, (330, 410), smooth(t - at, 0.0, 0.18) * gone, GOLD if k == 0 else TEAL, 60))
        elif s.kind == "history":
            cam, _ = self._years_camera(s, t)
            for year, at in s.marks:
                if t >= at:
                    p = cam.project(self.route.at(_year_jd(int(year))))[0]
                    out.append(op(year, (p[0] - 165, p[1] - 12), smooth(t - at, 0.0, 0.15) * near, WHITE, 74))
        elif s.labels:
            out.append(op(s.labels[0], (330, 345 if s.kind != "silence" else 700), smooth(dt, 0.1, 0.35) * near))
        return out

    def state(self, t: float) -> dict[str, list[dict[str, Any]]]:
        """The text on screen at t (qc.hud_layout_audit reads it)."""
        tag = {"op": "text", "s": "ILLUSTRATION", "xy": (150.0, 1474.0), "a": 150, "font": "label", "size": 24,
               "rgb": (190, 200, 220)}
        return {"over": self._labels(self._active(t)[0], t), "hud": [tag]}

    def frame(self, t: float):
        from PIL import Image, ImageDraw
        s, before, mix = self._active(t)
        im = self._scene(s, t)
        if before is not None:
            im = Image.blend(self._scene(before, before.t1 - 1e-4), im, mix)
        layer = Image.new("RGBA", im.size)
        d = ImageDraw.Draw(layer)
        st = self.state(t)
        for o in st["over"] + st["hud"]:
            d.text(o["xy"], o["s"], font=_font(o["font"], o["size"]), fill=(*o["rgb"], o["a"]), anchor="mm",
                   stroke_width=max(2, o["size"] // 12), stroke_fill=(0, 0, 0, o["a"]))
        im.paste(layer, (0, 0), layer)
        return im


_WORKER: Painter | None = None


def _start(craft: str, tl: Timeline) -> None:
    global _WORKER
    _WORKER = Painter(craft, tl)


def _frame(n: int) -> bytes:
    return _WORKER.frame(n / FPS).tobytes()


def render(painter: Painter, out: Path, *, log: Callable[[str], None] | None = None, workers: int = WORKERS) -> int:
    """Draw every frame into `out` (H.264, no sound), frames in parallel, written in order."""
    n = painter.tl.frames
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r",
                           str(FPS), "-i", "-", "-frames:v", str(n), "-c:v", "libx264", "-preset", "medium", "-crf",
                           "16", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    try:
        with ProcessPoolExecutor(workers, initializer=_start, initargs=(painter.craft, painter.tl)) as pool:
            step = workers * 4                      # a few frames ahead, so finished frames do not fill the memory
            for a in range(0, n, step):
                for raw in pool.map(_frame, range(a, min(n, a + step))):
                    ff.stdin.write(raw)
                if log is not None and a // step % 10 == 0:
                    log(f"  frame {a}/{n}")
        ff.stdin.close()
        rc = ff.wait()
    except BaseException:
        ff.kill()
        ff.wait()
        raise
    if rc != 0:
        raise FlightError(f"FLIGHT_RENDER:ffmpeg exited with {rc}")
    return n


def drawn_objects(craft: str) -> list[str]:
    """What the description says was drawn, and from what."""
    return [f"the flight of {NAMES[craft]} (route from NASA/JPL Horizons positions; sizes, bubble and signals not to "
            f"scale)"]
