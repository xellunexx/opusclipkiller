"""Operator, 2026-12-16: the gate checks truth and fit, never taste. Taste findings are advice for the panel and the
operator; only the operator's own two format rules (LOOP_FRAGMENT, DURATION_MODE) still refuse."""
import unittest

from studio import gate


class TasteIsAdvice(unittest.TestCase):
    def test_taste_findings_become_advice(self):
        taste = ["ARCHIVE_SUBJECT_ALREADY_COVERED:x", "ARCHIVE_FACT_QUOTE_REUSED:x", "TOPIC_ALREADY_USED:x",
                 "IDEA_TOO_FEW:x", "IDEA_SUBJECT_REPEAT:x", "IDEA_BLUEPRINT_LENS_MISMATCH:x", "CLONE_LADDER_CAST:x",
                 "BIBLE_AI_TELLS:x", "CRAFT_SCORE_LOW:x", "CRAFT_SCRIPT_LOW:30/50 < 36", "BEAT1_TOO_LONG:x",
                 "DEEP70S_BEATS:x", "DEEP70S_WAVE_ORDER:x", "LOOP_SEAM_TOO_LONG:x", "LOOP_SEAM_SIGNOFF:x"]
        blocking, advice = gate.split(taste)
        self.assertEqual(blocking, [])
        self.assertEqual(advice, taste)

    def test_truth_fit_and_the_operators_format_rules_still_refuse(self):
        hard = ["QUOTE_NOT_ON_PAGE:x", "SPAN_END_NOT_CLAUSE:x", "INSERT_FIGURE_UNQUOTED:x", "SOURCE_UNREACHABLE:x",
                "SCRIPT_SCHEMA:x", "NARRATION_LENGTH:x", "NARRATION_MEASURED:x", "HUD_CLIP:x",
                "WCAG_FLASH_VIOLATION:x", "ADVICE_OR_POLITICS:x", "ENDORSEMENT_LEXICON:x",
                "LOOP_FRAGMENT:x", "DURATION_MODE:x"]
        blocking, advice = gate.split(hard + ["IDEA_TOO_FEW:x"])
        self.assertEqual(blocking, hard)
        self.assertEqual(advice, ["IDEA_TOO_FEW:x"])


class TestMode(unittest.TestCase):
    """Operator, 2026-12-18: a test render may break every rule that is only our guess about the feed's sieve
    (length, ending, pacing), so the guess itself can be tested on YouTube. Truth and fit still refuse."""
    GUESSES = ["DURATION_MODE:x", "LOOP_FRAGMENT:x", "NARRATION_LENGTH:x", "NARRATION_MEASURED:x",
               "VISUAL_HOLD:5.8s > 4.8s", "SHOT_TOO_LONG:x", "LADDER_HOLD:x", "LADDER_MOTION_FREEZE:x",
               "LADDER_TOO_SHORT:2 jump(s)"]

    def test_feed_guesses_become_advice_only_in_test_mode(self):
        blocking, _ = gate.split(self.GUESSES)
        self.assertEqual(blocking, self.GUESSES)
        blocking, advice = gate.split(self.GUESSES, test=True)
        self.assertEqual(blocking, [])
        self.assertEqual(advice, [f"TEST_BYPASS:{g}" for g in self.GUESSES])

    def test_truth_and_fit_still_refuse_in_test_mode(self):
        hard = ["QUOTE_NOT_ON_PAGE:x", "INSERT_FIGURE_UNQUOTED:x", "SCRIPT_SCHEMA:x", "HUD_CLIP:x",
                "WCAG_FLASH_VIOLATION:x", "FOOTAGE_NO_MATCH:x", "CAPTION_PARITY:x", "DURATION:200s"]
        blocking, advice = gate.split(hard + ["IDEA_TOO_FEW:x"], test=True)
        self.assertEqual(blocking, hard)
        self.assertEqual(advice, ["IDEA_TOO_FEW:x"])

    def test_render_and_check_take_the_flag(self):
        from studio import cli
        p = cli.build_parser()
        self.assertTrue(p.parse_args(["render", "--channel", "mode_b", "--script", "x", "--test"]).test)
        self.assertTrue(p.parse_args(["check", "--channel", "mode_b", "--script", "x", "--test"]).test)


if __name__ == "__main__":
    unittest.main()
