"""Code-drawn visuals for the original channel: every frame is drawn with matplotlib and piped to FFmpeg.
Values come only from the BLS points passed in.

Layout gate (2026-12-04): every frame of every visual is checked. Text that leaves the frame, overlaps other
text, sits on the plotted data line, or enters the caption / hook bands burned in by assemble.py raises
LayoutError, so a broken chart can never reach a render.

Every visual returns what it drew: the visible text strings of every frame ({"frames", "texts"}), so the
on-screen check measures what the viewer saw instead of predicting it (second review C42/C43). Text is drawn
literally: matplotlib's mathtext ate '$' pairs ('$1.20 $6.23' drawn as '1.206.23', C35)."""

from __future__ import annotations

import itertools
import math
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
matplotlib.rcParams["text.parse_math"] = False  # a '$' is a dollar sign, never a math delimiter
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from . import media  # noqa: E402
from .assemble import caption_band, hook_band  # noqa: E402
from .values import axis_years, fmt, guard, month_label  # noqa: E402,F401

W, H, FPS = media.W, media.H, media.FPS
BG, FG, MUTED, UP, DOWN, ACCENT, GRID = "#0d1117", "#f5f5f5", "#8b949e", "#ff5c5c", "#3ddc84", "#ffd400", "#21262d"
for f in ("C:/Windows/Fonts/ariblk.ttf", "C:/Windows/Fonts/arialbd.ttf"):
    if Path(f).exists():
        font_manager.fontManager.addfont(f)
HEAVY = "Arial Black"
BOLD = "Arial"

# layout rows (pixels, top-origin); everything drawn sits between the v2 hook band (<=644) and the caption band,
# except the footer credit, which sits under the captions and above the Shorts player overlay
TITLE_Y, AX_TOP, AX_BOTTOM, FOOTER_Y = 640, 740, 1050, 1430
PROGRESS_Y = 1098  # animated progress/delta accent bar between AX_BOTTOM (1050) and caption_band (1122)
SAFE_X0, SAFE_X1, SAFE_CX = 48.0, 888.0, 468.0
SIDE = SAFE_X0
EDGE = 6


class LayoutError(RuntimeError):
    pass


def fy(y_px: float) -> float:
    return 1 - y_px / H




def _ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def _fig():
    return plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=BG)


def _pipe(out: Path):
    return subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)


def _finish(proc, out: Path) -> None:
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", "replace")
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg chart encode failed for {out.name}: {err[-500:]}")


def _bbox(t, renderer):
    bb = t.get_window_extent(renderer=renderer)
    return bb.x0, H - bb.y1, bb.x1, H - bb.y0  # left, top, right, bottom (top-origin)


def _fit(t, max_w: float, renderer, min_size: float = 10) -> None:
    """Shrink a text until it fits max_w pixels wide."""
    while _bbox(t, renderer)[2] - _bbox(t, renderer)[0] > max_w and t.get_fontsize() > min_size:
        t.set_fontsize(t.get_fontsize() * 0.94)


def _texts(fig):
    out = []
    for t in fig.texts:
        out.append((t, False))
    for ax in fig.axes:
        out += [(t, False) for t in ax.texts]
        if ax.axison:  # only ticks inside the view limits are drawn
            x0, x1 = sorted(ax.get_xlim())
            y0, y1 = sorted(ax.get_ylim())
            out += [(t, True) for t in ax.get_xticklabels() if x0 <= t.get_position()[0] <= x1]
            out += [(t, True) for t in ax.get_yticklabels() if y0 <= t.get_position()[1] <= y1]
    return [(t, tick) for t, tick in out if t.get_visible() and t.get_text().strip() and t.get_alpha() != 0]


def _data_lines(fig):
    """The plotted data lines (thick lines with data), not grid lines, spines or mark rules."""
    return [ln for ax in fig.axes for ln in ax.get_lines()
            if ln.get_visible() and ln.get_linewidth() >= 4 and len(ln.get_xdata()) >= 2]


