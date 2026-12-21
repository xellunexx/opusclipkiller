"""Draws one frame of a compiled film: background, scenes and their items, captions, the closing ask."""
from __future__ import annotations

import math

import numpy as np
import skia

from .kit import (P, argb, back_out, background, body, clamp, ease_out, emoji, fit, font, lerp, measure, microbe,
                  pill, pop, ramp, smooth, text, vignette)
from .spec import REQUIRED, Compiled, Cue, Shot, counter_text

ENTER_S = 0.45  # a scene arrives over this long
LEAVE_S = 0.35  # and hands over to the next over this long


class Frame:
    """Where an item is drawn on this frame: its scene's layer, its own enter animation and motion applied."""

    def __init__(self, c, W, H, t, ask_on=0.0):
        self.c, self.W, self.H, self.t = c, W, H, t
        self.ask_on = ask_on  # 0..1: how far the closing question has taken the title band


def scene_alpha(sh: Shot, t: float) -> tuple[float, float]:
    """(arrived 0..1, left 0..1) for this shot at time t."""
    k = ease_out(ramp(t, sh.start, ENTER_S)) if sh.scene.transition != "cut" else float(t >= sh.start)
    gone = smooth(ramp(t, sh.end - 0.05, LEAVE_S)) if sh.scene.transition != "cut" else float(t >= sh.end)
    return k, gone


def title_bottom(f: Frame, sh: Shot) -> float:
    """Lowest pixel of the scene's title block (heading, and its sub line when there is one); 0 without a title."""
    ti = sh.scene.title
    return 0.0 if not ti else f.H * 0.13 + (122 if ti.sub else 50)


def rest(f: Frame, sh: Shot, it) -> tuple[float, float]:
    """Where an item comes to rest. An emoji is a whole prop: it is kept inside the side margins and below the title
    (the cosmology film put a coffin over 'Star clocks on coffin lids' and a telescope half off the right edge).
    Bodies, glows and lines may bleed off the frame on purpose, so only emoji are kept in."""
    hx, hy = HOME.get(it.kind, (0.5, 0.5))
    x = it.x if it.x is not None else f.W * hx
    y = it.y if it.y is not None else f.H * hy
    if it.kind == "emoji":
        half = (it.size or 200) * 0.55
        m = 0.02 * f.W
        x = min(max(x, half + m), f.W - half - m)
        y = max(y, title_bottom(f, sh) + half)
    return x, y


def place(f: Frame, cue: Cue, base_x: float, base_y: float):
    """(x, y, scale, rot, alpha) of an item, from its enter animation, its motion and its exit."""
    it, t = cue.item, f.t
    W, H = f.W, f.H
    x, y = base_x, base_y  # the resting point, already resolved by rest()
    s, rot, a = 1.0, it.rot, 1.0
    if t < cue.t0 - (0.4 if it.enter in ("fly_left", "fly_right", "fly_up", "drop") else 0.0):
        return None
    d = max(0.05, it.dur)
    if it.enter == "pop":
        s = pop(t, cue.t0)
    elif it.enter == "fade":
        a = smooth(ramp(t, cue.t0, 0.35))
    elif it.enter == "slam":
        s = 1.6 - 0.6 * ease_out(ramp(t, cue.t0, 0.18))
        a = float(t >= cue.t0)
    elif it.enter == "grow":
        s = lerp(0.35, 1.0, ease_out(ramp(t, cue.t0, d)))
        a = smooth(ramp(t, cue.t0, 0.2))
    elif it.enter in ("fly_left", "fly_right", "fly_up", "drop"):
        k = ease_out(ramp(t, cue.t0 - 0.4, 0.4 + d))
        if it.enter == "fly_left":
            x = lerp(-320, x, k)
        elif it.enter == "fly_right":
            x = lerp(W + 320, x, k)
        elif it.enter == "fly_up":
            y = lerp(H + 320, y, k)
        else:
            y = lerp(-320, y, k)
    else:
        a = float(t >= cue.t0)
    dt = max(0.0, t - cue.t0)
    m = it.motion
    if m == "bob":
        y += 14 * math.sin(t * 6)
    elif m == "spin":
        rot += 140 * dt
    elif m == "shake":
        x += 7 * math.sin(t * 47)
        y += 5 * math.sin(t * 39)
    elif m == "wobble":
        rot += 8 * math.sin(t * 10)
    elif m == "orbit":
        ang = dt * 2 * math.pi / max(0.6, d * 3)
        x += it.radius * 0.5 * math.cos(ang)
        y += it.radius * 0.2 * math.sin(ang)
    elif m == "across":
        k = ramp(t, cue.t0, d * 3)
        x = lerp(-200, W + 200, k ** 1.6)
        rot += 380 * k
        if k >= 1:
            return None
    elif m == "fall":
        y += 900 * dt * dt
        rot += 90 * dt
    elif m == "pulse":
        s *= 1 + 0.07 * math.sin(t * 8)
    elif m == "drift":
        x += 26 * dt
    elif m == "rise":
        y -= 70 * dt
    if cue.t1 is not None:
        a *= 1 - smooth(ramp(t, cue.t1, 0.3))
    return x, y, s, rot, a


