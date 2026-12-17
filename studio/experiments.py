"""Closed-loop Winner Multiplier, Experiment Engine & Weekly Long-Form Compilation Planner (Slice 5).

Read-only advisory engine over ledger telemetry + experiments tables:
- `score_video(snap)`: composite Supremacy Score (stayed_rate 40%, avp_pct 35%, engagement 15%, sub_conversion 10%).
- `recommend_next_arm(ledger, channel)`: balanced SHORT (28-36s) vs STANDARD (40-46s) alternation for < 6 settled
  videos, shifting 70/30 exploit/explore toward the higher stayed_rate * avp_pct arm at >= 6 settled videos.
- `plan_compilation(ledger, channel, min_sec=240.0, max_sec=360.0)`: weekly 4-6 min long-form compilation selector
  (per Xel D7=A for 2027 YPP 8,000 watch-hour de-risking).
"""

from __future__ import annotations

import hashlib
import json
import random
from typing import Any

from . import config
from .config import Channel
from .ledger import Ledger

SHORT_ARM = "SHORT"
STANDARD_ARM = "STANDARD"
DEEP_70S_ARM = "DEEP_70S"
ARMS = (SHORT_ARM, STANDARD_ARM)
ALL_ARMS = (SHORT_ARM, STANDARD_ARM, DEEP_70S_ARM)
ARM_RANGES: dict[str, list[int]] = {
    SHORT_ARM: [28, 36],
    STANDARD_ARM: [40, 46],
    DEEP_70S_ARM: [65, 74],
}

MIN_SETTLED_FOR_EXPLOIT = 6
EXPLOIT_SHARE = 0.70
EXPLORE_SHARE = 0.30

# Supremacy Score targets & weights (sum = 100.0)
STAYED_TARGET_PCT = 70.0
STAYED_WEIGHT = 40.0
AVP_TARGET_PCT = 95.0
AVP_WEIGHT = 35.0
ENGAGEMENT_TARGET_PCT = 6.0
ENGAGEMENT_WEIGHT = 15.0
SUB_CONV_TARGET_PCT = 1.0
SUB_CONV_WEIGHT = 10.0


LONGFORM_MIN_SEC = 480.0
LONGFORM_MAX_SEC = 660.0


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def score_video(snap: dict[str, Any]) -> dict[str, Any]:
    """Compute the composite Supremacy Score (0..100) from a video telemetry snapshot."""
    views_analytics = snap.get("views_analytics")
    views_eff = int(views_analytics) if views_analytics is not None else int(snap.get("views_data") or 0)
    engaged = int(snap.get("engaged_views") or 0)

    raw_stayed = snap.get("stayed_rate_pct")
    if raw_stayed is not None:
        stayed_rate = float(raw_stayed)
    elif views_eff > 0:
        stayed_rate = 100.0 * engaged / views_eff
    else:
        stayed_rate = 0.0

    avp_pct = float(snap.get("avp_pct") or 0.0)
    likes = int(snap.get("likes") or 0)
    comments = int(snap.get("comments") or 0)
    shares = int(snap.get("shares") or 0)
    subs_gained = int(snap.get("subs_gained") or 0)

    eng_rate = (100.0 * (likes + 3 * comments + 5 * shares) / engaged) if engaged > 0 else 0.0
    sub_conv = (100.0 * subs_gained / views_eff) if views_eff > 0 else 0.0

    # Piecewise scoring: primary weight up to target (70% stayed / 95% AVP), bonus weight above target
    # so videos with rewatches (>100% AVP) or >70% stayed still differentiate cleanly within 0..100.
    stayed_c = _clamp01(stayed_rate / STAYED_TARGET_PCT) * 34.0 + _clamp01((stayed_rate - STAYED_TARGET_PCT) / 30.0) * 6.0
    avp_c = _clamp01(avp_pct / AVP_TARGET_PCT) * 29.0 + _clamp01((avp_pct - AVP_TARGET_PCT) / 30.0) * 6.0
    eng_c = _clamp01(eng_rate / ENGAGEMENT_TARGET_PCT) * ENGAGEMENT_WEIGHT
    sub_c = _clamp01(sub_conv / SUB_CONV_TARGET_PCT) * SUB_CONV_WEIGHT

    score = round(stayed_c + avp_c + eng_c + sub_c, 2)
    settled = bool(views_analytics is not None and int(views_analytics) > 0)

    return {
        "video_id": snap.get("video_id"),
        "score": score,
        "stayed_rate_pct": round(stayed_rate, 2),
        "avp_pct": round(avp_pct, 2),
        "engagement_rate_pct": round(eng_rate, 2),
        "sub_conversion_pct": round(sub_conv, 3),
        "components": {
            "stayed": round(stayed_c, 2),
            "avp": round(avp_c, 2),
            "engagement": round(eng_c, 2),
            "subs": round(sub_c, 2),
        },
        "settled": settled,
    }


