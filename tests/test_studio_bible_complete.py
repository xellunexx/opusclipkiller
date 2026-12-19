"""Tests verifying 100% Bible enforcement across all 6 closed gaps."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import assemble, charts, craft, media, mixer, pronounce, publish, qc, voice  # noqa: E402
from studio.config import Channel, load_channels  # noqa: E402


class OledAndBt709Tests(unittest.TestCase):
    def test_scene_shadow_floor_and_bt709_flags_present(self):
        root = Path(__file__).resolve().parents[1]
        scene_js = (root / "studio" / "hf" / "film" / "scene.js").read_text(encoding="utf-8")
        index_html = (root / "studio" / "hf" / "film" / "index.html").read_text(encoding="utf-8")
        self.assertIn("0x121216", scene_js)
        self.assertIn("0.068, 0.072, 0.086", scene_js)
        self.assertIn("#121216", index_html)
        assemble_src = (root / "studio" / "assemble.py").read_text(encoding="utf-8")
        for flag in ("-color_range", "bt709", "-color_primaries", "-color_trc"):
            self.assertIn(flag, assemble_src)


class BreathingAndAnchorTests(unittest.TestCase):
    def test_post_anchor_gap_and_voice_gaps_allow_window(self):
        gaps = voice.beat_gaps(5, twist=2, anchor_after=2)
        self.assertEqual(gaps[2], voice.TWIST_GAP_SEC)
        self.assertEqual(gaps[3], voice.POST_ANCHOR_GAP_SEC)

        sr = 24000
        a = np.ones(int(0.5 * sr)) * 0.2
        pause = np.zeros(int(0.35 * sr))
        b = np.ones(int(0.5 * sr)) * 0.2
        wav = np.concatenate([a, pause, b])
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "gap.wav"
            sf.write(str(p), wav, sr, subtype="PCM_16")
            raw_gaps, _ = craft.voice_gaps(p)
            self.assertEqual(len(raw_gaps), 1)
            allowed_gaps, _ = craft.voice_gaps(p, allow_windows=[(0.45, 0.90)])
            self.assertEqual(allowed_gaps, [])


class SignalingAndSrtTests(unittest.TestCase):
    def test_mayer_signaling_and_srt_export(self):
        words = [
            {"word": "Compare", "show": "COMPARE", "start": 0.0, "end": 0.3},
            {"word": "the", "show": "THE", "start": 0.3, "end": 0.4},
            {"word": "star", "show": "STAR", "start": 0.4, "end": 0.7},
            {"word": "across", "show": "ACROSS", "start": 0.7, "end": 0.9},
            {"word": "2.4", "show": "2.4", "start": 0.9, "end": 1.2, "g": 1},
            {"word": "million", "show": "MILLION", "start": 1.2, "end": 1.5, "g": 1},
            {"word": "kilometers.", "show": "KILOMETERS.", "start": 1.5, "end": 2.0, "g": 1},
        ]
        sig = assemble.signaling_words(words)
        self.assertLess(len(sig), len(words))
        sig_tokens = [w["word"] for w in sig]
        self.assertIn("2.4", sig_tokens)
        self.assertIn("million", sig_tokens)
        self.assertIn("kilometers.", sig_tokens)
        self.assertNotIn("the", sig_tokens)

        with tempfile.TemporaryDirectory() as td:
            srt = assemble.write_srt(words, Path(td) / "captions.srt")
            body = srt.read_text(encoding="utf-8")
            self.assertIn("00:00:00,000 -->", body)
            self.assertIn("Compare the star across", body)
            self.assertIn("2.4 million kilometers.", body)


class FlashSafetyTests(unittest.TestCase):
    def test_flash_safety_flags_over_3hz_strobe(self):
        with tempfile.TemporaryDirectory() as td:
            vid = Path(td) / "strobe.mp4"
            # Alternating pure black/white at 10Hz = 5+ opposing transitions per second (>3 Hz limit)
            cmd = [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "color=c=black:s=160x284:r=10:d=1.2",
                "-vf", "geq=lum='if(mod(N,2),240,16)':cb=128:cr=128",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(vid),
            ]
            subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
            res = qc.flash_safety_audit(vid)
            self.assertFalse(res["passed"])
            self.assertGreater(res["max_flashes_in_1s"], 3)


class BibleEnforcementAndVoicePoolTests(unittest.TestCase):
    def test_bible_problems_exempts_verbatim_quotes_and_checks_tells(self):
        fake = SimpleNamespace(
            title="How Black Holes Warp Time",
            hook_text="THE TRAP IN LIGHT",
            beats=[
                SimpleNamespace(role="hook", text="Black holes wait because gravity wins."),
                SimpleNamespace(role="setup", text="No escape. No mercy. Just light."),
                SimpleNamespace(role="payoff", text="{q:g|It is a spiral galaxy with a disk of stars spanning more than 100,000 light-years}."),
            ],
        )
        probs = craft.bible_problems(craft.script_score(fake), raw_beats=[b.text for b in fake.beats])
        self.assertTrue(any("BIBLE_BEAT1_SELF_RESOLVES" in p for p in probs))
        self.assertTrue(any("BIBLE_AI_TELLS" in p for p in probs))
        self.assertFalse(any("BIBLE_CLAUSE_TOO_LONG" in p for p in probs))

    def test_voice_pool_rotation_and_related_video_snippet(self):
        pool = ["Brian", "Liam"]
        picked = {voice.select_voice("Brian", pool, f"topic-{k}") for k in range(20)}
        self.assertEqual(picked, {"Brian", "Liam"})
        self.assertEqual(voice.select_voice("Brian", [], "x"), "Brian")

        ch = Channel.model_validate({**load_channels()["mode_b"].model_dump(), "related_video_id": "dQw4w9WgXcQ"})
        snip = publish.build_snippet(
            {"surfaces": {"title": "How Black Holes Twist Time", "description": "NASA data.", "tag[0]": "space"},
             "cli_lines": {}},
            {"created_at": "2026-12-15T12:00:00Z", "beats": [], "audio_inputs": []},
            ch,
        )
        self.assertNotIn("youtu.be", snip["description"])  # no links in a Short (operator, 2026-12-19)


class VerbatimCaptionsAndGapGateTests(unittest.TestCase):
    def test_mode_b_uses_verbatim_captions_and_publish_blocks_signaling(self):
        ch = load_channels()["mode_b"]
        self.assertEqual(ch.caption_mode, "verbatim")
        base_receipt = {
            "evidence": {"version": 3, "ok": True, "expanded_sha256": "abc", "drawn": {"ok": True}},
            "caption_source": "script_text_aligned_to_asr",
            "caption_mode": "verbatim",
        }
        self.assertTrue(publish.evidence_ok(base_receipt))
        self.assertFalse(publish.evidence_ok({**base_receipt, "caption_mode": "signaling"}))

    def test_caption_gaps_detects_missing_subtitle_dead_zone(self):
        with tempfile.TemporaryDirectory() as td:
            ass = Path(td) / "sparse.ass"
            ass.write_text(
                assemble.ASS_HEADER
                + "Dialogue: 0,0:00:00.20,0:00:01.00,Default,,0,0,0,,BLACK HOLES\n"
                + "Dialogue: 0,0:00:07.50,0:00:08.50,Default,,0,0,0,,KILOMETERS\n",
                encoding="utf-8",
            )
            gaps = qc.caption_gaps(ass, total_dur=9.0, max_gap_sec=3.0)
            self.assertEqual(len(gaps), 1)
            self.assertAlmostEqual(gaps[0]["gap"], 6.5, places=1)


class Batch3HardeningTests(unittest.TestCase):
    def test_flat_frame_same_look_and_contrast_distinction(self):
        zeros = np.zeros((32, 32, 3), dtype=float)
        white = np.full((32, 32, 3), 255.0, dtype=float)
        self.assertTrue(media.same_look(zeros, zeros))
        self.assertFalse(media.same_look(zeros, white))

    def test_restore_words_sequence_matcher_preserves_neighbor_timings(self):
        pl = pronounce.say_plan("Compare Sgr A* at 100 km/s in space.")
        # Simulate split hyphen/token count mismatch so fallback runs
        aligned = [
            {"word": "Compare", "start": 0.0, "end": 0.4},
            {"word": "Sagittarius", "start": 0.4, "end": 0.8},
            {"word": "A", "start": 0.8, "end": 1.0},
            {"word": "star", "start": 1.0, "end": 1.2},
            {"word": "at", "start": 1.2, "end": 1.3},
            {"word": "one", "start": 1.3, "end": 1.5},
            {"word": "hundred", "start": 1.5, "end": 1.8},
            {"word": "kilometers", "start": 1.8, "end": 2.2},
            {"word": "per", "start": 2.2, "end": 2.4},
            {"word": "second", "start": 2.4, "end": 2.7},
            {"word": "in", "start": 3.5, "end": 3.7},
            {"word": "space", "start": 4.0, "end": 4.6},
            {"word": "extra", "start": 4.6, "end": 4.8},
        ]
        restored = pronounce.restore_words(aligned, pl)
        self.assertEqual([w["word"] for w in restored], "Compare Sgr A* at 100 km/s in space.".split())
        self.assertAlmostEqual(restored[-2]["start"], 3.5, places=2)
        self.assertAlmostEqual(restored[-1]["end"], 4.6, places=2)

    def test_burned_words_preserves_consecutive_duplicate_one_word_cues(self):
        with tempfile.TemporaryDirectory() as td:
            ass = Path(td) / "dup.ass"
            ass.write_text(
                assemble.ASS_HEADER
                + "Dialogue: 0,0:00:00.20,0:00:00.60,Default,,0,0,0,,{\\1c&H00FFFF&}NO\n"
                + "Dialogue: 0,0:00:00.65,0:00:01.05,Default,,0,0,0,,{\\1c&H00FFFF&}NO\n",
                encoding="utf-8",
            )
            self.assertEqual(qc.burned_words(ass), ["NO", "NO"])

    def test_floor_problems_enforces_per_half_minimum_floors(self):
        low_script = {"score": 70.0, "script": {"score": 30.0}, "media": {"score": 40.0}, "fixes": []}
        low_media = {"score": 70.0, "script": {"score": 48.0}, "media": {"score": 22.0}, "fixes": []}
        ok_both = {"score": 70.0, "script": {"score": 40.0}, "media": {"score": 30.0}, "fixes": []}
        self.assertTrue(any("CRAFT_SCRIPT_LOW" in p for p in craft.floor_problems(low_script, 65)))
        self.assertTrue(any("CRAFT_MEDIA_LOW" in p for p in craft.floor_problems(low_media, 65)))
        self.assertEqual(craft.floor_problems(ok_both, 65), [])

    def test_ladder_scale_bar_clears_caption_band_and_sweep_respects_publish_at(self):
        from unittest import mock
        from studio import ledger as ledger_mod
        from test_studio_ladder import drawn_sprites, plan

        scene, (tl, _), _ = plan()
        from studio.ladder import Painter
        painter = Painter(scene, tl, drawn_sprites(scene), hud_from=2.6)
        st = painter.state(tl.end - 1.0)
        cap_y0, _ = charts.caption_band(charts.H)
        bars = [op for op in st["hud"] if op.get("op") == "line"]
        self.assertTrue(bars)
        self.assertTrue(all(max(op["xy"][1], op["xy"][3]) < cap_y0 for op in bars), (bars, cap_y0))

        with tempfile.TemporaryDirectory() as td:
            db = ledger_mod.Ledger(Path(td) / "studio.db")
            receipt = {"evidence": {"version": 3, "ok": True, "expanded_sha256": "x", "drawn": {"ok": True}},
                       "caption_source": "script_text_aligned_to_asr", "caption_mode": "verbatim"}
            db.record_render({
                "render_id": "r1", "channel": "mode_b", "topic_key": "t1", "script_sha256": "s1",
                "video_path": str(Path(td) / "v.mp4"), "video_sha256": "v1",
                "receipt_json": receipt, "qc_json": {"passed": True},
                "status": "QC_PASSED", "created_at": "2026-01-01T00:00:00+00:00",
            })
            with db.connect(immediate=True) as con:
                con.execute(
                    "INSERT INTO uploads (upload_id, render_id, channel, status, video_id, claim_owner, claimed_at, uploaded_at, published_at) "
                    "VALUES (?, ?, ?, 'PRIVATE_SOAKING', ?, 'test', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00', '2099-01-01T00:00:00+00:00')",
                    ("u1", "r1", "mode_b", "vid_future"),
                )
            fake_api = mock.MagicMock()
            fake_api.verify.return_value = {}
            fake_api.videos_status.return_value = {
                "vid_future": {
                    "status": {"uploadStatus": "processed", "privacyStatus": "private",
                               "publishAt": "2099-01-01T00:00:00Z"},
                    "snippet": {"channelId": "UCx"},
                }
            }
            ch = load_channels()["mode_b"].model_copy(update={"soak_hours": 1, "soak_mode": "scheduled_publish_at"})
            with mock.patch("studio.publish.ChannelAPI", return_value=fake_api), \
                 mock.patch("studio.publish.hazards", return_value=[]):
                out = publish.sweep_channel("mode_b", ch, db, dry_run=False)
            fake_api.set_privacy.assert_not_called()
            self.assertEqual(out["report"][0]["action"], "scheduled_wait")

            fake_api.videos_status.return_value = {
                "vid_future": {
                    "status": {"uploadStatus": "processed", "privacyStatus": "private",
                               "publishAt": "not-a-valid-iso-date"},
                    "snippet": {"channelId": "UCx"},
                }
            }
            with mock.patch("studio.publish.ChannelAPI", return_value=fake_api), \
                 mock.patch("studio.publish.hazards", return_value=[]):
                bad_out = publish.sweep_channel("mode_b", ch, db, dry_run=False)
            fake_api.set_privacy.assert_not_called()
            self.assertEqual(bad_out["report"][0]["action"], "hold_bad_publish_at")

    def test_qc_accepts_loudness_dict_without_rerunning_ebur128(self):
        from unittest import mock

        loud = {"after": -14.1, "true_peak": -2.0}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vid = root / "final.mp4"
            noaud = root / "video_noaudio.mp4"
            vid.write_bytes(b"mp4")
            noaud.write_bytes(b"mp4")
            probe_doc = {
                "format": {"duration": "30.0"},
                "streams": [
                    {"codec_type": "video", "width": 1080, "height": 1920, "r_frame_rate": "30/1"},
                    {"codec_type": "audio"},
                ],
            }
            with mock.patch("studio.qc.media.loudness_and_peak", side_effect=AssertionError("unexpected ebur128")), \
                 mock.patch("studio.qc.media.probe", return_value=probe_doc), \
                 mock.patch("studio.qc.media.black_stretches", return_value=[]), \
                 mock.patch("studio.qc.media.audio_pts_gaps", return_value=[]), \
                 mock.patch("studio.qc.media.duration", return_value=2.0), \
                 mock.patch("studio.qc.media.frame_count", return_value=60), \
                 mock.patch("studio.qc.media.sharp_coverage", return_value=1.0), \
                 mock.patch("studio.ladder.hold_seconds", return_value={"longest_hold": 1.0, "from": 0.0}), \
                 mock.patch("studio.qc.loop_seam_check", return_value={"ok": True}), \
                 mock.patch("studio.qc.hero_frame_score", return_value={"luma": 120.0}):
                c_res = qc.check(vid, expected_audio_inputs=1, loudness=loud)
                l_res = qc.ladder_checks(root, vid, 60, max_hold=9.0, loudness=loud)
                m_res = qc.mode_b_checks(
                    root,
                    [{"segment": "s1.mp4", "span": [0.0, 2.0], "src_w": 1080, "src_h": 1920, "media_type": "video"}],
                    vid, max_shot=5.0, loudness=loud,
                )
            self.assertEqual((c_res["lufs"], c_res["true_peak"]), (-14.1, -2.0))
            self.assertEqual((l_res["lufs"], l_res["true_peak"]), (-14.1, -2.0))
            self.assertEqual((m_res["lufs"], m_res["true_peak"]), (-14.1, -2.0))

    def test_hf_export_renders_galaxy_lazily_and_right_rail_is_hard_clip(self):
        from studio import hf
        from studio.ladder import Painter
        from test_studio_ladder import drawn_sprites, plan

        scene, (tl, _), _ = plan()
        tl.frames = 10
        sprites = drawn_sprites(scene)
        galaxy_id = next((s.id for s in scene.steps if s.kind == "galaxy"), None)
        if galaxy_id is not None:
            sprites[galaxy_id]["image"] = None
        painter = Painter(scene, tl, sprites, hud_from=2.6)
        if not hf.problems():
            with tempfile.TemporaryDirectory() as td:
                proj = Path(td) / "hf_proj"
                hf.export(painter, [], proj)
                if galaxy_id is not None:
                    self.assertTrue((proj / "assets" / "galaxy.png").is_file())

        fake_painter = SimpleNamespace(
            tl=SimpleNamespace(end=3.0, moves=[], hits=[]),
            state=lambda _t: {
                "over": [],
                "hud": [{
                    "op": "text", "s": "999,999 KILOMETERS", "font": "big", "size": 48,
                    "xy": (860, 400), "rgb": (255, 255, 255), "a": 255,
                }],
            },
        )
        audit = qc.hud_layout_audit(fake_painter)
        self.assertGreaterEqual(audit["hard_clip_count"], 1)
        self.assertGreaterEqual(audit["right_rail_count"], 1)


class Top50ViralUpgradesTests(unittest.TestCase):
    def test_duration_51s_and_staccato_beat1_and_thematic_payoff_and_twin_hook(self):
        from studio import script as script_mod

        self.assertEqual(script_mod.length_problems(51.0), [])
        self.assertEqual(script_mod.measured_length_problems(51.0), [])

        long_beats = [
            SimpleNamespace(role="hook", text="Wait. Watch Jupiter. It spins fast."),
            SimpleNamespace(role="setup", text="Your whole planet fits inside one storm, yet its winds roar across decades."),
            SimpleNamespace(role="twist", text="But deep below the clouds, crushed hydrogen turns metallic and conducts like wire."),
            SimpleNamespace(role="mechanism", text="Because that spinning metal ocean carries currents, it builds a magnetic cage twenty thousand times stronger than ours."),
            SimpleNamespace(role="payoff", text="So even spacecraft radiation shields fry around your body there within hours."),
            SimpleNamespace(role="loop", text="Deep below Jupiter hides your planet."),
        ]
        fake = SimpleNamespace(
            title="Inside Jupiter's Giant Storm",
            hook_text="TWENTY THOUSAND TIMES EARTH",
            beats=long_beats,
        )
        tells = craft.detect_ai_tells([b.text for b in long_beats])
        self.assertEqual(tells["staccato_beats"], [])  # Beat 1 staccato exempt
        body_tells = craft.detect_ai_tells(["First.", "One.", "Two. Three. Four."])
        self.assertEqual(body_tells["staccato_beats"], [3])  # Body beats still flagged

        ha = craft.hook_audit(fake)
        self.assertFalse(ha["hook_agreement"]["hook_text_is_twin"])
        twin_ha = craft.hook_audit(SimpleNamespace(title=fake.title, hook_text="WAIT WATCH JUPITER", beats=long_beats))
        self.assertTrue(twin_ha["hook_agreement"]["hook_text_is_twin"])

        sc = craft.script_score(fake)
        end_line = next(x for x in sc["lines"] if x["check"] == "ending loops")
        self.assertEqual(end_line["points"], 9)

        med = craft.media_score({
            "dead_air": [], "tail_silence": 1.2,
            "shots": [(0.0, 2.0), (2.0, 4.0)], "punches": [1.0],
            "frame0": {"luma": 85.0, "contrast": 50.0, "saturation": 0.3},
            "lufs": -14.0, "true_peak_db": -2.0,
            "bed": {"present": True, "duck_db": 6.0},
            "cues": [{"id": "a", "t": 0.02}, {"id": "b", "t": 1.0}, {"id": "c", "t": 2.0}],
            "twist_at": 2.0,
            "captions": {"kinetic": True, "badges": 1, "numbers": 1, "max_line_words": 3},
            "motion": {"moving_shots": 2, "shots": 2, "flashes": 1},
        })
        dead_air_line = next(x for x in med["lines"] if x["check"] == "no dead air")
        self.assertEqual(dead_air_line["points"], 10)


if __name__ == "__main__":
    unittest.main()
