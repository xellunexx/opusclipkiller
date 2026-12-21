"""The drawn path: a film document is checked before any voice is made, compiled against the spoken words, drawn, and
an idea goes back to the writer with the check's problems until it passes."""
import copy
import json
import unittest
from pathlib import Path

from studio import gate
from studio.config import channel
from studio.drawn import make, writer
from studio.drawn.clock import Clock
from studio.drawn.spec import compile_film, load

BENCH = json.loads((Path(__file__).resolve().parents[1] / "studio/drawn/examples/hostile_worlds.json")
                   .read_text(encoding="utf-8"))


def spoken(narration: list[str], gap: float = 0.3) -> list[dict]:
    """Words as the aligner returns them, one every `gap` seconds."""
    words = " ".join(narration).split()
    return [{"word": w, "start": round(i * gap, 3), "end": round(i * gap + gap * 0.8, 3)} for i, w in enumerate(words)]


class Check(unittest.TestCase):
    def test_benchmark_passes(self):
        self.assertEqual(make.check(BENCH, None), [])

    def test_cue_never_said_is_named(self):
        doc = copy.deepcopy(BENCH)
        doc["film"]["scenes"][1]["items"][3]["at"] = "purple elephant"
        self.assertEqual(make.check(doc, None), ["CUE_NOT_SPOKEN: 'purple elephant' is not a phrase of the narration"])

    def test_item_missing_its_field_is_named(self):
        doc = copy.deepcopy(BENCH)
        del doc["film"]["scenes"][3]["items"][5]["lines"]  # the spa card
        probs = make.check(doc, None)
        self.assertEqual(len(probs), 1)
        self.assertIn("card needs ['lines']", probs[0])

    def test_numbers_are_proven_by_their_quotes(self):
        from studio import sources
        pages = {}
        for f in BENCH["facts"]:
            pages[f["url"]] = pages.get(f["url"], "") + "\n" + f["quote"]

        def fetch(url, drop=""):
            text = pages[url].replace(drop, "") if drop else pages[url]
            return sources.Page(url, url, "sha-" + url[-12:], "2026-12-19T00:00:00+00:00",
                                sources.extract_blocks(text, "text/plain"))

        self.assertEqual(make.check(BENCH, fetch), [])
        k78 = next(f for f in BENCH["facts"] if f["id"] == "k78")
        probs = make.check(BENCH, lambda url: fetch(url, drop=k78["quote"]))
        self.assertTrue(probs)
        self.assertTrue(all("k78" in p or "8.5" in p for p in probs), probs)


class Compile(unittest.TestCase):
    def test_every_cue_gets_a_time_in_order(self):
        comp = compile_film(load(BENCH["film"]), Clock(spoken(BENCH["narration"])))
        starts = [sh.start for sh in comp.shots]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(len(comp.shots), len(BENCH["film"]["scenes"]))
        self.assertIn("Why", " ".join(BENCH["surfaces"]["title"].split()))
        self.assertIn("1 YEAR = 8.5 HOURS ⏱️", comp.texts())

    def test_unspoken_cue_fails_with_its_place(self):
        film = copy.deepcopy(BENCH["film"])
        film["scenes"][2]["items"][0]["at"] = "never said"
        with self.assertRaisesRegex(ValueError, r"scene 2 item 0 \(body\)"):
            compile_film(load(film), Clock(spoken(BENCH["narration"])))


class Draw(unittest.TestCase):
    def test_a_frame_is_drawn_at_the_film_size(self):
        from studio.drawn.engine import render_frame
        comp = compile_film(load(BENCH["film"]), Clock(spoken(BENCH["narration"])))
        img = render_frame(comp, comp.shots[3].start + 1.0)
        self.assertEqual(img.shape, (1920, 1080, 4))
        self.assertGreater(float(img[..., :3].std()), 10.0)  # not a blank frame


class Layout(unittest.TestCase):
    def test_an_emoji_rests_inside_the_frame_and_below_the_title(self):
        """The cosmology film put a coffin over its Egypt title's sub line and a telescope half off the right edge."""
        from studio.drawn import engine
        comp = compile_film(load(BENCH["film"]), Clock(spoken(BENCH["narration"])))
        sh = next(s for s in comp.shots if s.scene.title and s.scene.title.sub)
        f = type("F", (), {"W": 1080, "H": 1920})()
        it = type("I", (), {"kind": "emoji", "x": 1075.0, "y": 120.0, "size": 220.0})()
        x, y = engine.rest(f, sh, it)
        self.assertLessEqual(x + 220 * 0.5, 1080)
        self.assertGreaterEqual(y - 220 * 0.5, engine.title_bottom(f, sh))
        body = type("I", (), {"kind": "body", "x": 1075.0, "y": 120.0, "size": 900.0})()
        self.assertEqual(engine.rest(f, sh, body), (1075.0, 120.0))  # a planet may bleed off the frame on purpose


