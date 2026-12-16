"""Frame gate verdict (studio/vision.py), offline: the vision model's answer is faked, no Ollama needed.
Run: .venv\\Scripts\\python.exe -m unittest discover -s tests"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import vision  # noqa: E402

CLEAN = {"logo": False, "face": False, "person": False, "text": False, "blank": False,
         "describe": "Close-up of the Sun's surface with visible solar activity"}


def fake_model(answer: dict):
    resp = mock.Mock()
    resp.raise_for_status = mock.Mock()
    resp.json.return_value = {"message": {"content": json.dumps(answer)}}
    return mock.patch.object(vision.requests, "post", return_value=resp)


class FrameGateVerdict(unittest.TestCase):
    def test_clean_frame_passes(self):
        with fake_model(CLEAN):
            self.assertTrue(vision.check_frame(b"jpeg")["ok"])

    def test_people_with_covered_faces_are_refused(self):
        # 2026-12-04 miss: cleanroom technicians behind goggles. The model described people on every sampled frame
        # but answered face=false, because the gate only asked about a face "clearly visible as a main subject".
        ans = dict(CLEAN, person=True,
                   describe="Lab technicians in white coats working with equipment under blue light")
        with fake_model(ans):
            self.assertFalse(vision.check_frame(b"jpeg")["ok"])

    def test_the_question_asks_about_people_not_only_faces(self):
        self.assertIn("person", vision.FLAGS)
        self.assertIn("person", vision.SCHEMA["required"])

    def test_hands_alone_do_not_count_as_a_person(self):
        # operator decision 2026-12-04: a hand or arm with no head or torso in view may pass (campfire analogy shot);
        # a whole person, even masked or in silhouette, is still refused.
        line = next(ln for ln in vision.PROMPT.split("\n") if ln.startswith("person: "))
        self.assertIn("hands or arms alone", line.lower())
        self.assertIn("silhouette", line)

    def test_drawn_people_do_not_count(self):
        # operator decision 2026-12-04: drawn, cartoon or animated people may appear (the NASA eclipse promo's
        # illustrated couple by a lake); real filmed or photographed people are still refused.
        lines = {ln.split(":", 1)[0]: ln.lower() for ln in vision.PROMPT.split("\n") if ":" in ln}
        for flag in ("face", "person"):
            self.assertIn("real", lines[flag])
            self.assertIn("drawn", lines[flag])

    def test_small_date_stamps_are_not_text(self):
        # measured 2026-12-04: without an example the model refused SDO frames for a tiny "2014 Jun 28" corner stamp
        line = next(ln for ln in vision.PROMPT.split("\n") if ln.startswith("text: "))
        self.assertIn("date or time stamps", line)
        self.assertIn('"2014 Jun 28"', line)

    def test_every_flag_is_asked_and_refuses_on_its_own(self):
        for flag in vision.FLAGS:
            with self.subTest(flag=flag):
                self.assertIn(f"\n{flag}: ", vision.PROMPT)  # the model is told what the flag means
                self.assertIn(flag, vision.SCHEMA["required"])
                with fake_model(dict(CLEAN, **{flag: True})):
                    self.assertFalse(vision.check_frame(b"jpeg")["ok"])

    def test_answer_cannot_overwrite_the_verdict(self):
        with fake_model(dict(CLEAN, person=True, ok=True)):
            self.assertFalse(vision.check_frame(b"jpeg")["ok"])

    def test_missing_or_non_boolean_flag_fails_closed(self):
        for flag in vision.FLAGS:
            missing = {k: v for k, v in CLEAN.items() if k != flag}
            for ans in (missing, dict(CLEAN, **{flag: None}), dict(CLEAN, **{flag: "false"})):
                with self.subTest(flag=flag, answer=ans.get(flag, "<missing>")), fake_model(ans):
                    self.assertFalse(vision.check_frame(b"jpeg")["ok"])


class FrameGrab(unittest.TestCase):
    """The gate's frame source (media.grab_frame) must yield a frame for still images and for videos."""

    def _make(self, d: Path, name: str, extra: list[str]) -> str:
        import subprocess
        out = d / name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30", *extra,
                        str(out)], check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        return str(out)

    def test_still_image_yields_a_frame(self):
        # 2026-12-04: `-ss 0.000` before a JPEG input made ffmpeg encode nothing, so every NASA still was refused
        # ("frame grab failed") and the image fallback of pick_for_beat could never pass.
        import tempfile
        from studio import media
        with tempfile.TemporaryDirectory() as d:
            jpg = self._make(Path(d), "still.jpg", ["-frames:v", "1"])
            self.assertGreater(len(media.grab_frame(jpg, 0.0)), 1000)

    def test_video_yields_frames_at_start_and_later(self):
        import tempfile
        from studio import media
        with tempfile.TemporaryDirectory() as d:
            mp4 = self._make(Path(d), "clip.mp4", ["-t", "3", "-pix_fmt", "yuv420p"])
            for t in (0.0, 1.5):
                with self.subTest(t=t):
                    self.assertGreater(len(media.grab_frame(mp4, t)), 1000)


if __name__ == "__main__":
    unittest.main()
