"""A "listen" moment (operator, 2026-12-16): after a beat the voice stops for `sec` seconds, a studio sound plays in
that silence and a short note sits on screen. First use: a pulsar's real 716-per-second spin turned into clicks."""
import json
import unittest
from pathlib import Path

import numpy as np

from studio import sfxsynth
from studio.script import Script, total_estimated_seconds
from studio.voice import beat_gaps

PULSAR = Path(__file__).resolve().parents[1] / "studio_data/scripts/mode_b/2026-12-16-pulsar-city-heavier-than-sun.json"


def _doc(**listen):
    d = json.loads(PULSAR.read_text(encoding="utf-8"))
    d["beats"][4]["listen"] = {"sound": "sfx_pulse_train_716", "sec": 2.4, "label": "Every click is one turn",
                               **listen}
    return d


class ListenMoment(unittest.TestCase):
    def test_the_pulse_train_clicks_at_its_real_rate(self):
        x = sfxsynth.render("sfx_pulse_train_716").mean(axis=1)
        spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
        freqs = np.fft.rfftfreq(len(x), 1 / sfxsynth.SR)
        self.assertAlmostEqual(float(freqs[np.argmax(spec[freqs > 100]) + np.sum(freqs <= 100)]), 716.0, delta=2.0)
        self.assertEqual(sfxsynth.PACK["sfx_pulse_train_716"]["kind"], "sfx")

    def test_the_voice_holds_its_silence_after_that_beat(self):
        gaps = beat_gaps(4, None, deep_70s=True, holds=[0.0, 2.4, 0.0, 0.0])
        self.assertEqual(gaps[2], 2.4)          # the silence before beat 2 is the hold after beat 1
        self.assertLess(gaps[3], 1.0)

    def test_the_length_estimate_counts_the_hold(self):
        doc = json.loads(PULSAR.read_text(encoding="utf-8"))
        for beat in doc["beats"]:
            beat.pop("listen", None)
        plain = Script.model_validate(doc)
        held = Script.model_validate(_doc())
        self.assertGreater(total_estimated_seconds(held, 1.0) - total_estimated_seconds(plain, 1.0), 1.9)

    def test_an_unknown_sound_digits_in_the_note_or_a_hold_on_the_last_beat_are_refused(self):
        for bad in ({"sound": "sfx_nope"}, {"label": "716 turns a second"}, {"sec": 6.0}):
            with self.assertRaises(ValueError, msg=bad):
                Script.model_validate(_doc(**bad))
        d = _doc()
        d["beats"][-1]["listen"] = d["beats"][4].pop("listen")
        with self.assertRaises(ValueError):
            Script.model_validate(d)


if __name__ == "__main__":
    unittest.main()
