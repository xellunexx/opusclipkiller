"""Beat timing, segment rendering and the final mux. Audio comes only from the Kokoro WAV."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from . import media
from .script import Script, word_count

TAIL_SEC = 0  # shorts v2: the picture ends with the last word, so the cut back to the first line reads as a loop (was 0.6)
HOOK_SEC = 2.6


def _key(tok: str) -> str:
    return re.sub(r"[^a-z0-9]", "", tok.lower())


def align_words(script: Script, asr_words: list[dict]) -> list[dict]:
    """Caption words = the script's own words, timed by the speech recognizer.

    The recognizer only supplies timings: it mishears homophones ('flu' -> 'flew', 'cull' -> 'call') and splits
    hyphens, so its text never reaches the screen. Script tokens are matched to recognizer tokens in order;
    unmatched script tokens share the time span of the recognizer tokens they replace (or the gap they sit in)."""
    from difflib import SequenceMatcher

    toks = [t for b in script.beats for t in b.text.split()]
    asr = merge_tokens(asr_words)
    if not asr:
        raise ValueError("no recognizer words to time the captions")
    sk, ak = [_key(t) for t in toks], [_key(w["word"]) for w in asr]
    out: list[dict | None] = [None] * len(toks)
    # SequenceMatcher(a=script, b=recognizer): 'delete' = script tokens the recognizer did not transcribe (a dash,
    # a swallowed 'the'), 'insert' = recognizer-only tokens ('uh', 'percent' for '%'), 'replace' = misheard words
    for op, i1, i2, j1, j2 in SequenceMatcher(None, sk, ak, autojunk=False).get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                out[i1 + k] = {"word": toks[i1 + k], "start": asr[j1 + k]["start"], "end": asr[j1 + k]["end"]}
        elif op == "insert":
            continue  # nothing of the script is there; the words on screen stay the script's
        else:
            if op == "replace":
                t0, t1 = asr[j1]["start"], asr[j2 - 1]["end"]
            else:  # 'delete': time the script tokens into the gap they sit in
                t0 = asr[j1 - 1]["end"] if j1 > 0 else 0.0
                t1 = asr[j1]["start"] if j1 < len(asr) else t0 + 0.3 * (i2 - i1)
            t1 = max(t1, t0 + 0.05 * (i2 - i1))
            step = (t1 - t0) / (i2 - i1)
            for k in range(i2 - i1):
                out[i1 + k] = {"word": toks[i1 + k], "start": round(t0 + k * step, 3),
                               "end": round(t0 + (k + 1) * step, 3)}
    missing = [toks[i] for i, w in enumerate(out) if w is None]
    if missing:
        raise ValueError(f"caption alignment left script tokens untimed: {missing[:5]}")
    return out


MIN_BEAT_SEC = 0.1


def beat_spans_aligned(script: Script, words: list[dict], audio_len: float) -> list[tuple[float, float]]:
    """Exact beat boundaries: aligned words are the script's tokens in order, so beat i starts at its first token.
    No minimum beat length is padded in: padding a short beat ('Why?') pushed every later picture behind its
    words (measured 0.37 s in the 2026-12-04 review)."""
    counts = [len(b.text.split()) for b in script.beats]
    if sum(counts) != len(words) or not all(counts):
        raise ValueError(f"aligned words {len(words)} != script tokens {sum(counts)} (beat token counts {counts})")
    starts, acc = [], 0
    for c in counts:
        starts.append(0.0 if not starts else float(words[acc]["start"]))
        acc += c
    spans: list[tuple[float, float]] = []
    for i, s in enumerate(starts):
        s = max(s, spans[-1][1]) if spans else s
        e = starts[i + 1] if i + 1 < len(starts) else audio_len + TAIL_SEC
        spans.append((s, max(e, s + MIN_BEAT_SEC)))
    return spans


def frame_dur(s: float, e: float) -> float:
    """Segment length that ends exactly on the frame of the absolute boundary e, so per-segment rounding never
    accumulates across beats."""
    fps = media.FPS
    return max(1, round(e * fps) - round(s * fps)) / fps


def beat_words(script: Script, words: list[dict], spans: list[tuple[float, float]]) -> list[list[dict]]:
    """Aligned words per beat, with times relative to the beat start."""
    out, acc = [], 0
    for b, (s, _) in zip(script.beats, spans):
        n = len(b.text.split())
        out.append([{**w, "start": w["start"] - s, "end": w["end"] - s} for w in words[acc:acc + n]])
        acc += n
    return out


def _ass_escape(text: str) -> str:
    return re.sub(r"[{}\\]", "", text).replace("\n", " ")


def _caption_text(text: str) -> str:
    """A caption word as drawn. Brackets are dropped: a quoted "(or 1 billion tons)" is split over 3-word lines, and
    viewers read "(OR" on one line and "TONS)" on the next (2026-12-04). Display only: the voice, the evidence check
    (values.guard runs on the undropped text) and the word order are unchanged."""
    return re.sub(r"[()\[\]]", "", _ass_escape(text))


def _ts(t: float) -> str:
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


GLUE_RE = re.compile(r"^[,.%:;!?'’)\]\-–—]")


def merge_tokens(words: list[dict]) -> list[dict]:
    """Whisper splits '10,000' into '10' + ',000'; glue tokens that start with punctuation onto the previous word."""
    out: list[dict] = []
    for w in words:
        tok = str(w["word"]).strip()
        if not tok:
            continue
        if out and GLUE_RE.match(tok):
            out[-1] = {**out[-1], "word": out[-1]["word"] + tok, "end": w["end"]}
            if "show" in out[-1]:
                out[-1]["show"] += str(w.get("show", tok))
        else:
            out.append({**w, "word": tok, "start": float(w["start"]), "end": float(w["end"])})
    return out


CAPTION_MAX_CHARS = 20  # a third word joins a line only if the line stays this short
CAPTION_KINETIC_MAX_CHARS = 16  # 1-line eye-tracking cap so kinetic captions fit a single row inside 760px safe box


def caption_lines(words: list[dict], max_words: int = 3, max_gap: float = 0.6,
                  max_chars: int = CAPTION_MAX_CHARS, sentence_break: bool = False,
                  single_line: bool = False) -> list[list[dict]]:
    """Up to 3 words per caption line, but never so much text that libass wraps it to a 3rd row: two words wrap to
    at most two rows, and three words only share a line when together they are short (measured 2026-12-04:
    'Transportation infrastructure unemployment' painted rows 1102..1348, outside the 2-row caption band).
    When `single_line` is set (kinetic captions), enforce `CAPTION_KINETIC_MAX_CHARS` on every multi-unit join so
    captions stay 1 line for mobile foveal eye-tracking inside the right-rail UI safe zone.
    Words sharing a number group ("g", set by the evidence slots) are never split across lines: a group is one unit,
    and a group that does not fit beside other words gets its own line.
    `sentence_break` (kinetic captions): a line never runs on past a sentence end, so the last word of one thought
    and the first of the next are not read as one phrase ("TOGETHER. THE SUN", 2026-12-13 Sun render)."""
    eff_max_chars = min(max_chars, CAPTION_KINETIC_MAX_CHARS) if single_line else max_chars
    units: list[list[dict]] = []
    for w in words:
        if units and w.get("g") is not None and units[-1][-1].get("g") == w.get("g"):
            units[-1].append(w)
        else:
            units.append([w])
    lines: list[list[dict]] = []
    for u in units:
        cur = lines[-1] if lines else None
        joined = len(" ".join(x["word"] for x in [*(cur or []), *u]))
        char_ok = (joined <= eff_max_chars) if single_line else (len(cur or []) + len(u) <= 2 or joined <= eff_max_chars)
        weak_last_slot = cur is not None and _weak(u) and len(cur) + len(u) >= max_words
        fits = cur is not None and len(cur) + len(u) <= max_words and u[0]["start"] - cur[-1]["end"] <= max_gap and (
            char_ok) and not (
            sentence_break and SENTENCE_END.search(str(cur[-1]["word"]))) and not (
            PHRASE_END.search(str(cur[-1]["word"]))) and not weak_last_slot
        if fits:
            cur.extend(u)
        else:
            lines.append(list(u))
    # a line that still ends on a joining word (closed by a gap or the character limit) hands it to the next line
    # when that line has room and the two are one phrase
    for k in range(len(lines) - 1):
        a, b = lines[k], lines[k + 1]
        if len(a) > 1 and _weak([a[-1]]) and len(b) < max_words and b[0]["start"] - a[-1]["end"] <= max_gap:
            joined = len(" ".join(x["word"] for x in [a[-1], *b]))
            if joined <= eff_max_chars or (not single_line and len(b) + 1 <= 2):
                b.insert(0, a.pop())
    return lines


# a caption line never ends on one of these: the phrase it opens belongs on the next line ("NEEDS LIGHT, A" /
# "DOT DIMMING A" / "STAR.", planet render 2026-12-16)
WEAK_LINE_END = frozenset({"a", "an", "the", "of", "to", "in", "on", "at", "for", "by", "with", "from", "and", "or",
                           "but", "as", "is", "that", "its", "their", "your"})
PHRASE_END = re.compile(r"[,;:—–-][\"'”’)\]]*$")


def _weak(unit: list[dict]) -> bool:
    """A single joining word that is not part of a number group, and does not end a sentence or phrase ("is.",
    "from?" close their line)."""
    tok = str(unit[0]["word"]) if len(unit) == 1 else ""
    return len(unit) == 1 and unit[0].get("g") is None and not SENTENCE_END.search(tok) and \
        not PHRASE_END.search(tok) and re.sub(r"[^\w']", "", tok).lower() in WEAK_LINE_END


# One source of truth for where burned-in text sits; charts.py keeps its drawings out of these bands.
CAPTION_FONT, CAPTION_MARGIN_V, CAPTION_OUTLINE = 76, 560, 8   # bottom-aligned 1-line sweet spot (3.96% height)
HOOK_FONT, HOOK_MARGIN_V, HOOK_OUTLINE = 96, 400, 4            # top-aligned box, up to 2 lines (v2; was 84, 230)
HOOK_TOP_MIN = 384  # shorts v2: 20% of 1920, the Shorts player's top UI zone; no hook pixel at or above this row
# ---- kinetic captions (viral craft v2, 2026-12-13) -----------------------------------------------------------------
# The classic captions were static: a 3-word line with the spoken word in yellow, no entrance, no emphasis. Kinetic
# captions keep the same band, font and line rules and add: a pop-in on every new line, gold for the spoken word,
# orange for a power word (a number, or a turn word such as BUT / NEVER / SNAP), a gold hook box that pops in, and a
# stat badge for every quoted number, so a viewer with the sound off still gets the figures.
GOLD, ORANGE, WHITE = "&H0000D4FF&", "&H001F5AFF&", "&H00FFFFFF&"   # #FFD400, #FF5A1F (ASS colours are BGR)
LINE_POP = r"{\fscx92\fscy92\t(0,70,\fscx104\fscy104)\t(70,130,\fscx100\fscy100)}"
HOOK_POP = (r"{\1c&H00000000&\3c&H0000D4FF&\fscx86\fscy86\t(0,90,\fscx104\fscy104)"
            r"\t(90,170,\fscx100\fscy100)}")
HOOK_POP_DARK = r"{\fscx92\fscy92\t(0,90,\fscx102\fscy102)\t(90,170,\fscx100\fscy100)}"
POWER_WORDS = frozenset((
    "but", "yet", "except", "instead", "until", "unless", "never", "nothing", "nobody", "impossible", "wrong",
    "snap", "snaps", "snapped", "flip", "flips", "flipped", "break", "breaks", "rip", "rips", "tear", "tears",
    "explode", "explodes", "erupt", "erupts", "collapse", "collapses", "vanish", "vanishes", "twist", "twists",
    "why", "wait", "watch", "secret", "hidden", "darkness", "bombs",
))
BADGE_FONT, BADGE_PAD = 80, 16
BADGE_ROWS_AFTER_HOOK = (424, 596)   # top rows of the two badge rows once the hook has left its band (396..644)
BADGE_ROWS_WITH_HOOK = (700, 872)    # while the hook is up: under it, in the free rows above the captions
POWER_SCALE = 110                    # a power word is drawn this much larger (%) while it is the spoken word
BADGE_SEC = 2.6
BADGE_MAX_W = 696
ARIAL_BLACK_FILE = Path("C:/Windows/Fonts/ariblk.ttf")
ARIAL_BLACK_CELL = 1.41              # libass sizes a font by ascender + descender; for Arial Black that is 1.41 em


def is_power_word(word: dict) -> bool:
    """A caption word drawn in the accent colour: part of a quoted number group, a token with a digit, or a turn
    word of POWER_WORDS."""
    shown = str(word.get("show", word["word"]))
    return word.get("g") is not None or any(c.isdigit() for c in shown) or _key(shown) in POWER_WORDS


def _text_width(text: str, font_px: int) -> float:
    """Width in frame pixels of `text` in the caption font at an ASS font size (measured with Pillow; a per-letter
    estimate when the font file is missing)."""
    try:
        from PIL import ImageFont
        return float(ImageFont.truetype(str(ARIAL_BLACK_FILE), max(1, round(font_px / ARIAL_BLACK_CELL)))
                     .getlength(text))
    except Exception:
        return 0.47 * font_px * len(text)


def plan_badges(words: list[dict], *, hook_until: float, end: float, hook_blocked: bool = False) -> list[dict]:
    """Stat badges for the quoted numbers of a Short. `words` are caption words (cli._caption_words): each number
    group ("g") that holds a digit becomes one badge with the group's own display text, shown from the moment its
    first word is spoken for BADGE_SEC. Two badges can be up at once (two rows): the first figure stays while the
    second arrives, so "25 EARTH DAYS" and "36 EARTH DAYS" are read against each other. `hook_blocked`: something
    else is drawn under the hook (the scale picture), so no badge appears while the hook is up."""
    groups: list[list[dict]] = []
    for w in merge_tokens(words):
        if w.get("g") is None:
            continue
        if groups and groups[-1][-1].get("g") == w.get("g"):
            groups[-1].append(w)
        else:
            groups.append([w])
    out: list[dict] = []
    for grp in groups:
        text = " ".join(t for t in (_caption_text(str(x.get("show", x["word"]))) for x in grp) if t)
        text = text.strip(" .,;:!?\"'“”‘’–—-")
        if not any(c.isdigit() for c in text):
            continue
        start = max(0.0, float(grp[0]["start"]) - 0.04)
        with_hook = start < hook_until + 0.1
        if with_hook and hook_blocked:
            continue
        stop = min(start + BADGE_SEC, end)
        if with_hook:
            stop = max(stop, min(hook_until, end))   # stays in its row under the hook until the hook has gone
        if stop - start < 0.6:
            continue
        up = [b for b in out if b["end"] > start + 0.2 and (b["with_hook"] == with_hook or (b["start"] < hook_until < stop))]
        row = 0 if all(b["row"] != 0 for b in up) else 1
        for b in up:
            if b["row"] == row:          # both rows busy: the older badge in this row makes way
                b["end"] = round(start, 3)
        out.append({"text": text, "start": round(start, 3), "end": round(stop, 3), "row": row, "with_hook": with_hook})
    return out


def _badge_events(badges: list[dict], *, climax_at: float | None = None) -> list[str]:
    events = []
    for b in badges:
        y = (BADGE_ROWS_WITH_HOOK if b["with_hook"] else BADGE_ROWS_AFTER_HOOK)[b["row"]]
        text = _caption_text(b["text"])
        size = BADGE_FONT
        width = _text_width(text, size)
        while width > BADGE_MAX_W and size > 36:   # glyph widths do not scale exactly with the size: step down
            size = max(36, min(size - 1, int(size * BADGE_MAX_W / width)))
            width = _text_width(text, size)
        ms = max(1, round((b["end"] - b["start"]) * 1000))
        cx = 468
        is_climax_badge = climax_at is not None and (climax_at - 0.15) <= float(b["start"]) <= (climax_at + 6.0)
        accent = ORANGE if is_climax_badge else GOLD
        color_tag = rf"\1c{accent}" if is_climax_badge else ""
        pop = (rf"{{\an8\pos({cx},{y})\fs{size}{color_tag}\fad(0,140)\fscx60\fscy60"
               rf"\t(0,90,\fscx108\fscy108)\t(90,170,\fscx100\fscy100)}}")
        events.append(f"Dialogue: 2,{_ts(b['start'])},{_ts(b['end'])},Badge,,0,0,0,,{pop}{text}")
        bar_w, bar_y = round(width + 2 * BADGE_PAD), round(y + size * LINE_H + BADGE_PAD + 10)
        bar_x = max(48, min(888 - bar_w, round(cx - bar_w / 2)))
        bar = (rf"{{\an7\pos({bar_x},{bar_y})\bord0\shad0\1c{accent}\fad(120,140)"
               rf"\t(0,{ms},\fscx0)\p1}}m 0 0 l {bar_w} 0 {bar_w} 8 0 8{{\p0}}")
        events.append(f"Dialogue: 2,{_ts(b['start'])},{_ts(b['end'])},Badge,,0,0,0,,{bar}")
        if is_climax_badge:
            # Directional vector reticle arrow pointing inward to the Wave-2 climax figure (inside X: 48..888 safe box)
            arr_x = max(56, bar_x - 36)
            arr_y = y + round(size * 0.45)
            vec = (rf"{{\an7\pos({arr_x},{arr_y})\bord0\shad0\1c{ORANGE}\fad(80,140)\p1}}"
                   r"m 0 0 l 24 14 0 28 6 14{\p0}")
            events.append(f"Dialogue: 2,{_ts(b['start'])},{_ts(b['end'])},Badge,,0,0,0,,{vec}")
    return events


def _progress_hud_events(*, end_t: float, twist_at: float | None, climax_at: float | None) -> list[str]:
    """3-Stage Goal-Gradient HUD indicator (Kolenda / Kivetz 2006 First-Step-Completed effect) in top-left safe zone."""
    if end_t <= 4.0:
        return []
    t1 = 1.5
    t2 = twist_at if (twist_at is not None and twist_at > t1 + 1.0) else round(end_t * 0.30, 2)
    t3 = climax_at if (climax_at is not None and climax_at > t2 + 1.0) else round(end_t * 0.68, 2)
    stages = [
        (t1, min(t2, end_t), GOLD, "STAGE 1/3"),
        (min(t2, end_t), min(t3, end_t), GOLD, "STAGE 2/3"),
        (min(t3, end_t), end_t, ORANGE, "STAGE 3/3"),
    ]
    out: list[str] = []
    for idx, (s0, s1, col, label) in enumerate(stages, 1):
        if s1 - s0 < 0.25:
            continue
        for seg_i in range(3):
            bx = 632 + seg_i * 44
            seg_col = col if seg_i < idx else "&H64888888&"
            bar = rf"{{\an7\pos({bx},316)\bord0\shad0\1c{seg_col}\p1}}m 0 0 l 36 0 36 8 0 8{{\p0}}"
            out.append(f"Dialogue: 2,{_ts(s0)},{_ts(s1)},Default,,0,0,0,,{bar}")
        tag = rf"{{\an9\pos(880,306)\fs24\bord2\shad0\1c{col}}}{label}"
        out.append(f"Dialogue: 2,{_ts(s0)},{_ts(s1)},Default,,0,0,0,,{tag}")
    return out
# The original channel keeps its old hook: its charts put their title at y=520 (charts.TITLE_Y), inside the v2 band.
ORIGINAL_HOOK_FONT, ORIGINAL_HOOK_MARGIN_V = 84, 230


def hook_style(kind: str = "mode_b") -> tuple[int, int]:
    """(font size, top margin) of the hook for a channel kind.
    `original` preserves the legacy (84, 230) band for backward compatibility; `original_v2` and `mode_b` use the
    Shorts v2 (96, 400) band below the top 20% UI zone (paired with shifted charts TITLE_Y=640 / AX_TOP=740)."""
    return (ORIGINAL_HOOK_FONT, ORIGINAL_HOOK_MARGIN_V) if kind == "original" else (HOOK_FONT, HOOK_MARGIN_V)
LINE_H = 1.25


def hook_problems(hook_text: str, workdir: Path, kind: str = "mode_b", *, _measure_fit: bool = True) -> list[str]:
    """Render the hook alone with libass and measure the rows and columns it paints: it must stay inside the hook
    band (2 rows) and inside the frame. A measured gate, because libass wraps long words into a 3rd row."""
    import matplotlib.image as mpimg
    import numpy as np

    ass, png = workdir / "_hook_probe.ass", workdir / "_hook_probe.png"
    try:
        build_ass([], hook_text, 1.0, ass, kind=kind)
        media.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                   f"color=c=gray:s={media.W}x{media.H}:r={media.FPS}:d=1", "-vf", f"ass={ass.name}", "-ss", "0.5",
                   "-frames:v", "1", png.name], cwd=workdir, timeout=120)
        img = mpimg.imread(png)[..., :3]
    finally:
        ass.unlink(missing_ok=True)
    png.unlink(missing_ok=True)
    mask = np.abs(img - img[5, 5]).max(axis=2) > 0.05
    rows, cols = np.where(mask.any(axis=1))[0], np.where(mask.any(axis=0))[0]
    if not len(rows):
        return ["HOOK_NOT_RENDERED"]
    top, bottom = hook_band(kind)
    probs = []
    if rows[0] < top or rows[-1] > bottom:
        fix = "use fewer or shorter words"
        fit = _fitting_prefix(hook_text.split(), workdir, kind) if _measure_fit else ""
        if fit:
            fix = (f"only '{fit}' ({len(fit)} characters) fits the 2 lines, measured on this hook: keep it to about "
                   f"{len(fit)} characters or use shorter words")
        probs.append(f"HOOK_TOO_TALL:rows {rows[0]}..{rows[-1]} outside {top}..{bottom}; {fix}")
    if kind != "original" and rows[0] <= hook_top_min():
        probs.append(f"HOOK_IN_TOP_ZONE:row {rows[0]} <= {hook_top_min()} (top 20% of the frame)")
    if cols[0] < 6 or cols[-1] > media.W - 7:
        probs.append(f"HOOK_TOO_WIDE:cols {cols[0]}..{cols[-1]}; use shorter words")
    return probs


def _fitting_prefix(words: list[str], workdir: Path, kind: str) -> str:
    """The most leading words that still render inside the hook band (binary search; '' if not even one fits)."""
    lo, hi = 0, len(words)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if hook_problems(" ".join(words[:mid]), workdir, kind=kind, _measure_fit=False):
            hi = mid - 1
        else:
            lo = mid
    return " ".join(words[:lo])


_HOOK_SAMPLE = "Why does the sun sometimes go quiet before the biggest storms of the year hit Earth"


@lru_cache(maxsize=4)
def hook_capacity(kind: str = "mode_b", samples: int = 8) -> tuple[int, str]:
    """(characters, a fitting text): the most hook characters that fit the 2-line band whatever the words, measured
    with the same render as hook_problems on the channel's own hook words, shown in capitals as the screen shows them.
    For several starting words it finds the shortest text that no longer fits; the limit is one character under the
    shortest of those (word breaks make it vary: a 34-character hook wrapped to 3 lines under the old hand-written
    "<= 36 characters", live contest 2026-12-16)."""
    import json
    import tempfile

    from .config import DATA
    from .evidence import display_quote

    hooks = []
    for p in sorted(DATA.glob("scripts/*/*.json"))[-40:]:
        try:
            raw = str(json.loads(p.read_text(encoding="utf-8")).get("hook_text") or "")
        except (OSError, ValueError, AttributeError):
            continue
        hooks.append(re.sub(r"\{q:[A-Za-z0-9_]+\|([^{}]+)\}", r"\1", raw))
    words = display_quote(" ".join(h for h in hooks if h) or _HOOK_SAMPLE).split()
    best: tuple[int, str] | None = None
    with tempfile.TemporaryDirectory(prefix="studio_hookcap_") as tmp:
        for start in range(0, max(1, len(words) - 12), max(1, (len(words) - 12) // samples or 1))[:samples]:
            run = words[start:start + 14]
            fit = _fitting_prefix(run, Path(tmp), kind)
            n_fit = len(fit.split()) if fit else 0
            if n_fit >= len(run):
                continue
            limit = len(" ".join(run[:n_fit + 1])) - 1
            if best is None or limit < best[0]:
                best = (limit, fit)
    if best is None:
        raise RuntimeError("hook_capacity: no sample overflowed the hook band")
    return best


def caption_band(h: int = 1920) -> tuple[int, int]:
    """(top, bottom) pixel rows, top-origin, that the captions may cover."""
    bottom = h - CAPTION_MARGIN_V + CAPTION_OUTLINE
    return int(bottom - 2 * CAPTION_FONT * LINE_H - CAPTION_OUTLINE), int(bottom)


def hook_top_min(h: int = 1920) -> int:
    """The lowest pixel row of the top 20% zone that the hook box must stay below."""
    return int(HOOK_TOP_MIN * h / 1920)


def hook_until(spans: list[tuple[float, float]]) -> float:
    """When the hook leaves the screen: HOOK_SEC even when beat 1 is shorter (shorts v2; it was capped at beat 1's
    end, so a 1.8 s first line took the hook away early), but never after the video ends."""
    return min(HOOK_SEC, spans[-1][1]) if spans else HOOK_SEC


def hook_band(kind: str = "mode_b") -> tuple[int, int]:
    """(top, bottom) pixel rows of the hook box (2 lines of HOOK_FONT); its top stays below the top 20% zone."""
    font, margin = hook_style(kind)
    top = margin - HOOK_OUTLINE if kind == "original" else max(margin - HOOK_OUTLINE, hook_top_min() + 1)
    return int(top), int(top + 2 * font * LINE_H + 2 * HOOK_OUTLINE)


def ass_header(kind: str = "mode_b") -> str:
    """ASS_HEADER with the hook style of a channel kind (hook_style)."""
    font, margin = hook_style(kind)
    return ASS_HEADER.replace(f"Style: Hook,Arial Black,{HOOK_FONT},", f"Style: Hook,Arial Black,{font},").replace(
        f",{HOOK_OUTLINE},0,8,48,192,{HOOK_MARGIN_V},1", f",{HOOK_OUTLINE},0,8,48,192,{margin},1")


ASS_HEADER = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial Black,{CAPTION_FONT},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{CAPTION_OUTLINE},2,2,48,192,{CAPTION_MARGIN_V},1
Style: Badge,Arial Black,{BADGE_FONT},&H0000D4FF,&H0000D4FF,&H28000000,&H96000000,-1,0,0,0,100,100,1,0,3,{BADGE_PAD},0,8,48,192,0,1
Style: Hook,Arial Black,{HOOK_FONT},&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,3,{HOOK_OUTLINE},0,8,48,192,{HOOK_MARGIN_V},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


_SIG_STOPWORDS = frozenset({
    "the", "a", "an", "and", "or", "of", "in", "on", "at", "to", "for", "from", "with", "by", "as",
    "is", "are", "was", "were", "be", "been", "being", "it", "its", "this", "that", "these", "those",
    "into", "over", "than", "then", "also", "just", "very", "more", "most", "right", "across", "around",
})


def signaling_words(words: list[dict]) -> list[dict]:
    """Filter verbatim words into Mayer Keyword/Number Signaling bursts (keeps numbers, power words & 2-3 key nouns/verbs per sentence)."""
    if not words:
        return []
    sents: list[list[dict]] = [[]]
    for w in words:
        sents[-1].append(w)
        if SENTENCE_END.search(str(w.get("word", ""))):
            sents.append([])
    sents = [s for s in sents if s]
    out: list[dict] = []
    for sent in sents:
        keep_idx: set[int] = set()
        for i, w in enumerate(sent):
            if is_power_word(w):
                keep_idx.add(i)
        if not keep_idx or len(keep_idx) < min(2, len(sent)):
            cands = [
                (i, len(re.sub(r"[^a-zA-Z]", "", str(w.get("show", w["word"])))))
                for i, w in enumerate(sent)
                if i not in keep_idx and _key(str(w["word"])) not in _SIG_STOPWORDS
            ]
            cands = [c for c in cands if c[1] >= 3]
            cands.sort(key=lambda kv: (-kv[1], kv[0]))
            budget = max(2, min(4, (len(sent) + 2) // 3))
            for i, _ in cands[: max(0, budget - len(keep_idx))]:
                keep_idx.add(i)
            if not keep_idx and sent:
                keep_idx.add(0)
                if len(sent) > 1:
                    keep_idx.add(len(sent) - 1)
        out.extend(sent[i] for i in sorted(keep_idx))
    return out or list(words)


def _srt_ts(t: float) -> str:
    ms = max(0, round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(words: list[dict], path: Path) -> Path:
    """Write a full verbatim .srt sidecar file (closed captions) from aligned words."""
    cues = caption_lines(merge_tokens(words), max_words=6, max_chars=38, sentence_break=True)
    blocks: list[str] = []
    for idx, grp in enumerate(cues, 1):
        start = float(grp[0]["start"])
        end = max(start + 0.10, float(grp[-1]["end"]))
        if idx < len(cues):
            end = min(end, float(cues[idx][0]["start"]))
        line = " ".join(str(w.get("word", "")).strip() for w in grp if str(w.get("word", "")).strip())
        if line:
            blocks.append(f"{idx}\n{_srt_ts(start)} --> {_srt_ts(end)}\n{line}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


# a caption line stays on after its last word until the next line starts, for at most this long: the aligner can end
# a word early ("COPPERFIELD?" showed 0.1 s, magician Zoom Out 2026-12-18), and a line needs time to be read
CAPTION_HOLD_SEC = 0.8
# Script.ask (operator 2026-12-18) is the top banner for the last seconds of the narration
ASK_SEC = 4.0


def build_ass(words: list[dict], hook_text: str, hook_until: float, path: Path,
              highlight: str = "&H0000FFFF&", kind: str = "mode_b", *, kinetic: bool = False,
              badges: list[dict] | None = None, twist_at: float | None = None,
              climax_at: float | None = None, deep_70s: bool = False,
              show_stage_hud: bool = False, ask: str | None = None) -> None:
    """Word-highlighted captions (3 words per line) plus the top hook line, optional stat badges,
    and optional 3-Stage Goal-Gradient HUD progress indicator (`show_stage_hud=True`)."""
    from .values import guard

    guard(hook_text, ask, *[str(w.get("show", w["word"])) for w in words], *[b["text"] for b in badges or []])
    hook_tag = (HOOK_POP_DARK if deep_70s else HOOK_POP) if kinetic else ""
    events = [f"Dialogue: 1,{_ts(0)},{_ts(hook_until)},Hook,,0,0,0,,{hook_tag}"
              f"{_ass_escape(hook_text)}"]
    if ask and words:
        last = max(float(w["end"]) for w in words)
        events.append(f"Dialogue: 1,{_ts(max(hook_until, last - ASK_SEC))},{_ts(last)},Hook,,0,0,0,,{hook_tag}"
                      f"{_ass_escape(ask)}")
    events += _badge_events(badges or [], climax_at=climax_at)
    if deep_70s and kinetic and show_stage_hud:
        end_t = max(
            [hook_until, *(float(w.get("end", 0.0)) for w in words), *(float(b.get("end", 0.0)) for b in badges or [])]
        )
        events += _progress_hud_events(end_t=end_t, twist_at=twist_at, climax_at=climax_at)
    caps: list[tuple[float, float, str]] = []
    lines = caption_lines(merge_tokens(words), sentence_break=kinetic, single_line=kinetic)
    for k, line in enumerate(lines):
        nxt = lines[k + 1][0]["start"] if k + 1 < len(lines) else None
        for i, w in enumerate(line):
            start = w["start"]
            end = line[i + 1]["start"] if i + 1 < len(line) else w["end"]
            if i + 1 == len(line) and nxt is not None:   # an aligner-clipped last word stays readable
                end = max(end, min(nxt, w["end"] + CAPTION_HOLD_SEC))
            end = max(end, start + 0.05)
            colour = (ORANGE if is_power_word(w) else GOLD) if kinetic else highlight
            # a power word also grows while it is spoken; not on a line's first event, whose pop-in owns the scale
            grow = kinetic and i > 0 and is_power_word(w)
            on = f"{{\\c{colour}\\fscx{POWER_SCALE}\\fscy{POWER_SCALE}}}" if grow else f"{{\\c{colour}}}"
            off = "{\\c&H00FFFFFF&\\fscx100\\fscy100}" if grow else "{\\c&H00FFFFFF&}"
            shown = []
            for j, other in enumerate(line):
                t = _caption_text(str(other.get("show", other["word"].upper())))
                if not t:
                    continue  # a token that was only a bracket draws nothing
                shown.append(f"{on}{t}{off}" if j == i else t)
            caps.append((start, end, (LINE_POP if kinetic and i == 0 else "") + " ".join(shown)))
    # Caption events never overlap: libass stacks overlapping events on one layer, so a token timed into a zero
    # gap (an untranscribed dash) drew its line twice and then raised it a row (second review C41). Each event
    # ends where the next one starts; an event left with no time is dropped (its word still shows in its line).
    for k, (start, end, text) in enumerate(caps):
        if k + 1 < len(caps):
            end = min(end, caps[k + 1][0])
        if end - start >= 0.01:
            events.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Default,,0,0,0,,{text}")
    path.write_text(ass_header(kind) + "\n".join(events) + "\n", encoding="utf-8")


# the spoken word of an event: the one word between a colour tag (yellow, or gold / orange in kinetic captions) and
# the tag that returns to white
HIGHLIGHT_RE = re.compile(r"\{\\c&H00(?!FFFFFF)[0-9A-F]{6}&[^}]*\}(.*?)\{\\c&H00FFFFFF&[^}]*\}")


# Review of 2026-12-04: one picture ran on for about 10 s through the key explanation. No shot is longer than this
# (qc.mode_b_checks measures the rendered segments and the visual holds between them).
MAX_SHOT_SEC = 2.4  # shorts v2 (2026-12-13): faster cuts; qc.mode_b_checks gets this same value as max_shot (was 4.0)
DEEP70S_CALM_MAX_SHOT_SEC = 3.0
DEEP70S_FAST_MAX_SHOT_SEC = 2.0


@dataclass(frozen=True)
class SegmentSpec:
    """Phase-2 Hybrid Visual Dispatcher seam: resolves contiguous beats into frame-exact footage or HyperFrames spans."""
    start_frame: int
    end_frame: int
    kind: Literal["footage", "hf_insert"]
    beat_indices: tuple[int, ...]
    insert_id: str | None = None
    payload: Any = None


def plan_segments(script: Script, spans: list[tuple[float, float]]) -> list[SegmentSpec]:
    """Resolve script beats + aligned spans into normalized, non-overlapping frame-exact SegmentSpec spans.
    Contiguous beats sharing an identical `beat.insert` definition merge into one unbroken `hf_insert` SegmentSpec."""
    fps = media.FPS
    specs: list[SegmentSpec] = []
    i = 0
    prev_end = 0
    n = min(len(script.beats), len(spans))
    while i < n:
        ins = getattr(script.beats[i], "insert", None)
        if ins is None:
            s_f = max(prev_end, round(spans[i][0] * fps))
            e_f = max(s_f + 1, round(spans[i][1] * fps))
            specs.append(SegmentSpec(s_f, e_f, "footage", (i,), None, None))
            prev_end = e_f
            i += 1
            continue
        j = i + 1
        while (
            j < n
            and getattr(script.beats[j], "insert", None) is not None
            and script.beats[j].insert.insert_id == ins.insert_id
            and script.beats[j].insert == ins
        ):
            j += 1
        s_f = max(prev_end, round(spans[i][0] * fps))
        e_f = max(s_f + 1, round(spans[j - 1][1] * fps))
        specs.append(SegmentSpec(s_f, e_f, "hf_insert", tuple(range(i, j)), ins.insert_id, ins))
        prev_end = e_f
        i = j
    return specs


def dispatch_segments(
    segments: list[SegmentSpec],
    *,
    render_footage_fn,
    render_insert_fn=None,
) -> None:
    """Dispatch planned `SegmentSpec` spans to the footage renderer or Phase-2 HyperFrames insert renderer."""
    for seg in segments:
        if seg.kind == "footage":
            render_footage_fn(seg)
        else:
            if render_insert_fn is None:
                raise RuntimeError(
                    f"PHASE2_INSERT_RENDERER_UNCONFIGURED:insert_id={seg.insert_id!r} requires Phase-2 HyperFrames insert renderer"
                )
            render_insert_fn(seg)


MIN_SHOT_SEC = 1.5  # whole-sentence Shorts (2026-12-16): short sentences are grouped so no shot is a flash


def role_max_shot(role: str | None, *, deep_70s: bool = False) -> float:
    """Pattern-interrupt shot pacing for 70s Shorts: calmer 2.8-3.0s shots during physics mechanism comprehension,
    contrasted with faster 1.8-2.0s cuts during hook and escalation."""
    if deep_70s and role in ("setup", "mechanism"):
        return DEEP70S_CALM_MAX_SHOT_SEC
    if deep_70s and role in ("hook", "escalation"):
        return DEEP70S_FAST_MAX_SHOT_SEC
    return MAX_SHOT_SEC


def sub_shots_for_role(span: tuple[float, float], role: str | None, *, deep_70s: bool = False,
                       words: list[dict] | None = None) -> list[float]:
    """The beat's shots at its role's pace: cut between sentences when the aligned words are given (sentence_shots),
    in equal slices otherwise."""
    max_shot = role_max_shot(role, deep_70s=deep_70s)
    return sentence_shots(span, words, max_shot) if words else sub_shots(span, max_shot)


def sentence_shots(span: tuple[float, float], words: list[dict], max_shot: float,
                   min_shot: float = MIN_SHOT_SEC) -> list[float]:
    """Shots of one beat that change picture only between sentences (operator, 2026-12-16: "never change render mid
    sentence"). `words`: the beat's aligned words, times relative to the beat start (beat_words). A cut sits in the
    middle of the pause after a sentence's last word. From each cut the next is the latest pause within max_shot that
    is at least min_shot away; when no pause is that close, the sentence is long and holds one shot (its camera move
    keeps the picture moving). A cut that would leave a tail under min_shot is dropped. No words: equal slices."""
    s, e = span
    if not words:
        return sub_shots(span, max_shot)
    pauses = [s + (w["end"] + nxt["start"]) / 2 for w, nxt in zip(words, words[1:])
              if SENTENCE_END.search(str(w["word"]))]
    cuts, at = [], s
    while True:
        ok = [p for p in pauses if p - at >= min_shot and e - p >= min_shot]
        if not ok:
            break
        near = [p for p in ok if p - at <= max_shot]
        at = max(near) if near else min(ok)
        cuts.append(at)
    bounds, split = [s, *cuts, e], [s]
    for a, b in zip(bounds, bounds[1:]):
        # operator 2026-12-16: the picture follows the sentence; a group longer than its longest sentence allows is cut
        # at its sentence ends, even into a short shot (never under SPLIT_FLOOR_SEC)
        if b - a > _hold_limit(a - s, b - s, words, max_shot):
            split += [p for p in pauses if a + SPLIT_FLOOR_SEC <= p <= b - SPLIT_FLOOR_SEC]
        split.append(b)
    return [frame_dur(a, b) for a, b in zip(split, split[1:])]


HOLD_SLACK_SEC = MIN_SHOT_SEC  # a held sentence may also carry its pauses and one merged short sentence
SPLIT_FLOOR_SEC = 0.8          # the shortest picture a sentence split may leave


def _hold_limit(a: float, b: float, words: list[dict], base: float) -> float:
    """How long the shot (a, b) (times relative to the beat start) may hold: its longest sentence plus HOLD_SLACK_SEC,
    never under `base`."""
    longest, first = 0.0, None
    for k, w in enumerate(words):
        first = w["start"] if first is None else first
        if SENTENCE_END.search(str(w["word"])) or k == len(words) - 1:
            longest = max(longest, min(w["end"], b) - max(first, a))
            first = None
    return round(max(base, longest + HOLD_SLACK_SEC), 3)


def shot_hold_limits(span: tuple[float, float], words: list[dict], durs: list[float], base: float) -> list[float]:
    """QC's hold limit for each shot of one beat (the same rule sentence_shots cuts by); no words: max(base, shot)."""
    out, t = [], 0.0
    for d in durs:
        out.append(_hold_limit(t, t + d, words, base) if words else round(max(base, d), 3))
        t += d
    return out


def sub_shots(span: tuple[float, float], max_shot: float = MAX_SHOT_SEC) -> list[float]:
    """Split a beat into shots of at most max_shot seconds, so the picture changes every few seconds. Each shot
    ends on the frame of its absolute cut time, so rounding never accumulates."""
    s, e = span
    n = max(1, math.ceil((e - s) / max_shot))
    cuts = [s + k * (e - s) / n for k in range(n + 1)]
    return [frame_dur(cuts[k], cuts[k + 1]) for k in range(n)]


SENTENCE_END = re.compile(r"[.!?][\"'”’)\]]*$")


def shot_lines(beat_text: str, beat_words: list[dict], shots: list[float]) -> list[str]:
    """The narration spoken over each shot of one beat: every sentence of the beat that is being spoken at any time
    during the shot. `beat_words` are the beat's aligned words (one per token of beat_text, times relative to the
    beat start, as beat_words() returns them)."""
    toks = beat_text.split()
    sentences, cur = [], []
    for k, tok in enumerate(toks):
        cur.append(k)
        if SENTENCE_END.search(tok) or k == len(toks) - 1:
            sentences.append(cur)
            cur = []
    times = []
    for idx in sentences:
        ws = [beat_words[k] for k in idx if k < len(beat_words)]
        times.append((min(w["start"] for w in ws), max(w["end"] for w in ws)) if ws else (0.0, 0.0))
    out, t0 = [], 0.0
    for dur in shots:
        t1 = t0 + dur
        hit = [" ".join(toks[k] for k in idx) for idx, (a, b) in zip(sentences, times) if a < t1 and b > t0]
        out.append(" ".join(hit) if hit else beat_text)
        t0 = t1
    return out


def _badge_fontfile() -> str | None:
    for cand in (
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
    ):
        if cand.is_file():
            return cand.as_posix().replace(":", r"\:")
    return None


def render_native_vertical_segment(src: str, start: float, dur: float, out: Path, *,
                                   badge: str | None = None, move: dict | None = None) -> None:
    """Render a native vertical (e.g. 1080x1920 SVS) video segment full-frame with NO blurred bars.
    Unconditionally strips audio via `-an` (SVS assets may contain third-party music).
    Optionally overlays a subtle top-left provenance badge ('CAMERA' or 'VISUALIZATION')."""
    frames = media.frame_count(dur)
    z = media.zoom_expr(move, frames)
    if z is None:
        vf = (f"fps={media.FPS},scale={media.W}:{media.H}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={media.W}:{media.H},setsar=1")
    else:  # the camera move, resampled from twice the frame (media._moving_band does the same for the band)
        vf = (f"fps={media.FPS},scale={2 * media.W}:{2 * media.H}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={2 * media.W}:{2 * media.H},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1"
              f":s={media.W}x{media.H}:fps={media.FPS},setsar=1")
    if badge:
        clean = re.sub(r"[^A-Z0-9 _-]", "", badge.upper())[:24]
        if clean:
            ff_font = _badge_fontfile()
            font_opt = f"fontfile='{ff_font}':" if ff_font else ""
            vf += (f",drawtext={font_opt}text='{clean}':x=56:y=304:fontsize=24:fontcolor=white@0.75:"
                   f"box=1:boxcolor=black@0.45:boxborderw=8")
    vf += ",format=yuv420p"
    media.run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}", "-t", f"{dur + 1.0:.3f}", "-i", src,
        "-an",
        "-vf", vf,
        "-r", str(media.FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-frames:v", str(frames), str(out),
    ])