class Captions(unittest.TestCase):
    def test_a_caption_never_splits_a_number_phrase(self):
        """The writer's coffee film passed its check, then failed import: the caption drew 'That was 13.8' and
        'billion years ago.' apart, so the screen showed a number nobody claimed."""
        from studio.drawn.clock import Clock
        ws = "That was 13.8 billion years ago. It holds at least 1200 times more.".split()
        sp = [{"word": w, "start": k * 0.3, "end": k * 0.3 + 0.25} for k, w in enumerate(ws)]
        sp[3]["start"] += 2.0  # a long pause before 'billion' must not split it either
        caps = [" ".join(ws[i] for i in idx) for _, _, idx in Clock(sp).chunks()]
        self.assertIn("That was 13.8 billion", caps)
        self.assertTrue(any(c.endswith("at least 1200") or c.startswith("at least 1200") for c in caps), caps)

    def test_the_check_reads_the_captions_the_import_will_draw(self):
        """Whatever the captions draw is checked before the voice is made, not first at import."""
        from unittest import mock

        from studio import sources
        from studio.drawn.clock import Clock
        doc = copy.deepcopy(BENCH)
        quote = "It is 4 billion years old."
        doc["narration"] = [quote]
        doc["film"]["scenes"] = [{"at": "It is", "items": []}]
        doc["thumb_at"] = "It is"
        doc.pop("rewards")  # the benchmark's map is for its own narration
        doc["facts"] = [{"id": "q", "url": "https://science.nasa.gov/x", "quote": quote}]
        doc["claims"] = [{"says": "4 billion", "fact": "q"}]
        page = sources.Page("u", "u", "sha", "2026-12-19T00:00:00+00:00", sources.extract_blocks(quote, "text/plain"))
        self.assertEqual(make.check(doc, lambda url: page), [])
        split = [(0.0, 0.5, [0, 1, 2]), (0.6, 1.0, [3, 4, 5])]  # 'It is 4' | 'billion years old.'
        with mock.patch.object(Clock, "chunks", lambda self, **k: split):
            probs = make.check(doc, lambda url: page)
        self.assertTrue(any(p.startswith("NUMBER_UNCLAIMED:'4'") for p in probs), probs)


class Glyphs(unittest.TestCase):
    def test_every_character_goes_to_a_font_that_has_it(self):
        """'ICE ➜ GAS 👀' drew ➜ as an empty box: it sits in an emoji block that the emoji font does not cover."""
        import skia
        from studio.drawn import kit
        for s in ("ICE ➜ GAS 👀", "1 YEAR = 8.5 HOURS ⏱️", "NASA: “trillions” → ✅", "Café ☕ ½ π"):
            for run, fam in kit.runs(s):
                tf = skia.Typeface.MakeFromName(fam, skia.FontStyle())
                missing = [c for c in run if not c.isspace() and not tf.unicharToGlyph(ord(c))]
                self.assertEqual(missing, [], (s, run, fam))
        self.assertEqual([f for _, f in kit.runs("ICE ➜ GAS 👀")],
                         ["Segoe UI", "Segoe UI Symbol", "Segoe UI", "Segoe UI Emoji"])


class Labels(unittest.TestCase):
    def test_a_long_source_label_stays_inside_the_frame(self):
        """The writer's coffee film drew 'Harvard CfA: “…”' wider than the frame and lost its 'H'."""
        import numpy as np
        import skia
        from studio.drawn import kit
        s = "Harvard CfA: “...the solar system's water therefore predates the Sun, and even the solar system”"
        surf = skia.Surface(1080, 400)
        c = surf.getCanvas()
        c.clear(skia.ColorBLACK)
        kit.pill(c, 540, 200, s, size=34, bg=(1, 1, 1))
        a = surf.makeImageSnapshot().toarray()
        lit = np.where(a[:, :, :3].max(axis=2).max(axis=0) > 128)[0]
        self.assertGreater(lit.min(), 20)
        self.assertLess(lit.max(), 1060)


