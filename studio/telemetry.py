"""Read-only YouTube Data v3 + Analytics v2 telemetry & retention-to-word/shot ingestion.

Never calls insert/update/delete on YouTube. Never logs or serializes OAuth tokens or secrets.
"""

from __future__ import annotations

import json
import math
import re
import statistics
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from .config import Channel
from .ledger import Ledger, utc_now
from .youtube import ChannelAPI, build_analytics_service, list_all_uploads

ISO_DUR_RE = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")
_SECRET_PATTERNS = (
    re.compile(r"ya29\.[A-Za-z0-9._-]+"),
    re.compile(r"1//[A-Za-z0-9._-]+"),
    re.compile(r"GOCSPX-[A-Za-z0-9._-]+"),
    re.compile(r"(?i)(refresh_token|client_secret|access_token)\s*[:=]\s*\S+"),
)


def redact_secrets(text: str) -> str:
    out = text
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    return out


def parse_iso_duration(s: str | None) -> int | None:
    if not s:
        return None
    m = ISO_DUR_RE.match(s)
    if not m:
        return None
    h, mi, se = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + se


def _curve_segments(curve: list[dict[str, Any]]) -> list[dict[str, float]]:
    if not curve:
        return []
    if "from_ratio" in curve[0] and "to_ratio" in curve[0]:
        return [
            {
                "from_ratio": float(d["from_ratio"]),
                "to_ratio": float(d["to_ratio"]),
                "delta": round(float(d["delta"]), 4),
            }
            for d in curve
        ]
    return [
        {
            "from_ratio": float(a["elapsedVideoTimeRatio"]),
            "to_ratio": float(b["elapsedVideoTimeRatio"]),
            "delta": round(float(b["audienceWatchRatio"]) - float(a["audienceWatchRatio"]), 4),
        }
        for a, b in zip(curve, curve[1:])
    ]


def _map_segments_to_media(
    render_dir: Path | None,
    duration_sec: float | None,
    segments: list[dict[str, float]],
    *,
    text_key: str,
    interpretation_note: str | None = None,
) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    shots: list[dict[str, Any]] = []
    if render_dir is not None:
        rdir = Path(render_dir)
        wpath = rdir / "vo.words.json"
        spath = rdir / "shots.json"
        bpath = rdir / "vo.beats.json"
        epath = rdir / "expanded.json"
        if wpath.is_file():
            try:
                words = json.loads(wpath.read_text(encoding="utf-8"))
            except Exception:
                words = []
        if not words and bpath.is_file() and epath.is_file():
            try:
                bdoc = json.loads(bpath.read_text(encoding="utf-8"))
                edoc = json.loads(epath.read_text(encoding="utf-8"))
                surfs = edoc.get("surfaces") or {}
                for i, span in enumerate(bdoc.get("beats") or [], 1):
                    txt = str(surfs.get(f"beat[{i}].text") or "").strip()
                    if txt and isinstance(span, list) and len(span) >= 2:
                        words.append({"word": txt, "start": float(span[0]), "end": float(span[1])})
            except Exception:
                words = []
        if spath.is_file():
            try:
                shots = json.loads(spath.read_text(encoding="utf-8"))
            except Exception:
                shots = []

    mapped: list[dict[str, Any]] = []
    for d in segments:
        t0 = round(d["from_ratio"] * float(duration_sec or 0), 2)
        t1 = round(d["to_ratio"] * float(duration_sec or 0), 2)
        w_hit = [
            str(w["word"])
            for w in words
            if float(w.get("end", -1)) >= t0 - 0.3 and float(w.get("start", 1e9)) <= t1 + 0.3
        ]
        s_hit = [
            s
            for s in shots
            if float(s.get("end", -1)) >= t0 and float(s.get("start", 1e9)) <= t1
        ]
        first_shot = s_hit[0] if s_hit else None
        shot_idx = first_shot.get("shot") if first_shot is not None else None
        asset_key = (
            (first_shot.get("asset") or first_shot.get("asset_key"))
            if first_shot is not None
            else None
        )
        row: dict[str, Any] = {
            "from_ratio": d["from_ratio"],
            "to_ratio": d["to_ratio"],
            "t_start_sec": t0,
            "t_end_sec": t1,
            "delta": d["delta"],
            text_key: " ".join(w_hit),
            "shot_index": int(shot_idx) if shot_idx is not None else None,
            "asset_key": asset_key,
            "shots_at_drop": [
                {
                    "shot": s.get("shot"),
                    "asset": s.get("asset") or s.get("asset_key"),
                    "fit": s.get("fit"),
                    "describe": s.get("describe"),
                    "line": s.get("line"),
                }
                for s in s_hit
            ],
        }
        if interpretation_note:
            row["interpretation_note"] = interpretation_note
        mapped.append(row)
    return mapped


