"""Real-voice check (2026-12-16): `studio check --voice` makes the narration with the channel's own engine and runs the
render's own voice audit on it; the voice is cached under everything that shapes it, and `studio render` reuses it.

Measured reason: the planet script passed `studio check`, then the render's voice audit refused it 4 times (200.9,
195.2, 200.1, 188.8 WPM > 185) after each voice was made (two of them paid ElevenLabs takes). The text estimate cannot
catch that: on recent renders it misses the real pace by 1-12%, more than the 8% the planet script was over.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_voice_cache -v
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import numpy as np
import soundfile as sf

from studio import cli, voice

RATE = 24000
BEAT_SEC = 9.0  # 3 beats -> about 27 s, inside the 25-62 s length bounds


def _script(*texts: str):
    roles = ["hook", "twist", "loop"]
    beats = [NS(text=t, role=r) for t, r in zip(texts, roles)]
    return NS(beats=beats, duration_mode="standard", narration=" ".join(texts), topic_key="voice-cache-test")


BASE = _script("Some planets will never be seen, only felt.", "But dead stars shake space like a drum.",
               "So keep listening for the next one.")


def _channel(**kw):
    base = dict(vo_chain=True, voice="am_michael", voice_pool=[], speed=1.1, breathing_score=False,
                tts_engine="kokoro", tts_model=None, tts_instruct=None, tts_stability=None, tts_similarity=None,
                wpm_min=10.0, wpm_max=185.0, enforce_voice_audit=True, deep_70s=None)
    base.update(kw)
    return NS(**base)


def _fake_tts(cmd, **_):
    """What scripts/tts.py leaves behind: one wav per beat, a steady voiced tone with presence (no dead air to cut)."""
    out = Path(cmd[cmd.index("-o") + 1])
    plan = json.loads(Path(cmd[cmd.index("--plan") + 1]).read_text(encoding="utf-8"))
    t = np.arange(int(BEAT_SEC * RATE)) / RATE
    x = 0.35 * np.sin(2 * np.pi * 180 * t) + 0.15 * np.sin(2 * np.pi * 3000 * t)
    for k in range(len(plan["items"])):
        sf.write(str(out.with_name(f"{out.stem}_{k:02d}.wav")), x, RATE)


class VoiceStep(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.n = 0
        patches = [mock.patch.object(cli, "DATA", self.root),
                   mock.patch.object(voice, "run", side_effect=_fake_tts)]
        self.run = [p.start() for p in patches][1]
        for p in patches:
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def step(self, ch=None, xs=BASE):
        self.n += 1
        work = self.root / f"work{self.n}"
        work.mkdir()
        with redirect_stdout(io.StringIO()):
            return cli._voice_step(ch or _channel(), xs, work)

    def test_a_too_fast_take_is_refused_with_a_fix(self):
        got = self.step(_channel(wpm_max=40.0))
        fast = [p for p in got["problems"] if p.startswith("VOICE_TOO_FAST_WPM")]
        self.assertEqual(len(fast), 1, got["problems"])
        self.assertIn("fix:", fast[0])

    def test_a_good_take_passes(self):
        got = self.step()
        self.assertEqual(got["problems"], [])
        self.assertTrue(got["audit"]["passed"])
        self.assertTrue(got["wav"].is_file())

    def test_the_same_voice_is_made_once_and_reused(self):
        first = self.step()
        second = self.step()
        self.assertEqual(self.run.call_count, 1)
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(first["key"], second["key"])
        self.assertEqual(first["wav"].read_bytes(), second["wav"].read_bytes())
        for name in ("vo.beats.json", "narration.txt", "vo_plan.json"):
            self.assertTrue((second["wav"].parent / name).is_file(), name)
        self.assertEqual(second["vo_info"], first["vo_info"])

    def test_a_refused_take_is_reused_too(self):
        """A re-check of the same script must not buy a new take: it gets the same audio and the same verdict."""
        self.step(_channel(wpm_max=40.0))
        again = self.step(_channel(wpm_max=40.0))
        self.assertEqual(self.run.call_count, 1)
        self.assertTrue(any(p.startswith("VOICE_TOO_FAST_WPM") for p in again["problems"]))

    def test_any_change_that_shapes_the_voice_makes_a_new_one(self):
        self.step()
        self.step(_channel(speed=1.0))
        self.step(xs=_script("Some planets will never be seen.", "But dead stars shake space like a drum.",
                             "So keep listening for the next one."))
        self.step(_channel(tts_engine="elevenlabs", voice="Brian", tts_model="eleven_flash_v2_5"))
        self.assertEqual(self.run.call_count, 4)

    def test_the_limits_are_not_part_of_the_key(self):
        """wpm_max judges the voice; it does not shape it, so changing it reuses the same take."""
        self.step(_channel(wpm_max=185.0))
        self.step(_channel(wpm_max=40.0))
        self.assertEqual(self.run.call_count, 1)

    def test_changed_voice_code_makes_a_new_voice(self):
        with mock.patch.object(voice, "voice_code_sha", return_value="a" * 64):
            self.step()
        with mock.patch.object(voice, "voice_code_sha", return_value="b" * 64):
            self.step()
        self.assertEqual(self.run.call_count, 2)


class CheckFlag(unittest.TestCase):
    def test_check_takes_a_voice_flag(self):
        seen = {}
        with mock.patch.object(cli, "cmd_check", side_effect=lambda a: seen.update(voice=a.voice) or 0):
            cli.main(["check", "--channel", "mode_b", "--script", "x.json", "--voice"])
            self.assertTrue(seen["voice"])
            cli.main(["check", "--channel", "mode_b", "--script", "x.json"])
            self.assertFalse(seen["voice"])


if __name__ == "__main__":
    unittest.main()
