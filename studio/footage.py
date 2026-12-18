"""Pick rights-cleared footage for each beat. Every decision is written to the ledger as evidence."""

from __future__ import annotations

import collections
import io
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import generate, media, nasa, svs, vision
from .ledger import Ledger, utc_now
from .rights import assess_nasa_record, assess_svs_record, record_sha256

EDGE_FRACTION = 0.12   # skip the first/last 12% of a clip: NASA videos open and close with logo bumpers
EDGE_MIN_SEC = 4.0
MAX_RECORDS_PER_QUERY = 30
SEGMENT_TRIES = 2
GRAB_WORKERS = 4   # frames of one shot fetched at a time by the frame gate; 1 = one by one (the old behaviour)
STATS: collections.Counter = collections.Counter()   # vision / cached / fetched / passes, logged per shot


@dataclass
class Pick:
    asset_key: str
    media_type: str
    url: str
    start: float
    dur: float
    title: str
    record_sha256: str
    frame_checks: list[dict[str, Any]] = field(default_factory=list)
    local_path: str | None = None
    src_w: int = 0
    src_h: int = 0
    fit: str = "unchecked"  # "match": fits the line; "no_match": the query had no fitting shot (shown on the sheet)
    last_look: Any = None   # look features of the last checked frame, for the next shot's same-look test
    provenance_badge: str = ""  # optional subtle top-left badge: "CAMERA" or "VISUALIZATION"


CLIP_BADGE = "ILLUSTRATION"  # the operator's own clips are made, not filmed (2026-12-17)


class ClipRefused(RuntimeError):
    """The operator's clip failed the frame safety gate, or cannot be shown full-frame: the render stops with why."""


def pick_clip(path: str, start: float, dur: float, *, line: str, ledger: Ledger | None = None) -> Pick | None:
    """The operator's own clip for a beat (beat.clip), from `start` for `dur` seconds; None once the clip has run
    out, so the beat's footage query takes over. Same safety gate as NASA footage; fit to the line is only shown."""
    info = media.probe(path)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if v is None:
        raise ClipRefused(f"CLIP_REFUSED:{Path(path).name}: no video stream")
    w, h, length = int(v["width"]), int(v["height"]), float(info["format"]["duration"])
    if h <= w:
        raise ClipRefused(f"CLIP_REFUSED:{Path(path).name}: {w}x{h} is not vertical (the badge needs full frame)")
    if start + dur > length + 0.05:
        return None
    sha = media.sha256_file(Path(path))
    key = f"clip:{sha[:16]}"
    status, checks, _ = _frames_ok(path, start, dur, line=line, ledger=ledger, asset_key=key)
    if status == "refused":
        why = sorted({f for c in checks for f in vision.FLAGS if c.get(f)})
        why += [str(c["error"])[:80] for c in checks if c.get("error")]
        if any(c.get("fit", {}).get("fallback_ok") is False for c in checks):
            why.append("hardware")
        raise ClipRefused(f"CLIP_REFUSED:{Path(path).name}@{start:.1f}s: {', '.join(why) or 'no answer'}")
    return Pick(asset_key=key, media_type="video", url=path, start=start, dur=dur, title=Path(path).name,
                record_sha256=sha, frame_checks=checks, local_path=path, src_w=w, src_h=h, fit=status,
                provenance_badge=CLIP_BADGE)


# A NASA call that fails for network reasons (name lookup, connection, timeout) is tried again after these waits.
# 2026-12-04 20:55: one failed lookup of images-api.nasa.gov ended a 20-minute render at its first search. Any other
# error, and an outage that outlasts the waits, still fails as before.
RETRY_WAITS = (5.0, 20.0)


def _retry(fn, *args, **kwargs):
    import requests
    for wait in (*RETRY_WAITS, None):
        try:
            return fn(*args, **kwargs)
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            if wait is None:
                raise
            time.sleep(wait)


def _usable_window(clip_len: float) -> tuple[float, float]:
    edge = max(EDGE_MIN_SEC, clip_len * EDGE_FRACTION)
    return edge, clip_len - edge


FRAME_EVERY_SEC = 1.2


def sample_times(start: float, dur: float) -> list[float]:
    """Frames to check: one every FRAME_EVERY_SEC across the segment, at least 3, edges included."""
    if dur <= 0:
        return [0.0]
    n = max(3, int(dur / FRAME_EVERY_SEC) + 1)
    return [start + 0.05 + (dur - 0.1) * i / (n - 1) for i in range(n)]


