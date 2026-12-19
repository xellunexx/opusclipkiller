"""Frames of a compiled film to stills or a movie (piped to ffmpeg), and the movie muxed with voice and music."""
from __future__ import annotations

import json
import subprocess
from multiprocessing import Pool
from pathlib import Path

from .clock import Clock
from .spec import Compiled, compile_film, load

_COMP: Compiled | None = None


def compile_doc(film_doc: dict, words: list[dict]) -> Compiled:
    return compile_film(load(film_doc), Clock(words))


def _init(film_doc, words):
    global _COMP
    _COMP = compile_doc(film_doc, words)


def _frame(i: int) -> bytes:
    from .engine import render_frame
    return render_frame(_COMP, i / _COMP.film.fps).tobytes()


def still(comp: Compiled, t: float, out: Path) -> Path:
    from PIL import Image

    from .engine import render_frame
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(render_frame(comp, t)[..., :3]).save(out)
    return out


def movie(film_doc: dict, words: list[dict], out: Path, workers: int = 8, log=print) -> Path:
    """The picture alone, H.264 Rec.709, rendered by `workers` processes."""
    comp = compile_doc(film_doc, words)
    W, H = comp.film.size
    n = int(comp.end * comp.film.fps)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
           "-r", str(comp.film.fps), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart",
           str(out)]
    out.parent.mkdir(parents=True, exist_ok=True)
    from .bodies import prewarm
    prewarm(film_doc)  # the workers then only read textures; they never race to make one
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        with Pool(workers, initializer=_init, initargs=(film_doc, words)) as pool:
            for k, b in enumerate(pool.imap(_frame, range(n), chunksize=4)):
                ff.stdin.write(b)
                if k % 300 == 0:
                    log(f"  frame {k}/{n}")
    finally:
        ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg failed writing the picture")
    return out


def mux(picture: Path, voice: Path, out: Path, music: Path | None = None, music_db: float = -22.5,
        lufs: float = -14.0) -> Path:
    """Voice over an optional music bed `music_db` below it, the mix normalised to `lufs`, colour tags kept."""
    inputs = ["-i", str(picture), "-i", str(voice)]
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        # the voice is padded with silence so -shortest ends on the picture, not on the last word (without it the
        # end pad, the held closing question, was cut: cosmology picture 79.8 s, file 78.5 s)
        mix = (f"[1:a]apad[v];[2:a]volume={music_db}dB[m];[v][m]amix=inputs=2:duration=first:normalize=0,"
               f"loudnorm=I={lufs}:TP=-1.5:LRA=11[a]")
    else:
        mix = f"[1:a]apad,loudnorm=I={lufs}:TP=-1.5:LRA=11[a]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", mix, "-map", "0:v", "-map", "[a]",
           "-c:v", "copy", "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    # single-pass loudnorm plus AAC can overshoot the peak (writer's coffee film: -0.6 dBTP); the studio's own
    # measured gain + 192 kHz limiter pass brings the delivered file under -1.0 dBTP
    from ..assemble import normalize_loudness
    normalize_loudness(out)
    return out


def words_of(path: Path) -> list[dict]:
    w = json.loads(Path(path).read_text(encoding="utf-8"))
    return w["words"] if isinstance(w, dict) else w
