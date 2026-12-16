"""Five 70-second story blueprints, tournament idea validation, and Two-Wave RAS craft checks."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import blueprints, craft, ideas  # noqa: E402
from studio.ledger import Ledger  # noqa: E402
from studio.script import Script  # noqa: E402


class BlueprintsAndCraft70sTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.ledger = Ledger(self.base / "l.sqlite3")
        self.n = 0

    def _record_upload(self, *, topic: str, blueprint_id: str, lens: str) -> None:
        self.n += 1
        rid, vid, at = f"r{self.n}", f"v{self.n}", f"2026-12-{self.n:02d}T00:00:00+00:00"
        folder = self.base / rid
        folder.mkdir()
        doc = {
            "topic_key": topic,
            "blueprint_id": blueprint_id,
            "title": "Uploaded Short",
            "beats": [{"text": "Right now a star twists magnetic ropes."}],
            "idea": {"lens": lens, "levers": ["prediction_error", "open_task"]},
        }
        (folder / "script.json").write_text(json.dumps(doc), encoding="utf-8")
        video = folder / "v.mp4"
        video.write_bytes(b"0")
        self.ledger.record_render(
            {
                "render_id": rid,
                "channel": "mode_b",
                "topic_key": topic,
                "script_sha256": "0" * 64,
                "video_path": str(video),
                "video_sha256": "0" * 64,
                "receipt_json": {},
                "qc_json": {},
                "status": "QC_PASSED",
                "created_at": at,
            }
        )
        with self.ledger.connect(immediate=True) as con:
            con.execute(
                "INSERT INTO uploads(upload_id, render_id, channel, status, video_id, claim_owner, claimed_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (f"u{rid}", rid, "mode_b", "PUBLIC", vid, "t", at),
            )

    def test_select_tournament_triad_picks_3_distinct_non_resting_blueprints_lenses_and_openings(self):
        self._record_upload(topic="mars-canyon", blueprint_id="mechanism_to_extreme", lens="wrong_belief")
        self._record_upload(topic="jupiter-storm", blueprint_id="unit_breaker_scale", lens="zoom_out")
        triad = blueprints.select_tournament_triad(self.ledger, "mode_b")
        self.assertEqual(len(triad), 3)
        bp_ids = {t["blueprint_id"] for t in triad}
        self.assertEqual(len(bp_ids), 3)
        self.assertNotIn("mechanism_to_extreme", bp_ids)
        self.assertNotIn("unit_breaker_scale", bp_ids)
        self.assertEqual(len({t["lens"] for t in triad}), 3)
        self.assertEqual(len({t["opening_kind"] for t in triad}), 3)

    def test_ideas_accepts_3_real_tournament_openings_and_refuses_resting_blueprint(self):
        base_doc = {
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "duration_mode": "deep_70s",
            "blueprint_id": "detective_false_lead",
            "topic_key": "corona-heat-mystery",
            "title": "Why the Sun's Halo Is 300 Times Hotter",
            "hook_text": "300 times hotter outside?",
            "beats": [
                {
                    "role": "hook",
                    "footage": "sun corona",
                    "text": "Why does the Sun grow 300 times hotter after you leave its glowing surface?",
                },
                {
                    "role": "setup",
                    "footage": "campfire",
                    "text": "Walk away from any campfire on Earth, and the air around your hands cools within steps.",
                },
                {
                    "role": "twist",
                    "footage": "solar eclipse",
                    "text": "But above the solar surface, the thin outer corona leaps past 1,000,000 degrees while the surface below stays far cooler.",
                },
                {
                    "role": "mechanism",
                    "footage": "alfven waves",
                    "text": "That cooler surface cannot push heat uphill into a hotter crown, because ordinary heat flow always runs from hot to cold.",
                },
                {
                    "role": "mechanism",
                    "footage": "magnetic waves",
                    "text": "Instead, churning plasma at the surface shakes magnetic lines, launching waves upward into the thin crown.",
                },
                {
                    "role": "mechanism",
                    "footage": "coronal loops",
                    "text": "As those waves climb into thinner gas, they steepen and snap like ocean surf, dumping stored magnetic energy as sudden heat.",
                },
                {
                    "role": "escalation",
                    "footage": "parker probe",
                    "text": "Parker Solar Probe plunged inside that crown, watching violent magnetic switchbacks whip past its shield at 700,000 kilometers per hour.",
                },
                {
                    "role": "climax",
                    "footage": "solar wind",
                    "text": "Those magnetic switchbacks accelerate the solar wind, inflating a bubble 120 times wider than Earth's orbit that shields every planet.",
                },
                {
                    "role": "payoff",
                    "footage": "earth sky",
                    "text": "Every solar gust brushing Earth's sky tonight was born inside that superheated outer crown.",
                },
                {
                    "role": "loop",
                    "footage": "sun corona",
                    "text": "So step away from the surface, and ask why...",
                },
            ],
            "description": "Parker Solar Probe and why the solar corona burns far hotter than the surface below.",
            "idea": {
                "lens": "detective",
                "levers": ["curiosity_gap", "open_task"],
                "viewer": "curious science viewers",
                "promise": "solve why the Sun's outer atmosphere is hotter than its surface",
                "payoff": "magnetic switchbacks and wave damping explain the jump",
                "openings": [
                    {"lens": "detective", "text": "Why does the Sun grow 300 times hotter after you leave its glowing surface?"},
                    {"lens": "wrong_belief", "text": "You would cool down closer to the Sun's surface than inside its outer halo."},
                    {"lens": "swap", "text": "Step away from a campfire and feel the air turn three hundred times hotter."},
                ],
                "chosen": 0,
            },
        }
        s = Script.model_validate(base_doc)
        self.assertEqual(ideas.problems(s, self.ledger, "mode_b"), [])
        self.assertEqual(craft.climax_index(s), 7)
        chain = craft.given_new_chain([b.text for b in s.beats])
        self.assertGreaterEqual(chain["linked_pairs"], 4)
        self.assertGreater(chain["sentence_word_std"], 2.0)

        sc = craft.script_score(s, pace=0.845)
        self.assertGreaterEqual(sc["score"], 40.0, sc)
        self.assertEqual(craft.bible_problems(sc, raw_beats=[b.text for b in s.beats], duration_mode="deep_70s"), [])

        # Recording a recent upload with the same blueprint puts it to rest for 2 uploads
        self._record_upload(topic="other-mystery", blueprint_id="detective_false_lead", lens="other_sense")
        probs_after = ideas.problems(s, self.ledger, "mode_b")
        self.assertTrue(any(p.startswith("IDEA_BLUEPRINT_RESTING:") for p in probs_after), probs_after)


if __name__ == "__main__":
    unittest.main()