class TextureCache(unittest.TestCase):
    def test_a_texture_file_appears_whole_and_leaves_no_temp(self):
        """Ten frame workers built the same new body at once and one read a half-written file (EOFError, first
        coffee build); a texture file now appears only when it is whole."""
        import tempfile

        import numpy as np
        from studio.drawn.bodies import _save_whole
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "inv-x.npy"
            a = np.arange(12, dtype=np.float16).reshape(2, 2, 3)
            _save_whole(p, a)
            _save_whole(p, a)  # a second worker arriving late replaces it with the same bytes
            self.assertTrue((np.load(p) == a).all())
            self.assertEqual(sorted(x.name for x in Path(d).iterdir()), ["inv-x.npy"])


class Length(unittest.TestCase):
    def test_the_length_is_measured_and_cut_until_it_fits(self):
        """The cosmology Short was asked for 67 s, written to an estimated 210 words, and ran 78.5 s."""
        asked = []
        lengths = {210: 78.5, 179: 69.0, 172: 66.6}

        def measure(d, w):
            return lengths[sum(len(b.split()) for b in d["narration"])]

        def doc_of(n):
            d = copy.deepcopy(BENCH)
            d["narration"] = [" ".join(["word"] * n)]
            return d

        def rewrite(instruction, d):
            asked.append(instruction)
            return doc_of(179 if len(asked) == 1 else 172)

        doc, dur = make.fit_length(doc_of(210), 67, Path("unused"), ch=None, rewrite=rewrite, log=lambda m: None,
                                   measure=measure)
        self.assertEqual(dur, 66.6)
        self.assertEqual(len(asked), 2)
        self.assertIn("about 179 words", asked[0])
        self.assertIn("Drop or trim", asked[0])

    def test_a_failed_rewrite_keeps_the_closest_good_document(self):
        def measure(d, w):
            return 50.0

        doc, dur = make.fit_length(copy.deepcopy(BENCH), 67, Path("unused"), ch=None, rewrite=lambda i, d: None,
                                   log=lambda m: None, measure=measure)
        self.assertEqual(dur, 50.0)
        self.assertEqual(doc["topic_key"], BENCH["topic_key"])


class WriterFromDoc(unittest.TestCase):
    def test_a_cut_starts_from_the_given_document(self):
        seen = []

        class Runner:
            def complete_json(self, prompt, *, system="", timeout_sec=0):
                seen.append(prompt)
                return copy.deepcopy(BENCH)

        res = writer.write("cut it to 41 seconds", runner=Runner(), domains={"nasa.gov": "NASA"}, fetch=None,
                           log=lambda m: None, base=BENCH)
        self.assertTrue(res["ok"], res.get("problems"))
        self.assertIn("START FROM THIS DOCUMENT", seen[0])
        self.assertIn(BENCH["narration"][0], seen[0])
        plain = []
        writer.write("x", runner=type("R", (), {"complete_json": lambda s, p, **k: plain.append(p) or copy.deepcopy(BENCH)})(),
                     domains={}, fetch=None, log=lambda m: None)
        self.assertNotIn("START FROM THIS DOCUMENT", plain[0])