def map_retention_drops(
    render_dir: Path | None,
    duration_sec: float | None,
    curve: list[dict[str, Any]],
    *,
    top_n: int = 5,
) -> list[dict[str, Any]]:
    """Map steepest retention drops in a 100-point curve to exact vo.words.json words & shots.json shots."""
    if not duration_sec or duration_sec <= 0 or not curve:
        return []
    raw_drops = _curve_segments(curve)
    if not raw_drops:
        return []
    raw_drops.sort(key=lambda x: x["delta"])
    return _map_segments_to_media(render_dir, duration_sec, raw_drops[:top_n], text_key="words_at_drop")


def extract_retention_spikes(
    render_dir: Path | None,
    duration_sec: float | None,
    curve: list[dict[str, Any]],
    *,
    top_n: int = 3,
    min_jump: float = 0.03,
) -> list[dict[str, Any]]:
    """Detect upward retention jumps and map to words/shots (rewatch/share OR viewer confusion)."""
    if not duration_sec or duration_sec <= 0 or not curve:
        return []
    jumps = [seg for seg in _curve_segments(curve) if seg["delta"] >= min_jump]
    if not jumps:
        return []
    jumps.sort(key=lambda x: x["delta"], reverse=True)
    return _map_segments_to_media(
        render_dir,
        duration_sec,
        jumps[:top_n],
        text_key="words_at_spike",
        interpretation_note="Inspect: rewatch/share OR viewer confusion/unclear pacing",
    )


