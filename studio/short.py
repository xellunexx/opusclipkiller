"""Universal kinetic Shorts render core: declarative `story.json` -> HyperFrames 0.10.44 + `studio.mixer`.

Replaces one-off `render_*.py` scripts. Every timing cue is a word anchor resolved from the real Kokoro
`voice_film()` timestamps (`Clock`), so editing narration in the War Room never desyncs picture or SFX.

Usage:
    python -m studio.short path/to/story.json
    # or from code: render_story(Path("story.json"))
"""
from __future__ import annotations

import datetime
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image

from . import audio, hf, mixer
from .config import DATA, channel
from .drawn.clock import Clock
from .drawn.make import voice_film

FPS = 30
W_PX, H_PX = 1080, 1920
SHORT_DIR = Path(__file__).with_name("hf") / "short"
FONTS = {
    "display": Path(r"C:\Windows\Fonts\ariblk.ttf"),
    "bold": Path(r"C:\Windows\Fonts\segoeuib.ttf"),
    "body": Path(r"C:\Windows\Fonts\segoeui.ttf"),
}
ALLOWED_LAYOUTS = {"plate_full", "plate_card", "scale_exact", "mini_compare", "orbit_counter", "calendar_blast", "quote_card", "title"}
ALLOWED_TRANSITIONS = {"cut", "whip_up", "whip_left", "zoom_through", "blackout_snap", "flash_bloom"}


class ShortError(RuntimeError):
    pass


def _resolve_anchor(expr: Any, lines: list[str], line_starts: list[float], clk: Clock, *, fallback: float = 0.0) -> float:
    """Resolve `line:N`, `line:N+0.25`, `word:<phrase>`, or numeric fallback into seconds."""
    if isinstance(expr, (int, float)):
        return max(0.0, float(expr))
    if not isinstance(expr, str) or not expr.strip():
        return fallback
    s = expr.strip()
    offset = 0.0
    if "+" in s and not s.startswith("+"):
        head, tail = s.rsplit("+", 1)
        try:
            offset = float(tail)
            s = head.strip()
        except ValueError:
            pass
    elif s.count("-") == 1 and s.startswith(("line:", "word:")):
        head, tail = s.rsplit("-", 1)
        try:
            offset = -float(tail)
            s = head.strip()
        except ValueError:
            pass
    if s.startswith("line:"):
        idx = int(s[5:])
        idx = max(0, min(len(line_starts) - 1, idx))
        return max(0.0, line_starts[idx] + offset)
    if s.startswith("word:"):
        phrase = s[5:].strip()
        try:
            return max(0.0, float(clk.at(phrase)) + offset)
        except Exception:
            return max(0.0, fallback + offset)
    return fallback


def _load_lines(story: dict[str, Any], room_id: str | None) -> list[str]:
    if room_id:
        sp = DATA / "rooms" / room_id / "state.json"
        if sp.is_file():
            try:
                lines = (json.loads(sp.read_text(encoding="utf-8-sig")).get("consolidated_script") or {}).get("lines")
                if isinstance(lines, list) and len(lines) >= 3:
                    return [str(x).strip() for x in lines if str(x).strip()]
            except Exception:
                pass
    lines = story.get("narration") or []
    if not isinstance(lines, list) or not lines:
        raise ShortError("story.json requires non-empty `narration` list (or live War Room lines)")
    return [str(x).strip() for x in lines if str(x).strip()]


def _prepare_plate(src: Path, dst: Path, crop: list[int] | None = None, max_side: int = 2048) -> tuple[int, int]:
    """Copy/crop/cap a plate image for fast deterministic headless-Chrome texture upload."""
    if not src.is_file():
        raise ShortError(f"missing asset plate: {src}")
    im = Image.open(src)
    im = im.convert("RGBA" if src.suffix.lower() == ".png" else "RGB")
    if crop and len(crop) == 4:
        im = im.crop((int(crop[0]), int(crop[1]), int(crop[2]), int(crop[3])))
    w, h = im.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.Resampling.LANCZOS)
    if im.mode == "RGBA":
        im.save(dst, format="PNG")
    else:
        im.save(dst, format="JPEG", quality=92, subsampling=0)
    return im.size