def _segment_hits_box(p, q, box, pad: float = 2.0) -> bool:
    """Does the screen segment p-q (top-origin pixels) pass through the box (left, top, right, bottom)?"""
    x0, y0, x1, y1 = box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad
    if max(p[0], q[0]) < x0 or min(p[0], q[0]) > x1 or max(p[1], q[1]) < y0 or min(p[1], q[1]) > y1:
        return False
    steps = max(2, int(math.hypot(q[0] - p[0], q[1] - p[1]) / 2))
    for k in range(steps + 1):
        x, y = p[0] + (q[0] - p[0]) * k / steps, p[1] + (q[1] - p[1]) * k / steps
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    return False


def line_hits(ln, box) -> bool:
    pts = ln.get_transform().transform(list(zip(ln.get_xdata(), ln.get_ydata())))
    pts = [(x, H - y) for x, y in pts]
    return any(_segment_hits_box(pts[k], pts[k + 1], box) for k in range(len(pts) - 1))


def frame_check(fig, *, hook_kind: str = "original") -> tuple[list[str], list[str]]:
    """(layout problems, visible text strings) of the frame as it will be encoded."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    shown = _texts(fig)
    boxes = [(t, tick, _bbox(t, r)) for t, tick in shown]
    probs = []
    bands = {"CAPTION_BAND": caption_band(H), "HOOK_BAND": hook_band(hook_kind)}
    for t, tick, (x0, y0, x1, y1) in boxes:
        name = t.get_text()[:24]
        if x0 < SAFE_X0 or x1 > SAFE_X1 or y0 < 0 or y1 > H:
            probs.append(f"OFF_FRAME:{name!r}")
        for band, (b0, b1) in bands.items():
            if y0 < b1 and y1 > b0:
                probs.append(f"IN_{band}:{name!r}")
    for (ta, tka, a), (tb, tkb, b) in itertools.combinations(boxes, 2):
        if tka and tkb:
            continue
        if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
            probs.append(f"OVERLAP:{ta.get_text()[:16]!r}/{tb.get_text()[:16]!r}")
    lines = _data_lines(fig)
    for t, tick, box in boxes:
        if not tick and any(line_hits(ln, box) for ln in lines):
            probs.append(f"TEXT_ON_LINE:{t.get_text()[:16]!r}")
    return probs, [t.get_text() for t, _ in shown]


class _Writer:
    """Emits frames, runs the layout gate on every frame (a value label moves every frame; checking only a few
    frames let a one-frame overlap through in the 2026-12-04 review) and records the text each frame shows."""

    def __init__(self, fig, out: Path, n: int, *, hook_kind: str = "original"):
        self.fig, self.out, self.n, self.hook_kind = fig, out, n, hook_kind
        self.proc = _pipe(out)
        self.problems: list[str] = []
        self.texts: list[list[str]] = []

    def emit(self, i: int) -> None:
        probs, shown = frame_check(self.fig) if self.hook_kind == "original" else frame_check(self.fig, hook_kind=self.hook_kind)
        self.problems += [f"frame{i}:{p}" for p in probs]
        self.texts.append(shown)
        self.proc.stdin.write(self.fig.canvas.buffer_rgba().tobytes())

    def close(self) -> dict:
        plt.close(self.fig)
        _finish(self.proc, self.out)
        if self.problems:
            self.out.unlink(missing_ok=True)
            raise LayoutError(f"{self.out.name}: " + "; ".join(sorted(set(self.problems))[:8]))
        return {"frames": self.n, "texts": self.texts}


def _footer(fig, credit: str) -> None:
    t = fig.text(SAFE_CX / W, fy(FOOTER_Y), credit, ha="center", va="center", color=MUTED, fontsize=17, family=BOLD)
    _fit(t, (SAFE_X1 - SAFE_X0) - 2 * EDGE, fig.canvas.get_renderer())


def _title(fig, label: str, size: float = 36):
    # Top-aligned just below TITLE_Y so the title clears the Shorts v2 hook band (bottom=644) AND mark tags above AX_TOP=740.
    top_y = max(TITLE_Y, hook_band("mode_b")[1] + 2)
    t = fig.text(SAFE_CX / W, fy(top_y), label.upper(), ha="center", va="top", color=MUTED, fontsize=size, family=HEAVY)
    _fit(t, (SAFE_X1 - SAFE_X0) - 2 * EDGE, fig.canvas.get_renderer())
    return t


def _add_progress_bar(fig, color: str = ACCENT):
    """Add a sleek non-text animated progress/delta accent bar below the chart area (inside [SAFE_X0, SAFE_X1])."""
    from matplotlib.patches import Rectangle

    bar_x = SAFE_X0 / W
    bar_w = (SAFE_X1 - SAFE_X0) / W
    bar_h = 6 / H
    bar_y = fy(PROGRESS_Y)
    track = Rectangle((bar_x, bar_y), bar_w, bar_h, transform=fig.transFigure, facecolor=GRID, edgecolor="none",
                      alpha=0.85, zorder=1)
    fill = Rectangle((bar_x, bar_y), 0.0, bar_h, transform=fig.transFigure, facecolor=color, edgecolor="none",
                     alpha=0.95, zorder=2)
    fig.patches.extend([track, fill])
    return fill, bar_w


def _frames(dur: float) -> int:
    return max(1, round(dur * FPS))


def _reveal_frames(n: int, t_from: float | None, t_to: float | None, dur: float, *, default_to: float) -> tuple[int, int]:
    """Frame indexes where a change starts and lands. It lands when the narrator says the value (t_to), and never
    later than the beat's last frame (n - 1), so the cited value is always on screen."""
    land = t_to if t_to is not None else default_to * dur
    start = t_from if t_from is not None else 0.0
    land = min(max(land, 0.4), dur)
    start = min(start, land - 0.4) if land - start < 0.4 else start
    f_land = min(max(1, round(land * FPS)), max(1, n - 1))
    return min(max(0, round(start * FPS)), f_land - 1), f_land


