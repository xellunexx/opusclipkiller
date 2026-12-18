"""Final QC gate on the rendered MP4."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

from . import media

_ASS_TAG_RE = re.compile(r"\{[^}]*\}")
_VECTOR_CMD_RE = re.compile(r"^\s*m\s+-?\d+", re.I)


def burned_words(ass_path: Path) -> list[str]:
    """Extract spoken caption words in order from Layer 0 Dialogue lines of an ASS subtitle file."""
    from .assemble import HIGHLIGHT_RE

    words: list[str] = []
    for ln in ass_path.read_text(encoding="utf-8").splitlines():
        if not ln.startswith("Dialogue: 0,"):
            continue
        parts = ln.split(",", 9)
        if len(parts) < 10:
            continue
        raw = parts[9]
        m = HIGHLIGHT_RE.search(raw)
        if m:
            tok = _ASS_TAG_RE.sub("", m.group(1)).strip()
            if tok and not _VECTOR_CMD_RE.match(tok):
                words.append(tok)
            continue
        txt = _ASS_TAG_RE.sub("", raw).strip()
        if not txt or _VECTOR_CMD_RE.match(txt):
            continue
        words.extend(t for t in txt.split() if t)
    return words


def _ass_sec(ts: str) -> float | None:
    m = re.match(r"^\s*(\d+):(\d{2}):(\d{2})[.,](\d{1,3})\s*$", ts or "")
    if not m:
        return None
    h, mn, s, cs = m.groups()
    frac = int(cs) / (1000.0 if len(cs) == 3 else 100.0)
    return int(h) * 3600 + int(mn) * 60 + int(s) + frac


def caption_gaps(ass_path: Path, *, total_dur: float | None = None, max_gap_sec: float = 3.0) -> list[dict[str, float]]:
    """Return spans where Layer 0 spoken captions disappear for longer than `max_gap_sec` seconds."""
    spans: list[tuple[float, float]] = []
    for ln in ass_path.read_text(encoding="utf-8").splitlines():
        if not ln.startswith("Dialogue: 0,"):
            continue
        parts = ln.split(",", 9)
        if len(parts) < 10:
            continue
        txt = _ASS_TAG_RE.sub("", parts[9]).strip()
        if not txt or _VECTOR_CMD_RE.match(txt):
            continue
        s, e = _ass_sec(parts[1]), _ass_sec(parts[2])
        if s is not None and e is not None and e > s:
            spans.append((s, e))
    if not spans:
        return [{"start": 0.0, "end": round(total_dur or max_gap_sec, 3), "gap": round(total_dur or max_gap_sec, 3)}]
    spans.sort()
    merged: list[list[float]] = []
    for s, e in spans:
        if not merged or s > merged[-1][1] + 0.05:
            merged.append([s, e])
        else:
            merged[-1][1] = max(merged[-1][1], e)
    gaps: list[dict[str, float]] = []
    if merged[0][0] > max_gap_sec:
        gaps.append({"start": 0.0, "end": round(merged[0][0], 3), "gap": round(merged[0][0], 3)})
    for (_, e_prev), (s_next, _) in zip(merged, merged[1:]):
        if s_next - e_prev > max_gap_sec:
            gaps.append({"start": round(e_prev, 3), "end": round(s_next, 3), "gap": round(s_next - e_prev, 3)})
    if total_dur is not None and total_dur - merged[-1][1] > max_gap_sec:
        gaps.append({"start": round(merged[-1][1], 3), "end": round(total_dur, 3),
                     "gap": round(total_dur - merged[-1][1], 3)})
    return gaps


def loop_seam_check(final: Path) -> dict[str, Any]:
    """Compare first and last frames' visual similarity & luma delta across the Short's loop boundary."""
    dur = max(0.25, media.duration(final))
    a = media.look_features(media.video_band_jpeg(final, 0.03))
    try:
        b_jpg = media.video_band_jpeg(final, max(0.05, dur - 0.12))
    except RuntimeError:
        b_jpg = media.video_band_jpeg(final, max(0.05, dur - 0.25))
    b = media.look_features(b_jpg)
    corr, colour = media.look_similarity(a, b)
    luma_jump = abs(float(a.mean()) - float(b.mean()))
    return {"corr": round(corr, 3), "colour": round(colour, 3), "luma_jump": round(luma_jump, 2)}


def hero_frame_score(final: Path) -> dict[str, Any]:
    """Measure opening frame visual impact (mean luma, contrast std, Laplacian-like edge gradient energy)."""
    import numpy as np
    from PIL import Image

    jpeg = media.video_band_jpeg(final, 0.1)
    with Image.open(io.BytesIO(jpeg)) as im:
        g = np.asarray(im.convert("L"), dtype=np.float32) / 255.0
    grad = float(np.abs(np.diff(g, axis=1)).mean() + np.abs(np.diff(g, axis=0)).mean())
    return {"mean_luma": round(float(g.mean()), 3), "contrast_std": round(float(g.std()), 3),
            "edge_energy": round(grad, 4)}

MAX_SEC = 63.0
SHORTS_PLATFORM_MAX_SEC = 180.0   # YouTube's own Shorts limit
MIN_SEC = 15.0
LUFS_RANGE = (-16.5, -11.5)
# Audio must run with the video: no timestamp jump longer than this, and both streams the same length within
# AV_TOLERANCE_SEC. Good renders measured 2026-12-04: one ~0.09 s step near the end (loudnorm's flush), audio
# within 0.03 s of the video. The broken neutron-star mux had six ~3 s jumps.
MAX_AUDIO_GAP_SEC = 0.5
AV_TOLERANCE_SEC = 0.5


def _resolve_loudness(
    loudness: dict[str, Any] | tuple[float | None, float | None] | None,
    final: Path,
) -> tuple[float | None, float | None]:
    if isinstance(loudness, dict):
        return loudness.get("after"), loudness.get("true_peak")
    if loudness is not None:
        return loudness[0], loudness[1]
    return media.loudness_and_peak(final)


def check(path: Path, *, expected_audio_inputs: int = 1,
          audio_inputs: list[dict[str, Any]] | None = None,
          policy_path: Path | None = None,
          raw_video: Path | None = None,
          ass_path: Path | None = None,
          expected_words: list[str] | None = None,
          max_caption_gap: float | None = 3.0,
          loudness: dict[str, Any] | tuple[float | None, float | None] | None = None,
          max_sec: float = MAX_SEC) -> dict[str, Any]:
    info = media.probe(path)
    v = [s for s in info["streams"] if s["codec_type"] == "video"]
    a = [s for s in info["streams"] if s["codec_type"] == "audio"]
    dur = float(info["format"]["duration"])
    lufs, peak = _resolve_loudness(loudness, path)
    black_target = raw_video if (raw_video is not None and raw_video.is_file()) else path
    black = media.black_stretches(black_target)
    problems = []
    if len(v) != 1:
        problems.append(f"VIDEO_STREAMS:{len(v)}")
    else:
        vs = v[0]
        if (vs.get("width"), vs.get("height")) != (media.W, media.H):
            problems.append(f"RESOLUTION:{vs.get('width')}x{vs.get('height')}")
        if vs.get("r_frame_rate") != f"{media.FPS}/1":
            problems.append(f"FPS:{vs.get('r_frame_rate')}")
    if len(a) != 1:
        problems.append(f"AUDIO_STREAMS:{len(a)}")
    if len(a) == 1 and len(v) == 1:
        ad, vd = float(a[0].get("duration") or 0), float(v[0].get("duration") or 0)  # missing = 0: fails closed
        if abs(ad - vd) > AV_TOLERANCE_SEC:
            problems.append(f"AV_LENGTH:audio {ad:.2f}s vs video {vd:.2f}s")
        gaps = media.audio_pts_gaps(path, min_gap=MAX_AUDIO_GAP_SEC)
        if gaps:
            problems.append(f"AUDIO_GAPS:{len(gaps)} (first {gaps[0][0]:.2f}s -> {gaps[0][1]:.2f}s)")
    if audio_inputs is not None:
        if len(audio_inputs) != expected_audio_inputs:
            problems.append(f"AUDIO_INPUTS:{len(audio_inputs)} != expected {expected_audio_inputs}")
        from . import audio
        problems.extend(audio.validate_audio_inputs(audio_inputs, policy_path=policy_path))
    elif expected_audio_inputs != 1:
        problems.append(f"AUDIO_INPUTS:{expected_audio_inputs} (only the voice is allowed)")
    if not (MIN_SEC <= dur <= max_sec):
        problems.append(f"DURATION:{dur:.2f}s")
    if lufs is None or not (LUFS_RANGE[0] <= lufs <= LUFS_RANGE[1]):
        problems.append(f"LOUDNESS:{lufs}")
    if peak is None or peak > MAX_TRUE_PEAK_DB:
        problems.append(f"TRUE_PEAK:{peak} dBTP > {MAX_TRUE_PEAK_DB}")
    if black:
        problems.append(f"BLACK:{len(black)}")
    cap_max_gap = 0.0
    if ass_path is not None and ass_path.is_file() and expected_words is not None:
        bw = burned_words(ass_path)
        norm_b = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in bw if re.sub(r"[^a-z0-9]", "", w.lower())]
        norm_e = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in expected_words if re.sub(r"[^a-z0-9]", "", w.lower())]
        if norm_b != norm_e:
            problems.append(f"CAPTION_PARITY:{len(norm_b)} burned != {len(norm_e)} expected")
        if max_caption_gap is not None:
            cg = caption_gaps(ass_path, total_dur=dur, max_gap_sec=max_caption_gap)
            if cg:
                cap_max_gap = max(g["gap"] for g in cg)
                problems.append(f"CAPTION_GAP:{cap_max_gap:.2f}s > {max_caption_gap:.1f}s")
    return {"passed": not problems, "problems": problems, "duration": round(dur, 3), "lufs": lufs,
            "true_peak": peak, "black": black, "caption_max_gap": round(cap_max_gap, 3),
            "video": v[0].get("codec_name") if v else None, "audio": a[0].get("codec_name") if a else None}


# ---- mode_b picture and sound (review of 2026-12-04) -------------------------------------------------------------
MIN_SHARP_FRACTION = 0.60   # sharp picture must cover at least this share of the frame height, in every shot
MAX_TRUE_PEAK_DB = -1.0     # headroom: true peak at or under -1 dBTP
FRAME_TOL = 1.5 / media.FPS


def visual_holds(spans: list[list[float]], same_at_cut: list[bool]) -> list[float]:
    """Lengths of what a viewer sees as one picture: shots joined across every cut where the two sides look the
    same (same_at_cut[k] is the cut between shot k and shot k+1)."""
    holds, start = [], spans[0][0]
    for k, same in enumerate(same_at_cut):
        if not same:
            holds.append(spans[k][1] - start)
            start = spans[k + 1][0]
    holds.append(spans[-1][1] - start)
    return holds


LOOP_DEAD_TAIL_MAX_SEC = 0.25  # loop-ending experiment: silence after the voice breaks the seam into line 1


def dead_tail_problems(seam_silence_sec: float | None, *, arm: str | None) -> list[str]:
    """A loop Short's silence at the seam (voice tail + lead-in of line 1) stays short, so the open clause flows
    straight into line 1. The video's length is the voice's (assemble TAIL_SEC = 0), so the voice edges are the seam."""
    if arm != "loop" or seam_silence_sec is None:
        return []
    gap = float(seam_silence_sec)
    if gap <= LOOP_DEAD_TAIL_MAX_SEC:
        return []
    return [f"LOOP_DEAD_TAIL:{gap:.2f}s of silence at the seam, max {LOOP_DEAD_TAIL_MAX_SEC:.2f}s | fix: trim the "
            "voice's tail so the last clause runs into line 1"]


def mode_b_checks(work: Path, picks: list[dict[str, Any]], final: Path, *, max_shot: float,
                  allow_no_match: bool = False,
                  loudness: dict[str, Any] | tuple[float | None, float | None] | None = None,
                  ending_arm: str | None = None, seam_silence_sec: float | None = None) -> dict[str, Any]:
    """Measured gates for a mode_b render, on top of check():
    SHOT_TOO_LONG  a rendered segment is longer than max_shot (ffprobe of the segment files);
    VISUAL_HOLD    one picture runs on longer than max_shot across cuts (media.same_look of the sharp band just
                   before and after each cut in video_noaudio.mp4);
    SHARP_COVERAGE a shot shows sharp picture on less than MIN_SHARP_FRACTION of the height (media.sharp_coverage:
                   a test pattern of the shot's source size through the shot's own renderer);
    TRUE_PEAK      the final's true peak is over MAX_TRUE_PEAK_DB, or could not be measured."""
    problems: list[str] = []
    lens = [media.duration(work / p["segment"]) for p in picks]
    longest_shot = max(lens)
    # each shot's own limit: a long sentence is one shot, planned as such (assemble.sentence_shots, "max_hold")
    limits = [max(max_shot, float(p.get("max_hold") or max_shot)) for p in picks]
    over = [(n, lim) for n, lim in zip(lens, limits) if n > lim + FRAME_TOL]
    if over:
        n, lim = max(over)
        problems.append(f"SHOT_TOO_LONG:{n:.2f}s > {lim:.1f}s")
    spans = [p["span"] for p in picks]
    video = work / "video_noaudio.mp4"
    cuts = []
    for nxt in spans[1:]:
        t = nxt[0]
        a = media.look_features(media.video_band_jpeg(video, t - 0.07))
        b = media.look_features(media.video_band_jpeg(video, t + 0.04))
        corr, colour = media.look_similarity(a, b)
        cuts.append({"t": round(t, 3), "corr": round(corr, 2), "colour": round(colour, 2),
                     "same": corr >= media.SAME_LOOK_CORR and colour >= media.SAME_LOOK_COLOUR})
    same = [c["same"] for c in cuts]
    holds = visual_holds(spans, same)
    longest_hold = max(holds)
    # a run of same-look shots may last as long as the longest sentence-shot inside it, never longer
    run_limits, cur = [], limits[0]
    for k, s in enumerate(same):
        if s:
            cur = max(cur, limits[k + 1])
        else:
            run_limits.append(cur)
            cur = limits[k + 1]
    run_limits.append(cur)
    over_hold = [(h, lim) for h, lim in zip(holds, run_limits) if h > lim + FRAME_TOL]
    if over_hold:
        h, lim = max(over_hold)
        problems.append(f"VISUAL_HOLD:{h:.2f}s > {lim:.1f}s")
    seen: dict[tuple, float] = {}
    coverage = []
    for p in picks:
        key = (p["media_type"], int(p.get("src_w") or 0), int(p.get("src_h") or 0))
        if key not in seen:
            try:
                if key[0] == "video" and key[1] > 0 and key[2] > key[1]:
                    from . import assemble
                    seen[key] = assemble.sharp_coverage_vertical(key[1], key[2])
                else:
                    seen[key] = media.sharp_coverage(*key) if key[1] and key[2] else 0.0
            except Exception:  # fail closed
                seen[key] = 0.0
        coverage.append(round(seen[key], 3))
    lowest = min(coverage)
    if lowest < MIN_SHARP_FRACTION:
        problems.append(f"SHARP_COVERAGE:{lowest:.3f} < {MIN_SHARP_FRACTION}")
    if not allow_no_match:
        for k, p in enumerate(picks):
            if p.get("fit") == "no_match":
                problems.append(f"FOOTAGE_NO_MATCH:{p.get('asset_key', k)}")
    lufs, peak = _resolve_loudness(loudness, final)
    if peak is None or peak > MAX_TRUE_PEAK_DB:
        problems.append(f"TRUE_PEAK:{peak} dBTP > {MAX_TRUE_PEAK_DB}")
    if final.is_file():
        problems += dead_tail_problems(seam_silence_sec, arm=ending_arm)
    seam = loop_seam_check(final) if final.is_file() else None
    hero = hero_frame_score(final) if final.is_file() else None
    return {"problems": problems, "shot_lengths": [round(x, 3) for x in lens], "longest_shot": round(longest_shot, 3),
            "cuts": cuts, "longest_hold": round(longest_hold, 3), "sharp_fraction": coverage,
            "lowest_sharp_fraction": lowest, "lufs": lufs, "true_peak": peak,
            "loop_seam": seam, "hero_frame": hero}