def recommend_next_arm(ledger: Ledger, channel: str, *, seed: int | None = None) -> dict[str, Any]:
    """Recommend the next length arm (SHORT 28-36s vs STANDARD 40-46s) for `channel`.

    - Below `MIN_SETTLED_FOR_EXPLOIT` (6) settled videos: balanced alternation (`explore_balanced`, 50/50 weights),
      picking the arm with fewer total runs (tie-break: alternate from most recent, else SHORT).
    - At >= 6 settled videos: 70/30 exploit/explore (`exploit_70_30`) favoring the arm with higher mean
      `stayed_rate_pct * avp_pct`.
    """
    rows = ledger.settled_experiments(channel)
    total_counts = {a: 0 for a in ALL_ARMS}
    settled_metrics: dict[str, list[float]] = {a: [] for a in ALL_ARMS}
    settled_scores: dict[str, list[float]] = {a: [] for a in ALL_ARMS}
    last_arm: str | None = None

    for row in rows:
        arm = row.get("length_arm")
        if arm not in total_counts:
            continue
        if last_arm is None:
            last_arm = arm
        total_counts[arm] += 1
        has_analytics = row.get("views_analytics") is not None and int(row.get("views_analytics") or 0) > 0
        has_score = row.get("score_72h") is not None
        if has_analytics or has_score:
            scored = score_video(row)
            metric = scored["stayed_rate_pct"] * scored["avp_pct"] if has_analytics else float(row["score_72h"]) * 100.0
            sc = scored["score"] if has_analytics else float(row["score_72h"])
            settled_metrics[arm].append(metric)
            settled_scores[arm].append(sc)

    total_settled = sum(len(v) for v in settled_metrics.values())
    arm_stats: dict[str, dict[str, Any]] = {}
    for arm in ALL_ARMS:
        ms = settled_metrics[arm]
        ss = settled_scores[arm]
        arm_stats[arm] = {
            "total": total_counts[arm],
            "settled": len(ms),
            "mean_stayed_x_avp": round(sum(ms) / len(ms), 2) if ms else 0.0,
            "mean_score": round(sum(ss) / len(ss), 2) if ss else 0.0,
        }

    try:
        ch_cfg = config.channel(channel)
    except KeyError:
        ch_cfg = None
    if ch_cfg is not None and ch_cfg.deep_70s is not None and ch_cfg.deep_70s.enabled:
        rng_sec = [int(round(ch_cfg.deep_70s.target_sec[0])), int(round(ch_cfg.deep_70s.target_sec[1]))]
        return {
            "channel": channel,
            "recommended_arm": DEEP_70S_ARM,
            "duration_range_sec": rng_sec,
            "target_sec_range": rng_sec,
            "mode": "cutover_deep_70s",
            "settled_count": total_settled,
            "weights": {DEEP_70S_ARM: 1.0, STANDARD_ARM: 0.0, SHORT_ARM: 0.0},
            "winning_arm": DEEP_70S_ARM if arm_stats[DEEP_70S_ARM]["settled"] else None,
            "arm_stats": arm_stats,
        }

    if total_settled < MIN_SETTLED_FOR_EXPLOIT:
        if total_counts[SHORT_ARM] < total_counts[STANDARD_ARM]:
            chosen = SHORT_ARM
        elif total_counts[STANDARD_ARM] < total_counts[SHORT_ARM]:
            chosen = STANDARD_ARM
        elif last_arm == SHORT_ARM:
            chosen = STANDARD_ARM
        else:
            chosen = SHORT_ARM
        return {
            "channel": channel,
            "recommended_arm": chosen,
            "duration_range_sec": ARM_RANGES[chosen],
            "mode": "explore_balanced",
            "settled_count": total_settled,
            "weights": {SHORT_ARM: 0.5, STANDARD_ARM: 0.5},
            "winning_arm": None,
            "arm_stats": arm_stats,
        }

    winning_arm = max(
        ARMS,
        key=lambda a: (arm_stats[a]["mean_stayed_x_avp"], arm_stats[a]["mean_score"], a == SHORT_ARM),
    )
    other_arm = STANDARD_ARM if winning_arm == SHORT_ARM else SHORT_ARM
    weights = {winning_arm: EXPLOIT_SHARE, other_arm: EXPLORE_SHARE}

    if seed is not None:
        rng = random.Random(seed)
        chosen = winning_arm if rng.random() < EXPLOIT_SHARE else other_arm
    else:
        # Deterministic 70/30 cadence: slots 0..6 of each 10 exploit winner, 7..9 explore other arm
        chosen = winning_arm if (total_settled % 10) < 7 else other_arm

    return {
        "channel": channel,
        "recommended_arm": chosen,
        "duration_range_sec": ARM_RANGES[chosen],
        "mode": "exploit_70_30",
        "settled_count": total_settled,
        "weights": weights,
        "winning_arm": winning_arm,
        "arm_stats": arm_stats,
    }