def counter(points, label: str, from_date: str, to_date: str, dur: float, out: Path, credit: str, *,
            unit: str = "currency", t_from: float | None = None, t_to: float | None = None) -> None:
    """Shows the old value, then the new one from the frame it is spoken. No in-between values are ever drawn (a
    tween drew 89 made-up prices on the real eggs beat, second review), and after the switch the sub-line keeps the
    old value on screen ('$1.20 in Jun 2019  ->  Mar 2025'), whichever order the narrator says them in (C43)."""
    guard(label, credit)
    pts = dict(points)
    v0, v1 = pts[from_date], pts[to_date]
    fig = _fig()
    _title(fig, label, 44)
    r = fig.canvas.get_renderer()
    num = fig.text(SAFE_CX / W, fy(835), fmt(max(v0, v1), unit), ha="center", va="center", color=FG, fontsize=142, family=HEAVY)
    _fit(num, (SAFE_X1 - SAFE_X0) - 2 * EDGE, r)
    after = f"{fmt(v0, unit)} in {month_label(from_date)}  →  {month_label(to_date)}"
    sub = fig.text(SAFE_CX / W, fy(990), after, ha="center", va="center", color=MUTED, fontsize=38, family=BOLD)
    _fit(sub, (SAFE_X1 - SAFE_X0) - 2 * EDGE, r)
    colour = UP if v1 > v0 else DOWN
    pfill, pmax = _add_progress_bar(fig, ACCENT)
    _footer(fig, credit)
    n = _frames(dur)
    _, f1 = _reveal_frames(n, t_from, t_to, dur, default_to=0.6)
    w = _Writer(fig, out, n)
    for i in range(n):
        landed = i >= f1
        prog = _ease(i / max(1, n - 1))
        pfill.set_width(pmax * prog)
        pfill.set_facecolor(colour if landed else ACCENT)
        num.set_text(fmt(v1 if landed else v0, unit))
        num.set_color(colour if landed else FG)
        sub.set_text(after if landed else month_label(from_date))
        w.emit(i)
    return w.close()


