"""Operator, 2026-12-18: a Short with no voice (a counter, music and on-screen text), like the 20M-view
"Earth Fits 50 Moons Inside". The narration is still synthesized as the clock the pictures run on; it is never heard."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from studio import media, mixer
from studio.script import Script
from tests.test_studio_audio import make_wav


def _rms(path: Path) -> float:
    import soundfile as sf
    x, _ = sf.read(str(path))
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0


class SilentShort(unittest.TestCase):
    def test_script_can_say_it_is_silent(self):
        self.assertIn("silent", Script.model_fields)
        self.assertFalse(Script.model_fields["silent"].default)

    def test_a_muted_voice_is_not_heard_but_keeps_the_length(self):
        with tempfile.TemporaryDirectory() as d:
            voice = Path(d) / "vo.wav"
            make_wav(voice, freq=350, seconds=3.0, amp=0.35)
            heard = mixer.master_mix(voice, Path(d) / "heard.wav", bed=None, cues=[], chain=False)
            muted = mixer.master_mix(voice, Path(d) / "muted.wav", bed=None, cues=[], chain=False, mute_voice=True)
            self.assertGreater(_rms(Path(d) / "heard.wav"), 0.01)
            self.assertLess(_rms(Path(d) / "muted.wav"), 1e-4)
            self.assertLessEqual(abs(media.duration(Path(d) / "muted.wav") - media.duration(voice)), 0.05)
            self.assertTrue(muted["voice"].get("muted"))
            self.assertIsNotNone(heard)


class ShortLadderInTest(unittest.TestCase):
    def test_a_two_jump_ladder_keeps_its_rungs_so_test_mode_can_draw_it(self):
        import json
        from studio import cli, config, ladder
        from studio.ledger import Ledger
        from studio.script import load_script
        script, _, _ = load_script(Path("studio_data/scripts/mode_b/2026-12-18-silent-earths-fill-the-sun.json"))
        ch = config.channel("mode_b")
        with tempfile.TemporaryDirectory() as d:
            xs, ex, _, problems = cli._prepare(script, ch, Ledger(Path(d) / "l.sqlite3"))
        steps, probs = ladder.resolve(script, ex)
        self.assertEqual([p.split(":")[0] for p in probs], ["LADDER_TOO_SHORT"])
        self.assertEqual([s.id for s in steps], ["earth", "jupiter", "sun", "pour"])

class SilentCount(unittest.TestCase):
    def test_with_no_voice_the_count_takes_all_the_still_time_before_its_number(self):
        from studio import ladder, sfxsynth
        from tests.test_studio_ladder import doc, resolved, words
        d = doc()
        steps, _ = resolved(d)
        scene = ladder.build_scene(steps)
        w = words(d, 0.6)                              # slow words: a long stretch before the count's number
        tl, _ = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1)
        (f,) = tl.fills
        self.assertAlmostEqual(f["end"] - f["start"], sfxsynth.LADDER_COUNT_SEC, places=2)
        tl2, _ = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1, long_count=True)
        (g,) = tl2.fills
        self.assertEqual(g["end"], f["end"])
        self.assertGreater(g["end"] - g["start"], f["end"] - f["start"] + 1.0)


if __name__ == "__main__":
    unittest.main()