def sharp_coverage_vertical(src_w: int, src_h: int) -> float:
    """Measure sharp row fraction for a native vertical source rendered via render_native_vertical_segment."""
    import tempfile
    import numpy as np

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        noise = f"nullsrc=s={src_w}x{src_h}:r={media.FPS}:d=1,geq=lum='random(1)*255':cb=128:cr=128"
        src = root / "probe_vert_src.mp4"
        out = root / "probe_vert_out.mp4"
        media.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", noise, "-c:v", "libx264",
                   "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv420p", str(src)])
        render_native_vertical_segment(str(src), 0.0, 0.5, out)
        g = media._gray_frame(out, 0.25, "null")
    rows = np.abs(np.diff(g, axis=1)).mean(axis=1)
    return float((rows > media.SHARP_ROW_GRADIENT).sum()) / media.H


def overlay_graphic(video: Path, png: Path, windows: list[tuple[float, float]], out: Path) -> None:
    """Burn a full-frame RGBA picture (scale.draw_compare) over the video during the given (start, end) windows."""
    enable = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in windows)
    media.run(["ffmpeg", "-y", "-v", "error", "-i", video.name, "-loop", "1", "-i", png.name, "-filter_complex",
               f"[0:v][1:v]overlay=0:0:shortest=1:enable='{enable}',format=yuv420p[v]", "-map", "[v]",
               "-r", str(media.FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out.name],
              cwd=out.parent)


def concat(segments: list[Path], out: Path) -> None:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.name}'\n" for p in segments), encoding="utf-8")
    media.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy", out.name],
              cwd=out.parent)


