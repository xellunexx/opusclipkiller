"""Zoom-out ladder (studio.ladder, script field `ladder`): figures, planning, geometry, timing, pictures, sound,
gates. No network and no voice: the narration is the shipped script with its quotes filled in, on made-up word times."""

from __future__ import annotations

import copy
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import audio, ladder, media, mixer, publish, qc, sfxsynth  # noqa: E402
from studio.script import Rung, Script, validate  # noqa: E402
from test_studio_publish import CH, expanded_doc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT / "studio_data" / "test_scripts" / "v2" / "zoom-out-earth-to-galaxy.json"
LY = 9.5e12


def doc() -> dict:
    return json.loads(SHIPPED.read_text(encoding="utf-8"))


def expansion(d: dict) -> SimpleNamespace:
    """What ladder.resolve reads of an expansion: each beat's spoken text (every {q:id|clause} is its clause)."""
    fill = lambda t: re.sub(r"\{q:[^|}]*\|([^}]*)\}", r"\1", t)  # noqa: E731
    return SimpleNamespace(surfaces={f"beat[{i}].text": fill(b["text"]) for i, b in enumerate(d["beats"], 1)})


def resolved(d: dict | None = None):
    d = d or doc()
    return ladder.resolve(Script.model_validate(d), expansion(d))


def words(d: dict, sec: float = 0.35) -> list[dict]:
    n = sum(len(v.split()) for v in expansion(d).surfaces.values())
    return [{"start": round(k * sec, 3), "end": round(k * sec + 0.8 * sec, 3)} for k in range(n)]


def plan(sec: float = 0.35):
    d = doc()
    steps, probs = resolved(d)
    assert not probs, probs
    scene = ladder.build_scene(steps)
    w = words(d, sec)
    return scene, ladder.build_timeline(scene, w, w[-1]["end"] + 0.1), w


def rung(d: dict, rid: str) -> dict:
    return next(r for r in d["ladder"]["rungs"] if r["id"] == rid)


class Figures(unittest.TestCase):
    def test_a_figure_is_a_number_a_scale_word_and_a_unit(self):
        for text, value, unit in (("12,756 kilometers", 12756.0, "km"), ("1.4 million kilometers", 1.4e6, "km"),
                                  ("9.5 trillion kilometers", 9.5e12, "km"), ("4.24 light-years", 4.24, "light-year"),
                                  ("100,000 light-years", 1e5, "light-year"), ("11 times", 11.0, "time"),
                                  ("1.3 million Earths", 1.3e6, "earth")):
            f = ladder.parse_figure(text)
            self.assertIsNotNone(f, text)
            self.assertAlmostEqual(f.value, value)
            self.assertEqual(ladder.unit_key(f.unit), unit)

    def test_text_without_a_number_and_a_unit_is_not_a_figure(self):
        for text in ("very far", "kilometers", "12,756", "about 12 kilometers", "1.4 million"):
            self.assertIsNone(ladder.parse_figure(text), text)

    def test_a_figure_inside_a_longer_number_is_not_in_the_quote(self):
        self.assertTrue(ladder._in_quote("4.5 billion kilometers", "It is 2.8 billion miles (4.5 billion kilometers) away."))
        self.assertFalse(ladder._in_quote("4.5 billion kilometers", "It is 14.5 billion kilometers away."))
        self.assertFalse(ladder._in_quote("4.5 billion kilometers", "It is 4.5 billion miles away."))


