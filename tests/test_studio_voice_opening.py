"""Whole-sentence Shorts, task 5 (2026-12-16): the opening does not shout.

Measured reason: across 40 renders the first 0.6 s of speech is +2.7 dB louder than the rest on average, and speech
started on frame 1 (0.02 s pre-roll), so the first word hit at once and loud. The pitch of the hook equals the body
(about 120 Hz), so the pitch is not changed. Now the opening is turned down to the body's level (never up) with a
soft fade on the first word, and speech starts 0.15 s in.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_voice_opening -v
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from studio import voice

RATE = 24000


def tone(sec: float, amp: float) -> np.ndarray:
    t = np.arange(int(RATE * sec)) / RATE
    return (amp * np.sin(2 * np.pi * 220 * t)).astype("float32")


def frames_rms(x: np.ndarray, a: float, b: float) -> float:
    seg = x[int(a * RATE):int(b * RATE)]
    n = len(seg) // int(0.05 * RATE)
    return float(np.median(np.sqrt((seg[:n * int(0.05 * RATE)].reshape(n, -1) ** 2).mean(axis=1))))


class OpeningLevel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wav = Path(self.tmp.name) / "vo.wav"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, *parts):
        sf.write(str(self.wav), np.concatenate(parts), RATE, subtype="PCM_16")

    def read(self):
        return sf.read(str(self.wav))[0]

    def test_loud_opening_is_matched(self):
        self.write(np.zeros(int(0.15 * RATE), "float32"), tone(0.6, 0.4), tone(2.4, 0.2))
        db = voice.level_opening(self.wav)
        self.assertAlmostEqual(db, -6.0, delta=0.6)
        y = self.read()
        opening, body = frames_rms(y, 0.15, 0.75), frames_rms(y, 1.2, 3.1)
        self.assertLess(abs(20 * np.log10(opening / body)), 0.5)

    def test_quiet_opening_is_never_boosted(self):
        self.write(np.zeros(int(0.15 * RATE), "float32"), tone(0.6, 0.14), tone(2.4, 0.2))
        before = self.read()
        self.assertEqual(voice.level_opening(self.wav), 0.0)
        np.testing.assert_array_equal(self.read(), before)

    def test_short_or_silent_is_unchanged(self):
        self.write(np.zeros(int(0.15 * RATE), "float32"), tone(0.6, 0.4), tone(1.0, 0.2))
        self.assertEqual(voice.level_opening(self.wav), 0.0)
        self.write(np.zeros(RATE, "float32"))
        self.assertEqual(voice.level_opening(self.wav), 0.0)

    def test_no_clipping(self):
        self.write(np.zeros(int(0.15 * RATE), "float32"), tone(0.6, 0.9), tone(2.4, 0.3))
        peak = np.abs(self.read()).max()
        voice.level_opening(self.wav)
        self.assertLessEqual(np.abs(self.read()).max(), peak + 1e-4)

    def test_lead_in(self):
        for silence in (0.42, 0.0):
            self.write(np.zeros(int(silence * RATE), "float32"), tone(1.0, 0.3))
            voice.trim_leading_silence(self.wav)
            start = int(np.argmax(np.abs(self.read()) > voice.SPEECH_THRESHOLD)) / RATE
            self.assertAlmostEqual(start, voice.LEAD_IN_SEC, delta=0.01, msg=f"silence {silence}")


class BeatTimesFollowTheLeadIn(unittest.TestCase):
    def test_beat_bounds_match_the_written_voice(self):
        from unittest import mock

        from tests.test_studio_voice_cache import _fake_tts
        with tempfile.TemporaryDirectory() as d, mock.patch.object(voice, "run", side_effect=_fake_tts):
            wav, info = voice.make_voice_beats(["One line here.", "Two lines here."], Path(d), voice="am_michael",
                                               speed=1.0)
            x = sf.read(str(wav))[0]
            rate = sf.info(str(wav)).samplerate
        start = int(np.argmax(np.abs(x) > voice.SPEECH_THRESHOLD)) / rate
        self.assertAlmostEqual(start, voice.LEAD_IN_SEC, delta=0.01)
        self.assertAlmostEqual(info["beats"][0][0], start, delta=0.03)
        self.assertAlmostEqual(info["beats"][-1][1], len(x) / rate, delta=0.05)


if __name__ == "__main__":
    unittest.main()