def ladder_checks(work: Path, final: Path, frames: int, *, max_hold: float,
                  loudness: dict[str, Any] | tuple[float | None, float | None] | None = None) -> dict[str, Any]:
    """Measured gates for a zoom-out ladder (studio.ladder), in place of mode_b_checks: one continuous drawn picture
    has no shots to time and no source footage whose sharpness could be lost.
    LADDER_FRAMES  video_noaudio.mp4 does not hold the planned number of frames (the drawing stopped early);
    LADDER_HOLD    the picture looks the same for longer than max_hold (ladder.hold_seconds: frames of the rendered
                   video compared with the measure VISUAL_HOLD uses), i.e. the zoom-out froze;
    TRUE_PEAK      the final's true peak is over MAX_TRUE_PEAK_DB, or could not be measured."""
    from . import ladder

    problems: list[str] = []
    video = work / "video_noaudio.mp4"
    got = media.frame_count(media.duration(video))
    if got != frames:
        problems.append(f"LADDER_FRAMES:{got} rendered, {frames} planned")
    hold = ladder.hold_seconds(video, frames / media.FPS)      # sampled only as far as the file runs
    if hold["longest_hold"] > max_hold:
        problems.append(f"LADDER_HOLD:{hold['longest_hold']:.2f}s from {hold['from']:.1f}s > {max_hold:.1f}s")
    lufs, peak = _resolve_loudness(loudness, final)
    if peak is None or peak > MAX_TRUE_PEAK_DB:
        problems.append(f"TRUE_PEAK:{peak} dBTP > {MAX_TRUE_PEAK_DB}")
    return {"problems": problems, "frames": got, "frames_planned": frames, "hold": hold, "lufs": lufs,
            "true_peak": peak}


