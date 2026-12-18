"""The hyperframes look of the zoom-out ladder (channel setting `ladder_renderer: hyperframes`).

hyperframes (https://github.com/heygen-com/hyperframes, Apache-2.0) turns an HTML page into a video: it opens the page
in its own headless Chrome, seeks it frame by frame and encodes the screenshots with FFmpeg. Spike of 2026-12-15 on
one jump: lit spheres, light at the limb, stars that streak while the view pulls back; 79 ms a frame against the
painter's 65 ms.

The split of work: studio.ladder decides, this draws. Painter.state(t) works out every frame (camera, positions,
sizes, numbers, alphas, flash, shake) from the evidence-checked rungs and the spoken words; export() writes those
states to data.js and studio/hf/film/scene.js draws them. The page has no clock and no numbers of its own, so the
painter and this renderer cannot disagree about what is shown or when.

Tools are pinned in studio/hf/package.json and its lock file; install them once per checkout with INSTALL (their
node_modules folder is git-ignored). hyperframes downloads its headless Chrome into the user's cache folder on the
first render. Its usage telemetry is switched off for every run started here.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from . import ladder
from .ladder import AX, AY, FPS, H_PX, W_PX, LadderError

HF_DIR = Path(__file__).with_name("hf")
FILM = HF_DIR / "film"                       # the page: index.html and scene.js
MODULES = HF_DIR / "node_modules"
CLI = MODULES / "hyperframes" / "bin" / "hyperframes.mjs"
LIBS = {"three.module.js": "three/build/three.module.js", "three.core.js": "three/build/three.core.js",
        "gsap.min.js": "gsap/dist/gsap.min.js"}        # file in the film's lib folder -> where npm put it
INSTALL = "npm ci --ignore-scripts --prefix studio/hf"
TEX_PX = 2048                                # a photo body's texture: the disc cut out of the NASA picture
HALO = {
    "photo": 0.9,
    "banded": 0.45,
    "plain": 0.45,
    "black_hole": 0.95,
    "pulsar": 1.1,
    "star": 0.9,
    "ringed": 0.4,
}    # how strong the light around each kind of body is
CRF = 16                                     # the same quality setting as ladder.render


class HyperframesError(LadderError):
    """The hyperframes render cannot start or did not produce the planned film. The render stops: no other look is
    used in its place (operator decision 2026-12-15)."""


def pinned_version() -> str:
    return json.loads((HF_DIR / "package.json").read_text(encoding="utf-8"))["dependencies"]["hyperframes"]


def problems() -> list[str]:
    """Why a hyperframes render cannot start here (empty = it can). Checked before the voice is made."""
    out: list[str] = []
    if shutil.which("node") is None:
        out.append("HYPERFRAMES_NO_NODE:node is not on PATH (hyperframes needs Node 22.19 or newer)")
    else:
        try:
            cp = subprocess.run(["node", "-v"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
            raw = cp.stdout.strip().lstrip("v")
            parts = [int(p) for p in raw.split(".")[:2]]
            if len(parts) == 2 and tuple(parts) < (22, 19):
                out.append(f"HYPERFRAMES_NODE_VERSION:node {raw} < 22.19; upgrade Node.js")
        except Exception:
            pass
    missing = [p.name for p in [CLI, *(MODULES / v for v in LIBS.values())] if not p.is_file()]
    if missing:
        out.append(f"HYPERFRAMES_NOT_INSTALLED:{', '.join(missing)} missing; run once in this checkout: {INSTALL}")
        return out
    have = json.loads((MODULES / "hyperframes" / "package.json").read_text(encoding="utf-8"))["version"]
    if have != pinned_version():
        out.append(f"HYPERFRAMES_VERSION:installed {have}, pinned {pinned_version()}; run: {INSTALL}")
    return out


def _plain(v: Any) -> Any:
    """State as JSON: floats shortened (a pixel needs no more than 3 decimals), nothing that is not a number."""
    if isinstance(v, float):
        if not math.isfinite(v):
            raise HyperframesError("HYPERFRAMES_STATE:a frame holds a value that is not a number")
        # a pixel needs 3 decimals; a size in km (the view, down to a Planck length) keeps 7 significant digits
        return round(v, 3) if 1e-3 <= abs(v) < 1e6 or v == 0.0 else float(f"{v:.7g}")
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


def _rim(dot: tuple[int, int, int]) -> list[int]:
    """The colour of the light at a body's edge: its own hue at full brightness, with far more colour in it (a
    body's `dot` is its mean colour lifted half-way to white, so on its own it would give every body a white edge)."""
    top = max(1, max(dot))
    sat = 1.0 - min(dot) / top
    if sat <= 0.0:
        return [255, 255, 255]
    gain = min(1.0, sat + 0.65) / sat
    return [int(round(255 * max(0.0, 1.0 - (1.0 - c / top) * gain))) for c in dot]


