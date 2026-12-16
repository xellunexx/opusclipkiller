"""Whole-sentence Shorts, task 3 (2026-12-16): the script checks and the craft score.

Measured reason: the planet script ended on "So out there, beyond every telescope," (the channel told writers to end
"unfinished on purpose", and the craft score paid 3 points for it), ran 34 s although mode_b is a 70 s channel, and
said "Why should you care?". Now a fragment ending is refused, a mode_b script outside 70 s mode is refused while the
channel has it on, a closed ending that echoes line 1 scores full, and the care line is a cliché.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_whole_sentences -v
"""

from __future__ import annotations

import unittest

from studio import craft, script as script_mod
from studio.config import Deep70sConfig
from studio.script import Script

LINES = ["Every pulsar is a clock in space.", "It spins faster than a kitchen blender.",
         "But its beams sweep past Earth like a lighthouse.", "So we can time each flash to the millionth.",
         "That timing tests gravity at its limit.", "Each flash keeps that clock honest."]


def mk(last: str | None = None, **kw) -> Script:
    beats = [{"text": t, "footage": "pulsar"} for t in LINES]
    if last is not None:
        beats[-1]["text"] = last
    d = {"schema_version": "studio.script.v2", "channel": "mode_b", "topic_key": "pulsar-test",
         "title": "Pulsars Are Clocks", "hook_text": "A CLOCK IN SPACE", "beats": beats,
         "facts": [{"id": "f", "quote": "A pulsar can spin thousands of times a second.",
                    "source_url": "https://science.nasa.gov/x/"}],
         "description": "Why a spinning dead star keeps better time than most clocks.", "tags": ["pulsar"]}
    d.update(kw)
    return Script.model_validate(d)


def codes(probs: list[str]) -> list[str]:
    return [p.split(":")[0] for p in probs]


class WholeSentences(unittest.TestCase):
    def test_fragment_ending_refused(self):
        self.assertIn("LOOP_FRAGMENT", codes(script_mod.fragment_problems(mk("So out there, beyond every telescope,"))))
        self.assertNotIn("LOOP_FRAGMENT", codes(script_mod.fragment_problems(mk())))
        self.assertNotIn("LOOP_FRAGMENT", codes(script_mod.fragment_problems(mk('It is "a clock."'))))
        for trail in ("So step away from the clock, and ask why...", "Because right now…"):
            self.assertIn("LOOP_FRAGMENT", codes(script_mod.fragment_problems(mk(trail))), trail)

    def test_new_short_rules_apply_in_validate_but_not_to_an_existing_render(self):
        on = type("Ch", (), {"deep_70s": Deep70sConfig(enabled=True)})()
        old = mk("So out there, beyond every telescope,")
        new = codes(script_mod.validate(old, expected_channel="mode_b", kind="mode_b", enforce_beat1_punch=True, ch=on))
        self.assertIn("LOOP_FRAGMENT", new)
        self.assertIn("DURATION_MODE", new)
        kept = codes(script_mod.validate(old, expected_channel="mode_b", kind="mode_b", enforce_beat1_punch=True, ch=on,
                                         new_short=False))
        self.assertNotIn("LOOP_FRAGMENT", kept)
        self.assertNotIn("DURATION_MODE", kept)

    def test_standard_mode_refused_when_channel_is_70s(self):
        on = type("Ch", (), {"deep_70s": Deep70sConfig(enabled=True)})()
        off = type("Ch", (), {"deep_70s": Deep70sConfig(enabled=False)})()
        self.assertIn("DURATION_MODE", codes(script_mod.duration_mode_problems(mk(), on, kind="mode_b")))
        self.assertEqual(script_mod.duration_mode_problems(mk(), off, kind="mode_b"), [])
        self.assertEqual(script_mod.duration_mode_problems(mk(), None, kind="mode_b"), [])
        self.assertEqual(script_mod.duration_mode_problems(mk(duration_mode="deep_70s"), on, kind="mode_b"), [])
        self.assertEqual(script_mod.duration_mode_problems(mk(), on, kind="original"), [])

    def _ending(self, s: Script) -> dict:
        return next(x for x in craft.script_score(s)["lines"] if x["check"] == "ending loops")

    def test_closed_echo_ending_scores_full(self):
        line = self._ending(mk())  # closes, and echoes "clock" from line 1
        self.assertEqual(line["points"], line["of"])

    def test_open_fragment_earns_no_loop_points(self):
        closed = self._ending(mk("So the clock keeps ticking."))  # echoes "clock" from line 1
        fragment = self._ending(mk("So out there, beyond every telescope,"))
        self.assertLess(fragment["points"], closed["points"])
        self.assertLessEqual(fragment["points"], fragment["of"] - 3)

    def test_care_line_is_a_cliche(self):
        for line in ("Why should you care?", "Why should we care about it?", "Why does this matter to you?"):
            self.assertTrue(craft.detect_cliches([line]), line)


if __name__ == "__main__":
    unittest.main()
