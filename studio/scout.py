"""Read-only Statistical Topic & Format Outlier Scout (Viral v3).

Strictly metadata-only via YouTube Data API v3 (channels.list + playlistItems.list + videos.list):
- Never downloads competitor video/audio streams.
- Never scrapes HTML, cookies, or private APIs, and never writes to YouTube.
- Ranks candidate topics using log-space MAD Z-scores, channel-relative outlier ratio,
  recency-adjusted velocity (+ longitudinal snapshot deltas), engagement/debate ratio,
  and HyperFrames scale / Evidence Gate v3 format fit.
"""

from __future__ import annotations

import math
import re
import statistics
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .config import Channel
from .ledger import Ledger, utc_now
from .telemetry import parse_iso_duration
from .vault import Vault
from .youtube import build_service, load_credentials

SCOUT_FILE = Path(__file__).with_name("scout_channels.yaml")

SCALE_TERMS = (
    "zoom", "scale", "size", "bigger", "biggest", "largest", "smallest", "fit", "fits", "inside",
    "disappear", "disappears", "vanish", "million", "billion", "trillion", "light year", "light-year",
    "lightyear", "compare", "comparison", "universe scale", "how big", "how small", "distance",
    "wide", "across", "weight", "heavy", "sugar cube", "grain of sand",
)
SPACE_TERMS = (
    "sun", "earth", "moon", "jupiter", "saturn", "mars", "venus", "mercury", "uranus", "neptune",
    "pluto", "black hole", "neutron star", "pulsar", "supernova", "nebula", "galaxy", "milky way",
    "andromeda", "star", "solar", "flare", "corona", "orbit", "gravity", "speed of light", "universe",
    "planet", "asteroid", "comet", "exoplanet", "magnetar", "quasar", "photon", "spacetime", "nasa",
    "space", "cosmos",
)
PENALTY_TERMS = (
    "podcast", "interview", "reacts", "reaction", "trailer", "rumor", "leaked", "drama", "beef",
    "tier list", "meme", "q&a", "livestream", "live stream", "unboxing", "vlog", "elon", "trump",
    "politics", "movie", "anime", "game", "roblox", "minecraft", "ufo sighting", "aliens confirmed",
)
_WORD_RE = re.compile(r"[a-z0-9]+")


def _compile_term_patterns(terms: tuple[str, ...]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    return tuple((t, re.compile(rf"\b{re.escape(t)}\b", re.I)) for t in terms)


_SCALE_PATS = _compile_term_patterns(SCALE_TERMS)
_SPACE_PATS = _compile_term_patterns(SPACE_TERMS)
_PENALTY_PATS = _compile_term_patterns(PENALTY_TERMS)
_LADDER_TITLE_PAT = re.compile(r"\b(?:zoom|scale|fits|disappear|bigger|size)\b", re.I)
_COMPARE_TITLE_PAT = re.compile(r"\b(?:compare|weight|heavy|sugar|times|vs|versus)\b", re.I)
_HOOK_WORD_PAT = re.compile(r"\b(?:until|why|what happens|if|never|impossible)\b", re.I)
_SEED_PATS = _compile_term_patterns((
    "solar flare", "black hole", "neutron star", "milky way", "jupiter", "saturn",
    "sun", "moon", "earth", "mars", "supernova", "nebula", "galaxy", "aurora",
))


def load_scout_config(path: Path = SCOUT_FILE) -> dict[str, Any]:
    if not path.is_file():
        return {"defaults": {}, "channels": {}}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict) or data.get("schema_version") != "studio.scout.v1":
        raise ValueError(f"invalid scout config schema in {path}")
    return data


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _tokens(text: str) -> set[str]:
    stop = {"the", "a", "an", "in", "of", "on", "to", "for", "and", "or", "is", "are", "how", "why", "what", "when"}
    return {t for t in _WORD_RE.findall(text.lower()) if len(t) >= 3 and t not in stop}


def is_topic_covered(title: str, known_topic_keys: set[str], *, jaccard_threshold: float = 0.5) -> bool:
    """True when `title` substantially overlaps any already-rendered topic_key in ledger."""
    t_toks = _tokens(title)
    if not t_toks or not known_topic_keys:
        return False
    for key in known_topic_keys:
        k_toks = _tokens(key.replace("-", " "))
        if not k_toks:
            continue
        inter = len(t_toks & k_toks)
        union = len(t_toks | k_toks)
        if union > 0 and (inter / union) >= jaccard_threshold:
            return True
    return False