def _estimate_duration_sec(row: dict[str, Any]) -> float:
    raw_receipt = row.get("receipt_json")
    if raw_receipt:
        try:
            rec = json.loads(raw_receipt) if isinstance(raw_receipt, str) else raw_receipt
            if isinstance(rec, dict) and rec.get("audio_len"):
                return float(rec["audio_len"])
        except (ValueError, TypeError):
            pass
    if row.get("duration_sec"):
        return float(row["duration_sec"])
    avd = row.get("avd_sec")
    avp = row.get("avp_pct")
    if avd and avp and float(avp) > 0:
        return round(float(avd) / (float(avp) / 100.0), 1)
    return 38.0


def plan_compilation(
    ledger: Ledger,
    channel: str,
    *,
    min_sec: float = 240.0,
    max_sec: float = 360.0,
    preset: str | None = None,
) -> dict[str, Any]:
    """Select top-scoring settled Shorts into a 4-6 min (or 8-11 min preset='longform_8_11m') compilation plan."""
    if preset == "longform_8_11m":
        min_sec, max_sec = LONGFORM_MIN_SEC, LONGFORM_MAX_SEC
    candidates = ledger.settled_video_candidates(channel)
    scored_rows = []
    for row in candidates:
        sc = score_video(row)
        dur = _estimate_duration_sec(row)
        scored_rows.append(
            {
                "video_id": row["video_id"],
                "topic_key": row.get("topic_key") or row["video_id"],
                "video_path": row.get("video_path"),
                "duration_sec": round(dur, 1),
                "score": sc["score"],
                "stayed_rate_pct": sc["stayed_rate_pct"],
                "avp_pct": sc["avp_pct"],
                "views_analytics": int(row.get("views_analytics") or 0),
            }
        )
    scored_rows.sort(key=lambda r: (-r["score"], -r["views_analytics"], r["video_id"]))

    selected: list[dict[str, Any]] = []
    total_sec = 0.0
    for item in scored_rows:
        dur = item["duration_sec"]
        if dur <= 0:
            continue
        if total_sec + dur <= max_sec:
            selected.append(item)
            total_sec += dur
        if total_sec >= max_sec:
            break

    return {
        "channel": channel,
        "ready": min_sec <= total_sec <= max_sec,
        "target_range_sec": [min_sec, max_sec],
        "total_sec": round(total_sec, 1),
        "video_count": len(selected),
        "segments": selected,
    }


ENDING_METRICS = ("avp_all", "avp_mobile", "stayed_pct", "subs_per_1k", "shares_per_1k", "feed_day1", "feed_day2", "feed_day3")


def ending_report(ledger: Ledger, channel: str) -> dict[str, Any]:
    """Loop-ending experiment: first-week numbers per arm, only for videos whose week has settled."""
    import statistics

    out: dict[str, Any] = {arm: {"n": 0, "values": {m: [] for m in ENDING_METRICS}} for arm in ("loop", "closed")}
    waiting = 0
    for row in reversed(ledger.list_experiments(channel)):  # oldest first
        try:
            meta = json.loads(row["meta_json"] or "{}")
        except ValueError:
            continue
        arm = meta.get("ending_arm") if isinstance(meta, dict) else None
        if arm not in out:
            continue
        fw = meta.get("first_week") or {}
        if not fw.get("complete"):
            waiting += 1
            continue
        days = list(fw.get("feed_views_by_day") or []) + [None] * 3
        vals = {**fw, "feed_day1": days[0], "feed_day2": days[1], "feed_day3": days[2]}
        out[arm]["n"] += 1
        for m in ENDING_METRICS:
            if vals.get(m) is not None:
                out[arm]["values"][m].append(vals[m])
    for arm in ("loop", "closed"):
        v = out[arm]["values"]
        out[arm]["median"] = {m: (statistics.median(v[m]) if v[m] else None) for m in ENDING_METRICS}
    out["waiting"] = waiting
    out["note"] = ("first 7 days per video; 3 per arm shows only a large difference, "
                   "avp_mobile leaves out TVs that loop by themselves")
    return out


def channel_report(ledger: Ledger, channel: str) -> dict[str, Any]:
    """Closed-loop performance report: scored videos + next arm recommendation + weekly compilation plan."""
    snaps = [dict(r) for r in ledger.latest_telemetry_snapshots(channel)]
    ranked = []
    for s in snaps:
        sc = score_video(s)
        ranked.append(
            {
                **sc,
                "views_data": s.get("views_data"),
                "views_analytics": s.get("views_analytics"),
                "engaged_views": s.get("engaged_views"),
                "privacy_status": s.get("privacy_status"),
            }
        )
    ranked.sort(key=lambda r: (-r["score"], -(r.get("views_data") or 0), r.get("video_id") or ""))
    return {
        "channel": channel,
        "video_count": len(ranked),
        "videos": ranked,
        "next_arm": recommend_next_arm(ledger, channel),
        "compilation": plan_compilation(ledger, channel),
        "ending_experiment": ending_report(ledger, channel),
    }
