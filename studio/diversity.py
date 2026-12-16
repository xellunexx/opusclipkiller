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


def _recent_uploaded_history(ledger: Ledger, channel: str, limit: int = 200) -> list[dict[str, Any]]:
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


_SUBJECT_STOPWORDS = frozenset({
    "a", "about", "above", "across", "actual", "actually", "after", "again", "against", "all",
    "almost", "alone", "along", "already", "also", "always", "am", "among", "an", "and", "another",
    "answer", "answers", "any", "are", "around", "as", "ask", "at", "away", "back", "ball", "be",
    "because", "become", "becomes", "been", "before", "begin", "begins", "behind", "below", "beneath",
    "beside", "between", "beyond", "big", "biggest", "billion", "billions", "both", "break", "breaks",
    "broke", "built", "but", "by", "call", "called", "can", "cannot", "cause", "causes", "causing",
    "center", "change", "changes", "close", "closely", "come", "comes", "common", "compare", "completely",
    "could", "cosmic", "count", "curious", "dark", "darkness", "data", "day", "days", "deep", "defies",
    "defy", "degree", "degrees", "did", "different", "disappear", "disappears", "discover", "discovered",
    "discovery", "distance", "distant", "do", "does", "down", "drive", "drives", "driving", "drop",
    "during", "each", "earth", "easy", "edge", "end", "energy", "enough", "entire", "even", "ever",
    "every", "everything", "exact", "explain", "explains", "explanation", "extreme", "extremely", "eye",
    "eyes", "face", "fact", "facts", "far", "farther", "fast", "faster", "few", "final", "finalmoments",
    "finally", "find", "finds", "first", "follow", "for", "force", "forces", "form", "formed", "from",
    "full", "get", "gets", "giant", "give", "gives", "go", "goes", "gone", "great", "greater", "greatest",
    "grow", "grows", "guess", "had", "half", "hand", "happen", "happens", "has", "have", "having", "he",
    "hear", "heart", "heavy", "help", "helped", "here", "hidden", "hide", "hides", "high", "higher",
    "history", "hit", "hits", "hold", "holds", "home", "hot", "hotter", "hour", "hours", "how", "huge",
    "human", "humanity", "humans", "hundred", "hundreds", "idea", "if", "image", "imagine", "impossible",
    "in", "inch", "inches", "inside", "instead", "into", "invisible", "is", "it", "its", "just", "keep",
    "keeps", "kept", "key", "keys", "kill", "kilometer", "kilometers", "kind", "km", "know", "known",
    "large", "larger", "largest", "last", "late", "later", "layer", "lead", "leads", "learn", "leave",
    "leaves", "left", "less", "let", "life", "light", "like", "line", "lines", "listen", "little", "live",
    "long", "longer", "look", "looks", "lose", "lost", "lot", "loud", "low", "made", "make", "makes",
    "making", "many", "map", "mass", "massive", "matter", "may", "mean", "meaning", "means", "measure",
    "measured", "mesmerizing", "middle", "might", "mile", "miles", "million", "millions", "minute",
    "minutes", "mission", "moment", "moments", "month", "months", "more", "most", "move", "moves",
    "moving", "much", "must", "mystery", "mysteries", "name", "nasa", "near", "nearly", "never", "new",
    "newest", "next", "night", "no", "none", "normal", "not", "nothing", "now", "number", "object",
    "objects", "observation", "observations", "observed", "odd", "of", "off", "often", "old", "oldest",
    "on", "once", "one", "only", "open", "or", "ordinary", "other", "our", "out", "outer", "outside",
    "over", "own", "part", "parts", "pass", "passed", "past", "people", "percent", "physics", "picture",
    "place", "places", "planet", "planets", "point", "power", "powered", "pull", "pulls", "push", "put",
    "question", "quiet", "quite", "rare", "reach", "reached", "reaches", "real", "really", "reason",
    "record", "records", "release", "released", "releases", "releasing", "remain", "remains", "research",
    "reveal", "reveals", "right", "room", "run", "running", "runs", "said", "same", "saw", "say", "says",
    "scale", "scare", "scary", "science", "scientist", "scientists", "second", "seconds", "secret", "see",
    "seen", "send", "sending", "sent", "separate", "separating", "set", "shape", "shield", "short",
    "shorts", "should", "show", "shown", "shows", "side", "sight", "simple", "since", "single", "size",
    "sizes", "sky", "slow", "slower", "slowly", "small", "smaller", "smallest", "smash", "smashes", "so",
    "solid", "some", "somehow", "someone", "something", "soon", "sound", "source", "space", "speak",
    "special", "speed", "speeds", "stand", "start", "starts", "state", "stay", "stays", "step", "still",
    "stop", "stopped", "stops", "story", "strange", "study", "such", "suddenly", "surface", "surprising",
    "system", "take", "taken", "takes", "tell", "tells", "ten", "terrifying", "than", "that", "the",
    "their", "them", "then", "theories", "theory", "there", "these", "they", "thing", "things", "think",
    "this", "those", "though", "thousand", "thousands", "three", "through", "time", "times", "tiny",
    "today", "together", "ton", "tonight", "tons", "too", "top", "total", "touch", "toward", "towards",
    "travel", "traveled", "travelled", "travels", "trillion", "true", "truth", "try", "turn", "turning",
    "turns", "twice", "two", "under", "universe", "unlock", "until", "up", "upon", "us", "use", "used",
    "using", "very", "video", "view", "views", "violent", "wait", "waiting", "wall", "want", "was",
    "watch", "way", "ways", "we", "week", "weeks", "weigh", "weighing", "well", "were", "what", "when",
    "where", "which", "while", "who", "whole", "why", "wide", "will", "with", "within", "without",
    "word", "words", "work", "works", "world", "would", "written", "wrong", "year", "years", "yet",
    "you", "your", "yours", "yourself", "zoom", "esa",
})