def _place_value(ax, ann, x, y, xs_len, renderer, avoid, prev_y=None, line=None) -> None:
    """Put the moving value label beside its dot, inside the plot area, clear of the mark tags and off the drawn
    line: above (or below) the dot first, then further out, on the side the line has not been drawn yet."""
    axbb = ax.get_window_extent(renderer=renderer)
    top_px = H - axbb.y1
    frac = x / max(1, xs_len - 1)
    lo, hi = ax.get_ylim()
    yfrac = (y - lo) / max(1e-9, hi - lo)
    falling = prev_y is not None and prev_y > y
    above = [((0, 22), "center", "bottom"), ((6, 22), "left", "bottom"), ((-6, 22), "right", "bottom")]
    if falling:  # the line comes down from the upper left, so the free space is above-right
        above = [above[1], above[0], above[2]]
    below = [((0, -22), "center", "top"), ((-6, -22), "right", "top"), ((6, -22), "left", "top")]
    left, right = ((-26, 0), "right", "center"), ((26, 0), "left", "center")
    side = [left, right] if frac > 0.5 else [right, left]
    far = [((0, 52), "center", "bottom"), ((30, 44), "left", "bottom"), ((-30, 44), "right", "bottom"),
           ((0, -52), "center", "top"), ((30, -44), "left", "top"), ((-30, -44), "right", "top")]
    # beside the dot only when it sits at the top of the plot (nothing above it to collide with)
    order = [*side, *below, *above, *far] if yfrac > 0.8 else [*above, *below, *side, *far]
    ann.xy = (x, y)
    for off, ha, va in order:
        ann.set_position(off)
        ann.set_ha(ha)
        ann.set_va(va)
        box = _bbox(ann, renderer)
        x0, y0, x1, y1 = box
        clash = any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in avoid)
        on_line = line is not None and line_hits(line, box)
        # horizontal bound = the layout gate's own frame bound (a tighter +40 px bound refused clean placements
        # and left the last candidate on a tick, second review C38); tick labels are in `avoid`
        if x0 >= SAFE_X0 and x1 <= SAFE_X1 and y0 >= top_px and not clash and not on_line:
            return
    grid = [(ox, oy) for ox in range(-180, 181, 15) for oy in range(-120, 121, 10)]
    grid.sort(key=lambda p: p[0] * p[0] + p[1] * p[1])
    for off in grid:
        ann.set_position(off)
        ann.set_ha("center")
        ann.set_va("center")
        box = _bbox(ann, renderer)
        x0, y0, x1, y1 = box
        clash = any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in avoid)
        on_line = line is not None and line_hits(line, box)
        if x0 >= SAFE_X0 and x1 <= SAFE_X1 and y0 >= top_px and not clash and not on_line:
            return
    raise LayoutError("VALUE_LABEL_NOWHERE: no collision-free position for the moving value label")


def _y_limits(ys: list[float], unit: str) -> tuple[float, float]:
    """View limits whose ticks land on whole printable steps (cents / 0.1 index points): over a 1-cent move the
    locator put ticks at 1.405, 1.408, 1.411, 1.414, all printed '$1.41' (second review C36)."""
    step_min = 0.01 if unit == "currency" else 0.1
    lo, hi = min(ys), max(ys)
    pad = (hi - lo) * 0.15 or 0.5
    y0, y1 = max(0.0, lo - pad), hi + pad
    loc = matplotlib.ticker.MaxNLocator(5, steps=[1, 2, 5, 10])
    for _ in range(40):
        t = [v for v in loc.tick_values(y0, y1) if y0 <= v <= y1]
        if len(t) >= 2 and t[1] - t[0] >= step_min - 1e-12:
            return y0, y1
        mid, half = (y0 + y1) / 2, (y1 - y0) * 0.75
        y0, y1 = max(0.0, mid - half), mid + half
    raise LayoutError(f"Y_TICKS: no whole-step ticks for {lo:g}..{hi:g}")