def _build_chunks(words: list[dict[str, Any]], max_words: int = 3, max_chars: int = 20) -> list[dict[str, Any]]:
    """Group Kokoro word timestamps into punchy single-line foveal chunks with per-word timing."""
    chunks: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []
    for w in words:
        tok = str(w["word"]).strip()
        if not tok:
            continue
        gap = (float(w["start"]) - float(cur[-1]["e"])) if cur else 0.0
        cur_chars = sum(len(x["w"]) + 1 for x in cur)
        flush = bool(cur) and (
            len(cur) >= max_words
            or cur_chars + len(tok) > max_chars
            or gap >= 0.28
            or cur[-1]["w"].endswith((".", "?", "!", "—", ","))
        )
        if flush:
            chunks.append({"t0": round(cur[0]["s"], 3), "t1": round(cur[-1]["e"] + 0.06, 3), "words": cur})
            cur = []
        cur.append({"w": tok, "s": round(float(w["start"]), 3), "e": round(float(w["end"]), 3)})
    if cur:
        chunks.append({"t0": round(cur[0]["s"], 3), "t1": round(cur[-1]["e"] + 0.14, 3), "words": cur})
    # Ensure zero overlap between consecutive chunks
    for a, b in zip(chunks, chunks[1:]):
        if a["t1"] > b["t0"]:
            a["t1"] = round(max(a["t0"] + 0.05, b["t0"] - 0.01), 3)
    return chunks


def _pad_wav(in_wav: Path, out_wav: Path, target_sec: float) -> None:
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(in_wav),
        "-af", f"apad=whole_dur={target_sec:.6f}",
        "-t", f"{target_sec:.6f}",
        str(out_wav),
    ], check=True)


def _ffprobe_info(path: Path) -> tuple[int, int, int, float]:
    cp = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,nb_frames,width,height,duration",
        "-of", "json", str(path),
    ], capture_output=True, text=True, check=True)
    streams = json.loads(cp.stdout).get("streams", [])
    v = next(s for s in streams if s["codec_type"] == "video")
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    vd = float(v.get("duration") or 0.0)
    ad = float(a.get("duration") or vd) if a else vd
    return int(v.get("nb_frames") or 0), int(v["width"]), int(v["height"]), abs(vd - ad)


