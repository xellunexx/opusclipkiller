"""Coordinated hook waveform/frame signal verification and offline hook_xray.html visual inspector."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import hook_audit  # noqa: E402
from studio.mixer import Cue  # noqa: E402
from studio.script import Script  # noqa: E402


class HookXrayTests(unittest.TestCase):
    def _make_script(self) -> Script:
        return Script.model_validate(
            {
                "schema_version": "studio.script.v2",
                "channel": "mode_b",
                "duration_mode": "deep_70s",
                "blueprint_id": "mechanism_to_extreme",
                "topic_key": "xray-test",
                "title": "Xray Verification Test",
                "hook_text": "20,000 years",
                "beats": [
                    {"role": "hook", "footage": "sun", "text": "Right now a solar flare releases massive energy."},
                    {"role": "setup", "footage": "sun", "text": "That energy hides inside magnetic loops."},
                    {"role": "twist", "footage": "sun", "text": "But twisted loops trap plasma until the field breaks."},
                    {"role": "mechanism", "footage": "sun", "text": "The field stretches thin because solar spin shears the base."},
                    {"role": "mechanism", "footage": "sun", "text": "Opposite lines touch and snap plasma outward."},
                    {"role": "escalation", "footage": "sun", "text": "That plasma races across space toward Earth."},
                    {"role": "climax", "footage": "sun", "text": "Tonight it slams your sky and lights auroras overhead."},
                    {"role": "payoff", "footage": "sun", "text": "Every aurora begins as a magnetic knot on our star."},
                    {"role": "loop", "footage": "sun", "text": "And the next knot twists right now..."},
                ],
                "description": "Xray test description for verification.",
            }
        )

    def test_hook_audit_passes_clean_silence_blackouts_and_writes_offline_html(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            sr = 24000
            n = sr * 16
            t = np.arange(n) / sr
            vo = 0.25 * np.sin(2 * np.pi * 220 * t)
            mix = vo.copy()
            bed = 0.012 * np.sin(2 * np.pi * 110 * t)  # >26 dB below voice
            for turn, pre in ((4.0, 0.23), (12.0, 0.28)):
                a, b = int((turn - pre) * sr), int((turn - 0.01) * sr)
                vo[a:b] = 0.0
                mix[a:b] = 0.0
                bed[a:b] = 0.0
            sf.write(str(work / "vo.wav"), vo, sr)
            sf.write(str(work / "mix.wav"), mix, sr)
            sf.write(str(work / "stem_bed.wav"), bed, sr)
            s = self._make_script()
            spans = [
                (0.0, 2.0),
                (2.0, 4.0),
                (4.0, 6.0),
                (6.0, 8.0),
                (8.0, 10.0),
                (10.0, 12.0),
                (12.0, 14.0),
                (14.0, 15.0),
                (15.0, 16.0),
            ]
            cues = [
                Cue("sfx_sub_drop", 0.02, -8.0, "hook"),
                Cue("sfx_glitch_snap", 4.0, -11.0, "twist"),
                Cue("sfx_ras_transient", 12.0, -10.5, "climax"),
            ]
            audit = hook_audit.audit_render(
                work=work,
                script=s,
                xs=s,
                spans=spans,
                words=[{"word": "Right", "start": 0.0, "end": 0.3}],
                mix_wav=work / "mix.wav",
                vo_wav=work / "vo.wav",
                bed_stem=work / "stem_bed.wav",
                cues=cues,
                flashes=[0.0, 4.0, 12.0],
                badges=[{"text": "20,000", "start": 12.01, "end": 14.0}],
                flash_safety={"passed": True, "max_flashes_in_1s": 1},
                twist=2,
                climax=6,
            )
            self.assertTrue(audit["passed"], audit["problems"])
            self.assertGreaterEqual(audit["checks"]["mechanism_speech_snr_db"], 16.0)
            self.assertGreaterEqual(audit["checks"]["wcag_min_contrast"], 4.5)

            html_path = hook_audit.write_xray_html(
                audit, video_name="xray-test.mp4", out_path=work / "hook_xray.html"
            )
            html = html_path.read_text(encoding="utf-8")
            self.assertIn("xray-test.mp4", html)
            self.assertIn("timeupdate", html)
            self.assertIn("WAVE 2", html)
            self.assertNotIn("https://cdn.", html)

    def test_hook_audit_flags_bleed_inside_pre_climax_silence_window(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            sr = 24000
            t = np.arange(sr * 16) / sr
            loud = 0.25 * np.sin(2 * np.pi * 220 * t)
            sf.write(str(work / "vo.wav"), loud, sr)
            sf.write(str(work / "mix.wav"), loud, sr)
            s = self._make_script()
            spans = [
                (0.0, 2.0),
                (2.0, 4.0),
                (4.0, 6.0),
                (6.0, 8.0),
                (8.0, 10.0),
                (10.0, 12.0),
                (12.0, 14.0),
                (14.0, 15.0),
                (15.0, 16.0),
            ]
            audit = hook_audit.audit_render(
                work=work,
                script=s,
                xs=s,
                spans=spans,
                words=[],
                mix_wav=work / "mix.wav",
                vo_wav=work / "vo.wav",
                bed_stem=None,
                cues=[Cue("sfx_ras_transient", 12.0, -10.5, "climax")],
                flashes=[0.0, 4.0, 12.0],
                badges=[],
                flash_safety={"passed": True, "max_flashes_in_1s": 1},
                twist=2,
                climax=6,
            )
            self.assertFalse(audit["passed"])
            self.assertTrue(any(p.startswith("HOOK_SILENCE_BLEED:") for p in audit["problems"]), audit["problems"])

    def test_hook_audit_flags_masked_mechanism_speech_when_bed_is_too_loud(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            sr = 24000
            t = np.arange(sr * 16) / sr
            vo = 0.15 * np.sin(2 * np.pi * 220 * t)
            loud_bed = 0.09 * np.sin(2 * np.pi * 110 * t)  # SNR < 5 dB!
            for turn, pre in ((4.0, 0.23), (12.0, 0.28)):
                a, b = int((turn - pre) * sr), int((turn - 0.01) * sr)
                vo[a:b] = 0.0
                loud_bed[a:b] = 0.0
            sf.write(str(work / "vo.wav"), vo, sr)
            sf.write(str(work / "mix.wav"), vo + loud_bed, sr)
            sf.write(str(work / "stem_bed.wav"), loud_bed, sr)
            s = self._make_script()
            spans = [
                (0.0, 2.0),
                (2.0, 4.0),
                (4.0, 6.0),
                (6.0, 8.0),
                (8.0, 10.0),
                (10.0, 12.0),
                (12.0, 14.0),
                (14.0, 15.0),
                (15.0, 16.0),
            ]
            audit = hook_audit.audit_render(
                work=work,
                script=s,
                xs=s,
                spans=spans,
                words=[],
                mix_wav=work / "mix.wav",
                vo_wav=work / "vo.wav",
                bed_stem=work / "stem_bed.wav",
                cues=[Cue("sfx_glitch_snap", 4.0, -11.0, "twist"), Cue("sfx_ras_transient", 12.0, -10.5, "climax")],
                flashes=[0.0, 4.0, 12.0],
                badges=[],
                flash_safety={"passed": True, "max_flashes_in_1s": 1},
                twist=2,
                climax=6,
            )
            self.assertFalse(audit["passed"])
            self.assertTrue(any(p.startswith("HOOK_SPEECH_MASKED:") for p in audit["problems"]), audit["problems"])

    def test_hook_audit_skips_silence_and_pivot_sync_when_vo_chain_or_footage_disabled(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            sr = 24000
            t = np.arange(sr * 16) / sr
            continuous = 0.18 * np.sin(2 * np.pi * 220 * t)
            sf.write(str(work / "vo.wav"), continuous, sr)
            s = self._make_script()
            spans = [
                (0.0, 2.0), (2.0, 4.0), (4.0, 6.0), (6.0, 8.0), (8.0, 10.0),
                (10.0, 12.0), (12.0, 14.0), (14.0, 15.0), (15.0, 16.0),
            ]
            # 1) Single-pass VO channel (original: vo_chain_enabled=False, pivot_av_sync_enabled=False)
            audit_orig = hook_audit.audit_render(
                work=work,
                script=s,
                xs=s,
                spans=spans,
                words=[],
                mix_wav=None,
                vo_wav=work / "vo.wav",
                bed_stem=None,
                cues=[],
                flashes=[0.0],
                badges=[],
                flash_safety={"passed": True, "max_flashes_in_1s": 1},
                twist=2,
                climax=None,
                vo_chain_enabled=False,
                pivot_av_sync_enabled=False,
            )
            self.assertTrue(audit_orig["passed"], audit_orig["problems"])

            # 2) mode_b ladder/flight (vo_chain_enabled=True with blackouts, pivot_av_sync_enabled=False with rung flashes)
            silenced = continuous.copy()
            for turn, pre in ((4.0, 0.24), (12.0, 0.28)):
                silenced[int((turn - pre) * sr):int((turn - 0.01) * sr)] = 0.0
            sf.write(str(work / "mix.wav"), silenced, sr)
            audit_ladder = hook_audit.audit_render(
                work=work,
                script=s,
                xs=s,
                spans=spans,
                words=[],
                mix_wav=work / "mix.wav",
                vo_wav=work / "vo.wav",
                bed_stem=None,
                cues=[Cue("sfx_ladder_note_1", 1.8, -10.0, "rung 1")],
                flashes=[0.0, 1.8, 6.2, 10.2],
                badges=[],
                flash_safety={"passed": True, "max_flashes_in_1s": 1},
                twist=2,
                climax=6,
                vo_chain_enabled=True,
                pivot_av_sync_enabled=False,
            )
            self.assertTrue(audit_ladder["passed"], audit_ladder["problems"])

    def test_hook_audit_fails_closed_when_pivot_sfx_cue_missing(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            sr = 24000
            t = np.arange(sr * 16) / sr
            silenced = 0.18 * np.sin(2 * np.pi * 220 * t)
            for turn, pre in ((4.0, 0.24), (12.0, 0.28)):
                silenced[int((turn - pre) * sr):int((turn - 0.01) * sr)] = 0.0
            sf.write(str(work / "vo.wav"), silenced, sr)
            sf.write(str(work / "mix.wav"), silenced, sr)
            s = self._make_script()
            spans = [
                (0.0, 2.0), (2.0, 4.0), (4.0, 6.0), (6.0, 8.0), (8.0, 10.0),
                (10.0, 12.0), (12.0, 14.0), (14.0, 15.0), (15.0, 16.0),
            ]
            # Only hook sub_drop at 0.02s, missing both twist@4.0s and climax@12.0s impact SFX
            audit = hook_audit.audit_render(
                work=work,
                script=s,
                xs=s,
                spans=spans,
                words=[],
                mix_wav=work / "mix.wav",
                vo_wav=work / "vo.wav",
                bed_stem=None,
                cues=[Cue("sfx_sub_drop", 0.02, -8.0, "hook")],
                flashes=[0.0, 4.0, 12.0],
                badges=[],
                flash_safety={"passed": True, "max_flashes_in_1s": 1},
                twist=2,
                climax=6,
            )
            self.assertFalse(audit["passed"])
            self.assertTrue(any(p.startswith("HOOK_AV_SYNC_MISSING:") for p in audit["problems"]), audit["problems"])

    def test_write_xray_html_escapes_script_breakout_and_dom_xss(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            audit = {
                "schema": "studio.hook_audit.v1",
                "passed": True,
                "problems": [],
                "topic_key": "xss-check",
                "title": "Temp < 100 K",
                "duration_mode": "deep_70s",
                "blueprint_id": "<img src=x onerror=alert(1)>",
                "lens": "hidden_mechanism",
                "levers": ["open_task"],
                "duration_sec": 70.0,
                "checks": {"mechanism_speech_snr_db": 22.0, "wave_silences": {}, "given_new_chain": {}},
                "facts": [
                    {
                        "id": "f<1>",
                        "quote": "Gas at < 100 K </script><img src=x onerror=alert(2)>",
                        "source_url": "javascript:alert(3)",
                    }
                ],
                "writer_tournament": {
                    "critic": {"winner_score": "<script>alert(4)</script>"},
                    "drafts": [{"blueprint_id": "<svg onload=alert(5)>", "lens": "<b>bad</b>"}],
                },
                "events": [
                    {
                        "beat": 1,
                        "role": "hook",
                        "wave": "WAVE 0 <x>",
                        "t_start": 0.0,
                        "t_end": 4.0,
                        "text": "Temp < 100 K <img src=x onerror=alert(6)>",
                        "title_bg": "Кука <b onmouseover=alert(7)>",
                        "what_bg": "What",
                        "why_bg": "Why",
                        "proofs": [],
                        "passed": True,
                    }
                ],
            }
            out = hook_audit.write_xray_html(audit, video_name="v.mp4", out_path=work / "hook_xray.html")
            raw = out.read_text(encoding="utf-8")
            self.assertNotIn("</script><img", raw)
            self.assertIn("\\u003c", raw)
            self.assertIn("const esc =", raw)
            self.assertIn('<div class="ev-quote">${esc(ev.text)}</div>', raw)
            self.assertIn('"${esc(f.quote)}"', raw)


if __name__ == "__main__":
    unittest.main()