def classify_format_fit(title: str, description: str = "", tags: list[str] | None = None) -> tuple[float, str, str]:
    """Return (format_fit 0..1, archetype, suggested_nasa_seed) using HyperFrames + NASA Evidence Gate heuristics."""
    hay = " ".join([title, description[:300], " ".join(tags or [])])

    scale_hits = [t for t, pat in _SCALE_PATS if pat.search(hay)]
    space_hits = [t for t, pat in _SPACE_PATS if pat.search(hay)]
    pen_hits = [t for t, pat in _PENALTY_PATS if pat.search(hay)]

    score = 0.0
    title_scale = any(pat.search(title) for _, pat in _SCALE_PATS)
    score += min(0.50, 0.22 * len(scale_hits) if title_scale else 0.14 * len(scale_hits))
    score += min(0.45, 0.18 * len(space_hits))
    if "?" in title or _HOOK_WORD_PAT.search(title):
        score += 0.10
    score -= min(0.70, 0.30 * len(pen_hits))
    score = round(max(0.0, min(1.0, score)), 3)

    if len(scale_hits) >= 2 or _LADDER_TITLE_PAT.search(title):
        archetype = "hyperframes_ladder"
    elif _COMPARE_TITLE_PAT.search(title):
        archetype = "scale_compare"
    else:
        archetype = "cosmic_paradox"

    seed_tokens = [t for t, pat in _SEED_PATS if pat.search(hay)]
    nasa_seed = seed_tokens[0] if seed_tokens else " ".join(sorted(_tokens(title))[:3])
    return score, archetype, nasa_seed


