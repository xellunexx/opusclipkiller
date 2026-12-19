"""The reward map (operator, 2026-12-19): the film's payoffs, written before it is drawn, and read against the
retention curve after upload.

Within one Short the useful science is reward prediction error and the information gap, not a schedule (one view per
viewer; Schultz 1997, Fiorillo 2003, Loewenstein 1994). So the map records where the film opens a question, where it
pays, and how big each payoff is. The rule that keeps it honest: every gap it opens closes inside the same film.

An event: {"kind", "at": a spoken phrase, "size": 1-3 (optional), "id" (open/tease), "closes" (pay)}.
  open  - the film's big question, in its first seconds; one per film
  tease - a small question the film promises to answer later
  pay   - the answer to an open or a tease (`closes` its id)
  quick - a payoff that needs no setup (a joke, a fact that lands at once)
  twist - the story turns against what it built
  deny  - an expected payoff withheld and handed to the viewer ("the comments will")"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

from .clock import Clock, NotSpoken

KINDS = ("open", "tease", "pay", "quick", "twist", "deny")
PAYOFFS = ("pay", "quick", "twist", "deny")
WINDOW = 3.0            # seconds read before and after an event
MAX_GAP = 11.0          # the benchmark's longest stretch without a payoff is 10.5 s (measured 2026-12-19)
SAME_GAP = 0.5          # two gaps closer than this are a metronome ...
BURST = 3.0             # ... unless they are a burst (the benchmark pays three times in 3.9 s, on purpose)
OPEN_BY = 4.0           # the big question is asked by then
CLOSE_FROM = 0.85       # ... and answered in the last 15%


def _position(phrase: str, words: list[str]) -> int | None:
    from .make import _words
    want = _words(phrase)
    for i in range(len(words) - len(want) + 1):
        if want and words[i:i + len(want)] == want:
            return i
    return None


def check(events: list, narration: list[str]) -> list[str]:
    """What can be known before the voice: kinds, phrases, and that every gap closes later in the film."""
    from .make import _words
    if not isinstance(events, list):
        return ["REWARDS: a list of events"]
    words = _words(" ".join(narration))
    problems, opened, pos = [], {}, []
    for k, e in enumerate(events):
        kind, at = e.get("kind"), str(e.get("at") or "")
        if kind not in KINDS:
            problems.append(f"REWARD_KIND:{k}: {kind!r} is not one of {', '.join(KINDS)}")
            continue
        p = _position(at, words)
        if p is None:
            problems.append(f"CUE_NOT_SPOKEN: reward {at!r} is not a phrase of the narration")
            continue
        pos.append((p, k, e))
    for p, k, e in sorted(pos, key=lambda x: x[:2]):
        if e["kind"] in ("open", "tease"):
            opened[str(e.get("id") or f"#{k}")] = False
        elif e["kind"] == "pay":
            gid = str(e.get("closes") or "")
            if gid not in opened:
                problems.append(f"REWARD_CLOSES_UNKNOWN:{gid}: a pay closes a gap opened earlier in the film")
            else:
                opened[gid] = True
    problems += [f"REWARD_UNCLOSED:{g}: every gap the film opens closes inside the film" for g, ok in opened.items()
                 if not ok]
    if sum(1 for _, _, e in pos if e["kind"] == "open") != 1:
        problems.append("REWARD_NO_OPEN: exactly one `open`, the film's big question")
    return problems


def timeline(events: list[dict], words: list[dict], *, duration: float) -> dict:
    """Each event at the second the voice says it, and the advice the benchmark's rhythm gives (never a refusal)."""
    clock, out = Clock(words), []
    for e in events:
        try:
            out.append({**e, "t": round(clock.at(str(e["at"])), 2)})
        except NotSpoken:
            out.append({**e, "t": None})
    timed = sorted((e for e in out if e["t"] is not None), key=lambda e: e["t"])
    advice = []
    for e in timed:
        if e["kind"] == "open" and e["t"] > OPEN_BY:
            advice.append(f"OPEN_LATE: the big question comes at {e['t']:.1f} s; ask it by {OPEN_BY:.0f} s")
    big = next((e.get("id") for e in timed if e["kind"] == "open"), None)
    for e in timed:
        if e["kind"] == "pay" and e.get("closes") == big and e["t"] < CLOSE_FROM * duration:
            advice.append(f"BIG_CLOSE_EARLY: the big question is answered at {e['t']:.1f} s of {duration:.0f} s")
    pays = [e["t"] for e in timed if e["kind"] in PAYOFFS]
    gaps = [round(b - a, 2) for a, b in zip(pays, pays[1:])]
    for a, g in zip(pays, gaps):
        if g > MAX_GAP:
            advice.append(f"REWARD_GAP: {g:.1f} s without a payoff after {a:.1f} s")
    for k in range(len(gaps) - 1):
        if min(gaps[k], gaps[k + 1]) >= BURST and abs(gaps[k] - gaps[k + 1]) < SAME_GAP:
            advice.append(f"REWARD_METRONOME: two gaps of {gaps[k]:.1f} s in a row after {pays[k]:.1f} s")
    return {"duration": duration, "events": out, "gaps": gaps, "advice": advice}


