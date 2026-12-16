"""Viral Craft v3 (2026-12-15): AI cliché detection in the 4-7.5s drop zone + hook_audit."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from studio import craft, script as script_mod


def _script(hook: str, beats: list[tuple[str | None, str]], title: str = "") -> SimpleNamespace:
    return SimpleNamespace(title=title, hook_text=hook, beats=[SimpleNamespace(text=t, role=r) for r, t in beats])


class CraftV3Tests(unittest.TestCase):
    def test_detects_exact_measured_4_to_7s_retention_drop_cliches(self):
        # Exact Beat 2 phrasing from published Moon (ObMfnjyW77w) & Hurricane (0OmHmh30hdQ) Shorts that bled viewers
        cliche_script = _script("Can anything hide the Sun?", [
            ("hook", "Something huge blots out stars twice as wide as Earth."),
            ("setup", "The easy guess is stillness. Enduring myth says planets never tilt."),
            ("twist", "But NASA clocked 11 times Earth's width racing across its face."),
            ("mechanism", "So gravity compresses the core until radiation blasts outward."),
            ("payoff", "Then the cloud swallows 1.3 million Earths in one surge."),
            ("loop", "And when the pressure spikes again…"),
        ])
        half = craft.script_score(cliche_script, pace=script_mod.pace(1.15, True))
        self.assertGreaterEqual(len(half["cliches"]), 2)
        phrases = {c["phrase"] for c in half["cliches"]}
        self.assertIn("the easy guess is", phrases)
        self.assertIn("enduring myth", phrases)
        self.assertGreater(half["cliche_penalty"], 0.0)
        self.assertLess(half["score"], half["raw_score"])
        self.assertEqual(half["hook_audit"]["beat2_drop_risk"], "high")
        self.assertFalse(half["hook_audit"]["beat2_escalation"])

        combined = craft.combine(half, None)
        self.assertEqual(combined["cliches"], half["cliches"])
        self.assertTrue(any("AI cliché" in f for f in combined["fixes"]))

    def test_clean_escalating_scale_script_has_zero_cliches_and_viral_score(self):
        clean_scale = _script("Until Earth disappears", [
            ("hook", "Zoom out from Earth until it vanishes into black."),
            ("setup", "Eleven Earths side by side barely cross Jupiter's waist."),
            ("twist", "But it takes 1.3 million Earths just to fill the Sun."),
            ("mechanism", "So our home shrinks into one pale grain of sand, because stars outweigh worlds."),
            ("payoff", "Even the nearest star sits 4.24 light-years away across our 100,000-light-year galaxy."),
            ("loop", "And the distance keeps stretching before you…"),
        ])
        half = craft.script_score(clean_scale, pace=script_mod.pace(1.15, True))
        self.assertEqual(half["cliches"], [])
        self.assertEqual(half["cliche_penalty"], 0.0)
        self.assertEqual(half["hook_audit"]["beat2_drop_risk"], "low")
        self.assertTrue(half["hook_audit"]["beat2_escalation"])
        self.assertGreaterEqual(len(half["hook_audit"]["scale_contrast_cues"]), 2)

        combined = craft.combine(half, None)
        self.assertGreaterEqual(combined["score"], 85.0)
        self.assertEqual(combined["verdict"], "viral-ready")
        self.assertTrue(half["hook_audit"]["hook_agreement"]["agree"])
        self.assertFalse(half["hook_audit"]["beat2_repeats_hook"])
        self.assertTrue(half["hook_audit"]["payoff_fulfilled"])

    def test_flags_vague_curiosity_bait_and_hook_mismatch_and_paraphrase_stall(self):
        bad_behavior = _script(
            "Galaxy black hole",
            [
                ("hook", "Jupiter spins faster than almost any planet."),
                ("setup", "Jupiter actually spins faster than almost every planet."),
                ("twist", "Wait until the end to see Saturn spin!"),
                ("mechanism", "Because gas moves fast in clouds."),
                ("payoff", "Space is big."),
                ("loop", "So look up..."),
            ],
            title="Solar Flares Secret",
        )
        half = craft.script_score(bad_behavior, pace=script_mod.pace(1.15, True))
        audit = half["hook_audit"]
        self.assertIn("wait until the end", {c["phrase"] for c in half["cliches"]})
        self.assertFalse(audit["hook_agreement"]["agree"])
        self.assertTrue(audit["beat2_repeats_hook"])
        self.assertFalse(audit["payoff_fulfilled"])
        self.assertGreater(audit["second_decision_window_pct"][1], 20.0)
        self.assertGreaterEqual(len(audit["behavioral_fixes"]), 3)

    def test_sensory_pedagogy_rewards_master_teacher_framing_and_flags_encyclopedia_runons(self):
        teacher = _script(
            "Hold one grain of sand",
            [
                ("hook", "Hold a grain of sand, right above your palm."),
                ("setup", "Your fingernail swallows ten, as gravity pulls inward."),
                ("twist", "But 1.3 million Earths vanish inside our Sun."),
                ("mechanism", "Because gravity crushes gas, until core heat pushes back."),
                ("payoff", "Wait — compared to our galaxy, Earth is dust in your room."),
                ("loop", "Look down at your palm again…"),
            ],
            title="Hold a Grain of Sand",
        )
        t_audit = craft.hook_audit(teacher, pace=script_mod.pace(1.15, True))["sensory_pedagogy"]
        self.assertEqual(t_audit["master_teacher_score"], 4)
        self.assertTrue(t_audit["clause_chunking_ok"])
        self.assertIn("your", t_audit["self_reference_hits"])
        self.assertIn("sand", t_audit["human_anchor_hits"])
        self.assertTrue(set(t_audit["motor_verb_hits"]) & {"swallows", "vanish"})

        runon = _script(
            "Solar mass spectroscopy analysis",
            [
                ("hook", "Spectroscopic data indicates stellar convection currents persist across multiple latitude zones continuously."),
                ("setup", "Astronomical plasma exhibits differential rotational velocity across heliographic coordinates."),
                ("twist", "However measurements demonstrate twenty-five rotations near lower latitudes."),
                ("mechanism", "Magnetic flux accumulates through magnetohydrodynamic shear."),
                ("payoff", "Photospheric eruptions distribute coronal particles throughout interplanetary trajectories."),
                ("loop", "Solar physics continues cycling."),
            ],
            title="Stellar Spectroscopy Study",
        )
        r_full = craft.hook_audit(runon, pace=script_mod.pace(1.15, True))
        r_ped = r_full["sensory_pedagogy"]
        self.assertFalse(r_ped["clause_chunking_ok"])
        self.assertEqual(r_ped["self_reference_hits"], [])
        self.assertEqual(r_ped["human_anchor_hits"], [])
        self.assertLess(r_ped["master_teacher_score"], 2)
        fixes = " ".join(r_full["behavioral_fixes"])
        self.assertIn("clause chunking", fixes)
        self.assertIn("self-recognition", fixes)
        self.assertIn("human-scale touchstone", fixes)


if __name__ == "__main__":
    unittest.main()