def _extract_audio_env(wav_path: Path, n_frames: int, fps: int = FPS) -> dict[str, list[float]]:
    """Compute per-frame (30fps) normalized RMS voice energy, onset pulse, and 8-band log FFT bass/mid/high."""
    try:
        import numpy as np
        import soundfile as sf
        data, sr = sf.read(str(wav_path), always_2d=True)
        mono = data.mean(axis=1).astype(np.float32)
        abs_mono = np.abs(mono)
        hop = max(1, int(round(sr / float(fps))))
        vals: list[float] = []
        for k in range(n_frames):
            seg = abs_mono[k * hop:(k + 1) * hop]
            vals.append(float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0)
        peak = max(vals) if vals else 0.0
        norm = [round(v / peak, 4) if peak > 1e-6 else 0.0 for v in vals]
        hits = [round(max(0.0, norm[i] - (norm[i - 1] if i else 0.0)), 4) for i in range(len(norm))]

        fft_size = 4096
        n_bands = 8
        min_f, max_f = 30.0, min(16000.0, sr * 0.49)
        edges = np.array([min_f * (max_f / min_f) ** (i / n_bands) for i in range(n_bands + 1)])
        freq_per_bin = sr / float(fft_size)
        n_bins = fft_size // 2 + 1
        half = fft_size // 2
        hann = np.hanning(fft_size).astype(np.float32)
        band_vals = np.zeros((n_frames, n_bands), dtype=np.float32)
        for k in range(n_frames):
            center = k * hop + hop // 2
            w0, w1 = center - half, center + half
            if w0 >= 0 and w1 <= len(mono):
                win = mono[w0:w1] * hann
            else:
                win = np.zeros(fft_size, dtype=np.float32)
                s0, s1 = max(0, w0), min(len(mono), w1)
                if s1 > s0:
                    d0 = s0 - w0
                    win[d0:d0 + (s1 - s0)] = mono[s0:s1]
                win *= hann
            mags = np.abs(np.fft.rfft(win))
            for b in range(n_bands):
                lo = min(n_bins - 1, max(0, int(edges[b] / freq_per_bin)))
                hi = min(n_bins, max(lo + 1, int(edges[b + 1] / freq_per_bin)))
                band_vals[k, b] = float(mags[lo:hi].max())
        peaks = band_vals.max(axis=0)
        peaks[peaks <= 1e-9] = 1.0
        band_vals /= peaks
        bass = [round(float(row[:2].mean()), 4) for row in band_vals]
        mid = [round(float(row[2:5].mean()), 4) for row in band_vals]
        high = [round(float(row[5:].mean()), 4) for row in band_vals]
        return {"voice_energy": norm, "sub_hit": hits, "bass": bass, "mid": mid, "high": high}
    except Exception:
        return {"voice_energy": [], "sub_hit": [], "bass": [], "mid": [], "high": []}