def _frames_ok(src: str, start: float, dur: float, line: str | None = None, topic: str | None = None,
               *, ledger: Ledger | None = None, asset_key: str | None = None, need_match: bool = False
               ) -> tuple[str, list[dict[str, Any]], list[bytes]]:
    """(status, checks, band frames). Every sampled frame must pass the safety gate (vision.check_frame); with a line,
    every frame is also judged against it on the band the viewer sees (vision.check_fit). status: "match" (every
    frame fits), "no_match" (every frame is safe and shows no unwanted hardware, but at least one does not fit) or
    "refused". With a topic (the beat's footage query), a frame that does not fit the line must at least show the
    topic, or the shot is refused: a fallback may miss the sentence, never the subject (render 20261204T200034Z put
    an exoplanet volcano under "a massive star runs out of fuel").
    When `ledger` and `asset_key` are supplied, verdicts are cached in SQLite `frame_verdicts` by
    `(asset_key, round(t, 1), prompt_hash)` so repeat evaluations make 0 Ollama HTTP requests.
    need_match (the caller already holds a fallback, so only a match can be used): stop at the first frame off the
    line with "no_match", without the topic question or the remaining frames (2026-12-18: a hopeless clip cost ~12
    model questions, now 2)."""
    safety_hash = vision.prompt_hash(vision.PROMPT)
    fit_hash = vision.prompt_hash(f"fit:{line}") if line else ""
    topic_hash = vision.prompt_hash(f"fit:{topic}") if topic else ""
    times = sample_times(start, dur)
    cached_safety = {t: ledger.get_frame_verdict(asset_key, round(t, 1), safety_hash) if (ledger and asset_key)
                     else None for t in times}

    def fetch(t: float, band: bool = False) -> bytes:
        STATS["fetched"] += 1
        return media.grab_frame(src, t, band=band)

    # The frames are fetched up to GRAB_WORKERS at a time (a remote seek costs 2-6 s); the model is still asked one
    # frame at a time, in order, with the same early stop. Fetches still queued at a refusal are cancelled.
    pool = ThreadPoolExecutor(GRAB_WORKERS) if GRAB_WORKERS > 1 else None
    ahead: dict[tuple[float, bool], Any] = {}
    if pool:
        for t in times:
            if cached_safety[t] is None:
                ahead[(t, False)] = pool.submit(fetch, t)
            if line:
                ahead[(t, True)] = pool.submit(fetch, t, True)

    def frame(t: float, band: bool = False) -> bytes:
        fut = ahead.get((t, band))
        return fut.result() if fut else fetch(t, band)

    def ask(fn, *args) -> dict[str, Any]:
        STATS["vision"] += 1
        return fn(*args)

    checks, bands, status = [], [], "match"
    try:
        for t in times:
            t_bucket = round(t, 1)
            try:
                cached = cached_safety[t]
                if cached is None and ledger and asset_key:  # an earlier frame of this shot may share the bucket
                    cached = ledger.get_frame_verdict(asset_key, t_bucket, safety_hash)
                if cached is not None:
                    STATS["cached"] += 1
                    res = dict(cached)
                else:
                    res = ask(vision.check_frame, frame(t))
                    if ledger and asset_key and "error" not in res:
                        ledger.put_frame_verdict(asset_key, t_bucket, safety_hash, res)
                if res["ok"] and line:
                    band = frame(t, True)
                    bands.append(band)
                    cached_fit = ledger.get_frame_verdict(asset_key, t_bucket, fit_hash) if (ledger and asset_key) else None
                    if cached_fit is not None:
                        STATS["cached"] += 1
                        res["fit"] = dict(cached_fit)
                    else:
                        res["fit"] = ask(vision.check_fit, band, line)
                        if ledger and asset_key and "error" not in res["fit"]:
                            ledger.put_frame_verdict(asset_key, t_bucket, fit_hash, res["fit"])
            except Exception as exc:  # fail closed
                res = {"ok": False, "error": str(exc)[:200]}
            res["t"] = round(t, 2)
            checks.append(res)
            if not res["ok"]:
                return "refused", checks, bands
            if line:
                if not res["fit"].get("fallback_ok"):
                    return "refused", checks, bands
                if not res["fit"].get("ok"):
                    if need_match:
                        return "no_match", checks, bands
                    if topic:
                        cached_topic = (
                            ledger.get_frame_verdict(asset_key, t_bucket, topic_hash) if (ledger and asset_key) else None
                        )
                        if cached_topic is not None:
                            STATS["cached"] += 1
                            res["topic_fit"] = dict(cached_topic)
                        else:
                            res["topic_fit"] = ask(vision.check_fit, bands[-1], topic)
                            if ledger and asset_key and "error" not in res["topic_fit"]:
                                ledger.put_frame_verdict(asset_key, t_bucket, topic_hash, res["topic_fit"])
                        if not res["topic_fit"].get("ok"):
                            return "refused", checks, bands
                    status = "no_match"
        return status, checks, bands
    finally:
        if pool:
            pool.shutdown(wait=False, cancel_futures=True)


# The first shot of beat 1 is the frame that has to stop the scroll, so its start is chosen, not drawn at random:
# OPENING_CANDIDATES starts across the usable window, each scored on motion (mean frame difference across the shot)
# and contrast (luma spread). A start is rejected when any sampled frame is a flash (a flare washing the frame out:
# IRIS m12292_PlasmaRain opens on one) or carries particle-hit specks (isolated saturated pixels on a dark frame, as
# at the end of that clip). Deterministic: the same clip always gives the same start.
OPENING_CANDIDATES = 9
FLASH_MEAN = 0.80          # mean luma (0..1) at or above this: the frame is washed out
FLASH_CLIPPED = 0.35       # or this share of pixels at >= 0.95
SPECK_FRACTION = 0.0006    # isolated saturated pixels per pixel, at or above this: particle hits
MOTION_WEIGHT, CONTRAST_WEIGHT = 1.0, 1.0
# viral craft v2 (2026-12-13): the first frame also has to be seen. The Sun render opened on a frame with a mean luma
# of 56 of 255 in the finished video. A candidate's first frame adds its brightness to the score (capped, so a
# near-flash is not rewarded), and a clip whose every usable start opens darker than OPENING_MIN_LUMA is kept only as
# a fallback while up to OPENING_DIM_SKIPS further clips are tried. The floor is a first setting, not a calibration:
# space footage is dark by nature, so it is low and the fallback always remains.
BRIGHT_WEIGHT, BRIGHT_CAP = 0.5, 0.6
OPENING_MIN_LUMA = 0.12
OPENING_DIM_SKIPS = 2
# Every other shot has a floor too, a lower one: a shot whose visible band averages under SHOT_MIN_LUMA is a nearly
# black screen under the captions. Measured on render 20261213T211227Z (band luma, 0..1, as the frame gate sees it):
# its last shot, a particle simulation on black, averaged 0.042 and showed as luma 9 of 255 at the loop seam; the next
# darkest shot of the 18 others averaged 0.087. Such a shot is kept as a fallback while brighter clips are tried; the
# skips are shared with the opening's (OPENING_DIM_SKIPS per shot). A first setting from that one render.
SHOT_MIN_LUMA = 0.06