def _append_room_event(room_id: str | None, who: str, msg: str) -> None:
    if not room_id:
        return
    rdir = DATA / "rooms" / room_id
    rdir.mkdir(parents=True, exist_ok=True)
    with (rdir / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": datetime.datetime.now().strftime("%H:%M:%S"), "who": who, "msg": msg}, ensure_ascii=False) + "\n")


def render_story(story_path: Path, *, out_dir: Path | None = None, log=print) -> dict[str, Any]:
    t0 = time.perf_counter()
    probs = hf.problems()
    if probs:
        raise ShortError("; ".join(probs))

    story_path = Path(story_path).resolve()
    story = json.loads(story_path.read_text(encoding="utf-8"))
    base_dir = story_path.parent
    room_id: str | None = story.get("room_id")
    ch_name: str = story.get("channel") or "mode_b"
    fps = int(story.get("fps") or FPS)
    width, height = int(story.get("width") or W_PX), int(story.get("height") or H_PX)
    end_pad = float(story.get("end_pad_sec") or 1.45)
    seed = int(story.get("seed") or 2026)

    work = Path(out_dir).resolve() if out_dir else base_dir / (story.get("work_dir") or f"out_{story['id']}")
    proj = work / "hf_proj"
    if proj.exists():
        shutil.rmtree(proj)
    (proj / "lib").mkdir(parents=True)
    (proj / "assets" / "fonts").mkdir(parents=True)
    (proj / "assets" / "plates").mkdir(parents=True)

    # 1. Voice with Kokoro (exact word timestamps)
    lines = _load_lines(story, room_id)
    ch = channel(ch_name)
    log(f"[1/5] Voicing {len(lines)} lines with Kokoro ({ch_name})...", flush=True)
    words = voice_film(lines, work, ch)
    clk = Clock(words)

    # Map each narration line to its real start time via prefix match with safe sequential cursor
    line_starts: list[float] = []
    w_idx = 0
    for li, ln in enumerate(lines):
        toks = [t for t in ln.replace("—", " ").split() if t]
        first_clean = "".join(c for c in toks[0].lower() if c.isalnum()) if toks else ""
        found = None
        for k in range(w_idx, min(len(words), w_idx + 12)):
            wc = "".join(c for c in str(words[k]["word"]).lower() if c.isalnum())
            if first_clean and (wc == first_clean or wc.startswith(first_clean[:4])):
                found = k
                break
        if found is None:
            found = min(len(words) - 1, w_idx)
        line_starts.append(float(words[found]["start"]))
        w_idx = min(len(words) - 1, found + max(1, len(toks) - 1))

    vo_end = float(words[-1]["end"])
    total_frames = int(math.ceil((vo_end + end_pad) * fps))
    dur = total_frames / float(fps)
    log(f"  VO end={vo_end:.2f}s | total={dur:.2f}s ({total_frames} frames @ {fps}fps)", flush=True)

    # 2. Prepare verified plates & copy runtime libs/fonts
    asset_map: dict[str, str] = {}
    asset_sizes: dict[str, list[int]] = {}
    for aid, spec in (story.get("assets") or {}).items():
        raw_p = Path(spec["src"])
        if not raw_p.is_absolute():
            raw_p = base_dir / raw_p
        ext = ".png" if raw_p.suffix.lower() == ".png" else ".jpg"
        rel = f"assets/plates/{aid}{ext}"
        sz = _prepare_plate(raw_p, proj / rel, crop=spec.get("crop"), max_side=int(spec.get("max_side") or 2048))
        asset_map[aid] = rel
        asset_sizes[aid] = [sz[0], sz[1]]

    shutil.copyfile(SHORT_DIR / "short.js", proj / "short.js")
    shutil.copyfile(hf.MODULES / hf.LIBS["gsap.min.js"], proj / "lib" / "gsap.min.js")
    for fk, fp in FONTS.items():
        shutil.copyfile(fp, proj / "assets" / "fonts" / f"{fk}.ttf")

    # 3. Resolve scenes + transitions + SFX cues from real word clock
    raw_scenes = story.get("scenes") or []
    if not raw_scenes:
        raise ShortError("story.json requires non-empty `scenes` list")

    scenes_out: list[dict[str, Any]] = []
    for i, sc in enumerate(raw_scenes):
        layout = sc.get("layout") or "plate_card"
        if layout not in ALLOWED_LAYOUTS:
            raise ShortError(f"unknown layout {layout!r} in scene {sc.get('id')}")
        tr = sc.get("transition") or ("cut" if i == 0 else "whip_up")
        if tr not in ALLOWED_TRANSITIONS:
            raise ShortError(f"unknown transition {tr!r} in scene {sc.get('id')}")
        t_start = 0.0 if i == 0 else _resolve_anchor(sc.get("at"), lines, line_starts, clk, fallback=dur * i / len(raw_scenes))
        scenes_out.append({
            **sc,
            "layout": layout,
            "transition": tr,
            "t0": round(t_start, 3),
        })
    # Clamp strictly increasing scene windows
    for i in range(len(scenes_out)):
        t_next = scenes_out[i + 1]["t0"] if i + 1 < len(scenes_out) else dur
        if t_next <= scenes_out[i]["t0"] + 0.2:
            t_next = min(dur, scenes_out[i]["t0"] + 0.25)
            if i + 1 < len(scenes_out):
                scenes_out[i + 1]["t0"] = round(t_next, 3)
        scenes_out[i]["t1"] = round(t_next, 3)
        # Resolve optional internal trigger timestamps (e.g. `hit_at`)
        if "hit_at" in scenes_out[i]:
            scenes_out[i]["hit_t"] = round(_resolve_anchor(scenes_out[i]["hit_at"], lines, line_starts, clk, fallback=scenes_out[i]["t0"] + 0.6), 3)

    audio_cfg = story.get("audio") or {}
    twist_t = _resolve_anchor(audio_cfg.get("twist_at"), lines, line_starts, clk, fallback=-1.0) if audio_cfg.get("twist_at") else None
    climax_t = _resolve_anchor(audio_cfg.get("climax_at"), lines, line_starts, clk, fallback=-1.0) if audio_cfg.get("climax_at") else None
    twist_idx = None
    climax_idx = None
    if twist_t is not None and twist_t > 0:
        twist_idx = min(range(len(scenes_out)), key=lambda k: abs(scenes_out[k]["t0"] - twist_t))
    if climax_t is not None and climax_t > 0:
        climax_idx = min(range(len(scenes_out)), key=lambda k: abs(scenes_out[k]["t0"] - climax_t))

    chunks = _build_chunks(words, max_words=3, max_chars=16)
    env = hf._extract_audio_env(work / "vo.wav", total_frames, fps)

    timeline = {
        "id": story["id"],
        "W": width,
        "H": height,
        "fps": fps,
        "frames": total_frames,
        "duration": round(dur, 6),
        "seed": seed,
        "vo_end": round(vo_end, 3),
        "twist_t": round(twist_t, 3) if twist_t is not None else None,
        "climax_t": round(climax_t, 3) if climax_t is not None else None,
        "assets": asset_map,
        "asset_sizes": asset_sizes,
        "scenes": scenes_out,
        "captions": chunks,
        "highlights": [str(x).lower() for x in (story.get("highlights") or [])],
        "accent": story.get("accent") or "#FFAE33",
        "accent2": story.get("accent2") or "#38BDF8",
        "bg_style": story.get("bg_style") or "space",
        "audio_env": env,
    }
    (proj / "data.js").write_text("window.STORY = " + json.dumps(timeline, separators=(",", ":"), ensure_ascii=True) + ";\n", encoding="utf-8")

    page = (SHORT_DIR / "index.html").read_text(encoding="utf-8")
    page = page.replace("__DURATION__", f"{dur:.6f}").replace("__WIDTH__", str(width)).replace("__HEIGHT__", str(height))
    (proj / "index.html").write_text(page, encoding="utf-8")

    # 4. Render H.264 directly at final quality (CRF 20 -> crisp gradients, zero double-encode loss, ~14-22 MB!)
    log(f"[2/5] Rendering {total_frames} frames via HyperFrames {hf.pinned_version()} (CRF 20)...", flush=True)
    pic_mp4 = work / "picture.mp4"
    if pic_mp4.exists():
        pic_mp4.unlink()
    cmd = ["node", str(hf.CLI), "render", str(proj), "-o", str(pic_mp4), "-f", str(fps), "--crf", "20", "--quiet", "--no-best-effort"]
    hf_env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
    log_path = proj / "hyperframes.log"
    with log_path.open("wb") as sink:
        proc = subprocess.Popen(cmd, cwd=proj, env=hf_env, stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT)
        try:
            rc = proc.wait(timeout=max(600.0, 120.0 + 3.0 * total_frames))
        except BaseException:
            hf._stop(proc)
            raise
    if rc != 0 or not pic_mp4.is_file():
        tail = " ".join(log_path.read_text(encoding="utf-8", errors="replace").split())[-600:]
        raise ShortError(f"HYPERFRAMES_RENDER failed (exit {rc}): {tail}")
    r_sec = round(time.perf_counter() - t0, 1)
    log(f"  HyperFrames done in {r_sec}s!", flush=True)

    # 5. Master broadcast audio via studio.mixer (48kHz vocal chain + ducked bed + twist blackout + real SFX!)
    log("[3/5] Mastering broadcast audio via studio.mixer (SFX + ducking + 230ms twist blackout)...", flush=True)
    vo_padded = work / "vo_padded.wav"
    _pad_wav(work / "vo.wav", vo_padded, dur)

    spans = [(s["t0"], s["t1"]) for s in scenes_out]
    pops = [s["hit_t"] for s in scenes_out if "hit_t" in s]
    cues = mixer.plan_cues(spans, twist=twist_idx, climax=climax_idx, pops=pops, documentary=bool(audio_cfg.get("documentary", False)))
    # Add explicit author SFX cues (word-anchored) guarded against silent blackout windows & min gap
    blackouts: list[tuple[float, float]] = []
    if twist_t is not None and twist_t >= 0.5:
        blackouts.append((twist_t - mixer.TWIST_DROPOUT_PRE_SEC, twist_t - mixer.TWIST_DROPOUT_END_SEC))
    if climax_t is not None and climax_t >= 0.5:
        blackouts.append((climax_t - mixer.CLIMAX_DROPOUT_PRE_SEC, climax_t - mixer.TWIST_DROPOUT_END_SEC))
    for ec in (audio_cfg.get("extra_cues") or []):
        et = max(0.0, _resolve_anchor(ec.get("at"), lines, line_starts, clk, fallback=0.0) + float(ec.get("offset_sec") or 0.0))
        if any(b0 <= et <= b1 for b0, b1 in blackouts):
            continue
        if any(abs(c.t - et) < mixer.MIN_CUE_GAP_SEC and c.id == ec["id"] for c in cues):
            continue
        cues.append(mixer.Cue(str(ec["id"]), et,
                              float(ec.get("gain_db", mixer.GAINS_DB.get(ec["id"], -11.0))), str(ec.get("why") or "story")))
    cues.sort(key=lambda c: (c.t, c.id))

    bed_mood = audio_cfg.get("mood") or "cosmic"
    bed = audio.select_track(bed_mood, seed=story["id"])
    lift_spans = mixer.lift_spans(words, dur, min_gap=mixer.LIFT_MIN_GAP_SEC)
    mix_wav = work / "mix_master.wav"
    mixer.master_mix(
        vo_padded,
        mix_wav,
        bed=bed,
        cues=cues,
        twist_at=twist_t,
        climax_at=climax_t,
        lift_spans=lift_spans,
        stems=False,
    )

    # 6. Single-pass mux (-c:v copy — zero generation loss!) + mastered 48kHz stereo AAC
    log("[4/5] Muxing final film.mp4 (-c:v copy + 48kHz AAC) + contact_sheet.jpg...", flush=True)
    final_mp4 = work / "film.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(pic_mp4), "-i", str(mix_wav),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(final_mp4),
    ], check=True)

    nf, fw, fh, av_delta = _ffprobe_info(final_mp4)
    log(f"  ffprobe: {nf} frames @ {fw}x{fh} | AV delta={av_delta*1000:.1f}ms | {len(cues)} SFX cues", flush=True)
    if (fw, fh) != (width, height):
        raise ShortError(f"Output resolution mismatch: {fw}x{fh} != {width}x{height}")

    tw, th = (240, 426) if height >= width else (426, 240)
    sheet = work / "contact_sheet.jpg"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(final_mp4),
        "-vf", f"fps=8/{dur:.2f},scale={tw}:{th},tile=4x2",
        "-frames:v", "1", "-update", "1", str(sheet),
    ], check=True)

    # Clean large copied lib/font dupes from hf_proj (keep index/short.js/data.js for debugging)
    shutil.rmtree(proj / "lib", ignore_errors=True)
    shutil.rmtree(proj / "assets" / "fonts", ignore_errors=True)

    # 7. Auto-publish into War Room if room_id is set
    if room_id:
        rdir = DATA / "rooms" / room_id
        adir = rdir / "assets"
        adir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(final_mp4, adir / "film.mp4")
        shutil.copy2(sheet, adir / "contact_sheet.jpg")
        sp = rdir / "state.json"
        if sp.is_file():
            st = json.loads(sp.read_text(encoding="utf-8-sig"))
            stamp = datetime.datetime.now().strftime("%H%M%S")
            st["phase"] = "READY FOR OPERATOR PREVIEW (HYPERFRAMES)"
            st["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            st.setdefault("summary_scores", {})["duration"] = f"{dur:.1f}s"
            st["video"] = {
                "file": "film.mp4",
                "sheet": "contact_sheet.jpg",
                "stamp": stamp,
                "meta": f"{dur:.2f}s · {fw}×{fh} HyperFrames + GSAP + mixer.py ({len(cues)} SFX cues, ducked bed) · {final_mp4.stat().st_size // 1024} KB",
                "notes": f"Рендвано през универсалния HyperFrames енджин (studio/short.py) с broadcast звук, 230ms pre-twist blackout и {len(cues)} SFX удара.",
            }
            sp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        _append_room_event(room_id, "SHORT-HF", f"ГОТОВО! HyperFrames film.mp4 ({final_mp4.stat().st_size // 1024} KB, {dur:.2f}s, {len(cues)} SFX cues)!")

    total_sec = round(time.perf_counter() - t0, 1)
    log(f"[5/5] DONE in {total_sec}s -> {final_mp4}", flush=True)
    return {
        "film": str(final_mp4),
        "sheet": str(sheet),
        "frames": nf,
        "duration": dur,
        "av_delta_ms": round(av_delta * 1000, 1),
        "sfx_cues": len(cues),
        "render_sec": total_sec,
        "bytes": final_mp4.stat().st_size,
    }


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print("Usage: python -m studio.short path/to/story.json", file=sys.stderr)
        sys.exit(2)
    res = render_story(Path(args[0]))
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
