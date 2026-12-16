"""70-second Two-Wave RAS story blueprints and 3-writer tournament assignment."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from . import ideas
from .ledger import Ledger

BLUEPRINTS_FILE = Path(__file__).with_name("blueprints.yaml")
ALL_OPENING_KINDS = ("question", "command", "you", "scene", "statement")


@lru_cache(maxsize=1)
def library() -> dict[str, Any]:
    data = yaml.safe_load(BLUEPRINTS_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != "studio.blueprints.v1":
        raise ValueError(f"invalid blueprint library in {BLUEPRINTS_FILE}")
    idea_lib = ideas.library()
    for bp_id, bp in data.get("blueprints", {}).items():
        bad_lenses = [x for x in bp.get("allowed_lenses", []) if x not in idea_lib["lenses"]]
        if bad_lenses:
            raise ValueError(f"blueprint {bp_id} references unknown lenses: {bad_lenses}")
        bad_levers = [x for x in bp.get("default_levers", []) if x not in idea_lib["levers"]]
        if bad_levers:
            raise ValueError(f"blueprint {bp_id} references unknown levers: {bad_levers}")
    return data


def resting_blueprints(hist: list[dict[str, Any]]) -> dict[str, int]:
    """Blueprint id -> how many more uploads it rests."""
    lib = library()
    win = int(lib["rotation"]["blueprint_window"])
    out: dict[str, int] = {}
    for bp_id in lib["blueprints"]:
        ago = next((i for i, h in enumerate(hist) if h.get("blueprint_id") == bp_id), None)
        if ago is not None and ago < win:
            out[bp_id] = win - ago
    return out


def select_tournament_triad(
    ledger: Ledger,
    channel: str,
    *,
    format_hint: str = "footage",
    count: int = 3,
) -> list[dict[str, Any]]:
    """Select `count` (default 3) distinct non-resting blueprints paired with 3 distinct non-resting lenses and 3 distinct opening kinds."""
    bp_lib = library()
    idea_lib = ideas.library()
    hist = ideas.history(ledger, channel)
    results = ideas.lens_results(hist)
    rest_lenses = ideas.resting_lenses(hist, results)
    if format_hint != "ladder" and ideas._ladder_rests(hist):
        rest_lenses.setdefault("zoom_out", 1)
    rest_bps = resting_blueprints(hist)
    barred_open = ideas._barred_opening(hist)
    last_levers = hist[0]["levers"] if hist and hist[0].get("levers") else None

    verdict_rank = {"promising": 0, "untested": 1, "too_early": 2, "mixed": 3, "weak": 4}
    candidate_bps = [b for b in bp_lib["blueprints"] if b not in rest_bps]
    if len(candidate_bps) < count:
        # Fallback if history somehow exhausted >=3 blueprints: take least-recently-used resting ones last
        resting_ordered = sorted(rest_bps, key=lambda k: rest_bps[k])
        for b in resting_ordered:
            if b not in candidate_bps:
                candidate_bps.append(b)
            if len(candidate_bps) >= count:
                break

    if format_hint == "ladder" and "unit_breaker_scale" in candidate_bps:
        candidate_bps.remove("unit_breaker_scale")
        candidate_bps.insert(0, "unit_breaker_scale")

    used_lenses: set[str] = set()
    used_openings: set[str] = set()
    triad: list[dict[str, Any]] = []

    for bp_id in candidate_bps:
        if len(triad) >= count:
            break
        bp = bp_lib["blueprints"][bp_id]
        allowed = list(bp["allowed_lenses"])
        free_allowed = [
            ln for ln in allowed if ln not in rest_lenses and ln not in used_lenses
        ]
        if not free_allowed:
            # Never assign a resting lens when non-resting lenses exist in the library (ideas.problems refuses resting lenses)
            any_free_global = [ln for ln in idea_lib["lenses"] if ln not in rest_lenses and ln not in used_lenses]
            if any_free_global:
                free_allowed = any_free_global
            else:
                free_allowed = [ln for ln in allowed if ln not in used_lenses]
        if not free_allowed:
            continue
        free_allowed.sort(key=lambda ln: verdict_rank.get(results["lenses"][ln]["verdict"], 3))
        chosen_lens = free_allowed[0]

        pref_openings = [k for k in bp.get("preferred_opening_kinds", ALL_OPENING_KINDS) if k != barred_open and k not in used_openings]
        if not pref_openings:
            pref_openings = [k for k in ALL_OPENING_KINDS if k != barred_open and k not in used_openings]
        if not pref_openings:
            pref_openings = [k for k in ALL_OPENING_KINDS if k not in used_openings]
        chosen_opening = pref_openings[0]

        levers = list(idea_lib["lenses"][chosen_lens]["levers"])
        if last_levers and sorted(levers) == sorted(last_levers):
            for alt_lv, meta in idea_lib["levers"].items():
                if alt_lv not in levers:
                    candidate_set = [levers[0], alt_lv]
                    stages = {idea_lib["levers"][x]["stage"] for x in candidate_set}
                    if "stop" in stages and (stages & {"stay", "share"}) and sorted(candidate_set) != sorted(last_levers):
                        levers = candidate_set
                        break

        used_lenses.add(chosen_lens)
        used_openings.add(chosen_opening)
        triad.append(
            {
                "blueprint_id": bp_id,
                "label": bp["label"],
                "lens": chosen_lens,
                "opening_kind": chosen_opening,
                "levers": levers,
                "roles_template": list(bp["roles_template"]),
                "act_guidance": dict(bp["act_guidance"]),
                "ras_primary": list(bp["ras_primary"]),
            }
        )
    return triad