def meta(
    painter: ladder.Painter,
    textures: dict[str, tuple[str, float]],
    galaxy_tex: str | None,
    *,
    width: int = W_PX,
    height: int = H_PX,
    ax: int | None = None,
    ay: int | None = None,
    scene_type: str = "ladder",
    audio_env: dict[str, list[float]] | None = None,
    insets: dict[str, str] | None = None,
) -> dict[str, Any]:
    """What does not change from frame to frame. textures: photo body id -> (file, share of it the disc fills)."""
    sc = painter.scene
    bodies = []
    for b in sc.bodies:
        if b.draw in ladder.SILHOUETTE_SOURCE or b.draw == "grid":
            continue        # drawn as shapes (state's drawing steps), not as spheres
        sp = painter.sprites[b.id]
        light, dark = ladder.TINTS[b.tint]
        kind = "photo" if b.id in textures else b.draw
        tex, fill = textures.get(b.id, (None, 1.0))
        bodies.append({"id": b.id, "kind": kind, "tex": tex, "fill": fill, "dot": list(sp["dot"]),
                       "rim": _rim(sp["dot"]), "light": list(light), "dark": list(dark), "halo": HALO[kind]})
    out: dict[str, Any] = {
        "W": width, "H": height, "AX": width // 2 if ax is None else ax, "AY": height // 2 if ay is None else ay,
        "fps": FPS, "frames": painter.tl.frames, "lw0": math.log10(painter.first_view[0]),
        "scene_type": scene_type, "bodies": bodies,
        "galaxy": {"tex": galaxy_tex} if galaxy_tex else None,
        "field": [[float(a), float(b), float(c)] for a, b, c in
                  zip(painter.field_l, painter.field_t, painter.field_b)] if painter.has_field else [],
        "fill_pts": [[x, y] for x, y in painter.fill_pts] if painter.tl.fills else [],
    }
    if painter.map_pts:
        out["map_pts"] = [list(q) for q in painter.map_pts]
    if painter.real_maps:     # real galaxy maps in Mpc from us, screen axes (y down), nearest first
        out["maps"] = {k: [[round(d * math.cos(th), 1), round(-d * math.sin(th), 1), w] for th, d, w in m["points"]]
                       for k, m in painter.real_maps.items()}
    sil = sorted({s.draw for s in sc.steps if s.kind == "body" and s.draw in ladder.SILHOUETTE_SOURCE})
    if sil:
        out["silhouettes"] = {name: f"assets/sil_{name}.svg" for name in sil}
    if insets:
        out["insets"] = dict(insets)
    if audio_env:
        out["audio_env"] = audio_env
    return out


def export(
    painter: ladder.Painter,
    photos: list[dict[str, Any]],
    proj: Path,
    *,
    width: int = W_PX,
    height: int = H_PX,
    scene_type: str = "ladder",
    vo_wav: Path | None = None,
) -> dict[str, Any]:
    """Write the film's folder: the page, its libraries and fonts, the pictures, and data.js with every frame."""
    missing = problems()
    if missing:
        raise HyperframesError("; ".join(missing))
    if proj.exists():
        shutil.rmtree(proj)
    (proj / "lib").mkdir(parents=True)
    (proj / "assets" / "fonts").mkdir(parents=True)
    n = painter.tl.frames
    page = (FILM / "index.html").read_text(encoding="utf-8")
    if page.count("__DURATION__") != 1:
        raise HyperframesError("HYPERFRAMES_PAGE:studio/hf/film/index.html must name the film's length once")
    page = (
        page.replace("__DURATION__", f"{n / FPS:.6f}")
        .replace("__WIDTH__", str(width))
        .replace("__HEIGHT__", str(height))
    )
    (proj / "index.html").write_text(page, encoding="utf-8")
    shutil.copyfile(FILM / "scene.js", proj / "scene.js")
    for name, src in LIBS.items():
        shutil.copyfile(MODULES / src, proj / "lib" / name)
    for name, src in ladder.FONTS.items():
        shutil.copyfile(src, proj / "assets" / "fonts" / f"{name}.ttf")

    textures: dict[str, tuple[str, float]] = {}
    insets: dict[str, str] = {}
    for k, ph in enumerate(photos):
        if ph.get("inset"):        # a story picture is shown as it is (scene.js "img"), not cut to a disc
            insets[ph["rung"]] = f"assets/inset_{k}.jpg"
            shutil.copyfile(ph["path"], proj / insets[ph["rung"]])
            continue
        im, fill, _ = ladder.photo_sprite(Path(ph["path"]), size=TEX_PX)
        textures[ph["rung"]] = (f"assets/photo_{k}.png", float(fill))
        im.save(proj / textures[ph["rung"]][0])
    galaxy_tex = None
    if painter.galaxy is not None:
        galaxy_tex = "assets/galaxy.png"
        gal_im = painter.sprites[painter.galaxy.id].get("image") or ladder.galaxy_sprite()
        gal_im.save(proj / galaxy_tex)

    for s in painter.scene.steps:
        if s.kind == "body" and s.draw in ladder.SILHOUETTE_SOURCE:
            shutil.copyfile(ladder.SILHOUETTE_DIR / f"{s.draw}.svg", proj / "assets" / f"sil_{s.draw}.svg")
    ax_use = AX if (width, height) == (W_PX, H_PX) else width // 2
    ay_use = AY if (width, height) == (W_PX, H_PX) else height // 2
    env = _extract_audio_env(vo_wav, n, FPS) if vo_wav is not None else None
    data = {
        "meta": _plain(meta(painter, textures, galaxy_tex, width=width, height=height, ax=ax_use, ay=ay_use,
                            scene_type=scene_type, audio_env=env, insets=insets)),
        "frames": [_plain(painter.state(k / FPS)) for k in range(n)],
    }
    body = json.dumps(data, separators=(",", ":"), allow_nan=False, ensure_ascii=True)
    (proj / "data.js").write_text("window.LADDER = " + body + ";\n", encoding="utf-8")
    return {"frames": n, "data_bytes": len(body)}


