"""How the picture moves and how it is graded (viral craft v2, 2026-12-13).

The 2026-12-13 Sun render showed raw clips: no camera move on any video shot, no grade, hard cuts only, and a first
frame with a mean luma of 56 of 255. Two things are decided here and nowhere else:

- plan_moves: the camera move of every shot. Each shot drifts (push-in, then pull-out, in turn) so no picture sits
  still, and a shot in which a key moment falls (a number popping on screen, the first words of the twist) jumps in
  on that moment: a punch-in.
- final_filter: the grade (contrast, saturation, a touch of sharpening, a vignette) and a four-frame flash on the
  hook and on the twist, applied once, to the whole frame, in the final encode. The segment files and
  video_noaudio.mp4 stay ungraded, so the cut and hold measurements of qc.mode_b_checks (calibrated on ungraded
  frames) are not moved by it.
"""

from __future__ import annotations

from . import media

PUSH = 0.10            # a drifting shot travels between 1.00x and 1.10x
PUNCH = 0.15           # a punch-in jumps in by this much (1.00x -> 1.15x)
PUNCH_DRIFT = 0.03     # ... on a shot that otherwise drifts only this much
PUNCH_EDGE_SEC = 0.35  # a punch-in sits at least this far from both cuts of its shot, or it reads as a bad cut
TWIST_PUNCH_SEC = 0.45  # on the twist's first shot: after its first word or two

GRADE = "curves=master='0/0.03 0.25/0.27 0.75/0.79 1/1',eq=contrast=1.08:saturation={saturation}:brightness={brightness}{eval}"
SHARPEN = "unsharp=5:5:0.6:3:3:0.0"
VIGNETTE = "vignette=PI/6.5"
BASE_BRIGHTNESS = 0.02
BASE_SATURATION = 1.18
CALM_SATURATION = 1.04
CLIMAX_SATURATION = 1.22
LOOM_HOLD_SEC = 0.35
LOOM_CLIMAX_Z1 = 1.18
LOOM_TWIST_Z1 = 1.15
FLASH_FRAMES = 4
FLASH_GAIN = 0.38      # added brightness on the flash's first frame, falling to nothing over FLASH_FRAMES


def plan_moves(
    shots: list[tuple[float, float]],
    *,
    emphasis: list[float],
    twist_at: float | None,
    climax_at: float | None = None,
) -> list[dict]:
    """One camera move per shot (`shots`: absolute (start, end) seconds, in order). `emphasis`: the moments a number
    pops on screen. `twist_at` / `climax_at`: Wave-1 and Wave-2 pivot times. On Two-Wave 70s Shorts, climax (and twist)
    shots execute a brief stillness hold followed by looming acceleration toward the viewer (Abrams & Christ 2003)."""
    moves: list[dict] = []
    drift = 0
    for s, e in shots:
        if climax_at is not None and abs(s - climax_at) < 0.5 / media.FPS and e - s >= LOOM_HOLD_SEC + 0.4:
            moves.append({"kind": "looming", "why": "climax", "z0": 1.0, "z1": LOOM_CLIMAX_Z1,
                          "hold_sec": LOOM_HOLD_SEC, "punch_at": LOOM_HOLD_SEC})
            continue
        if climax_at is not None and twist_at is not None and abs(s - twist_at) < 0.5 / media.FPS and e - s >= 0.75:
            moves.append({"kind": "looming", "why": "twist", "z0": 1.0, "z1": LOOM_TWIST_Z1,
                          "hold_sec": 0.30, "punch_at": 0.30})
            continue
        at = next((t for t in sorted(emphasis) if s + PUNCH_EDGE_SEC <= t <= e - PUNCH_EDGE_SEC), None)
        why = "number"
        if at is None and twist_at is not None and abs(s - twist_at) < 0.5 / media.FPS \
                and e - s >= TWIST_PUNCH_SEC + PUNCH_EDGE_SEC:
            at, why = s + TWIST_PUNCH_SEC, "twist"
        if at is not None:
            moves.append({"kind": "punch", "why": why, "z0": 1.0, "z1": 1.0 + PUNCH_DRIFT,
                          "punch_at": round(at - s, 3), "punch": PUNCH})
            continue
        z0, z1 = (1.0, 1.0 + PUSH) if drift % 2 == 0 else (1.0 + PUSH, 1.0)
        moves.append({"kind": "push" if drift % 2 == 0 else "pull", "z0": z0, "z1": z1})
        drift += 1
    return moves


def flash_times(twist_at: float | None, climax_at: float | None = None) -> list[float]:
    """Rationed 4-frame flashes on hook (0.0s), Wave-1 twist, and optional Wave-2 climax (max 3 across 70s)."""
    out = [0.0]
    if twist_at is not None and twist_at > 0.5:
        out.append(round(twist_at, 3))
    if climax_at is not None and climax_at > 0.5 and (twist_at is None or abs(climax_at - twist_at) > 0.5):
        out.append(round(climax_at, 3))
    return out


def final_filter(
    flashes: list[float],
    *,
    climax_at: float | None = None,
    calm_spans: list[tuple[float, float]] | None = None,
) -> str:
    """The -filter:v chain put in front of `ass=` in the final encode: grade, sharpen, vignette, flashes, and optional
    Two-Wave saturation shift (calm desaturated Act-2 mechanism -> vivid saturated Wave-2 climax; Hagtvedt & Brasel 2017)."""
    need_eval = False
    if flashes:
        need_eval = True
        d = FLASH_FRAMES / media.FPS
        terms = "+".join(f"{FLASH_GAIN}*between(t,{t:.3f},{t + d:.3f})*(1-(t-{t:.3f})/{d:.4f})" for t in flashes)
        b_expr = f"'{BASE_BRIGHTNESS}+{terms}'"
    else:
        b_expr = f"{BASE_BRIGHTNESS}"

    sat_terms: list[str] = []
    for s0, s1 in (calm_spans or []):
        if s1 > s0:
            sat_terms.append(f"{CALM_SATURATION - BASE_SATURATION:+.3f}*between(t,{s0:.3f},{s1:.3f})")
    if climax_at is not None and climax_at > 0.5:
        sat_terms.append(f"{CLIMAX_SATURATION - BASE_SATURATION:+.3f}*between(t,{climax_at:.3f},{climax_at + 4.5:.3f})")
    if sat_terms:
        need_eval = True
        s_expr = f"'{BASE_SATURATION}" + "".join(sat_terms) + "'"
    else:
        s_expr = f"{BASE_SATURATION}"

    grade = GRADE.format(saturation=s_expr, brightness=b_expr, eval=":eval=frame" if need_eval else "")
    return f"{grade},{SHARPEN},{VIGNETTE}"