_ASTRO_SYNONYMS: dict[str, str] = {
    "solar": "sun",
    "suns": "sun",
    "sunspot": "sunspot",
    "sunspots": "sunspot",
    "coronal": "corona",
    "auroras": "aurora",
    "aurorae": "aurora",
    "magnetic": "magnet",
    "magnetism": "magnet",
    "magnetosphere": "magnet",
    "geomagnetic": "magnet",
    "reconnection": "reconnect",
    "reconnecting": "reconnect",
    "twists": "twist",
    "twisted": "twist",
    "twisting": "twist",
    "snaps": "snap",
    "snapped": "snap",
    "snapping": "snap",
    "knots": "knot",
    "knotted": "knot",
    "flares": "flare",
    "superstorm": "storm",
    "superstorms": "storm",
    "storms": "storm",
    "voyagers": "voyager",
    "spacecraft": "probe",
    "probes": "probe",
    "hurricanes": "hurricane",
    "typhoons": "hurricane",
    "lunar": "moon",
    "moons": "moon",
    "tidal": "tide",
    "tides": "tide",
    "locking": "lock",
    "locked": "lock",
    "rotates": "rotat",
    "rotating": "rotat",
    "rotation": "rotat",
    "spins": "spin",
    "spinning": "spin",
    "galaxies": "galaxy",
    "galactic": "galaxy",
    "holes": "hole",
    "quasars": "quasar",
    "dwarfs": "dwarf",
    "dwarves": "dwarf",
    "nebulae": "nebula",
    "nebulas": "nebula",
    "clusters": "cluster",
    "superclusters": "supercluster",
    "asteroids": "asteroid",
    "comets": "comet",
    "exoplanets": "exoplanet",
    "rings": "ring",
}

_Q_TAG_PLAIN_RE = re.compile(r"\{q:[a-zA-Z0-9_]+\|([^{}]+)\}")


def _plain_narration(text: str) -> str:
    return _Q_TAG_PLAIN_RE.sub(r"\1", str(text or ""))