def wcag_contrast(fg_rgb: tuple[int, int, int], bg_rgb: tuple[int, int, int]) -> float:
    """WCAG 2.1 contrast ratio between two 8-bit sRGB colors (1.0 .. 21.0)."""
    def _lum(rgb: tuple[int, int, int]) -> float:
        ch = []
        for v in rgb:
            s = max(0.0, min(1.0, v / 255.0))
            ch.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]

    l1, l2 = _lum(fg_rgb), _lum(bg_rgb)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def voice_word_audit(
    wav_path: Path,
    words: list[dict[str, Any]],
    *,
    silence_dbfs: float = -50.0,
    max_jump_db: float = 12.0,
    block_sec: float = 0.10,
) -> dict[str, Any]:
    """100ms block RMS dBFS audit over `wav_path` catching silent aligned words & abrupt level jumps."""
    import numpy as np
    import soundfile as sf

    data, sr = sf.read(str(wav_path), always_2d=True)
    mono = data.mean(axis=1).astype(np.float64)
    hop = max(1, int(round(sr * block_sec)))
    blocks_db: list[float] = []
    for pos in range(0, max(1, len(mono)), hop):
        seg = mono[pos:pos + hop]
        rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
        blocks_db.append(round(float(20.0 * np.log10(max(rms, 1e-9))), 2))

    silent_words: list[dict[str, Any]] = []
    for k, w in enumerate(words):
        s0, s1 = float(w.get("start", 0.0)), float(w.get("end", 0.0))
        if s1 - s0 < 0.06:   # a forced aligner's placeholder span, no measurement: hear the room the word can take
            lo = float(words[k - 1].get("end", s0)) if k else 0.0
            hi = float(words[k + 1].get("start", s1)) if k + 1 < len(words) else len(mono) / sr
            s0, s1 = min(lo, s0), max(hi, s1)
        i0 = max(0, int(s0 * sr))
        i1 = min(len(mono), max(i0 + 1, int(s1 * sr)))
        seg = mono[i0:i1]
        rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
        db = float(20.0 * np.log10(max(rms, 1e-9)))
        if db < silence_dbfs:
            silent_words.append({"word": w.get("word", ""), "start": round(s0, 3), "db": round(db, 1)})

    jumps: list[dict[str, Any]] = []
    for i in range(1, len(blocks_db)):
        if blocks_db[i - 1] > -45.0 and blocks_db[i] > -45.0:
            diff = abs(blocks_db[i] - blocks_db[i - 1])
            if diff > max_jump_db:
                jumps.append({"at": round(i * block_sec, 2), "delta_db": round(diff, 1)})

    return {
        "blocks": len(blocks_db),
        "silent_words": silent_words,
        "silent_word_count": len(silent_words),
        "level_jumps": jumps,
        "level_jump_count": len(jumps),
    }


