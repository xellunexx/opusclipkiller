"""Operator 2026-12-18 ("Да, направи ги"): a recorded take reads facts in its own words.

- {p:<fact id>|<words>}: a paraphrase of a fact. Every number (digits or number word) in it must stand in the fact's
  page quote, a modifier the quote puts before a number ('approximately', 'more than') must travel with it, and every
  other word must be a dictionary word or a word of a cited page.
- Script.voice_take: a recorded narration the render uses as it is, instead of synthesizing one.
"""

from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
from test_studio_evidence_v3 import CHANNELS, SUN, run  # noqa: E402

from studio import cli, evidence, sources, voice  # noqa: E402
from studio.script import Script  # noqa: E402

SPEED = "{q:speed|At closest approach}, {q:speed|Parker Solar Probe hurtles around the Sun at approximately 430,000 mph}."


def with_beat4(span_text: str) -> dict:
    d = copy.deepcopy(SUN)
    d["beats"][3]["text"] = d["beats"][3]["text"].replace(SPEED, span_text)
    assert span_text in d["beats"][3]["text"]
    return d


def codes(probs: list[str]) -> list[str]:
    return [p.split(":")[0] for p in probs]


class Paraphrase(unittest.TestCase):
    def test_a_true_paraphrase_passes_and_is_spoken_as_written(self):
        ex, probs = run(with_beat4("It flies around the Sun at {p:speed|approximately 430,000 mph} at its closest."))
        self.assertEqual(probs, [])
        self.assertIn("at approximately 430,000 mph at its closest", ex.surfaces["beat[4].text"])

    def test_a_number_the_quote_does_not_hold_is_refused(self):
        _, probs = run(with_beat4("It flies around the Sun at {p:speed|approximately 530,000 mph} at its closest."))
        self.assertIn("PARAPHRASE_NUMBER_NOT_IN_QUOTE", codes(probs))

    def test_a_number_word_the_quote_does_not_hold_is_refused(self):
        d = copy.deepcopy(SUN)
        d["beats"][0]["text"] = d["beats"][0]["text"].replace("{q:corona|the corona reaches up to 3.5 million °F}",
                                                              "{p:corona|the corona reaches up to 3.5 billion °F}")
        _, probs = run(d)
        self.assertIn("PARAPHRASE_NUMBER_NOT_IN_QUOTE", codes(probs))

    def test_dropping_the_quotes_modifier_is_refused(self):
        _, probs = run(with_beat4("It flies around the Sun at {p:speed|430,000 mph} at its closest."))
        self.assertIn("PARAPHRASE_DROPS_MODIFIER", codes(probs))

    def test_an_unknown_word_inside_is_refused(self):
        _, probs = run(with_beat4("It flies at {p:speed|approximately 430,000 mph zoomzooms} at its closest."))
        self.assertIn("PARAPHRASE_WORD_UNKNOWN", codes(probs))

    def test_a_paraphrase_counts_as_using_its_fact(self):
        s = Script.model_validate(with_beat4("It flies at {p:speed|approximately 430,000 mph} at its closest."))
        self.assertIn("speed", evidence.facts_used(s))


class VoiceTake(unittest.TestCase):
    def test_the_render_uses_the_recorded_take_and_synthesizes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            take = Path(td) / "take.wav"
            sf.write(take, (0.1 * np.sin(np.linspace(0, 2 * np.pi * 220, 48000))).astype("float32"), 48000)
            d = copy.deepcopy(SUN)
            d["voice_take"] = str(take)
            xs = Script.model_validate(d)
            work = Path(td) / "work"
            work.mkdir()
            with mock.patch.object(voice, "make_voice", side_effect=AssertionError("synthesized")), \
                    mock.patch.object(voice, "make_voice_beats", side_effect=AssertionError("synthesized")):
                out = cli._voice_step(CHANNELS["mode_b"], xs, work, test=True)
            self.assertEqual(out["wav"], work / "vo.wav")
            self.assertAlmostEqual(out["audio_len"], 1.0, delta=0.05)
            self.assertFalse(out["cached"])
            # the captions align the take to the script's words, as they do for a synthesized voice
            self.assertEqual((work / "narration.txt").read_text(encoding="utf-8"), out["spoken_text"])

    def test_a_missing_take_file_is_a_problem_not_a_crash(self):
        with tempfile.TemporaryDirectory() as td:
            d = copy.deepcopy(SUN)
            d["voice_take"] = str(Path(td) / "nope.mp3")
            out = cli._voice_step(CHANNELS["mode_b"], Script.model_validate(d), Path(td), test=True)
            self.assertTrue(any(p.startswith("VOICE_TAKE_MISSING") for p in out["problems"]), out["problems"])


if __name__ == "__main__":
    unittest.main()