def _gray_frame(src: str, t: float) -> "Any":
    """One frame as a 0..1 luma array (ffmpeg grab, 768 px wide)."""
    import numpy as np
    from PIL import Image
    with Image.open(io.BytesIO(media.grab_frame(src, t))) as im:
        return np.asarray(im.convert("L"), dtype=float) / 255.0


def frame_flags(g: "Any") -> dict[str, float | bool]:
    """Flash and particle-hit measures of one luma frame."""
    import numpy as np
    mean, clipped = float(g.mean()), float((g >= 0.95).mean())
    hot = g >= 0.9
    pad = np.pad(g, 1, mode="edge")
    neigh = sum(pad[1 + dy:1 + dy + g.shape[0], 1 + dx:1 + dx + g.shape[1]]
                for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx) / 8.0
    specks = float((hot & (neigh < 0.4)).mean())
    return {"mean": round(mean, 3), "clipped": round(clipped, 3), "specks": round(specks, 5),
            "flash": mean >= FLASH_MEAN or clipped >= FLASH_CLIPPED, "speck_hits": specks >= SPECK_FRACTION}


def opening_start(src: str, lo: float, hi: float, dur: float, n: int = OPENING_CANDIDATES,
                  cache_dir: Path | None = None) -> tuple[float, list[dict[str, Any]]]:
    """(start, scores) for the opening shot: the best-scoring candidate start in [lo, hi - dur] whose frames show no
    flash and no particle hits. When every candidate is rejected, the best-scoring one is still returned (its frames
    then face the usual frame gate). The n x 3 frames are fetched GRAB_WORKERS at a time; with `cache_dir` the scores
    of a clip are kept, so another render of it fetches nothing (2026-12-18: 27 remote seeks per clip, every render)."""
    import hashlib
    memo = None
    if cache_dir is not None:
        key = hashlib.sha256(f"{src}|{lo:.3f}|{hi:.3f}|{dur:.3f}|{n}".encode("utf-8")).hexdigest()[:24]
        memo = Path(cache_dir) / "opening_scores" / f"{key}.json"
        if memo.is_file():
            scores = json.loads(memo.read_text(encoding="utf-8"))
            ranked = sorted(scores, key=lambda x: (x["rejected"], -x["score"], x["start"]))
            return float(ranked[0]["start"]), scores
    last = max(lo, hi - dur)
    starts = [lo + (last - lo) * k / (n - 1) for k in range(n)] if n > 1 else [lo]
    per = [[s + 0.05, s + dur / 2, s + max(0.1, dur - 0.05)] for s in starts]

    def grab(t):
        try:
            return _gray_frame(src, t)
        except Exception as exc:
            return exc

    flat_times = [t for ts in per for t in ts]
    with ThreadPoolExecutor(max(1, GRAB_WORKERS)) as pool:
        got = list(pool.map(grab, flat_times))
    STATS["fetched"] += len(flat_times)
    scores = []
    for k, s in enumerate(starts):
        frames = got[3 * k:3 * k + 3]
        bad = next((f for f in frames if isinstance(f, Exception)), None)
        if bad is not None:  # fail closed for this candidate
            exc = bad
            scores.append({"start": round(s, 3), "rejected": True, "score": -1e9, "error": str(exc)[:120]})
            continue
        flags = [frame_flags(g) for g in frames]
        motion = sum(float(abs(a - b).mean()) for a, b in zip(frames, frames[1:])) / (len(frames) - 1)
        contrast = sum(float(g.std()) for g in frames) / len(frames)
        rejected = any(f["flash"] or f["speck_hits"] for f in flags)
        bright = float(frames[0].mean())
        scores.append({"start": round(s, 3), "motion": round(motion, 4), "contrast": round(contrast, 4),
                       "brightness": round(bright, 4),
                       "flash": any(f["flash"] for f in flags), "specks": any(f["speck_hits"] for f in flags),
                       "rejected": rejected, "score": MOTION_WEIGHT * motion + CONTRAST_WEIGHT * contrast
                       + BRIGHT_WEIGHT * min(bright, BRIGHT_CAP)})
    ranked = sorted(scores, key=lambda x: (x["rejected"], -x["score"], x["start"]))
    if memo is not None and not any("error" in s for s in scores):   # a failed fetch is not remembered
        memo.parent.mkdir(parents=True, exist_ok=True)
        memo.write_text(json.dumps(scores), encoding="utf-8")
    return float(ranked[0]["start"]), scores


def opening_is_dim(scores: list[dict[str, Any]]) -> bool:
    """True when no usable candidate start of a clip opens at or above OPENING_MIN_LUMA."""
    usable = [s for s in scores if not s.get("rejected") and "brightness" in s]
    return bool(usable) and max(s["brightness"] for s in usable) < OPENING_MIN_LUMA


def band_luma(bands: list[bytes]) -> float | None:
    """Mean luma (0..1) of a shot's sampled band frames (JPEG, as grab_frame(band=True) returns them); None without
    frames."""
    import numpy as np
    from PIL import Image
    if not bands:
        return None
    means = []
    for jpeg in bands:
        with Image.open(io.BytesIO(jpeg)) as im:
            means.append(float(np.asarray(im.convert("L"), dtype=float).mean()) / 255.0)
    return sum(means) / len(means)


