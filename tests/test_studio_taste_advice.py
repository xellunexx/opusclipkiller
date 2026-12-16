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


if __name__ == "__main__":
    unittest.main()
