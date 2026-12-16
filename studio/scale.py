"""mode_b scale picture (script field `compare`): a small thing on one pan of a balance, a big thing on the other,
one figure above. Drawn by the pipeline from the script, checked against what beat 1 already says.

Review of 2026-12-04 (neutron-star Short): "Nothing in the video shows a sugar cube next to a mountain. Add a simple
graphic of exactly that, with the '1 billion tons' figure, in the first two seconds and again on the closing line.
Made by the pipeline, not by hand."

What reaches the screen is limited to what the voice and the evidence gate already said:
- the figure is a {q:<fact id>|<excerpt>} placeholder whose excerpt passes the evidence gate's own excerpt rule
  (studio.evidence.excerpt_problems, the rule hook and card excerpts use) against a clause of that fact spoken in
  beat 1, and it is drawn in beat 1's display form (the same tokens the captions show);
- each label is a phrase spoken in beat 1."""

from __future__ import annotations

import re
from pathlib import Path

from . import evidence, media
from .assemble import SENTENCE_END, _caption_text, caption_band, hook_band

OPEN_SEC = 2.0          # shown from 0 s to here, then again from the closing sentence to the end
FONT_DIR = Path(r"C:\Windows\Fonts")
FIGURE_FONT = "ariblk.ttf"   # Arial Black, the caption font
LABEL_FONT = "arialbd.ttf"
GAP = 26                # clear pixels kept between the panel and the hook and caption bands


def _norm(tok: str) -> str:
    return re.sub(r"[^a-z0-9]", "", tok.lower())


def _figure_parts(figure: str) -> tuple[str, str] | None:
    m = evidence.PH_RE.fullmatch(figure.strip())
    if not m or m.group(1) != "q" or "|" not in m.group(2):
        return None
    fid, excerpt = m.group(2).split("|", 1)
    return fid.strip(), excerpt.strip()


def compare_problems(script, ex) -> list[str]:
    """Problems of script.compare, [] when there is none. `script` is the raw script, `ex` its expansion."""
    c = getattr(script, "compare", None)
    if c is None:
        return []
    probs: list[str] = []
    parts = _figure_parts(c.figure)
    if parts is None:
        return ["COMPARE_FIGURE_FORMAT:the figure must be exactly one {q:<fact id>|<excerpt>}"]
    fid, excerpt = parts
    if fid not in {f.id for f in script.facts}:
        probs.append(f"COMPARE_FIGURE_UNKNOWN_ID:{fid}")
    clauses = [m.group(2).split("|", 1)[1] for m in evidence.PH_RE.finditer(script.beats[0].text)
               if m.group(1) == "q" and "|" in m.group(2) and m.group(2).split("|", 1)[0].strip() == fid]
    found, first = False, None
    for clause in clauses:
        ep, _ = evidence.excerpt_problems(clause, excerpt, "compare.figure", frozenset())
        if not ep:
            found = True
            break
        first = first or ep
    if not found:
        probs += first or [f"COMPARE_FIGURE_NOT_SPOKEN_IN_BEAT_1:{excerpt!r}"]
    spoken = " " + " ".join(_norm(t) for t in ex.surfaces["beat[1].text"].split()) + " "
    for name, label in (("small_label", c.small_label), ("big_label", c.big_label)):
        if " " + " ".join(_norm(t) for t in label.split()) + " " not in spoken:
            probs.append(f"COMPARE_LABEL_NOT_SPOKEN_IN_BEAT_1:{name}={label!r}")
    return probs


def figure_text(script, ex) -> str:
    """The figure as beat 1's display shows it (the captions' own tokens), brackets dropped like the captions."""
    _, excerpt = _figure_parts(script.compare.figure)
    want = [_norm(t) for t in excerpt.split()]
    surf, disp = ex.surfaces["beat[1].text"].split(), ex.display["beat[1].text"].split()
    if len(surf) != len(disp):
        raise RuntimeError("beat 1 display tokens differ from its spoken tokens")
    norm = [_norm(t) for t in surf]
    for k in range(len(norm) - len(want) + 1):
        if norm[k:k + len(want)] == want:
            text = _caption_text(" ".join(disp[k:k + len(want)]))
            return text.strip(" ,.;:–—-")
    raise RuntimeError(f"figure excerpt not found in beat 1: {excerpt!r}")


def windows(last_beat_text: str, last_beat_words: list[dict], last_beat_start: float,
            audio_len: float) -> list[tuple[float, float]]:
    """When the picture is shown: the first OPEN_SEC seconds, and from the closing sentence of the last beat (its
    first word's start) to the end."""
    toks = last_beat_text.split()
    start_k = 0
    for k, tok in enumerate(toks[:-1]):
        if SENTENCE_END.search(tok):
            start_k = k + 1
    w = last_beat_words[start_k] if start_k < len(last_beat_words) else last_beat_words[-1]
    close = last_beat_start + float(w["start"])
    return [(0.0, min(OPEN_SEC, audio_len)), (max(close, OPEN_SEC), audio_len)]