class Resolve(unittest.TestCase):
    def test_the_shipped_script_resolves_and_sizes_come_from_its_quotes(self):
        steps, probs = resolved()
        self.assertEqual(probs, [])
        km = {s.id: s.km for s in steps}
        self.assertEqual(km["earth"], 12756.0)
        self.assertAlmostEqual(km["jupiter"], 11 * 12756.0)          # "11 times" the body named by `of`
        self.assertAlmostEqual(km["sun"], 1.4e6)
        self.assertAlmostEqual(km["proxima"], 4.24 * LY)             # light-years, through the ruler that defines them
        self.assertAlmostEqual(km["galaxy"], 1e5 * LY)
        self.assertIsNone(km["pour"])
        self.assertEqual({s.id: s.number for s in steps}["jupiter"], "11x EARTH")
        self.assertEqual({s.id: s.number for s in steps}["sun"], "1.4 MILLION KM")
        self.assertEqual({s.id: s.chip for s in steps}["proxima"], "LIGHT-YEARS")

    def test_every_rung_is_spoken_in_order_and_the_on_word_comes_first(self):
        steps, _ = resolved()
        self.assertEqual([s.i_num for s in steps], sorted(s.i_num for s in steps))
        toks = ladder.narration_tokens(expansion(doc()), len(doc()["beats"]))
        by = {s.id: s for s in steps}
        self.assertEqual(toks[by["jupiter"].i_on], "Jupiter")
        self.assertLess(by["sun"].i_on, by["sun"].i_num)

    def problem(self, change, code: str):
        d = doc()
        change(d)
        steps, probs = resolved(d)
        self.assertEqual(steps, [])
        self.assertTrue(any(p.startswith(code) for p in probs), probs)

    def test_a_figure_that_is_not_in_its_fact_is_refused(self):
        self.problem(lambda d: rung(d, "sun").update(figure="1.5 million kilometers"), "LADDER_FIGURE_NOT_IN_QUOTE")

    def test_a_figure_the_voice_never_says_is_refused(self):
        def change(d):
            d["beats"][2]["text"] = d["beats"][2]["text"].replace("{q:sunw|1.4 million kilometers}", "It is huge")
            rung(d, "sun").pop("on")    # with an `on` word an unspoken figure is shown only (ladder v2)
        self.problem(change, "LADDER_FIGURE_NOT_SPOKEN")

    def test_rungs_out_of_spoken_order_are_refused(self):
        def change(d):
            r = d["ladder"]["rungs"]
            r[4], r[5] = r[5], r[4]
        self.problem(change, "LADDER_FIGURE_NOT_SPOKEN_IN_ORDER")

    def test_a_unit_no_ruler_defined_is_refused(self):
        # light-years are in ladder.UNIT_KM since v2, so this takes a unit outside the table
        def change(d):
            rung(d, "lightyear").pop("defines")
            for part in d["facts"] + d["beats"] + d["ladder"]["rungs"]:
                for k in ("quote", "text", "figure"):
                    if k in part:
                        part[k] = part[k].replace("light-years", "furlongs")
        self.problem(change, "LADDER_UNIT_UNDEFINED")

    def test_a_number_word_in_a_note_is_refused(self):
        self.problem(lambda d: rung(d, "lightyear").update(note="one light-year"), "LADDER_NUMBER_WORD")

    def test_an_unknown_fact_and_a_missing_of_are_refused(self):
        self.problem(lambda d: rung(d, "sun").update(fact="nope"), "LADDER_UNKNOWN_FACT")
        self.problem(lambda d: rung(d, "jupiter").pop("of"), "LADDER_RATIO")
        self.problem(lambda d: rung(d, "pour").pop("of"), "LADDER_FILL_NEEDS_OF")

    def test_the_ladder_starts_on_a_body_and_ends_on_the_galaxy(self):
        self.problem(lambda d: rung(d, "earth").update(kind="orbit"), "LADDER_FIRST_RUNG")
        self.problem(lambda d: rung(d, "proxima").update(kind="galaxy"), "LADDER_ORDER")

    def test_a_script_without_a_ladder_has_no_ladder_problems(self):
        d = doc()
        d.pop("ladder")
        self.assertEqual(resolved(d), ([], []))


