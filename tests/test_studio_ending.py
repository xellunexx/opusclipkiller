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
    """Task 5: a loop Short may not end in silence: the voice ends at most 0.25 s before the video."""

    def test_a_loop_with_a_silent_tail_is_refused(self):
        from studio import qc
        probs = qc.dead_tail_problems(70.0, 70.4, arm="loop")
        self.assertEqual([p.split(":")[0] for p in probs], ["LOOP_DEAD_TAIL"])
        self.assertIn("0.40", probs[0])

    def test_a_short_tail_or_a_closed_ending_passes(self):
        from studio import qc
        self.assertEqual(qc.dead_tail_problems(70.0, 70.2, arm="loop"), [])
        for arm in ("closed", None):
            self.assertEqual(qc.dead_tail_problems(70.0, 70.4, arm=arm), [])
        self.assertEqual(qc.dead_tail_problems(None, 70.4, arm="loop"), [])
