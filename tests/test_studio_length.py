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