def shot_is_dim(bands: list[bytes]) -> bool:
    """True when the shot's visible band averages under SHOT_MIN_LUMA across its sampled frames."""
    luma = band_luma(bands)
    return luma is not None and luma < SHOT_MIN_LUMA


def dhash64(jpeg: bytes) -> int:
    """64-bit difference hash (9x8 grayscale horizontal gradient comparison) for near-duplicate shot detection."""
    import numpy as np
    from PIL import Image

    with Image.open(io.BytesIO(jpeg)) as im:
        g = np.asarray(im.convert("L").resize((9, 8), Image.BILINEAR), dtype=np.int16)
    bits = (g[:, :-1] > g[:, 1:]).reshape(-1)
    h = 0
    for b in bits:
        h = (h << 1) | int(bool(b))
    return h


def hamming64(a: int, b: int) -> int:
    return (int(a) ^ int(b)).bit_count()


DHASH_MAX_DIST = 10


def _looks_like(previous: Any, bands: list[bytes], seen_hashes: list[int] | None = None) -> bool:
    if bands and seen_hashes:
        cur = dhash64(bands[0])
        if any(hamming64(cur, prev_h) <= DHASH_MAX_DIST for prev_h in seen_hashes):
            return True
    return previous is not None and bool(bands) and media.same_look(previous, media.look_features(bands[0]))


def _remember(ledger: Ledger, rec: dict[str, Any], verdict, url: str | None, local: str | None, sha: str | None,
              *, source: str = "nasa_images"):
    src_id = rec.get("svs_id") if source == "nasa_svs" else rec.get("nasa_id")
    ledger.record_asset({
        "asset_key": f"{source}:{src_id}",
        "source": source, "source_id": str(src_id or ""), "media_type": rec.get("media_type") or "video",
        "title": rec.get("title"), "record_json": json.dumps(rec, ensure_ascii=False),
        "record_sha256": record_sha256(rec), "verdict": "CLEARED" if verdict.cleared else "REFUSED",
        "reason": verdict.reason, "asset_url": url, "local_path": local, "file_sha256": sha, "checked_at": utc_now(),
    })


def shown_last(items: list, shown: set[str] | frozenset[str], key) -> list:
    """Search results with the clips earlier Shorts already showed moved to the end, order kept otherwise: a new Short
    gets fresh pictures first and the channel's old favourites only as a last resort (44 of 128 clips had run in 2+
    topics by 2026-12-16, one in 9)."""
    return sorted(items, key=lambda it: key(it) in shown)