def final_mux(video: Path, vo: Path, ass: Path, out: Path, *, vf_pre: str = "", mastered: bool = False) -> None:
    """Burn captions + hook, loudness-normalise the voice to about -14 LUFS, pad the voice with silence to exactly the
    video's length.

    `vf_pre` (look.final_filter): the grade and flashes, run on the picture before the captions are drawn on it.
    `mastered`: the audio is studio.mixer's finished mix (voice + bed + effects). loudnorm is left out for it: its
    dynamic mode levels everything toward one loudness, which would pull the bed up in every pause and flatten the
    sub drops. The level is then set by normalize_loudness alone (one measured gain under a true-peak limiter).

    Video and voice go through separate filtergraphs, and the pad is finite. Measured 2026-12-04 (neutron-star
    render, ffmpeg 9.1): with both chains in one -filter_complex graph and an endless `apad`, ffmpeg put six ~3 s
    jumps into the audio timestamps and stopped feeding the video at frame 1118 of 1301, so -shortest never saw the
    video end and the mux hit its 30-minute timeout. Separate graphs: clean audio, all frames, 9 s."""
    length = media.duration(video)
    media.run(["ffmpeg", "-y", "-v", "error", "-i", video.name, "-i", vo.name, "-map", "0:v:0", "-map", "1:a:0",
               "-filter:v", (f"{vf_pre}," if vf_pre else "") + f"ass={ass.name}",
               "-filter:a", ("" if mastered else "loudnorm=I=-14:TP=-1.5:LRA=11,")
               + f"aresample=48000,apad=whole_dur={length:.6f}",
               "-c:v", "libx264", "-preset", "medium", "-crf", "19",
               "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
               "-color_primaries", "bt709", "-color_trc", "bt709",
               "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
               out.name], cwd=out.parent, timeout=1800)