class Schema(unittest.TestCase):
    def test_labels_and_notes_are_plain_words(self):
        ok = dict(id="a", kind="body", label="Earth", fact="f", figure="12 kilometers", note="edge to edge")
        Rung.model_validate(ok)
        for bad in ({"label": "Earth 2"}, {"note": "12 km"}, {"defines": "light-year!"}):
            with self.assertRaises(ValueError):
                Rung.model_validate({**ok, **bad})

    def test_rung_ids_are_unique(self):
        d = doc()
        d["ladder"]["rungs"][1]["id"] = "earth"
        with self.assertRaises(ValueError):
            Script.model_validate(d)

    def test_a_ladder_is_mode_b_only_and_the_beat_rules_stay_as_they_were(self):
        d = doc()
        s = Script.model_validate(d)
        self.assertIn("LADDER_IS_MODE_B_ONLY", validate(s, expected_channel="mode_b", kind="original"))
        self.assertNotIn("LADDER_IS_MODE_B_ONLY", validate(s, expected_channel="mode_b", kind="mode_b"))
        bare = copy.deepcopy(d)
        bare["beats"][0].pop("footage")           # every beat still names its subject, ladder or not
        with self.assertRaises(ValueError):
            Script.model_validate(bare)

    def test_a_ladder_and_a_compare_picture_exclude_each_other(self):
        d = doc()
        d["compare"] = {"small": "cube", "small_label": "Earth", "big": "mountain", "big_label": "Sun",
                        "figure": "{q:earth|12,756 kilometers}"}
        probs = validate(Script.model_validate(d), expected_channel="mode_b")
        self.assertTrue(any(p.startswith("LADDER_AND_COMPARE") for p in probs), probs)


class Geometry(unittest.TestCase):
    def setUp(self):
        self.steps, _ = resolved()
        self.scene = ladder.build_scene(self.steps)

    def test_bodies_stand_side_by_side_without_touching(self):
        b = self.scene.bodies
        for left, right in zip(b, b[1:]):
            gap = (self.scene.x[right.id] - right.km / 2) - (self.scene.x[left.id] + left.km / 2)
            self.assertGreater(gap, 0)
        self.assertEqual(self.scene.x[b[-1].id], 0.0)

    def test_a_body_view_shows_it_at_its_size_with_the_body_before_it_in_frame(self):
        b = self.scene.bodies
        for k, body in enumerate(b):
            width, cam, _ = self.scene.views[body.id]
            ppk = ladder.W_PX / width
            self.assertLessEqual(body.km * ppk, ladder.BODY_PX + 0.5)
            if k:
                left_edge = ladder.AX + (self.scene.x[b[k - 1].id] - b[k - 1].km / 2 - cam) * ppk
                right_edge = ladder.AX + (self.scene.x[body.id] + body.km / 2 - cam) * ppk
                self.assertGreaterEqual(left_edge, 0)
                self.assertLessEqual(right_edge, ladder.W_PX)

    def test_every_view_is_wider_than_the_one_before(self):
        widths = [self.scene.views[s.id][0] for s in self.steps if s.kind != "fill"]
        self.assertEqual(widths, sorted(widths))
        self.assertEqual(len(set(widths)), len(widths))

    def test_distances_are_true_to_the_figures(self):
        for sid, km in (("au", 150e6), ("neptune", 4.5e9), ("proxima", 4.24 * LY)):
            self.assertAlmostEqual(math.hypot(*self.scene.place[sid]) / km, 1.0)
        self.assertEqual(self.scene.units, [("LIGHT-YEAR", LY)])

    def test_the_scale_bar_is_round_and_changes_unit_once_a_ruler_defined_one(self):
        self.assertEqual(ladder.bar_label(22_000.0, []), (5000.0, "5,000 KM"))
        self.assertEqual(ladder.bar_label(2.4e6, []), (500000.0, "500,000 KM"))
        self.assertEqual(ladder.bar_label(5.4e8, [])[1], "100 MILLION KM")
        units = [("LIGHT-YEAR", LY)]
        self.assertEqual(ladder.bar_label(1.5e13, units)[1], "2 TRILLION KM")       # under half a light-year
        self.assertEqual(ladder.bar_label(4 * LY, units)[1], "1 LIGHT-YEAR")
        self.assertEqual(ladder.bar_label(1.4e5 * LY, units)[1], "20,000 LIGHT-YEARS")


