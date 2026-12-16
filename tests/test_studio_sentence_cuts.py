"""Whole-sentence Shorts, task 1 (2026-12-16): the picture changes only between sentences.

Measured reason: the planet render cut "You'd think a planet hunt | needs light, a dot dimming a | star." because
assemble.sub_shots sliced each beat into equal pieces of time. Now the cuts sit in the pause after a sentence, short
sentences are grouped, a long sentence is one moving shot, and QC judges each shot against its own sentence.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_sentence_cuts -v
"""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from studio import assemble, media, qc

FRAME = 1 / media.FPS


def words(*sentences: tuple[str, float, float]) -> list[dict]:
    """One aligned word per token, spread evenly over each (text, start, end) sentence."""
    out = []
    for text, s, e in sentences:
        toks = text.split()
        step = (e - s) / len(toks)
        out += [{"word": t, "start": s + k * step, "end": s + (k + 1) * step} for k, t in enumerate(toks)]
    return out


def cut_times(span, durs):
    t, cuts = span[0], []
    for d in durs[:-1]:
        t += d
        cuts.append(t)
    return cuts


class SentenceShots(unittest.TestCase):
    def test_cuts_fall_in_the_pause_after_a_sentence(self):
        span = (10.0, 14.3)
        w = words(("Some planets are never seen.", 0.0, 2.0), ("Only felt.", 2.2, 4.1))
        durs = assemble.sentence_shots(span, w, 2.4)
        self.assertAlmostEqual(sum(durs), 4.3, delta=FRAME)
        cuts = cut_times(span, durs)
        self.assertEqual(len(cuts), 1)
        self.assertTrue(12.0 - FRAME <= cuts[0] <= 12.2 + FRAME, cuts)

    def test_long_sentence_is_one_shot(self):
        w = words(("So a future space observatory could detect a giant planet thousands of light years away.",
                   0.0, 7.3))
        self.assertEqual(len(assemble.sentence_shots((0.0, 7.3), w, 2.4)), 1)

    def test_short_sentences_are_grouped(self):
        w = words(("Can anything catch it?", 0.0, 0.9), ("Yes.", 1.0, 2.0), ("A future observatory could.", 2.1, 4.1))
        durs = assemble.sentence_shots((0.0, 4.1), w, 2.4)
        self.assertGreaterEqual(min(durs), assemble.MIN_SHOT_SEC - FRAME, durs)
        self.assertLessEqual(max(durs), 2.4 + FRAME, durs)

    def test_tail_under_min_joins_previous(self):
        w = words(("A pair of dead stars shakes space like a drum.", 0.0, 2.3), ("It never stops.", 2.4, 3.4))
        durs = assemble.sentence_shots((0.0, 3.4), w, 2.4)
        self.assertGreaterEqual(min(durs), assemble.MIN_SHOT_SEC - FRAME, durs)

    def test_short_long_short_does_not_become_one_long_still(self):
        # review 2026-12-16: 0.9 + 5.1 + 0.9 s sentences used to merge into one 7.5 s picture that QC let through
        w = words(("It spins.", 0.0, 0.9),
                  ("Its beams sweep the sky like a lighthouse over a dark and silent sea.", 1.2, 6.3),
                  ("Watch this.", 6.6, 7.5))
        durs = assemble.sentence_shots((0.0, 7.5), w, 3.0)
        self.assertGreater(len(durs), 1, durs)
        self.assertLessEqual(max(durs), 5.1 + assemble.HOLD_SLACK_SEC + FRAME, durs)
        self.assertGreaterEqual(min(durs), assemble.SPLIT_FLOOR_SEC - FRAME, durs)

    def test_hold_limit_follows_the_longest_sentence_in_the_shot(self):
        long_one = words(("So a future space observatory could detect a giant planet thousands of light years away.",
                          0.0, 7.3))
        self.assertEqual(assemble.shot_hold_limits((0.0, 7.3), long_one, [7.3], 3.0), [7.3 + assemble.HOLD_SLACK_SEC])
        three = words(("It spins.", 0.0, 0.9),
                      ("Its beams sweep the sky like a lighthouse over a dark and silent sea.", 1.2, 6.3),
                      ("Watch this.", 6.6, 7.5))
        self.assertLess(assemble.shot_hold_limits((0.0, 7.5), three, [7.5], 3.0)[0], 7.5)
        self.assertEqual(assemble.shot_hold_limits((0.0, 4.0), [], [2.0, 2.0], 2.4), [2.4, 2.4])

    def test_no_words_falls_back_to_equal_slices(self):
        self.assertEqual(assemble.sentence_shots((3.6, 7.6), [], 2.4), assemble.sub_shots((3.6, 7.6), 2.4))

    def test_role_max_shot_keeps_todays_values(self):
        self.assertEqual(assemble.role_max_shot("twist", deep_70s=False), assemble.MAX_SHOT_SEC)
        self.assertEqual(assemble.role_max_shot("mechanism", deep_70s=True), assemble.DEEP70S_CALM_MAX_SHOT_SEC)
        self.assertEqual(assemble.role_max_shot("hook", deep_70s=True), assemble.DEEP70S_FAST_MAX_SHOT_SEC)

    def test_role_shots_use_sentences_when_words_are_given(self):
        w = words(("So a future space observatory could detect a giant planet thousands of light years away.",
                   0.0, 7.3))
        self.assertEqual(len(assemble.sub_shots_for_role((0.0, 7.3), "mechanism", words=w)), 1)
        self.assertEqual(len(assemble.sub_shots_for_role((0.0, 7.3), "mechanism")), 4)


class ShotLimits(unittest.TestCase):
    def checks(self, lens, holds, same=False):
        picks, t = [], 0.0
        for k, (d, h) in enumerate(zip(lens, holds)):
            picks.append({"segment": f"s{k}.mp4", "span": [t, t + d], "media_type": "video", "src_w": 1920,
                          "src_h": 1080, "fit": "match", "asset_key": f"nasa:{k}",
                          **({"max_hold": h} if h is not None else {})})
            t += d
        dur = iter(lens)
        with mock.patch.object(qc.media, "duration", side_effect=lambda p: next(dur)), \
                mock.patch.object(qc.media, "video_band_jpeg", return_value=b""), \
                mock.patch.object(qc.media, "look_features", return_value=None), \
                mock.patch.object(qc.media, "look_similarity", return_value=(0.9, 0.9) if same else (0.1, 0.1)), \
                mock.patch.object(qc.media, "sharp_coverage", return_value=0.8), \
                mock.patch.object(qc.media, "loudness_and_peak", return_value=(-14.0, -2.0)):
            return [p.split(":")[0] for p in qc.mode_b_checks(Path("."), picks, Path("missing.mp4"),
                                                              max_shot=2.4)["problems"]]

    def test_a_shot_is_judged_by_its_own_limit(self):
        self.assertNotIn("SHOT_TOO_LONG", self.checks([7.3, 2.0], [7.3, 2.4]))
        self.assertIn("SHOT_TOO_LONG", self.checks([7.3, 2.0], [2.4, 2.4]))
        self.assertIn("SHOT_TOO_LONG", self.checks([7.3, 2.0], [None, None]))

    def test_a_same_look_run_is_limited_by_its_longest_sentence(self):
        self.assertIn("VISUAL_HOLD", self.checks([7.3, 2.0], [7.3, 2.4], same=True))
        self.assertNotIn("VISUAL_HOLD", self.checks([7.3, 2.0], [7.3, 2.4], same=False))


if __name__ == "__main__":
    unittest.main()