TARGET_LUFS = -14.0
DEFAULT_TRUE_PEAK_DB = -2.0


# mode_b & original (Slice 2 unified): the limiter takes loudness off speech peaks, so the gain is measured and
# corrected, from the untouched input, up to LIMIT_PASSES times with level=false at 192 kHz oversampling.
LIMIT_PASSES = 3
LIMIT_TOLERANCE = 0.3


def normalize_loudness(path: Path, *, tolerance: float = 1.0, true_peak_db: float | None = DEFAULT_TRUE_PEAK_DB,
                       max_true_peak_db: float | None = None) -> dict:
    """Single-pass loudnorm lands near, not on, the target; correct with a 192 kHz true-peak limiter (video stream
    copied). Slice 2 unifies the -2.0 dBFS ceiling across BOTH original and mode_b so neither channel ever clips
    above -1.0 dBTP."""
    ceiling_db = DEFAULT_TRUE_PEAK_DB if true_peak_db is None else true_peak_db
    max_tp = ceiling_db + 1.0 if max_true_peak_db is None else max_true_peak_db
    return _limited_gain(path, ceiling_db, max_tp)


def master_loudness_wav(in_wav: Path, out_wav: Path, *, ceiling_db: float = -2.5,
                        max_true_peak_db: float = -1.0) -> dict:
    """Loudness-master a stereo/mono PCM WAV at 192 kHz sox + true-peak limiter BEFORE single-pass AAC muxing.
    Avoids double lossy AAC transcoding while holding EBU R128 integrated loudness near TARGET_LUFS (-14 LUFS) and
    leaving >=2.5 dB headroom for final AAC overshoot."""
    before, _ = media.loudness_and_peak(in_wav)
    if before is None:
        if in_wav.resolve() != out_wav.resolve():
            out_wav.write_bytes(in_wav.read_bytes())
        return {"before": None, "gain_db": 0.0, "after": None, "true_peak": None, "ceiling_db": ceiling_db}
    gain, passes = round(TARGET_LUFS - before, 2), []
    cur_ceiling_db = ceiling_db
    for k in range(max(LIMIT_PASSES, 4)):
        ceiling = round(10 ** (cur_ceiling_db / 20), 4)
        cand = out_wav.with_name(f"{out_wav.stem}.pass{k}.wav")
        af = (f"volume={gain}dB,aresample=192000:resampler=soxr,alimiter=limit={ceiling}:level=false:attack=1:release=50,"
              f"aresample=48000:resampler=soxr")
        media.run(["ffmpeg", "-y", "-v", "error", "-i", in_wav.name, "-af", af, "-c:a", "pcm_s16le", cand.name],
                  cwd=out_wav.parent)
        after, peak = media.loudness_and_peak(cand)
        ok_peak = peak is not None and peak <= max_true_peak_db
        passes.append({"file": cand, "gain_db": gain, "after": after, "true_peak": peak,
                       "ceiling_db": cur_ceiling_db, "counts": after is not None and ok_peak})
        if not ok_peak and peak is not None:
            overshoot = max(0.3, peak - max_true_peak_db + 0.3)
            cur_ceiling_db = round(cur_ceiling_db - overshoot, 2)
            gain = round(gain - overshoot * 0.5, 2)
            continue
        if passes[-1]["counts"] and abs(after - TARGET_LUFS) <= LIMIT_TOLERANCE:
            break
        if after is not None:
            gain = round(gain + TARGET_LUFS - after, 2)
    counted = [p for p in passes if p["counts"]]
    keep = min(counted, key=lambda p: abs(p["after"] - TARGET_LUFS)) if counted else passes[0]
    keep["file"].replace(out_wav)
    for p in passes:
        p["file"].unlink(missing_ok=True)
    return {"before": before, "gain_db": keep["gain_db"], "after": keep["after"], "true_peak": keep["true_peak"],
            "ceiling_db": keep["ceiling_db"], "passes": [{k: v for k, v in p.items() if k != "file"} for p in passes]}


