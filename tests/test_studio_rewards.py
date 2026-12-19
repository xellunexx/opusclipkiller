"""Reward map (operator, 2026-12-19): a film's payoffs are written down before it is drawn, every gap it opens closes
inside the film, and after upload the retention curve is read around each one (H1-H3)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio.drawn import make, rewards  # noqa: E402

NARR = ["The last planet could stop an invasion.", "Remember this number: seven.",
        "Neptune throws your hat at supersonic speed.", "Venus is a spa with acid.",
        "Seven is the number of planets that would kill you.", "That is your weapon."]
WORDS = [{"word": w, "start": i * 1.0, "end": i * 1.0 + 0.8} for i, w in enumerate(" ".join(NARR).split())]
MAP = [{"kind": "open", "id": "weapon", "at": "could stop an invasion"},
       {"kind": "tease", "id": "seven", "at": "Remember this number"},
       {"kind": "quick", "at": "throws your hat", "size": 1},
       {"kind": "quick", "at": "a spa with acid", "size": 2},
       {"kind": "pay", "closes": "seven", "at": "Seven is the number", "size": 2},
       {"kind": "pay", "closes": "weapon", "at": "That is your weapon", "size": 3}]


class Check(unittest.TestCase):
    def test_a_good_map_passes(self):
        self.assertEqual(rewards.check(MAP, NARR), [])

    def test_every_gap_closes_inside_the_film(self):
        probs = rewards.check(MAP[:-1], NARR)
        self.assertTrue(any(p.startswith("REWARD_UNCLOSED:weapon") for p in probs), probs)

    def test_a_pay_must_follow_the_gap_it_closes(self):
        bad = [MAP[0], {"kind": "pay", "closes": "seven", "at": "Remember this number"},
               {"kind": "tease", "id": "seven", "at": "Seven is the number"}, MAP[-1]]
        probs = rewards.check(bad, NARR)
        self.assertTrue(any(p.startswith("REWARD_CLOSES_UNKNOWN:seven") for p in probs), probs)

    def test_kinds_phrases_and_one_opening_gap(self):
        bad = [{"kind": "jackpot", "at": "Venus is a spa"}, {"kind": "quick", "at": "not in the film"}]
        probs = " ".join(rewards.check(bad, NARR))
        for code in ("REWARD_KIND", "CUE_NOT_SPOKEN", "REWARD_NO_OPEN"):
            self.assertIn(code, probs)

    def test_make_check_reads_the_map_and_writer_docs_must_have_one(self):
        doc = {"topic_key": "hostile-test", "narration": NARR, "surfaces": {"title": "T" * 12, "description": "d"},
               "film": {"format": "short_9x16", "scenes": [{"at": "The last planet", "items": []}]}}
        self.assertNotIn("REWARDS_MISSING", " ".join(make.check(doc, None)))
        self.assertIn("REWARDS_MISSING", " ".join(make.check(doc, None, require_rewards=True)))
        self.assertIn("REWARD_UNCLOSED", " ".join(make.check({**doc, "rewards": MAP[:-1]}, None)))
        self.assertEqual([p for p in make.check({**doc, "rewards": MAP}, None) if p.startswith("REWARD")], [])


class Timeline(unittest.TestCase):
    def test_times_and_advice(self):
        t = rewards.timeline(MAP, WORDS, duration=40.0)
        self.assertEqual([e["t"] for e in t["events"]], [3.0, 7.0, 12.0, 20.0, 24.0, 34.0])
        self.assertEqual(t["gaps"], [8.0, 4.0, 10.0])
        self.assertEqual(t["advice"], [])          # opens at 3 s, closes at 85%, no gap over 10 s, no metronome

    def test_a_late_open_an_early_close_and_a_long_gap_are_flagged(self):
        words = [{"word": w, "start": i * 5.0, "end": i * 5.0 + 0.8} for i, w in enumerate(" ".join(NARR).split())]
        adv = " ".join(rewards.timeline(MAP, words, duration=300.0)["advice"])
        for code in ("OPEN_LATE", "BIG_CLOSE_EARLY", "REWARD_GAP"):
            self.assertIn(code, adv)

    def test_a_metronome_is_flagged(self):
        evs = [{"kind": "quick", "at": p} for p in ("number seven", "your hat", "speed Venus")]
        self.assertIn("REWARD_METRONOME", " ".join(rewards.timeline(evs, WORDS, duration=40.0)["advice"]))
        burst = [{"kind": "quick", "at": p} for p in ("throws your", "hat at", "supersonic speed")]
        self.assertNotIn("REWARD_METRONOME", " ".join(rewards.timeline(burst, WORDS, duration=40.0)["advice"]))


class Analyze(unittest.TestCase):
    def _curve(self, duration, fn):
        return [{"elapsedVideoTimeRatio": k / 100, "audienceWatchRatio": fn(k / 100 * duration)} for k in range(101)]

    def test_slopes_around_events_and_the_three_hypotheses(self):
        # flat while the tease is open (7-24 s), steep right after each pay
        def ret(t):
            r = 1.0 - 0.02 * min(t, 7)
            if t > 24:
                r -= 0.03 * min(t - 24, 3)
            if t > 34:
                r -= 0.03 * min(t - 34, 3)
            return r
        tl = rewards.timeline(MAP, WORDS, duration=40.0)
        a = rewards.analyze(tl, self._curve(40.0, ret), duration=40.0)
        ev = {e["at"]: e for e in a["events"]}
        self.assertLess(ev["Seven is the number"]["slope_after"], ev["Seven is the number"]["slope_before"])
        self.assertEqual(a["h1"]["direction"], "supported")   # flatter while a tease is open
        self.assertIn(a["h2"]["direction"], ("supported", "not_supported", "no_contrast"))
        self.assertIn("n_pay", a["h3"])
        self.assertIn("direction only", a["note"])

    def test_no_curve_no_numbers(self):
        a = rewards.analyze(rewards.timeline(MAP, WORDS, duration=40.0), [], duration=40.0)
        self.assertEqual(a["status"], "no_curve")


class RenderFolder(unittest.TestCase):
    def test_reads_the_map_and_curve_a_render_folder_keeps(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "rewards.json").write_text(json.dumps(rewards.timeline(MAP, WORDS, duration=40.0)), encoding="utf-8")
            self.assertEqual(rewards.for_render(p)["status"], "no_curve")
            pts = [{"elapsedVideoTimeRatio": k / 100, "audienceWatchRatio": 1 - k / 200} for k in range(101)]
            (p / "retention_curve.json").write_text(json.dumps({"duration": 40.0, "points": pts}), encoding="utf-8")
            self.assertEqual(rewards.for_render(p)["status"], "ok")
            self.assertIsNone(rewards.for_render(Path(d) / "nothing"))

    def test_the_channel_lists_uploaded_films_that_kept_a_map(self):
        from studio.ledger import Ledger, utc_now
        with tempfile.TemporaryDirectory() as d:
            ledger = Ledger(Path(d) / "l.sqlite")
            for rid, vid, has_map in (("r-map", "V1", True), ("r-old", "V2", False)):
                folder = Path(d) / rid
                folder.mkdir()
                if has_map:
                    (folder / "rewards.json").write_text(json.dumps(rewards.timeline(MAP, WORDS, duration=40.0)),
                                                         encoding="utf-8")
                ledger.record_render({"render_id": rid, "channel": "mode_b", "topic_key": rid, "script_sha256": "0" * 64,
                                      "video_path": str(folder / "film.mp4"), "video_sha256": "0" * 64,
                                      "receipt_json": {}, "qc_json": {}, "status": "QC_PASSED", "created_at": utc_now()})
                with ledger.connect(immediate=True) as con:
                    con.execute("INSERT INTO uploads(upload_id, render_id, channel, status, video_id, remote_channel_id, "
                                "claim_owner, claimed_at, uploaded_at) VALUES(?,?,?,?,?,?,?,?,?)",
                                ("u-" + rid, rid, "mode_b", "PUBLIC", vid, "UC", "t", utc_now(), utc_now()))
            got = rewards.for_channel(ledger, "mode_b")
            self.assertEqual([(g["video_id"], g["status"]) for g in got], [("V1", "no_curve")])


if __name__ == "__main__":
    unittest.main()
