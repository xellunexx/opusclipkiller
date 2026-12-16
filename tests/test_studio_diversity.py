"""Unit tests for mode_b pillar rotation, anti-clone guard, and TTS number expansion."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.tts import expand_numbers_for_tts  # noqa: E402
from scripts.tts import expand_numbers_for_tts  # noqa: E402
from studio import diversity, voice  # noqa: E402
from studio.ledger import Ledger, utc_now  # noqa: E402


class _FakeLadder:
    def __init__(self, rungs):
        self.rungs = rungs


class _FakeScript:
    def __init__(self, topic_key: str, rungs: list[dict]):
        self.topic_key = topic_key
        self.ladder = _FakeLadder(rungs)
        self._doc = {"topic_key": topic_key, "ladder": {"rungs": rungs}}

    def model_dump(self, mode: str = "json"):
        return self._doc


def _record_uploaded_ladder(ledger: Ledger, base_dir: Path, render_id: str, topic_key: str,
                           rungs: list[dict], claimed_at: str) -> None:
    folder = base_dir / render_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "script.json").write_text(json.dumps({
        "topic_key": topic_key,
        "title": topic_key.replace("-", " "),
        "ladder": {"rungs": rungs},
        "beats": [],
    }), encoding="utf-8")
    video = folder / f"{topic_key}.mp4"
    video.write_bytes(b"00")
    ledger.record_render({
        "render_id": render_id,
        "channel": "mode_b",
        "topic_key": topic_key,
        "script_sha256": "0" * 64,
        "video_path": str(video),
        "video_sha256": "0" * 64,
        "receipt_json": {},
        "qc_json": {},
        "status": "QC_PASSED",
        "created_at": claimed_at,
    })
    with ledger.connect(immediate=True) as con:
        con.execute(
            "INSERT INTO uploads(upload_id, render_id, channel, status, claim_owner, claimed_at) VALUES(?,?,?,?,?,?)",
            (f"up-{render_id}", render_id, "mode_b", "PUBLIC_MANUAL", "test", claimed_at),
        )


class DiversityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.ledger = Ledger(self.base / "l.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_recommend_next_theme_rotates_away_from_recent_pillars(self):
        _record_uploaded_ladder(
            self.ledger, self.base, "r-earth", "zoom-out-earth-to-galaxy-scale",
            [{"id": "earth", "kind": "body", "label": "Earth"},
             {"id": "jupiter", "kind": "body", "label": "Jupiter"},
             {"id": "sun", "kind": "body", "label": "The Sun"}],
            "2026-12-14T23:00:00+00:00",
        )
        _record_uploaded_ladder(
            self.ledger, self.base, "r-sun", "sun-magnetic-field-twists-until-it-snaps",
            [],
            "2026-12-14T22:00:00+00:00",
        )
        rec = diversity.recommend_next_theme(self.ledger, "mode_b")
        self.assertNotIn(rec["recommended_pillar"], rec["recent_pillars"])
        self.assertEqual(rec["banned_opening_entity"], "earth")
        self.assertEqual(rec["recommended_pillar"], "black_holes_gravity")

    def test_clone_ladder_rejected_while_fresh_pillar_passes(self):
        _record_uploaded_ladder(
            self.ledger, self.base, "r-earth", "zoom-out-earth-to-galaxy-scale",
            [{"id": "earth", "kind": "body", "label": "Earth"},
             {"id": "jupiter", "kind": "body", "label": "Jupiter"},
             {"id": "sun", "kind": "body", "label": "The Sun"},
             {"id": "earth_orbit", "kind": "orbit", "label": "Earth's orbit"}],
            utc_now(),
        )
        clone = _FakeScript("jupiter-storm-earth-scale", [
            {"id": "earth", "kind": "body", "label": "Earth"},
            {"id": "jupiter", "kind": "body", "label": "Jupiter"},
            {"id": "sun", "kind": "body", "label": "Our Sun"},
            {"id": "jup_orbit", "kind": "orbit", "label": "Jupiter's orbit"},
        ])
        probs = diversity.check_diversity(clone, self.ledger, "mode_b")
        self.assertTrue(any("CLONE_OPENING_RUNG" in p for p in probs))
        self.assertTrue(any("CLONE_LADDER_CAST" in p for p in probs))

        fresh = _FakeScript("dead-star-to-black-hole-scale", [
            {"id": "neutron", "kind": "body", "label": "Neutron Star"},
            {"id": "sgr_a", "kind": "body", "label": "Sagittarius A*"},
            {"id": "ly", "kind": "ruler", "label": "One Light-Year"},
            {"id": "m87", "kind": "star", "label": "Messier 87"},
            {"id": "qso", "kind": "star", "label": "QSO J0313-1806"},
        ])
        self.assertEqual(diversity.check_diversity(fresh, self.ledger, "mode_b"), [])


class TtsNumberExpansionTests(unittest.TestCase):
    def test_expand_numbers_for_tts(self):
        self.assertEqual(
            expand_numbers_for_tts("Your world: 12,756 kilometers."),
            "Your world: twelve thousand seven hundred fifty-six kilometers.",
        )
        self.assertEqual(
            expand_numbers_for_tts("Light travels 9.5 trillion kilometers past M87 and TON 618."),
            "Light travels nine point five trillion kilometers past M87 and TON 618.",
        )
        self.assertEqual(
            expand_numbers_for_tts("Only 20 kilometers wide, yet 26,000 light-years away."),
            "Only twenty kilometers wide, yet twenty-six thousand light-years away.",
        )

    def test_spoken_word_count_matches_expanded_numbers(self):
        text = "Horizon 12.5 million, plasma 156 million, span 24,000 light-years."
        # 12.5 -> three, 156 -> four, 24,000 -> three -> 17 total spoken tokens
        self.assertEqual(voice.spoken_word_count(text), 17)


if __name__ == "__main__":
    unittest.main()
