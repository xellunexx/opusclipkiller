"""Systemic subject/pillar diversity planner and anti-clone gate for mode_b.

Prevents the pipeline from recycling the same planet ladder or opening shot twice in a row:
- Rotates across 6 distinct astrophysics/NASA content pillars (`PILLARS`).
- Inspects recent uploaded `mode_b` renders in the ledger + their `script.json` ladder rungs.
- Rejects candidate ladder scripts that reuse the immediately previous opening rung entity OR >=50% of any
  of the last 3 uploaded ladders' entity cast (`CLONE_OPENING_RUNG`, `CLONE_LADDER_CAST`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .ledger import Ledger

CAST_OVERLAP_MAX = 0.50
RECENT_LADDER_WINDOW = 3
RECENT_PILLAR_COOLDOWN = 2

PILLARS: list[dict[str, Any]] = [
    {
        "id": "black_holes_gravity",
        "label": "Black Holes, Neutron Stars & Extreme Gravity",
        "format": "hyperframes_ladder",
        "visual_draws": ["pulsar", "black_hole"],
        "opening_anchors": ["Neutron Star (20 km)", "Magnetar", "Cygnus X-1"],
        "keywords": ("black hole", "neutron star", "pulsar", "magnetar", "event horizon", "sagittarius", "m87", "ton 618", "qso", "singularity"),
        "nasa_seeds": [
            "https://imagine.gsfc.nasa.gov/science/objects/neutron_stars1.html",
            "https://science.nasa.gov/universe/black-holes/",
            "https://www.nasa.gov/universe/nasa-animation-sizes-up-the-universes-biggest-black-holes/",
            "https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-87/",
        ],
    },
    {
        "id": "planetary_extremes",
        "label": "Planetary Extremes, Super-Canyons & Razor Rings",
        "format": "hyperframes_ladder",
        "visual_draws": ["ringed", "plain"],
        "opening_anchors": ["Olympus Mons", "Valles Marineris", "Saturn Rings"],
        "keywords": ("mars", "olympus", "valles marineris", "saturn", "ring", "neptune", "uranus", "venus", "titan", "europa"),
        "nasa_seeds": [
            "https://science.nasa.gov/mars/facts/",
            "https://science.nasa.gov/saturn/facts/",
            "https://science.nasa.gov/neptune/facts/",
        ],
    },
    {
        "id": "stellar_giants_deaths",
        "label": "White Dwarfs, Hypergiant Stars & Supernovae",
        "format": "hyperframes_ladder",
        "visual_draws": ["star", "pulsar"],
        "opening_anchors": ["White Dwarf", "Red Dwarf", "UY Scuti", "Betelgeuse"],
        "keywords": ("white dwarf", "red giant", "supergiant", "hypergiant", "supernova", "betelgeuse", "uy scuti", "sirius", "nebula"),
        "nasa_seeds": [
            "https://science.nasa.gov/universe/stars/",
            "https://imagine.gsfc.nasa.gov/science/objects/dwarfs2.html",
        ],
    },
    {
        "id": "voyage_and_speed",
        "label": "Speed of Light Delays, Voyager & Cosmic Distances",
        "format": "hyperframes_ladder",
        "visual_draws": ["plain", "star"],
        "opening_anchors": ["Voyager 1", "Photon (1 second)", "Oort Cloud"],
        "keywords": ("voyager", "speed of light", "heliosphere", "oort", "spacecraft", "signal", "probe", "traveled"),
        "nasa_seeds": [
            "https://science.nasa.gov/mission/voyager/",
            "https://science.nasa.gov/exoplanets/what-is-a-light-year/",
        ],
    },
    {
        "id": "deep_galaxies_cosmos",
        "label": "Galaxies, Voids & Cosmic Web Scale",
        "format": "hyperframes_ladder",
        "visual_draws": ["galaxy", "star"],
        "opening_anchors": ["Local Star Cluster", "Andromeda", "IC 1101", "Bootes Void"],
        "keywords": ("andromeda", "ic 1101", "virgo", "local group", "supercluster", "laniakea", "cosmic web", "void", "observable universe"),
        "nasa_seeds": [
            "https://science.nasa.gov/universe/galaxies/",
            "https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-31/",
        ],
    },
    {
        "id": "solar_and_nasa_mysteries",
        "label": "Real NASA Footage Mysteries (Flares, Auroras, Asteroids)",
        "format": "nasa_footage",
        "visual_draws": ["photo"],
        "opening_anchors": ["NASA SDO Footage", "JWST Deep Field", "Hubble Jet"],
        "keywords": ("aurora", "flare", "corona", "hurricane", "tidal", "asteroid", "comet", "exoplanet", "james webb", "jwst", "magnetic"),
        "nasa_seeds": [
            "https://science.nasa.gov/sun/facts/",
            "https://science.nasa.gov/universe/exoplanets/",
        ],
    },
]

_PILLAR_BY_ID = {p["id"]: p for p in PILLARS}
_FILLER_TOKENS = frozenset({"our", "the", "a", "an", "inside", "outside", "orbit", "s", "from", "to", "center", "heart", "edge"})


def _normalize_entity(raw: str) -> str:
    s = raw.lower().replace("'s", " ").replace("\u2019s", " ")
    toks = [t for t in re.findall(r"[a-z0-9*]+", s) if t not in _FILLER_TOKENS]
    return " ".join(toks).strip()


def extract_ladder_cast(script_doc: dict[str, Any]) -> tuple[str | None, set[str]]:
    """Return `(opening_entity, normalized_entity_set)` from a script dict's ladder rungs."""
    lad = script_doc.get("ladder")
    if not isinstance(lad, dict):
        return None, set()
    rungs = lad.get("rungs") or []
    opening: str | None = None
    cast: set[str] = set()
    for idx, rung in enumerate(rungs):
        if not isinstance(rung, dict):
            continue
        if rung.get("kind") == "ruler":
            continue
        label = str(rung.get("label") or rung.get("id") or "").strip()
        norm = _normalize_entity(label)
        if not norm:
            continue
        if idx == 0 or opening is None:
            opening = norm
        cast.add(norm)
    return opening, cast


