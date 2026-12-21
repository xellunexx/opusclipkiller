"""Drawing primitives for code-drawn films (Skia): easing, paints, text with colour emoji, labels, bodies, stars."""
from __future__ import annotations

import math
import re
from functools import lru_cache

import numpy as np
import skia

from . import bodies


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ramp(t, t0, d):
    return clamp((t - t0) / d) if d > 0 else float(t >= t0)


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def back_out(x):
    x = clamp(x)
    return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


def lerp(a, b, x):
    return a + (b - a) * x


def pop(t, t0, d=0.35):
    """Scale for an element appearing at t0 with a small overshoot."""
    return back_out(ramp(t, t0, d))


def P(r, g, b, a=1.0, stroke=0.0, blur=0.0, blend=None):
    p = skia.Paint(AntiAlias=True, Color4f=skia.Color4f(clamp(r), clamp(g), clamp(b), clamp(a)))
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeCap(skia.Paint.kRound_Cap)
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    if blend is not None:
        p.setBlendMode(blend)
    return p


def argb(r, g, b, a=1.0):
    return skia.ColorSetARGB(int(clamp(a) * 255), int(clamp(r) * 255), int(clamp(g) * 255), int(clamp(b) * 255))


SAMPLING = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kNone)
EMOJI_FONT = "Segoe UI Emoji"
TEXT_FONT = "Segoe UI"


@lru_cache(None)
def font(size, weight=400, family=TEXT_FONT):
    tf = skia.Typeface.MakeFromName(family, skia.FontStyle(int(weight), 5, skia.FontStyle.kUpright_Slant))
    f = skia.Font(tf, size)
    f.setSubpixel(True)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    return f


EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF⌀-⏿☀-➿⬀-⯿]")


@lru_cache(None)
def family_of(ch: str) -> str:
    """The font that has this character: colour emoji first for emoji, then the text font, then Skia's own fallback.
    A writer's text can hold any character (the first writer-made film showed '➜' as an empty box: U+279C sits in an
    emoji block, but neither Segoe UI nor Segoe UI Emoji has it)."""
    if EMOJI_RE.match(ch) and skia.Typeface.MakeFromName(EMOJI_FONT, skia.FontStyle()).unicharToGlyph(ord(ch)):
        return EMOJI_FONT
    if skia.Typeface.MakeFromName(TEXT_FONT, skia.FontStyle()).unicharToGlyph(ord(ch)) or ch.isspace():
        return TEXT_FONT
    fb = skia.FontMgr().matchFamilyStyleCharacter(TEXT_FONT, skia.FontStyle(), [], ord(ch))
    return fb.getFamilyName() if fb is not None else TEXT_FONT


def runs(s):
    """Split a line into (text, family) runs, each in a font that has its characters."""
    out, cur, fam = [], "", None
    for ch in s.replace("️", ""):
        f = fam if ch == ZWJ and fam == EMOJI_FONT else family_of(ch)
        if fam is not None and f != fam:
            out.append((cur, fam))
            cur = ""
        cur += ch
        fam = f
    if cur:
        out.append((cur, fam))
    return out


def run_font(size, weight, family):
    return font(size, 400, family) if family == EMOJI_FONT else font(size, weight, family)


ZWJ = chr(0x200D)
JOINED_RE = re.compile(f"[{ZWJ}{chr(0x1F3FB)}-{chr(0x1F3FF)}]")  # a joiner or a skin tone: several characters, one picture


@lru_cache(256)
def shaped(s, size):
    """Skia draws one glyph per character, so an astronaut came out as a man, a joiner mark and a rocket. Its text
    layout joins them."""
    tl = skia.textlayout
    fonts = tl.FontCollection()
    fonts.setDefaultFontManager(skia.FontMgr())
    st = tl.TextStyle()
    st.setFontSize(size)
    st.setFontFamilies([EMOJI_FONT])
    ps = tl.ParagraphStyle()
    ps.setTextStyle(st)
    b = tl.ParagraphBuilder.make(ps, fonts, skia.Unicodes.ICU.Make())
    b.pushStyle(st)
    b.addText(s)
    para = b.Build()
    para.layout(1e5)
    return para