TAG_Y, TAG_PAD = 1.03, 10


def _layout_tags(fig, tags: dict[int, object], n_points: int) -> None:
    """Choose each mark tag's anchor so no two tags overlap and all stay inside the frame; tags share one row above
    the plot (the title sits right above it), so anchors are the free choice (second review C39). Raises
    LayoutError when no anchoring fits: shorten the mark text or move the marks apart."""
    if not tags:
        return
    r = fig.canvas.get_renderer()
    order = sorted(tags)

    def prefs(i: int) -> list[str]:
        frac = i / max(1, n_points - 1)
        return ["right", "center", "left"] if frac > 0.7 else (
            ["left", "center", "right"] if frac < 0.3 else ["center", "right", "left"])

    for fsize in (24, 21, 18):
        for t in tags.values():
            t.set_fontsize(fsize)
        fig.canvas.draw()
        r = fig.canvas.get_renderer()
        for combo in itertools.product(*[prefs(i) for i in order]):
            boxes = []
            for i, ha in zip(order, combo):
                t = tags[i]
                was = t.get_visible()
                t.set_visible(True)
                t.set_ha(ha)
                boxes.append(_bbox(t, r))
                t.set_visible(was)
            inside = all(b[0] >= SAFE_X0 and b[2] <= SAFE_X1 for b in boxes)
            apart = all(a[2] + TAG_PAD <= b[0] or b[2] + TAG_PAD <= a[0] for a, b in itertools.combinations(boxes, 2))
            if inside and apart:
                return
    raise LayoutError("MARK_TAGS_COLLIDE: " + ", ".join(repr(tags[i].get_text()) for i in order)
                      + " cannot sit side by side; shorten the mark text or move the marks further apart")


def _line_setup(points, label: str, from_date: str, to_date: str, marks, unit: str):
    guard(label, *[m.text for m in marks])
    sel = [(k, v) for k, v in points if from_date <= k <= to_date]
    if len(sel) < 3:
        raise LookupError(f"too few BLS points between {from_date} and {to_date}")
    xs = list(range(len(sel)))
    ys = [v for _, v in sel]
    fig = _fig()
    _title(fig, label)
    line_top = AX_TOP + 22
    ax = fig.add_axes([0.09, fy(AX_BOTTOM), 0.70, (AX_BOTTOM - line_top) / H], facecolor=BG)
    ax.set_xlim(-0.5, len(xs) - 0.5)
    ax.set_ylim(*_y_limits(ys, unit))
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=26)
    # grid lines only, no y labels: a printed tick is a number nobody proved (sub-cent ticks printed four '$1.41',
    # second review C36); the moving value label shows real points only
    ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(5, steps=[1, 2, 5, 10]))
    ax.tick_params(axis="y", labelleft=False, length=0)
    ticks = axis_years([k for k, _ in sel])  # the evidence gate counts exactly these years as on screen
    ax.set_xticks([i for i, _ in ticks], [y for _, y in ticks])
    ax.grid(axis="y", color=GRID, linewidth=1.5)
    mark_idx = {i: m for m in marks for i, (k, _) in enumerate(sel) if k == m.date}
    trans = ax.get_xaxis_transform()
    tags = {i: ax.text(i, TAG_Y, m.text.upper(), transform=trans, color=FG, fontsize=24, family=BOLD, ha="center",
                       va="bottom", bbox={"facecolor": GRID, "edgecolor": "none", "pad": 6}, visible=False)
            for i, m in mark_idx.items()}
    fig.canvas.draw()
    _layout_tags(fig, tags, len(xs))
    return fig, ax, xs, ys, tags