class Timing(unittest.TestCase):
    def setUp(self):
        self.scene, (self.tl, self.probs), self.words = plan()

    def test_every_zoom_lands_on_its_spoken_word(self):
        self.assertEqual(self.probs, [])
        by = {s.id: s for s in self.scene.steps}
        self.assertEqual(len(self.tl.moves), 7)
        for m in self.tl.moves:
            self.assertAlmostEqual(m["end"], self.words[by[m["id"]].i_on]["start"], places=3)
            self.assertGreaterEqual(m["end"] - m["start"], ladder.SHORTEST_ZOOM_SEC)
        for a, b in zip(self.tl.moves, self.tl.moves[1:]):
            self.assertLess(a["end"], b["start"])

    def test_numbers_appear_on_their_words_and_levels_only_climb(self):
        by = {s.id: s for s in self.scene.steps}
        for n in self.tl.numbers:
            self.assertAlmostEqual(n["t"], self.words[by[n["id"]].i_num]["start"], places=3)
        self.assertEqual(self.tl.chips, ["THOUSAND", "MILLION", "BILLION", "TRILLION", "LIGHT-YEARS"])
        self.assertEqual([lv["level"] for lv in self.tl.levels], [0, 1, 2, 3, 4])
        self.assertEqual(self.tl.top_at, self.tl.numbers[-1]["t"])

    def test_the_fill_ends_on_its_number_and_the_unit_breaks_before_the_ruler(self):
        (f,) = self.tl.fills
        self.assertEqual((f["label"], f["count"], f["note"]), ("EARTHS", 1.3e6, "TO FILL THE SUN"))
        self.assertAlmostEqual(f["end"], next(n["t"] for n in self.tl.numbers if n["id"] == "pour"))
        ((g0, g1),) = self.tl.glitches
        ruler = next(m for m in self.tl.moves if m["id"] == "lightyear")
        self.assertLess(g1, ruler["start"])
        self.assertGreater(g0, next(m for m in self.tl.moves if m["id"] == "neptune")["end"])

    def test_the_loop_snaps_back_before_the_end(self):
        self.assertIsNotNone(self.tl.back)
        self.assertLess(self.tl.back[1], self.tl.end)
        self.assertGreater(self.tl.back[0], self.tl.hits[-1])

    def test_words_too_close_together_leave_no_room_for_a_zoom(self):
        _, (tl, probs), _ = plan(sec=0.02)
        self.assertIsNone(tl)
        self.assertTrue(all(p.startswith("LADDER_NO_ROOM_FOR_ZOOM") for p in probs) and probs, probs)

    def test_picture_events_cover_starts_arrivals_and_numbers(self):
        ev = self.tl.picture_events()
        self.assertEqual(ev, sorted(set(ev)))
        for m in self.tl.moves:
            self.assertIn(round(m["start"], 3), ev)
            self.assertIn(round(m["end"], 3), ev)
        json.dumps(self.tl.to_json())      # the receipt stores it


def drawn_sprites(scene) -> dict:
    """Sprites without the network: every body drawn here (the two photos of the shipped script included)."""
    out = {}
    for s in scene.steps:
        if s.kind == "body":
            out[s.id] = {"mips": ladder._mips(ladder.drawn_sprite(s.draw, s.tint, 128)), "fill": 1.0,
                         "dot": ladder.TINTS[s.tint][0], "drawn": True}
        elif s.kind == "galaxy":
            out[s.id] = {"image": ladder.galaxy_sprite(200), "drawn": True}
    return out


