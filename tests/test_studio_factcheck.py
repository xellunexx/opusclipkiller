"""The fact check: a model lists false claims in the spoken lines; only a word-for-word quote counts."""
import unittest
from unittest import mock

from studio import factcheck, writer

FACTS = [("f_dist", "A radio signal from Voyager 1 takes about 24 hours to reach Earth.")]
DOC = {"beats": [{"text": "Send a hello to Voyager."},
                 {"text": "Its reply lands {q:f_dist|about 24 hours} later, before your next breakfast."}]}


class Runner:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.prompts = answer, fail, []

    def complete_json(self, prompt, *, system="", timeout_sec=0):
        self.prompts.append(prompt)
        if self.fail:
            raise RuntimeError("model down")
        return self.answer


class FactCheck(unittest.TestCase):
    def test_a_false_claim_quoted_word_for_word_blocks_with_its_fix(self):
        r = Runner({"errors": [{"beat": 2, "quote": "Its reply lands about 24 hours later", "verdict": "false",
                                "contradicts": "f_dist: 24 hours one way",
                                "why": "24 hours is one way [f_dist]; a reply takes 48", "fix": "a reply takes two days"}]})
        res = factcheck.check(r, DOC, FACTS)
        self.assertTrue(res["ran"])
        self.assertEqual(len(res["problems"]), 1)
        p = res["problems"][0]
        self.assertTrue(p.startswith("CLAIM_FALSE:beat[2].text:'Its reply lands about 24 hours later'"), p)
        self.assertIn("a reply takes two days", p)
        self.assertIn("one way", p)

    def test_a_claim_not_quoted_word_for_word_is_dropped(self):
        r = Runner({"errors": [{"beat": 2, "quote": "replies come back in a day", "verdict": "false", "contradicts": "f_dist", "why": "w", "fix": "f"},
                               {"beat": 9, "quote": "Send a hello", "verdict": "false", "contradicts": "f_dist", "why": "w", "fix": "f"}]})
        res = factcheck.check(r, DOC, FACTS)
        self.assertEqual(res["problems"], [])
        self.assertEqual(res["dropped"], 2)
        self.assertTrue(res["ran"])

    def test_a_finding_the_checker_itself_clears_or_cannot_pin_is_not_a_problem(self):
        # live contest 2026-12-16: half the findings said "This matches f_mech, it is not an error" and still blocked
        r = Runner({"errors": [
            {"beat": 2, "quote": "Its reply lands about 24 hours later", "verdict": "true", "contradicts": "",
             "why": "This matches f_dist. It is not an error.", "fix": ""},
            {"beat": 2, "quote": "before your next breakfast", "verdict": "false", "contradicts": "",
             "why": "overstated", "fix": "f"},
            {"beat": 1, "quote": "Send a hello", "verdict": "unsure", "contradicts": "f_dist", "why": "w", "fix": "f"}]})
        res = factcheck.check(r, DOC, FACTS)
        self.assertEqual(res["problems"], [])
        self.assertEqual(res["cleared"], 3)

    def test_a_failed_model_call_does_not_block_and_says_so(self):
        for r in (Runner(fail=True), Runner("not json")):
            res = factcheck.check(r, DOC, FACTS)
            self.assertFalse(res["ran"])
            self.assertEqual(res["problems"], [])
            self.assertTrue(res["error"])

    def test_claude_checks_the_facts_whatever_model_wrote_the_script(self):
        # operator, 2026-12-17 "Да, на Claude": on 9 contest scripts Claude gave 4 findings, all real; the council
        # model gave 12, about 7 false alarms
        with mock.patch.object(factcheck, "_claude_exe", return_value="claude.exe"):
            for writer_runner in (Runner(), None):
                chk = factcheck.checker_for(writer_runner)
                self.assertIsInstance(chk, writer.ClaudeCliRunner)
                self.assertEqual(chk.provider, "claude")
        with mock.patch.object(factcheck, "_claude_exe", return_value=None):
            r = Runner()
            self.assertIs(factcheck.checker_for(r), r)  # no Claude on this machine: the writer's model checks
            self.assertIsNone(factcheck.checker_for(None))

    def test_a_model_double_that_checks_facts_itself_keeps_the_check(self):
        r = Runner()
        r.checks_facts = True
        with mock.patch.object(factcheck, "_claude_exe", return_value="claude.exe"):
            self.assertIs(factcheck.checker_for(r), r)

    def test_the_prompt_asks_for_false_claims_not_for_unmentioned_ones(self):
        r = Runner({"errors": []})
        factcheck.check(r, DOC, FACTS, head="PAIR:audio\n")
        p = r.prompts[0]
        self.assertTrue(p.startswith("STAGE:FACT_CHECK\nPAIR:audio\n"), p[:60])
        self.assertIn("[f_dist] A radio signal from Voyager 1", p)
        self.assertIn("beat 2: Its reply lands about 24 hours later, before your next breakfast.", p)  # spoken form
        self.assertIn("one-way", p)
        self.assertIn("true statement the facts do not mention", p)
        self.assertIn('"verdict"', p)
        self.assertIn('"contradicts"', p)


if __name__ == "__main__":
    unittest.main()