def line_preflight(points, label: str, from_date: str, to_date: str, marks, *, unit: str = "currency") -> None:
    """The duration-independent part of a line chart's layout (ticks, mark tags), checked before any voice is
    made: raises LayoutError / LookupError exactly where line() would."""
    fig, *_ = _line_setup(points, label, from_date, to_date, marks, unit)
    plt.close(fig)


def line(points, label: str, from_date: str, to_date: str, marks, dur: float, out: Path, credit: str, *,
         unit: str = "currency") -> dict:
    guard(credit)
    fig, ax, xs, ys, tags = _line_setup(points, label, from_date, to_date, marks, unit)
    (ln,) = ax.plot([], [], color=ACCENT, linewidth=7, solid_capstyle="round")
    (dot_glow,) = ax.plot([], [], "o", color=ACCENT, markersize=34, alpha=0.28)
    (dot,) = ax.plot([], [], "o", color=ACCENT, markersize=22)
    val = ax.annotate("", (0, 0), xytext=(0, 22), textcoords="offset points", color=FG, fontsize=36, family=HEAVY,
                      ha="center", va="bottom")
    pfill, pmax = _add_progress_bar(fig, ACCENT)
    _footer(fig, credit)
    n = _frames(dur)
    r = fig.canvas.get_renderer()
    fig.canvas.draw()
    ticks = [_bbox(t, r) for t, is_tick in _texts(fig) if is_tick]  # fixed axes: the label must not cover them
    w = _Writer(fig, out, n)
    for f in range(n):
        upto = max(1, min(len(xs), round(_ease(f / max(1, n * 0.8)) * len(xs))))
        ln.set_data(xs[:upto], ys[:upto])
        dot_glow.set_data([xs[upto - 1]], [ys[upto - 1]])
        dot.set_data([xs[upto - 1]], [ys[upto - 1]])
        pfill.set_width(pmax * (upto / max(1, len(xs))))
        val.set_text(fmt(ys[upto - 1], unit))
        for i, tag in tags.items():
            if i < upto and not tag.get_visible():
                tag.set_visible(True)
                ax.axvline(i, color=MUTED, linestyle="--", linewidth=2)
        avoid = [_bbox(t, r) for t in tags.values() if t.get_visible()] + ticks
        _place_value(ax, val, xs[upto - 1], ys[upto - 1], len(xs), r, avoid,
                     prev_y=ys[upto - 2] if upto > 1 else None, line=ln)
        w.emit(f)
    return w.close()


def compare(points, label: str, from_date: str, to_date: str, dur: float, out: Path, credit: str, *,
            unit: str = "currency", t_from: float | None = None, t_to: float | None = None) -> None:
    guard(label, credit)
    pts = dict(points)
    v0, v1 = pts[from_date], pts[to_date]
    fig = _fig()
    _title(fig, label)
    ax = fig.add_axes([0.12, fy(AX_BOTTOM - 40), 0.68, (AX_BOTTOM - 40 - AX_TOP) / H], facecolor=BG)
    ax.axis("off")
    top = max(v0, v1) * 1.42
    ax.set_xlim(-0.6, 1.6)
    ax.set_ylim(0, top)
    colour = UP if v1 > v0 else DOWN
    bars = ax.bar([0, 1], [0, 0], width=0.7, color=[MUTED, colour])
    labels = [ax.text(i, 0, "", ha="center", va="bottom", color=FG, fontsize=54, family=HEAVY) for i in (0, 1)]
    for i, d in enumerate((from_date, to_date)):
        ax.annotate(month_label(d), (i, 0), xytext=(0, -14), textcoords="offset points", ha="center", va="top",
                    color=MUTED, fontsize=34, family=BOLD)
    pfill, pmax = _add_progress_bar(fig, colour)
    _footer(fig, credit)
    n = _frames(dur)
    # each bar grows for about half a second and lands when its own value is spoken, in whichever order the
    # narrator says them ('$6.23, up from $1.20' lands bar 2 first)
    grow = max(1, round(0.5 * FPS))
    f0 = _reveal_frames(n, None, t_from, dur, default_to=0.25)[1]
    f1 = _reveal_frames(n, None, t_to, dur, default_to=0.6)[1]
    spans = ((max(0, f0 - grow), f0), (max(0, f1 - grow), f1))
    w = _Writer(fig, out, n)
    for f in range(n):
        pfill.set_width(pmax * _ease(f / max(1, n - 1)))
        for i, (bar, v, (a, b)) in enumerate(zip(bars, (v0, v1), spans)):
            t = 0.0 if f < a else _ease((f - a) / max(1, b - a))
            h = v * t
            bar.set_height(h)
            labels[i].set_position((i, h + top * 0.02))
            labels[i].set_text(fmt(v, unit) if t >= 1 else "")  # never show a made-up in-between value
        w.emit(f)
    return w.close()