def score_channel_shorts(
    shorts: list[dict[str, Any]],
    *,
    now: datetime | None = None,
    previous_snapshots: dict[str, dict[str, Any]] | None = None,
    known_topics: set[str] | None = None,
    min_channel_shorts: int = 3,
) -> list[dict[str, Any]]:
    """Score one competitor channel's Shorts strictly relative to its own median + MAD baseline."""
    if len(shorts) < min_channel_shorts:
        return []

    ref_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    prev_map = previous_snapshots or {}
    known = known_topics or set()

    views_list = [max(0, int(s.get("views") or 0)) for s in shorts]
    med_views = float(statistics.median(views_list)) if views_list else 0.0
    log_vs = [math.log1p(v) for v in views_list]
    log_med = float(statistics.median(log_vs))
    mad = float(statistics.median([abs(x - log_med) for x in log_vs]))
    denom = max(mad, 0.15)

    vph_raw: list[float] = []
    ages_h: list[float] = []
    for s, v in zip(shorts, views_list):
        pub = _parse_iso(s.get("published_at"))
        age_h = max(1.0, (ref_now - pub).total_seconds() / 3600.0) if pub else 720.0
        ages_h.append(age_h)
        vph_raw.append(v / age_h)
    med_vph = max(0.1, float(statistics.median(vph_raw)))

    fresh_vph = [r for r, ah in zip(vph_raw, ages_h) if ah <= 168.0]
    cat_vph = [r for r, ah in zip(vph_raw, ages_h) if ah > 168.0]
    med_fresh_vph = max(0.1, float(statistics.median(fresh_vph))) if len(fresh_vph) >= 2 else med_vph
    med_cat_vph = max(0.1, float(statistics.median(cat_vph))) if len(cat_vph) >= 2 else med_vph

    scored: list[dict[str, Any]] = []
    for s, views, log_v, age_h, vph in zip(shorts, views_list, log_vs, ages_h, vph_raw):
        likes = max(0, int(s.get("likes") or 0))
        comments = max(0, int(s.get("comments") or 0))
        ratio = views / max(1.0, med_views)
        mad_z = 0.6745 * (log_v - log_med) / denom

        # 1. Outlier score (0..1): 55% log-MAD Z-score + 45% bounded channel ratio lift
        z_norm = max(0.0, min(1.0, mad_z / 3.5))
        ratio_norm = min(1.0, math.log1p(max(0.0, ratio - 1.0)) / math.log1p(9.0))
        outlier_sub = 0.55 * z_norm + 0.45 * ratio_norm

        # 2. Age-cohort normalized relative velocity (+ longitudinal snapshot delta if already tracked)
        cohort_med_vph = med_fresh_vph if age_h <= 168.0 else med_cat_vph
        vel_rel = vph / cohort_med_vph
        vel_rel_norm = min(1.0, math.log1p(max(0.0, vel_rel - 0.5)) / math.log1p(9.5))
        vel_abs_norm = min(1.0, math.log1p(vph) / math.log1p(5000.0))
        vel_sub = 0.65 * vel_rel_norm + 0.35 * vel_abs_norm

        prev = prev_map.get(s["video_id"])
        delta_vph = None
        if prev is not None and prev.get("pulled_at"):
            p_dt = _parse_iso(prev["pulled_at"])
            if p_dt is not None and ref_now > p_dt:
                dt_h = max(0.25, (ref_now - p_dt).total_seconds() / 3600.0)
                delta_vph = round(max(0, views - int(prev.get("views") or 0)) / dt_h, 2)
                if delta_vph > med_vph:
                    vel_sub = min(1.0, vel_sub + 0.15)

        # 3. Engagement & debate weighted signal (comments weighted 4x to unlock 0-comment gap)
        eng_rate = (likes + 4.0 * comments) / max(1, views)
        eng_sub = min(1.0, eng_rate / 0.06)

        # 4. Format fit + Evidence Gate v3 compatibility
        tags = list(s.get("tags") or [])
        fmt_fit, archetype, nasa_seed = classify_format_fit(
            s.get("title") or "",
            s.get("description") or "",
            tags,
        )

        scout_score = round(100.0 * (0.35 * outlier_sub + 0.25 * vel_sub + 0.15 * eng_sub + 0.25 * fmt_fit), 2)
        title = s.get("title") or ""
        covered = is_topic_covered(title, known)
        scored.append({
            "video_id": s["video_id"],
            "url": f"https://www.youtube.com/shorts/{s['video_id']}",
            "source_handle": s.get("source_handle") or "",
            "source_channel_id": s.get("source_channel_id") or "",
            "source_channel_title": s.get("source_channel_title") or "",
            "title": title,
            "published_at": s.get("published_at"),
            "age_days": round(age_h / 24.0, 1),
            "duration_sec": int(s.get("duration_sec") or 0),
            "views": views,
            "likes": likes,
            "comments": comments,
            "median_views": round(med_views, 1),
            "outlier_ratio": round(ratio, 2),
            "mad_z": round(mad_z, 2),
            "velocity_vph": round(vph, 2),
            **({"delta_vph": delta_vph} if delta_vph is not None else {}),
            "engagement_rate": round(eng_rate, 4),
            "format_fit": fmt_fit,
            "archetype": archetype,
            "nasa_seed": nasa_seed,
            "scout_score": scout_score,
            "already_covered": covered,
            "tags": tags[:10],
            "pulled_at": ref_now.isoformat(),
        })
    return scored


