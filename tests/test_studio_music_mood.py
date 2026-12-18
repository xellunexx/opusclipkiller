"""Music with a mood (operator, 2026-12-18): the script picks the mood of its bed, and the bed rises where the voice
pauses (before the first word, in gaps of 0.6 s or more) while under the voice it ducks exactly as before.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_music_mood -v
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf
from pydantic import ValidationError

from studio import audio, mixer
from studio.script import Script
from tests.test_studio_gates import script_dict


class Moods(unittest.TestCase):
    def test_the_library_has_a_bed_for_every_mood_a_script_may_ask_for(self):
        for mood in ("cosmic", "mystery", "tension", "wonder"):
            with self.subTest(mood):
                self.assertIsNotNone(audio.select_track(mood, seed="x"))

    def test_a_script_may_name_its_mood_and_only_a_known_one(self):
        self.assertIsNone(Script.model_validate(script_dict()).music_mood)
        self.assertEqual(Script.model_validate({**script_dict(), "music_mood": "tension"}).music_mood, "tension")
        with self.assertRaises(ValidationError):
            Script.model_validate({**script_dict(), "music_mood": "happy"})


class LiftSpans(unittest.TestCase):
    def test_lift_before_the_first_word_and_in_long_gaps_only(self):
        words = [{"start": 0.5, "end": 1.0}, {"start": 1.1, "end": 2.0}, {"start": 3.0, "end": 3.5}]
        self.assertEqual(mixer.lift_spans(words, 4.0), [(0.0, 0.5), (2.0, 3.0)])

    def test_a_voice_that_starts_at_once_has_no_head_lift(self):
        self.assertEqual(mixer.lift_spans([{"start": 0.05, "end": 1.0}], 1.2), [])


class LiftInTheMix(unittest.TestCase):
    def test_the_bed_rises_in_a_pause_and_stays_put_under_the_voice(self):
        bed = audio.select_track("cosmic", seed="x")
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            sr = 48000
            t = np.arange(int(6.0 * sr)) / sr
            on = ((t >= 0.5) & (t < 2.5)) | ((t >= 3.5) & (t < 6.0))
            sf.write(str(d / "vo.wav"), (0.3 * np.sin(2 * np.pi * 220 * t) * on).astype("float32"), sr)
            speech = [(0.5, 2.5), (3.5, 6.0)]
            levels = {}
            for name, lift in (("flat", None), ("lift", [(2.5, 3.5)])):
                out = d / name / "mix.wav"
                out.parent.mkdir()
                mixer.master_mix(d / "vo.wav", out, bed=bed, cues=[], chain=False, lift_spans=lift)
                levels[name] = mixer.stem_levels(out.parent / "stem_bed.wav", speech, 6.0)
            self.assertGreater(levels["lift"]["in_pauses_db"] - levels["flat"]["in_pauses_db"], 2.0, levels)
            self.assertLess(abs(levels["lift"]["under_voice_db"] - levels["flat"]["under_voice_db"]), 0.5, levels)


class Wiring(unittest.TestCase):
    def test_the_render_plays_the_scripts_mood_and_lifts_the_pauses(self):
        src = (Path(mixer.__file__).parent / "cli.py").read_text(encoding="utf-8")
        self.assertIn('getattr(script, "music_mood", None) or ch.music_mood', src)
        self.assertIn("lift_spans=None if silent else mixer.lift_spans(words, audio_len)", src)


if __name__ == "__main__":
    unittest.main()