def motion_audit(video_path: Path, *, step: float = 0.5, sample_w: int = 160) -> dict[str, Any]:
    """Camera-compensated motion audit separating global camera pan from central local subject change."""
    import subprocess
    import numpy as np

    info = media.probe(video_path)
    vs = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    if not vs or not vs.get("width") or not vs.get("height"):
        return {"frames": 0, "camera_only_frames": 0, "freeze_stretches": [], "mean_local_motion": 0.0}
    h = max(16, int(round(sample_w * int(vs["height"]) / int(vs["width"]) / 2)) * 2)
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(video_path),
        "-vf", f"fps={1.0 / step:.4f},scale={sample_w}:{h},format=gray",
        "-f", "rawvideo", "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    if proc.returncode != 0:
        return {"frames": 0, "camera_only_frames": 0,
                "freeze_stretches": [{"from": 0.0, "sec": 99.0, "error": "ffmpeg_failed"}],
                "mean_local_motion": 0.0}
    raw = proc.stdout
    frame_bytes = sample_w * h
    n = len(raw) // frame_bytes if frame_bytes else 0
    if n < 2:
        return {"frames": n, "camera_only_frames": 0, "freeze_stretches": [], "mean_local_motion": 0.0}
    arr = np.frombuffer(raw[:n * frame_bytes], dtype=np.uint8).reshape(n, h, sample_w).astype(np.float32)

    y0, y1 = int(h * 0.28), int(h * 0.72)
    x0, x1 = int(sample_w * 0.28), int(sample_w * 0.72)
    ring_mask = np.ones((h, sample_w), dtype=bool)
    ring_mask[y0:y1, x0:x1] = False

    local_changes: list[float] = []
    cam_only = 0
    freeze_stretches: list[dict[str, float]] = []
    freeze_start: float | None = None
    for k in range(1, n):
        a, b = arr[k - 1], arr[k]
        best_dx, best_dy, best_err = 0, 0, float("inf")
        for dy in range(-4, 5, 2):
            for dx in range(-4, 5, 2):
                pa = a[max(0, -dy):h - max(0, dy), max(0, -dx):sample_w - max(0, dx)]
                pb = b[max(0, dy):h - max(0, -dy), max(0, dx):sample_w - max(0, -dx)]
                rm = ring_mask[max(0, -dy):h - max(0, dy), max(0, -dx):sample_w - max(0, dx)]
                err = float(np.mean(np.abs(pa[rm] - pb[rm]))) if rm.any() else 0.0
                if err < best_err:
                    best_err, best_dx, best_dy = err, dx, dy
        pa_c = a[y0:y1, x0:x1]
        sy0 = max(0, min(h - (y1 - y0), y0 + best_dy))
        sx0 = max(0, min(sample_w - (x1 - x0), x0 + best_dx))
        pb_c = b[sy0:sy0 + (y1 - y0), sx0:sx0 + (x1 - x0)]
        loc = float(np.mean(np.abs(pa_c - pb_c)))
        local_changes.append(loc)
        global_diff = float(np.mean(np.abs(a - b)))
        if global_diff > 1.2 and loc < 0.75:
            cam_only += 1
        if loc < 0.55 and global_diff < 0.8:
            if freeze_start is None:
                freeze_start = (k - 1) * step
        elif freeze_start is not None:
            dur_f = k * step - freeze_start
            if dur_f >= 2.0:
                freeze_stretches.append({"from": round(freeze_start, 2), "sec": round(dur_f, 2)})
            freeze_start = None
    if freeze_start is not None and (n * step - freeze_start) >= 2.0:
        freeze_stretches.append({"from": round(freeze_start, 2), "sec": round(n * step - freeze_start, 2)})

    return {
        "frames": n,
        "camera_only_frames": cam_only,
        "camera_only_ratio": round(cam_only / max(1, n - 1), 3),
        "freeze_stretches": freeze_stretches,
        "mean_local_motion": round(float(np.mean(local_changes)) if local_changes else 0.0, 2),
    }


