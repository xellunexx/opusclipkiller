"""Slice 2: Audio Supremacy tests (Rule J fast, isolated, zero live network).
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_audio -v
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import assemble, config, media, mixer, qc


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=120)


def make_hot_mp4(path: Path, seconds: float = 16.0) -> None:
    """Create a 1080x1920 MP4 with hot speech-like pulsing audio that would clip under the old original limiter."""
    ff("-f", "lavfi", "-i", f"color=c=gray:s={media.W}x{media.H}:r={media.FPS}:d={seconds}",
       "-f", "lavfi", "-i",
       f"anoisesrc=color=pink:amplitude=0.5:d={seconds},"
       "volume='0.2+0.8*(0.5+0.5*sin(2*PI*4*t))':eval=frame,volume=-10dB",
       "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-shortest", str(path))


def make_wav(path: Path, *, freq: int = 320, seconds: float = 4.0, amp: float = 0.25, rate: int = 24000) -> None:
    ff("-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate={rate}:duration={seconds}",
       "-af", f"volume={amp}", "-ac", "1", "-c:a", "pcm_s16le", str(path))


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def codes(result: dict) -> list[str]:
    return [p.split(":", 1)[0] for p in result["problems"]]


class AudioSupremacyTests(unittest.TestCase):
    def test_original_channel_true_peak_under_minus_1_dbtp(self):
        """Oracle 1: original channel normalization enforces -2.0 dBFS ceiling, <= -1.0 dBTP, and -16.5..-11.5 LUFS."""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "original_hot.mp4"
            make_hot_mp4(f, seconds=16.0)
            # Call normalize_loudness the way original channel does (no mode_b-only override needed)
            res = assemble.normalize_loudness(f)
            lufs, peak = media.loudness_and_peak(f)
            qc_res = qc.check(f, expected_audio_inputs=1)
        self.assertIsNotNone(peak)
        self.assertIsNotNone(lufs)
        self.assertLessEqual(peak, qc.MAX_TRUE_PEAK_DB)
        self.assertGreaterEqual(lufs, qc.LUFS_RANGE[0])
        self.assertLessEqual(lufs, qc.LUFS_RANGE[1])
        self.assertIn("true_peak", res)
        self.assertEqual(res["true_peak"], peak)
        self.assertNotIn("TRUE_PEAK", codes(qc_res))
        self.assertNotIn("LOUDNESS", codes(qc_res))

    def test_unlisted_or_tampered_music_file_refused_fail_closed(self):
        """Oracle 2: unlisted MP3/WAV or 1-byte tampered registered track raises RightsError('AUDIO_NOT_ALLOWLISTED') before FFmpeg runs."""
        from studio import audio

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            registered = root / "ambient_space.wav"
            unlisted = root / "unlisted.wav"
            voice = root / "vo.wav"
            out = root / "mixed.wav"
            make_wav(registered, freq=220, seconds=3.0, amp=0.2)
            make_wav(unlisted, freq=330, seconds=3.0, amp=0.2)
            make_wav(voice, freq=440, seconds=2.0, amp=0.3)

            policy = root / "music_library.yaml"
            policy.write_text(yaml.safe_dump({
                "schema_version": "studio.music.v1",
                "allowed_licenses": ["YT_AUDIO_LIBRARY", "CC0"],
                "tracks": [{
                    "id": "space_drift",
                    "mood": "cosmic",
                    "path": str(registered),
                    "sha256": sha256_of(registered),
                    "license": "CC0",
                    "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                }],
            }), encoding="utf-8")

            # Valid track resolves cleanly
            ok_track = audio.select_track("cosmic", policy_path=policy)
            self.assertIsNotNone(ok_track)
            self.assertEqual(ok_track.id, "space_drift")

            # Unlisted file must fail closed BEFORE FFmpeg runs
            with mock.patch.object(mixer.media, "run") as mocked_ff:
                with self.assertRaises(audio.RightsError) as ctx_unlisted:
                    audio.verify_track(unlisted, policy_path=policy)
                self.assertIn("AUDIO_NOT_ALLOWLISTED", str(ctx_unlisted.exception))
                mocked_ff.assert_not_called()

            # Tamper 1 byte of the registered file -> select_track and master_mix both fail closed
            raw = bytearray(registered.read_bytes())
            raw[-1] ^= 0xFF
            registered.write_bytes(bytes(raw))

            with self.assertRaises(audio.RightsError) as ctx_tampered:
                audio.select_track("cosmic", policy_path=policy)
            self.assertIn("AUDIO_NOT_ALLOWLISTED", str(ctx_tampered.exception))

            with mock.patch.object(mixer.media, "run") as mocked_ff:
                with self.assertRaises(audio.RightsError) as ctx_mix:
                    mixer.master_mix(voice, out, bed=ok_track, cues=[], policy_path=policy)
                self.assertIn("AUDIO_NOT_ALLOWLISTED", str(ctx_mix.exception))
                mocked_ff.assert_not_called()

    def test_qc_rejects_unproven_extra_audio_input(self):
        """Oracle 3: qc.check() passes with 1 voice + 1 verified YT_AUDIO_LIBRARY/CC0 track, fails if license or sha256 missing/mismatched."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            f = root / "ok.mp4"
            make_hot_mp4(f, seconds=16.0)
            assemble.normalize_loudness(f)

            vo = root / "vo.wav"
            bed = root / "bed.wav"
            make_wav(vo, freq=300, seconds=2.0)
            make_wav(bed, freq=180, seconds=2.0)

            voice_in = {"role": "voice", "path": str(vo), "sha256": sha256_of(vo)}
            good_bed = {
                "role": "music",
                "path": str(bed),
                "sha256": sha256_of(bed),
                "license": "YT_AUDIO_LIBRARY",
                "license_url": "https://studio.youtube.com/channel/music",
            }

            ok_res = qc.check(f, expected_audio_inputs=2, audio_inputs=[voice_in, good_bed])
            self.assertTrue(ok_res["passed"], ok_res["problems"])

            # Missing license fails closed
            no_lic = {k: v for k, v in good_bed.items() if k != "license"}
            bad_lic_res = qc.check(f, expected_audio_inputs=2, audio_inputs=[voice_in, no_lic])
            self.assertFalse(bad_lic_res["passed"])
            self.assertIn("AUDIO_PROVENANCE", codes(bad_lic_res))

            # Missing sha256 fails closed
            no_sha = {k: v for k, v in good_bed.items() if k != "sha256"}
            bad_sha_res = qc.check(f, expected_audio_inputs=2, audio_inputs=[voice_in, no_sha])
            self.assertFalse(bad_sha_res["passed"])
            self.assertIn("AUDIO_PROVENANCE", codes(bad_sha_res))

            # Tampered sha256 fails closed
            wrong_sha = {**good_bed, "sha256": "0" * 64}
            bad_hash_res = qc.check(f, expected_audio_inputs=2, audio_inputs=[voice_in, wrong_sha])
            self.assertFalse(bad_hash_res["passed"])
            self.assertIn("AUDIO_PROVENANCE", codes(bad_hash_res))

    def test_ducked_mix_preserves_speech_clarity_and_duration(self):
        """Oracle 4: master_mix preserves voice duration within <= 0.05s and returns provenance."""
        from studio import audio

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            voice = root / "vo.wav"
            music = root / "bed.wav"
            out = root / "mixed.wav"
            make_wav(voice, freq=350, seconds=3.5, amp=0.35)
            make_wav(music, freq=140, seconds=2.0, amp=0.30)  # shorter than voice -> must loop and trim cleanly

            policy = root / "music_library.yaml"
            policy.write_text(yaml.safe_dump({
                "schema_version": "studio.music.v1",
                "allowed_licenses": ["YT_AUDIO_LIBRARY", "CC0"],
                "tracks": [{
                    "id": "bed_01",
                    "mood": "focus",
                    "path": str(music),
                    "sha256": sha256_of(music),
                    "license": "CC0",
                    "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                }],
            }), encoding="utf-8")

            track = audio.select_track("focus", policy_path=policy)
            mix = mixer.master_mix(voice, out, bed=track, cues=[], chain=False, policy_path=policy)
            provenance = mix["inputs"]

            vo_dur = media.duration(voice)
            out_dur = media.duration(out)
        self.assertLessEqual(abs(out_dur - vo_dur), 0.05)
        self.assertEqual(len(provenance), 1)
        self.assertEqual(provenance[0]["role"], "music")
        self.assertEqual(provenance[0]["license"], "CC0")

    def test_channel_config_supports_optional_music_and_sfx_fields(self):
        """Channel model accepts optional music_mood and sfx_enabled with safe voice-only defaults."""
        ch = config.channel("original")
        self.assertIsNone(ch.music_mood)
        self.assertFalse(ch.sfx_enabled)


if __name__ == "__main__":
    unittest.main()