def panel_box() -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1): inside SHORTS_9_16 safe chrome (x in [48, 888]), between hook and caption bands."""
    return 48, hook_band()[1] + GAP, 888, caption_band()[0] - GAP


def _font(name: str, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONT_DIR / name), size)


def _fit(draw, text: str, name: str, size: int, width: int):
    while size > 20:
        f = _font(name, size)
        if draw.textlength(text, font=f) <= width:
            return f
        size -= 4
    return _font(name, size)


def _cube(d, cx: int, base: int, s: int) -> None:
    """Isometric cube whose lowest corner sits on (cx, base); s = half its drawn width, also its edge height."""
    h, v = s // 2, s
    top = [(cx, base - v), (cx - s, base - h - v), (cx, base - 2 * h - v), (cx + s, base - h - v)]
    left = [(cx - s, base - h), (cx, base), (cx, base - v), (cx - s, base - h - v)]
    right = [(cx + s, base - h), (cx, base), (cx, base - v), (cx + s, base - h - v)]
    edge = (150, 160, 180, 255)
    d.polygon(top, fill=(255, 255, 255, 255), outline=edge)
    d.polygon(left, fill=(214, 220, 232, 255), outline=edge)
    d.polygon(right, fill=(184, 192, 210, 255), outline=edge)


def _sphere(d, cx: int, base: int, r: int) -> None:
    d.ellipse([cx - r, base - 2 * r, cx + r, base], fill=(220, 225, 240, 255), outline=(150, 160, 180, 255), width=3)
    d.ellipse([cx - r // 2, base - 2 * r + r // 4, cx, base - r - r // 4], fill=(255, 255, 255, 255))


def _mountain(d, cx: int, base: int, w: int) -> None:
    h = int(w * 0.85)
    d.polygon([(cx - w // 2, base), (cx, base - h), (cx + w // 2, base)], fill=(112, 120, 138, 255))
    d.polygon([(cx - w // 2 + w // 5, base), (cx + w // 10, base - int(h * 0.55)), (cx + w // 2, base)],
              fill=(86, 94, 112, 255))
    cap = h // 3                       # snow on the top third
    yc, hw = base - h + cap, (w // 2) * cap // h
    d.polygon([(cx - hw, yc), (cx, base - h), (cx + hw, yc), (cx + hw // 3, yc - cap // 5), (cx - hw // 4, yc)],
              fill=(250, 250, 255, 255))


def _city(d, cx: int, base: int, w: int) -> None:
    xs = [(-0.5, 0.35), (-0.32, 0.7), (-0.12, 0.5), (0.05, 0.95), (0.25, 0.6), (0.38, 0.8)]
    bw = w // 6
    for fx, fh in xs:
        x0 = cx + int(fx * w)
        d.rectangle([x0, base - int(fh * w * 0.9), x0 + bw - 6, base], fill=(112, 120, 138, 255))
        for wy in range(base - int(fh * w * 0.9) + 12, base - 10, 22):
            d.rectangle([x0 + 8, wy, x0 + bw - 14, wy + 8], fill=(255, 214, 120, 255))


def draw_compare(c, figure: str, out: Path) -> Path:
    """Full-frame 1080x1920 RGBA picture; transparent outside the panel."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (media.W, media.H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = panel_box()
    d.rounded_rectangle([x0, y0, x1, y1], radius=40, fill=(8, 10, 22, 225), outline=(255, 255, 255, 70), width=3)
    ph = y1 - y0
    f = _fit(d, figure, FIGURE_FONT, 104, x1 - x0 - 80)
    fy = y0 + int(ph * 0.05)
    d.text(((x0 + x1) // 2, fy), figure, font=f, fill=(255, 255, 0, 255), anchor="ma", stroke_width=4,
           stroke_fill=(0, 0, 0, 255))
    # balance: level beam (equal weight), fulcrum, two pans
    cx, beam_y = (x0 + x1) // 2, y0 + int(ph * 0.62)
    lx, rx = x0 + int((x1 - x0) * 0.2), x1 - int((x1 - x0) * 0.2)
    pan_y = beam_y + int(ph * 0.12)
    pan_w = int((x1 - x0) * 0.28)
    d.polygon([(cx, beam_y), (cx - 70, y1 - int(ph * 0.06)), (cx + 70, y1 - int(ph * 0.06))], fill=(170, 176, 190, 255))
    d.rectangle([lx, beam_y - 8, rx, beam_y + 8], fill=(200, 206, 220, 255))
    for px in (lx, rx):
        d.line([(px, beam_y), (px - pan_w // 2, pan_y)], fill=(200, 206, 220, 255), width=4)
        d.line([(px, beam_y), (px + pan_w // 2, pan_y)], fill=(200, 206, 220, 255), width=4)
        d.chord([px - pan_w // 2, pan_y - 22, px + pan_w // 2, pan_y + 22], 0, 180, fill=(200, 206, 220, 255))
    if c.small == "cube":
        _cube(d, lx, pan_y - 2, 26)
    else:
        _sphere(d, lx, pan_y - 2, 24)
    if c.big == "mountain":
        _mountain(d, rx, pan_y - 2, pan_w - 20)
    else:
        _city(d, rx, pan_y - 2, pan_w - 20)
    lf = _font(LABEL_FONT, 46)
    for px, text in ((lx, c.small_label.upper()), (rx, c.big_label.upper())):
        d.text((px, pan_y + 34), text, font=lf, fill=(255, 255, 255, 255), anchor="ma", stroke_width=3,
               stroke_fill=(0, 0, 0, 255))
    im.save(out)
    return out
