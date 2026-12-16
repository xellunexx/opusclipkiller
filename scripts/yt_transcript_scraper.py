"""YouTube Data API v3 + Caption Transcript Scraper for viral/algorithm/Shorts research.

Uses OAuth credentials from an existing `studio` channel vault (never prints secrets) to:
1. Search across one or more queries (`order="viewCount"` + optional `"relevance"` pass on core queries).
2. Hydrate full snippet/statistics/contentDetails metadata and filter to relevant English videos.
3. Extract captions ONLY (never downloads video/audio) via `youtube-transcript-api` with `yt-dlp` VTT fallback.
4. Save ranked transcripts (`.txt`, `.json`), `corpus.jsonl`, `index.json`, `index.csv`, and `skipped.json`.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_QUERIES: tuple[str, ...] = (
    "youtube algorithm explained",
    "how to go viral on youtube",
    "youtube shorts algorithm",
    "how to go viral on youtube shorts",
    "youtube retention hooks storytelling",
    "youtube growth strategy algorithm",
    "mrbeast youtube algorithm advice",
    "youtube algorithm update 2026",
    "youtube shorts retention strategy",
)
RELEVANCE_PASS_QUERIES: tuple[str, ...] = (
    "youtube algorithm explained",
    "youtube shorts algorithm",
    "how to go viral on youtube shorts",
    "youtube retention hooks storytelling",
)

EN_LANG_CODES = ("en", "en-US", "en-GB", "en-CA", "en-AU", "en-IN")
TOPIC_INCLUDE_RE = re.compile(
    r"(?:\balgorithm|\bhow\s+to\s+go\s+viral|\bwhy\b[^\n]{0,30}\bviral|\bgo\s+viral\b|"
    r"\bviral\s+(?:video|shorts?|hook|script|formula|strategy|framework|secret|blueprint|editing)\b|"
    r"\bshorts?\s+(?:algorithm|views?|strategy|growth|hook|retention|secret|formula|blueprint|moneti[sz]|tips|guide|mistakes|hack)\b|"
    r"\byoutube\s+(?:algorithm|growth|strategy|views?|retention|shorts?|channel|tips|guide|secrets?|mistakes|moneti[sz]|automation|faceless)\b|"
    r"\bretention\b|\bwatch\s*time\b|\bavd\b|\bctr\b|\bclick[- ]through\b|\bthumbnail\b|\bhooks?\b|"
    r"\bstorytelling\b|\bget\s+(?:more\s+)?views\b|\bgrow\s+(?:on\s+|a\s+|your\s+)?youtube\b|"
    r"\bsubscribers?\b|\bmrbeast\b|\bcreator\b)",
    re.I,
)
JUNK_EXCLUDE_RE = re.compile(
    r"(?:#comedy|#funny|#meme|#explore|#fyp|#cooking|#food|#recipe|#prank|#challenge|#bollywood|#cricket|"
    r"\b(?:official\s+music\s+video|official\s+video|lyric\s+video|lyrics|try\s+not\s+to\s+laugh|"
    r"fails\s+compilation|funny\s+moments|tiktok\s+compilation|reaction|prank|unboxing|"
    r"minecraft|roblox|fortnite|gta|cricket|quantum|grover|compression|ml\s+algorithms?|"
    r"linear\s+regression|llm|pole\s+vault|anime|tpusa|sheriff|"
    r"kaise|kare|karo|ka\s+secret|masala|recipe|mukbang|asmr|"
    r"telugu|tamil|hindi|urdu|marathi|punjabi|bengali|espa[ñn]ol|en\s+espa[ñn]ol|portugu[êe]s)\b)",
    re.I,
)
SPACE_QUERIES: tuple[str, ...] = (
    "black hole explained space",
    "universe scale size comparison",
    "cosmos space documentary",
    "nasa discovery space 2026",
    "neutron star supernova space",
    "milky way galaxy universe",
    "solar system planets facts",
    "james webb telescope discovery",
    "space shorts mind blowing",
)
SPACE_RELEVANCE_PASS_QUERIES: tuple[str, ...] = (
    "black hole explained space",
    "universe scale size comparison",
    "james webb telescope discovery",
    "cosmos space documentary",
)
SPACE_INCLUDE_RE = re.compile(
    r"\b(?:space|cosmos|cosmic|universe|black\s+holes?|galax(?:y|ies)|milky\s+way|andromeda|"
    r"nebula|supernovae?|neutron\s+stars?|pulsars?|quasars?|magnetars?|nasa|james\s+webb|jwst|"
    r"hubble|voyager|planets?|solar\s+system|sun|earth|mars|jupiter|saturn|moon|asteroids?|"
    r"comets?|exoplanets?|light[- ]years?|gravity|spacetime|wormholes?|big\s+bang|dark\s+matter|"
    r"dark\s+energy|stars?|astronomy|astrophysics|orbit|astronauts?|iss)\b",
    re.I,
)
SPACE_EXCLUDE_RE = re.compile(
    r"(?:#gaming|#comedy|#meme|"
    r"\b(?:official\s+music\s+video|official\s+video|lyric\s+video|lyrics|minecraft|roblox|"
    r"fortnite|gta|star\s+wars|star\s+trek|warhammer|trailer|astrology|horoscope|zodiac|"
    r"asmr|sleep|10\s+hours|ambient\s+music|relaxing\s+music|"
    r"kaise|kare|karo|hindi|urdu|tamil|telugu|marathi|punjabi|bengali|espa[ñn]ol|portugu[êe]s)\b)",
    re.I,
)
PRESETS: dict[str, dict[str, Any]] = {
    "viral": {
        "queries": DEFAULT_QUERIES,
        "relevance_queries": RELEVANCE_PASS_QUERIES,
        "include_re": TOPIC_INCLUDE_RE,
        "exclude_re": JUNK_EXCLUDE_RE,
        "default_out": ROOT / "studio_data" / "research" / "yt_viral_top50_90d",
    },
    "space": {
        "queries": SPACE_QUERIES,
        "relevance_queries": SPACE_RELEVANCE_PASS_QUERIES,
        "include_re": SPACE_INCLUDE_RE,
        "exclude_re": SPACE_EXCLUDE_RE,
        "default_out": ROOT / "studio_data" / "research" / "yt_space_top50_90d",
    },
}
VTT_TS_RE = re.compile(
    r"(?:(?P<h>\d+):)?(?P<m>\d{2}):(?P<s>\d{2}\.\d{3})\s*-->\s*(?:(?P<eh>\d+):)?(?P<em>\d{2}):(?P<es>\d{2}\.\d{3})"
)
TAG_RE = re.compile(r"<[^>]+>")
BLOCK_TEXT_RE = re.compile(
    r"(?:\b429\b|too\s+many\s+requests|ip\s*blocked|request\s*blocked|captcha|"
    r"sign\s+in\s+to\s+confirm|not\s+a\s+bot|unusual\s+traffic)",
    re.I,
)


class BotBlockError(RuntimeError):
    """Raised on IP/rate/anti-bot blocking so scraping halts cleanly instead of retrying aggressively."""


def _slug(text: str, max_len: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return (s[:max_len].strip("_") or "video")


def _parse_vtt_ts(h: str | None, m: str, s: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + float(s)


def parse_vtt(vtt_text: str) -> list[dict[str, Any]]:
    """Parse WebVTT cues into deduplicated `{start, duration, text}` segments."""
    segments: list[dict[str, Any]] = []
    lines = vtt_text.replace("\r\n", "\n").splitlines()
    i = 0
    seen_recent: list[str] = []
    while i < len(lines):
        m = VTT_TS_RE.search(lines[i])
        if not m:
            i += 1
            continue
        t0 = _parse_vtt_ts(m.group("h"), m.group("m"), m.group("s"))
        t1 = _parse_vtt_ts(m.group("eh"), m.group("em"), m.group("es"))
        i += 1
        cue_lines: list[str] = []
        while i < len(lines) and lines[i].strip():
            clean = html.unescape(TAG_RE.sub("", lines[i])).strip()
            clean = re.sub(r"\s+", " ", clean)
            if clean and not clean.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
                cue_lines.append(clean)
            i += 1
        if not cue_lines:
            continue
        # Rolling auto-captions often repeat the previous cue line above a new line.
        fresh_lines = [ln for ln in cue_lines if ln not in seen_recent[-4:]]
        text = " ".join(fresh_lines or cue_lines).strip()
        if not text:
            continue
        if segments and text == segments[-1]["text"]:
            continue
        seen_recent.extend(cue_lines)
        seen_recent = seen_recent[-8:]
        segments.append({"start": round(t0, 3), "duration": round(max(0.05, t1 - t0), 3), "text": text})
    return segments


def is_english_text(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return False
    latin = sum(1 for ch in letters if ord(ch) < 0x0250)
    return (latin / len(letters)) >= 0.85


def is_relevant_video(
    item: dict[str, Any],
    *,
    min_duration: int = 45,
    require_topic: bool = True,
    preset: str = "viral",
) -> tuple[bool, str]:
    """Check duration, English language metadata, title script, and preset topic relevance."""
    from studio.telemetry import parse_iso_duration

    cfg = PRESETS[preset]
    sn = item.get("snippet") or {}
    cd = item.get("contentDetails") or {}
    title = str(sn.get("title") or "").strip()
    dur = parse_iso_duration(cd.get("duration")) or 0
    if dur < min_duration:
        return False, f"duration<{min_duration}s ({dur}s)"
    lang = str(sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "").strip().lower()
    if lang and not lang.startswith("en"):
        return False, f"non_english_lang:{lang}"
    if not is_english_text(title):
        return False, "non_latin_title"
    if require_topic:
        if cfg["exclude_re"].search(title):
            return False, "excluded_title_pattern"
        if not cfg["include_re"].search(title):
            return False, "off_topic"
    return True, "ok"


def _normalize_segments(raw_items: Any) -> list[dict[str, Any]]:
    if hasattr(raw_items, "to_raw_data"):
        raw_items = raw_items.to_raw_data()
    out: list[dict[str, Any]] = []
    for seg in raw_items or []:
        if isinstance(seg, dict):
            text = seg.get("text", "")
            start = seg.get("start", 0.0)
            dur = seg.get("duration", 0.0)
        else:
            text = getattr(seg, "text", "")
            start = getattr(seg, "start", 0.0)
            dur = getattr(seg, "duration", 0.0)
        clean = re.sub(r"\s+", " ", html.unescape(str(text).replace("\n", " "))).strip()
        if clean:
            out.append({"start": round(float(start), 3), "duration": round(float(dur), 3), "text": clean})
    return out


def segments_to_text(segments: list[dict[str, Any]], *, sentences_per_para: int = 5) -> str:
    tokens_joined = " ".join(seg["text"] for seg in segments if seg.get("text"))
    tokens_joined = re.sub(r"\s+", " ", tokens_joined).strip()
    if not tokens_joined:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", tokens_joined)
    if len(sentences) <= 1:
        return tokens_joined
    paras = [
        " ".join(sentences[i:i + sentences_per_para])
        for i in range(0, len(sentences), sentences_per_para)
    ]
    return "\n\n".join(paras)


def _fetch_via_yt_transcript_api(video_id: str) -> tuple[list[dict[str, Any]], str]:
    import youtube_transcript_api as yta
    from youtube_transcript_api import YouTubeTranscriptApi

    block_cls = tuple(
        c for c in (getattr(yta, "IpBlocked", None), getattr(yta, "RequestBlocked", None)) if c is not None
    )
    try:
        if hasattr(YouTubeTranscriptApi, "list_transcripts"):
            tlist = YouTubeTranscriptApi.list_transcripts(video_id)
        else:
            tlist = YouTubeTranscriptApi().list(video_id)

        tr = None
        source = "yta_en"
        for getter, tag in (
            ("find_manually_created_transcript", "manual_en"),
            ("find_generated_transcript", "auto_en"),
            ("find_transcript", "en"),
        ):
            fn = getattr(tlist, getter, None)
            if fn is None:
                continue
            try:
                tr = fn(list(EN_LANG_CODES))
                source = tag
                break
            except Exception:
                continue
        if tr is None:
            for cand in tlist:
                if str(getattr(cand, "language_code", "")).lower().startswith("en"):
                    tr = cand
                    source = "auto_en" if getattr(cand, "is_generated", False) else "manual_en"
                    break
            if tr is None:
                for cand in tlist:
                    if getattr(cand, "is_translatable", False):
                        tr = cand.translate("en")
                        source = f"translated_{getattr(cand, 'language_code', 'unk')}_to_en"
                        break
        if tr is None:
            return [], "no_transcript"
        segs = _normalize_segments(tr.fetch())
        return segs, source
    except Exception as exc:
        if (block_cls and isinstance(exc, block_cls)) or BLOCK_TEXT_RE.search(str(exc)):
            raise BotBlockError(f"{type(exc).__name__}: {exc}") from exc
        raise


def _fetch_via_yt_dlp(video_id: str) -> tuple[list[dict[str, Any]], str]:
    url = f"https://www.youtube.com/watch?v={video_id}"
    with tempfile.TemporaryDirectory(prefix="yt_subs_") as td:
        cmd = [
            sys.executable, "-m", "yt_dlp",
            "--skip-download", "--no-playlist", "--no-warnings",
            "--write-subs", "--write-auto-subs",
            "--sub-langs", "en.*,en", "--sub-format", "vtt",
            "-o", str(Path(td) / "%(id)s.%(ext)s"),
            url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90)
        combined = f"{proc.stdout}\n{proc.stderr}"
        if BLOCK_TEXT_RE.search(combined):
            raise BotBlockError(f"yt-dlp blocked on {video_id}: {combined[:300].strip()}")
        vtts = sorted(Path(td).glob("*.vtt"))
        if not vtts:
            return [], f"yt_dlp_no_vtt(rc={proc.returncode})"
        # Prefer shortest/explicit manual `.en.vtt` over auto variants if multiple match
        vtts.sort(key=lambda p: (".en." not in p.name, len(p.name)))
        segs = parse_vtt(vtts[0].read_text(encoding="utf-8", errors="replace"))
        return segs, "yt_dlp_vtt"


def fetch_transcript(video_id: str, *, ytdlp_fallback: bool = False) -> tuple[list[dict[str, Any]], str]:
    """Fetch English captions only via youtube-transcript-api (opt-in yt-dlp VTT fallback)."""
    last_reason = "no_transcript"
    try:
        segs, src = _fetch_via_yt_transcript_api(video_id)
        if segs:
            return segs, src
        last_reason = src
    except BotBlockError:
        raise
    except Exception as exc:
        last_reason = f"yta_{type(exc).__name__}"

    if not ytdlp_fallback:
        return [], last_reason

    segs, src = _fetch_via_yt_dlp(video_id)
    if segs:
        return segs, src
    return [], f"{last_reason};{src}"


def discover_candidates(
    yt: Any,
    queries: list[str],
    *,
    per_query: int = 50,
    relevance_queries: tuple[str, ...] = RELEVANCE_PASS_QUERIES,
    published_after: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Search YouTube Data API v3 and hydrate video stats/duration/language."""
    found: dict[str, set[str]] = {}
    search_calls: list[tuple[str, str]] = [(q, "viewCount") for q in queries]
    for rq in relevance_queries:
        if rq in queries:
            search_calls.append((rq, "relevance"))

    for q, order in search_calls:
        search_kwargs: dict[str, Any] = {
            "part": "snippet",
            "q": q,
            "type": "video",
            "order": order,
            "relevanceLanguage": "en",
            "maxResults": min(50, max(1, per_query)),
        }
        if published_after:
            search_kwargs["publishedAfter"] = published_after
        resp = yt.search().list(**search_kwargs).execute()
        for it in resp.get("items") or []:
            vid = (it.get("id") or {}).get("videoId")
            if vid:
                found.setdefault(vid, set()).add(f"{q} [{order}]")

    by_id: dict[str, dict[str, Any]] = {}
    ids = list(found.keys())
    for idx in range(0, len(ids), 50):
        chunk = ids[idx:idx + 50]
        vresp = yt.videos().list(
            part="snippet,statistics,contentDetails",
            id=",".join(chunk),
            maxResults=50,
        ).execute()
        for it in vresp.get("items") or []:
            vid = it.get("id")
            if not vid:
                continue
            by_id[vid] = {**it, "_matched_queries": sorted(found.get(vid, set()))}
    return by_id