class Writer(unittest.TestCase):
    def test_problems_go_back_until_the_document_passes(self):
        bad = copy.deepcopy(BENCH)
        bad["film"]["scenes"][0]["at"] = "not in the narration"
        prompts = []

        class Runner:
            def __init__(self):
                self.docs = [bad, copy.deepcopy(BENCH)]

            def complete_json(self, prompt, *, system="", timeout_sec=0):
                prompts.append((prompt, system))
                return self.docs.pop(0)

        res = writer.write("the hostile worlds", runner=Runner(), domains={"nasa.gov": "NASA"}, fetch=None, log=lambda m: None)
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["rounds"]), 2)
        self.assertIn("CUE_NOT_SPOKEN", prompts[1][0])
        self.assertIn("nasa.gov", prompts[0][1])
        self.assertIn("one film in five", prompts[0][1])

    def test_a_drifted_quote_gets_the_pages_own_sentence(self):
        from studio import sources
        real = "Kepler-78b is a planet that orbits its star every 8.5 hours."
        text = "Exoplanets are many. " + real + " It is very hot."

        def fetch(url):
            return sources.Page(url, url, "sha", "2026-12-19T00:00:00+00:00", sources.extract_blocks(text, "text/plain"))

        doc = {"facts": [{"id": "k", "url": "https://science.nasa.gov/k", "quote": "Kepler-78b orbits its star in 8.5 hours"}]}
        out = writer.page_hints(["QUOTE_NOT_ON_PAGE:k: the quote is not 1-3 whole sentences of x"], doc, fetch)
        self.assertEqual(out[1], f"  the page's closest sentence: {real!r}")

    def test_a_lower_bound_claimed_as_exact_says_what_is_missing(self):
        from studio import classroom, sources
        quote = "The disc contains at least 1200 times the amount of water in all Earth's oceans."

        def fetch(url):
            return sources.Page(url, url, "sha", "2026-12-19T00:00:00+00:00", sources.extract_blocks(quote, "text/plain"))

        doc = {"texts": ["That disc holds at least 1200 times the water in all Earth's oceans."],
               "facts": [{"id": "k", "url": "https://www.eso.org/x", "quote": quote}]}
        res = classroom.verify({**doc, "claims": [{"says": "1200", "fact": "k"}]}, fetch)
        self.assertEqual(len(res["problems"]), 1)
        self.assertIn('needs "over": true', res["problems"][0])
        res = classroom.verify({**doc, "claims": [{"says": "1200", "fact": "k", "over": True}]}, fetch)
        self.assertEqual(res["problems"], [])
        self.assertIn('"over": true', writer.RULES)

    def test_gives_up_after_its_rounds_with_the_last_problems(self):
        bad = copy.deepcopy(BENCH)
        bad["topic_key"] = "Bad Key"

        class Runner:
            def complete_json(self, prompt, *, system="", timeout_sec=0):
                return copy.deepcopy(bad)

        res = writer.write("x", runner=Runner(), domains={}, fetch=None, log=lambda m: None, rounds=2)
        self.assertFalse(res["ok"])
        self.assertEqual(len(res["rounds"]), 2)
        self.assertTrue(res["problems"][0].startswith("TOPIC_KEY"))

    def test_a_repair_that_makes_it_worse_keeps_the_better_round(self):
        one = copy.deepcopy(BENCH)
        one["topic_key"] = "Bad Key"
        worse = copy.deepcopy(one)
        worse["film"]["scenes"][0]["at"] = "never said"
        worse["film"]["scenes"][1]["at"] = "never said either"

        class Runner:
            docs = [one, worse]

            def complete_json(self, prompt, *, system="", timeout_sec=0):
                return self.docs.pop(0)

        res = writer.write("x", runner=Runner(), domains={}, fetch=None, log=lambda m: None, rounds=2)
        self.assertIs(res["doc"], one)
        self.assertEqual(len(res["problems"]), 1)


class Recipe(unittest.TestCase):
    def test_length_and_pacing_are_advice_truth_still_refuses(self):
        blocking, advice = gate.split(["NARRATION_LENGTH:70s", "SHOT_TOO_LONG:9s", "QUOTE_NOT_ON_PAGE:f1",
                                       "LOOP_FRAGMENT:end"])
        self.assertEqual(blocking, ["QUOTE_NOT_ON_PAGE:f1", "LOOP_FRAGMENT:end"])
        self.assertEqual(advice, ["NARRATION_LENGTH:70s", "SHOT_TOO_LONG:9s"])

    def test_channel_has_no_upload_count_frame(self):
        ch = channel("mode_b")
        self.assertEqual((ch.daily_cap, ch.min_gap_hours), (0, 0.0))
        self.assertIn("nih.gov", ch.source_domains)