def _box_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area_a = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / min(area_a, area_b)


def hud_layout_audit(painter: Any, *, edge_pad: float = 14.0, overlap_limit: float = 0.32) -> dict[str, Any]:
    """Deterministic text bounding-box, viewport clipping, Shorts right-rail check, overlap, and contrast audit."""
    from PIL import Image, ImageDraw, ImageFont
    from . import ladder, layout

    tl = painter.tl
    times = {0.5, max(0.5, tl.end - 0.5)}
    for m in tl.moves:
        times.add(min(tl.end - 0.05, float(m["end"]) + 0.3))
    for h in tl.hits:
        times.add(min(tl.end - 0.05, float(h) + 0.3))
    draw = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    fonts = {name: {} for name in ladder.FONTS}
    right_rail = float(layout.SHORTS_9_16.safe_chrome.x1)
    clips: list[dict[str, Any]] = []
    overlaps: list[dict[str, Any]] = []
    low_contrast: list[dict[str, Any]] = []

    for t in sorted(times):
        st = painter.state(t)
        boxes: list[tuple[str, tuple[float, float, float, float]]] = []
        for layer_name in ("over", "hud"):
            for op in st.get(layer_name, []):
                if op.get("op") != "text" or op.get("a", 0) < 40:
                    continue
                fname = op["font"]
                sz = int(op["size"])
                if sz not in fonts[fname]:
                    fonts[fname][sz] = ImageFont.truetype(str(ladder.FONTS[fname]), sz)
                font = fonts[fname][sz]
                l, top, r, bot = draw.textbbox((0, 0), op["s"], font=font)
                tw, th = r - l, bot - top
                cx, cy = float(op["xy"][0]), float(op["xy"][1])
                box = (cx - tw / 2.0, cy - th / 2.0, cx + tw / 2.0, cy + th / 2.0)
                if (box[0] < -20.0 or box[2] > ladder.W_PX + 20.0 or box[1] < -20.0 or box[3] > ladder.H_PX + 20.0
                        or box[2] > right_rail + 20.0):
                    clips.append({"t": round(t, 2), "text": op["s"], "box": [round(v, 1) for v in box],
                                  **({"right_rail": True} if box[2] > right_rail + 20.0 else {})})
                elif box[0] < edge_pad or box[2] > min(ladder.W_PX - edge_pad, right_rail):
                    clips.append({"t": round(t, 2), "text": op["s"], "margin_only": True,
                                  "box": [round(v, 1) for v in box]})
                rgb = tuple(int(c) for c in op.get("rgb", (255, 255, 255)))
                cr = wcag_contrast(rgb, (4, 6, 14))
                if cr < 4.5:
                    low_contrast.append({"t": round(t, 2), "text": op["s"], "ratio": cr})
                for prev_s, prev_box in boxes:
                    ov = _box_overlap(box, prev_box)
                    if ov > overlap_limit:
                        overlaps.append({"t": round(t, 2), "a": op["s"], "b": prev_s, "overlap": round(ov, 2)})
                boxes.append((op["s"], box))

    hard_clips = [c for c in clips if not c.get("margin_only")]
    return {
        "samples": len(times),
        "clips": clips,
        "hard_clip_count": len(hard_clips),
        "right_rail_count": sum(1 for c in clips if c.get("right_rail")),
        "overlaps": overlaps,
        "overlap_count": len(overlaps),
        "low_contrast": low_contrast,
    }