class Camera(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene, (cls.tl, _), _ = plan()
        cls.painter = ladder.Painter(cls.scene, cls.tl, drawn_sprites(cls.scene), hud_from=2.6)

    def test_it_arrives_on_each_view_and_only_pulls_back_until_the_loop(self):
        for m in self.tl.moves:
            w, x, y = self.painter.camera(m["end"])
            tw, tx, ty = self.scene.views[m["id"]]
            self.assertAlmostEqual(w / tw, 1.0, places=6)
            self.assertAlmostEqual(x, tx, delta=abs(tw) * 1e-6)
            self.assertAlmostEqual(y, ty, delta=abs(tw) * 1e-6)
        ts = np.arange(0.0, self.tl.back[0], 1 / ladder.FPS)
        widths = [self.painter.camera(float(t))[0] for t in ts]
        self.assertTrue(all(b >= a for a, b in zip(widths, widths[1:])))

    def test_the_view_never_jumps_between_two_frames(self):
        ts = np.arange(0.0, self.tl.back[0], 1 / ladder.FPS)
        logs = [math.log10(self.painter.camera(float(t))[0]) for t in ts]
        self.assertLess(max(b - a for a, b in zip(logs, logs[1:])), 0.25)    # under 0.25 of a decade per frame

    def test_the_last_frame_is_back_on_the_first_rung(self):
        w, x, _ = self.painter.camera(self.tl.end)
        first = self.scene.views[self.scene.steps[0].id]
        self.assertAlmostEqual(w / first[0], 1.0, places=2)
        self.assertAlmostEqual(x, first[1], delta=first[0] * 0.01)

    def test_a_frame_is_a_full_picture_and_the_number_is_drawn_after_the_hook(self):
        early, later = self.painter.frame(1.0), self.painter.frame(self.tl.numbers[0]["t"] + 0.5)
        self.assertEqual(later.size, (ladder.W_PX, ladder.H_PX))
        hud = (0, 330, ladder.W_PX, 580)      # the chips, the number and its note (the first body starts below)

        def gold(im) -> int:
            """Pixels in the number's colour (stars are white or blue, never this)."""
            a = np.asarray(im.crop(hud).convert("RGB")).astype(int)
            return int(((a[..., 0] > 200) & (a[..., 1] > 150) & (a[..., 2] < 90)).sum())

        self.assertEqual(gold(early), 0)
        self.assertGreater(gold(later), 2000)

    def test_render_writes_every_planned_frame(self):
        d = doc()
        steps, _ = resolved(d)
        scene = ladder.build_scene(steps)
        w = words(d, 0.35)
        tl, probs = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1)
        self.assertEqual(probs, [])
        tl.frames = 12                      # the first 0.4 s is enough to prove the pipe
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "video_noaudio.mp4"
            n = ladder.render(ladder.Painter(scene, tl, drawn_sprites(scene), hud_from=2.6), out)
            self.assertEqual(n, 12)
            self.assertEqual(media.frame_count(media.duration(out)), 12)
            checks = qc.ladder_checks(Path(tmp), out, 30, max_hold=ladder.MAX_HOLD_SEC)
            self.assertTrue(any(p.startswith("LADDER_FRAMES:12 rendered, 30 planned") for p in checks["problems"]))
            self.assertTrue(any(p.startswith("TRUE_PEAK") for p in checks["problems"]))   # no sound: fail closed


def disc_image(w: int, h: int, cx: float, cy: float, r: float, *, glow: float = 0.0, spike: bool = False) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.hypot(xx - cx, yy - cy)
    img = np.where(d <= r, 170.0 - 60.0 * (d / r) ** 2, 0.0)
    if glow:
        img = np.where(d > r, glow * np.exp(-(d - r) / (0.12 * r)), img)
    if spike:      # a prominence off the right edge
        img[(np.abs(yy - cy) < 0.03 * r) & (xx > cx + r) & (xx < cx + 1.2 * r)] = 150.0
    return np.clip(img, 0, 255).astype(np.uint8)


