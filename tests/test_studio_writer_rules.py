"""Whole-sentence Shorts, task 4 (2026-12-16): what the writers are told.

Measured reason: the planet script followed the channel's own instructions: "six beats, 28-38 s", a twist that must
start with "But", a payoff of "why a person on Earth should care" and a loop "unfinished on purpose". The writers
room prompt asked for a loop "with open momentum into Beat 1". Now every writer is told the new rules.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_writer_rules -v
"""

from __future__ import annotations

import unittest
from pathlib import Path

from studio import writer

THEMES = Path(writer.__file__).parent / "themes"
SLOT = {"roles_template": ["hook", "setup", "twist", "mechanism", "escalation", "climax", "payoff", "loop"],
        "blueprint_id": "mechanism_to_extreme", "lens": "detective", "opening_kind": "question",
        "levers": ["curiosity_gap"], "label": "test",
        "act_guidance": {"act1": "a", "act2": "b", "act3": "c"}}


class WriterRules(unittest.TestCase):
    def test_writer_prompt_carries_whole_sentence_rules(self):
        pack = writer.FactPack(topic_key="pulsar", topic_query="pulsar", pillar_id="p", visual_mode="footage",
                               footage_query="pulsar", facts=[], pages={})
        p = writer._writer_prompt(pack, SLOT, 0, [], budget=(150, 170), hook_chars=24)
        self.assertIn("complete sentence", p)
        self.assertIn("150 to 170 spoken words", p)
        self.assertNotIn("178 to 192", p)  # the hand-written budget the live contest measured as too long
        self.assertIn("<= 24 characters", p)
        self.assertNotIn("36 characters", p)  # the hand-written hook limit a 34-character, 3-line hook passed
        self.assertIn("answer", p)
        self.assertIn("14 words", p)
        self.assertNotIn("open momentum", p)

    def test_writer_prompt_carries_the_title_style(self):
        # operator 2026-12-18: curiosity, short familiar words, a little slang, 1-2 emojis, no dashes, never a lie
        pack = writer.FactPack(topic_key="pulsar", topic_query="pulsar", pillar_id="p", visual_mode="footage",
                               footage_query="pulsar", facts=[], pages={})
        p = writer._writer_prompt(pack, SLOT, 0, [], budget=(150, 170), hook_chars=24)
        for piece in ("TITLE", "curiosity", "slang", "1-2 emojis", "no dashes", "the video shows", '"music_mood"',
                      "cosmic|mystery|tension|wonder"):
            self.assertIn(piece, p)

    def test_the_budget_comes_from_the_channels_own_70s_scripts(self):
        from studio.config import channel
        lo, hi = writer.word_budget_for(channel("mode_b"), "mode_b", SLOT["roles_template"], None)
        self.assertTrue(100 < lo < hi < 200, (lo, hi))

    def test_a_script_carries_only_the_facts_it_cites(self):
        # live contest 2026-12-16: every draft was refused FACT_UNUSED because assembly attached all 7 pack facts,
        # so the fix "or delete it" could not be done
        facts = [writer.FactQuote(i, "A", f"Quote {i} with enough words in it.", "https://science.nasa.gov/x/") for i in ("f_a", "f_b", "f_c")]
        pack = writer.FactPack(topic_key="t", topic_query="t", pillar_id="p", visual_mode="footage",
                               footage_query="sun", facts=facts, pages={})
        draft = {"blueprint_id": "mechanism_to_extreme", "lens": "detective", "title": "T {q:f_c|Quote f_c}",
                 "hook_text": "H", "beats": [{"role": "hook", "text": "See {q:f_a|Quote f_a with enough words in it}."}],
                 "description": "D"}
        doc = writer._assemble_script_doc(draft, [draft], 0, pack, "mode_b")
        self.assertEqual([f["id"] for f in doc["facts"]], ["f_a", "f_c"])

    def test_critic_scores_questions_answered(self):
        p = writer._critic_prompt([{"beats": [{"role": "hook", "text": "Can anything catch it?"}]}])
        self.assertIn("answered by the very next sentence", p)

    def test_channel_theme_drops_the_old_rules(self):
        theme = (THEMES / "mode_b.md").read_text(encoding="utf-8")
        for old in ("unfinished on purpose", "should care", "six beats, 28-38 s"):
            self.assertNotIn(old, theme)
        for new in ("complete sentence", "answer", "14 words"):
            self.assertIn(new, theme)

    def test_rules_length_points_at_the_channel_band(self):
        self.assertNotIn("27.2-50.9 s", (THEMES / "rules_v3.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
