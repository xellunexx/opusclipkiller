"""Viral craft v2 (2026-12-13): the Viral Craft & Retention Score, the twist marker and the voice pace.

The score is held against the two scripts it was built from: the 2026-12-13 Sun script that read like an encyclopedia
entry, and its rewrite as a mystery. The numbers in the "old render" measurements are the ones measured on that
render (9 pauses over 0.25 s, 0.6 s silent tail, no bed, no camera move, first frame luma 56).
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import soundfile as sf
from PIL import Image

from studio import craft
from studio import script as script_mod
from pydantic import ValidationError

from studio.script import Beat


def _script(hook: str, beats: list[tuple[str | None, str]]) -> SimpleNamespace:
    return SimpleNamespace(hook_text=hook, beats=[SimpleNamespace(text=t, role=r) for r, t in beats])


TEXTBOOK = _script("The Sun spins at different speeds", [
    (None, "The Sun's middle outruns its poles. It twists itself."),
    (None, "Solid worlds spin together. The Sun is made of super-hot, electrically charged gas called plasma."),
    (None, "At its equator, the Sun completes one rotation in 25 Earth days. Also, the surface is very hot."),
    (None, "At its poles, the Sun rotates once on its axis every 36 Earth days."),
    (None, "That uneven spin tangles magnetic loops. Approximately every 11 years, the north and south magnetic "
           "poles swap, and then the cycle of activity repeats in the same manner for the following period."),
    (None, "The whole star winds up like a spring. That is the reason the Sun behaves in this particular way "
           "over time."),
])

MYSTERY = _script("The Sun twists until it snaps", [
    ("hook", "The Sun is tying its magnetic field in knots. Until it snaps."),
    ("setup", "You'd think a star spins like a solid ball. Every part turning together."),
    ("twist", "But the Sun is a ball of gas, so different parts rotate at different rates. Watch the middle: "
              "25 Earth days at the equator and 36 Earth days at the poles."),
    ("mechanism", "So the middle keeps lapping the poles, and it drags the magnetic field along. Like a rubber band "
                  "you keep twisting."),
    ("payoff", "Then it lets go. That is a solar flare, the most powerful explosion in the solar system. A flare's "
               "storm hit Canada, plunging 6 million people into darkness for 9 hours."),
    ("loop", "Approximately every 11 years, the whole field flips. And the winding starts over. Because right now…"),
])

OLD_RENDER = {
    "dead_air": [{"at": t, "sec": s} for t, s in ((2.88, 0.56), (4.83, 0.42), (9.03, 0.39), (10.57, 0.56),
                                                  (14.95, 0.4), (19.77, 0.48), (23.3, 0.61), (28.07, 1.02),
                                                  (30.85, 0.39))],
    "tail_silence": 0.6, "shots": [(i * 2.05, (i + 1) * 2.05) for i in range(16)], "punches": [],
    "frame0": {"luma": 56.0, "contrast": 38.0, "saturation": 0.2}, "lufs": -14.2, "true_peak_db": -1.9,
    "bed": {"present": False}, "cues": [], "twist_at": None,
    "captions": {"kinetic": False, "badges": 0, "numbers": 3, "max_line_words": 3},
    "motion": {"moving_shots": 0, "shots": 16, "flashes": 0},
}
NEW_RENDER = {
    "dead_air": [], "tail_silence": 0.02, "shots": [(i * 1.9, (i + 1) * 1.9) for i in range(19)], "punches": [9.4, 27.1],
    "frame0": {"luma": 96.0, "contrast": 61.0, "saturation": 0.48}, "lufs": -14.0, "true_peak_db": -1.9,
    "bed": {"present": True, "duck_db": 6.8, "in_pauses_db": -30.0},
    "cues": [{"id": "sfx_sub_drop", "t": 0.02}, {"id": "sfx_riser_tension", "t": 5.22}, {"id": "sfx_sub_drop", "t": 7.02},
             {"id": "sfx_text_pop", "t": 12.1}], "twist_at": 7.02,
    "captions": {"kinetic": True, "badges": 3, "numbers": 3, "max_line_words": 3},
    "motion": {"moving_shots": 19, "shots": 19, "flashes": 2},
}


def _line(half: dict, name: str) -> dict:
    return next(x for x in half["lines"] if x["check"] == name)


class ScriptHalf(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = craft.script_score(TEXTBOOK)
        cls.new = craft.script_score(MYSTERY, pace=script_mod.pace(1.15, True))

    def test_the_mystery_outscores_the_textbook_by_a_wide_margin(self):
        self.assertLessEqual(self.old["score"], 25, self.old)
        self.assertGreaterEqual(self.new["score"], 42, self.new)
        self.assertEqual(self.new["of"], 50)

    def test_hook_needs_an_open_loop(self):
        self.assertLess(_line(self.old, "hook opens a question")["points"], 10)
        self.assertEqual(_line(self.new, "hook opens a question")["points"], 10)

    def test_twist_is_found_by_role_or_by_its_turn_word(self):
        self.assertEqual(craft.twist_index(MYSTERY), 2)
        self.assertIsNone(craft.twist_index(TEXTBOOK))
        unmarked = _script("x", [(None, "One."), (None, "Two here."), (None, "But three turns."), (None, "Four.")])
        self.assertEqual(craft.twist_index(unmarked), 2)
        last_only = _script("x", [(None, "One."), (None, "Two here."), (None, "But the end.")])
        self.assertIsNone(craft.twist_index(last_only), "the last beat is the loop, never the twist")
        self.assertEqual(_line(self.old, "twist in the middle")["points"], 0)
        self.assertEqual(self.new["twist_beat"], 3)

    def test_list_joints_cost_points_and_causal_joints_earn_them(self):
        self.assertLess(_line(self.old, "but / therefore spine")["points"], 3)
        self.assertEqual(_line(self.new, "but / therefore spine")["points"], 5)

    def test_a_closed_long_ending_does_not_loop(self):
        old, new = _line(self.old, "ending loops"), _line(self.new, "ending loops")
        self.assertLessEqual(old["points"], 2)
        self.assertEqual(new["points"], 9)
        self.assertIn("fix", old)
        self.assertNotIn("fix", new)

    def test_every_lost_point_names_its_fix(self):
        for half in (self.old, self.new):
            for x in half["lines"]:
                self.assertEqual("fix" in x, x["points"] < x["of"], x)

    def test_length_target(self):
        self.assertEqual(_line(self.new, "length")["points"], 4)
        self.assertGreaterEqual(self.new["seconds_estimate"], craft.TARGET_SEC[0])
        self.assertLessEqual(self.new["seconds_estimate"], craft.TARGET_SEC[1])


class MediaHalf(unittest.TestCase):
    def test_the_old_render_scores_low_and_the_new_one_high(self):
        old, new = craft.media_score(OLD_RENDER), craft.media_score(NEW_RENDER)
        self.assertLessEqual(old["score"], 22, old)
        self.assertGreaterEqual(new["score"], 46, new)

    def test_dead_air_and_a_silent_tail_cost_points(self):
        self.assertEqual(_line(craft.media_score(OLD_RENDER), "no dead air")["points"], 0)
        self.assertEqual(_line(craft.media_score(NEW_RENDER), "no dead air")["points"], 10)
        one = {**NEW_RENDER, "dead_air": [{"at": 5.0, "sec": 0.4}]}
        self.assertEqual(_line(craft.media_score(one), "no dead air")["points"], 7.5)

    def test_a_long_still_stretch_is_caught_and_a_punch_in_breaks_it(self):
        still = {**NEW_RENDER, "shots": [(0.0, 2.0), (2.0, 5.6), (5.6, 7.6)], "punches": []}
        self.assertEqual(_line(craft.media_score(still), "picture changes")["points"], 2)
        punched = {**still, "punches": [3.9]}
        self.assertGreaterEqual(_line(craft.media_score(punched), "picture changes")["points"], 7)

    def test_loudness_window(self):
        loud = {**NEW_RENDER, "lufs": -9.0, "true_peak_db": -0.2}
        self.assertEqual(_line(craft.media_score(loud), "loudness")["points"], 0)
        self.assertEqual(_line(craft.media_score(NEW_RENDER), "loudness")["points"], 6)

    def test_bed_and_effects(self):
        self.assertEqual(_line(craft.media_score(OLD_RENDER), "music bed and effects")["points"], 0)
        self.assertEqual(_line(craft.media_score(NEW_RENDER), "music bed and effects")["points"], 10)
        over = {**NEW_RENDER, "bed": {"present": True, "duck_db": 14.0}}
        self.assertEqual(_line(craft.media_score(over), "music bed and effects")["points"], 8)

    def test_dark_first_frame(self):
        self.assertLess(_line(craft.media_score(OLD_RENDER), "first frame stops the thumb")["points"], 5)
        self.assertEqual(_line(craft.media_score(NEW_RENDER), "first frame stops the thumb")["points"], 8)


class Whole(unittest.TestCase):
    def test_check_doubles_the_script_half_and_render_adds_the_media_half(self):
        half = craft.script_score(MYSTERY, pace=script_mod.pace(1.15, True))
        alone = craft.combine(half, None)
        self.assertEqual(alone["score"], round(2 * half["score"], 1))
        both = craft.combine(half, craft.media_score(NEW_RENDER))
        self.assertEqual(both["of"], 100)
        self.assertGreaterEqual(both["score"], 88)
        self.assertEqual(both["verdict"], "viral-ready")
        before = craft.combine(craft.script_score(TEXTBOOK), craft.media_score(OLD_RENDER))
        self.assertLess(before["score"], 50)
        self.assertEqual(before["verdict"], "bleak")
        self.assertGreater(len(before["fixes"]), 6)

    def test_the_floor_refuses_only_when_a_channel_sets_it(self):
        before = craft.combine(craft.script_score(TEXTBOOK), craft.media_score(OLD_RENDER))
        self.assertEqual(craft.floor_problems(before, None), [])
        got = craft.floor_problems(before, 70)
        self.assertEqual([g.split(":")[0] for g in got], ["CRAFT_SCORE_LOW", "CRAFT_SCRIPT_LOW", "CRAFT_MEDIA_LOW"])
        self.assertIn("| fix:", got[0])
        after = craft.combine(craft.script_score(MYSTERY, pace=script_mod.pace(1.15, True)),
                              craft.media_score(NEW_RENDER))
        self.assertEqual(craft.floor_problems(after, 70), [])

    def test_verdict_bands(self):
        self.assertEqual([craft.verdict(x) for x in (49.9, 50, 69.9, 70, 84.9, 85)],
                         ["bleak", "average", "average", "strong", "strong", "viral-ready"])


class Measurements(unittest.TestCase):
    def test_voice_gaps_reports_pauses_over_a_quarter_second_and_the_tail(self):
        rate = 24000
        tone = lambda sec: 0.4 * np.sin(2 * np.pi * 200 * np.arange(int(sec * rate)) / rate)
        x = np.concatenate([tone(1.0), np.zeros(int(0.5 * rate)), tone(1.0), np.zeros(int(0.1 * rate)), tone(0.5),
                            np.zeros(int(0.7 * rate))])
        with tempfile.TemporaryDirectory() as d:
            sf.write(str(Path(d) / "vo.wav"), x, rate)
            gaps, tail = craft.voice_gaps(Path(d) / "vo.wav")
        self.assertEqual(len(gaps), 1)
        self.assertAlmostEqual(gaps[0]["at"], 1.0, delta=0.02)
        self.assertAlmostEqual(gaps[0]["sec"], 0.5, delta=0.02)
        self.assertAlmostEqual(tail, 0.7, delta=0.02)

    def test_frame_stats(self):
        with tempfile.TemporaryDirectory() as d:
            dark, vivid = Path(d) / "dark.png", Path(d) / "vivid.png"
            Image.new("RGB", (64, 64), (20, 20, 20)).save(dark)
            arr = np.zeros((64, 64, 3), dtype=np.uint8)
            arr[:, :32] = (255, 200, 0)
            arr[:, 32:] = (10, 30, 160)
            Image.fromarray(arr).save(vivid)
            a, b = craft.frame_stats(dark), craft.frame_stats(vivid)
            rows = craft.frame_stats(vivid, rows=(0, 8))
        self.assertAlmostEqual(a["luma"], 20, delta=1)
        self.assertLess(a["saturation"], 0.01)
        self.assertGreater(b["luma"], 90)
        self.assertGreater(b["contrast"], 60)
        self.assertGreater(b["saturation"], 0.9)
        self.assertEqual(rows["luma"], b["luma"])


class Schema(unittest.TestCase):
    def test_a_beat_may_carry_a_role_and_old_beats_still_load(self):
        self.assertEqual(Beat.model_validate({"role": "twist", "text": "But it snaps.", "footage": "sun"}).role,
                         "twist")
        self.assertIsNone(Beat.model_validate({"text": "The Sun twists.", "footage": "sun"}).role)
        self.assertEqual(
            sorted(craft.ROLES),
            sorted(["hook", "setup", "twist", "mechanism", "escalation", "climax", "payoff", "loop"]),
        )
        for role in craft.ROLES:
            Beat.model_validate({"role": role, "text": "The Sun twists.", "footage": "sun"})

    def test_an_unknown_role_is_refused(self):
        with self.assertRaises(ValidationError):
            Beat.model_validate({"role": "epilogue", "text": "The Sun twists.", "footage": "sun"})

    def test_the_shipped_showcase_script_marks_its_six_roles(self):
        path = Path(__file__).resolve().parents[1] / "studio_data" / "test_scripts" / "v2" / "sun-magnetic-twist.json"
        script, _, problems = script_mod.load_script(path)
        self.assertEqual(problems, [])
        self.assertEqual([b.role for b in script.beats], ["hook", "setup", "twist", "mechanism", "payoff", "loop"])
        self.assertEqual(craft.twist_index(script), 2)


class VideoName(unittest.TestCase):
    def test_a_render_is_named_after_its_topic(self):
        from studio import cli
        self.assertEqual(cli.video_name("sun-magnetic-field-twists-until-it-snaps"),
                         "sun-magnetic-field-twists-until-it-snaps.mp4")
        src = Path(cli.__file__).read_text(encoding="utf-8")
        self.assertNotIn('work / "final.mp4"', src, "the render must not go back to one fixed file name")
        self.assertIn("work / video_name(script.topic_key)", src)


class Pace(unittest.TestCase):
    def test_classic_voice_keeps_the_calibrated_estimate(self):
        self.assertEqual(script_mod.pace(1.1, False), 1.0)
        self.assertEqual(script_mod.pace(1.15, False), 1.0)

    def test_the_chain_is_faster_and_matches_its_measurement(self):
        """Measured 2026-12-13 (am_michael, Sun script): 32.39 s estimated -> 28.72 s at 1.1 and 28.07 s at 1.15."""
        self.assertAlmostEqual(32.39 * script_mod.pace(1.1, True), 28.72, delta=0.15)
        self.assertAlmostEqual(32.39 * script_mod.pace(1.15, True), 28.07, delta=0.15)

    def test_validate_applies_the_pace_to_the_length_gate(self):
        text = " ".join(["The Sun keeps turning and the field keeps winding around it."] * 18)
        script = SimpleNamespace(channel="mode_b", beats=[SimpleNamespace(text=text, footage="sun", visual=None)],
                                 narration=text, title="t", hook_text="h", description="d", compare=None)
        est = script_mod.estimate_seconds(text)
        self.assertGreater(est, script_mod.MAX_SEC / (1 + script_mod.EST_ERR))
        slow = script_mod.validate(script, expected_channel="mode_b")
        self.assertTrue(any(p.startswith("NARRATION_LENGTH") for p in slow))
        if est * script_mod.pace(1.3, True) <= script_mod.MAX_SEC / (1 + script_mod.EST_ERR):
            fast = script_mod.validate(script, expected_channel="mode_b", pace=script_mod.pace(1.3, True))
            self.assertFalse(any(p.startswith("NARRATION_LENGTH") for p in fast))


if __name__ == "__main__":
    unittest.main()
