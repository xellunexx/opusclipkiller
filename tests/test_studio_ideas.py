"""Idea engine: competing openings are required and recent lenses, subjects, formats and openings are refused."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import config, diversity, ideas  # noqa: E402
from studio.ledger import Ledger  # noqa: E402
from studio.script import Script  # noqa: E402

OPENINGS = [
    {"lens": "message", "text": "Whisper to this old spacecraft and wait two days."},
    {"lens": "object_diary", "text": "A gold record is drifting between stars."},
    {"lens": "your_body", "text": "Your phone holds far more memory than this explorer."},
    {"lens": "detective", "text": "Why did a probe suddenly speak nonsense?"},
    {"lens": "hidden_motion", "text": "Nothing built by people has travelled farther."},
]


def make(**over) -> Script:
    idea = {"lens": "message", "levers": ["self_relevance", "human_scale"], "viewer": "people who wait for replies",
            "promise": "you learn how long a reply takes", "payoff": "the wait is shown and explained",
            "openings": OPENINGS, "chosen": 0}
    idea.update(over.pop("idea", {}))
    doc = {"schema_version": "studio.script.v2", "channel": "mode_b", "topic_key": "voyager-reply-wait",
           "title": "This Spacecraft Answers Late", "hook_text": "Reply in two days?",
           "beats": [{"text": "Whisper to this old spacecraft and wait two days.", "footage": "voyager"},
                     *({"text": "The signal crawls home.", "footage": "voyager"} for _ in range(4))],
           "description": "A short about a very patient spacecraft.", "idea": idea}
    doc.update(over)
    return Script.model_validate(doc)


class IdeasTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.ledger = Ledger(self.base / "l.sqlite3")
        self.n = 0

    def upload(self, *, topic: str, text: str, lens: str | None = None, levers=None, ladder=False,
               stayed: float | None = None, views: int = 500) -> None:
        """Each call is newer than the one before."""
        self.n += 1
        rid, vid, at = f"r{self.n}", f"v{self.n}", f"2026-12-{self.n:02d}T00:00:00+00:00"
        folder = self.base / rid
        folder.mkdir()
        doc = {"topic_key": topic, "title": "", "beats": [{"text": text}]}
        if lens:
            doc["idea"] = {"lens": lens, "levers": levers or []}
        if ladder:
            doc["ladder"] = {"rungs": [{"id": "x", "kind": "body", "label": f"Thing {self.n}"}]}
        (folder / "script.json").write_text(json.dumps(doc), encoding="utf-8")
        video = folder / "v.mp4"
        video.write_bytes(b"0")
        self.ledger.record_render({"render_id": rid, "channel": "mode_b", "topic_key": topic,
                                   "script_sha256": "0" * 64, "video_path": str(video), "video_sha256": "0" * 64,
                                   "receipt_json": {}, "qc_json": {}, "status": "QC_PASSED", "created_at": at})
        with self.ledger.connect(immediate=True) as con:
            con.execute("INSERT INTO uploads(upload_id, render_id, channel, status, video_id, claim_owner, claimed_at) "
                        "VALUES(?,?,?,?,?,?,?)", (f"u{rid}", rid, "mode_b", "PUBLIC", vid, "t", at))
            if stayed is not None:
                con.execute("INSERT INTO video_telemetry_snapshots(channel, video_id, pulled_at, views_analytics, "
                            "stayed_rate_pct) VALUES(?,?,?,?,?)", ("mode_b", vid, at, views, stayed))

    def codes(self, script) -> set[str]:
        return {p.split(":")[0] for p in ideas.problems(script, self.ledger, "mode_b")}

    def test_library_is_sound(self):
        lib = ideas.library()
        self.assertEqual({lv["stage"] for lv in lib["levers"].values()}, {"stop", "stay", "share"})
        for name, lv in lib["levers"].items():
            self.assertTrue(lv["source"] and lv["finding"] and lv["context"], name)
            self.assertTrue(lv["url"] or not lv["checked"], f"{name} is marked checked without a link")
        self.assertGreater(len(lib["lenses"]), lib["rotation"]["weak_lens_window"])  # never all resting

    def test_good_idea_passes(self):
        self.assertEqual(ideas.problems(make(), self.ledger, "mode_b"), [])

    def test_missing_idea_is_refused(self):
        self.assertEqual(self.codes(make().model_copy(update={"idea": None})), {"IDEA_MISSING"})

    def test_one_idea_in_five_wordings_is_refused(self):
        same = [{"lens": lens, "text": f"Whisper to this old spacecraft and wait {w}."}
                for lens, w in zip(("message", "clock", "ranking", "swap", "forecast"), "abcde")]
        self.assertTrue({"IDEA_SAME_OPENING", "IDEA_TOO_FEW"} <= self.codes(make(idea={"openings": same})))

    def test_library_example_may_not_be_copied(self):
        text = ideas.library()["lenses"]["message"]["example"].split(".")[0] + "."
        s = make(idea={"openings": [{"lens": "message", "text": text}, *OPENINGS[1:]]},
                 beats=[{"text": text, "footage": "voyager"}, *({"text": "The signal crawls home.", "footage": "voyager"} for _ in range(4))])
        self.assertIn("IDEA_COPIES_EXAMPLE", self.codes(s))

    def test_levers_need_a_stop_and_a_reason_to_go_on(self):
        self.assertIn("IDEA_LEVERS", self.codes(make(idea={"levers": ["self_relevance", "curiosity_gap"]})))

    def test_chosen_opening_must_be_spoken(self):
        self.assertIn("IDEA_NOT_SPOKEN", self.codes(make(idea={"chosen": 1, "lens": "object_diary"})))

    def test_lens_rests_then_returns(self):
        self.upload(topic="a", text="Quiet rocks glow.", lens="message")
        self.assertIn("IDEA_LENS_RESTING", self.codes(make()))
        for i, text in enumerate(("Why so dim?", "Watch dust.", "Cold iron sinks.", "Is ice loud?")):
            self.upload(topic=f"b{i}", text=text, lens="swap")
        self.assertNotIn("IDEA_LENS_RESTING", self.codes(make()))

    def test_subject_repeat_is_refused_even_without_a_ladder(self):
        self.upload(topic="voyager-leaves", text="Quiet rocks glow.")
        self.assertIn("IDEA_SUBJECT_REPEAT", self.codes(make()))

    def test_third_opening_of_the_same_kind_is_refused(self):
        s = make(beats=[{"text": "Why did a probe suddenly speak nonsense?", "footage": "voyager"},
                        *({"text": "The signal crawls home.", "footage": "voyager"} for _ in range(4))],
                 idea={"chosen": 3, "lens": "detective"})
        self.upload(topic="a", text="Why is rock red?")
        self.assertNotIn("IDEA_OPENS_THE_SAME", self.codes(s))
        self.upload(topic="b", text="Is ice loud?")
        self.assertIn("IDEA_OPENS_THE_SAME", self.codes(s))

    def test_used_opening_and_lever_set_are_refused(self):
        self.upload(topic="a", text="Whisper to this old spacecraft and wait.", lens="swap",
                    levers=["human_scale", "self_relevance"])
        self.assertTrue({"IDEA_OPENING_USED", "IDEA_LEVERS_REPEAT"} <= self.codes(make()))

    def test_ladder_rests_only_when_window_positive(self):
        from unittest import mock

        self.upload(topic="a", text="Quiet rocks glow.", lens="message", ladder=True)
        b_free = ideas.brief(self.ledger, "mode_b")
        self.assertFalse(b_free["avoid"]["ladder"])
        self.assertIn("zoom_out", [x["id"] for x in b_free["lenses"]])
        self.assertEqual(diversity.recommend_next_theme(self.ledger, "mode_b")["format"], "hyperframes_ladder")

        lib = ideas.library()
        lib["rotation"]["ladder_window"] = 2
        with mock.patch("studio.ideas.library", return_value=lib), \
             mock.patch("studio.diversity._ladder_window", return_value=2):
            b = ideas.brief(self.ledger, "mode_b")
            self.assertTrue(b["avoid"]["ladder"])
            self.assertNotIn("zoom_out", [x["id"] for x in b["lenses"]])
            self.assertEqual(diversity.recommend_next_theme(self.ledger, "mode_b")["format"], "nasa_footage")

    def test_lenses_are_judged_against_the_channel_median(self):
        for lens, rate in (("swap", 60), ("swap", 62), ("clock", 20), ("clock", 22), ("message", 40), ("ranking", 99)):
            self.upload(topic=f"t{self.n}", text="Quiet rocks glow.", lens=lens, stayed=rate,
                        views=5 if lens == "ranking" else 500)
        res = ideas.lens_results(ideas.history(self.ledger, "mode_b"))
        self.assertEqual(res["channel_median_stayed_pct"], 40)  # the 5-view video is not counted
        got = {k: v["verdict"] for k, v in res["lenses"].items()}
        self.assertEqual((got["swap"], got["clock"], got["message"], got["ranking"]),
                         ("promising", "weak", "too_early", "untested"))

    def test_pillar_keywords_match_whole_words(self):
        self.assertEqual(diversity.pillar_hits("x", "during a string of nights"), 0)
        self.assertEqual(diversity.classify_pillar("x", "the rings of Saturn"), "planetary_extremes")

    def test_gate_is_on_for_mode_b_only(self):
        self.assertTrue(config.channel("mode_b").idea_gate)
        self.assertFalse(config.channel("original").idea_gate)


if __name__ == "__main__":
    unittest.main()