# ---------------------------------------------------------------- one function per kind
def k_body(f, cue, x, y, s, rot, a):
    it = cue.item
    d = (it.size or f.W * 0.72) * s
    if it.color:  # a glow behind the body: "this one is dangerous" / "this one is home"
        pulse = 0.7 + 0.3 * math.sin(f.t * 9)
        f.c.drawCircle(x, y, d * 0.56, P(*it.color, 0.6 * a * pulse, blur=70))
    body(f.c, it.body, x, y, d, (it.spin * f.t) + rot / 57.3, a=a, tilt=it.tilt)


def k_emoji(f, cue, x, y, s, rot, a):
    it = cue.item
    emoji(f.c, it.ch, x, y, it.size or 200, a=a, rot=rot, scale=s, flip=it.flip, color=it.color)


def k_text(f, cue, x, y, s, rot, a):
    it = cue.item
    if a <= 0.002 or s <= 0.01:
        return
    c = f.c
    c.save()
    c.translate(x, y)
    c.rotate(rot)
    c.scale(s, s)
    col = it.color or (1, 1, 1)
    if it.style == "pill":
        pill(c, 0, 0, it.text, it.size or 46, bg=it.bg or (0.08, 0.09, 0.14), fg=col, a=a)
    elif it.style == "stamp":
        size = fit(it.text, it.size or 70, 900, f.W * 0.86)
        w = measure(it.text, size, 900) + size
        r = skia.RRect.MakeRectXY(skia.Rect(-w / 2, -size * 0.85, w / 2, size * 0.85), 18, 18)
        c.drawRRect(r, P(*(it.bg or (0.85, 0.1, 0.1)), a, stroke=10))
        text(c, it.text, 0, size * 0.36, size, 900, col=it.bg or (0.95, 0.15, 0.15), a=a)
    else:
        big = it.style in ("title", "big")
        size = fit(it.text, it.size or (110 if it.style == "big" else 80 if big else 48), 900 if big else 700, f.W * 0.9)
        text(c, it.text, 0, size * 0.36, size, 900 if big else 700, col=col, a=a, stroke=12 if big else 0,
             glow=12 if big else 6)
    c.restore()


def k_card(f, cue, x, y, s, rot, a):
    """A white menu card: a title and lines that tick on as they are spoken (the 'spa menu' gag)."""
    it = cue.item
    if a <= 0.002 or s <= 0.01:
        return
    c = f.c
    n = len(it.lines)
    w, h = f.W * 0.76, 150 + 82 * n
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    r = skia.RRect.MakeRectXY(skia.Rect(-w / 2, -h / 2, w / 2, h / 2), 40, 40)
    c.drawRRect(r, P(0, 0, 0, 0.4 * a, blur=18))
    c.drawRRect(r, P(*(it.bg or (0.98, 0.95, 0.9)), 0.96 * a))
    ink = it.color or (0.25, 0.18, 0.12)
    text(c, it.title, 0, -h / 2 + 80, fit(it.title, 58, 900, w - 60), 900, col=ink, a=a)
    for j, (ln, lt) in enumerate(zip(it.lines, cue.line_times)):
        yy = -h / 2 + 170 + j * 82
        # the line's room ends where its tick begins
        text(c, ln.text, -w / 2 + 60, yy, fit(ln.text, 46, 700, w - 60 - 120, 24), 700, col=ink, a=a, align="left")
        if f.t > lt:
            emoji(c, ln.mark, w / 2 - 70, yy - 16, 54, a=a, scale=pop(f.t, lt))
    c.restore()