def _limited_gain(path: Path, true_peak_db: float, max_true_peak_db: float) -> dict:
    """mode_b: gain to TARGET_LUFS, then a limiter that does NOT auto-level (level=false), run at 192 kHz so
    inter-sample peaks are caught (ceiling -2.0 dBFS measured -1.9 dBTP after AAC on the neutron-star voice). Each
    pass re-encodes the untouched input with the gain corrected by what the last pass missed; a pass counts only if
    its own measured true peak is at or under max_true_peak_db (the file QC measures is that pass's file). The
    counted pass nearest the target is kept; if none counts, the first pass is kept and QC refuses it."""
    before, _ = media.loudness_and_peak(path)
    if before is None:
        return {"before": None, "gain_db": 0.0, "after": None, "true_peak": None, "ceiling_db": true_peak_db}
    gain, cur_ceil_db, passes = round(TARGET_LUFS - before, 2), true_peak_db, []
    for k in range(LIMIT_PASSES):
        ceiling = round(10 ** (cur_ceil_db / 20), 4)
        out = path.with_name(f"{path.stem}.gain{k}.mp4")
        af = (f"volume={gain}dB,aresample=192000,alimiter=limit={ceiling}:level=false:attack=1:release=50,"
              f"aresample=48000")
        media.run(["ffmpeg", "-y", "-v", "error", "-i", path.name, "-map", "0:v", "-map", "0:a", "-c:v", "copy",
                   "-af", af, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out.name], cwd=path.parent)
        after, peak = media.loudness_and_peak(out)
        passes.append({"file": out, "gain_db": gain, "after": after, "true_peak": peak,
                       "counts": after is not None and peak is not None and peak <= max_true_peak_db})
        if not passes[-1]["counts"] and peak is not None:
            overshoot = max(0.3, peak - max_true_peak_db + 0.3)
            cur_ceil_db = round(cur_ceil_db - overshoot, 2)
            gain = round(gain - overshoot * 0.5, 2)
            continue
        if abs(after - TARGET_LUFS) <= LIMIT_TOLERANCE:
            break
        gain = round(gain + TARGET_LUFS - after, 2)
    counted = [p for p in passes if p["counts"]]
    keep = min(counted, key=lambda p: abs(p["after"] - TARGET_LUFS)) if counted else passes[0]
    keep["file"].replace(path)
    for p in passes:
        p["file"].unlink(missing_ok=True)
    return {"before": before, "gain_db": keep["gain_db"], "after": keep["after"], "true_peak": keep["true_peak"],
            "ceiling_db": true_peak_db, "passes": [{k: v for k, v in p.items() if k != "file"} for p in passes]}
