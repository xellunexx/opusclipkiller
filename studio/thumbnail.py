"""A Short's thumbnail: our own picture, the title on it, its emojis in colour (operator, 2026-12-18).

The picture is a frame of the render's video before captions and hook are burned in (video_noaudio.mp4), so the
title is the only text on it. The page is drawn by the headless Chrome that hyperframes already downloads, because
Chrome draws colour emoji and libass does not. The title stays out of the bottom fifth, where YouTube lays its own
overlay. The result is a 1080x1920 JPEG under 2 MB (thumbnails.set's limit).
"""

from __future__ import annotations

import html
import shutil
import subprocess
from pathlib import Path

from PIL import Image

W, H = 1080, 1920
MAX_BYTES = 2 * 1024 * 1024
FRAME_AT_SEC = 0.5
CHROME_ROOT = Path.home() / ".cache" / "hyperframes" / "chrome" / "chrome-headless-shell"


class ThumbnailError(RuntimeError):
    pass


def find_chrome() -> Path | None:
    """The newest headless Chrome hyperframes downloaded, or None."""
    found = sorted(CHROME_ROOT.glob("*/chrome-headless-shell-*/chrome-headless-shell*"))
    found = [p for p in found if p.suffix.lower() in (".exe", "")]
    return found[-1] if found else None


def page(title: str, picture: str) -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:{W}px;height:{H}px;overflow:hidden;background:#000}}
img{{position:absolute;inset:0;width:{W}px;height:{H}px;object-fit:cover}}
.shade{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.55) 0%,rgba(0,0,0,.15) 45%,rgba(0,0,0,0) 60%)}}
h1{{position:absolute;left:70px;right:70px;top:{int(H * 0.2)}px;max-height:{int(H * 0.55)}px;margin:0;overflow:hidden;
font:900 112px/1.08 'Arial Black','Segoe UI Emoji',sans-serif;color:#fff;text-align:center;
text-shadow:0 6px 18px rgba(0,0,0,.85),0 0 4px #000}}
</style></head><body><img src="{html.escape(picture)}"><div class="shade"></div><h1>{html.escape(title)}</h1></body></html>"""


def make(video: Path, title: str, out: Path, *, at: float = FRAME_AT_SEC) -> Path:
    """Write out (JPEG) from a frame of `video` at `at` seconds and the title. Raises ThumbnailError."""
    chrome = find_chrome()
    if chrome is None:
        raise ThumbnailError("THUMBNAIL_NO_CHROME: hyperframes' headless Chrome is not downloaded (render a ladder once)")
    tmp = out.parent / "_thumb"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        frame, shot = tmp / "frame.jpg", tmp / "shot.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(at), "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", "-q:v", "2",
                        str(frame)], check=True, timeout=120)
        (tmp / "t.html").write_text(page(title, frame.name), encoding="utf-8")
        subprocess.run([str(chrome), "--headless", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        f"--window-size={W},{H}", f"--screenshot={shot}", (tmp / "t.html").resolve().as_uri()],
                       check=True, timeout=120, capture_output=True, stdin=subprocess.DEVNULL)
        if not shot.is_file():
            raise ThumbnailError("THUMBNAIL_NO_SHOT: Chrome wrote no screenshot")
        with Image.open(shot) as im:
            rgb = im.convert("RGB")
            if rgb.size != (W, H):
                rgb = rgb.resize((W, H))
            for q in (90, 80, 70, 60):
                rgb.save(out, "JPEG", quality=q, optimize=True)
                if out.stat().st_size < MAX_BYTES:
                    return out
        raise ThumbnailError(f"THUMBNAIL_TOO_BIG: {out.stat().st_size} bytes at quality 60")
    except subprocess.SubprocessError as exc:
        raise ThumbnailError(f"THUMBNAIL_FAILED: {type(exc).__name__}: {str(exc)[:200]}") from exc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
