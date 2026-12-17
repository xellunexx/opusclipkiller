"""Loop-ending experiment (spec docs/superpowers/specs/2026-12-17-loop-ending-experiment-design.md)."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from studio import ending
from studio.config import EndingExperimentConfig, load_channels
from studio.ledger import Ledger

ZOOM = ["This is everything you have ever known. Now zoom out.", "The Earth shrinks to a dot.",
        "And somewhere inside it, a single dot. Because…"]


def _ch(enabled=True, since=date(2026, 12, 17)):
    return SimpleNamespace(ending_experiment=EndingExperimentConfig(enabled=enabled, since=since))


class Chooser(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _put(self, name, arm, mtime=None):
        p = self.dir / name
        p.write_text(json.dumps({"ending_arm": arm} if arm else {}), encoding="utf-8")
        if mtime:
            os.utime(p, (mtime, mtime))

    def test_choose_arm_is_none_when_the_experiment_is_off(self):
        self.assertIsNone(ending.choose_arm(SimpleNamespace(ending_experiment=None), self.dir))
        self.assertIsNone(ending.choose_arm(_ch(enabled=False), self.dir))
        self.assertIsNone(ending.choose_arm(SimpleNamespace(), self.dir))

    def test_choose_arm_takes_the_arm_with_fewer_scripts_since_the_start(self):
        self._put("2026-12-18-a.json", "loop")
        self._put("2026-12-19-b.json", "loop")
        self._put("2026-12-20-c.json", "closed")
        self._put("2026-12-10-old.json", "closed")
        self._put("2026-12-10-old2.json", "closed")
        self.assertEqual(ending.choose_arm(_ch(), self.dir), "closed")

    def test_choose_arm_on_a_tie_takes_the_opposite_of_the_latest(self):
        self._put("2026-12-18-a.json", "loop")
        self._put("2026-12-19-b.json", "closed")
        self.assertEqual(ending.choose_arm(_ch(), self.dir), "loop")

    def test_choose_arm_starts_with_loop(self):
        self.assertEqual(ending.choose_arm(_ch(), self.dir), "loop")
        self._put("2026-12-18-x.json", None)
        self.assertEqual(ending.choose_arm(_ch(), self.dir), "loop")
        self.assertEqual(ending.choose_arm(_ch(), self.dir / "missing"), "loop")

    def test_override_wins(self):
        self.assertEqual(ending.choose_arm(_ch(), self.dir, override="closed"), "closed")
        self.assertEqual(ending.choose_arm(_ch(), self.dir, override="bogus"), "loop")

    def test_counts(self):
        self._put("2026-12-18-a.json", "loop")
        self._put("2026-12-10-old.json", "closed")
        self.assertEqual(ending.counts(_ch(), self.dir), {"loop": 1, "closed": 0})


class Seam(unittest.TestCase):
    def test_seam_joins_the_last_clause_and_line_one(self):
        self.assertEqual(ending.seam(ZOOM), "Because this is everything you have ever known.")

    def test_seam_takes_three_dots_too(self):
        self.assertEqual(ending.seam(["Stars die. Then more.", "x.", "It happened, because..."]),
                         "It happened, because stars die.")

    def test_seam_strips_quote_markup_and_keeps_I(self):
        beats = ["{q:f_hook|I saw a star vanish} last night. Then light.", "End of it. Until…"]
        self.assertEqual(ending.seam(beats), "Until I saw a star vanish last night.")

    def test_seam_keeps_a_name_capitalized(self):
        beats = ["Voyager is a light-day away. It still talks.", "We built Voyager to last. Which is why…"]
        self.assertEqual(ending.seam(beats), "Which is why Voyager is a light-day away.")

    def test_seam_is_none_for_a_closed_ending(self):
        self.assertIsNone(ending.seam(["A star.", "It ends here."]))
        self.assertIsNone(ending.seam([]))


class FitSlot(unittest.TestCase):
    def test_fit_slot_turns_question_and_command_into_statement_for_loop(self):
        for kind in ("question", "command"):
            out = ending.fit_slot({"opening_kind": kind, "lens": "x"}, "loop")
            self.assertEqual(out, {"opening_kind": "statement", "lens": "x"})

    def test_fit_slot_leaves_other_cases_alone(self):
        for kind in ("you", "scene", "statement"):
            s = {"opening_kind": kind}
            self.assertIs(ending.fit_slot(s, "loop"), s)
        for arm in ("closed", None):
            s = {"opening_kind": "question"}
            self.assertIs(ending.fit_slot(s, arm), s)


class Config(unittest.TestCase):
    def test_channels_yaml_turns_the_experiment_on_for_mode_b(self):
        ee = load_channels()["mode_b"].ending_experiment
        self.assertTrue(ee.enabled)
        self.assertEqual(ee.since, date(2026, 12, 17))


if __name__ == "__main__":
    unittest.main()


class LoopTail(unittest.TestCase):
    """Task 2: a LOOP script ends on a short open clause; every other script still ends on a whole sentence."""

    @staticmethod
    def _mk(last, arm):
        from tests.test_studio_whole_sentences import mk
        return mk(last, ending_arm=arm)

    def _codes(self, probs):
        return [p.split(":")[0] for p in probs]

    def test_loop_script_ending_in_ellipsis_passes_the_tail_check(self):
        from studio import script as sm
        self.assertEqual(sm.loop_tail_problems(self._mk("Each flash keeps time. Because…", "loop")), [])

    def test_loop_script_with_a_closed_ending_is_refused(self):
        from studio import script as sm
        probs = sm.loop_tail_problems(self._mk("Each flash keeps that clock honest.", "loop"))
        self.assertEqual(self._codes(probs), ["LOOP_TAIL"])

    def test_loop_tail_longer_than_8_words_is_refused(self):
        from studio import script as sm
        probs = sm.loop_tail_problems(self._mk("It ticks. Because nobody in the whole wide world ever really knew…", "loop"))
        self.assertEqual(self._codes(probs), ["LOOP_TAIL"])
        self.assertIn("10 words", probs[0])

    def test_closed_or_no_arm_still_refuses_a_fragment_and_loop_checks_the_tail(self):
        from studio import script as sm
        on = type("Ch", (), {"deep_70s": None})()
        for arm in ("closed", None):
            got = self._codes(sm.validate(self._mk("Because right now…", arm), expected_channel="mode_b", kind="mode_b",
                                          enforce_beat1_punch=True, ch=on))
            self.assertIn("LOOP_FRAGMENT", got, arm)
        got = self._codes(sm.validate(self._mk("Because right now…", "loop"), expected_channel="mode_b", kind="mode_b",
                                      enforce_beat1_punch=True, ch=on))
        self.assertNotIn("LOOP_FRAGMENT", got)
        self.assertNotIn("LOOP_TAIL", got)
        got = self._codes(sm.validate(self._mk("Each flash keeps that clock honest.", "loop"), expected_channel="mode_b",
                                      kind="mode_b", enforce_beat1_punch=True, ch=on))
        self.assertIn("LOOP_TAIL", got)


class _Runner:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.prompts = answer, fail, []

    def complete_json(self, prompt, *, system="", timeout_sec=0):
        self.prompts.append(prompt)
        if self.fail:
            raise RuntimeError("model down")
        return self.answer


GOOD = {"standalone": True, "grammatical": True, "logical": True, "link_real": True, "provocative": 8,
        "strong": True, "why": "the end hands the viewer the reason", "fix": ""}
FACTS = [("f1", "Earth is one planet among billions in the Milky Way.")]


class Judge(unittest.TestCase):
    """Task 3: Claude judges the seam; truth and fit block, taste is advice, a failure blocks nothing."""

    def test_judge_passes_a_good_seam(self):
        r = _Runner(GOOD)
        res = ending.judge_seam(r, ZOOM, FACTS)
        self.assertTrue(res["ran"])
        self.assertEqual(res["problems"], [])
        self.assertEqual(res["provocative"], 8)
        self.assertEqual(res["seam"], "Because this is everything you have ever known.")
        self.assertIn("Because this is everything you have ever known.", r.prompts[0])
        self.assertIn("STAGE:LOOP_SEAM", r.prompts[0])

    def test_each_failed_check_names_its_code(self):
        for key, code in (("standalone", "LOOP_SEAM_STANDALONE"), ("grammatical", "LOOP_SEAM_GRAMMAR"),
                          ("logical", "LOOP_SEAM_LOGIC"), ("link_real", "LOOP_SEAM_UNSUPPORTED")):
            res = ending.judge_seam(_Runner({**GOOD, key: False, "fix": "say why instead"}), ZOOM, FACTS)
            self.assertEqual([p.split(":")[0] for p in res["problems"]], [code], key)
            self.assertIn("say why instead", res["problems"][0])

    def test_weak_line_one_or_low_provocation_never_blocks(self):
        res = ending.judge_seam(_Runner({**GOOD, "strong": False, "provocative": 1}), ZOOM, FACTS)
        self.assertEqual(res["problems"], [])
        self.assertIs(res["strong"], False)

    def test_the_judge_fails_open(self):
        for r in (_Runner(fail=True), _Runner({"x": 1}), _Runner("not json")):
            res = ending.judge_seam(r, ZOOM, FACTS)
            self.assertFalse(res["ran"])
            self.assertEqual(res["problems"], [])
            self.assertTrue(res["error"])

    def test_no_seam_no_call(self):
        r = _Runner(GOOD)
        res = ending.judge_seam(r, ["A star.", "It ends here."], FACTS)
        self.assertFalse(res["ran"])
        self.assertEqual(r.prompts, [])

    def test_doc_with_seam_adds_one_beat(self):
        doc = {"beats": [{"text": t} for t in ZOOM], "title": "x"}
        out = ending.doc_with_seam(doc)
        self.assertEqual(len(out["beats"]), 4)
        self.assertEqual(out["beats"][-1]["text"], "Because this is everything you have ever known.")
        self.assertEqual(len(doc["beats"]), 3)
        closed = {"beats": [{"text": "A star."}, {"text": "It ends."}]}
        self.assertIs(ending.doc_with_seam(closed), closed)


class CraftAndPrompt(unittest.TestCase):
    """Task 4: the craft score and the writer prompt treat each arm on its own terms."""

    def _ending(self, s):
        from studio import craft
        return next(x for x in craft.script_score(s)["lines"] if x["check"] == "ending loops")

    def test_a_loop_that_leads_into_line_one_scores_like_a_closed_echo(self):
        from tests.test_studio_whole_sentences import mk
        closed = self._ending(mk("So the clock keeps ticking."))
        loop = self._ending(mk("And it keeps ticking. Because…", ending_arm="loop"))
        self.assertEqual(loop["points"], closed["points"])
        no_arm = self._ending(mk("And it keeps ticking. Because…"))
        self.assertLess(no_arm["points"], closed["points"])


class DeadTail(unittest.TestCase):
    """Task 5 + review fix: the seam's silence is the voice's lead-in plus its tail; a loop Short keeps it <= 0.25 s."""

    def _wav(self, d, lead, tone, tail, rate=24000):
        import numpy as np
        import soundfile as sf
        t = np.arange(int(rate * tone)) / rate
        data = np.concatenate([np.zeros(int(rate * lead)), 0.5 * np.sin(2 * np.pi * 220 * t), np.zeros(int(rate * tail))])
        path = Path(d) / "vo.wav"
        sf.write(str(path), data, rate)
        return path

    def test_edge_silence_measures_both_ends_and_the_loop_tail_is_trimmed(self):
        from studio import voice
        with tempfile.TemporaryDirectory() as d:
            wav = self._wav(d, 0.15, 1.0, 0.30)
            lead, tail = voice.edge_silence(wav)
            self.assertAlmostEqual(lead, 0.15, delta=0.01)
            self.assertAlmostEqual(tail, 0.30, delta=0.01)
            voice.trim_trailing_silence(wav, voice.LOOP_SEAM_TAIL_SEC)
            lead2, tail2 = voice.edge_silence(wav)
            self.assertAlmostEqual(lead2, 0.15, delta=0.01)
            self.assertAlmostEqual(tail2, voice.LOOP_SEAM_TAIL_SEC, delta=0.01)
            self.assertLessEqual(lead2 + tail2, 0.25)

    def test_a_loop_with_a_silent_seam_is_refused(self):
        from studio import qc
        probs = qc.dead_tail_problems(0.29, arm="loop")
        self.assertEqual([p.split(":")[0] for p in probs], ["LOOP_DEAD_TAIL"])
        self.assertIn("0.29", probs[0])

    def test_a_short_seam_or_a_closed_ending_passes(self):
        from studio import qc
        self.assertEqual(qc.dead_tail_problems(0.23, arm="loop"), [])
        for arm in ("closed", None):
            self.assertEqual(qc.dead_tail_problems(0.6, arm=arm), [])
        self.assertEqual(qc.dead_tail_problems(None, arm="loop"), [])


class _Q:
    def __init__(self, out):
        self.out = out

    def execute(self):
        if isinstance(self.out, Exception):
            raise self.out
        return self.out


class _FakeYta:
    """Analytics fake: answers by `dimensions`; deviceType can refuse."""

    def __init__(self, *, device_refuses=False):
        self.calls, self.device_refuses = [], device_refuses

    def reports(self):
        return self

    def query(self, **kw):
        self.calls.append(kw)
        dims = kw.get("dimensions")
        if dims is None:
            return _Q({"columnHeaders": [{"name": n} for n in
                                          ("views", "engagedViews", "averageViewPercentage", "subscribersGained", "shares")],
                       "rows": [[1000, 560, 140.5, 3, 4]]})
        if dims == "day,insightTrafficSourceType":
            return _Q({"columnHeaders": [{"name": "day"}, {"name": "insightTrafficSourceType"}, {"name": "views"}],
                       "rows": [["2026-12-18", "SHORTS", 900], ["2026-12-18", "YT_SEARCH", 20],
                                ["2026-12-19", "SHORTS", 150], ["2026-12-21", "SHORTS", 4]]})
        if dims == "deviceType":
            if self.device_refuses:
                return _Q(RuntimeError("400 deviceType not allowed"))
            return _Q({"columnHeaders": [{"name": "deviceType"}, {"name": "averageViewPercentage"}],
                       "rows": [["MOBILE", 118.0], ["TV", 210.0]]})
        raise AssertionError(dims)


class FirstWeek(unittest.TestCase):
    """Task 7: first-week numbers per video, stored on its experiment row, compared per ending arm."""

    def test_first_week_reads_the_seven_days_of_one_video(self):
        from datetime import date
        from studio import telemetry
        yta = _FakeYta()
        fw = telemetry.first_week(yta, "vid1", date(2026, 12, 18), today=date(2026, 12, 30))
        self.assertEqual(fw["avp_all"], 140.5)
        self.assertEqual(fw["avp_mobile"], 118.0)
        self.assertEqual(fw["stayed_pct"], 56.0)
        self.assertEqual(fw["feed_views_by_day"], [900, 150, 0])
        self.assertEqual(fw["subs_per_1k"], 3.0)
        self.assertEqual(fw["shares_per_1k"], 4.0)
        self.assertTrue(fw["complete"])
        for kw in yta.calls:
            self.assertEqual((kw["startDate"], kw["endDate"], kw["filters"]), ("2026-12-18", "2026-12-24", "video==vid1"))

    def test_a_refused_device_split_and_a_young_video(self):
        from datetime import date
        from studio import telemetry
        fw = telemetry.first_week(_FakeYta(device_refuses=True), "vid1", date(2026, 12, 18), today=date(2026, 12, 22))
        self.assertIsNone(fw["avp_mobile"])
        self.assertIn("deviceType", fw["mobile_note"])
        self.assertFalse(fw["complete"])

    def test_an_unsupported_engaged_views_metric_does_not_stop_the_week(self):
        from datetime import date
        from studio import telemetry

        class NoEngaged(_FakeYta):
            def query(self, **kw):
                if "engagedViews" in (kw.get("metrics") or ""):
                    self.calls.append(kw)
                    return _Q(RuntimeError("400 engagedViews not supported with video filter"))
                if kw.get("dimensions") is None:
                    self.calls.append(kw)
                    return _Q({"columnHeaders": [{"name": n} for n in
                                                  ("views", "averageViewPercentage", "subscribersGained", "shares")],
                               "rows": [[1000, 140.5, 3, 4]]})
                return super().query(**kw)

        fw = telemetry.first_week(NoEngaged(), "vid1", date(2026, 12, 18), today=date(2026, 12, 30))
        self.assertIsNone(fw["stayed_pct"])
        self.assertIn("engagedViews", fw["stayed_note"])
        self.assertEqual((fw["avp_all"], fw["subs_per_1k"]), (140.5, 3.0))
        self.assertTrue(fw["complete"])

    def test_merge_keeps_existing_keys(self):
        with tempfile.TemporaryDirectory() as d:
            led = Ledger(Path(d) / "l.sqlite3")
            led.record_experiment({"channel": "mode_b", "video_id": "v", "meta_json": {"ending_arm": "loop", "wpm": 160}})
            led.merge_experiment_meta("v", {"first_week": {"complete": True}})
            led.merge_experiment_meta("nope", {"x": 1})  # no row: nothing happens
            meta = json.loads(led.list_experiments("mode_b")[0]["meta_json"])
            self.assertEqual(meta, {"ending_arm": "loop", "wpm": 160, "first_week": {"complete": True}})

    def test_ending_report_compares_complete_rows_per_arm(self):
        from studio import experiments
        with tempfile.TemporaryDirectory() as d:
            led = Ledger(Path(d) / "l.sqlite3")
            rows = [("loop", 150.0), ("loop", 120.0), ("loop", 130.0), ("closed", 95.0), ("closed", 99.0),
                    ("closed", 105.0)]
            for i, (arm, avp) in enumerate(rows):
                fw = {"avp_all": avp, "avp_mobile": avp - 10, "stayed_pct": 55.0, "feed_views_by_day": [500, 50, 0],
                      "subs_per_1k": 2.0, "complete": True}
                led.record_experiment({"channel": "mode_b", "video_id": f"v{i}",
                                       "meta_json": {"ending_arm": arm, "first_week": fw}})
            led.record_experiment({"channel": "mode_b", "video_id": "young",
                                   "meta_json": {"ending_arm": "loop", "first_week": {"avp_all": 999, "complete": False}}})
            led.record_experiment({"channel": "mode_b", "video_id": "old", "meta_json": {"wpm": 150}})
            rep = experiments.ending_report(led, "mode_b")
            self.assertEqual((rep["loop"]["n"], rep["closed"]["n"]), (3, 3))
            self.assertEqual(rep["loop"]["median"]["avp_all"], 130.0)
            self.assertEqual(rep["closed"]["median"]["avp_all"], 99.0)
            self.assertEqual(rep["loop"]["values"]["avp_all"], [150.0, 120.0, 130.0])
            self.assertEqual(rep["loop"]["median"]["feed_day1"], 500)
            self.assertIn("shares_per_1k", rep["loop"]["median"])
            self.assertEqual(rep["waiting"], 1)
            self.assertIn("3 per arm shows only a large difference", rep["note"])
            self.assertIn("ending_experiment", experiments.channel_report(led, "mode_b"))

    def test_publish_records_the_arm(self):
        src = (Path(__file__).parents[1] / "studio" / "publish.py").read_text(encoding="utf-8")
        self.assertIn('"ending_arm": raw_sdoc.get("ending_arm")', src)


class FillFirstWeeks(unittest.TestCase):
    def test_only_settled_unfinished_loop_experiment_rows_are_pulled(self):
        from studio import telemetry
        with tempfile.TemporaryDirectory() as d:
            led = Ledger(Path(d) / "l.sqlite3")
            for vid, meta in (("settled", {"ending_arm": "loop"}), ("young", {"ending_arm": "closed"}),
                              ("done", {"ending_arm": "loop", "first_week": {"complete": True, "avp_all": 1}}),
                              ("old", {"wpm": 150})):
                led.record_experiment({"channel": "mode_b", "video_id": vid, "meta_json": meta})
            pub = {"settled": "2026-12-01T10:00:00Z", "young": "2026-12-15T10:00:00Z",
                   "done": "2026-12-01T10:00:00Z", "old": "2026-12-01T10:00:00Z"}
            yta = _FakeYta()
            notes = telemetry._fill_first_weeks("mode_b", led, yta, pub, date(2026, 12, 17))
            self.assertEqual(notes, ["first week settled: stored"])
            self.assertEqual({c["filters"] for c in yta.calls}, {"video==settled"})
            meta = {r["video_id"]: json.loads(r["meta_json"]) for r in led.list_experiments("mode_b")}
            self.assertTrue(meta["settled"]["first_week"]["complete"])
            self.assertEqual(meta["done"]["first_week"], {"complete": True, "avp_all": 1})
