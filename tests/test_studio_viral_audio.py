"""Viral craft v2 (2026-12-13), sound: the synthesized CC0 pack, the dead-air trimmer, the cue sheet and the mix.

The 2026-12-13 Sun render was one mono voice with 9 pauses over 0.25 s and nothing under it. These tests hold the
parts that replace that: every pack sound is made by this repo's own arithmetic and registered by hash, pauses are cut
without a click, effects land on the beat they mark, and nothing unregistered is ever mixed.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf
import yaml

from studio import audio, config, media, mixer, sfxsynth, voice

RATE = 24000


def _burst(sec: float, freq: float = 220.0, rate: int = RATE) -> np.ndarray:
    t = np.arange(int(sec * rate)) / rate
    return 0.4 * np.sin(2 * np.pi * freq * t) * np.hanning(len(t)) ** 0.3


def _gaps(x: np.ndarray, rate: int = RATE) -> list[float]:
    return [round((b - a) / rate, 3) for a, b in voice.silent_runs(x, rate) if a > 0 and b < len(x)]


# ---- 1. the pack: synthesized here, deterministic, registered by hash ---------------------------------------------
class Pack(unittest.TestCase):
    def test_pack_holds_the_three_beds_the_six_effects_and_the_ladder_set(self):
        kinds = {k: v["kind"] for k, v in sfxsynth.PACK.items()}
        self.assertEqual(sorted(k for k, v in kinds.items() if v == "music"),
                         ["cosmic_deep_horizon", "cosmic_dissonant_horizon", "cosmic_tension_pulse",
                          "cosmic_wonder_drift", "economic_pulse_bed", "mystery_reveal_bed"])
        effects = sorted(k for k, v in kinds.items() if v == "sfx")
        self.assertEqual([k for k in effects if not k.startswith(("sfx_ladder_", "sfx_pulse_train_"))],
                         ["sfx_glitch_snap", "sfx_heartbeat_thump", "sfx_ras_transient",
                          "sfx_riser_dissonant", "sfx_riser_tension", "sfx_sub_drop",
                          "sfx_text_pop", "sfx_whoosh_fast"])
        self.assertEqual([k for k in effects if k.startswith("sfx_pulse_train_")],   # a listen pause: real spin rates
                         [sfxsynth.pulse_train_id(r) for r in sfxsynth.PULSE_RATES])
        steps = range(1, sfxsynth.LADDER_STEPS + 1)      # the zoom-out ladder: a build-up and a note per jump
        self.assertEqual([k for k in effects if k.startswith("sfx_ladder_")],
                         sorted(["sfx_ladder_count", *(sfxsynth.ladder_riser_id(k) for k in steps),
                                 *(sfxsynth.ladder_note_id(k) for k in steps)]))

    def test_every_effect_is_finite_stereo_and_starts_and_ends_near_silence(self):
        for tid, meta in sfxsynth.PACK.items():
            if meta["kind"] != "sfx":
                continue
            x = sfxsynth.render(tid)
            self.assertEqual(x.shape[1], 2, tid)
            self.assertLessEqual(float(np.abs(x).max()), 1.0, tid)
            self.assertGreater(float(np.abs(x).max()), 0.3, tid)
            self.assertLess(float(np.abs(x[-1]).max()), 0.01, f"{tid} ends off zero: it would click")

    def test_same_code_same_samples(self):
        a, b = sfxsynth.render("sfx_whoosh_fast"), sfxsynth.render("sfx_whoosh_fast")
        self.assertTrue(np.array_equal(a, b))

    def test_riser_grows_and_sub_drop_falls(self):
        riser = sfxsynth.render("sfx_riser_tension").mean(axis=1)
        q = len(riser) // 4
        self.assertGreater(float(np.abs(riser[-q:]).mean()), 4 * float(np.abs(riser[:q]).mean()))
        drop = sfxsynth.render("sfx_sub_drop").mean(axis=1)
        self.assertGreater(float(np.abs(drop[:q]).mean()), 3 * float(np.abs(drop[-q:]).mean()))

    def test_beds_leave_at_one_loudness(self):
        for fn in (sfxsynth.cosmic_tension_pulse, sfxsynth.cosmic_wonder_drift, sfxsynth.cosmic_deep_horizon):
            x = fn(sec=6.0)
            self.assertEqual(x.shape[1], 2, fn.__name__)
            self.assertTrue(np.isfinite(x).all(), fn.__name__)
            self.assertLess(float(np.abs(x[0]).max()), 0.01, fn.__name__)
            self.assertLess(float(np.abs(x[-1]).max()), 0.01, fn.__name__)
            rms_db = 10 * np.log10(float(np.mean(np.square(x))))
            self.assertAlmostEqual(rms_db, sfxsynth.BED_RMS_DB, delta=0.6, msg=fn.__name__)

    def test_library_registers_every_pack_file_with_its_real_hash(self):
        """The shipped library file against the shipped WAVs: a rebuilt or edited file fails here before a render."""
        for tid, meta in sfxsynth.PACK.items():
            tr = audio.get_track(tid)
            self.assertEqual(tr.license, "CC0", tid)
            self.assertEqual(tr.kind, meta["kind"], tid)
            self.assertEqual(media.sha256_file(tr.path), tr.sha256, tid)

    def test_a_mood_never_selects_an_effect_as_the_bed(self):
        self.assertIsNone(audio.select_track("sfx"))
        self.assertEqual(audio.select_track("cosmic").id, "cosmic_tension_pulse")

    def test_cosmic_beds_rotate_deterministically_by_seed(self):
        picked = {audio.select_track("cosmic", seed=f"topic_{k}").id for k in range(40)}
        self.assertEqual(
            picked,
            {"cosmic_tension_pulse", "cosmic_wonder_drift", "cosmic_deep_horizon", "cosmic_dissonant_horizon"},
        )
        self.assertEqual(audio.select_track("cosmic", seed="jupiter_rings").id,
                         audio.select_track("cosmic", seed="jupiter_rings").id)

    def test_unregistered_id_fails_closed(self):
        with self.assertRaises(audio.RightsError):
            audio.get_track("not_in_the_library")

    def test_build_and_register_keep_other_tracks_and_verify(self):
        with tempfile.TemporaryDirectory() as d:
            out, lib = Path(d) / "audio", Path(d) / "music_library.yaml"
            lib.write_text(yaml.safe_dump({"schema_version": "studio.music.v1", "allowed_licenses": ["CC0"],
                                           "tracks": [{"id": "kept", "mood": "x", "path": "kept.wav",
                                                       "sha256": "0" * 64, "license": "CC0"}]}), encoding="utf-8")
            entries = sfxsynth.build_pack(out, ["sfx_text_pop"])
            sfxsynth.register(entries, lib)
            tracks = {t["id"]: t for t in yaml.safe_load(lib.read_text(encoding="utf-8"))["tracks"]}
            self.assertIn("kept", tracks)
            self.assertEqual(tracks["sfx_text_pop"]["sha256"], media.sha256_file(out / "sfx_text_pop.wav"))
            self.assertEqual(tracks["sfx_text_pop"]["license"], "CC0")

    def test_one_changed_byte_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            out, lib = Path(d) / "audio", Path(d) / "music_library.yaml"
            sfxsynth.register(sfxsynth.build_pack(out, ["sfx_text_pop"]), lib)
            entry = yaml.safe_load(lib.read_text(encoding="utf-8"))["tracks"][0]
            entry["path"] = str(out / "sfx_text_pop.wav")
            lib.write_text(yaml.safe_dump({"schema_version": "studio.music.v1", "allowed_licenses": ["CC0"],
                                           "tracks": [entry]}), encoding="utf-8")
            self.assertEqual(audio.get_track("sfx_text_pop", policy_path=lib).id, "sfx_text_pop")
            raw = bytearray((out / "sfx_text_pop.wav").read_bytes())
            raw[-1] ^= 1
            (out / "sfx_text_pop.wav").write_bytes(bytes(raw))
            with self.assertRaises(audio.RightsError):
                audio.get_track("sfx_text_pop", policy_path=lib)


# ---- 2. dead air: long pauses inside a beat are cut, short ones and the words are not ------------------------------
class DeadAir(unittest.TestCase):
    def setUp(self):
        self.x = np.concatenate([_burst(0.5), np.zeros(int(0.45 * RATE)), _burst(0.4), np.zeros(int(0.12 * RATE)),
                                 _burst(0.3), np.zeros(int(0.9 * RATE)), _burst(0.5)])

    def test_long_pauses_shrink_to_the_kept_length(self):
        y, cuts = voice.tighten_dead_air(self.x, RATE)
        self.assertEqual(len(cuts), 2)
        self.assertTrue(all(g <= 0.13 for g in _gaps(y)), _gaps(y))
        self.assertAlmostEqual(len(self.x) / RATE - len(y) / RATE, sum(c["was"] - c["now"] for c in cuts), delta=0.02)

    def test_a_short_pause_is_left_alone(self):
        y, _ = voice.tighten_dead_air(self.x, RATE)
        self.assertIn(0.12, [round(g, 2) for g in _gaps(y)])

    def test_no_click_at_a_splice(self):
        y, _ = voice.tighten_dead_air(self.x, RATE)
        self.assertLessEqual(float(np.abs(np.diff(y)).max()), float(np.abs(np.diff(self.x)).max()) + 1e-9)

    def test_speech_is_not_shortened(self):
        y, _ = voice.tighten_dead_air(self.x, RATE)
        loud = lambda z: int((np.abs(z) > voice.SPEECH_THRESHOLD).sum())
        self.assertAlmostEqual(loud(y), loud(self.x), delta=0.005 * RATE)

    def test_nothing_to_cut_returns_the_same_samples(self):
        x = _burst(1.0)
        y, cuts = voice.tighten_dead_air(x, RATE)
        self.assertEqual(cuts, [])
        self.assertTrue(np.array_equal(x, y))

    def test_trim_edges_drops_the_silence_around_a_beat(self):
        z = np.concatenate([np.zeros(3000), _burst(0.5), np.zeros(9000)])
        self.assertLess(len(voice.trim_edges(z, RATE)) / RATE, 0.5 + voice.PRE_ROLL_SEC + voice.TAIL_PAD_SEC + 0.01)

    def test_join_puts_the_long_breath_before_the_twist_only(self):
        part = voice.trim_edges(_burst(0.5), RATE)
        joined, bounds = voice.join_beats([part] * 4, RATE, voice.beat_gaps(4, 2))
        gaps = [round(bounds[i + 1][0] - bounds[i][1], 3) for i in range(3)]
        self.assertEqual(gaps, [voice.BEAT_GAP_SEC, voice.TWIST_GAP_SEC, voice.BEAT_GAP_SEC])
        self.assertEqual(bounds[0][0], 0.0)
        self.assertAlmostEqual(bounds[-1][1], len(joined) / RATE, places=3)

    def test_tempo_hook_faster_twist_slower_never_over_the_cap(self):
        sp = voice.beat_speeds(6, 1.15, 2)
        self.assertGreater(sp[0], 1.15)
        self.assertLess(sp[2], 1.15)
        self.assertGreater(sp[-1], 1.15)
        self.assertEqual(sp[1], 1.15)
        self.assertTrue(all(s <= voice.MAX_SPEED for s in voice.beat_speeds(6, 1.3, 2)))


class VoiceBeats(unittest.TestCase):
    def test_one_tts_run_speaks_every_beat_and_the_join_has_no_dead_air(self):
        beats = ["The Sun twists. Until it snaps.", "You would think it spins together.", "But it does not."]

        def fake_tts(cmd, **_):
            out = Path(cmd[cmd.index("-o") + 1])
            plan = json.loads(Path(cmd[cmd.index("--plan") + 1]).read_text(encoding="utf-8"))
            self.assertEqual([it["text"] for it in plan["items"]], beats)
            for k in range(len(plan["items"])):  # each beat: leading silence, speech with a 0.5 s pause, a tail
                x = np.concatenate([np.zeros(4000), _burst(0.6), np.zeros(int(0.5 * RATE)), _burst(0.5),
                                    np.zeros(8000)])
                sf.write(str(out.with_name(f"{out.stem}_{k:02d}.wav")), x, RATE)

        with tempfile.TemporaryDirectory() as d, mock.patch.object(voice, "run", side_effect=fake_tts) as run:
            wav, info = voice.make_voice_beats(beats, Path(d), voice="am_fenrir", speed=1.15, twist=2)
            self.assertEqual(run.call_count, 1)
            data, rate = sf.read(str(wav))
            self.assertEqual(len(info["beats"]), 3)
            self.assertEqual(len(info["cuts"]), 3)
            max_join_gap = voice.TWIST_GAP_SEC + voice.PRE_ROLL_SEC + voice.TAIL_PAD_SEC + 0.01
            self.assertTrue(all(g <= max_join_gap for g in _gaps(data, rate)), _gaps(data, rate))
            self.assertAlmostEqual(info["beats"][-1][1], len(data) / rate, places=2)
            self.assertFalse(list(Path(d).glob("vo_0*.wav")), "per-beat files are removed after the join")

    def test_an_unexpanded_placeholder_is_never_spoken(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(voice, "run") as run:
            with self.assertRaises(Exception):
                voice.make_voice_beats(["It takes {q:day|25 Earth days}."], Path(d), voice="am_fenrir", speed=1.1)
            run.assert_not_called()


# ---- 3. the cue sheet -----------------------------------------------------------------------------------------------
SPANS = [(0.0, 3.2), (3.2, 7.0), (7.0, 16.0), (16.0, 22.0), (22.0, 31.0), (31.0, 36.8)]


class Cues(unittest.TestCase):
    def setUp(self):
        self.cues = mixer.plan_cues(SPANS, twist=2, pops=[12.9, 13.6, 28.4])
        self.by = lambda cid: [c for c in self.cues if c.id == cid]

    def test_sub_drop_on_frame_0(self):
        self.assertEqual(self.cues[0].id, "sfx_sub_drop")
        self.assertAlmostEqual(self.cues[0].t, 0.02)

    def test_riser_ends_exactly_on_the_twist_and_the_twist_gets_the_hit(self):
        riser = self.by("sfx_riser_tension")
        self.assertEqual(len(riser), 1)
        self.assertAlmostEqual(riser[0].t + mixer.RISER_SEC, 7.0 - mixer.TWIST_DROPOUT_PRE_SEC, places=3)
        self.assertIn(7.0, [c.t for c in self.by("sfx_sub_drop")])
        self.assertEqual([c.t for c in self.by("sfx_glitch_snap")], [7.0])

    def test_whoosh_peaks_on_every_other_beat_change(self):
        got = sorted(round(c.t + mixer.WHOOSH_LEAD_SEC, 3) for c in self.by("sfx_whoosh_fast"))
        self.assertEqual(got, [3.2, 16.0, 22.0, 31.0])

    def test_numbers_tick(self):
        self.assertEqual([c.t for c in self.by("sfx_text_pop")], [12.9, 13.6, 28.4])

    def test_a_tick_never_lands_on_another_cue(self):
        cues = mixer.plan_cues(SPANS, twist=2, pops=[7.05, 16.0 - mixer.WHOOSH_LEAD_SEC])
        self.assertEqual([c for c in cues if c.id == "sfx_text_pop"], [])

    def test_no_twist_no_riser(self):
        cues = mixer.plan_cues(SPANS, twist=None, pops=[])
        self.assertEqual({c.id for c in cues}, {"sfx_sub_drop", "sfx_whoosh_fast"})
        self.assertEqual(len(cues), 6)

    def test_every_cue_is_a_registered_effect(self):
        for c in self.cues:
            self.assertEqual(audio.get_track(c.id).kind, "sfx")


# ---- 4. the mix ----------------------------------------------------------------------------------------------------
class Mix(unittest.TestCase):
    def test_nothing_is_mixed_when_a_cue_is_not_in_the_library(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(media, "run") as run:
            with self.assertRaises(audio.RightsError):
                mixer.master_mix(Path(d) / "vo.wav", Path(d) / "mix.wav", bed=None,
                                 cues=[mixer.Cue("pirated_boom", 0.0, -6.0, "hook")])
            run.assert_not_called()

    def test_a_bed_cannot_be_used_as_an_effect(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(media, "run") as run:
            with self.assertRaises(audio.RightsError):
                mixer.master_mix(Path(d) / "vo.wav", Path(d) / "mix.wav", bed=None,
                                 cues=[mixer.Cue("cosmic_tension_pulse", 0.0, -6.0, "hook")])
            run.assert_not_called()

    def test_real_mix_keeps_the_length_ducks_the_bed_and_places_the_effects(self):
        """ffmpeg end to end on a synthetic voice: speech 0-2.5 s and 4-6.5 s, a 1.5 s pause between."""
        rate = 24000
        talk = np.concatenate([_burst(0.25, 180 + 15 * k, rate) for k in range(10)])
        vo = np.concatenate([talk, np.zeros(int(1.5 * rate)), talk])
        cues = [mixer.Cue("sfx_sub_drop", 0.02, -8.0, "hook"), mixer.Cue("sfx_glitch_snap", 3.2, -6.0, "twist")]
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            sf.write(str(work / "vo.wav"), vo, rate, subtype="PCM_16")
            res = mixer.master_mix(work / "vo.wav", work / "mix.wav", bed=audio.select_track("cosmic"), cues=cues)
            mix, mrate = sf.read(str(work / "mix.wav"), always_2d=True)
            self.assertEqual((mrate, mix.shape[1]), (48000, 2))
            self.assertAlmostEqual(len(mix) / mrate, len(vo) / rate, delta=0.01)
            self.assertLess(float(np.abs(mix).max()), 0.99, "the mix must not clip")
            bed = audio.select_track("cosmic")
            levels = mixer.stem_levels(work / "stem_bed.wav", [(0.0, 2.5), (4.0, 6.5)], len(vo) / rate,
                                       reference=bed.path)
            self.assertGreaterEqual(levels["duck_db"], 5.0, levels)
            self.assertLessEqual(levels["duck_db"], 8.5, levels)
            self.assertLess(levels["under_voice_db"], -30.0, "the bed stays well under a -16 LUFS voice")
            sfx, srate = sf.read(str(work / "stem_sfx.wav"), always_2d=True)
            win = lambda a, b: float(np.abs(sfx[int(a * srate):int(b * srate)]).max())
            self.assertGreater(win(3.2, 3.3), 10 * win(2.8, 3.1), "the snap sits at 3.2 s, not before it")
            self.assertEqual([(i["role"], i["id"]) for i in res["inputs"]],
                             [("music", "cosmic_tension_pulse"), ("sfx", "sfx_glitch_snap"), ("sfx", "sfx_sub_drop")])
            voice_in = {"role": "voice", "path": str(work / "vo.wav"), "sha256": media.sha256_file(work / "vo.wav")}
            self.assertEqual(audio.validate_audio_inputs([voice_in, *res["inputs"]], policy_path=config.MUSIC_FILE), [])

    def test_twist_dropout_silences_bed_before_twist_hit(self):
        rate = 24000
        vo = np.concatenate([_burst(0.25, 200, rate) for _ in range(16)])
        cues = [mixer.Cue("sfx_sub_drop", 0.02, -8.0, "hook"), mixer.Cue("sfx_glitch_snap", 2.5, -6.0, "twist")]
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            sf.write(str(work / "vo.wav"), vo, rate, subtype="PCM_16")
            res = mixer.master_mix(work / "vo.wav", work / "mix.wav",
                                   bed=audio.select_track("cosmic"), cues=cues, twist_at=2.5)
            music_in = next(x for x in res["inputs"] if x["role"] == "music")
            self.assertEqual(music_in["twist_dropout"], [2.27, 2.49])
            bed_stem, brate = sf.read(str(work / "stem_bed.wav"), always_2d=True)
            drop_peak = float(np.abs(bed_stem[int(2.30 * brate):int(2.47 * brate)]).max())
            pre_peak = float(np.abs(bed_stem[int(1.20 * brate):int(1.60 * brate)]).max())
            self.assertLess(drop_peak, 1e-4, f"bed should be dropped out before twist, got peak {drop_peak}")
            self.assertGreater(pre_peak, 0.005)

    def test_vocal_chain_has_the_four_stages(self):
        for stage in ("highpass=f=80", "equalizer=f=280", "deesser=", "equalizer=f=4200:t=q:w=0.9:g=1.6",
                      "highshelf=f=10000:g=0.9",
                      "acompressor=threshold=-18dB:ratio=2.4:attack=12:release=90:makeup=1.35"):
            self.assertIn(stage, mixer.VO_CHAIN)


if __name__ == "__main__":
    unittest.main()