def _ratio_at(curve: list[tuple[float, float]], t: float) -> float | None:
    if not curve or t < curve[0][0] or t > curve[-1][0]:
        return None
    for (t0, r0), (t1, r1) in zip(curve, curve[1:]):
        if t0 <= t <= t1:
            return r0 if t1 == t0 else r0 + (r1 - r0) * (t - t0) / (t1 - t0)
    return curve[-1][1]


def _slope(curve, t0: float, t1: float) -> float | None:
    a, b = _ratio_at(curve, t0), _ratio_at(curve, t1)
    return None if a is None or b is None else round((b - a) / (t1 - t0), 5)


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return (round(statistics.fmean(xs), 5), len(xs)) if xs else (None, 0)


def _verdict(a, b, *, lower_is_better: bool) -> str:
    if a[0] is None or b[0] is None:
        return "no_contrast"
    return "supported" if (a[0] > b[0]) == (not lower_is_better) else "not_supported"


def analyze(tl: dict, points: list[dict], *, duration: float) -> dict:
    """Slope of the retention curve (audience watch ratio per second) 3 s before and after each event, and three
    predictions read on this one film. H1: the curve falls slower while a tease is open. H2: it falls faster right
    after a pay that leaves no tease open. H3: a pay holds better than a quick payoff of the same size."""
    curve = sorted((float(p["elapsedVideoTimeRatio"]) * duration, float(p["audienceWatchRatio"])) for p in points)
    if not curve:
        return {"status": "no_curve", "events": tl["events"], "advice": tl.get("advice", [])}
    timed = sorted((e for e in tl["events"] if e.get("t") is not None), key=lambda e: e["t"])
    evs = [{**e, "slope_before": _slope(curve, e["t"] - WINDOW, e["t"]), "slope_after": _slope(curve, e["t"], e["t"] + WINDOW)}
           for e in timed]
    spans = []   # (start, end) of every open tease
    for e in timed:
        if e["kind"] == "tease":
            end = next((x["t"] for x in timed if x["kind"] == "pay" and x.get("closes") == e.get("id") and x["t"] > e["t"]),
                       duration)
            spans.append((e["t"], end))
    start = WINDOW  # the first seconds fall for every film; they say nothing about the map
    inside, outside = [], []
    for t in range(int(start), int(duration) - 1):
        (inside if any(a <= t < b for a, b in spans) else outside).append(_slope(curve, t, t + 1))
    h1_in, h1_out = _mean(inside), _mean(outside)

    def tease_open_at(t):
        return any(a < t < b for a, b in spans)
    lone = _mean(e["slope_after"] for e in evs if e["kind"] == "pay" and not tease_open_at(e["t"]))
    covered = _mean(e["slope_after"] for e in evs if e["kind"] == "pay" and tease_open_at(e["t"]))
    pays = _mean(e["slope_after"] for e in evs if e["kind"] == "pay")
    quicks = _mean(e["slope_after"] for e in evs if e["kind"] == "quick")
    return {
        "status": "ok", "duration": duration, "events": evs, "advice": tl.get("advice", []),
        "h1": {"slope_with_tease_open": h1_in[0], "seconds_open": h1_in[1], "slope_without": h1_out[0],
               "seconds_without": h1_out[1], "direction": _verdict(h1_in, h1_out, lower_is_better=False)},
        "h2": {"after_pay_alone": lone[0], "n_alone": lone[1], "after_pay_with_tease_open": covered[0],
               "n_covered": covered[1], "direction": _verdict(covered, lone, lower_is_better=False)},
        "h3": {"after_pay": pays[0], "n_pay": pays[1], "after_quick": quicks[0], "n_quick": quicks[1],
               "direction": _verdict(pays, quicks, lower_is_better=False)},
        "note": "one film: direction only, not proof; slopes are audience watch ratio per second",
    }


def for_render(folder: Path) -> dict | None:
    """The analysis for a render folder that kept its map (rewards.json) and, after a pull, its curve."""
    folder = Path(folder)
    try:
        tl = json.loads((folder / "rewards.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        rc = json.loads((folder / "retention_curve.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rc = {"points": [], "duration": tl.get("duration")}
    return analyze(tl, rc.get("points") or [], duration=float(rc.get("duration") or tl["duration"]))


def for_channel(ledger, channel: str) -> list[dict]:
    """Every uploaded film of the channel that kept a reward map, newest upload first, with its analysis."""
    with ledger.connect() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT u.video_id, r.render_id, r.video_path FROM uploads u JOIN renders r ON r.render_id=u.render_id "
            "WHERE u.channel=? AND u.video_id IS NOT NULL AND r.video_path IS NOT NULL ORDER BY u.claimed_at DESC",
            (channel,))]
    out = []
    for r in rows:
        a = for_render(Path(r["video_path"]).parent)
        if a is not None:
            out.append({"video_id": r["video_id"], "render_id": r["render_id"], **a})
    return out
