"""Narration length: the estimate counts what the voice SAYS, and the render stops on the measured length.

Measured 2026-12-04: the written-word estimate said 54.3 s for the v3 eggs narration; Kokoro spoke 67.8 s (QC
DURATION). '$1.20', 'June 2019', '419%' are 1-2 written tokens but 3-5 spoken words. tests/fixtures/voice_lengths.json
holds the four distinct narrations rendered so far with their measured audio length (am_michael, speed 1.1)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from studio import script as sc

MEASURED = json.loads((Path(__file__).parent / "fixtures" / "voice_lengths.json").read_text(encoding="utf-8"))


class Estimate(unittest.TestCase):
    def test_estimate_within_measured_error_on_every_render(self):
        for m in MEASURED:
            with self.subTest(m["render"]):
                est = sc.estimate_seconds(m["text"])
                self.assertLessEqual(abs(est - m["audio_s"]) / m["audio_s"], sc.EST_ERR, (est, m["audio_s"]))

    def test_numbers_count_as_spoken(self):
        plain = "Eggs got much more expensive over these years and then they came down again."
        nums = "Eggs rose from $1.20 in June 2019 to $6.23 a dozen in March 2025, up 419%."
        self.assertGreater(sc.estimate_seconds(nums), sc.estimate_seconds(plain))

    def test_gate_allows_for_the_error(self):
        too_long = next(m for m in MEASURED if m["audio_s"] > sc.MAX_SEC)
        self.assertTrue(sc.length_problems(sc.estimate_seconds(too_long["text"])))
        self.assertEqual(sc.length_problems(40.0), [])
        self.assertTrue(sc.length_problems(sc.MAX_SEC / (1 + sc.EST_ERR) + 0.5))  # inside MAX but not with error


class MeasuredGate(unittest.TestCase):
    def test_measured_audio_outside_limits_is_a_problem(self):
        self.assertEqual(sc.measured_length_problems(49.08), [])
        p = sc.measured_length_problems(67.8)
        self.assertTrue(p and p[0].startswith("NARRATION_MEASURED:"), p)
        self.assertIn("cut", p[0])
        self.assertTrue(sc.measured_length_problems(20.0)[0].startswith("NARRATION_MEASURED:"))


if __name__ == "__main__":
    unittest.main()


class LengthTargets(unittest.TestCase):
    """Measured 2026-12-16, live contest ct-20261216T204259-28dca9: all five drafts followed the writer's fixed
    "178 to 192 spoken words" and the gate measured them at 77.5-87.1 s against 63.0-72.2 s. Length depends on the
    sounds (numbers read as several words), so the target comes from the gate's own model and the script's own pace."""

    def test_a_length_refusal_names_a_word_target_measured_on_that_script(self):
        p = sc.length_problems(87.1, min_sec=58.0, max_sec=78.0, words=184)[0]
        lo, hi = 58.0 / (1 - sc.EST_ERR), 78.0 / (1 + sc.EST_ERR)
        self.assertIn(f"about {round(184 * (lo + hi) / 2 / 87.1)} spoken words", p)

    def test_without_a_word_count_it_names_seconds_only(self):
        p = sc.length_problems(87.1, min_sec=58.0, max_sec=78.0)[0]
        self.assertIn("cut about 15 s", p)
        self.assertNotIn("spoken words", p)

    def test_the_word_budget_follows_the_gate_model(self):
        roles = ["hook", "setup", "twist", "mechanism", "mechanism", "escalation", "climax", "payoff", "loop"]
        text = "Your phone could not reach it before lunch, because light itself needs a whole day to get there."
        lo, hi = sc.word_budget(text, 0.887, roles, 58.0, 78.0)
        self.assertLess(lo, hi)
        spw = sc.estimate_seconds(text) * 0.887 * sc.DEEP70S_PAUSE_FACTOR / len(text.split())
        est_hi = hi * spw + sum(__import__("studio.voice", fromlist=["x"]).beat_gaps(len(roles), 2, climax=6, deep_70s=True))
        self.assertLessEqual(est_hi, 78.0 / (1 + sc.EST_ERR))
        old = sc.DEEP70S_PAUSE_FACTOR
        try:  # the budget moves when the gate's model moves
            sc.DEEP70S_PAUSE_FACTOR = old * 1.2
            self.assertLess(sc.word_budget(text, 0.887, roles, 58.0, 78.0)[1], hi)
        finally:
            sc.DEEP70S_PAUSE_FACTOR = old