def _norm_quote_key(text: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", " ", _plain_narration(text).lower()).strip()
    return re.sub(r"\s+", " ", clean)


def subject_stems(text: str) -> set[str]:
    """Extract canonical astronomical phenomenon stems from a title, topic_key, or lead paragraph."""
    plain = _plain_narration(text).lower().replace("-", " ")
    tokens = re.findall(r"[a-z]{3,}", plain)
    stems: set[str] = set()
    for tok in tokens:
        if tok in _SUBJECT_STOPWORDS:
            continue
        mapped = _ASTRO_SYNONYMS.get(tok)
        if mapped:
            if mapped not in _SUBJECT_STOPWORDS:
                stems.add(mapped)
            continue
        if tok.endswith("ies") and len(tok) > 5:
            tok = tok[:-3] + "y"
        elif tok.endswith("ing") and len(tok) > 6:
            tok = tok[:-3]
        elif tok.endswith("ed") and len(tok) > 5:
            tok = tok[:-2]
        elif tok.endswith("es") and len(tok) > 5:
            tok = tok[:-2]
        elif tok.endswith("s") and not tok.endswith("ss") and len(tok) > 4:
            tok = tok[:-1]
        mapped2 = _ASTRO_SYNONYMS.get(tok, tok)
        if mapped2 not in _SUBJECT_STOPWORDS and len(mapped2) >= 3:
            stems.add(mapped2)
    return stems


def sync_channel_archive(
    ledger: Ledger,
    channel: str,
    ch: Any = None,
    *,
    fetch_remote: bool = False,
) -> list[dict[str, Any]]:
    """Persist full channel upload + live YouTube video history into `channel_archive` and return unified corpus."""
    by_vid: dict[str, dict[str, Any]] = {}
    for h in _recent_uploaded_history(ledger, channel, limit=500):
        vid = str(h.get("video_id") or h.get("render_id") or h.get("topic_key") or "").strip()
        if not vid:
            continue
        sdoc = h.get("script") or {}
        beats_list = [str(b.get("text") or "") for b in (sdoc.get("beats") or []) if isinstance(b, dict)]
        narration = _plain_narration(" ".join(beats_list))
        quotes = [str(f.get("quote") or "").strip() for f in (sdoc.get("facts") or []) if isinstance(f, dict) and f.get("quote")]
        urls = [str(f.get("source_url") or "").strip() for f in (sdoc.get("facts") or []) if isinstance(f, dict) and f.get("source_url")]
        by_vid[vid] = {
            "video_id": vid,
            "title": _plain_narration(str(sdoc.get("title") or "")),
            "description": _plain_narration(str(sdoc.get("description") or "")),
            "privacy_status": None,
            "published_at": h.get("claimed_at"),
            "topic_key": str(h.get("topic_key") or ""),
            "narration_text": narration,
            "quotes": quotes,
            "source_urls": urls,
        }

    if fetch_remote and ch is not None:
        try:
            from . import youtube

            api = youtube.ChannelAPI(channel, ch, ledger)
            cid, _ = api.whoami()
            for vit in youtube.list_all_uploads(api.svc, cid):
                rvid = str(vit.get("id") or "").strip()
                if not rvid:
                    continue
                sn = vit.get("snippet") or {}
                st = vit.get("status") or {}
                existing = by_vid.get(rvid, {})
                by_vid[rvid] = {
                    "video_id": rvid,
                    "title": str(sn.get("title") or existing.get("title") or ""),
                    "description": str(sn.get("description") or existing.get("description") or ""),
                    "privacy_status": st.get("privacyStatus") or existing.get("privacy_status"),
                    "published_at": sn.get("publishedAt") or existing.get("published_at"),
                    "topic_key": existing.get("topic_key") or "",
                    "narration_text": existing.get("narration_text") or "",
                    "quotes": existing.get("quotes") or [],
                    "source_urls": existing.get("source_urls") or [],
                }
        except Exception:
            pass

    if by_vid:
        ledger.upsert_channel_archive_items(channel, list(by_vid.values()))
    return channel_archive_corpus(ledger, channel)


def channel_archive_corpus(ledger: Ledger, channel: str) -> list[dict[str, Any]]:
    """Return unified full-history channel entries (merging `uploads` scripts + `channel_archive` rows)."""
    merged: dict[str, dict[str, Any]] = {}
    for row in ledger.list_channel_archive(channel):
        vid = str(row.get("video_id") or "").strip()
        if vid:
            merged[vid] = dict(row)
    for h in _recent_uploaded_history(ledger, channel, limit=500):
        vid = str(h.get("video_id") or h.get("render_id") or h.get("topic_key") or "").strip()
        if not vid:
            continue
        sdoc = h.get("script") or {}
        beats_list = [str(b.get("text") or "") for b in (sdoc.get("beats") or []) if isinstance(b, dict)]
        lead_txt = _plain_narration(" ".join(beats_list[:3]))
        narration = _plain_narration(" ".join(beats_list))
        quotes = [str(f.get("quote") or "").strip() for f in (sdoc.get("facts") or []) if isinstance(f, dict) and f.get("quote")]
        urls = [str(f.get("source_url") or "").strip() for f in (sdoc.get("facts") or []) if isinstance(f, dict) and f.get("source_url")]
        cur = merged.get(vid, {})
        merged[vid] = {
            "video_id": vid,
            "title": cur.get("title") or _plain_narration(str(sdoc.get("title") or "")),
            "description": cur.get("description") or _plain_narration(str(sdoc.get("description") or "")),
            "topic_key": str(h.get("topic_key") or cur.get("topic_key") or ""),
            "lead_text": lead_txt,
            "narration_text": cur.get("narration_text") or narration,
            "quotes": quotes or cur.get("quotes") or [],
            "source_urls": urls or cur.get("source_urls") or [],
            "has_ladder": bool(h.get("has_ladder")),
        }

    out: list[dict[str, Any]] = []
    for entry in merged.values():
        headline_blob = " ".join(
            x for x in (
                str(entry.get("topic_key") or "").replace("-", " "),
                str(entry.get("title") or ""),
            )
            if x
        )
        lead_blob = " ".join(
            x for x in (
                headline_blob,
                str(entry.get("lead_text") or ""),
                str(entry.get("description") or "")[:200],
            )
            if x
        )
        entry["headline_stems"] = subject_stems(headline_blob)
        entry["subject_stems"] = subject_stems(lead_blob)
        entry["quote_norms"] = [
            _norm_quote_key(q) for q in (entry.get("quotes") or []) if len(_norm_quote_key(q)) >= 32
        ]
        entry["narration_norm"] = _norm_quote_key(entry.get("narration_text") or "")
        out.append(entry)
    return out


def excluded_quote_norms(ledger: Ledger, channel: str) -> set[str]:
    """Normalized verbatim quotes already spoken in past channel videos."""
    used: set[str] = set()
    for entry in channel_archive_corpus(ledger, channel):
        for qn in entry.get("quote_norms") or ():
            if qn:
                used.add(qn)
    return used


# 2026-12-16: "solar" (sun) + "coronal" (corona) made a CME Short "the same subject" as the corona-heating Short
GENERIC_BODY_STEMS = frozenset({"sun", "star", "earth", "planet", "moon", "space", "sky"})


def archive_subject_match(
    title_and_lead: str,
    corpus: list[dict[str, Any]],
    *,
    headline_only: str = "",
) -> dict[str, Any] | None:
    """Return the matching archive entry if `title_and_lead` covers an astronomical phenomenon already on the channel.
    Shared body words (GENERIC_BODY_STEMS) never count: they say where a Short happens, not what happens there."""
    cand_stems = subject_stems(title_and_lead) - GENERIC_BODY_STEMS
    cand_head = (subject_stems(headline_only) - GENERIC_BODY_STEMS) if headline_only else cand_stems
    if len(cand_stems) < 2 and len(cand_head) < 2:
        return None
    best_match: dict[str, Any] | None = None
    best_score = 0.0
    for entry in corpus:
        arch_head: set[str] = set(entry.get("headline_stems") or ()) - GENERIC_BODY_STEMS
        arch_stems: set[str] = set(entry.get("subject_stems") or ()) - GENERIC_BODY_STEMS
        # Check both tight headline-to-headline overlap and broader lead-to-lead overlap
        pairs = []
        if len(cand_head) >= 2 and len(arch_head) >= 2:
            pairs.append((cand_head, arch_head))
        if len(cand_stems) >= 2 and len(arch_head) >= 2:
            pairs.append((cand_stems, arch_head))
        if len(cand_stems) >= 2 and len(arch_stems) >= 2:
            pairs.append((cand_stems, arch_stems))
        for a_set, b_set in pairs:
            shared = a_set & b_set
            if len(shared) < 2:
                continue
            min_ratio = len(shared) / min(len(a_set), len(b_set))
            jaccard = len(shared) / len(a_set | b_set)
            if min_ratio >= 0.50 or jaccard >= 0.34 or len(shared) >= 4 or (len(shared) >= 3 and min_ratio >= 0.38):
                score = min_ratio + 0.05 * len(shared)
                if score > best_score:
                    best_score = score
                    best_match = {
                        "video_id": entry.get("video_id"),
                        "topic_key": entry.get("topic_key"),
                        "title": entry.get("title"),
                        "shared_stems": sorted(shared),
                        "overlap_ratio": round(min_ratio, 3),
                    }
    return best_match


def is_candidate_covered(
    title: str,
    summary: str,
    ledger: Ledger,
    channel: str = "mode_b",
    *,
    corpus: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Check whether a Discovery Radar story or topic query repeats an existing channel video."""
    arch = corpus if corpus is not None else channel_archive_corpus(ledger, channel)
    return archive_subject_match(f"{title} {summary[:220]}", arch, headline_only=title)


def archive_problems(script: Any, ledger: Ledger, channel: str) -> list[str]:
    """Fail-closed full-history dedup gate: blocks reused verbatim quotes and already-covered channel subjects."""
    if channel != "mode_b":
        return []
    doc = script.model_dump(mode="json") if hasattr(script, "model_dump") else dict(script)
    corpus = channel_archive_corpus(ledger, channel)
    if not corpus:
        return []

    probs: list[str] = []
    # 1. Verbatim fact quote / spoken `{q:...}` reuse check across ALL past videos
    cand_quotes: list[str] = []
    for f in (doc.get("facts") or []):
        if isinstance(f, dict) and f.get("quote"):
            cand_quotes.append(str(f["quote"]))
    for b in (doc.get("beats") or []):
        if isinstance(b, dict) and b.get("text"):
            for m in _Q_TAG_PLAIN_RE.finditer(str(b["text"])):
                cand_quotes.append(m.group(1))

    reused_hits: list[str] = []
    for cq in cand_quotes:
        cqn = _norm_quote_key(cq)
        if len(cqn) < 32 or len(cqn.split()) < 6:
            continue
        for entry in corpus:
            matched = any(cqn in qn or qn in cqn for qn in (entry.get("quote_norms") or ()))
            if not matched and entry.get("narration_norm") and len(cqn) >= 40:
                matched = cqn in entry["narration_norm"]
            if matched:
                label = entry.get("topic_key") or entry.get("title") or entry.get("video_id")
                hit_id = f"{entry.get('video_id')}:{label}"
                if hit_id not in reused_hits:
                    reused_hits.append(hit_id)
                break
    if reused_hits:
        probs.append(
            f"ARCHIVE_FACT_QUOTE_REUSED:script reuses verbatim fact quote(s) already spoken in channel history "
            f"({', '.join(reused_hits[:3])}) | fix: pick a fresh astronomical discovery not yet on the channel"
        )

    # 2. Full-history subject / phenomenon overlap check (for non-ladder Shorts; ladders have `CLONE_LADDER_CAST`)
    if not doc.get("ladder"):
        beats_list = [str(b.get("text") or "") for b in (doc.get("beats") or []) if isinstance(b, dict)]
        headline = f"{str(doc.get('topic_key') or '').replace('-', ' ')} {doc.get('title') or ''}"
        lead_blob = f"{headline} {_plain_narration(' '.join(beats_list[:3]))}"
        subj_hit = archive_subject_match(lead_blob, corpus, headline_only=headline)
        if subj_hit is not None:
            probs.append(
                f"ARCHIVE_SUBJECT_ALREADY_COVERED:overlaps existing channel video {subj_hit['video_id']!r} "
                f"({subj_hit['topic_key'] or subj_hit['title']!r}) on stems {subj_hit['shared_stems']} | "
                f"fix: choose an unrelated astronomical phenomenon via `studio radar --channel mode_b`"
            )
    return probs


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
    """Reject candidate `mode_b` scripts that recycle channel-archive subjects/quotes or recent ladder casts."""
    if channel != "mode_b":
        return []
    probs = archive_problems(script, ledger, channel)
    if getattr(script, "ladder", None) is None:
        return probs
    script_doc = script.model_dump(mode="json") if hasattr(script, "model_dump") else dict(script)
    opening, new_cast = extract_ladder_cast(script_doc)
    if not new_cast:
        return probs

    hist = _recent_uploaded_history(ledger, channel, limit=20)
    recent_ladders = [h for h in hist if h["has_ladder"]][:RECENT_LADDER_WINDOW]
    if not recent_ladders:
        return probs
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
