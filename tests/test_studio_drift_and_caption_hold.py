"""Operator 2026-12-18 ("Да, направи я"), the magician Zoom Out review:
- the first 10 s held a still Earth while the voice set up the trick: a ladder may open with `opening: drift`, the
  camera pulling back from a close Earth from 0:00 until the first rung's number is spoken;
- the caption "COPPERFIELD?" showed for 0.1 s (the aligner ended the word early, the next line started 0.74 s later):
  a caption line's last word stays on screen until the next line starts, for at most CAPTION_HOLD_SEC."""

from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_studio_ladder as T  # noqa: E402
from test_studio_captions_v3 import _events  # noqa: E402
from test_studio_ladder import drawn_sprites  # noqa: E402

from studio import assemble, ladder  # noqa: E402


def drift_plan():
    d = T.doc()
    d["ladder"]["opening"] = "drift"
    steps, probs = T.resolved(d)
    assert not probs, probs
    scene = ladder.build_scene(steps)
    w = T.words(d)
    tl, probs = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1)
    return scene, tl, probs, w


class Drift(unittest.TestCase):
    def test_the_camera_pulls_back_from_0_until_the_first_number(self):
        scene, tl, probs, w = drift_plan()
        self.assertEqual(probs, [])
        first = scene.steps[0]
        t_num = w[first.i_num]["start"]
        self.assertEqual(tl.to_json()["drift"], [0.0, round(t_num, 3)])
        p = ladder.Painter(scene, tl, drawn_sprites(scene), hud_from=2.6)
        w0, w1, w_end = p.camera(0.0)[0], p.camera(min(1.0, t_num / 2))[0], p.camera(t_num)[0]
        rung = scene.views[first.id][0]
        self.assertLess(w0, rung * 0.7)                       # it opens close
        self.assertGreater(w1, w0 * 1.02)                     # and is visibly moving out within the first second
        self.assertTrue(math.isclose(w_end, rung, rel_tol=1e-6))  # it lands on the rung's framing on its number

    def test_a_ladder_without_drift_keeps_its_timeline(self):
        scene, (tl, probs), _ = T.plan()
        self.assertEqual(probs, [])
        self.assertNotIn("drift", tl.to_json())


class CaptionHold(unittest.TestCase):
    def _ass(self, words):
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / "c.ass"
            assemble.build_ass(words, "HOOK", 0.1, ass)
            return [e for e in _events(ass) if "HOOK" not in e[2]]

    def test_a_clipped_last_word_stays_until_the_next_line(self):
        words = [{"word": "elephant.", "start": 1.3, "end": 2.45}, {"word": "Copperfield?", "start": 2.62, "end": 2.72},
                 {"word": "The", "start": 3.46, "end": 3.48}, {"word": "Statue", "start": 3.6, "end": 3.84}]
        ev = self._ass(words)
        self.assertAlmostEqual(max(e[1] for e in ev if "COPPERFIELD" in e[2]), 3.46, places=2)

    def test_a_long_silence_does_not_keep_the_line_forever(self):
        words = [{"word": "Gone.", "start": 10.0, "end": 10.3}, {"word": "Next", "start": 14.0, "end": 14.3}]
        ev = self._ass(words)
        self.assertAlmostEqual(max(e[1] for e in ev if "GONE" in e[2]), 10.3 + assemble.CAPTION_HOLD_SEC, places=2)


if __name__ == "__main__":
    unittest.main()