def flash_safety_audit(
    video_path: Path,
    *,
    sample_fps: int = 15,
    max_flashes_per_sec: int = 3,
    swing_threshold: float = 0.10,
    area_fraction: float = 0.25,
) -> dict[str, Any]:
    """WCAG 2.3.1 general flash gate: refuse >3 opposing luminance transitions (>10% across >=25% pixels) per 1.0s."""
    import subprocess
    import numpy as np

    info = media.probe(video_path)
    vs = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    if not vs or not vs.get("width") or not vs.get("height"):
        return {"passed": True, "max_flashes_in_1s": 0, "flash_times": []}
    w = 160
    h = max(16, int(round(w * int(vs["height"]) / int(vs["width"]) / 2)) * 2)
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(video_path),
        "-vf", f"fps={sample_fps},scale={w}:{h},format=gray",
        "-f", "rawvideo", "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    if proc.returncode != 0:
        return {"passed": False, "error": "ffmpeg_failed", "max_flashes_in_1s": 0, "flash_times": []}
    raw = proc.stdout
    fb = w * h
    n = len(raw) // fb if fb else 0
    if n < 3:
        return {"passed": True, "max_flashes_in_1s": 0, "flash_times": []}
    arr = np.frombuffer(raw[: n * fb], dtype=np.uint8).reshape(n, h, w).astype(np.float32)
    amp = swing_threshold * 255.0

    last_pol = 0
    flash_times: list[float] = []
    for k in range(1, n):
        diff = arr[k] - arr[k - 1]
        up_frac = float(np.mean(diff >= amp))
        dn_frac = float(np.mean(diff <= -amp))
        pol = 1 if up_frac >= area_fraction else (-1 if dn_frac >= area_fraction else 0)
        if pol != 0:
            if last_pol != 0 and pol != last_pol:
                flash_times.append(round(k / float(sample_fps), 3))
            last_pol = pol

    max_in_1s = 0
    left = 0
    for right, t in enumerate(flash_times):
        while t - flash_times[left] > 1.0:
            left += 1
        cnt = right - left + 1
        if cnt > max_in_1s:
            max_in_1s = cnt
    return {
        "passed": max_in_1s <= max_flashes_per_sec,
        "max_flashes_in_1s": max_in_1s,
        "limit": max_flashes_per_sec,
        "flash_times": flash_times,
    }