def _stop(proc: subprocess.Popen) -> None:
    """End the renderer and everything it started (its Chrome workers and FFmpeg)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, stdin=subprocess.DEVNULL)
    else:
        proc.kill()
    proc.wait()


def _video_frames(path: Path) -> tuple[int, int, int]:
    cp = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                         "stream=nb_read_frames,width,height", "-of", "json", str(path)], capture_output=True,
                        text=True, stdin=subprocess.DEVNULL, timeout=300)
    try:
        st = json.loads(cp.stdout)["streams"][0]
        return int(st["nb_read_frames"]), int(st["width"]), int(st["height"])
    except (KeyError, IndexError, ValueError) as exc:
        raise HyperframesError(f"HYPERFRAMES_OUTPUT:{path.name} is not a readable video") from exc


def render(painter: ladder.Painter, photos: list[dict[str, Any]], out: Path, proj: Path, *,
           vo_wav: Path | None = None, log: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Draw every frame of the ladder into `out` (H.264, no sound) with hyperframes. proj: a folder this may erase
    and fill. Returns what the receipt records. Raises HyperframesError; nothing falls back to another look."""
    t0 = time.perf_counter()
    wav_use = vo_wav if vo_wav is not None else ((proj.parent / "vo.wav") if (proj.parent / "vo.wav").is_file() else None)
    info = export(painter, photos, proj, vo_wav=wav_use)
    t1 = time.perf_counter()
    if log is not None:
        log(f"  hyperframes {pinned_version()}: {info['frames']} frames of state, {info['data_bytes'] / 1e6:.1f} MB")
    if out.exists():
        out.unlink()
    cmd = ["node", str(CLI), "render", str(proj), "-o", str(out), "-f", str(FPS), "--crf", str(CRF), "--quiet",
           "--no-best-effort"]
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
    log_path = proj / "hyperframes.log"
    with log_path.open("wb") as sink:
        proc = subprocess.Popen(cmd, cwd=proj, env=env, stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT)
        try:
            rc = proc.wait(timeout=max(600.0, 120.0 + 2.0 * info["frames"]))
        except subprocess.TimeoutExpired as exc:
            _stop(proc)
            raise HyperframesError(f"HYPERFRAMES_TIMEOUT:no film after {exc.timeout:.0f}s; see {log_path}") from exc
        except BaseException:
            _stop(proc)
            raise
    tail = " ".join(log_path.read_text(encoding="utf-8", errors="replace").split())[-500:]
    if rc != 0 or not out.is_file():
        raise HyperframesError(f"HYPERFRAMES_RENDER:exit {rc}; log ends: {tail}")
    frames, w, h = _video_frames(out)
    if (frames, w, h) != (info["frames"], W_PX, H_PX):
        raise HyperframesError(f"HYPERFRAMES_OUTPUT:{frames} frames at {w}x{h}, planned {info['frames']} at "
                               f"{W_PX}x{H_PX}")
    # what stays in the render's folder is its own record (the page, every frame's state, the pictures, the log);
    # the copies of the libraries and of the system fonts are not part of it
    shutil.rmtree(proj / "lib", ignore_errors=True)
    shutil.rmtree(proj / "assets" / "fonts", ignore_errors=True)
    return {"version": pinned_version(), "frames": frames, "state_seconds": round(t1 - t0, 2),
            "render_seconds": round(time.perf_counter() - t1, 2), "data_bytes": info["data_bytes"]}