def k_row(f, cue, x, y, s, rot, a):
    """Things arriving one after another in a row, each with a label (the 'cake for every meal' gag)."""
    it = cue.item
    n = len(it.cells)
    gap = min(320, f.W * 0.86 / max(1, n))
    size = it.size or 110
    for j, cell in enumerate(it.cells):
        t0 = cue.t0 + j * it.step
        if f.t < t0:
            continue
        xx = x + (j - (n - 1) / 2) * gap
        k = pop(f.t, t0) * s
        if cell.body is not None:
            body(f.c, cell.body, xx, y, size * k, f.t * 0.4 + j, a=a, res=int(size * 1.2))
        elif cell.ch:
            emoji(f.c, cell.ch, xx, y, size, a=a, scale=k)
        if cell.label:
            text(f.c, cell.label, xx, y + size * 0.82, fit(cell.label, 34, 700, gap * 0.94, 18), 700, a=a)


def k_grid(f, cue, x, y, s, rot, a):
    """A grid of choices ('pick one'), each popping in, labelled."""
    it = cue.item
    cols = max(1, it.cols)
    rows = math.ceil(len(it.cells) / cols)
    cw, ch = f.W * 0.86 / cols, min(320, f.H * 0.5 / rows)
    size = it.size or min(cw, ch) * 0.75
    for j, cell in enumerate(it.cells):
        t0 = cue.t0 + j * it.step
        if f.t < t0:
            continue
        gx = x + (j % cols - (cols - 1) / 2) * cw
        gy = y + (j // cols - (rows - 1) / 2) * ch
        k = pop(f.t, t0) * s
        if cell.body is not None:
            body(f.c, cell.body, gx, gy - 20, size * k, f.t * 0.5 + j, a=a, res=int(size * 1.3))
        elif cell.ch:
            emoji(f.c, cell.ch, gx, gy - 20, size * 0.8, a=a, scale=k)
        if cell.label:
            text(f.c, cell.label, gx, gy + size * 0.6, fit(cell.label, 36, 800, cw * 0.94, 18), 800, a=a)


def k_swarm(f, cue, x, y, s, rot, a):
    """Many small things gathering round a point (microbes, bees, coins...)."""
    it = cue.item
    rng = np.random.default_rng(len(cue.item.ch or "m") + it.n)
    n = int(it.n * smooth(ramp(f.t, cue.t0, max(0.3, it.dur * 3))))
    size = it.size or 40
    for j in range(it.n):
        ang = rng.random() * 6.28 + f.t * (0.3 + rng.random() * 0.5)
        rad = it.radius * (0.55 + rng.random() * 0.6)
        jitter = 0.8 + rng.random() * 0.5
        if j >= n:
            continue
        px, py = x + rad * math.cos(ang), y + rad * math.sin(ang) * 1.2
        if it.ch in (None, "microbe"):
            microbe(f.c, px, py, size * 0.55 * jitter, f.t, j * 1.3, a)
        else:
            emoji(f.c, it.ch, px, py, size * jitter, a=a, rot=20 * math.sin(f.t * 3 + j))


def k_particles(f, cue, x, y, s, rot, a):
    """Weather and motion: wind streaks, rain, sideways glints, snow, sparks, bubbles across the frame."""
    it = cue.item
    rng = np.random.default_rng(5 + it.n)
    col = it.color or {"rain": (0.6, 0.75, 1.0), "sparks": (1.0, 0.7, 0.2), "snow": (1, 1, 1)}.get(it.particles,
                                                                                                    (0.85, 0.92, 1.0))
    W, H, t = f.W, f.H, f.t
    for j in range(it.n):
        sp, off, yy0 = 0.9 + rng.random(), rng.random(), rng.random()
        ph = (t * sp + off) % 1.0
        if it.particles in ("streaks", "sideways"):
            yy = y - it.radius + yy0 * 2 * it.radius
            x0 = -100 + ph * (W + 200)
            glint = 0.5 + 0.5 * math.sin(t * 20 + j)
            ln = 110 if it.particles == "streaks" else 70
            f.c.drawLine(x0, yy, x0 + ln, yy + (8 if it.particles == "sideways" else 0),
                         P(*col, a * 0.7 * (glint if it.particles == "sideways" else math.sin(ph * math.pi)), stroke=4))
        elif it.particles == "rain":
            xx = (rng.random() * W + 60 * ph) % W
            yy = -60 + ph * (H + 120)
            f.c.drawLine(xx, yy, xx - 8, yy + 46, P(*col, 0.65 * a, stroke=3))
        elif it.particles == "snow":
            xx = (rng.random() * W + 40 * math.sin(t + j)) % W
            f.c.drawCircle(xx, -20 + ph * (H + 40), 3 + 4 * off, P(*col, 0.8 * a))
        elif it.particles == "sparks":
            ang = off * 6.28
            r = ph * it.radius
            f.c.drawCircle(x + r * math.cos(ang), y + r * math.sin(ang), 4 * (1 - ph) + 1,
                           P(*col, a * (1 - ph), blend=skia.BlendMode.kPlus))
        else:  # bubbles
            xx = x - it.radius + yy0 * 2 * it.radius
            f.c.drawCircle(xx + 10 * math.sin(t * 3 + j), y + it.radius - ph * 2 * it.radius, 6 + 10 * off,
                           P(*col, 0.6 * a * (1 - ph), stroke=3))


def k_shock(f, cue, x, y, s, rot, a):
    """A shockwave: rings bursting out from a point, with an optional emoji at the centre."""
    q = ramp(f.t, cue.t0, 0.7)
    for r in range(3):
        rr = 60 + 420 * clamp(q - r * 0.15)
        f.c.drawCircle(x, y, rr, P(1, 1, 1, (1 - q) * 0.8 * a, stroke=10 - 2 * r))
    if cue.item.ch:
        emoji(f.c, cue.item.ch, x, y, cue.item.size or 220, a=a * (1 - ramp(f.t, cue.t0 + 0.9, 0.3)),
              scale=pop(f.t, cue.t0))


def k_line(f, cue, x, y, s, rot, a):
    """A stroke drawn from (x, y) to (x2, y2): crossing something out, pointing, a path."""
    it = cue.item
    q = ease_out(ramp(f.t, cue.t0, 0.25))
    f.c.drawLine(x, y, lerp(x, it.x2, q), lerp(y, it.y2, q), P(*(it.color or (0.9, 0.1, 0.1)), a, stroke=it.width))


def k_meter(f, cue, x, y, s, rot, a):
    """A thermometer-style gauge whose level slides from level_from to level_to over dur."""
    it = cue.item
    h = it.size or 450
    k = ease_out(ramp(f.t, cue.t0, max(0.2, it.dur * 2)))
    lvl = lerp(it.level_from, it.level_to, k)
    col = it.color or (0.2, 0.6, 1.0)
    c = f.c
    c.drawRRect(skia.RRect.MakeRectXY(skia.Rect(x - 26, y - h / 2, x + 26, y + h / 2), 26, 26), P(0.9, 0.95, 1, 0.9 * a))
    top = y + h / 2 - 30 - (h - 70) * lvl
    c.drawRRect(skia.RRect.MakeRectXY(skia.Rect(x - 14, top, x + 14, y + h / 2 - 10), 14, 14), P(*col, a))
    c.drawCircle(x, y + h / 2 + 20, 48, P(*col, a))
    if it.text:
        text(c, it.text, x, y + h / 2 + 110, 34, 700, a=a)


def k_counter(f, cue, x, y, s, rot, a):
    """A number counting up to its value over dur, landing with a pop."""
    it = cue.item
    k = ease_out(ramp(f.t, cue.t0, max(0.2, it.dur * 2)))
    size = it.size or 120
    sc = s * (1 + 0.12 * (1 - back_out(ramp(f.t, cue.t0 + it.dur * 2, 0.3))) * (k >= 1))
    f.c.save()
    f.c.translate(x, y)
    f.c.scale(sc, sc)
    text(f.c, counter_text(it, k), 0, size * 0.36, size, 900, col=it.color or (1, 0.86, 0.18), a=a, stroke=12, glow=12)
    f.c.restore()


def k_ring(f, cue, x, y, s, rot, a):
    """A countdown ring that fills until its `until` cue, then shows a lock."""
    it = cue.item
    end = cue.t1 if cue.t1 is not None else cue.t0 + max(0.5, it.dur * 4)
    q = clamp((f.t - cue.t0) / max(0.3, end - cue.t0))
    r = (it.size or 100) / 2
    path = skia.Path()
    path.addArc(skia.Rect(x - r, y - r, x + r, y + r), -90, 360 * q)
    a_end = a if cue.t1 is None else 1.0
    f.c.drawPath(path, P(*(it.color or (1, 0.86, 0.18)), a_end, stroke=12))
    emoji(f.c, it.ch or ("🔒" if q >= 1 else "⏳"), x, y, r * 1.2, a=a_end)


def k_darken(f, cue, x, y, s, rot, a):
    f.c.drawRect(skia.Rect(0, 0, f.W, f.H), P(0, 0, 0, cue.item.amount * a * smooth(ramp(f.t, cue.t0, 0.25))))


def k_glow(f, cue, x, y, s, rot, a):
    """A big soft light: a star close by, a fire, a warning. Radial, from colour to nothing."""
    it = cue.item
    r = it.size or 520
    col = it.color or (1, 0.8, 0.4)
    g = skia.Paint(AntiAlias=True)
    g.setShader(skia.GradientShader.MakeRadial((x, y), r, [argb(1, 0.95, 0.75, a), argb(*col, 0.6 * a),
                                                            argb(*col, 0)], [0.0, 0.45, 1.0]))
    f.c.drawCircle(x, y, r, g)


def k_source(f, cue, x, y, s, rot, a):
    """Where the fact comes from, as a quiet chip: 'NASA: “...”'."""
    pill(f.c, x, y, cue.item.text, cue.item.size or 32, bg=(0.06, 0.08, 0.16), fg=(0.82, 0.88, 1.0), a=a,
         border=(0.35, 0.5, 0.9))


DRAW = {"body": k_body, "emoji": k_emoji, "text": k_text, "card": k_card, "row": k_row, "grid": k_grid,
        "swarm": k_swarm, "particles": k_particles, "shock": k_shock, "line": k_line, "meter": k_meter,
        "counter": k_counter, "ring": k_ring, "darken": k_darken, "glow": k_glow, "source": k_source}
# where a kind sits when the writer gives no position, as fractions of the frame (portrait / landscape)
HOME = {"body": (0.5, 0.45), "source": (0.5, 0.67), "text": (0.5, 0.6), "card": (0.5, 0.6), "row": (0.5, 0.67),
        "grid": (0.5, 0.48), "counter": (0.5, 0.62), "meter": (0.1, 0.42), "ring": (0.5, 0.39)}
assert set(DRAW) == set(REQUIRED), set(DRAW) ^ set(REQUIRED)


# ---------------------------------------------------------------- the frame
def title(f: Frame, sh: Shot, k: float, gone: float):
    ti = sh.scene.title
    if not ti:
        return
    a = k * (1 - gone) * (1 - f.ask_on)  # the closing question is drawn in the same top band
    if sh.title_until is not None:
        a *= 1 - smooth(ramp(f.t, sh.title_until - 0.35, 0.3))
    y = f.H * 0.13 - 40 * (1 - k)
    if ti.rank:
        pill(f.c, f.W / 2, y - 92, ti.rank, 30, bg=(0.85, 0.12, 0.12), a=a, scale=pop(f.t, sh.start + 0.05))
    size = fit(ti.text, 92, 900, f.W * 0.89, 50)
    text(f.c, ti.text, f.W / 2, y + 20, size, 900, a=a, stroke=12, glow=12)
    if ti.sub:
        text(f.c, ti.sub, f.W / 2, y + 92, fit(ti.sub, 44, 600, f.W * 0.9, 30), 600, col=(0.85, 0.9, 1.0),
             a=a * smooth(ramp(f.t, sh.start + 0.3, 0.4)), glow=8)


def draw_shot(f: Frame, sh: Shot):
    k, gone = scene_alpha(sh, f.t)
    slide = sh.scene.transition == "slide"
    dx = (f.W * (1 - k) - f.W * gone) if slide else 0.0
    fade = 1.0 if slide else k * (1 - gone)
    title(f, sh, k, gone)
    for cue in sh.cues:
        free = cue.t1 is not None and cue.t1 > sh.end  # spans past its scene: drawn without the scene's exit
        if not free and f.t > sh.end + LEAVE_S:
            continue
        if free and f.t > cue.t1 + 0.35:
            continue
        p = place(f, cue, *rest(f, sh, cue.item))
        if p is None:
            continue
        x, y, s, rot, a = p
        if not free and slide:
            if cue.item.kind not in ("darken", "particles", "glow"):
                x += dx
            if cue.item.kind in ("darken", "particles", "glow", "source", "text", "card", "counter", "ring"):
                a *= 1 - gone
        elif not free:
            a *= fade
        DRAW[cue.item.kind](f, cue, x, y, s, rot, a)


def tint_at(comp: Compiled, t: float):
    shots = comp.shots
    i = max([n for n, sh in enumerate(shots) if t >= sh.start] or [0])
    if i == 0:
        return shots[0].scene.tint
    k = smooth(ramp(t, shots[i].start, 0.6))
    return tuple(lerp(a, b, k) for a, b in zip(shots[i - 1].scene.tint, shots[i].scene.tint))


def captions(f: Frame, comp: Compiled):
    words = comp.clock.words
    live = [ch for ch in CHUNKS_CACHE.setdefault(id(comp), comp.clock.chunks()) if ch[0] <= f.t < ch[1]]
    cy = comp.film.caption_y or f.H * (0.79 if f.H > f.W else 0.86)
    for t0, t1, idx in live[-1:]:
        ws = [words[i]["word"].replace("—", " ").strip().upper() for i in idx]
        size = 84 if f.H > f.W else 64
        sp = font(size, 900).measureText(" ")
        wd = [measure(w, size, 900) for w in ws]
        total = sum(wd) + sp * (len(wd) - 1)
        while total > f.W * 0.9 and size > 48:
            size -= 4
            sp = font(size, 900).measureText(" ")
            wd = [measure(w, size, 900) for w in ws]
            total = sum(wd) + sp * (len(wd) - 1)
        s = back_out(ramp(f.t, t0, 0.16))
        f.c.save()
        f.c.translate(f.W / 2, cy)
        f.c.scale(0.85 + 0.15 * s, 0.85 + 0.15 * s)
        x = -total / 2
        for i, w, d in zip(idx, ws, wd):
            nxt = words[i + 1]["start"] if i + 1 < len(words) else 1e9
            col = (1.0, 0.86, 0.18) if words[i]["start"] <= f.t < nxt else (1, 1, 1)
            text(f.c, w, x, size * 0.36, size, 900, col=col, align="left", stroke=14, glow=10)
            x += d + sp
        f.c.restore()


CHUNKS_CACHE: dict[int, list] = {}


def render_frame(comp: Compiled, t: float) -> np.ndarray:
    W, H = comp.film.size
    surf = skia.Surface.MakeRaster(skia.ImageInfo.Make(W, H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType))
    c = surf.getCanvas()
    ask = comp.film.ask
    f = Frame(c, W, H, t, ask_on=smooth(ramp(t, comp.clock.end - ask.sec - 0.3, 0.3)) if ask else 0.0)
    i = max([n for n, sh in enumerate(comp.shots) if t >= sh.start] or [0])
    background(c, t, tint_at(comp, t), W, H, stars=comp.shots[i].scene.stars)
    for j, sh in enumerate(comp.shots):  # earlier shots first: the outgoing scene exits under the incoming one
        if sh.start - 0.5 <= t <= max([sh.end + LEAVE_S] + [cu.t1 + 0.35 for cu in sh.cues if cu.t1 is not None]):
            draw_shot(f, sh)
    vignette(c, W, H)
    captions(f, comp)
    if ask:
        a0 = comp.clock.end - ask.sec
        if t > a0:
            k = pop(t, a0, 0.4)
            a = 1 - smooth(ramp(t, comp.end - 0.4, 0.4))
            size = fit(ask.text, 44, 800, W * 0.86, 30)
            w = measure(ask.text, size, 800) + size * 2
            c.save()
            c.translate(W / 2, H * 0.078)
            c.scale(k, k)
            c.drawRRect(skia.RRect.MakeRectXY(skia.Rect(-w / 2, -62, w / 2, 62), 62, 62), P(1, 0.86, 0.18, 0.97 * a))
            text(c, ask.text, 0, 16, size, 800, col=(0.08, 0.08, 0.1), a=a)
            c.restore()
    fade = smooth(ramp(t, 0, 0.25)) * (1 - smooth(ramp(t, comp.end - 0.5, 0.5)))
    if fade < 1:
        c.drawRect(skia.Rect(0, 0, W, H), P(0, 0, 0, 1 - fade))
    return surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