def card_rows(text: str, groups: list[tuple[int, int]] | None = None) -> list[str]:
    """Rows of 2-3 words, filled greedily; a number group (a token with a digit and up to 2 words after it, as the
    evidence slots mark it) never splits across rows."""
    toks = text.split()
    units, k = [], 0
    starts = {a: b for a, b in (groups or [])}
    while k < len(toks):
        end = max(k + 1, min(len(toks), starts.get(k, k + 1)))
        units.append(toks[k:end])
        k = end
    rows: list[list[str]] = []
    for u in units:
        if rows and len(rows[-1]) + len(u) <= 3 and not (len(rows[-1]) >= 2 and len(u) > 1):
            rows[-1] += u
        else:
            rows.append(list(u))
    return [" ".join(r) for r in rows]


def _card_fig(text: str, groups, credit: str):
    rows = card_rows(text, groups)
    fig = _fig()
    r = fig.canvas.get_renderer()
    # Center between v2 hook band bottom (644) and caption band top (1122)
    band_top = max(TITLE_Y, hook_band("mode_b")[1] + 12)
    band_bot = caption_band(H)[0] - 24
    size = 96.0
    row_px = size / 72 * 100 * 1.15
    avail_h = band_bot - band_top
    if len(rows) * row_px > avail_h:
        scale = avail_h / (len(rows) * row_px)
        size *= scale
        row_px *= scale
    mid_y = (band_top + band_bot) / 2
    y0 = mid_y - row_px * (len(rows) - 1) / 2
    arts = [fig.text(SAFE_CX / W, fy(y0 + k * row_px), row, ha="center", va="center", color=ACCENT, fontsize=size,
                     family=HEAVY) for k, row in enumerate(rows)]
    for a in arts:
        _fit(a, (SAFE_X1 - SAFE_X0) - 2 * EDGE, r)
    smallest = min(a.get_fontsize() for a in arts)
    for a in arts:
        a.set_fontsize(smallest)
    _footer(fig, credit)
    return fig


def card_preflight(text: str, groups=None, credit: str = "Data: preflight", *, hook_kind: str = "original") -> None:
    """The card's one static layout, checked before any voice is made (LayoutError on overflow or band overlap)."""
    guard(text)
    fig = _card_fig(text, groups, credit)
    try:
        probs, _ = frame_check(fig) if hook_kind == "original" else frame_check(fig, hook_kind=hook_kind)
    finally:
        plt.close(fig)
    if probs:
        raise LayoutError("CARD_LAYOUT: " + "; ".join(sorted(set(probs))[:6]))


def card(text: str, dur: float, out: Path, credit: str, groups=None) -> dict:
    """Up to 8 words of display text (case already applied by the evidence expansion), every row drawn from the first
    frame: a staged reveal hid part of a quoted figure while it was spoken."""
    guard(text, credit)
    fig = _card_fig(text, groups, credit)
    pfill, pmax = _add_progress_bar(fig, ACCENT)
    n = _frames(dur)
    w = _Writer(fig, out, n)
    for f in range(n):
        pfill.set_width(pmax * _ease(f / max(1, n - 1)))
        w.emit(f)
    return w.close()