def pick_for_beat(query: str, dur: float, *, ledger: Ledger, used: set[str], cache: Path, rng: random.Random,
                  log, line: str | None = None, previous: Any = None, picked: set[str] | None = None,
                  opening: bool = False, sources: list[str] | tuple[str, ...] | None = None,
                  seen_hashes: list[int] | None = None, allow_no_match: bool = True,
                  shown: set[str] | frozenset[str] = frozenset(), stop=None, reserve: dict | None = None) -> Pick:
    """The first cleared shot for `query` whose frames pass the safety gate and fit `line`. A shot that looks like
    the previous one (`previous`: its look features) is skipped, so one picture never runs on under another id.
    When no shot fits the line, the first safe shot without unwanted hardware that still shows the query's subject is
    used and marked fit="no_match"; when there is none either, LookupError.
    `picked`: assets already picked earlier in this render; never returned, whatever `used` allows (shorts v2: one
    asset at most once per Short). `opening`: the first shot of beat 1, whose start is opening_start()'s scored
    choice instead of a random one. When `sources` includes `nasa_svs`, SVS (native vertical -> 16:9) is searched
    first before `nasa_images`.
    `stop()` true: judge no more frames, settle with what was judged. `reserve`: when no shot fit and this pass may
    not settle for a safe one, the safe one is kept there ({"fb", "q"}) for the caller to use when its time is up."""
    STATS["passes"] += 1
    halted = (lambda: False) if stop is None else stop
    topic = query if line else None
    picked = picked if picked is not None else set()
    active_sources = list(sources) if sources is not None else ["nasa_images"]
    fallback: tuple[Pick, dict, Any, str | None, str | None, str] | None = None
    dim_skips = 0

    def take(pick: Pick, rec, verdict, url, local, sha, source: str = "nasa_images",
             bands: list[bytes] | None = None) -> Pick:
        _remember(ledger, rec, verdict, url, local, sha, source=source)
        used.add(pick.asset_key)
        if seen_hashes is not None and bands:
            seen_hashes.append(dhash64(bands[0]))
        return pick

    if "nasa_svs" in active_sources:
        svs_items = shown_last(_retry(svs.search, query, vertical_first=True, limit=MAX_RECORDS_PER_QUERY),
                               shown, lambda it: it["asset_key"])
        for item in svs_items:
            if halted():
                break
            rec = item["record"]
            key = item["asset_key"]
            if key in used or key in picked:
                continue
            verdict = assess_svs_record(rec)
            if not verdict.cleared:
                _remember(ledger, rec, verdict, None, None, None, source="nasa_svs")
                log(f"  refused SVS {rec.get('svs_id')}: {verdict.reason}")
                continue
            url = item["url"]
            try:
                info = media.probe(url)
                clip_len = float(info["format"]["duration"])
                vs = next(x for x in info["streams"] if x.get("codec_type") == "video")
            except Exception as exc:
                log(f"  skip SVS {rec.get('svs_id')}: probe error {str(exc)[:120]}")
                continue
            lo, hi = _usable_window(clip_len)
            if hi - lo < dur:
                log(f"  skip SVS {rec.get('svs_id')}: too short ({clip_len:.1f}s) for {dur:.1f}s")
                continue
            dim = False
            if opening:
                st0, ck0, _ = _frames_ok(url, (lo + hi - dur) / 2, dur, line, topic, ledger=ledger, asset_key=key)
                if st0 == "refused":
                    log(f"  probe refused SVS {rec.get('svs_id')}: {ck0[-1]}")
                    continue
                best, scores = opening_start(url, lo, hi, dur, cache_dir=cache)
                ranked = [s["start"] for s in sorted(scores, key=lambda x: (x["rejected"], -x["score"], x["start"]))]
                starts = ([best] + [s for s in ranked if s != best])[:SEGMENT_TRIES]
                dim = dim_skips < OPENING_DIM_SKIPS and opening_is_dim(scores)
            else:
                starts = (rng.uniform(lo, hi - dur) for _ in range(SEGMENT_TRIES))
            for start in starts:
                if halted():
                    break
                status, checks, bands = _frames_ok(url, start, dur, line, topic, ledger=ledger, asset_key=key,
                                                   need_match=fallback is not None)
                if status == "refused":
                    log(f"  frame gate refused SVS {rec.get('svs_id')} @{start:.1f}s: {checks[-1]}")
                    continue
                if _looks_like(previous, bands, seen_hashes):
                    log(f"  looks like the previous shot: SVS {rec.get('svs_id')} @{start:.1f}s")
                    continue
                pick = Pick(key, "video", url, start, dur, rec.get("title", ""), record_sha256(rec), checks,
                            src_w=int(vs.get("width") or item.get("width") or 0),
                            src_h=int(vs.get("height") or item.get("height") or 0),
                            fit=status if line else "unchecked",
                            last_look=media.look_features(bands[-1]) if bands else None,
                            provenance_badge=item.get("provenance_badge") or "VISUALIZATION")
                dark = dim or (dim_skips < OPENING_DIM_SKIPS and shot_is_dim(bands))
                if status == "match" and not dark:
                    return take(pick, rec, verdict, url, None, None, source="nasa_svs", bands=bands)
                if fallback is None or (status == "match" and fallback[0].fit != "match"):
                    fallback = (pick, rec, verdict, None, None, "nasa_svs")
                if status == "match":  # a dim shot: kept in reserve while a brighter clip is looked for
                    dim_skips += 1
                    log(f"  dim {'opening' if dim else 'shot'}: SVS {rec.get('svs_id')} kept as fallback")
                    break

    for media_type in (("video", "image") if "nasa_images" in active_sources else ()):
        if halted():
            break
        items = shown_last(_retry(nasa.search, query, media_type), shown,
                           lambda it: f"nasa_images:{it['record'].get('nasa_id')}")[:MAX_RECORDS_PER_QUERY]
        for item in items:
            if halted():
                break
            rec = item["record"]
            key = f"nasa_images:{rec.get('nasa_id')}"
            if key in used or key in picked:
                continue
            verdict = assess_nasa_record(rec)
            if not verdict.cleared:
                _remember(ledger, rec, verdict, None, None, None)
                log(f"  refused {rec.get('nasa_id')}: {verdict.reason}")
                continue
            try:
                url = nasa.pick_rendition(_retry(nasa.collection_urls, item["href"]), media_type)
            except Exception as exc:
                log(f"  skip {rec.get('nasa_id')}: collection error {exc}")
                continue
            if not url:
                continue
            if media_type == "video":
                try:
                    info = media.probe(url)
                    clip_len = float(info["format"]["duration"])
                    vs = next(x for x in info["streams"] if x.get("codec_type") == "video")
                except Exception as exc:
                    log(f"  skip {rec.get('nasa_id')}: probe error {str(exc)[:120]}")
                    continue
                lo, hi = _usable_window(clip_len)
                if hi - lo < dur:
                    log(f"  skip {rec.get('nasa_id')}: too short ({clip_len:.1f}s) for {dur:.1f}s")
                    continue
                dim = False
                if opening:   # 2026-12-18: probe the clip's middle first; a refused clip is never scored (27 seeks)
                    st0, ck0, _ = _frames_ok(url, (lo + hi - dur) / 2, dur, line, topic, ledger=ledger, asset_key=key)
                    if st0 == "refused":
                        log(f"  probe refused {rec.get('nasa_id')}: {ck0[-1]}")
                        continue
                    best, scores = opening_start(url, lo, hi, dur, cache_dir=cache)
                    dim = dim_skips < OPENING_DIM_SKIPS and opening_is_dim(scores)
                    log(f"  opening start for {rec.get('nasa_id')}: {best:.2f}s "
                        f"(scored {len(scores)} candidates, {sum(s['rejected'] for s in scores)} rejected)")
                    ranked = [s["start"] for s in sorted(scores, key=lambda x: (x["rejected"], -x["score"],
                                                                                 x["start"]))]
                    starts = ([best] + [s for s in ranked if s != best])[:SEGMENT_TRIES]
                else:
                    starts = (rng.uniform(lo, hi - dur) for _ in range(SEGMENT_TRIES))  # lazy: draws as before
                for start in starts:
                    if halted():
                        break
                    status, checks, bands = _frames_ok(url, start, dur, line, topic, ledger=ledger, asset_key=key,
                                                   need_match=fallback is not None)
                    if status == "refused":
                        log(f"  frame gate refused {rec.get('nasa_id')} @{start:.1f}s: {checks[-1]}")
                        continue
                    if _looks_like(previous, bands, seen_hashes):
                        log(f"  looks like the previous shot: {rec.get('nasa_id')} @{start:.1f}s")
                        continue
                    pick = Pick(key, "video", url, start, dur, rec.get("title", ""), record_sha256(rec), checks,
                                src_w=int(vs.get("width") or 0), src_h=int(vs.get("height") or 0),
                                fit=status if line else "unchecked",
                                last_look=media.look_features(bands[-1]) if bands else None,
                                provenance_badge="CAMERA")
                    dark = dim or (dim_skips < OPENING_DIM_SKIPS and shot_is_dim(bands))
                    if status == "match" and not dark:
                        return take(pick, rec, verdict, url, None, None, bands=bands)
                    if status == "match":  # a dim shot: kept in reserve while a brighter clip is looked for
                        if fallback is None or fallback[0].fit != "match":
                            fallback = (pick, rec, verdict, None, None, "nasa_images")
                        dim_skips += 1
                        log(f"  dim {'opening' if dim else 'shot'}: {rec.get('nasa_id')} kept as fallback")
                        break
                    log(f"  does not fit the line: {rec.get('nasa_id')} @{start:.1f}s "
                        f"({checks[-1].get('fit', {}).get('describe', '')})")
                    if fallback is None:
                        fallback = (pick, rec, verdict, None, None, "nasa_images")
            else:
                local = cache / f"{rec.get('nasa_id')}{Path(url).suffix}"
                if not local.exists():
                    _retry(nasa.download, url, local)
                status, checks, bands = _frames_ok(str(local), 0.0, 0.0, line, topic, ledger=ledger, asset_key=key,
                                                   need_match=fallback is not None)
                if status == "refused":
                    log(f"  frame gate refused image {rec.get('nasa_id')}: {checks[-1]}")
                    continue
                if _looks_like(previous, bands, seen_hashes):
                    log(f"  looks like the previous shot: image {rec.get('nasa_id')}")
                    continue
                from PIL import Image
                with Image.open(local) as im:
                    w, h = im.size
                sha = media.sha256_file(local)
                pick = Pick(key, "image", url, 0.0, dur, rec.get("title", ""), record_sha256(rec), checks, str(local),
                            src_w=w, src_h=h, fit=status if line else "unchecked",
                            last_look=media.look_features(bands[-1]) if bands else None,
                            provenance_badge="CAMERA")
                dark = dim_skips < OPENING_DIM_SKIPS and shot_is_dim(bands)
                if status == "match" and not dark:
                    return take(pick, rec, verdict, url, str(local), sha, bands=bands)
                if status == "match":
                    dim_skips += 1
                    if fallback is None or fallback[0].fit != "match":
                        fallback = (pick, rec, verdict, str(local), sha, "nasa_images")
                    log(f"  dim image shot: {rec.get('nasa_id')} kept as fallback")
                    continue
                log(f"  does not fit the line: image {rec.get('nasa_id')}")
                if fallback is None:
                    fallback = (pick, rec, verdict, str(local), sha, "nasa_images")
    if fallback is not None:
        pick, rec, verdict, local, sha, src_name = fallback
        if pick.fit == "match":
            log(f"  no brighter shot among {query!r} results: using {rec.get('nasa_id') or rec.get('svs_id')}")
            return take(pick, rec, verdict, pick.url, local, sha, source=src_name)
        if allow_no_match:
            log(f"  NO MATCH for the line among {query!r} results: using {rec.get('nasa_id') or rec.get('svs_id')} "
                f"(safe, shows {query!r}, no hardware)")
            return take(pick, rec, verdict, pick.url, local, sha, source=src_name)
        if reserve is not None and "fb" not in reserve:
            reserve.update(fb=fallback, q=query)
    raise LookupError(f"no cleared footage for query {query!r}")


