"""Shorts v2 (judged design "It Rains on the Sun", 2026-12-13): no asset twice in one render, a scored opening start,
a hard loop cut, a hook that holds and sits below the top 20%, 2.4 s shots, no leading silence.
Run: .venv\\Scripts\\python.exe -m unittest discover -s tests   (needs ffmpeg for the hook probe)"""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from studio import assemble, footage, media, voice


def _items(*ids):
    return [{"record": {"nasa_id": i, "title": i, "media_type": "video"}, "href": f"h/{i}"} for i in ids]


class _NoRng:
    def uniform(self, *a):
        raise AssertionError("the opening shot must not use a random start")


def _patched(search: dict, frames_status="match"):
    """Patch every network/ffmpeg step of pick_for_beat's video path."""
    ok = SimpleNamespace(cleared=True, reason="ok")
    return [
        mock.patch.object(footage.nasa, "search", side_effect=lambda q, mt: _items(*search.get(q, [])) if mt == "video" else []),
        mock.patch.object(footage, "assess_nasa_record", return_value=ok),
        mock.patch.object(footage.nasa, "collection_urls", side_effect=lambda h: [h]),
        mock.patch.object(footage.nasa, "pick_rendition", side_effect=lambda urls, mt: "http://x/" + urls[0]),
        mock.patch.object(footage.media, "probe", return_value={"format": {"duration": "60"},
                                                                "streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}),
        mock.patch.object(footage, "_frames_ok", return_value=(frames_status, [{"ok": True}], [])),
        mock.patch.object(footage, "_remember"),
        mock.patch.object(footage, "record_sha256", return_value="sha"),
    ]


def _run(patches, fn):
    for p in patches:
        p.start()
    try:
        return fn()
    finally:
        for p in reversed(patches):
            p.stop()


# ---- 1. never the same asset twice in one render ------------------------------------------------------------------
class NoAssetTwice(unittest.TestCase):
    def test_a_used_asset_is_not_taken_again_even_when_its_query_has_nothing_else(self):
        used = {"nasa_images:PlasmaRain"}
        search = {"plasma rain": ["PlasmaRain"], "solar prominence": ["PlasmaRain", "Phoenix"]}
        pick, q = _run(_patched(search), lambda: footage.pick_shot(
            "plasma rain", 2.0, others=["solar prominence"], ledger=None, used=used, cache=Path("."),
            rng=__import__("random").Random(1), log=lambda m: None, line="It rains on the Sun."))
        self.assertEqual(pick.asset_key, "nasa_images:Phoenix")
        self.assertEqual(q, "solar prominence")
        self.assertEqual(used, {"nasa_images:PlasmaRain", "nasa_images:Phoenix"})

    def test_nothing_unused_left_fails_instead_of_reusing(self):
        used = {"nasa_images:PlasmaRain"}
        with self.assertRaises(LookupError):
            _run(_patched({"plasma rain": ["PlasmaRain"]}), lambda: footage.pick_shot(
                "plasma rain", 2.0, others=[], ledger=None, used=used, cache=Path("."),
                rng=__import__("random").Random(1), log=lambda m: None, line="x"))


# ---- 2. the first shot of beat 1 starts where the clip moves most, never on the flash or the tail -----------------
def _frame(kind: str, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    if kind == "flash":
        return np.clip(0.97 + rng.normal(0, 0.01, (120, 160)), 0, 1)
    if kind == "tail":  # dim and still, with particle-hit specks
        img = np.full((120, 160), 0.08)
        ys, xs = rng.integers(0, 120, 60), rng.integers(0, 160, 60)
        img[ys, xs] = 1.0
        return img
    # rain: strong structure that moves
    x = np.linspace(0, 6 * np.pi, 160)
    return np.clip(0.45 + 0.4 * np.sin(x[None, :] + seed * 0.7) * np.cos(np.linspace(0, 3, 120))[:, None], 0, 1)


def _clip(t: float) -> np.ndarray:  # a 60 s clip: flash at 7-20 s, rain 20-44 s, particle-hit tail after 44 s
    kind = "flash" if t < 20 else ("tail" if t > 44 else "rain")
    return _frame(kind, int(t * 10))


class OpeningStart(unittest.TestCase):
    def test_scored_start_skips_flash_and_tail(self):
        with mock.patch.object(footage, "_gray_frame", side_effect=lambda src, t: _clip(t)):
            start, scores = footage.opening_start("clip.mp4", 7.2, 52.8, 1.8)
        self.assertGreaterEqual(start, 20.0)
        self.assertLessEqual(start + 1.8, 44.0)
        self.assertTrue(any(s["rejected"] for s in scores))

    def test_same_clip_same_start(self):
        with mock.patch.object(footage, "_gray_frame", side_effect=lambda src, t: _clip(t)):
            a = footage.opening_start("clip.mp4", 7.2, 52.8, 1.8)[0]
            b = footage.opening_start("clip.mp4", 7.2, 52.8, 1.8)[0]
        self.assertEqual(a, b)

    def test_pick_for_beat_opening_uses_the_scored_start_not_rng(self):
        patches = _patched({"plasma rain": ["PlasmaRain"]}) + [
            mock.patch.object(footage, "opening_start", return_value=(25.0, []))]
        pick = _run(patches, lambda: footage.pick_for_beat(
            "plasma rain", 1.8, ledger=None, used=set(), cache=Path("."), rng=_NoRng(), log=lambda m: None,
            line="It rains on the Sun.", opening=True))
        self.assertEqual(pick.start, 25.0)


# ---- 3. hard cut at the end, for the loop ---------------------------------------------------------------------------
class HardLoopCut(unittest.TestCase):
    def test_last_beat_ends_with_the_voice(self):
        self.assertEqual(assemble.TAIL_SEC, 0)
        script = SimpleNamespace(beats=[SimpleNamespace(text="It rains."), SimpleNamespace(text="Tell them:")])
        words = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate("It rains. Tell them:".split())]
        spans = assemble.beat_spans_aligned(script, words, 1.9)
        self.assertAlmostEqual(spans[-1][1], 1.9)


# ---- 4. the hook holds 2.6 s and sits below the top 20 % ------------------------------------------------------------
class Hook(unittest.TestCase):
    def test_hook_holds_even_when_beat_1_is_short(self):
        self.assertGreaterEqual(assemble.hook_until([(0.0, 1.8), (1.8, 3.6), (3.6, 44.0)]), 2.6)

    def test_hook_never_outlasts_the_video(self):
        self.assertEqual(assemble.hook_until([(0.0, 1.0), (1.0, 2.0)]), 2.0)

    def test_hook_box_below_top_fifth_and_bigger(self):
        self.assertGreater(assemble.HOOK_FONT, 84)
        self.assertGreater(assemble.hook_band()[0], media.H * 0.2)
        self.assertLess(assemble.hook_band()[1], assemble.caption_band()[0])

    def test_original_channel_hook_is_unchanged(self):
        # its charts title sits at y=520 (charts.TITLE_Y); the v2 band would cover it
        self.assertEqual(assemble.hook_band("original"), (226, 444))
        self.assertIn(",84,", assemble.ass_header("original").split("Style: Hook")[1].split("\n")[0])

    def test_measured_hook_passes_and_sits_below_top_fifth(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(assemble.hook_problems("IT RAINS ON THE SUN", Path(d)), [])

    def test_a_too_tall_hook_names_a_character_target_measured_on_it(self):
        # live contest 2026-12-16: a 34-character hook wrapped to 3 lines though the writers were allowed 36
        hook = "WHY VOYAGER'S SIGNAL TAKES ALL DAY"  # as the screen shows it: capitals are wider
        with tempfile.TemporaryDirectory() as d:
            probs = assemble.hook_problems(hook, Path(d))
            tall = next(p for p in probs if p.startswith("HOOK_TOO_TALL"))
            fit = tall.split("only '", 1)[1].rsplit("' (", 1)[0]
            self.assertTrue(hook.startswith(fit) and len(fit) < len(hook), tall)
            self.assertIn(f"about {len(fit)} characters", tall)
            self.assertEqual(assemble.hook_problems(fit, Path(d)), [])

    def test_hook_capacity_is_measured_and_its_text_fits(self):
        cap, sample = assemble.hook_capacity("mode_b")
        self.assertTrue(10 <= cap < 34, cap)  # below the 34 capitals that wrapped to 3 lines
        self.assertLessEqual(len(sample), cap)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(assemble.hook_problems(sample, Path(d)), [])

    def test_hook_problems_flags_the_top_zone(self):
        old_top = assemble.ASS_HEADER.replace(f",{assemble.HOOK_MARGIN_V},1\n\n[Events]", ",230,1\n\n[Events]")
        self.assertNotEqual(old_top, assemble.ASS_HEADER)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(assemble, "ASS_HEADER", old_top):
            probs = assemble.hook_problems("IT RAINS ON THE SUN", Path(d))
        self.assertTrue(any(p.startswith("HOOK_IN_TOP_ZONE") for p in probs), probs)


# ---- 5. 2.4 s shots ------------------------------------------------------------------------------------------------
class ShotLength(unittest.TestCase):
    def test_max_shot_is_2_4(self):
        self.assertEqual(assemble.MAX_SHOT_SEC, 2.4)
        shots = assemble.sub_shots((3.6, 7.6))
        self.assertEqual(len(shots), 2)
        self.assertTrue(all(s <= 2.4 + 1 / media.FPS for s in shots))


# ---- 6. speech starts LEAD_IN_SEC in -----------------------------------------------------------------------------------
class LeadingSilence(unittest.TestCase):
    def _speech_start(self, path):
        import soundfile as sf
        data, rate = sf.read(str(path))
        return int(np.argmax(np.abs(data) > 0.02)) / rate, len(data) / rate

    def test_leading_silence_is_trimmed(self):
        import soundfile as sf
        rate = 24000
        t = np.arange(int(rate * 1.0)) / rate
        data = np.concatenate([np.zeros(int(rate * 0.42)), 0.3 * np.sin(2 * np.pi * 220 * t)]).astype("float32")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "vo.wav"
            sf.write(str(p), data, rate)
            voice.trim_leading_silence(p)
            start, length = self._speech_start(p)
        self.assertAlmostEqual(start, voice.LEAD_IN_SEC, delta=0.01)  # whole-sentence Shorts: 0.15 s lead-in
        self.assertAlmostEqual(length, 1.0 + start, delta=0.01)

    def test_make_voice_trims(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(voice, "run"), \
                mock.patch.object(voice, "trim_leading_silence") as trim, \
                mock.patch.object(voice, "level_opening") as level:
            wav = voice.make_voice("It rains on the Sun.", Path(d), voice="am_adam", speed=1.0)
        trim.assert_called_once_with(wav)
        level.assert_called_once_with(wav)


if __name__ == "__main__":
    unittest.main()
