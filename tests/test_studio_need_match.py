"""A clip that cannot win costs one frame (2026-12-18). Once a beat holds a fallback, only a full match can replace it,
and a match needs every frame to fit; so the frame gate stops at the first frame off the line instead of judging the
rest. The male planet render spent 623 model questions on 28 shots, most of them on clips that never fit."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import footage  # noqa: E402

LINE = "WASP-76b rains iron."
MISS = {"ok": False, "fallback_ok": True}


def gate(**kw):
    asked = []

    def check_frame(jpeg):
        asked.append("safety")
        return {"ok": True}

    def check_fit(jpeg, words):
        asked.append(words)
        return dict(MISS) if words == LINE else {"ok": True, "fallback_ok": True}

    with mock.patch.object(footage.media, "grab_frame", side_effect=lambda src, t, band=False: b"x"), \
            mock.patch.object(footage.vision, "check_frame", side_effect=check_frame), \
            mock.patch.object(footage.vision, "check_fit", side_effect=check_fit):
        status, checks, _ = footage._frames_ok("src", 10.0, 4.0, LINE, "hot Jupiter", **kw)
    return status, checks, asked


class NeedMatchStopsAtTheFirstMiss(unittest.TestCase):
    def test_with_a_fallback_held_an_off_line_clip_costs_one_frame(self):
        status, checks, asked = gate(need_match=True)
        self.assertEqual(status, "no_match")
        self.assertEqual(asked, ["safety", LINE])          # no topic question, no further frames
        self.assertEqual(len(checks), 1)

    def test_without_a_fallback_every_frame_is_still_judged(self):
        status, checks, asked = gate()
        self.assertEqual(status, "no_match")
        self.assertEqual(len(checks), len(footage.sample_times(10.0, 4.0)))
        self.assertIn("hot Jupiter", asked)                # the subject check that qualifies a fallback


if __name__ == "__main__":
    unittest.main()