# 2026-12-18: a render spent 2 h on beats whose queries had 0-2 cleared records ('Venera 13', 'HD 189733b'): every
# candidate is downloaded and its frames judged before the next one. Below this many, `studio check` advises.
SCARCE_PICTURES = 4


def picture_supply(query: str, sources: list[str] | tuple[str, ...]) -> int:
    """Cleared records the render could start from for `query`: rights metadata only, no download, no frame check
    (an upper bound: the frame gate refuses more)."""
    n = 0
    if "nasa_svs" in sources:
        n += sum(assess_svs_record(it["record"]).cleared
                 for it in _retry(svs.search, query, vertical_first=True, limit=MAX_RECORDS_PER_QUERY))
    if "nasa_images" in sources:
        for media_type in ("video", "image"):
            n += sum(assess_nasa_record(it["record"]).cleared
                     for it in _retry(nasa.search, query, media_type)[:MAX_RECORDS_PER_QUERY])
    return n


def scarcity_advice(queries: list[str], sources: list[str] | tuple[str, ...], *, supply=picture_supply) -> list[str]:
    """Advice (never a refusal) for each footage query with fewer than SCARCE_PICTURES cleared records."""
    out = []
    for q in dict.fromkeys(q for q in queries if q):
        try:
            n = supply(q, sources)
        except Exception as exc:  # offline or the archive is down: say so, never guess
            out.append(f"PICTURES_NOT_MEASURED:footage {q!r}:{type(exc).__name__}: {str(exc)[:80]}")
            continue
        if n < SCARCE_PICTURES:
            out.append(f"PICTURES_SCARCE:footage {q!r}:{n} cleared records (fewer than {SCARCE_PICTURES}) | fix: "
                       "use a query the archive has more cleared pictures for; the render judges every frame and "
                       "may search for hours")
    return out


def nearest_first(queries: list[str], i: int) -> list[str]:
    """The Short's other footage queries for beat i: nearest beat first (the earlier one on a tie), each once, never
    beat i's own query."""
    out: list[str] = []
    for j in sorted((j for j in range(len(queries)) if j != i), key=lambda j: (abs(j - i), j)):
        if queries[j] != queries[i] and queries[j] not in out:
            out.append(queries[j])
    return out