def advance(r, f, fam):
    return shaped(r, f.getSize()).MaxIntrinsicWidth if fam == EMOJI_FONT and JOINED_RE.search(r) else f.measureText(r)


def draw_emoji(c, r, x, y, f, fam, paint):
    """A run at its baseline, like drawString, with joined emoji drawn whole."""
    if not (fam == EMOJI_FONT and JOINED_RE.search(r)):
        c.drawString(r, x, y, f, paint)
        return
    para, size = shaped(r, f.getSize()), f.getSize()
    c.saveLayer(skia.Rect.MakeXYWH(x - size, y - 2 * size, para.MaxIntrinsicWidth + 2 * size, 3 * size), paint)
    para.paint(c, x, y - para.AlphabeticBaseline)
    c.restore()


def measure(s, size, weight=700):
    return sum(advance(r, run_font(size, weight, fam), fam) for r, fam in runs(s))


def fit(s, size, weight, max_w, min_size=40):
    """The largest size up to `size` at which `s` fits in max_w."""
    while measure(s, size, weight) > max_w and size > min_size:
        size -= 4
    return size


def text(c, s, x, y, size, weight=700, col=(1, 1, 1), a=1.0, align="center", stroke=0.0, glow=0.0):
    w = measure(s, size, weight)
    x = x - w / 2 if align == "center" else x - w if align == "right" else x
    if a <= 0.002:
        return w
    for r, fam in runs(s):
        f = run_font(size, weight, fam)
        if fam != EMOJI_FONT:
            if glow:
                c.drawString(r, x, y, f, P(0, 0, 0, 0.8 * a, blur=glow))
            if stroke:
                c.drawString(r, x, y, f, P(0, 0, 0, a, stroke=stroke))
            c.drawString(r, x, y, f, P(*col, a))
        else:
            p = skia.Paint(AntiAlias=True)
            p.setAlphaf(clamp(a))
            draw_emoji(c, r, x, y, f, fam, p)
        x += advance(r, f, fam)
    return w


def emoji(c, ch, x, y, size, a=1.0, rot=0.0, scale=1.0, flip=False, color=None):
    """`flip` mirrors it left to right; `color` recolours it by brightness (shading kept, hue replaced)."""
    if a <= 0.002 or scale <= 0.01:
        return
    ch = ch.replace("️", "")
    fam = family_of(ch[0]) if ch else EMOJI_FONT
    f = font(size, 400, fam)
    w = advance(ch, f, fam)
    c.save()
    c.translate(x, y)
    c.rotate(rot)
    c.scale(-scale if flip else scale, scale)
    p = skia.Paint(AntiAlias=True, Color=skia.ColorWHITE)  # a symbol with no colour glyph is drawn white, not black
    p.setAlphaf(clamp(a))
    if color is not None:
        lum = [0.299, 0.587, 0.114]
        r, g, b = (min(1.0, 1.6 * v) for v in color)  # lift: a mid-grey pixel shows the colour itself
        p.setColorFilter(skia.ColorFilters.Matrix([*(v * r for v in lum), 0, 0, *(v * g for v in lum), 0, 0,
                                                   *(v * b for v in lum), 0, 0, 0, 0, 0, 1, 0]))
    draw_emoji(c, ch, -w / 2, size * 0.36, f, fam, p)
    c.restore()


def pill(c, x, y, s, size=40, bg=(0.08, 0.09, 0.14), fg=(1, 1, 1), a=1.0, scale=1.0, border=None):
    """A rounded label centred on (x, y)."""
    if a <= 0.002 or scale <= 0.01:
        return
    # a writer's quote can be any length: shrink the type until the pill fits the frame around its own centre
    W = c.imageInfo().width()
    room = 2 * max(min(x, W - x) - 0.03 * W, 0.2 * W) / scale
    w = measure(s, size) + size * 1.1
    if w > room:
        size *= room / w
        w = measure(s, size) + size * 1.1
    h = size * 1.6
    c.save()
    c.translate(x, y)
    c.scale(scale, scale)
    r = skia.RRect.MakeRectXY(skia.Rect(-w / 2, -h / 2, w / 2, h / 2), h / 2, h / 2)
    c.drawRRect(r, P(0, 0, 0, 0.45 * a, blur=14))
    c.drawRRect(r, P(*bg, 0.92 * a))
    if border:
        c.drawRRect(r, P(*border, a, stroke=3))
    text(c, s, 0, size * 0.36, size, 700, col=fg, a=a)
    c.restore()


