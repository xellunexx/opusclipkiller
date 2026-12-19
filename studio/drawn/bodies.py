"""Planets and other round bodies, every pixel computed (no photos, no AI images).

A body is a named preset (the benchmark Short's worlds) or a recipe a writer invents: {"base": "gas"|"rock"|"ocean"|
"ice"|"lava"|"star", "colors": [[r,g,b], ...], "seed": n, "atmos": [r,g,b] or null, "spot": bool, "clouds": float}.
Each texture is computed once and kept as an equirectangular .npy in the cache.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np

from ..config import DATA

TEX = DATA / "cache" / "drawn" / "tex"
TH, TW = 768, 1536


def fbm(h, w, octaves=6, base=4, seed=0, persistence=0.5):
    """Fractal value noise in [0,1], wrapped horizontally so a planet turns without a seam."""
    g = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = base * 2 ** o
        grid = g.random((max(2, cells // 2), cells)).astype(np.float32)
        grid = np.concatenate([grid, grid[:, :3]], axis=1)
        up = cv.resize(grid, (int(w * (cells + 3) / cells), h), interpolation=cv.INTER_CUBIC)[:, :w]
        acc += amp * up
        total += amp
        amp *= persistence
    acc /= total
    return (acc - acc.min()) / (acc.max() - acc.min())


def lat_grid():
    return np.linspace(-1, 1, TH, dtype=np.float32)[:, None] * np.ones((1, TW), np.float32)


def bands(l, stops):
    pos = np.array([s[0] for s in stops], np.float32)
    cols = np.array([s[1] for s in stops], np.float32)
    return np.dstack([np.interp(l, pos, cols[:, i]) for i in range(3)]).astype(np.float32)


def swirl(n, amount, seed):
    s = fbm(TH, TW, 3, 2, seed=seed)
    yy, xx = np.mgrid[0:TH, 0:TW].astype(np.float32)
    return cv.remap(n, (xx + amount * np.sin(s * 6.28 + yy / 60)).astype(np.float32),
                    (yy + amount * 0.3 * np.cos(s * 6.28)).astype(np.float32), cv.INTER_LINEAR,
                    borderMode=cv.BORDER_WRAP)


# ---------------------------------------------------------------- the benchmark's worlds
def neptune():
    l = lat_grid()
    t1, t2 = fbm(TH, TW, 6, 6, seed=31), fbm(TH, TW, 6, 24, seed=32)
    ll = l + 0.04 * (t1 - 0.5) + 0.015 * (t2 - 0.5)
    tex = bands(ll, [(-1, (0.20, 0.33, 0.70)), (-0.6, (0.16, 0.30, 0.78)), (-0.35, (0.24, 0.42, 0.88)),
                     (-0.1, (0.12, 0.24, 0.66)), (0.15, (0.20, 0.36, 0.84)), (0.45, (0.14, 0.26, 0.72)),
                     (1, (0.22, 0.36, 0.74))])
    tex *= (0.85 + 0.25 * t2)[..., None]
    yy, xx = np.mgrid[0:TH, 0:TW].astype(np.float32)
    spot = np.clip(1.2 - (((xx - TW * 0.3) / 95) ** 2 + ((yy - TH * 0.62) / 42) ** 2), 0, 1)
    tex = tex * (1 - 0.6 * spot[..., None])
    streak = np.clip((swirl(fbm(TH, TW, 5, 12, seed=33), 70, 34) - 0.72) / 0.12, 0, 1)
    streak *= np.clip((np.abs(np.sin(l * 9)) - 0.45) / 0.35, 0, 1) ** 2  # soft band edges
    return tex * (1 - streak[..., None]) + streak[..., None] * np.array([0.85, 0.9, 1.0], np.float32), None


def glass():
    """HD 189733 b: a deep cobalt hot Jupiter, hazy, with sideways streaks."""
    l = lat_grid()
    t1 = swirl(fbm(TH, TW, 6, 8, seed=41), 120, 42)
    ll = l + 0.06 * (t1 - 0.5)
    tex = bands(ll, [(-1, (0.10, 0.06, 0.34)), (-0.4, (0.12, 0.14, 0.58)), (0, (0.16, 0.22, 0.78)),
                     (0.4, (0.10, 0.12, 0.52)), (1, (0.08, 0.05, 0.30))])
    tex *= (0.75 + 0.45 * t1)[..., None]
    fine = cv.resize(np.random.default_rng(43).random((TH, TW // 24)).astype(np.float32), (TW, TH),
                     interpolation=cv.INTER_CUBIC)  # noise stretched sideways: wind-drawn streaks
    s = np.clip((fine - 0.78) / 0.15, 0, 1)
    return tex * (1 - 0.5 * s[..., None]) + s[..., None] * np.array([0.55, 0.75, 1.0], np.float32) * 0.5, None


def venus():
    c = swirl(fbm(TH, TW, 7, 5, seed=51), 140, 52)
    v = np.abs(lat_grid()) * 0.6 + 0.4 * c
    return bands(v, [(0, (0.93, 0.82, 0.55)), (0.35, (0.86, 0.70, 0.42)), (0.6, (0.95, 0.88, 0.66)),
                     (1, (0.78, 0.62, 0.38))]), None


def lava():
    """Black crust split by glowing lava (the glow is emission: it shines on the night side too)."""
    crust = fbm(TH, TW, 7, 6, seed=61)
    cr = fbm(TH, TW, 6, 10, seed=62)
    crack = np.clip(1 - np.abs(cr - 0.5) / 0.045, 0, 1) ** 1.5
    pools = np.clip((fbm(TH, TW, 5, 4, seed=63) - 0.7) / 0.1, 0, 1)
    hot = np.clip(crack + pools, 0, 1)
    base = np.dstack([0.12 + 0.10 * crust, 0.09 + 0.07 * crust, 0.08 + 0.06 * crust]).astype(np.float32)
    emit = hot[..., None] * np.array([1.0, 0.38, 0.06], np.float32) * (0.8 + 0.4 * crust[..., None])
    return base * (1 - hot[..., None]), emit.astype(np.float32)


def hulk():
    r = fbm(TH, TW, 7, 4, seed=71)
    d = fbm(TH, TW, 6, 16, seed=72)
    tex = bands(r, [(0, (0.20, 0.24, 0.18)), (0.4, (0.36, 0.42, 0.30)), (0.65, (0.52, 0.55, 0.42)),
                    (1, (0.70, 0.70, 0.60))])
    return tex * (0.75 + 0.4 * d)[..., None], None


def uranus():
    l = lat_grid()
    t = fbm(TH, TW, 5, 6, seed=81)
    tex = bands(l + 0.02 * (t - 0.5), [(-1, (0.70, 0.90, 0.92)), (-0.5, (0.58, 0.84, 0.88)),
                                       (0, (0.52, 0.80, 0.86)), (0.5, (0.60, 0.86, 0.90)), (1, (0.76, 0.93, 0.95))])
    return tex * (0.95 + 0.08 * t)[..., None], None


def earth():
    land_n = fbm(TH, TW, 7, 3, seed=11)
    l = lat_grid()
    land = land_n > 0.66
    coast = np.clip((land_n - 0.59) / 0.07, 0, 1)
    ocean = np.dstack([0.02 + 0.05 * coast, 0.10 + 0.16 * coast, 0.34 + 0.22 * coast])
    veg = fbm(TH, TW, 5, 6, seed=12)[..., None]
    green = np.array([0.16, 0.36, 0.12]) * (1 - veg) + np.array([0.58, 0.45, 0.26]) * veg
    tex = np.where(land[..., None], green, ocean)
    ice = np.clip((np.abs(l) - 0.8) / 0.06, 0, 1)[..., None]
    tex = tex * (1 - ice) + 0.94 * ice
    clouds = np.clip((swirl(fbm(TH, TW, 7, 8, seed=13), 90, 14) - 0.55) / 0.16, 0, 1) ** 1.3
    return (tex * (1 - clouds[..., None] * 0.8) + clouds[..., None] * 0.92).astype(np.float32), None


def moon():
    r = fbm(TH, TW, 7, 5, seed=91)
    craters = np.clip((fbm(TH, TW, 4, 20, seed=92) - 0.72) / 0.1, 0, 1)
    v = 0.55 + 0.3 * r - 0.25 * craters
    return np.dstack([v, v, v * 0.97]).astype(np.float32), None


def mars():
    r = fbm(TH, TW, 7, 4, seed=101)
    tex = bands(r, [(0, (0.45, 0.18, 0.08)), (0.5, (0.72, 0.34, 0.16)), (1, (0.86, 0.55, 0.32))])
    ice = np.clip((np.abs(lat_grid()) - 0.86) / 0.05, 0, 1)[..., None]
    return tex * (1 - ice) + 0.95 * ice, None


def jupiter():
    l = lat_grid()
    t = swirl(fbm(TH, TW, 6, 8, seed=111), 90, 112)
    tex = bands(l * 1.0 + 0.05 * (t - 0.5), [(-1, (0.62, 0.55, 0.48)), (-0.5, (0.86, 0.74, 0.58)),
                                             (-0.25, (0.66, 0.44, 0.30)), (0, (0.93, 0.86, 0.74)),
                                             (0.2, (0.72, 0.50, 0.34)), (0.5, (0.88, 0.78, 0.62)),
                                             (1, (0.64, 0.58, 0.50))])
    yy, xx = np.mgrid[0:TH, 0:TW].astype(np.float32)
    spot = np.clip(1.2 - (((xx - TW * 0.6) / 110) ** 2 + ((yy - TH * 0.62) / 50) ** 2), 0, 1)[..., None]
    return tex * (1 - spot) + spot * np.array([0.78, 0.36, 0.22], np.float32), None


def sun():
    g = fbm(TH, TW, 6, 24, seed=121)
    tex = bands(g, [(0, (1.0, 0.55, 0.10)), (0.5, (1.0, 0.78, 0.30)), (1, (1.0, 0.95, 0.70))])
    return tex * 0.4, tex * 0.9  # mostly emission: it lights itself


PRESETS = {"neptune": neptune, "glass": glass, "venus": venus, "lava": lava, "hulk": hulk, "uranus": uranus,
           "earth": earth, "moon": moon, "mars": mars, "jupiter": jupiter, "sun": sun}
# limb glow colour and strength; strength 0 = airless
ATMOS = {"neptune": ((0.35, 0.55, 1.0), 0.9), "glass": ((0.3, 0.55, 1.0), 1.0), "venus": ((1.0, 0.85, 0.55), 1.0),
         "lava": ((1.0, 0.4, 0.1), 0.7), "hulk": ((0.6, 0.75, 0.6), 0.35), "uranus": ((0.6, 0.95, 1.0), 0.8),
         "earth": ((0.35, 0.6, 1.0), 1.0), "moon": ((1, 1, 1), 0.0), "mars": ((1.0, 0.6, 0.4), 0.35),
         "jupiter": ((1.0, 0.85, 0.65), 0.6), "sun": ((1.0, 0.75, 0.3), 1.4)}


# ---------------------------------------------------------------- worlds a writer invents
def invented(recipe: dict):
    """A body from a recipe: a base look, its colours (2-6 stops, dark to light), a seed, and extras."""
    base = recipe.get("base", "rock")
    cols = [tuple(float(v) for v in c) for c in recipe.get("colors") or [(0.3, 0.3, 0.35), (0.7, 0.7, 0.75)]]
    seed = int(recipe.get("seed", 7))
    stops = [(i / max(1, len(cols) - 1), c) for i, c in enumerate(cols)]
    l = lat_grid()
    emit = None
    if base == "gas":
        t = swirl(fbm(TH, TW, 6, 8, seed=seed), 100, seed + 1)
        v = np.abs(np.sin((l + 0.06 * (t - 0.5)) * (4 + seed % 5))) * 0.8 + 0.2 * t
    elif base == "ice":
        v = 0.6 * fbm(TH, TW, 6, 6, seed=seed) + 0.4 * (1 - np.abs(l))
    elif base == "ocean":
        n = fbm(TH, TW, 7, 3, seed=seed)
        v = np.where(n > 0.7, 0.6 + 0.4 * n, 0.3 * n)
    elif base == "lava":
        cr = fbm(TH, TW, 6, 10, seed=seed)
        v = fbm(TH, TW, 7, 6, seed=seed + 1) * 0.5
        hot = np.clip(1 - np.abs(cr - 0.5) / 0.05, 0, 1) ** 1.5
        emit = hot[..., None] * np.array(cols[-1], np.float32)
    elif base == "star":
        v = fbm(TH, TW, 6, 24, seed=seed)
    else:  # rock
        v = 0.7 * fbm(TH, TW, 7, 4, seed=seed) + 0.3 * fbm(TH, TW, 6, 16, seed=seed + 1)
    tex = bands(v, stops)
    if recipe.get("clouds"):
        c = np.clip((swirl(fbm(TH, TW, 7, 8, seed=seed + 2), 90, seed + 3) - 0.55) / 0.16, 0, 1) ** 1.3
        tex = tex * (1 - c[..., None] * float(recipe["clouds"])) + c[..., None] * float(recipe["clouds"]) * 0.92
    if recipe.get("spot"):
        yy, xx = np.mgrid[0:TH, 0:TW].astype(np.float32)
        spot = np.clip(1.2 - (((xx - TW * 0.35) / 100) ** 2 + ((yy - TH * 0.6) / 45) ** 2), 0, 1)[..., None]
        tex = tex * (1 - 0.6 * spot)
    if base == "star":
        emit, tex = tex * 0.9, tex * 0.4
    return tex.astype(np.float32), emit


def key_of(body) -> str:
    if isinstance(body, str):
        if body not in PRESETS:
            raise ValueError(f"unknown body {body!r}: one of {sorted(PRESETS)} or a recipe")
        return body
    return "inv-" + hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12]


def atmos_of(body):
    if isinstance(body, str):
        return ATMOS[body]
    a = body.get("atmos")
    strength = 1.4 if body.get("base") == "star" else (0.0 if a is None else float(body.get("atmos_strength", 0.9)))
    return (tuple(a) if a else (1, 1, 1)), strength


def _save_whole(path, arr) -> None:
    tmp = path.with_name(f"{path.stem}.{os.getpid()}.tmp")
    with open(tmp, "wb") as fh:
        np.save(fh, arr)
    try:
        os.replace(tmp, path)
    except PermissionError:  # Windows: another worker already put it there and is reading it; theirs is the same
        tmp.unlink(missing_ok=True)


@lru_cache(None)
def _texture(key: str, body_json: str):
    TEX.mkdir(parents=True, exist_ok=True)
    alb_p, emit_p = TEX / f"{key}.npy", TEX / f"{key}_emit.npy"
    if not alb_p.exists():
        body = json.loads(body_json)
        alb, emit = PRESETS[body]() if isinstance(body, str) else invented(body)
        # frame workers race on a new body: each file appears whole (temp + rename), the glow before the colour, so a
        # reader that sees the colour file also sees its glow
        if emit is not None:
            _save_whole(emit_p, np.clip(emit, 0, 2).astype(np.float16))
        _save_whole(alb_p, np.clip(alb, 0, 1).astype(np.float16))
    alb = _load(alb_p).astype(np.float32)
    return alb, (_load(emit_p).astype(np.float32) if emit_p.exists() else None)


def _load(path, tries: int = 20, wait: float = 0.05):
    """np.load that waits out a swap: on Windows a file another process is renaming into place cannot be opened for
    an instant (PermissionError). `prewarm` keeps workers from making files at all; this covers what it cannot see."""
    for k in range(tries):
        try:
            return np.load(path)
        except PermissionError:
            if k == tries - 1:
                raise
            time.sleep(wait)


def texture(body):
    return _texture(key_of(body), json.dumps(body, sort_keys=True))


def bodies_in(doc) -> list:
    """Every body a film document names (any value under a "body" key), in order, without repeats."""
    out, seen = [], set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "body" and isinstance(v, (str, dict)):
                    key = json.dumps(v, sort_keys=True)
                    if key not in seen:
                        seen.add(key)
                        out.append(v)
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(doc)
    return out


def prewarm(doc) -> None:
    """Make every texture a film uses before its frame workers start, so they only ever read finished files (they
    raced to create the same new texture and crashed a render, 2026-12-19). A body the engine will refuse is left
    for the engine to refuse, with its frame."""
    for body in bodies_in(doc):
        try:
            texture(body)
        except (ValueError, KeyError):
            pass


@lru_cache(8)
def _grid(n, tilt):
    y, x = np.mgrid[-1.12:1.12:n * 1j, -1.12:1.12:n * 1j].astype(np.float32)
    r2 = x * x + y * y
    z = np.sqrt(np.clip(1 - r2, 0, 1))
    ca, sa = math.cos(tilt), math.sin(tilt)
    xr, yr = x * ca - y * sa, x * sa + y * ca  # the axis tilted in the picture plane
    lat = np.arcsin(np.clip(yr, -1, 1))
    return x, y, z, r2, lat, np.arctan2(xr, z)


def sphere(body, n, rot, ldir=(-0.6, -0.35, 0.72), tilt=0.0, night=0.04):
    """RGBA float32 n x n: the body turned by `rot` radians, lit from ldir, with its limb glow."""
    alb, emit = texture(body)
    x, y, z, r2, lat, lon0 = _grid(int(n), round(tilt, 3))
    u = ((((lon0 + rot) / (2 * np.pi) + 0.5) % 1.0) * (TW - 1)).astype(np.float32)
    v = ((lat / np.pi + 0.5) * (TH - 1)).astype(np.float32)
    col = cv.remap(alb, u, v, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
    L = np.array(ldir, np.float32)
    L /= np.linalg.norm(L)
    d = np.clip(x * L[0] + y * L[1] + z * L[2], 0, 1)
    inside = r2 <= 1
    out = col * (night + (1.05 - night) * d[..., None]) * (0.8 + 0.2 * z[..., None])
    if emit is not None:
        out += cv.remap(emit, u, v, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP) * (0.55 + 0.45 * (1 - d[..., None]))
    acol, astr = atmos_of(body)
    acol = np.array(acol, np.float32)
    out = out + ((1 - z) ** 2.2)[..., None] * acol * astr * (0.25 + 0.75 * d[..., None])
    r = np.sqrt(r2)
    rn = np.maximum(r, 1e-3)
    hl = np.clip((x / rn) * L[0] + (y / rn) * L[1], 0, 1)
    halo = np.clip(1 - (r - 1) / 0.08, 0, 1) ** 2 * (r > 1) * astr
    rgb = np.where(inside[..., None], out, acol * (0.35 + 0.65 * hl[..., None]))
    a = np.where(inside, 1.0, halo * 0.6 * (0.3 + 0.7 * hl)).astype(np.float32)
    a = cv.GaussianBlur(a, (0, 0), 0.8)
    return np.dstack([np.clip(rgb, 0, 1), a]).astype(np.float32)
