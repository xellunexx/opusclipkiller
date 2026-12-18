"""FFmpeg / ffprobe helpers. Every call is a child process with stdin closed."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

W, H, FPS = 1080, 1920, 30


def run(args: list[str], *, cwd: Path | None = None, timeout: float = 900) -> subprocess.CompletedProcess:
    p = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    if p.returncode != 0:
        tail = (p.stderr or p.stdout or "")[-1500:]
        raise RuntimeError(f"{Path(args[0]).name} failed ({p.returncode}): {tail}")
    return p


def probe(src: str | Path) -> dict[str, Any]:
    p = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(src)], timeout=120)
    return json.loads(p.stdout)


def duration(src: str | Path) -> float:
    return float(probe(src)["format"]["duration"])


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def grab_frame(src: str, t: float, *, band: bool = False) -> bytes:
    """One frame as JPEG, 768 px wide. band=True: only the sharp band a viewer sees (the same scale-and-crop as the
    segment renderers), so a picture judged against the narration is judged as it will be shown."""
    # Seek only when there is somewhere to seek to: `-ss 0.000` before a still image (JPEG/PNG) makes ffmpeg encode
    # nothing, which refused every still. For a video, t <= 0 means its first frame either way.
    seek = ["-ss", f"{t:.3f}"] if t > 0 else []
    vf = f"{BAND_CROP},scale=768:-2" if band else "scale=768:-2"
    p = subprocess.run(
        ["ffmpeg", "-v", "error", *seek, "-i", src, "-frames:v", "1", "-vf", vf,
         "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=120,
    )
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError(f"frame grab failed at {t:.2f}s: {p.stderr[-300:]!r}")
    return p.stdout


# The sharp picture is a centred band BAND_H tall over a blurred full-frame copy of the same footage. Review of
# 2026-12-04: the old band (16:9 footage zoomed 1.3x, 790 px = 41% of the height) read as a landscape strip with
# blurred copies above and below. Now the footage is scaled to COVER a 1080 x BAND_H box and centre-cropped, for any
# source shape, so sharp picture is 62.5% of the height (qc.MIN_SHARP_FRACTION = 0.60 is the gate).
BAND_H = 1200
BAND_TOP = (H - BAND_H) // 2
BAND_CROP = f"scale={W}:{BAND_H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{BAND_H}"
BAND_FILTER = (
    "[0:v]fps={fps},split[a][b];"
    "[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=24:3,eq=brightness=-0.08[bg];"
    "[b]{band_crop}[fg];"
    "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v]"
)


def band_filter() -> str:
    return BAND_FILTER.format(fps=FPS, w=W, h=H, band_crop=BAND_CROP)


def frame_count(dur: float) -> int:
    """Frames of a segment of `dur` seconds. Every segment renderer pins this with -frames:v: `-t 1.567` alone let
    ffmpeg write a 48th frame for a planned 47 (1.567 rounds 47/30 up), so 7 of the 16 segments of the 2026-12-13 Sun
    render ran one frame long, the cuts drifted up to 0.24 s behind the words (975 frames planned, 982 rendered), and
    qc.mode_b_checks sampled both sides of each planned cut inside one shot (VISUAL_HOLD:29.35s)."""
    return max(1, round(dur * FPS))


def zoom_expr(move: dict | None, frames: int) -> str | None:
    """zoompan `z` of a camera move, or None for no move. `move` (studio.look.plan_moves) is
    {"z0": 1.0, "z1": 1.1} for a steady push-in or pull-out across the shot, optional
    {"punch_at": seconds, "punch": 0.14} for an emphasis punch-in, or {"kind": "looming", "hold_sec": 0.35, "z1": 1.18}
    for a near-stillness hold followed by quadratic looming acceleration toward the viewer (Abrams & Christ 2003)."""
    if not move:
        return None
    if move.get("kind") == "looming":
        z0, z1 = float(move.get("z0", 1.0)), float(move.get("z1", 1.18))
        hold_f = max(1, min(max(1, frames - 2), round(float(move.get("hold_sec", 0.35)) * FPS)))
        rem = max(1, (frames - 1) - hold_f)
        z_hold = z0 + 0.0050
        return (
            f"if(lt(on,{hold_f}),{z0:.4f}+0.0050*on/{hold_f},"
            f"{z_hold:.4f}+{(z1 - z_hold):.4f}*pow((on-{hold_f})/{rem},2))"
        )
    z0, z1 = float(move.get("z0", 1.0)), float(move.get("z1", 1.0))
    expr = f"{z0:.4f}+{(z1 - z0):.4f}*on/{max(1, frames - 1)}"
    if move.get("punch_at") is not None and float(move.get("punch") or 0) > 0:
        expr += f"+{float(move['punch']):.4f}*gte(on,{max(1, round(float(move['punch_at']) * FPS))})"
    return expr


def _moving_band(z: str) -> str:
    """The sharp band with a camera move: the footage is cropped to the band's shape at twice its size first, so the
    zoom resamples from more pixels than it shows (no shimmer), exactly as the still renderer always did."""
    return (f"scale={2 * W}:{2 * BAND_H}:force_original_aspect_ratio=increase:flags=lanczos,crop={2 * W}:{2 * BAND_H},"
            f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{BAND_H}:fps={FPS}")


def render_video_segment(src: str, start: float, dur: float, out: Path, *, move: dict | None = None) -> None:
    frames = frame_count(dur)
    z = zoom_expr(move, frames)
    graph = band_filter() if z is None else BAND_FILTER.format(fps=FPS, w=W, h=H, band_crop=_moving_band(z))
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur + 1.0:.3f}", "-i", src, "-an",
         "-filter_complex", graph, "-map", "[v]", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "18", "-frames:v", str(frames), str(out)])


def render_image_segment(img: Path, dur: float, out: Path, *, move: dict | None = None,
                         badge: str | None = None) -> None:
    """A still with a slow push-in (or the camera move it is given). The still is first cropped to the band's shape
    at twice its size, so zoompan keeps the aspect and the band is BAND_H tall like a video shot. `badge`: a small
    label at the band's top left (a generated picture says so: generate.BADGE)."""
    frames = frame_count(dur)
    z = zoom_expr(move, frames) or "min(1.0+0.0009*on,1.25)"
    zoom = (f"[0:v]scale={2 * W}:{2 * BAND_H}:force_original_aspect_ratio=increase,crop={2 * W}:{2 * BAND_H},"
            f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s={W}x{BAND_H}:fps={FPS}[z];"
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:3,"
            f"eq=brightness=-0.08,fps={FPS}[bg];"
            f"[bg][z]overlay=(W-w)/2:(H-h)/2:shortest=1,setsar=1"
            + (_badge_text(badge, y=(H - BAND_H) // 2 + 16) if badge else "") + ",format=yuv420p[v]")
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", f"{dur + 1.0:.3f}", "-i", str(img), "-filter_complex",
         zoom, "-map", "[v]", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-pix_fmt", "yuv420p", "-frames:v", str(frames), str(out)])


def _badge_text(badge: str, *, y: int) -> str:
    """drawtext for a small top-left label; only letters, digits, spaces, '-' and the typographic apostrophe pass."""
    clean = re.sub(r"[^A-Z0-9 \u2019-]", "", badge.upper())[:32]
    font = next((p.as_posix().replace(":", r"\:") for p in (Path("C:/Windows/Fonts/arialbd.ttf"),
                                                            Path("C:/Windows/Fonts/arial.ttf")) if p.is_file()), None)
    font_opt = f"fontfile='{font}':" if font else ""
    return (f",drawtext={font_opt}text='{clean}':x=56:y={y}:fontsize=26:fontcolor=white@0.8:"
            "box=1:boxcolor=black@0.45:boxborderw=8")


def _gray_frame(src: str | Path, t: float, vf: str) -> "np.ndarray":
    import numpy as np
    p = subprocess.run(["ffmpeg", "-v", "error", *(["-ss", f"{t:.3f}"] if t > 0 else []), "-i", str(src),
                        "-frames:v", "1", "-vf", f"{vf},format=gray", "-f", "rawvideo", "-"],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError(f"frame read failed at {t:.2f}s: {p.stderr[-300:]!r}")
    return np.frombuffer(p.stdout, np.uint8).reshape(H, W).astype(float)


SHARP_ROW_GRADIENT = 12.0  # mean |horizontal step| per row: random noise through the band ~60, blurred copy < 2


def sharp_coverage(kind: str, src_w: int, src_h: int) -> float:
    """Fraction of the frame height that shows sharp picture for a shot whose source is src_w x src_h, MEASURED by
    pushing a full-detail test pattern of that size through the shot's own renderer and counting the rows that keep
    their detail. A test pattern, not the footage: space footage is mostly black, and black sky cannot be told from
    blur, so a measure on the real frame would fail every starfield."""
    import tempfile

    import numpy as np
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        noise = f"nullsrc=s={src_w}x{src_h}:r={FPS}:d=1,geq=lum='random(1)*255':cb=128:cr=128"
        out = d / "probe.mp4"
        if kind == "image":
            img = d / "probe.png"
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", noise, "-frames:v", "1", str(img)])
            render_image_segment(img, 0.5, out)
        else:
            src = d / "probe_src.mp4"
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", noise, "-c:v", "libx264", "-preset", "ultrafast",
                 "-crf", "10", "-pix_fmt", "yuv420p", str(src)])
            render_video_segment(str(src), 0.0, 0.5, out)
        g = _gray_frame(out, 0.25, "null")
    rows = np.abs(np.diff(g, axis=1)).mean(axis=1)
    return float((rows > SHARP_ROW_GRADIENT).sum()) / H


# Two shots "look the same" when the sharp band of the frame before a cut and the one after it correlate in grey
# AND share their colours. Calibrated on the 2026-12-04 neutron-star render (12 cuts): the same merger animation
# under two NASA ids scored corr 0.58 / 0.71, colour overlap 0.66 / 0.89; clearly different shots scored corr
# -0.32..0.45 (colour overlap 0.05..0.83). One visible cut (corr 0.66 / 0.67) also counts as "same": the measure
# errs toward asking for a more different shot.
SAME_LOOK_CORR = 0.55
SAME_LOOK_COLOUR = 0.60


def look_features(jpeg: bytes) -> "np.ndarray":
    """192 px wide RGB array of a JPEG frame (as grab_frame returns it)."""
    import io

    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(jpeg)).convert("RGB")
    im = im.resize((192, max(1, round(im.height * 192 / im.width))))
    return np.asarray(im, dtype=float)


def look_similarity(a: "np.ndarray", b: "np.ndarray") -> tuple[float, float]:
    """(grey correlation, colour-histogram overlap) of two frames of the same size."""
    import numpy as np
    if a.shape != b.shape:
        from PIL import Image
        b = np.asarray(Image.fromarray(b.astype(np.uint8)).resize((a.shape[1], a.shape[0])), dtype=float)
    ga, gb = a.mean(axis=2).ravel(), b.mean(axis=2).ravel()
    if ga.std() < 1e-6 and gb.std() < 1e-6:
        corr = 1.0 if float(np.abs(a - b).mean()) <= 4.0 else 0.0
    else:
        corr = 0.0 if ga.std() < 1e-6 or gb.std() < 1e-6 else float(np.corrcoef(ga, gb)[0, 1])

    def hist(f):
        q = (f // 64).astype(int)
        h = np.bincount((q[..., 0] * 16 + q[..., 1] * 4 + q[..., 2]).ravel(), minlength=64).astype(float)
        return h / h.sum()
    return corr, float(np.minimum(hist(a), hist(b)).sum())


def same_look(a: "np.ndarray", b: "np.ndarray") -> bool:
    corr, colour = look_similarity(a, b)
    return corr >= SAME_LOOK_CORR and colour >= SAME_LOOK_COLOUR


def video_band_jpeg(src: str | Path, t: float) -> bytes:
    """The sharp band of a rendered 1080x1920 video at time t, as JPEG (for cut checks on video_noaudio.mp4)."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", str(src), "-frames:v", "1",
                        "-vf", f"crop={W}:{BAND_H}:0:{BAND_TOP},scale=768:-2", "-f", "image2pipe", "-vcodec", "mjpeg",
                        "-"], stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError(f"band grab failed at {t:.2f}s: {p.stderr[-300:]!r}")
    return p.stdout


def loudness_and_peak(path: Path) -> tuple[float | None, float | None]:
    """(integrated loudness LUFS, true peak dBTP) by ffmpeg's EBU R128 meter."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                        "ebur128=peak=true:framelog=quiet", "-f", "null", "-"], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    i = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", p.stderr)
    tp = re.findall(r"Peak:\s+(-?(?:\d+(?:\.\d+)?|inf)) dBFS", p.stderr)
    return (float(i[-1]) if i else None), (float(tp[-1]) if tp and tp[-1] != "-inf" else None)


def audio_pts_gaps(src: str | Path, *, min_gap: float = 0.5) -> list[tuple[float, float]]:
    """Jumps in the first audio stream's packet timestamps longer than `min_gap` seconds, as (from, to). A jump is
    silence the player inserts: the voice slides away from the captions and its end is cut by -shortest."""
    p = run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0",
             str(src)], timeout=120)
    pts = []
    for line in p.stdout.splitlines():
        try:
            pts.append(float(line.strip().rstrip(",")))
        except ValueError:
            continue
    return [(a, b) for a, b in zip(pts, pts[1:]) if b - a > min_gap]


def black_stretches(path: Path) -> list[str]:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vf",
                        "blackdetect=d=1.0:pic_th=0.999:pix_th=0.02", "-an", "-f", "null", "-"],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=600)
    return re.findall(r"black_start:\S+ black_end:\S+ black_duration:\S+", p.stderr)