@lru_cache(4)  # a turning body is new every frame; a still one repeats
def _body_image(key, body_json, n, rot_q, tilt, ldir):
    import json
    a = bodies.sphere(json.loads(body_json), n, rot_q / 1000.0, ldir=ldir, tilt=tilt)
    rgba = np.empty(a.shape, np.uint8)
    rgba[..., :3] = (a[..., :3] * a[..., 3:4] * 255 + 0.5).astype(np.uint8)  # premultiplied
    rgba[..., 3] = (a[..., 3] * 255 + 0.5).astype(np.uint8)
    return skia.Image.fromarray(rgba, colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kPremul_AlphaType)


def body(c, b, x, y, d, rot, a=1.0, tilt=0.0, ldir=(-0.6, -0.35, 0.72), res=None):
    """A planet (or star, moon...) of diameter d centred on (x, y), turned by rot radians."""
    if a <= 0.002 or d < 2:
        return
    import json
    n = res or min(900, int(d * 1.12))
    im = _body_image(bodies.key_of(b), json.dumps(b, sort_keys=True), int(n), int(rot * 1000), round(tilt, 3),
                     tuple(ldir))
    p = skia.Paint(AntiAlias=True)
    p.setAlphaf(clamp(a))
    half = d * 1.12 / 2
    c.drawImageRect(im, skia.Rect(x - half, y - half, x + half, y + half), SAMPLING, p)


STARS = np.random.default_rng(3).random((420, 4)).astype(np.float32)


def background(c, t, tint, w, h, focus=None, stars=True):
    """Deep space: a tinted glow round the focus point and slowly drifting, twinkling stars."""
    fx, fy = focus or (w / 2, h * 0.45)
    c.clear(argb(0.012, 0.014, 0.03))
    g = skia.Paint(AntiAlias=True)
    g.setShader(skia.GradientShader.MakeRadial((fx, fy), max(w, h) * 0.58, [argb(*tint, 0.55), argb(*tint, 0.0)],
                                               [0, 1]))
    c.drawRect(skia.Rect(0, 0, w, h), g)
    if stars:
        for x, y, s, ph in STARS:
            xx = (x * w - t * (6 + 14 * s)) % w
            tw = 0.55 + 0.45 * math.sin(t * (1 + 2 * ph) + ph * 20)
            c.drawCircle(xx, y * h, 0.6 + 1.6 * s * s, P(1, 1, 1, (0.25 + 0.6 * s) * tw))


def vignette(c, w, h):
    vg = skia.Paint(AntiAlias=True)
    vg.setShader(skia.GradientShader.MakeRadial((w / 2, h / 2), max(w, h) * 0.65,
                                                [argb(0, 0, 0, 0), argb(0, 0, 0, 0.55)], [0.6, 1.0]))
    c.drawRect(skia.Rect(0, 0, w, h), vg)


def microbe(c, x, y, r, t, ph, a):
    """A cartoon bacterium: a wobbling green capsule with a whipping tail."""
    c.save()
    c.translate(x, y)
    c.rotate(math.degrees(ph) + 20 * math.sin(t * 3 + ph))
    rr = skia.RRect.MakeRectXY(skia.Rect(-r, -r * 0.45, r, r * 0.45), r * 0.45, r * 0.45)
    c.drawRRect(rr, P(0.35, 0.85, 0.35, 0.9 * a))
    c.drawRRect(rr, P(0.1, 0.4, 0.1, a, stroke=3))
    path = skia.Path()
    path.moveTo(-r, 0)
    for s in range(1, 9):
        path.lineTo(-r - s * r * 0.18, math.sin(t * 12 + s + ph) * r * 0.18)
    c.drawPath(path, P(0.3, 0.75, 0.3, a, stroke=3))
    c.drawCircle(r * 0.3, -r * 0.1, r * 0.1, P(0.1, 0.35, 0.1, a))
    c.restore()