def _keyword_hits(hay: str, keywords: tuple[str, ...]) -> int:
    """Whole words only: "ring" is in "rings", not in "during" or "string"."""
    return sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}(?:s|es)?\b", hay))


def pillar_hits(topic_key: str, text: str = "") -> int:
    """How many pillar keywords the text holds; 0 = classify_pillar only falls back to a default."""
    hay = f"{topic_key.replace('-', ' ')} {text}".lower()
    return sum(_keyword_hits(hay, p["keywords"]) for p in PILLARS)


def classify_pillar(topic_key: str, text: str = "") -> str:
    """Map a topic_key + script text onto one of the 6 `PILLARS`."""
    hay = f"{topic_key.replace('-', ' ')} {text}".lower()
    best_id = "solar_and_nasa_mysteries"
    best_hits = 0
    for p in PILLARS:
        hits = _keyword_hits(hay, p["keywords"])
        if hits > best_hits:
            best_hits = hits
            best_id = p["id"]
    if best_hits > 0:
        return best_id
    if "earth" in hay or "jupiter" in hay:
        return "planetary_extremes"
    return "solar_and_nasa_mysteries"


def _recent_uploaded_history(ledger: Ledger, channel: str, limit: int = 20) -> list[dict[str, Any]]:
    with ledger.connect() as con:
        rows = con.execute(
            """
            SELECT u.upload_id, u.status AS upload_status, u.claimed_at,
                   u.video_id, r.render_id, r.topic_key, r.video_path
            FROM uploads u
            JOIN renders r ON r.render_id = u.render_id
            WHERE u.channel = ? AND u.status <> 'RELEASED_BEFORE_UPLOAD'
            ORDER BY u.claimed_at DESC, u.rowid DESC
            LIMIT ?
            """,
            (channel, limit),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        d = dict(row)
        vp = d.get("video_path") or ""
        sp = Path(vp).with_name("script.json") if vp else None
        sdoc: dict[str, Any] = {}
        if sp and sp.is_file():
            try:
                sdoc = json.loads(sp.read_text(encoding="utf-8"))
            except Exception:
                sdoc = {}
        opening, cast = extract_ladder_cast(sdoc)
        beats_txt = " ".join(str(b.get("text") or "") for b in (sdoc.get("beats") or []) if isinstance(b, dict))
        pillar = classify_pillar(str(d.get("topic_key") or ""), f"{sdoc.get('title', '')} {beats_txt}")
        out.append({
            "topic_key": d["topic_key"],
            "video_id": d["video_id"],
            "script": sdoc,
            "render_id": d["render_id"],
            "claimed_at": d["claimed_at"],
            "pillar": pillar,
            "has_ladder": bool(sdoc.get("ladder")),
            "opening_entity": opening,
            "cast": sorted(cast),
        })
    return out


def _ladder_window() -> int:
    import yaml

    ideas_p = Path(__file__).with_name("ideas.yaml")
    if not ideas_p.is_file():
        return 0
    return int((yaml.safe_load(ideas_p.read_text(encoding="utf-8")) or {}).get("rotation", {}).get("ladder_window", 0))


def recommend_next_theme(ledger: Ledger, channel: str) -> dict[str, Any]:
    """Recommend an uncovered pillar & visual draw style based on upload history."""
    hist = _recent_uploaded_history(ledger, channel, limit=25)
    recent_pillars = [h["pillar"] for h in hist[:RECENT_PILLAR_COOLDOWN]]
    counts = {p["id"]: 0 for p in PILLARS}
    for h in hist:
        if h["pillar"] in counts:
            counts[h["pillar"]] += 1

    candidates = [p for p in PILLARS if p["id"] not in recent_pillars] or list(PILLARS)
    candidates.sort(key=lambda p: (counts.get(p["id"], 0), PILLARS.index(p)))
    chosen = candidates[0]

    recent_ladders = [h for h in hist if h["has_ladder"]][:RECENT_LADDER_WINDOW]
    banned_opening = recent_ladders[0]["opening_entity"] if recent_ladders else None
    recent_cast: list[str] = sorted({e for h in recent_ladders for e in h["cast"]})
    lw = _ladder_window()
    ladder_resting = lw > 0 and any(h["has_ladder"] for h in hist[:lw])

    return {
        "channel": channel,
        "recommended_pillar": chosen["id"],
        "label": chosen["label"],
        "format": "nasa_footage" if ladder_resting else chosen["format"],
        "visual_draws": chosen["visual_draws"],
        "opening_anchors": chosen["opening_anchors"],
        "nasa_seeds": chosen["nasa_seeds"],
        "recent_pillars": recent_pillars,
        "pillar_counts": counts,
        "banned_opening_entity": banned_opening,
        "recent_ladder_cast": recent_cast,
        "recent_uploads": [
            {"topic_key": h["topic_key"], "pillar": h["pillar"], "opening_entity": h["opening_entity"]}
            for h in hist[:5]
        ],
    }


def check_diversity(script: Any, ledger: Ledger, channel: str) -> list[str]:
    """Reject candidate `mode_b` ladder scripts that recycle recent openings or >=50% of recent rung casts."""
    if channel != "mode_b" or getattr(script, "ladder", None) is None:
        return []
    script_doc = script.model_dump(mode="json") if hasattr(script, "model_dump") else dict(script)
    opening, new_cast = extract_ladder_cast(script_doc)
    if not new_cast:
        return []

    hist = _recent_uploaded_history(ledger, channel, limit=20)
    recent_ladders = [h for h in hist if h["has_ladder"]][:RECENT_LADDER_WINDOW]
    if not recent_ladders:
        return []

    probs: list[str] = []
    prev0 = recent_ladders[0]
    if opening and prev0.get("opening_entity") and opening == prev0["opening_entity"]:
        probs.append(
            f"CLONE_OPENING_RUNG:starts on {opening!r}, matching immediately previous upload "
            f"{prev0['topic_key']!r} | fix: pick a new opening object from `studio plan --channel mode_b`"
        )

    for prev in recent_ladders:
        prev_cast = set(prev.get("cast") or ())
        if not prev_cast:
            continue
        shared = sorted(new_cast & prev_cast)
        overlap = len(shared) / max(1, min(len(new_cast), len(prev_cast)))
        if overlap >= CAST_OVERLAP_MAX:
            probs.append(
                f"CLONE_LADDER_CAST:{int(round(overlap * 100))}% rung overlap ({shared}) with recent upload "
                f"{prev['topic_key']!r} | fix: switch content pillar via `studio plan --channel mode_b`"
            )
            break

    return probs
