"""A generated picture where the archive has none that fits (operator, 2026-12-18: "просто генерираме добра версия на
как би изглеждала подобна среда и точка"). Exoplanets have no photographs; the picture search spent hours and still
ended on shots that missed the sentence, which QC refused."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from studio import footage, generate, media, publish  # noqa: E402
from studio.ledger import Ledger  # noqa: E402

LINE = "On HD 189733b it rains glass, sideways."
SUBJECT = "hot Jupiter"


def png(path: Path, size=(768, 1344)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (20, 40, 90)).save(path)
    return path


class GenerateCachesByPrompt(unittest.TestCase):
    def test_one_paid_call_per_prompt_then_the_cached_file(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []

            def fake_run(cmd, **kw):
                calls.append((cmd, kw.get("input")))
                png(Path(cmd[cmd.index("--download") + 1]) / "abc_123.png")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            a = generate.generate("a prompt", Path(d), run=fake_run, cli="muapi")
            b = generate.generate("a prompt", Path(d), run=fake_run, cli="muapi")
            self.assertEqual(a, b)
            self.assertTrue(a.is_file())
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1], "a prompt")        # the prompt goes in on stdin, never as an argument
            self.assertNotIn("a prompt", calls[0][0])

    def test_the_prompt_names_the_subject_and_the_line_and_forbids_text(self):
        p = generate.prompt_for(LINE, SUBJECT)
        self.assertIn(LINE, p)
        self.assertIn(SUBJECT, p)
        self.assertIn("No text", p)


class PickShotGeneratesInsteadOfAMiss(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.ledger = Ledger(self.d / "l.sqlite3")
        self.miss = footage.Pick("nasa_images:PIA00255", "image", "u", 0.0, 3.0, "Venus", "sha", fit="no_match",
                                 local_path=str(png(self.d / "venus.png")))

    def tearDown(self):
        self.tmp.cleanup()

    def pick(self, *, gen_ok=True, gate="match"):
        used, counts = {"nasa_images:PIA00255"}, {"nasa_images:PIA00255": 1}

        def fake_gen(prompt, cache):
            if not gen_ok:
                raise RuntimeError("no credit")
            return png(cache / "generated" / "k1.png")

        with mock.patch.object(footage, "_cascade", return_value=(self.miss, SUBJECT)), \
                mock.patch.object(footage.generate, "generate", side_effect=fake_gen), \
                mock.patch.object(footage, "_frames_ok", return_value=(gate, [{"ok": True}], [b"band"])), \
                mock.patch.object(footage.media, "look_features", return_value=None):
            got, q = footage._pick_shot(SUBJECT, 3.0, ledger=self.ledger, used=used, log=lambda *_: None,
                                        asset_counts=counts, others=[], cache=self.d, rng=None, line=LINE,
                                        generate_missing=True)
        return got, q, used, counts

    def test_a_shot_off_the_line_is_replaced_by_a_generated_one(self):
        got, q, used, counts = self.pick()
        self.assertTrue(got.asset_key.startswith("generated:"))
        self.assertEqual((got.media_type, got.fit, got.provenance_badge), ("image", "match", generate.BADGE))
        self.assertEqual((got.src_w, got.src_h), (768, 1344))
        self.assertIn(got.asset_key, used)
        self.assertNotIn("nasa_images:PIA00255", used)     # the archive shot is free again
        self.assertNotIn("nasa_images:PIA00255", counts)
        self.assertEqual(q, SUBJECT)

    def test_when_generation_fails_the_archive_shot_stays(self):
        got, *_ = self.pick(gen_ok=False)
        self.assertEqual(got.asset_key, "nasa_images:PIA00255")

    def test_without_the_render_asking_nothing_is_generated(self):
        with mock.patch.object(footage, "_cascade", return_value=(self.miss, SUBJECT)), \
                mock.patch.object(footage.generate, "generate") as paid:
            got, _ = footage._pick_shot(SUBJECT, 3.0, ledger=self.ledger, used=set(), log=lambda *_: None,
                                        others=[], cache=self.d, rng=None, line=LINE)
        paid.assert_not_called()
        self.assertEqual(got.asset_key, "nasa_images:PIA00255")

    def test_generate_only_skips_the_archive_and_varies_the_view(self):
        prompts = []

        def fake_gen(prompt, cache):
            prompts.append(prompt)
            return png(cache / "generated" / f"k{len(prompts)}.png")

        used = set()
        with mock.patch.object(footage, "_cascade", side_effect=AssertionError("archive searched")), \
                mock.patch.object(footage.generate, "generate", side_effect=fake_gen), \
                mock.patch.object(footage, "_frames_ok", return_value=("match", [{"ok": True}], [b"band"])), \
                mock.patch.object(footage.media, "look_features", return_value=None):
            a, _ = footage._pick_shot(SUBJECT, 3.0, ledger=self.ledger, used=used, log=lambda *_: None,
                                      others=[], cache=self.d, rng=None, line=LINE, generate_only=True)
            b, _ = footage._pick_shot(SUBJECT, 3.0, ledger=self.ledger, used=used, log=lambda *_: None,
                                      others=[], cache=self.d, rng=None, line=LINE, generate_only=True)
        self.assertTrue(a.asset_key.startswith("generated:") and b.asset_key.startswith("generated:"))
        self.assertNotEqual(prompts[0], prompts[1])          # same line twice: two different views, two pictures
        self.assertEqual(used, {a.asset_key, b.asset_key})

    def test_a_generated_picture_the_gate_does_not_pass_is_not_used(self):
        got, *_ = self.pick(gate="refused")
        self.assertEqual(got.asset_key, "nasa_images:PIA00255")


class GeneratedStillsCarryTheBadge(unittest.TestCase):
    def test_the_still_renderer_draws_the_badge_only_when_asked(self):
        seen = []
        with mock.patch.object(media, "run", side_effect=lambda cmd, **kw: seen.append(" ".join(cmd))):
            media.render_image_segment(Path("a.png"), 2.0, Path("o.mp4"))
            media.render_image_segment(Path("a.png"), 2.0, Path("o.mp4"), badge=generate.BADGE)
        self.assertNotIn("drawtext", seen[0])
        self.assertIn("drawtext", seen[1])
        self.assertIn("IMPRESSION", seen[1])


class UploadSaysSynthetic(unittest.TestCase):
    def test_generated_shots_are_named_apart_from_nasa_footage(self):
        from tests.test_studio_publish import CH, expanded_doc
        receipt = {"beats": [{"asset_key": "nasa_images:GSFC_A", "title": "Sun clip"},
                             {"asset_key": "generated:k1", "title": "Artist's impression: hot Jupiter"}]}
        desc = publish.build_snippet(expanded_doc(), receipt, CH)["description"]
        footage_line = next(x for x in desc.splitlines() if x.startswith("Footage:"))
        self.assertNotIn("generated:", footage_line)
        self.assertIn("Artist's impressions generated with AI", desc)
        self.assertTrue(publish.has_generated(receipt))
        self.assertFalse(publish.has_generated({"beats": receipt["beats"][:1]}))


if __name__ == "__main__":
    unittest.main()