class Pictures(unittest.TestCase):
    def test_the_disc_of_a_picture_is_found(self):
        for kw in ({}, {"glow": 60.0}, {"spike": True}):
            info = ladder.find_disc(disc_image(640, 480, 330.0, 236.0, 150.0, **kw))
            self.assertAlmostEqual(info["r"] / 150.0, 1.0, delta=0.04, msg=str(kw))
            self.assertAlmostEqual(info["cx"], 330.0, delta=6.0, msg=str(kw))
            self.assertAlmostEqual(info["cy"], 236.0, delta=6.0, msg=str(kw))

    def test_a_picture_that_is_not_one_whole_disc_is_refused(self):
        flat = np.full((300, 300), 30, dtype=np.uint8)
        cut = disc_image(400, 400, 380.0, 200.0, 150.0)              # the disc runs off the right edge
        haze = (255 * np.exp(-((np.mgrid[0:300, 0:300][1] - 150) / 90.0) ** 2)).astype(np.uint8)   # no edge
        for img in (flat, cut, haze):
            with self.assertRaises(ladder.LadderError):
                ladder.find_disc(img)

    def test_a_photo_with_a_glow_keeps_it_and_a_bare_disc_is_cut_at_its_limb(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            for name, glow, fill in (("bare.png", 0.0, 1.0), ("corona.png", 90.0, 1 / 1.22)):
                g = disc_image(500, 500, 250.0, 250.0, 180.0, glow=glow)
                Image.fromarray(np.dstack([g, g, g])).save(Path(tmp) / name)
                im, got, _ = ladder.photo_sprite(Path(tmp) / name, size=128)
                self.assertAlmostEqual(got, fill, places=3, msg=name)
                self.assertEqual(im.getpixel((2, 2))[3], 0, name)          # the corner is clear
                self.assertEqual(im.getpixel((64, 64))[3], 255, name)

    def test_a_refused_picture_never_reaches_the_drawing(self):
        steps, _ = resolved()
        scene = ladder.build_scene(steps)
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            record = {"nasa_id": "GSFC_20171208_Archive_e001788", "title": "Blue Marble", "media_type": "image",
                      "center": "ZZZ"}                                # a centre the rights policy does not allow
            (cache / "ladder_GSFC_20171208_Archive_e001788.json").write_text(
                json.dumps({"record": record, "url": "https://example.invalid/x.jpg"}), encoding="utf-8")
            (cache / "ladder_GSFC_20171208_Archive_e001788.jpg").write_bytes(b"not read: rights come first")
            with self.assertRaises(ladder.LadderError) as cm:
                ladder.load_sprites(scene, cache)
            self.assertIn("LADDER_PICTURE_RIGHTS", str(cm.exception))

    def test_drawn_objects_are_listed_for_the_credits(self):
        steps, _ = resolved()
        for s in steps:
            s.picture = None                # no network in a test: every body is drawn
        _, photos, drawn = ladder.load_sprites(ladder.build_scene(steps), Path("unused"))
        self.assertEqual(photos, [])
        self.assertEqual(drawn, ["Earth", "Jupiter", "The Sun", "Milky Way"])
        sn = publish.build_snippet(expanded_doc(), {"beats": [], "ladder": {"drawn": ["Jupiter", "Milky Way"]}}, CH)
        self.assertIn("Illustrations drawn by this channel: Jupiter, Milky Way.", sn["description"])
        self.assertNotIn("Illustrations", publish.build_snippet(expanded_doc(), {"beats": []}, CH)["description"])


class Sound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, (cls.tl, _), _ = plan()
        cls.cues = ladder.plan_cues(cls.tl)

    def test_every_build_up_ends_on_its_jump_and_gets_louder(self):
        risers = [c for c in self.cues if c.id.startswith("sfx_ladder_riser_")]
        self.assertEqual([c.id for c in risers], [sfxsynth.ladder_riser_id(k) for k in range(1, 8)])
        for k, (c, hit) in enumerate(zip(risers, self.tl.hits)):
            self.assertAlmostEqual(c.t + sfxsynth.LADDER_RISER_SEC[k], hit, places=2)
        gains = [c.gain_db for c in risers]
        self.assertEqual(gains, sorted(gains))
        self.assertGreater(gains[-1], gains[0])

    def test_every_jump_is_hit_harder_than_the_last(self):
        drops = [c for c in self.cues if c.id == "sfx_sub_drop" and c.why.startswith("hit of jump")]
        self.assertEqual([round(c.t, 2) for c in drops], [round(h, 2) for h in self.tl.hits])
        gains = [c.gain_db for c in drops]
        self.assertEqual(gains, sorted(gains))
        self.assertEqual(len(set(gains)), len(gains))

    def test_each_new_magnitude_strikes_the_next_note_up(self):
        notes = [c for c in self.cues if c.id.startswith("sfx_ladder_note_")]
        self.assertEqual([c.id for c in notes], [sfxsynth.ladder_note_id(k) for k in range(1, 7)])
        self.assertEqual([round(c.t, 3) for c in notes[:5]], [lv["t"] for lv in self.tl.levels])
        self.assertAlmostEqual(notes[-1].t, self.tl.top_at, places=3)

    def test_the_count_ends_on_its_number_and_frame_0_is_hit(self):
        (roll,) = [c for c in self.cues if c.id == "sfx_ladder_count"]
        self.assertAlmostEqual(roll.t + sfxsynth.LADDER_COUNT_SEC, self.tl.fills[0]["end"], places=2)
        self.assertEqual((self.cues[0].id, self.cues[0].t), ("sfx_sub_drop", 0.02))
        self.assertEqual([c.t for c in self.cues], sorted(c.t for c in self.cues))

    def test_every_cue_is_a_registered_effect_of_the_shipped_library(self):
        for tid in sorted({c.id for c in self.cues}):
            tr = audio.get_track(tid)                # raises RightsError when the id or its hash is not registered
            self.assertEqual((tr.kind, tr.license), ("sfx", "CC0"), tid)
        self.assertTrue(all(isinstance(c, mixer.Cue) for c in self.cues))

    def test_the_pack_sounds_are_what_the_planner_assumes(self):
        for k in range(1, sfxsynth.LADDER_STEPS + 1):
            self.assertAlmostEqual(len(sfxsynth.render(sfxsynth.ladder_riser_id(k))) / sfxsynth.SR,
                                   sfxsynth.LADDER_RISER_SEC[k - 1], places=3)
        for part in (sfxsynth.LADDER_RISER_SEC[:8], sfxsynth.LADDER_RISER_SEC[8:]):   # v2 climb restarts short
            self.assertEqual(list(part), sorted(part))
        self.assertEqual(list(sfxsynth.LADDER_SCALE), sorted(set(sfxsynth.LADDER_SCALE)))
        self.assertAlmostEqual(len(sfxsynth.render("sfx_ladder_count")) / sfxsynth.SR, sfxsynth.LADDER_COUNT_SEC,
                               places=3)

        def lowest_tone(step: int) -> float:
            """The lowest tone in a rendered note: the first frequency at a quarter of the spectrum's peak."""
            x = sfxsynth.render(sfxsynth.ladder_note_id(step))[:, 0]
            spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
            freqs = np.fft.rfftfreq(len(x), 1 / sfxsynth.SR)
            return float(freqs[np.argmax(spec >= 0.25 * spec.max())])

        tones = [lowest_tone(k) for k in range(1, sfxsynth.LADDER_STEPS + 1)]
        for tone, semitones in zip(tones, sfxsynth.LADDER_SCALE):      # an octave under the note of that step
            self.assertAlmostEqual(tone / (98.0 * 2 ** (semitones / 12)), 1.0, delta=0.02)
        self.assertEqual(tones, sorted(set(tones)))


class Wiring(unittest.TestCase):
    def test_the_render_command_uses_the_ladder_and_its_own_gate(self):
        src = (ROOT / "studio" / "cli.py").read_text(encoding="utf-8")
        for piece in ("ladder.resolve(script, ex)", "ladder.build_timeline(scene, cap_words, audio_len",
                      "ladder.plan_cues(timeline) if rungs", "qc.ladder_checks(work, final, timeline.frames",
                      'receipt["ladder"] = ladder_info', "problems += ladder.problems(script, ex)"):
            self.assertIn(piece, src)


if __name__ == "__main__":
    unittest.main()