def _load_cached_transcript(out_dir: Path, video_id: str) -> tuple[list[dict[str, Any]], str] | None:
    tdir = out_dir / "transcripts"
    if not tdir.is_dir():
        return None
    for jf in sorted(tdir.glob(f"*_{video_id}_*.json")):
        try:
            doc = json.loads(jf.read_text(encoding="utf-8"))
            segs = doc.get("segments") or []
            if segs:
                return segs, str(doc.get("transcript_source") or "cached")
        except Exception:
            continue
    return None


def build_youtube_service(channel_name: str):
    from studio.config import channel as load_channel
    from studio.vault import Vault
    from studio.youtube import build_service, load_credentials

    ch = load_channel(channel_name)
    vault = Vault(os.path.expandvars(ch.vault_dir))
    creds = load_credentials(vault)
    return build_service(creds)


def _parse_iso_dt(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _load_existing_corpus(out_dir: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    existing_items: list[dict[str, Any]] = []
    idx_path = out_dir / "index.json"
    if idx_path.is_file():
        try:
            existing_items = list(json.loads(idx_path.read_text(encoding="utf-8")).get("items") or [])
        except Exception:
            existing_items = []
    texts: dict[str, str] = {}
    corpus_path = out_dir / "corpus.jsonl"
    if corpus_path.is_file():
        for line in corpus_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
                if obj.get("video_id") and obj.get("transcript"):
                    texts[obj["video_id"]] = str(obj["transcript"])
            except Exception:
                continue
    for it in existing_items:
        vid = it.get("video_id")
        if vid and vid not in texts and it.get("transcript_txt"):
            tp = out_dir / str(it["transcript_txt"])
            if tp.is_file():
                raw_txt = tp.read_text(encoding="utf-8")
                texts[vid] = raw_txt.split("\n\n", 1)[1].strip() if "\n\n" in raw_txt else raw_txt.strip()
    return existing_items, texts


def run_scrape(
    *,
    yt: Any,
    queries: list[str],
    out_dir: Path,
    top: int = 50,
    days: int | None = 90,
    min_duration: int = 45,
    delay: float = 0.7,
    fill_missing: bool = True,
    resume: bool = True,
    require_topic: bool = True,
    preset: str = "viral",
    discover_only: bool = False,
    from_candidates: Path | None = None,
    append: bool = False,
    fetcher=fetch_transcript,
    log=print,
) -> dict[str, Any]:
    from studio.telemetry import parse_iso_duration

    cfg = PRESETS[preset]
    out_dir.mkdir(parents=True, exist_ok=True)
    tdir = out_dir / "transcripts"
    tdir.mkdir(parents=True, exist_ok=True)

    cutoff_dt = (datetime.now(timezone.utc) - timedelta(days=days)) if (days and days > 0) else None
    published_after = cutoff_dt.strftime("%Y-%m-%dT%H:%M:%SZ") if cutoff_dt else None
    skipped: list[dict[str, Any]] = []

    if from_candidates is not None:
        raw_cands = json.loads(Path(from_candidates).read_text(encoding="utf-8"))
        eligible = list(raw_cands) if isinstance(raw_cands, list) else list(raw_cands.get("items") or [])
        discovered_count = len(eligible)
        log(f"Loaded {len(eligible)} pre-discovered candidates from {Path(from_candidates).name}")
    else:
        raw_by_id = discover_candidates(
            yt, queries, relevance_queries=cfg["relevance_queries"], published_after=published_after
        )
        discovered_count = len(raw_by_id)
        eligible = []
        for vid, item in raw_by_id.items():
            sn = item.get("snippet") or {}
            st = item.get("statistics") or {}
            cd = item.get("contentDetails") or {}
            views = int(st.get("viewCount") or 0)
            pub_raw = str(sn.get("publishedAt") or "").strip()
            if cutoff_dt is not None:
                pub_dt = _parse_iso_dt(pub_raw)
                if pub_dt is None or pub_dt < cutoff_dt:
                    skipped.append({"video_id": vid, "title": sn.get("title"), "view_count": views,
                                    "published_at": pub_raw, "reason": "older_than_window"})
                    continue
            ok, reason = is_relevant_video(item, min_duration=min_duration, require_topic=require_topic, preset=preset)
            if not ok:
                skipped.append({"video_id": vid, "title": sn.get("title"), "view_count": views, "reason": reason})
                continue
            eligible.append({
                "video_id": vid,
                "title": str(sn.get("title") or "").strip(),
                "channel": str(sn.get("channelTitle") or "").strip(),
                "channel_id": str(sn.get("channelId") or "").strip(),
                "published_at": pub_raw,
                "duration_sec": parse_iso_duration(cd.get("duration")) or 0,
                "view_count": views,
                "like_count": int(st.get("likeCount") or 0),
                "comment_count": int(st.get("commentCount") or 0),
                "url": f"https://www.youtube.com/watch?v={vid}",
                "matched_queries": item.get("_matched_queries") or [],
            })
        eligible.sort(key=lambda r: (r["view_count"], r["like_count"]), reverse=True)
        (out_dir / "candidates.json").write_text(json.dumps(eligible, indent=2, ensure_ascii=False), encoding="utf-8")
        log(f"Discovered {discovered_count} unique videos -> {len(eligible)} eligible English ({preset}) candidates")

    if discover_only:
        ranked = [{**c, "rank": idx + 1} for idx, c in enumerate(eligible[:top])]
        summary = {
            "preset": preset,
            "discover_only": True,
            "queries": queries,
            "days": days,
            "published_after": published_after,
            "discovered_unique": discovered_count,
            "eligible_candidates": len(eligible),
            "collected": 0,
            "ranked_candidates": len(ranked),
            "skipped": len(skipped),
            "total_words": 0,
            "blocked": None,
            "items": ranked,
        }
        (out_dir / "index.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "skipped.json").write_text(json.dumps(skipped, indent=2, ensure_ascii=False), encoding="utf-8")
        with (out_dir / "index.csv").open("w", encoding="utf-8-sig", newline="") as fh:
            cols = [
                "rank", "video_id", "title", "channel", "view_count", "like_count", "comment_count",
                "duration_sec", "published_at", "url",
            ]
            writer = csv.DictWriter(fh, fieldnames=cols)
            writer.writeheader()
            for it in ranked:
                writer.writerow({c: it.get(c) for c in cols})
        return summary

    existing_items: list[dict[str, Any]] = []
    existing_texts: dict[str, str] = {}
    if append:
        existing_items, existing_texts = _load_existing_corpus(out_dir)
        skip_path = out_dir / "skipped.json"
        if skip_path.is_file():
            try:
                skipped = list(json.loads(skip_path.read_text(encoding="utf-8"))) + skipped
            except Exception:
                pass
    existing_ids = {it["video_id"] for it in existing_items if it.get("video_id")}
    base_rank = max((int(it.get("rank") or 0) for it in existing_items), default=len(existing_items))

    records: list[dict[str, Any]] = []
    blocked_error: str | None = None
    pool = [c for c in (eligible if fill_missing else eligible[:top]) if c.get("video_id") not in existing_ids]

    for cand in pool:
        if len(records) >= top:
            break
        vid = cand["video_id"]
        segs: list[dict[str, Any]] = []
        src = ""
        cached = _load_cached_transcript(out_dir, vid) if resume else None
        if cached is not None:
            segs, src = cached
        else:
            try:
                segs, src = fetcher(vid)
            except BotBlockError as exc:
                blocked_error = str(exc)
                log(f"HALT: anti-bot/rate-limit block at {vid}: {blocked_error}")
                break
            except Exception as exc:
                skipped.append({**cand, "reason": f"fetch_error:{type(exc).__name__}"})
                continue
            if delay > 0:
                time.sleep(delay * random.uniform(0.75, 1.25))

        if not segs:
            skipped.append({**cand, "reason": f"no_transcript:{src}"})
            continue

        rank = base_rank + len(records) + 1
        slug = _slug(cand["title"])
        txt_rel = f"transcripts/{rank:02d}_{vid}_{slug}.txt"
        json_rel = f"transcripts/{rank:02d}_{vid}_{slug}.json"
        # Clean stale rank files for same video_id if re-ranked during backfill
        for old_f in list(tdir.glob(f"*_{vid}_*.txt")) + list(tdir.glob(f"*_{vid}_*.json")):
            if old_f.name not in (Path(txt_rel).name, Path(json_rel).name):
                old_f.unlink(missing_ok=True)

        full_text = segments_to_text(segs)
        words = len(full_text.split())
        header = (
            f"# Rank: {rank}\n"
            f"# Title: {cand['title']}\n"
            f"# Channel: {cand['channel']}\n"
            f"# Views: {cand['view_count']:,} | Likes: {cand['like_count']:,} | Comments: {cand['comment_count']:,}\n"
            f"# Duration: {cand['duration_sec']}s | Published: {cand['published_at']}\n"
            f"# Source: {src} | Words: {words}\n"
            f"# URL: {cand['url']}\n\n"
        )
        (out_dir / txt_rel).write_text(header + full_text + "\n", encoding="utf-8")
        (out_dir / json_rel).write_text(
            json.dumps({**cand, "rank": rank, "transcript_source": src, "word_count": words, "segments": segs},
                       indent=1, ensure_ascii=False),
            encoding="utf-8",
        )
        records.append({
            **cand,
            "rank": rank,
            "transcript_source": src,
            "word_count": words,
            "transcript_txt": txt_rel,
            "transcript_json": json_rel,
            "_transcript_text": full_text,
        })
        log(f"  [{len(records):02d}/{top} | #{rank:02d}] {cand['view_count']:>11,} views | {words:>5} words | {src:10s} | {cand['title'][:68]}")

    new_index_items = [{k: v for k, v in rec.items() if k != "_transcript_text"} for rec in records]
    all_items = [*existing_items, *new_index_items]
    all_corpus = [
        *[{**it, "_transcript_text": existing_texts.get(it["video_id"], "")} for it in existing_items],
        *records,
    ]
    summary = {
        "preset": preset,
        "discover_only": False,
        "queries": queries,
        "days": days,
        "published_after": published_after,
        "discovered_unique": discovered_count,
        "eligible_candidates": len(eligible),
        "collected": len(all_items),
        "newly_collected": len(records),
        "skipped": len(skipped),
        "total_words": sum(int(r.get("word_count") or 0) for r in all_items),
        "blocked": blocked_error,
        "items": all_items,
    }
    (out_dir / "index.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "skipped.json").write_text(json.dumps(skipped, indent=2, ensure_ascii=False), encoding="utf-8")

    with (out_dir / "corpus.jsonl").open("w", encoding="utf-8") as fh:
        for rec in all_corpus:
            fh.write(json.dumps({
                "rank": rec["rank"],
                "video_id": rec["video_id"],
                "title": rec["title"],
                "channel": rec["channel"],
                "view_count": rec["view_count"],
                "like_count": rec.get("like_count", 0),
                "comment_count": rec.get("comment_count", 0),
                "duration_sec": rec["duration_sec"],
                "published_at": rec["published_at"],
                "url": rec["url"],
                "transcript_source": rec.get("transcript_source"),
                "word_count": rec.get("word_count", 0),
                "transcript": rec["_transcript_text"],
            }, ensure_ascii=False) + "\n")

    with (out_dir / "index.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        cols = [
            "rank", "video_id", "title", "channel", "view_count", "like_count", "comment_count",
            "duration_sec", "published_at", "word_count", "transcript_source", "url", "transcript_txt",
        ]
        writer = csv.DictWriter(fh, fieldnames=cols)
        writer.writeheader()
        for it in all_items:
            writer.writerow({c: it.get(c) for c in cols})

    return summary


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Scrape transcripts of the most-watched YouTube videos on a topic.")
    p.add_argument("--channel", default="mode_b", help="Channel vault in channels.yaml used for YouTube Data API v3")
    p.add_argument("--preset", choices=tuple(PRESETS.keys()), default="viral", help="Topic query & filter preset")
    p.add_argument("--query", action="append", help="Custom search query (repeatable). Overrides preset defaults if passed.")
    p.add_argument("--top", type=int, default=50, help="Target number of top videos with transcripts (default 50)")
    p.add_argument("--days", type=int, default=90, help="Lookback window in days (default 90 = 3 months; 0 for all-time)")
    p.add_argument("--min-duration", type=int, default=45, help="Minimum duration in seconds (default 45)")
    p.add_argument("--delay", type=float, default=0.7, help="Base polite delay between caption fetches in seconds")
    p.add_argument("--out", default=None, help="Output directory (defaults per --preset)")
    p.add_argument("--discover-only", action="store_true", help="Run Data API v3 discovery/ranking only; skip transcript fetches")
    p.add_argument("--from-candidates", default=None, help="Fetch transcripts from an existing candidates JSON list (skips Data API)")
    p.add_argument("--append", action="store_true", help="Append new transcripts after existing index.json ranks without touching prior items")
    p.add_argument("--no-fill-missing", action="store_true", help="Do not backfill beyond top N ranked candidates")
    p.add_argument("--no-resume", action="store_true", help="Ignore cached transcripts in output directory")
    p.add_argument("--no-topic-filter", action="store_true", help="Disable preset keyword filter (use for custom queries)")
    p.add_argument("--ytdlp-fallback", action="store_true", help="Enable anonymous yt-dlp VTT fallback when transcript API misses")
    args = p.parse_args(argv)

    cfg = PRESETS[args.preset]
    queries = args.query if args.query else list(cfg["queries"])
    out_dir = Path(args.out) if args.out else Path(cfg["default_out"])
    yt = None if args.from_candidates else build_youtube_service(args.channel)
    fetcher = (lambda vid: fetch_transcript(vid, ytdlp_fallback=True)) if args.ytdlp_fallback else fetch_transcript
    res = run_scrape(
        yt=yt,
        queries=queries,
        out_dir=out_dir,
        top=args.top,
        days=args.days,
        min_duration=args.min_duration,
        delay=args.delay,
        fill_missing=not args.no_fill_missing,
        resume=not args.no_resume,
        require_topic=not args.no_topic_filter,
        preset=args.preset,
        discover_only=args.discover_only,
        from_candidates=Path(args.from_candidates) if args.from_candidates else None,
        append=args.append,
        fetcher=fetcher,
    )
    print(json.dumps({k: v for k, v in res.items() if k != "items"}, indent=2, ensure_ascii=False))
    return 2 if res.get("blocked") else 0


if __name__ == "__main__":
    raise SystemExit(main())