def _fetch_channel_shorts(
    yt,
    handle: str,
    *,
    channel_key: str,
    ledger: Ledger,
    max_duration_sec: int,
    lookback_days: int,
    per_channel_limit: int,
    now: datetime,
) -> tuple[list[dict[str, Any]], int]:
    """Read-only fetch of recent uploads for one @handle via channels.list + playlistItems + videos.list."""
    units = 0
    clean_handle = handle if handle.startswith("@") else f"@{handle}"
    ch_resp = yt.channels().list(part="contentDetails,snippet,statistics", forHandle=clean_handle).execute()
    ledger.log_api(channel_key, "scout.channels.list", 1)
    units += 1

    items = ch_resp.get("items") or []
    if not items:
        return [], units
    item0 = items[0]
    cid = item0["id"]
    ctitle = (item0.get("snippet") or {}).get("title") or clean_handle
    uploads_pl = ((item0.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
    if not uploads_pl:
        return [], units

    # Real YouTube channels (24-char UC...) expose a dedicated UUSH Shorts playlist; query it first with fallback
    target_pl = f"UUSH{cid[2:]}" if (cid.startswith("UC") and len(cid) == 24) else uploads_pl
    try:
        pl_resp = yt.playlistItems().list(
            part="contentDetails", playlistId=target_pl, maxResults=min(50, per_channel_limit)
        ).execute()
        ledger.log_api(channel_key, "scout.playlistItems.list", 1)
        units += 1
    except Exception:
        pl_resp = {"items": []}

    if not (pl_resp.get("items") or []) and target_pl != uploads_pl:
        pl_resp = yt.playlistItems().list(
            part="contentDetails", playlistId=uploads_pl, maxResults=min(50, per_channel_limit)
        ).execute()
        ledger.log_api(channel_key, "scout.playlistItems.list", 1)
        units += 1

    vids = []
    seen = set()
    for it in pl_resp.get("items") or []:
        vid = (it.get("contentDetails") or {}).get("videoId")
        if vid and vid not in seen:
            seen.add(vid)
            vids.append(vid)
    if not vids:
        return [], units

    shorts: list[dict[str, Any]] = []
    for i in range(0, len(vids), 50):
        chunk = vids[i:i + 50]
        vresp = yt.videos().list(
            part="id,snippet,contentDetails,statistics",
            id=",".join(chunk),
            maxResults=50,
        ).execute()
        ledger.log_api(channel_key, "scout.videos.list", 1)
        units += 1
        for vit in vresp.get("items") or []:
            dur = parse_iso_duration((vit.get("contentDetails") or {}).get("duration"))
            if dur is None or dur < 1 or dur > max_duration_sec:
                continue
            snip = vit.get("snippet") or {}
            pub_dt = _parse_iso(snip.get("publishedAt"))
            if pub_dt is not None and (now - pub_dt).total_seconds() > lookback_days * 86400:
                continue
            stats = vit.get("statistics") or {}
            shorts.append({
                "video_id": vit["id"],
                "source_handle": clean_handle,
                "source_channel_id": cid,
                "source_channel_title": ctitle,
                "title": snip.get("title") or "",
                "description": snip.get("description") or "",
                "published_at": snip.get("publishedAt"),
                "duration_sec": dur,
                "views": int(stats.get("viewCount") or 0),
                "likes": int(stats.get("likeCount") or 0),
                "comments": int(stats.get("commentCount") or 0),
                "tags": list(snip.get("tags") or []),
            })
    return shorts, units


def run_scout(
    channel_key: str,
    ch: Channel,
    ledger: Ledger,
    *,
    handles: list[str] | None = None,
    max_channels: int = 10,
    limit: int = 15,
    format_only: bool = False,
    offline: bool = False,
    yt=None,
    now: datetime | None = None,
    config_path: Path = SCOUT_FILE,
) -> dict[str, Any]:
    """Run statistical outlier topic scouting (online read-only Data API v3 or offline cached ledger)."""
    if offline:
        cached = ledger.latest_scout_videos(channel_key, limit=200)
        if format_only:
            cached = [r for r in cached if float(r.get("format_fit") or 0) >= 0.45 and not r.get("already_covered")]
        return {
            "channel": channel_key,
            "mode": "offline_cache",
            "quota_units": 0,
            "candidates": cached[:limit],
        }

    cfg = load_scout_config(config_path)
    defs = cfg.get("defaults") or {}
    ch_cfg = (cfg.get("channels") or {}).get(channel_key) or {}
    pool = handles if handles else list(ch_cfg.get("handles") or [])
    pool = pool[:max_channels]
    if not pool:
        return {"channel": channel_key, "mode": "online", "quota_units": 0, "candidates": [], "errors": ["NO_HANDLES"]}

    max_dur = int(defs.get("max_duration_sec") or 180)
    lookback = int(defs.get("lookback_days") or 365)
    per_ch = int(defs.get("per_channel_limit") or 50)
    min_shorts = int(defs.get("min_channel_shorts") or 3)

    ref_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if yt is None:
        yt = build_service(load_credentials(Vault(ch.vault_path())))

    prev = ledger.previous_scout_snapshots(channel_key)
    known = ledger.known_topic_keys(channel_key)

    all_rows: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    channels_scanned = 0
    videos_scanned = 0
    quota_units = 0

    for h in pool:
        try:
            shorts, units = _fetch_channel_shorts(
                yt,
                h,
                channel_key=channel_key,
                ledger=ledger,
                max_duration_sec=max_dur,
                lookback_days=lookback,
                per_channel_limit=per_ch,
                now=ref_now,
            )
            quota_units += units
            channels_scanned += 1
            videos_scanned += len(shorts)
            scored = score_channel_shorts(
                shorts,
                now=ref_now,
                previous_snapshots=prev,
                known_topics=known,
                min_channel_shorts=min_shorts,
            )
            all_rows.extend(scored)
        except Exception as exc:
            errors.append({"handle": h, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})

    all_rows.sort(key=lambda r: (r["scout_score"], r["outlier_ratio"], r["views"]), reverse=True)
    run_id = f"scout-{channel_key}-{ref_now.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"
    if all_rows:
        ledger.record_scout_run(
            run_id=run_id,
            channel=channel_key,
            channels_scanned=channels_scanned,
            videos_scanned=videos_scanned,
            quota_units=quota_units,
            rows=all_rows,
            created_at=ref_now.isoformat(),
        )

    filtered = [
        r for r in all_rows
        if (not format_only or (r["format_fit"] >= 0.45 and not r["already_covered"]))
    ]
    return {
        "channel": channel_key,
        "run_id": run_id,
        "mode": "online",
        "channels_scanned": channels_scanned,
        "videos_scanned": videos_scanned,
        "quota_units": quota_units,
        "errors": errors,
        "candidates": filtered[:limit],
    }


DEFAULT_SCIENCE_RSS: tuple[str, ...] = (
    "https://www.nasa.gov/news-release/feed/",
    "https://www.jpl.nasa.gov/feeds/news/",
)
_QUESTION_RE = re.compile(r"\?|^\s*(?:why|how|what|when|where|wait|does|can|is)\b", re.I)
_CONFUSION_RE = re.compile(r"\b(?:wait|confused|don't get|makes no sense|how does|why doesn't)\b", re.I)
_DEBATE_RE = re.compile(r"\b(?:actually|wrong|myth|cap|fake|false|no way)\b", re.I)


def fetch_science_rss(
    feeds: tuple[str, ...] = DEFAULT_SCIENCE_RSS,
    *,
    known_topics: set[str] | None = None,
    timeout: int = 15,
    max_per_feed: int = 15,
) -> list[dict[str, Any]]:
    """Fetch official NASA/JPL RSS feeds and score entries with HyperFrames format-fit + topic dedup."""
    import urllib.request
    import xml.etree.ElementTree as ET

    known = known_topics or set()
    items: list[dict[str, Any]] = []
    for url in feeds:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "creator-tools-scout/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            root = ET.fromstring(raw)
        except Exception:
            continue
        entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        for el in entries[:max_per_feed]:
            title = (el.findtext("title") or el.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
            desc = (el.findtext("description") or el.findtext("{http://www.w3.org/2005/Atom}summary") or "").strip()
            link = (el.findtext("link") or "").strip()
            if not link:
                lk = el.find("{http://www.w3.org/2005/Atom}link")
                if lk is not None:
                    link = str(lk.attrib.get("href") or "").strip()
            pub = (el.findtext("pubDate") or el.findtext("{http://www.w3.org/2005/Atom}updated") or "").strip()
            if not title:
                continue
            clean_desc = re.sub(r"<[^>]+>", " ", desc)
            fit, archetype, nasa_seed = classify_format_fit(title, clean_desc)
            covered = is_topic_covered(title, known)
            items.append({
                "title": title,
                "url": link,
                "published_at": pub,
                "feed": url,
                "format_fit": fit,
                "archetype": archetype,
                "nasa_seed": nasa_seed,
                "already_covered": covered,
            })
    items.sort(key=lambda r: (not r["already_covered"], r["format_fit"]), reverse=True)
    return items


def fetch_video_questions(service: Any, video_id: str, *, max_results: int = 20) -> list[dict[str, Any]]:
    """Read-only YouTube commentThreads.list miner (1 quota unit) extracting viewer questions & debate triggers."""
    resp = (
        service.commentThreads()
        .list(part="snippet", videoId=video_id, order="relevance", maxResults=min(100, max(1, max_results)),
              textFormat="plainText")
        .execute()
    )
    out: list[dict[str, Any]] = []
    for item in resp.get("items") or []:
        top = ((item.get("snippet") or {}).get("topLevelComment") or {}).get("snippet") or {}
        text = str(top.get("textDisplay") or top.get("textOriginal") or "").strip()
        if not text:
            continue
        is_q = bool(_QUESTION_RE.search(text))
        is_c = bool(_CONFUSION_RE.search(text))
        is_d = bool(_DEBATE_RE.search(text))
        if not (is_q or is_c or is_d):
            continue
        bucket = "confusion" if is_c else ("debate" if is_d else "question")
        out.append({
            "video_id": video_id,
            "bucket": bucket,
            "likes": int(top.get("likeCount") or 0),
            "text": text[:300],
        })
    out.sort(key=lambda r: r["likes"], reverse=True)
    return out