class JoinedEmoji(unittest.TestCase):
    """The smell-of-space film (2026-12-20) drew an astronaut as a man, a joiner mark and a rocket side by side: an
    emoji made of several characters was drawn one character at a time."""
    JOINED = ("\U0001f468\u200d\U0001f680", "\U0001f9d1\u200d\U0001f3ed", "\U0001f937\u200d\u2642\ufe0f",
              "\u2764\ufe0f\u200d\U0001f525", "\U0001f469\U0001f3fd\u200d\U0001f52c", "\U0001f44d\U0001f3fd")

    def _pixels(self, draw, w=900, h=300):
        import skia
        surf = skia.Surface(w, h)
        surf.getCanvas().clear(skia.ColorBLACK)
        draw(surf.getCanvas())
        return surf.makeImageSnapshot().toarray()[:, :, :3].max(axis=2)

    def _span(self, draw):
        import numpy as np
        lit = np.where((self._pixels(draw) > 40).any(axis=0))[0]
        return int(lit.min()), int(lit.max())

    def test_a_joined_emoji_is_as_wide_as_one_emoji(self):
        from studio.drawn import kit
        one = kit.measure("\U0001f443", 100)
        for s in self.JOINED:
            self.assertAlmostEqual(kit.measure(s, 100), one, delta=one * 0.05, msg=ascii(s))
            self.assertEqual(len(kit.runs("by " + s + " now")), 3, ascii(s))

    def test_a_joined_emoji_is_drawn_as_one_picture_in_its_place(self):
        from studio.drawn import kit
        for s in self.JOINED:
            for kw in ({}, {"flip": True}, {"color": (1, 0.2, 0.2)}):
                left, right = self._span(lambda c: kit.emoji(c, s, 450, 150, 200, **kw))
                self.assertLess(right - left, 280, (ascii(s), kw))
                self.assertAlmostEqual((left + right) / 2, 450, delta=40, msg=(ascii(s), kw))
            left, right = self._span(lambda c: kit.text(c, s, 450, 200, 150))
            self.assertLess(right - left, 210, ascii(s))

    def test_a_joined_emoji_sits_at_the_height_of_any_other(self):
        import numpy as np
        from studio.drawn import kit
        def middle(s):
            lit = np.where((self._pixels(lambda c: kit.emoji(c, s, 450, 150, 160)) > 40).any(axis=1))[0]
            return (lit.min() + lit.max()) / 2
        self.assertAlmostEqual(middle(self.JOINED[0]), middle("\U0001f468"), delta=12)

    def test_a_joined_emoji_fades_like_any_other(self):
        from studio.drawn import kit
        def peak(a):
            return int(self._pixels(lambda c: kit.emoji(c, self.JOINED[0], 450, 150, 200, a=a)).max())
        self.assertGreater(peak(1.0), 200)
        self.assertLess(peak(0.25), 90)


if __name__ == "__main__":
    unittest.main()


class EmojiOptions(unittest.TestCase):
    """`flip` mirrors an emoji (a left hand from a right one); `color` recolours it, keeping its shading."""

    def _draw(self, **kw):
        import numpy as np
        import skia

        from studio.drawn.kit import emoji
        surf = skia.Surface(400, 400)
        c = surf.getCanvas()
        c.clear(skia.ColorBLACK)
        emoji(c, "🫴", 200, 200, 300, **kw)
        return np.asarray(surf.makeImageSnapshot().toarray(), dtype=float)[..., :3]  # BGRA -> first three

    def test_flip_mirrors_the_glyph(self):
        import numpy as np
        plain, flipped = self._draw(), self._draw(flip=True)
        self.assertGreater(np.abs(plain - plain[:, ::-1]).mean(), 5)        # the hand is not symmetric
        self.assertLess(np.abs(flipped - plain[:, ::-1]).mean(), 2)        # flipped = the mirror image

    def test_color_tints_by_brightness(self):
        ink = self._draw(color=(0.1, 0.3, 0.95))
        lit = ink.sum(axis=2) > 30
        self.assertGreater(lit.sum(), 1000)
        b, r = ink[..., 0][lit].mean(), ink[..., 2][lit].mean()   # skia snapshot is BGRA
        self.assertGreater(b, 3 * r)


class EmojiSpec(unittest.TestCase):
    def test_an_emoji_item_takes_flip(self):
        film = load({"format": "short_9x16", "scenes": [{"at": 0, "items": [
            {"kind": "emoji", "ch": "🫴", "flip": True, "color": [0.9, 0.1, 0.1]}]}]})
        self.assertTrue(film.scenes[0].items[0].flip)