def diagnose_video_behavior(
    metrics: dict[str, Any],
    drops: list[dict[str, Any]] | None = None,
    spikes: list[dict[str, Any]] | None = None,
    *,
    channel_baseline: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Classify Short performance across the 4-decision viewer chain without chasing false rules."""
    views_data = int(metrics.get("views_data") or 0)
    views_an = metrics.get("views_analytics")
    views_eff = int(views_an) if views_an is not None else views_data
    engaged = metrics.get("engaged_views")
    stayed = metrics.get("stayed_rate_pct")
    avp = metrics.get("avp_pct")
    feed_views = metrics.get("shorts_feed_views")
    likes = int(metrics.get("likes") or 0)
    comments = int(metrics.get("comments") or 0)
    shares = int(metrics.get("shares") or 0)
    subs = int(metrics.get("subs_gained") or 0)

    engaged_ratio = (
        round(int(engaged) / int(views_an), 4)
        if (engaged is not None and views_an and int(views_an) > 0)
        else None
    )
    action_rate = round((likes + comments + shares + subs) / max(views_eff, 1), 4) if views_eff > 0 else 0.0
    drops_list = list(drops or [])
    second_dec_drops = [
        d for d in drops_list
        if 0.08 <= float(d.get("from_ratio") or 0.0) <= 0.22 and float(d.get("delta") or 0.0) <= -0.05
    ]
    steepest = min(drops_list, key=lambda d: float(d.get("delta") or 0.0), default=None)

    signals = {
        "views_effective": views_eff,
        "engaged_views": engaged,
        "engaged_to_view_ratio": engaged_ratio,
        "stayed_rate_pct": stayed,
        "avp_pct": avp,
        "shorts_feed_views": feed_views,
        "action_rate": action_rate,
        "second_decision_drops": len(second_dec_drops),
        "retention_spikes": len(spikes or []),
        **({"baseline": channel_baseline} if channel_baseline else {}),
    }

    if views_eff < 30 and views_an is None:
        return {
            "code": "INSUFFICIENT_DATA",
            "severity": "info",
            "signals": signals,
            "prescription": "Wait 24-48h for YouTube feed test and Analytics retention processing before changing creative.",
            "do_not": "Do not rewrite hooks or draw conclusions from under 30 views.",
        }

    exposure = int(feed_views) if feed_views is not None else views_eff
    if exposure < 200 and stayed is not None and float(stayed) >= 55.0 and avp is not None and float(avp) >= 60.0:
        return {
            "code": "LOW_EXPOSURE_DO_NOT_REWRITE_HOOK",
            "severity": "info",
            "signals": signals,
            "prescription": "Creative held viewers who saw it; improve topic demand/broad curiosity via `studio scout`.",
            "do_not": "Do not rewrite the 0-1s hook purely because total views are low.",
        }

    if views_eff < 100:
        return {
            "code": "INSUFFICIENT_DATA",
            "severity": "info",
            "signals": signals,
            "prescription": "Sample under 100 views has wide confidence bounds; gather more impressions before rewriting creative.",
            "do_not": "Do not trigger noisy creative rewrites from sub-100 view samples.",
        }

    sig_drop = max(0.06, 2.0 * math.sqrt(0.25 / max(views_eff, 1)))

    if stayed is not None and float(stayed) < 50.0 and views_eff >= 100:
        return {
            "code": "WEAK_0_1S_STOP",
            "severity": "action",
            "signals": signals,
            "prescription": "Strengthen Frame 0 subject visibility and 0-1s audiovisual agreement between title, hook_text, and line 1.",
            "do_not": "Do not fix an opening swipe problem by tweaking Beat 5 or the loop.",
        }

    if second_dec_drops and any(float(d.get("delta") or 0.0) <= -sig_drop for d in second_dec_drops):
        worst = min(second_dec_drops, key=lambda d: float(d.get("delta") or 0.0))
        words_snip = str(worst.get("words_at_drop") or "").strip() or "Beat 2 transition"
        return {
            "code": "SECOND_DECISION_DROP_10_20_PCT",
            "severity": "action",
            "signals": signals,
            "prescription": f"Kill transition/cliché in 10-20% window ({worst.get('t_start_sec')}s-{worst.get('t_end_sec')}s, words={words_snip!r}); escalate Beat 2 immediately with visual/numeric proof.",
            "do_not": "Do not blame the topic or ending when viewers exit right after Beat 1.",
        }

    if engaged_ratio is not None and engaged_ratio < 0.45 and int(views_an or 0) >= 100:
        return {
            "code": "LOW_ENGAGED_TO_VIEW_RATIO",
            "severity": "action",
            "signals": signals,
            "prescription": "Raw play-starts/replays mask shallow watch commitment; tighten 0-4s promise-to-proof pacing.",
            "do_not": "Do not cite raw post-Mar-2025 views as retention proof.",
        }

    if avp is not None and float(avp) >= 75.0 and views_eff >= 200 and action_rate < 0.01:
        return {
            "code": "SATISFACTION_GAP_HIGH_APV_LOW_ACTION",
            "severity": "warn",
            "signals": signals,
            "prescription": "Viewers finish easily but rarely react/subscribe; sharpen Beat 5 perspective shock or add a genuinely memorable consequence.",
            "do_not": "Do not cut off the payoff for an artificial >100% loop or beg for likes.",
        }

    if (
        (steepest is not None and float(steepest.get("from_ratio") or 0.0) > 0.25 and float(steepest.get("delta") or 0.0) <= -sig_drop)
        or (avp is not None and float(avp) < 55.0)
    ):
        at_txt = (
            f" around {steepest.get('t_start_sec')}s ({steepest.get('words_at_drop')!r})"
            if steepest is not None
            else ""
        )
        return {
            "code": "MID_PACING_DRIFT",
            "severity": "warn",
            "signals": signals,
            "prescription": f"Add fresh visual/numerical progression in the middle{at_txt}; eliminate repetitive filler beats.",
            "do_not": "Do not mistake speed alone for information density.",
        }

    if stayed is None and avp is None:  # every check above needs these: missing evidence is not a pass
        return {
            "code": "INSUFFICIENT_DATA",
            "severity": "info",
            "signals": signals,
            "prescription": "No retention numbers yet (YouTube Analytics processes them 24-48h after upload); nothing to judge.",
            "do_not": "Do not read a video without stayed/viewed numbers as healthy.",
        }

    note = " Inspect retention spikes for rewatch vs viewer confusion." if spikes else ""
    return {
        "code": "HEALTHY_BASELINE",
        "severity": "info",
        "signals": signals,
        "prescription": f"Metrics balanced across exposure, stop, and payoff; test 1 variable on next upload.{note}",
        "do_not": "Do not change multiple creative dimensions simultaneously.",
    }


def diagnose_channel(channel_name: str, ledger: Ledger, *, limit: int = 10) -> dict[str, Any]:
    """Zero-quota behavioral diagnosis from latest ledger snapshots and stored retention drops."""
    snaps = [dict(r) for r in ledger.latest_telemetry_snapshots(channel_name)]
    stayed_vals = [float(r["stayed_rate_pct"]) for r in snaps if r.get("stayed_rate_pct") is not None]
    avp_vals = [float(r["avp_pct"]) for r in snaps if r.get("avp_pct") is not None]
    baseline = {
        "videos_tracked": len(snaps),
        "median_stayed_rate_pct": round(statistics.median(stayed_vals), 2) if stayed_vals else None,
        "median_avp_pct": round(statistics.median(avp_vals), 2) if avp_vals else None,
    }
    diags: list[dict[str, Any]] = []
    directives: list[str] = []
    seen_codes: set[str] = set()
    render_dirs: dict[str, Path] = {}
    with ledger.connect() as con:
        for ur in con.execute(
            "SELECT u.video_id, r.video_path FROM uploads u JOIN renders r ON r.render_id=u.render_id "
            "WHERE u.channel=? AND u.video_id IS NOT NULL",
            (channel_name,),
        ):
            if ur["video_id"] and ur["video_path"]:
                render_dirs[ur["video_id"]] = Path(ur["video_path"]).parent
    for row in snaps[:max(1, int(limit))]:
        drops = [dict(d) for d in ledger.retention_drops_for(row["video_id"])]
        diag = diagnose_video_behavior(row, drops, None, channel_baseline=baseline)
        hook_waves = None
        rdir = render_dirs.get(row["video_id"])
        if rdir and (rdir / "hook_audit.json").is_file():
            try:
                ha = json.loads((rdir / "hook_audit.json").read_text(encoding="utf-8"))
                hook_waves = {
                    "blueprint_id": ha.get("blueprint_id"),
                    "wave_timestamps": ha.get("wave_timestamps"),
                }
            except Exception:
                hook_waves = None
        entry = {
            "video_id": row["video_id"],
            "privacy_status": row.get("privacy_status"),
            "views_data": row.get("views_data"),
            "engaged_views": row.get("engaged_views"),
            "stayed_rate_pct": row.get("stayed_rate_pct"),
            "avp_pct": row.get("avp_pct"),
            "drops_recorded": len(drops),
            "diagnosis": diag,
        }
        if hook_waves is not None:
            entry["hook_xray"] = hook_waves
        diags.append(entry)
        if diag["severity"] in ("action", "warn") and diag["code"] not in seen_codes:
            seen_codes.add(diag["code"])
            directives.append(f"[{diag['code']}] {diag['prescription']}")
    return {
        "channel": channel_name,
        "baseline": baseline,
        "videos": diags,
        "next_script_directives": directives,
    }


def _http_status(exc: Exception) -> int | None:
    resp = getattr(exc, "resp", None)
    return getattr(resp, "status", None) if resp is not None else None


def _http_error_text(exc: Exception) -> str:
    content = getattr(exc, "content", None)
    if isinstance(content, bytes):
        raw = content.decode("utf-8", "replace")
    else:
        raw = str(exc)
    return redact_secrets(raw)[:300]


FIRST_WEEK_DAYS = 7
ANALYTICS_LAG_DAYS = 2  # YouTube Analytics fills the last days late; a week is read once it has settled


def _an_rows(resp: dict[str, Any]) -> list[dict[str, Any]]:
    heads = [h["name"] for h in (resp.get("columnHeaders") or [])]
    return [dict(zip(heads, r)) for r in (resp.get("rows") or [])]


def first_week(yta, video_id: str, published: date, *, today: date | None = None) -> dict[str, Any]:
    """The loop-ending experiment's numbers for one video's first 7 days (studio/ending.py)."""
    start, end = published, published + timedelta(days=FIRST_WEEK_DAYS - 1)
    base = {"ids": "channel==MINE", "startDate": start.isoformat(), "endDate": end.isoformat(),
            "filters": f"video=={video_id}"}

    def q(**kw):
        return _an_rows(yta.reports().query(**base, **kw).execute())

    tot = (q(metrics="views,averageViewPercentage,subscribersGained,shares") or [{}])[0]
    views = float(tot.get("views") or 0)
    stayed_note = ""
    try:  # optional, as in pull_channel_telemetry: the API may refuse it for one video
        tot["engagedViews"] = (q(metrics="views,engagedViews") or [{}])[0].get("engagedViews")
    except Exception as exc:
        stayed_note = f"engagedViews refused: {_http_status(exc) or type(exc).__name__}"
    feed = {r.get("day"): float(r.get("views") or 0)
            for r in q(metrics="views", dimensions="day,insightTrafficSourceType")
            if r.get("insightTrafficSourceType") == "SHORTS"}
    out: dict[str, Any] = {
        "avp_all": tot.get("averageViewPercentage"),
        "stayed_pct": round(float(tot["engagedViews"]) / views * 100, 2) if views and tot.get("engagedViews") is not None else None,
        "feed_views_by_day": [int(feed.get((start + timedelta(days=i)).isoformat(), 0)) for i in range(3)],
        "subs_per_1k": round(float(tot.get("subscribersGained") or 0) / views * 1000, 2) if views else None,
        "shares_per_1k": round(float(tot.get("shares") or 0) / views * 1000, 2) if views else None,
        "avp_mobile": None,
        **({"stayed_note": stayed_note} if stayed_note else {}),
        "complete": (today or date.today()) >= end + timedelta(days=1 + ANALYTICS_LAG_DAYS),
    }
    try:
        mob = [r for r in q(metrics="averageViewPercentage", dimensions="deviceType") if r.get("deviceType") == "MOBILE"]
        out["avp_mobile"] = mob[0].get("averageViewPercentage") if mob else None
    except Exception as exc:
        out["mobile_note"] = f"deviceType split refused: {_http_status(exc) or type(exc).__name__}"
    return out


def _fill_first_weeks(name: str, ledger: Ledger, yta, published: dict[str, str], today: date) -> list[str]:
    """Pull first_week once for each loop-ending experiment row whose week has settled (quota: once per video)."""
    notes: list[str] = []
    for row in ledger.list_experiments(name):
        try:
            meta = json.loads(row["meta_json"] or "{}")
        except ValueError:
            continue
        vid, pub = row["video_id"], published.get(row["video_id"] or "")
        if not (isinstance(meta, dict) and meta.get("ending_arm") and vid and pub):
            continue
        if (meta.get("first_week") or {}).get("complete"):
            continue
        pub_d = date.fromisoformat(pub[:10])
        if today < pub_d + timedelta(days=FIRST_WEEK_DAYS + ANALYTICS_LAG_DAYS):
            continue
        try:
            ledger.merge_experiment_meta(vid, {"first_week": first_week(yta, vid, pub_d, today=today)})
            notes.append(f"first week {vid}: stored")
        except Exception as exc:
            notes.append(f"first week {vid}: {_http_status(exc) or type(exc).__name__}")
    return notes


def pull_channel_telemetry(
    name: str,
    ch: Channel,
    ledger: Ledger,
    *,
    include_retention: bool = True,
    api: ChannelAPI | None = None,
    analytics_svc=None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Pull read-only Data API v3 + Analytics API v2 telemetry for a channel and persist to ledger."""
    api_obj = api or ChannelAPI(name, ch, ledger)
    pinned = api_obj.verify()
    pulled_at = (now or datetime.now(timezone.utc)).isoformat()

    if hasattr(api_obj, "svc") and api_obj.svc is not None:
        videos = list_all_uploads(api_obj.svc, pinned)
    elif hasattr(api_obj, "list_uploads"):
        videos = api_obj.list_uploads()
    else:
        videos = []

    by_id: dict[str, dict[str, Any]] = {v["id"]: v for v in videos if v.get("id")}
    ordered_ids: list[str] = [v["id"] for v in videos if v.get("id")]

    # Map video_id -> local render_dir & duration from ledger uploads/renders
    render_meta: dict[str, dict[str, Any]] = {}
    with ledger.connect() as con:
        up_rows = list(con.execute(
            """SELECT u.video_id, r.video_path, r.qc_json
               FROM uploads u
               JOIN renders r ON r.render_id = u.render_id
               WHERE u.channel=? AND u.video_id IS NOT NULL""",
            (name,),
        ))
    missing_ids: list[str] = []
    for ur in up_rows:
        vid = ur["video_id"]
        qc = {}
        try:
            qc = json.loads(ur["qc_json"] or "{}")
        except Exception:
            qc = {}
        vpath = Path(ur["video_path"]) if ur["video_path"] else None
        render_meta[vid] = {
            "render_dir": vpath.parent if vpath else None,
            "duration": qc.get("duration"),
        }
        if vid not in by_id:
            missing_ids.append(vid)
    if missing_ids and hasattr(api_obj, "videos_status"):
        fetched = api_obj.videos_status(missing_ids)
        for vid in missing_ids:
            if vid in fetched:
                by_id[vid] = fetched[vid]
                ordered_ids.append(vid)

    # Determine date window for Analytics API v2
    pub_dates = sorted(
        (by_id[vid].get("snippet") or {}).get("publishedAt", "")[:10]
        for vid in ordered_ids
        if (by_id[vid].get("snippet") or {}).get("publishedAt")
    )
    start_date = pub_dates[0] if pub_dates else "2020-01-01"
    end_date = (now or datetime.now(timezone.utc)).date().isoformat()
    if start_date > end_date:
        start_date = end_date

    analytics_status = "OK"
    notes: list[str] = []
    per_video_an: dict[str, dict[str, Any]] = {}
    per_video_traffic: dict[str, list[dict[str, Any]]] = {}
    per_video_curves: dict[str, list[dict[str, Any]]] = {}

    yta = analytics_svc if analytics_svc is not None else build_analytics_service(api_obj.creds)

    def _run_an(**kwargs) -> dict[str, Any]:
        return yta.reports().query(**kwargs).execute()

    try:
        pv_metrics = (
            "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
            "subscribersGained,subscribersLost,likes,comments,shares"
        )
        try:
            pv = _run_an(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics=pv_metrics,
                dimensions="video",
                sort="-views",
                maxResults=200,
            )
        except Exception as exc:
            st_code = _http_status(exc)
            err_txt = _http_error_text(exc)
            if st_code == 400 and ("endDate" in err_txt or "date" in err_txt.lower()):
                srv_date = getattr(exc, "resp", None).get("date") if getattr(exc, "resp", None) else None
                if srv_date:
                    end_date = parsedate_to_datetime(srv_date).date().isoformat()
                    if start_date > end_date:
                        start_date = "2020-01-01"
                    notes.append(f"Adjusted endDate to server date {end_date}")
                    pv = _run_an(
                        ids="channel==MINE",
                        startDate=start_date,
                        endDate=end_date,
                        metrics=pv_metrics,
                        dimensions="video",
                        sort="-views",
                        maxResults=200,
                    )
                else:
                    raise
            else:
                raise

        pv_headers = [h["name"] for h in (pv.get("columnHeaders") or [])]
        for row in pv.get("rows") or []:
            row_d = dict(zip(pv_headers, row))
            vid = row_d.get("video")
            if vid:
                per_video_an[vid] = row_d

        # Optional engagedViews query (degrades cleanly if unsupported)
        try:
            ev = _run_an(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics="views,engagedViews",
                dimensions="video",
                sort="-views",
                maxResults=200,
            )
            ev_headers = [h["name"] for h in (ev.get("columnHeaders") or [])]
            for row in ev.get("rows") or []:
                row_d = dict(zip(ev_headers, row))
                vid = row_d.get("video")
                if vid and vid in per_video_an:
                    per_video_an[vid]["engagedViews"] = row_d.get("engagedViews")
        except Exception as exc:
            notes.append(f"engagedViews unavailable ({_http_status(exc) or type(exc).__name__})")

        # Per-video traffic sources & optional retention curves for videos with views > 0
        vids_with_views = [
            vid
            for vid in ordered_ids
            if int((by_id[vid].get("statistics") or {}).get("viewCount") or 0) > 0
            or int((per_video_an.get(vid) or {}).get("views") or 0) > 0
        ]
        for vid in vids_with_views[:30]:
            try:
                vts = _run_an(
                    ids="channel==MINE",
                    startDate=start_date,
                    endDate=end_date,
                    metrics="views,estimatedMinutesWatched",
                    dimensions="insightTrafficSourceType",
                    filters=f"video=={vid}",
                    sort="-views",
                )
                ts_headers = [h["name"] for h in (vts.get("columnHeaders") or [])]
                per_video_traffic[vid] = [dict(zip(ts_headers, r)) for r in (vts.get("rows") or [])]
            except Exception as exc:
                notes.append(f"traffic {vid}: {_http_status(exc) or type(exc).__name__}")

            if include_retention:
                try:
                    rc = _run_an(
                        ids="channel==MINE",
                        startDate=start_date,
                        endDate=end_date,
                        metrics="audienceWatchRatio,relativeRetentionPerformance",
                        dimensions="elapsedVideoTimeRatio",
                        filters=f"video=={vid}",
                    )
                    rc_headers = [h["name"] for h in (rc.get("columnHeaders") or [])]
                    pts = [dict(zip(rc_headers, r)) for r in (rc.get("rows") or [])]
                    if pts:
                        per_video_curves[vid] = pts
                except Exception as exc:
                    notes.append(f"retention {vid}: {_http_status(exc) or type(exc).__name__}")

    except Exception as exc:
        st_code = _http_status(exc)
        if st_code in (401, 403):
            analytics_status = "SCOPE_MISSING"
        elif st_code is not None:
            analytics_status = f"API_ERROR:{st_code}"
        else:
            analytics_status = f"ERROR:{type(exc).__name__}"
        notes.append(f"analytics degraded ({analytics_status}): {_http_error_text(exc)}")

    videos_out: list[dict[str, Any]] = []
    total_drops = 0

    for vid in ordered_ids:
        item = by_id[vid]
        vstat = item.get("status") or {}
        vstats = item.get("statistics") or {}
        vcd = item.get("contentDetails") or {}

        views_data = int(vstats.get("viewCount") or 0)
        likes_data = int(vstats.get("likeCount") or 0)
        comments_data = int(vstats.get("commentCount") or 0)
        privacy_status = vstat.get("privacyStatus")
        dur_sec = (render_meta.get(vid) or {}).get("duration") or parse_iso_duration(vcd.get("duration"))

        an_row = per_video_an.get(vid)
        traffic_rows = per_video_traffic.get(vid) or []
        shorts_feed_views: int | None = None
        for trow in traffic_rows:
            if trow.get("insightTrafficSourceType") == "SHORTS":
                shorts_feed_views = int(trow.get("views") or 0)
                break

        if analytics_status == "OK" and an_row is not None:
            views_an = int(an_row["views"]) if an_row.get("views") is not None else None
            engaged = int(an_row["engagedViews"]) if an_row.get("engagedViews") is not None else None
            stayed_pct = (
                round(engaged / views_an * 100.0, 2)
                if (engaged is not None and views_an and views_an > 0)
                else None
            )
            avd_sec = float(an_row["averageViewDuration"]) if an_row.get("averageViewDuration") is not None else None
            avp_pct = float(an_row["averageViewPercentage"]) if an_row.get("averageViewPercentage") is not None else None
            likes = int(an_row["likes"]) if an_row.get("likes") is not None else likes_data
            comments = int(an_row["comments"]) if an_row.get("comments") is not None else comments_data
            shares = int(an_row["shares"]) if an_row.get("shares") is not None else None
            subs_gained = int(an_row["subscribersGained"]) if an_row.get("subscribersGained") is not None else None
            subs_lost = int(an_row["subscribersLost"]) if an_row.get("subscribersLost") is not None else None
            v_status = "OK"
        else:
            views_an = None
            engaged = None
            stayed_pct = None
            avd_sec = None
            avp_pct = None
            likes = likes_data
            comments = comments_data
            shares = None
            subs_gained = None
            subs_lost = None
            v_status = "PENDING_ANALYTICS" if analytics_status == "OK" else analytics_status

        # PENDING_ANALYTICS is the Analytics API's lag, not the video's state: name the source and when rows are due
        pending_reason = expected_after = None
        if v_status == "PENDING_ANALYTICS":
            pub = (item.get("snippet") or {}).get("publishedAt")
            if pub:
                expected_after = (datetime.fromisoformat(pub.replace("Z", "+00:00"))
                                  + timedelta(days=ANALYTICS_LAG_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
            pending_reason = (
                "no views yet" if views_data == 0 else
                f"the YouTube Analytics API has no row for this video yet (it usually lags about {ANALYTICS_LAG_DAYS} days "
                f"after upload); YouTube Studio may already show stayed-to-watch and retention")

        snap = {
            "channel": name,
            "video_id": vid,
            "pulled_at": pulled_at,
            "privacy_status": privacy_status,
            "views_data": views_data,
            "views_analytics": views_an,
            "engaged_views": engaged,
            "stayed_rate_pct": stayed_pct,
            "avd_sec": avd_sec,
            "avp_pct": avp_pct,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "subs_gained": subs_gained,
            "subs_lost": subs_lost,
            "shorts_feed_views": shorts_feed_views,
            "traffic_json": traffic_rows,
        }
        ledger.record_telemetry_snapshot(snap)

        mapped_drops: list[dict[str, Any]] = []
        mapped_spikes: list[dict[str, Any]] = []
        if include_retention and vid in per_video_curves:
            rdir = (render_meta.get(vid) or {}).get("render_dir")
            dur_f = float(dur_sec) if dur_sec else None
            if rdir is not None and Path(rdir).is_dir():  # the whole curve stays with the render (drawn/rewards.py)
                (Path(rdir) / "retention_curve.json").write_text(json.dumps(
                    {"video_id": vid, "pulled_at": pulled_at, "duration": dur_f, "points": per_video_curves[vid]}),
                    encoding="utf-8")
            mapped_drops = map_retention_drops(rdir, dur_f, per_video_curves[vid])
            mapped_spikes = extract_retention_spikes(rdir, dur_f, per_video_curves[vid])
            total_drops += ledger.record_retention_drops(vid, pulled_at, mapped_drops)

        diag = diagnose_video_behavior(snap, mapped_drops, mapped_spikes)
        videos_out.append({
            "video_id": vid,
            "status": v_status,
            "pending_reason": pending_reason,
            "analytics_expected_after": expected_after,
            "privacy_status": privacy_status,
            "views_data": views_data,
            "views_analytics": views_an,
            "engaged_views": engaged,
            "stayed_rate_pct": stayed_pct,
            "avd_sec": avd_sec,
            "avp_pct": avp_pct,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "shorts_feed_views": shorts_feed_views,
            "retention_drops": mapped_drops,
            "retention_spikes": mapped_spikes,
            "behavior_diagnosis": diag,
        })

    # the archive is synced rarely; the push check ages videos from its published_at, so every pull refreshes it
    ledger.upsert_channel_archive_items(name, [
        {"video_id": vid, "title": (by_id[vid].get("snippet") or {}).get("title"),
         "privacy_status": (by_id[vid].get("status") or {}).get("privacyStatus"),
         "published_at": (by_id[vid].get("snippet") or {}).get("publishedAt")} for vid in ordered_ids])

    if analytics_status == "OK":
        notes += _fill_first_weeks(name, ledger, yta, {
            vid: (by_id[vid].get("snippet") or {}).get("publishedAt") or "" for vid in ordered_ids},
            (now or datetime.now(timezone.utc)).date())
    return {
        "channel": name,
        "pinned_channel_id": pinned,
        "pulled_at": pulled_at,
        "analytics_status": analytics_status,
        "videos_count": len(videos_out),
        "retention_drops_count": total_drops,
        "videos": videos_out,
        "notes": notes,
    }
