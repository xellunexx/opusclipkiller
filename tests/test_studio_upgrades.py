"""Regression tests for the 9-repo deep audit upgrades in studio/."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import craft, hf, pronounce, publish, qc, scout  # noqa: E402
from test_studio_ladder import drawn_sprites, plan  # noqa: E402


class PronounceTests(unittest.TestCase):
    def test_say_plan_and_restore_words_preserve_written_symbols(self):
        text = "Compare Sgr A* at 100 km/s with TON 618."
        pl = pronounce.say_plan(text)
        self.assertIn("Sagittarius A star", pl["spoken"])
        self.assertIn("kilometers per second", pl["spoken"])
        self.assertIn("Ton six eighteen", pl["spoken"])

        spoken_toks = pl["spoken"].split()
        t = 0.0
        aligned = []
        for w in spoken_toks:
            aligned.append({"word": w, "start": round(t, 3), "end": round(t + 0.25, 3)})
            t += 0.28
        restored = pronounce.restore_words(aligned, pl)
        self.assertEqual([w["word"] for w in restored], text.split())
        self.assertTrue(all(a["start"] <= a["end"] <= b["start"] for a, b in zip(restored, restored[1:])))


class CraftAndTitleTests(unittest.TestCase):
    def test_craft_tells_prose_self_resolve_and_weakest_cap(self):
        fake = SimpleNamespace(
            title="THE INSANE BLACK HOLE SECRET",
            hook_text="A MASSIVE TRAP",
            beats=[
                SimpleNamespace(role="hook", text="Black holes bend light because gravity curves space."),
                SimpleNamespace(role="setup", text="No gravity. No mercy. Just darkness. Stars burn."),
                SimpleNamespace(role="mechanism", text="The horizon sits dark. The plasma spins fast. The photon ring glows."),
                SimpleNamespace(role="payoff", text="Gravity bends orbit light near galaxy starlight horizons with cosmic galaxy galaxy galaxy mass."),
            ],
        )
        ha = craft.hook_audit(fake)
        self.assertTrue(ha["beat1_self_resolves"])
        self.assertTrue(ha["ai_tells"]["no_no_just"])
        self.assertGreaterEqual(ha["prose_checks"]["max_opener_streak"], 3)
        self.assertIn("galaxy", ha["prose_checks"]["repeated_content_words"])

        combo = craft.combine({"score": 45.0, "lines": [], "weakest_pillar": "hook opens a question", "weakest_ratio": 0.2}, {"score": 45.0, "lines": []})
        self.assertEqual(combo["verdict"], "strong")

        lint = publish.lint_title("The Ultimate Truth About THIS GALAXY HORIZON NOW")
        self.assertFalse(lint["ok"])
        self.assertIn("ultimate", lint["vague_words"])
        self.assertEqual(len(lint["mobile_preview"]), 40)

    def test_title_advice_follows_the_operator_style(self):
        # operator 2026-12-18: curiosity, short familiar words, a little slang, 1-2 emojis, no dashes
        warn = lambda t: " ".join(publish.lint_title(t)["warnings"])
        self.assertIn("dash", warn("Earth vs the Sun — who wins 💀"))
        self.assertIn("dash", warn("Earth vs the Sun - who wins 💀"))
        self.assertNotIn("dash", warn("Sun-sized stars hit different 💀"))
        self.assertIn("no_emoji", warn("This Signal Still Has No Explanation"))
        self.assertIn("too_many_emoji", warn("This Signal Is Wild 📡🔮💀"))
        self.assertIn("long_words", warn("Unprecedented Magnetohydrodynamic Weirdness 💀"))
        clean = publish.lint_title("This crazy star is lying to you 💀")
        self.assertTrue(clean["ok"], clean["warnings"])


class QcAndHfTests(unittest.TestCase):
    def test_wcag_voice_word_audit_hud_layout_and_audio_env(self):
        self.assertGreaterEqual(qc.wcag_contrast((255, 255, 255), (4, 6, 14)), 19.0)
        self.assertLess(qc.wcag_contrast((60, 60, 60), (50, 50, 50)), 1.5)

        sr = 24000
        t = np.linspace(0, 1.5, int(1.5 * sr), endpoint=False)
        wav = np.zeros_like(t)
        wav[: int(0.4 * sr)] = 0.25 * np.sin(2 * np.pi * 220 * t[: int(0.4 * sr)])
        wav[int(1.0 * sr) : int(1.4 * sr)] = 0.02 * np.sin(2 * np.pi * 440 * t[int(1.0 * sr) : int(1.4 * sr)])

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "test.wav"
            sf.write(str(p), wav, sr, subtype="PCM_16")
            words = [
                {"word": "loud", "start": 0.05, "end": 0.35},
                {"word": "silent", "start": 0.55, "end": 0.85},
            ]
            va = qc.voice_word_audit(p, words, silence_dbfs=-45.0, max_jump_db=6.0)
            self.assertEqual(va["silent_word_count"], 1)
            self.assertEqual(va["silent_words"][0]["word"], "silent")

            # 2026-12-18 (real ladder render): the forced aligner gives a word it could not place a 20 ms span at the
            # edge of a pause. Such a span is no measurement: the word is heard over the room it can take (from the
            # word before to the word after). A word squeezed into true silence is still caught.
            squeezed = [{"word": "loud", "start": 0.05, "end": 0.15}, {"word": "a", "start": 0.48, "end": 0.50},
                        {"word": "next", "start": 1.0, "end": 1.4}]
            self.assertEqual(qc.voice_word_audit(p, squeezed, silence_dbfs=-45.0)["silent_word_count"], 0)
            dropped = [{"word": "loud", "start": 0.05, "end": 0.40}, {"word": "a", "start": 0.6, "end": 0.62},
                       {"word": "next", "start": 0.62, "end": 0.9}]
            self.assertEqual(qc.voice_word_audit(p, dropped, silence_dbfs=-45.0)["silent_word_count"], 2)

            env = hf._extract_audio_env(p, 45, fps=30)
            self.assertEqual(len(env["bass"]), 45)
            self.assertTrue(all(0.0 <= v <= 1.0 for v in env["bass"] + env["mid"] + env["high"]))

        scene, (tl, probs), _ = plan()
        self.assertFalse(probs)
        from studio.ladder import Painter
        painter = Painter(scene, tl, drawn_sprites(scene), hud_from=2.6)
        layout = qc.hud_layout_audit(painter)
        self.assertEqual(layout["hard_clip_count"], 0)
        self.assertEqual(layout["overlap_count"], 0)
        ruler_step = next(s for s in scene.steps if s.kind == "ruler")
        ruler_move = next(m for m in tl.moves if m["id"] == ruler_step.id)
        ruler_st = painter.state(ruler_move["end"] + 0.1)
        ruler_ops = [op for op in ruler_st.get("under", []) if op.get("op") == "text" and op.get("s") == ruler_step.label]
        self.assertTrue(ruler_ops and all(op["xy"][1] < 1040 for op in ruler_ops))


class ScoutExtensionsTests(unittest.TestCase):
    def test_fetch_science_rss_and_video_questions(self):
        rss_xml = b"""<?xml version="1.0"?><rss version="2.0"><channel>
          <item><title>How Big Can a Black Hole Grow Before Disappearing?</title>
          <description>NASA observations reveal supermassive galaxy cores.</description>
          <link>https://www.nasa.gov/example</link><pubDate>Tue, 15 Dec 2026 12:00:00 GMT</pubDate></item>
        </channel></rss>"""
        fake_resp = mock.MagicMock()
        fake_resp.read.return_value = rss_xml
        fake_resp.__enter__.return_value = fake_resp
        with mock.patch("urllib.request.urlopen", return_value=fake_resp):
            rows = scout.fetch_science_rss(("https://www.nasa.gov/news-release/feed/",), known_topics={"other-topic"})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["archetype"], "cosmic_paradox")
        self.assertGreater(rows[0]["format_fit"], 0.4)

        svc = mock.MagicMock()
        svc.commentThreads.return_value.list.return_value.execute.return_value = {
            "items": [
                {"snippet": {"topLevelComment": {"snippet": {"textDisplay": "Wait why does time slow down?", "likeCount": 42}}}},
                {"snippet": {"topLevelComment": {"snippet": {"textDisplay": "Nice video!", "likeCount": 100}}}},
            ]
        }
        qs = scout.fetch_video_questions(svc, "vid123")
        self.assertEqual(len(qs), 1)
        self.assertEqual(qs[0]["bucket"], "confusion")
        self.assertEqual(qs[0]["likes"], 42)


if __name__ == "__main__":
    unittest.main()
