"""Tests for Forced Alignment (captions --align-text) and Qwen3-TTS integration (Viral v3)."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import config, voice

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import tts  # noqa: E402


class AlignmentAndTtsConfigTests(unittest.TestCase):
    def test_mode_b_defaults_to_forced_alignment_and_valid_tts_switch(self):
        chans = config.load_channels()
        mb = chans["mode_b"]
        self.assertEqual(mb.align_mode, "forced")
        self.assertEqual(mb.tts_engine, "kokoro")
        self.assertEqual(mb.voice, "am_michael")
        self.assertEqual(mb.speed, 1.1)
        self.assertTrue(mb.enforce_voice_audit)
        self.assertEqual((mb.wpm_min, mb.wpm_max), (130.0, 185.0))

        ech = config.Channel(
            kind="mode_b",
            label="test-el",
            vault_dir="%LOCALAPPDATA%\\clippipe\\auth_modeb",
            theme="t",
            voice="George",
            speed=1.15,
            daily_cap=1,
            soak_hours=24,
            align_mode="forced",
            tts_engine="elevenlabs",
            tts_model="eleven_turbo_v2_5",
            tts_stability=0.40,
            tts_similarity=0.80,
            enforce_voice_audit=True,
            category_id="28",
            sources=[],
            source_domains={"nasa.gov": "NASA"},
        )
        self.assertEqual(ech.tts_engine, "elevenlabs")
        self.assertEqual(ech.tts_stability, 0.40)

        with self.assertRaises(Exception):
            config.Channel(
                kind="mode_b",
                label="test",
                vault_dir="%LOCALAPPDATA%\\clippipe\\auth_modeb",
                theme="t",
                voice="am_fenrir",
                speed=1.15,
                daily_cap=1,
                soak_hours=24,
                align_mode="forced",
                tts_engine="qwen3",
                category_id="28",
                sources=[],
                source_domains={"nasa.gov": "NASA"},
            )

    def test_make_captions_passes_align_text_when_given(self):
        with mock.patch("studio.voice.run") as mrun:
            with tempfile.TemporaryDirectory() as d:
                wd = Path(d)
                wav = wd / "vo.wav"
                wav.write_bytes(b"RIFF")
                txt = wd / "narration.txt"
                txt.write_text("Eleven Earths fill Jupiter.", encoding="utf-8")
                (wd / "vo.words.json").write_text('[{"word":"Eleven","start":0.0,"end":0.4}]', encoding="utf-8")
                voice.make_captions(wav, wd, align_text=txt)
                called_cmd = mrun.call_args[0][0]
                self.assertIn("--align-text", called_cmd)
                self.assertIn(str(txt), called_cmd)
                self.assertIn("--words-only", called_cmd)

    def test_make_voice_routes_kokoro_and_elevenlabs_via_venv_py(self):
        for eng in ("kokoro", "elevenlabs"):
            with mock.patch("studio.voice.run") as mrun, mock.patch("studio.voice.trim_leading_silence"), \
                    mock.patch("studio.voice.level_opening"):
                with tempfile.TemporaryDirectory() as d:
                    voice.make_voice("Hello world.", Path(d), voice="Brian", speed=1.0, engine=eng)
                    called_cmd = mrun.call_args[0][0]
                    self.assertEqual(called_cmd[0], str(config.VENV_PY))
                    self.assertIn(eng, called_cmd)

    def test_elevenlabs_rejects_missing_or_key_id_without_sk_prefix(self):
        with mock.patch("tts._load_dotenv"), mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "not set"):
                tts.synthesize_elevenlabs("Hello", voice_id="George")
        with mock.patch("tts._load_dotenv"), mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "start with 'sk_'"):
                tts.synthesize_elevenlabs("Hello", voice_id="George", api_key="keyid_not_starting_with_sk_0000")

    def test_load_dotenv_reads_key_without_overwriting_existing_env(self):
        with tempfile.TemporaryDirectory() as d:
            envp = Path(d) / ".env"
            envp.write_text("# comment\nELEVENLABS_API_KEY=\"sk_from_file_123\"\nOTHER=ignored\n", encoding="utf-8")
            with mock.patch.dict("os.environ", {}, clear=True):
                tts._load_dotenv(envp)
                import os
                self.assertEqual(os.environ.get("ELEVENLABS_API_KEY"), "sk_from_file_123")
                self.assertNotIn("OTHER", os.environ)

    def test_elevenlabs_calls_pcm24000_endpoint_and_clamps_speed(self):
        samples = (np.sin(2 * np.pi * 440 * np.arange(2400) / 24000) * 16000).astype(np.int16)
        pcm_bytes = samples.tobytes()

        class _Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        captured = {}

        def fake_urlopen(req, timeout=60):
            captured["url"] = req.full_url
            captured["headers"] = {k.lower(): v for k, v in req.header_items()}
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _Resp(pcm_bytes)

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            arr = tts.synthesize_elevenlabs(
                "Eleven Earths fill Jupiter.",
                voice_id="George",
                model_id="eleven_turbo_v2_5",
                speed=1.35,  # should clamp to 1.2
                stability=0.40,
                similarity=0.80,
                api_key="sk_test_fake_key_0000",
            )
        self.assertEqual(len(arr), 2400)
        self.assertIn(tts.ELEVENLABS_VOICE_ALIASES["George"], captured["url"])
        self.assertIn("output_format=pcm_24000", captured["url"])
        self.assertEqual(captured["headers"]["xi-api-key"], "sk_test_fake_key_0000")
        self.assertEqual(captured["body"]["model_id"], "eleven_turbo_v2_5")
        self.assertEqual(captured["body"]["voice_settings"]["speed"], 1.2)
        self.assertAlmostEqual(captured["body"]["voice_settings"]["stability"], 0.40)

        # eleven_v4 rejects style and speed: verify synthesize_elevenlabs omits them cleanly
        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            tts.synthesize_elevenlabs(
                "Eleven Earths fill Jupiter.",
                voice_id="Brian",
                model_id="eleven_v4",
                speed=1.15,
                stability=0.45,
                similarity=0.80,
                api_key="sk_test_fake_key_0000",
            )
        self.assertEqual(captured["body"]["model_id"], "eleven_v4")
        self.assertEqual(captured["body"]["voice_settings"], {"stability": 0.45, "similarity_boost": 0.80})

    def test_audit_voice_wav_enforces_wpm_silence_and_presence_bounds(self):
        sr = 24000
        t = np.arange(sr * 10) / sr
        with tempfile.TemporaryDirectory() as d:
            wd = Path(d)
            # Slow/muffled 150Hz sine with 50% silence -> fails slow WPM, high silence, low presence
            slow = np.zeros_like(t)
            slow[: sr * 5] = 0.2 * np.sin(2 * np.pi * 150 * t[: sr * 5])
            slow_wav = wd / "slow.wav"
            sf.write(str(slow_wav), slow, sr)
            bad = voice.audit_voice_wav(slow_wav, word_count=16)  # 96 WPM
            self.assertFalse(bad["passed"])
            codes = " ".join(bad["problems"])
            self.assertIn("VOICE_TOO_SLOW_WPM", codes)
            self.assertIn("VOICE_TOO_MUCH_SILENCE", codes)
            self.assertIn("VOICE_MUFFLED_LOW_PRESENCE", codes)

            # Fast rushed -> fails VOICE_TOO_FAST_WPM
            bright = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.15 * np.sin(2 * np.pi * 3000 * t)
            good_wav = wd / "good.wav"
            sf.write(str(good_wav), bright, sr)
            fast = voice.audit_voice_wav(good_wav, word_count=35)  # 210 WPM
            self.assertFalse(fast["passed"])
            self.assertTrue(any("VOICE_TOO_FAST_WPM" in p for p in fast["problems"]))

            # Sweet spot 174 WPM (29 words in 10s), 0% silence, clear 3kHz presence -> PASS
            ok = voice.audit_voice_wav(good_wav, word_count=29)
            self.assertTrue(ok["passed"], ok)
            self.assertGreater(ok["presence_2_5k_pct"], 10.0)


if __name__ == "__main__":
    unittest.main()
