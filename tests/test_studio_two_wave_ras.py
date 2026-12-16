"""Two-Wave RAS 84s audio beds, pinna transient, dissonant riser, role prosody, looming camera, HUD, and Phase-2 SegmentSpec seam."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import assemble, look, media, mixer, sfxsynth, voice  # noqa: E402
from studio.script import Script  # noqa: E402


class TwoWaveRasTests(unittest.TestCase):
    def test_sfxsynth_84s_bed_and_new_ras_sfx_are_deterministic_and_in_band(self):
        self.assertEqual(sfxsynth.BED_SEC, 84.0)
        snap = sfxsynth.sfx_ras_transient()
        self.assertEqual(snap.ndim, 2)
        spec = np.abs(np.fft.rfft(snap.mean(axis=1)))
        freqs = np.fft.rfftfreq(len(snap), 1.0 / sfxsynth.SR)
        pinna_e = float(np.sum(spec[(freqs >= 2200) & (freqs <= 4200)] ** 2))
        total_e = float(np.sum(spec ** 2)) + 1e-12
        self.assertGreater(pinna_e / total_e, 0.45)

        riser = sfxsynth.sfx_riser_dissonant()
        self.assertAlmostEqual(len(riser) / sfxsynth.SR, 2.2, places=2)
        q = len(riser) // 4
        self.assertGreater(float(np.abs(riser[-q:]).mean()), 3.0 * float(np.abs(riser[:q]).mean()))

        bed_short = sfxsynth.cosmic_dissonant_horizon(sec=4.0)
        rms_db = 10.0 * np.log10(float(np.mean(np.square(bed_short))) + 1e-12)
        self.assertAlmostEqual(rms_db, sfxsynth.BED_RMS_DB, delta=0.6)

    def test_voice_role_prosody_and_two_wave_gaps(self):
        roles = ["hook", "setup", "twist", "mechanism", "escalation", "climax", "payoff", "loop"]
        speeds, stabs = voice.role_prosody(roles, 8, 1.05, 0.40, twist=2, climax=5)
        self.assertGreater(speeds[0], speeds[1])
        self.assertLess(speeds[5], speeds[1])
        self.assertIsNotNone(stabs[5])
        self.assertLess(stabs[5], stabs[3])
        gaps = voice.beat_gaps(8, twist=2, climax=5, anchor_after=2)
        self.assertEqual(gaps[2], voice.TWIST_GAP_SEC)
        self.assertEqual(gaps[3], voice.POST_ANCHOR_GAP_SEC)
        self.assertEqual(gaps[5], voice.CLIMAX_GAP_SEC)

    def test_plan_cues_clamps_climax_riser_when_spans_are_tight(self):
        spans = [(0.0, 4.0), (4.0, 12.0), (12.0, 20.0), (20.0, 21.6), (21.6, 30.0)]
        cues = mixer.plan_cues(spans, twist=2, climax=4, pops=[5.0, 21.65])
        ids = [c.id for c in cues]
        self.assertIn("sfx_riser_dissonant", ids)
        self.assertIn("sfx_ras_transient", ids)
        riser_cue = next(c for c in cues if c.id == "sfx_riser_dissonant")
        # Riser start must not overlap Wave-1 twist hit at 12.0s
        self.assertGreaterEqual(riser_cue.t, 12.3)
        # Pop within 0.35s of Wave-2 climax (21.6s) is suppressed to avoid clutter
        self.assertFalse(any(c.id == "sfx_text_pop" and abs(c.t - 21.6) < 0.3 for c in cues))

    def test_look_motion_onset_looming_saturation_ramp_and_goal_gradient_ass(self):
        shots = [(0.0, 2.0), (2.0, 4.5), (20.0, 22.8), (48.0, 51.0)]
        moves = look.plan_moves(shots, emphasis=[], twist_at=20.0, climax_at=48.0)
        self.assertEqual(moves[3]["kind"], "looming")
        z_expr = media.zoom_expr(moves[3], 90)
        self.assertIn("if(lt(on,", z_expr)

        flashes = look.flash_times(20.0, 48.0)
        self.assertEqual(flashes, [0.0, 20.0, 48.0])
        vf = look.final_filter(flashes, climax_at=48.0, calm_spans=[(22.8, 42.0)])
        self.assertIn("saturation=", vf)
        self.assertIn("between(t,22.800,42.000)", vf)

        with tempfile.TemporaryDirectory() as d:
            ass_path = Path(d) / "captions.ass"
            words = [
                {"word": "Right", "show": "RIGHT", "start": 0.0, "end": 0.4},
                {"word": "120", "show": "120", "start": 48.05, "end": 48.6, "g": 1},
            ]
            badges = [{"text": "120 TIMES", "start": 48.02, "end": 50.6, "row": 0, "with_hook": False}]
            assemble.build_ass(
                words,
                "SOLAR HALO",
                2.6,
                ass_path,
                kinetic=True,
                badges=badges,
                twist_at=20.0,
                climax_at=48.0,
                deep_70s=True,
                show_stage_hud=True,
            )
            ass_txt = ass_path.read_text(encoding="utf-8")
            # Wave-2 coral color (&H001F5AFF&) + clean dark-pill Hook (no solid gold background) + opt-in STAGE HUD
            self.assertIn("&H001F5AFF&", ass_txt)
            self.assertIn("STAGE", ass_txt)
            hook_line = next(ln for ln in ass_txt.splitlines() if ",Hook," in ln)
            self.assertNotIn(r"\3c&H0000D4FF&", hook_line)

    def test_plan_segments_merges_contiguous_insert_id_spans_for_phase2_seam(self):
        s = Script.model_validate(
            {
                "schema_version": "studio.script.v2",
                "channel": "mode_b",
                "duration_mode": "deep_70s",
                "topic_key": "seam-test",
                "title": "Phase Two Seam Test",
                "hook_text": "Seam test",
                "facts": [
                    {
                        "id": "f1",
                        "quote": "The Sun measures 1.4 million kilometers across.",
                        "source_url": "https://science.nasa.gov/sun/facts/",
                    }
                ],
                "beats": [
                    {"role": "hook", "footage": "sun", "text": "Hook beat."},
                    {
                        "role": "escalation",
                        "footage": "sun",
                        "insert": {
                            "kind": "hf_diagram",
                            "insert_id": "act3",
                            "diagram": "magnetic_snap",
                            "fact": "f1",
                            "figures": ["1.4 million kilometers"],
                            "labels": ["Sun"],
                        },
                        "text": "Escalation {q:f1|1.4 million kilometers}.",
                    },
                    {
                        "role": "climax",
                        "footage": "sun",
                        "insert": {
                            "kind": "hf_diagram",
                            "insert_id": "act3",
                            "diagram": "magnetic_snap",
                            "fact": "f1",
                            "figures": ["1.4 million kilometers"],
                            "labels": ["Sun"],
                        },
                        "text": "Climax {q:f1|1.4 million kilometers}.",
                    },
                    {"role": "loop", "footage": "sun", "text": "Loop beat."},
                ],
                "description": "Seam test description for Phase 2.",
            }
        )
        segs = assemble.plan_segments(s, [(0.0, 4.0), (4.0, 12.0), (12.0, 20.0), (20.0, 24.0)])
        self.assertEqual([g.kind for g in segs], ["footage", "hf_insert", "footage"])
        self.assertEqual(segs[1].beat_indices, (1, 2))
        self.assertEqual((segs[1].start_frame, segs[1].end_frame), (120, 600))

    def test_plan_cues_guards_inverted_climax_heartbeat_bleed_and_negative_pops(self):
        spans = [(0.0, 3.0), (3.0, 6.0), (6.0, 10.0), (10.0, 11.0), (11.0, 14.0)]
        # Inverted climax=2 < twist=3 should not produce overlapping climax+twist risers across 10.0s blackout
        inv_cues = mixer.plan_cues(spans, twist=3, climax=2, pops=[-0.3, 10.05, 4.5])
        self.assertFalse(any(c.id == "sfx_riser_dissonant" for c in inv_cues), inv_cues)
        self.assertTrue(all(c.t >= 0.0 for c in inv_cues), inv_cues)
        self.assertFalse(any(c.id == "sfx_text_pop" and abs(c.t - 10.0) < mixer.PIVOT_POP_GUARD_SEC for c in inv_cues))

        # Tight climax where riser doesn't fit: heartbeats (0.75s tail) must stop >= 1.03s before climax_at
        tight_spans = [(0.0, 2.0), (2.0, 4.0), (4.0, 5.2), (5.2, 6.0), (6.0, 8.0)]
        tight_cues = mixer.plan_cues(tight_spans, twist=1, climax=4, pops=[])
        climax_at = tight_spans[4][0]
        hb_climax = [c for c in tight_cues if c.id == "sfx_heartbeat_thump" and c.why == "climax build-up"]
        for c in hb_climax:
            self.assertLessEqual(c.t + 0.75, climax_at - mixer.CLIMAX_DROPOUT_PRE_SEC, c)

    def test_progress_hud_sits_top_right_without_overlapping_top_left_provenance_badge(self):
        import re
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            ass_path = Path(d) / "hud.ass"
            words = [
                {"word": "Solar", "start": 0.1, "end": 0.5, "show": "SOLAR"},
                {"word": "storm", "start": 65.0, "end": 66.0, "show": "STORM"},
            ]
            assemble.build_ass(
                words,
                "Power Earth",
                3.0,
                ass_path,
                kind="mode_b",
                kinetic=True,
                badges=[],
                twist_at=18.0,
                climax_at=48.0,
                deep_70s=True,
                show_stage_hud=True,
            )
            ass_txt = ass_path.read_text(encoding="utf-8")
            # Every STAGE progress event on Layer 2 must sit on the top-right (x >= 620, <= 880), clear of x=56..260 portrait badge
            layer2 = [ln for ln in ass_txt.splitlines() if ln.startswith("Dialogue: 2,")]
            self.assertTrue(layer2)
            for ln in layer2:
                m = re.search(r"\\pos\((\d+),(\d+)\)", ln)
                self.assertIsNotNone(m, ln)
                x_pos = int(m.group(1))
                self.assertGreaterEqual(x_pos, 600, ln)
                self.assertLessEqual(x_pos, 888, ln)

    def test_documentary_cues_suppress_whoosh_and_pop_spam_while_preserving_ras_pivots(self):
        spans = [(0.0, 6.0), (6.0, 13.0), (13.0, 21.0), (21.0, 30.0), (30.0, 42.0), (42.0, 52.0), (52.0, 64.0)]
        cues = mixer.plan_cues(spans, twist=2, climax=5, pops=[1.2, 7.5, 23.0, 44.0], documentary=True)
        cue_ids = {c.id for c in cues}
        self.assertNotIn("sfx_whoosh_fast", cue_ids)
        self.assertNotIn("sfx_text_pop", cue_ids)
        self.assertIn("sfx_sub_drop", cue_ids)
        self.assertIn("sfx_glitch_snap", cue_ids)
        self.assertIn("sfx_ras_transient", cue_ids)

    def test_deep70s_beat_gaps_preserve_natural_breathing_air(self):
        gaps = voice.beat_gaps(6, twist=2, climax=4, deep_70s=True)
        self.assertEqual(gaps[0], 0.0)
        self.assertEqual(gaps[1], 0.34)
        self.assertEqual(gaps[2], 0.38)
        self.assertEqual(gaps[3], 0.34)
        self.assertEqual(gaps[4], 0.42)
        self.assertEqual(gaps[5], 0.34)

    def test_number_groups_and_clause_slicer_stop_at_year_comma_punctuation(self):
        from types import SimpleNamespace
        from studio import cli, writer

        txt = "It erupted in 2012, including a huge plasma cloud."
        slot = SimpleNamespace(char_start=txt.index("2012"), char_end=len(txt))
        groups = cli._number_groups(txt, [slot])
        toks = txt.split()
        grouped_words = [toks[i] for i in sorted(groups) if groups[i] == 0]
        self.assertEqual(grouped_words, ["2012,"])

        clauses = writer.extract_valid_clauses(
            "The Sun unleashed flares on July 12, 2012, including a fast blast. These CMEs raced outward."
        )
        for c in clauses:
            self.assertFalse(c.lower().startswith("2012,"))
            self.assertFalse(c.lower().startswith("including "))
            self.assertNotIn("CMEs", c)


if __name__ == "__main__":
    unittest.main()