def pick_shot(query: str, dur: float, *, log, **kw) -> tuple[Pick, str]:
    """_pick_shot, plus one log line with what the shot cost: model questions, answers reused from the cache, frames
    fetched, search passes and seconds (where a slow render's picture step goes)."""
    before, t0 = collections.Counter(STATS), time.monotonic()
    try:
        return _pick_shot(query, dur, log=log, **kw)
    finally:
        d = STATS - before
        log(f"  cost: {d['vision']} model questions, {d['cached']} reused, {d['fetched']} frames fetched, "
            f"{d['passes']} passes, {time.monotonic() - t0:.1f}s")


# 2026-12-18: one shot of a "hostile worlds" beat ('Venus surface') took 5,315 s: 728 model questions over 23 search
# passes, because when nothing fit the line the picker walked every other query of the Short before settling for the
# safe shot it had judged in the first minute. Past SHOT_BUDGET_SEC, with such a safe shot in hand, it settles for it;
# with none, the search ends at SHOT_HARD_CAP_SEC (the slowest good shot measured took 1,188 s: 93 frames fetched).
SHOT_BUDGET_SEC = 60.0   # 240 until 2026-12-18; a generated picture now stands in when nothing fits
SHOT_HARD_CAP_SEC = 1800.0


class _OutOfTime(Exception):
    pass


def _pick_shot(query: str, dur: float, *, ledger: Ledger, used: set[str], log, seen_hashes: list[int] | None = None,
               asset_counts: dict[str, int] | None = None, clock=time.monotonic, generate_missing: bool = False,
               generate_only: bool = False, **kw) -> tuple[Pick, str]:
    """_cascade within a time budget (SHOT_BUDGET_SEC, SHOT_HARD_CAP_SEC). `generate_missing` (the render sets it):
    a shot off the line, or none at all, is replaced by a generated picture (generated_pick). Off by default, so
    nothing but a render ever pays for a picture (2026-12-18: a test that left it on spent one real generation).
    `generate_only` (`studio render --generated`): every shot is a generated picture and the archive is searched only
    when one cannot be made (operator, 2026-12-18: "пусни ги през muapi")."""
    if generate_only and kw.get("line"):
        n = sum(k.startswith("generated:") for k in used)
        gen = generated_pick(kw["line"], query, dur, ledger=ledger, cache=kw["cache"], log=log, variant=n)
        if gen is not None and gen.asset_key not in used:
            used.add(gen.asset_key)
            if asset_counts is not None:
                asset_counts[gen.asset_key] = asset_counts.get(gen.asset_key, 0) + 1
            return gen, query
    t0, reserve = clock(), {}

    def out_of_time() -> bool:
        spent = clock() - t0
        return spent > SHOT_HARD_CAP_SEC or ("fb" in reserve and spent > SHOT_BUDGET_SEC)

    def attempt(q, d, **a):
        if out_of_time():
            raise _OutOfTime
        return pick_for_beat(q, d, stop=out_of_time, reserve=reserve, **a)

    def instead(pick: Pick | None, q: str) -> tuple[Pick, str]:
        """A generated picture in place of a shot that misses the line (or of none at all)."""
        line = kw.get("line")
        if not generate_missing or not line or (pick is not None and pick.fit != "no_match"):
            if pick is None:
                raise LookupError(f"no cleared footage for query {query!r}")
            return pick, q
        gen = generated_pick(line, query, dur, ledger=ledger, cache=kw["cache"], log=log)
        if gen is None:
            if pick is None:
                raise LookupError(f"no cleared footage for query {query!r}, and no picture could be generated")
            return pick, q
        if pick is not None:
            used.discard(pick.asset_key)
            if asset_counts is not None and asset_counts.get(pick.asset_key):
                asset_counts[pick.asset_key] -= 1
                if not asset_counts[pick.asset_key]:
                    del asset_counts[pick.asset_key]
        used.add(gen.asset_key)
        if asset_counts is not None:
            asset_counts[gen.asset_key] = asset_counts.get(gen.asset_key, 0) + 1
        return gen, query

    try:
        return instead(*_cascade(query, dur, attempt=attempt, ledger=ledger, used=used, log=log,
                                 seen_hashes=seen_hashes, asset_counts=asset_counts, **kw))
    except LookupError:
        return instead(None, query)
    except _OutOfTime:
        if "fb" not in reserve:
            return instead(None, query)
    pick, rec, verdict, local, sha, src = reserve["fb"]
    q = reserve["q"]
    log(f"  out of time ({clock() - t0:.0f}s): NO MATCH for the line, safe shot "
        f"{rec.get('nasa_id') or rec.get('svs_id')} from {q!r}")
    _remember(ledger, rec, verdict, pick.url, local, sha, source=src)
    used.add(pick.asset_key)
    if asset_counts is not None:
        asset_counts[pick.asset_key] = asset_counts.get(pick.asset_key, 0) + 1
    return instead(pick, q)


