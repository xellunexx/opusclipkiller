"""PRIVATE_SOAKING publish schedule de-collision and DEEP_70S experiment arm cutover."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import craft, experiments, publish  # noqa: E402
from studio.ledger import Ledger  # noqa: E402


class PublishAndArm70sTests(unittest.TestCase):
    def test_next_peak_publish_at_advances_past_occupied_soaking_slots(self):
        now = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
        first = publish.next_peak_publish_at(now, min_soak_hours=24.0, target_hour_utc=20)
        self.assertEqual(first, "2026-12-17T20:00:00Z")
        second = publish.next_peak_publish_at(now, min_soak_hours=24.0, target_hour_utc=20, occupied_isos=[first])
        self.assertEqual(second, "2026-12-18T20:00:00Z")
        third = publish.next_peak_publish_at(
            now, min_soak_hours=24.0, target_hour_utc=20, occupied_isos=[first, second]
        )
        self.assertEqual(third, "2026-12-19T20:00:00Z")

    def test_recommend_next_arm_cuts_over_to_deep_70s_on_mode_b_while_keeping_original_bandit(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = Ledger(Path(d) / "l.sqlite3")
            mb = experiments.recommend_next_arm(ledger, "mode_b")
            self.assertEqual(mb["recommended_arm"], "DEEP_70S")
            self.assertEqual(mb["duration_range_sec"], [65, 74])
            self.assertEqual(mb["mode"], "cutover_deep_70s")
            orig = experiments.recommend_next_arm(ledger, "original")
            self.assertIn(orig["recommended_arm"], ("SHORT", "STANDARD"))

    def test_detect_ai_tells_word_boundary_does_not_flag_tangled_as_ngl(self):
        clean = craft.detect_ai_tells(["Tangled magnetic lines snap at a single sharp angle."])
        self.assertEqual(clean["sincerity_markers"], [])
        slang = craft.detect_ai_tells(["Ngl, this flare is massive."])
        self.assertEqual(len(slang["sincerity_markers"]), 1)


if __name__ == "__main__":
    unittest.main()