class TextureCacheRace(unittest.TestCase):
    """Frame workers that create the same new texture at once crashed a render (2026-12-19, the vanishing-Sun Short:
    PermissionError in np.load while another worker swapped the file in; 72 of 400 calls in a 10-process repro)."""
    BODY = {"base": "rock", "colors": [[0.3, 0.2, 0.1], [0.6, 0.5, 0.4]], "seed": 424242, "clouds": 0.0}

    def test_every_body_in_a_film_is_found(self):
        from studio.drawn import bodies
        doc = {"scenes": [{"items": [{"kind": "body", "body": self.BODY},
                                     {"kind": "row", "cells": [{"body": "earth"}, {"ch": "🌍"}]}]}]}
        self.assertEqual(bodies.bodies_in(doc), [self.BODY, "earth"])

    def test_prewarm_makes_the_files_before_the_workers_start(self):
        import tempfile
        from unittest import mock

        from studio.drawn import bodies
        with tempfile.TemporaryDirectory() as d, mock.patch.object(bodies, "TEX", Path(d)):
            bodies._texture.cache_clear()
            bodies.prewarm({"scenes": [{"items": [{"kind": "body", "body": self.BODY}, {"kind": "body", "body": "no-such"}]}]})
            self.assertTrue((Path(d) / f"{bodies.key_of(self.BODY)}.npy").is_file())
        bodies._texture.cache_clear()

    def test_a_read_during_a_swap_is_retried(self):
        from unittest import mock

        import numpy as np

        from studio.drawn import bodies
        calls = []

        def flaky(p):
            calls.append(p)
            if len(calls) < 3:
                raise PermissionError(13, "Permission denied")
            return np.zeros((2, 2, 3), np.float16)

        with mock.patch.object(bodies.np, "load", flaky), mock.patch.object(bodies.time, "sleep", lambda s: None):
            self.assertEqual(bodies._load(Path("x.npy")).shape, (2, 2, 3))
        self.assertEqual(len(calls), 3)


class TextInItsBox(unittest.TestCase):
    """The simulation Short (2026-12-19): a card line ran past the card's edge under its own tick, and the closing
    question covered the last scene's title. Text is fitted to the room its box gives it, and the title gives way."""

    def _ink(self, draw, *, bg=(255, 255, 255)):
        import numpy as np
        import skia
        from studio.drawn.engine import Frame
        surf = skia.Surface(1080, 1920)
        c = surf.getCanvas()
        c.clear(skia.Color(*bg))
        draw(Frame(c, 1080, 1920, 0.0))
        return surf.makeImageSnapshot().toarray()[:, :, :3].astype(int)

    def test_a_long_card_line_stays_left_of_its_tick(self):
        import numpy as np
        from studio.drawn import engine
        from studio.drawn.spec import Cue, Item
        it = Item.model_validate({"kind": "card", "title": "Pick a future", "lines": [
            {"text": "\u201calmost certainly living in a computer simulation\u201d", "mark": "\u2705"}]})
        cue = Cue(it, 0.0, None, [5.0])  # the tick is not on yet: only the line's own ink is measured
        a = self._ink(lambda f: engine.k_card(f, cue, 540, 960, 1.0, 0, 1.0))
        dark = np.where((a.max(axis=2) < 120).any(axis=0))[0]
        self.assertLess(dark.max(), 540 + 1080 * 0.76 / 2 - 100)

    def test_a_long_row_label_stays_in_its_cell(self):
        import numpy as np
        from studio.drawn import engine
        from studio.drawn.spec import Cue, Item
        it = Item.model_validate({"kind": "row", "cells": [{"ch": "\U0001f9c0", "label": "Descendants don't bother"},
                                                           {"ch": "\U0001f9c0"}, {"ch": "\U0001f9c0"}, {"ch": "\U0001f9c0"}]})
        cue = Cue(it, -10.0, None, [])
        a = self._ink(lambda f: engine.k_row(f, cue, 540, 960, 1.0, 0, 1.0), bg=(0, 0, 0))
        band = a[960 + 70:960 + 130]  # the labels' line, under the emoji
        lit = np.where((band.max(axis=2) > 128).any(axis=0))[0]
        gap = min(320, 1080 * 0.86 / 4)
        left_cell_right_edge = 540 - 1.5 * gap + gap / 2
        self.assertLess(lit.max(), left_cell_right_edge)  # only the first cell has a label

    def test_the_closing_question_takes_the_title_band(self):
        from studio.drawn.engine import render_frame
        film = copy.deepcopy(BENCH["film"])
        film["scenes"][-1]["title"] = {"text": "YOUR MOVE", "sub": "A speck on a speck"}
        comp = compile_film(load(film), Clock(spoken(BENCH["narration"])))
        t = comp.end - 1.0
        band = slice(int(1920 * 0.078) + 70, int(1920 * 0.13) + 45)  # the title's line, below the pill; the scene's own label sits lower
        with_ask = render_frame(comp, t)[band, :, :3].astype(int)
        comp.film.ask = None
        without = render_frame(comp, t)[band, :, :3].astype(int)
        lit_with = int((with_ask.max(axis=2) > 200).sum())
        lit_without = int((without.max(axis=2) > 200).sum())
        self.assertGreater(lit_without, 2000)  # the title is there without a closing question
        self.assertLess(lit_with, lit_without * 0.15)
