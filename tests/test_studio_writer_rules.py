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
        p = writer._writer_prompt(pack, SLOT, 0, [])
        self.assertIn("complete sentence", p)
        self.assertIn("answer", p)
        self.assertIn("14 words", p)
        self.assertNotIn("open momentum", p)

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
