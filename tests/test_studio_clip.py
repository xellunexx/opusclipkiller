"""The operator's own clip for a beat (beat.clip), operator 2026-12-17: "Да, направи го".

The clip replaces the NASA search for as long as it lasts, passes the same frame safety gate (logo, face, person,
text, blank, hardware), and carries an ILLUSTRATION badge. Fit to the line is shown, never a refusal: taste is the
operator's."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pydantic import ValidationError

from studio import footage
from studio.script import Beat


def _make_clip(folder: Path, w=720, h=1280, sec=4.0) -> Path:
    out = folder / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=s={w}x{h}:r=24:d={sec}",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


class ClipField(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_a_beat_takes_an_existing_clip_next_to_its_footage_query(self):
        clip = _make_clip(self.dir)
        b = Beat(text="Something the size of an atom could kill a star.", footage="star close up", clip=str(clip))
        self.assertEqual(b.clip, str(clip))

    def test_a_missing_clip_file_is_refused(self):
        with self.assertRaises(ValidationError) as cm:
            Beat(text="Something could kill a star.", footage="star", clip=str(self.dir / "nope.mp4"))
        self.assertIn("clip", str(cm.exception))

    def test_a_clip_needs_a_footage_query_for_the_time_it_does_not_cover(self):
        clip = _make_clip(self.dir)
        with self.assertRaises(ValidationError):
            Beat(text="Something could kill a star.", clip=str(clip))


class PickClip(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.clip = _make_clip(self.dir, sec=4.0)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_a_safe_clip_is_picked_with_the_illustration_badge_and_its_fit_shown(self):
        with mock.patch.object(footage, "_frames_ok", return_value=("no_match", [{"ok": True}], [])):
            p = footage.pick_clip(str(self.clip), 0.0, 2.0, line="the star explodes")
        self.assertEqual(p.provenance_badge, "ILLUSTRATION")
        self.assertEqual((p.media_type, p.src_w, p.src_h), ("video", 720, 1280))
        self.assertEqual(p.fit, "no_match")  # shown on the sheet, not refused
        self.assertTrue(p.asset_key.startswith("clip:"))

    def test_past_the_end_of_the_clip_the_search_takes_over(self):
        with mock.patch.object(footage, "_frames_ok", return_value=("match", [{"ok": True}], [])):
            self.assertIsNone(footage.pick_clip(str(self.clip), 3.0, 2.0, line="x"))

    def test_a_clip_that_fails_the_safety_gate_stops_the_render_with_the_flags(self):
        bad = [{"ok": False, "logo": True, "face": False, "person": False, "text": True, "blank": False}]
        with mock.patch.object(footage, "_frames_ok", return_value=("refused", bad, [])):
            with self.assertRaises(footage.ClipRefused) as cm:
                footage.pick_clip(str(self.clip), 0.0, 2.0, line="x")
        self.assertIn("logo", str(cm.exception))
        self.assertIn("text", str(cm.exception))

    def test_a_landscape_clip_is_refused(self):
        wide = _make_clip(self.dir, w=1280, h=720)
        with self.assertRaises(footage.ClipRefused):
            footage.pick_clip(str(wide), 0.0, 1.0, line="x")


if __name__ == "__main__":
    unittest.main()
