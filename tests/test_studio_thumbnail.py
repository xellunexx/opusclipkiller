"""Thumbnails (operator 2026-12-18): every upload carries its own thumbnail, made from our own picture, with the
title on it and its emojis in colour. Drawn by the headless Chrome hyperframes already downloads.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_thumbnail -v
"""

from __future__ import annotations

import colorsys
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from studio import thumbnail


def gray_video(path: Path) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:r=30:d=2",
                    "-pix_fmt", "yuv420p", str(path)], check=True, timeout=120)


def saturated(img: Image.Image) -> int:
    small = img.convert("RGB").resize((270, 480))
    return sum(1 for r, g, b in small.getdata() if colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[1] > 0.5
               and max(r, g, b) > 120)


@unittest.skipUnless(thumbnail.find_chrome(), "hyperframes' headless Chrome is not downloaded on this machine")
class Thumbnail(unittest.TestCase):
    def test_a_thumbnail_is_a_portrait_jpeg_under_2_mb_with_colour_emojis(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            video = d / "video_noaudio.mp4"
            gray_video(video)
            with_emoji = thumbnail.make(video, "This star is lying to you 🔥💀", d / "a.jpg")
            plain = thumbnail.make(video, "This star is lying to you", d / "b.jpg")
            for p in (with_emoji, plain):
                self.assertLess(p.stat().st_size, thumbnail.MAX_BYTES)
                with Image.open(p) as im:
                    self.assertEqual((im.format, im.size), ("JPEG", (1080, 1920)))
            with Image.open(with_emoji) as a, Image.open(plain) as b:
                self.assertGreater(saturated(a), 50)      # the fire emoji is drawn in colour
                self.assertLess(saturated(b), 5)          # gray picture, white title: nothing saturated
            self.assertFalse((d / "_thumb").exists())    # the working files are cleaned up

    def test_the_title_stays_out_of_the_bottom_fifth(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            video = d / "v.mp4"
            gray_video(video)
            out = thumbnail.make(video, "A very long title that keeps going and going so it wraps 💀", d / "t.jpg")
            with Image.open(out) as im:
                g = im.convert("L")
                bottom = g.crop((0, int(1920 * 0.8), 1080, 1920))
                self.assertLess(max(bottom.getdata()) - min(bottom.getdata()), 30)  # untouched gray


class Wiring(unittest.TestCase):
    def test_every_render_makes_its_thumbnail_and_a_failure_does_not_fail_the_render(self):
        src = (Path(thumbnail.__file__).parent / "cli.py").read_text(encoding="utf-8")
        self.assertIn('thumbnail.make(', src)
        self.assertIn('except thumbnail.ThumbnailError', src)
        self.assertIn('"thumbnail": thumb_info', src)
        self.assertIn('add_parser("thumbnail"', src)


if __name__ == "__main__":
    unittest.main()