def generated_pick(line: str, subject: str, dur: float, *, ledger: Ledger, cache: Path, log,
                   variant: int = 0) -> Pick | None:
    """A picture generated for `line` (generate.py), judged by the same frame gate as archive footage; None when it
    cannot be made or the gate does not call it a match. Recorded in the ledger's assets like any other picture."""
    prompt = generate.prompt_for(line, subject, variant)
    try:
        local = generate.generate(prompt, Path(cache))
    except Exception as exc:
        log(f"  no picture generated: {str(exc)[:160]}")
        return None
    key = f"generated:{local.stem}"
    status, checks, bands = _frames_ok(str(local), 0.0, 0.0, line, subject, ledger=ledger, asset_key=key)
    if status != "match":
        log(f"  generated picture {local.stem} not used: frame gate says {status} ({checks[-1] if checks else ''})")
        return None
    from PIL import Image
    with Image.open(local) as im:
        w, h = im.size
    rec = {"source": "generated", "model": generate.MODEL, "prompt": prompt, "media_type": "image",
           "title": f"Artist’s impression: {subject}"}
    sha = media.sha256_file(local)
    ledger.record_asset({
        "asset_key": key, "source": "generated", "source_id": local.stem, "media_type": "image",
        "title": rec["title"], "record_json": json.dumps(rec, ensure_ascii=False), "record_sha256": record_sha256(rec),
        "verdict": "CLEARED", "reason": f"generated for this channel (Muapi {generate.MODEL})",
        "asset_url": f"muapi:{generate.MODEL}", "local_path": str(local), "file_sha256": sha, "checked_at": utc_now(),
    })
    log(f"  generated picture for the line: {local.stem} ({generate.MODEL})")
    return Pick(key, "image", f"muapi:{generate.MODEL}", 0.0, dur, rec["title"], record_sha256(rec), checks,
                str(local), src_w=w, src_h=h, fit="match",
                last_look=media.look_features(bands[-1]) if bands else None, provenance_badge=generate.BADGE)


def _cascade(query: str, dur: float, *, attempt, others: list[str], ledger: Ledger, used: set[str], cache: Path,
               rng: random.Random, log, line: str | None = None, previous: Any = None,
               opening: bool = False, sources: list[str] | tuple[str, ...] | None = None,
               seen_hashes: list[int] | None = None, max_asset_uses: int = 1,
               asset_counts: dict[str, int] | None = None, last_asset_key: str | None = None,
               shown: set[str] | frozenset[str] = frozenset()) -> tuple[Pick, str]:
    """(pick, the query it came from). Pass 1 strictly prefers unused assets (`used`). On 70s Shorts (`max_asset_uses=2`),
    if all unused assets across `query` and `others` are exhausted, Pass 2 allows a second non-consecutive shot of an
    asset used only once (`key != last_asset_key`), capping every asset to <= 2 appearances per 70s Short."""
    def _exhausted_set() -> set[str]:
        ex = {k for k, cnt in (asset_counts or {}).items() if cnt >= max_asset_uses}
        if last_asset_key:
            ex.add(last_asset_key)
        return ex

    def _record_pick(pick: Pick, q: str, borrowed: bool = False, second_use: bool = False) -> tuple[Pick, str]:
        used.add(pick.asset_key)
        if asset_counts is not None:
            asset_counts[pick.asset_key] = asset_counts.get(pick.asset_key, 0) + 1
        if second_use and asset_counts is not None:
            log(f"  70s second-use non-adjacent match from {q!r}: {pick.asset_key} (use #{asset_counts[pick.asset_key]})")
        elif borrowed:
            log(f"  shot borrowed from {q!r}: {pick.asset_key}")
        return pick, q

    # 1. Strictly prefer true `fit == "match"` shots first: own query unused -> own query 2nd non-adjacent use ->
    #    sibling queries unused -> sibling queries 2nd non-adjacent use.
    try:
        p = attempt(query, dur, ledger=ledger, used=used, cache=cache, rng=rng, log=log, line=line,
                          previous=previous, picked=used, opening=opening, sources=sources,
                          seen_hashes=seen_hashes, shown=shown, allow_no_match=False)
        return _record_pick(p, query)
    except LookupError:
        pass

    if max_asset_uses > 1 and asset_counts is not None:
        ex = _exhausted_set()
        try:
            p = attempt(query, dur, ledger=ledger, used=ex, cache=cache, rng=rng, log=log, line=line,
                              previous=previous, picked=ex, opening=opening, sources=sources,
                              seen_hashes=seen_hashes, shown=shown, allow_no_match=False)
            return _record_pick(p, query, second_use=True)
        except LookupError:
            pass

    for q in others:
        try:
            p = attempt(q, dur, ledger=ledger, used=used, cache=cache, rng=rng, log=log, line=line,
                              previous=previous, picked=used, opening=opening, sources=sources,
                              seen_hashes=seen_hashes, shown=shown, allow_no_match=False)
            return _record_pick(p, q, borrowed=True)
        except LookupError:
            log(f"  nothing unused matched for {q!r}")

    if max_asset_uses > 1 and asset_counts is not None:
        for q in others:
            ex = _exhausted_set()
            try:
                p = attempt(q, dur, ledger=ledger, used=ex, cache=cache, rng=rng, log=log, line=line,
                                  previous=previous, picked=ex, opening=opening, sources=sources,
                                  seen_hashes=seen_hashes, shown=shown, allow_no_match=False)
                return _record_pick(p, q, borrowed=True, second_use=True)
            except LookupError:
                continue

    # 2. Final safety fallback (`allow_no_match=True`) only if no query had a matching clip
    tries = [query] + list(others)
    for n, q in enumerate(tries):
        try:
            p = attempt(q, dur, ledger=ledger, used=used, cache=cache, rng=rng, log=log, line=line,
                              previous=previous, picked=used, opening=opening, sources=sources,
                              seen_hashes=seen_hashes, shown=shown, allow_no_match=True)
            return _record_pick(p, q, borrowed=(n > 0))
        except LookupError:
            continue
    if max_asset_uses > 1 and asset_counts is not None:
        for q in tries:
            ex = _exhausted_set()
            try:
                p = attempt(q, dur, ledger=ledger, used=ex, cache=cache, rng=rng, log=log, line=line,
                                  previous=previous, picked=ex, opening=opening, sources=sources,
                                  seen_hashes=seen_hashes, shown=shown, allow_no_match=True)
                return _record_pick(p, q, second_use=True)
            except LookupError:
                continue
    raise LookupError(f"no cleared footage for query {query!r} or the Short's other queries {others!r}")
