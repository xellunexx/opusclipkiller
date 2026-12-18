"""Scale ladder v2 (docs/superpowers/specs/2026-12-17-scale-ladder-v2-design.md): figures down to the Planck length,
shown-only figures, the multiplier chip, 16 jumps, structures, silhouettes. Old ladders must not change."""

from __future__ import annotations

import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import ladder  # noqa: E402
from studio.ladder import parse_figure, unit_key  # noqa: E402
import test_studio_ladder as T  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from studio.script import SILHOUETTES, Script  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BASELINE = json.loads((ROOT / "tests" / "fixtures" / "ladder_v2" / "baseline.json").read_text(encoding="utf-8"))


def codes(probs: list[str]) -> set[str]:
    return {p.split(":", 1)[0] for p in probs}


class Figures(unittest.TestCase):
    """Task 1: scientific notation and the physical unit table."""

    def test_parse_scientific(self):
        for text, value in (("1.6 × 10^-35 meters", 1.6e-35), ("1.6 x 10-35 m", 1.6e-35),
                            ("1.6 × 10⁻³⁵ meters", 1.6e-35), ("1.6 × 10−35 m", 1.6e-35),
                            ("0.84 femtometers", 0.84)):
            with self.subTest(text):
                f = parse_figure(text)
                self.assertIsNotNone(f)
                self.assertTrue(math.isclose(f.value, value, rel_tol=1e-12), f.value)

    def test_scientific_number_keeps_the_quoted_text(self):
        self.assertEqual(parse_figure("1.6 × 10⁻³⁵ meters").number, "1.6 × 10⁻³⁵")

    def test_unit_table_to_km(self):
        for text, km in (("5 millimeters", 5e-6), ("3 meters", 3e-3), ("2 inches", 5.08e-5), ("1 mile", 1.609344),
                         ("1 AU", 149_597_870.7), ("1 light-year", 9.4607304725808e12),
                         ("1 parsec", 3.0856775814913673e13), ("100 nanometers", 1e-10), ("40 micrometers", 4e-8),
                         ("40 µm", 4e-8), ("6 feet", 1.8288e-3), ("2 yards", 1.8288e-3),
                         ("0.84 femtometers", 8.4e-19), ("1.6 × 10^-35 meters", 1.6e-38)):
            with self.subTest(text):
                f = parse_figure(text)
                self.assertIsNotNone(f)
                self.assertTrue(math.isclose(ladder.UNIT_KM[unit_key(f.unit)] * f.value, km, rel_tol=1e-9))

    def test_table_unit_needs_no_ruler(self):
        d = T.doc()
        T.rung(d, "lightyear").pop("defines")
        self.assertNotIn("LADDER_UNIT_UNDEFINED", codes(T.resolved(d)[1]))

    def test_unit_outside_the_table_still_needs_a_ruler(self):
        d = T.doc()
        T.rung(d, "lightyear").pop("defines")
        for f in d["facts"]:
            f["quote"] = f["quote"].replace("light-years", "furlongs")
        for b in d["beats"]:
            b["text"] = b["text"].replace("light-years", "furlongs")
        for r in d["ladder"]["rungs"]:
            r["figure"] = r["figure"].replace("light-years", "furlongs")
        self.assertIn("LADDER_UNIT_UNDEFINED", codes(T.resolved(d)[1]))

    def test_old_figures_parse_as_before(self):
        for text, value in (("12,756 kilometers", 12756.0), ("1.4 million kilometers", 1.4e6), ("11 times", 11.0)):
            self.assertEqual(parse_figure(text).value, value)

    def test_mass_still_cannot_size(self):
        self.assertNotIn(unit_key(parse_figure("36 billion solar masses").unit), ladder.UNIT_KM)


def ladder_doc(n: int, **extra) -> dict:
    """A ladder of n plain body rungs on the shipped script's first fact (the model checks shape, not truth)."""
    d = T.doc()
    r0 = d["ladder"]["rungs"][0]
    d["ladder"] = {"rungs": [{**r0, "id": f"r{k}"} for k in range(n)], **extra}
    return d


class Model(unittest.TestCase):
    """Task 2: Rung and Ladder fields."""

    def ok(self, d):
        Script.model_validate(d)

    def bad(self, d, word=""):
        with self.assertRaises(ValidationError) as cm:
            Script.model_validate(d)
        self.assertIn(word, str(cm.exception))

    def test_twenty_rungs_ok(self):
        self.ok(ladder_doc(20))
        self.bad(ladder_doc(21))

    def test_facts_24(self):
        d = T.doc()
        f0 = d["facts"][0]
        d["facts"] = [{**f0, "id": f"f{k}"} for k in range(24)]
        for r in d["ladder"]["rungs"]:
            r["fact"] = "f0"
        self.ok(d)
        d["facts"].append({**f0, "id": "f24"})
        self.bad(d)

    def test_structure_kind_and_grid_draw_validate(self):
        d = ladder_doc(10)
        d["ladder"]["rungs"][0]["draw"] = "grid"
        d["ladder"]["rungs"][9]["kind"] = "structure"
        for k, name in enumerate(SILHOUETTES, 1):
            d["ladder"]["rungs"][k]["draw"] = name
        self.ok(d)

    def test_dive_needs_grid_first(self):
        d = ladder_doc(5, opening="dive")
        self.bad(d, "dive")
        d["ladder"]["rungs"][0].update(draw="grid", on="floor")
        self.ok(d)
        d["ladder"]["rungs"][0].pop("on")
        self.bad(d, "dive")

    def test_inset_only_on_structure_or_galaxy(self):
        d = ladder_doc(5)
        d["ladder"]["rungs"][4].update(kind="structure", inset="PIA12345")
        self.ok(d)
        d["ladder"]["rungs"][3]["inset"] = "PIA12345"
        self.bad(d, "inset")


def unsay_sun(d: dict) -> None:
    """The sun rung's figure leaves the narration; its `on` word ("Sun") stays."""
    d["beats"][2]["text"] = d["beats"][2]["text"].replace("{q:sunw|1.4 million kilometers}", "huge")


class ShownOnly(unittest.TestCase):
    """Task 3: a figure may be shown, not spoken, when the rung has an `on` word."""

    def test_shown_only_with_on_passes(self):
        d = T.doc()
        unsay_sun(d)
        steps, probs = T.resolved(d)
        self.assertEqual(probs, [])
        sun = next(s for s in steps if s.id == "sun")
        self.assertTrue(sun.shown_only)
        self.assertEqual(sun.i_num, sun.i_on)

    def test_shown_only_without_on_fails(self):
        d = T.doc()
        unsay_sun(d)
        T.rung(d, "sun").pop("on")
        self.assertIn("LADDER_FIGURE_NOT_SPOKEN", codes(T.resolved(d)[1]))

    def test_unspoken_figure_not_in_quote_fails(self):
        d = T.doc()
        unsay_sun(d)
        T.rung(d, "sun")["figure"] = "1.5 million kilometers"
        self.assertIn("LADDER_FIGURE_NOT_IN_QUOTE", codes(T.resolved(d)[1]))

    def test_on_word_first_after_previous(self):
        d = T.doc()
        unsay_sun(d)
        d["beats"][0]["text"] = "Sun " + d["beats"][0]["text"]      # "Sun" now also opens the hook
        steps, probs = T.resolved(d)
        self.assertEqual(probs, [])
        by = {s.id: s for s in steps}
        prev = steps[[s.id for s in steps].index("sun") - 1]
        self.assertGreater(by["sun"].i_on, prev.i_num)
        self.assertGreater(by["sun"].i_on, 0)

    def test_on_order_enforced(self):
        d = T.doc()
        unsay_sun(d)
        T.rung(d, "sun")["on"] = "zoom"           # spoken only before the rung above the sun
        steps, probs = T.resolved(d)
        self.assertIn("LADDER_ON_WORD_NOT_SPOKEN_IN_ORDER", codes(probs))

    def test_shown_only_fact_counts_as_used(self):
        from studio import evidence
        d = T.doc()
        unsay_sun(d)
        s = Script.model_validate(d)
        used = evidence.facts_used(s)
        self.assertIn("sunw", used)


def v2_timeline(change):
    d = T.doc()
    change(d)
    steps, probs = T.resolved(d)
    assert not probs, probs
    scene = ladder.build_scene(steps)
    w = T.words(d)
    tl, tp = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1)
    assert not tp, tp
    return steps, tl


class Multiplier(unittest.TestCase):
    """Task 4: the ratio is always shown; the word stage is a smaller tag beside it (ethics, round 8)."""

    def test_multiplier_label(self):
        for r, text, tag in ((2, "×2", ""), (40.4, "×40", ""), (999, "×1,000", ""),
                             (1e3, "×1 THOUSAND", ""), (4.2e5, "×420 THOUSAND", ""),
                             (1e6, "×1 MILLION", "CANNOT FIT"), (3.3e9, "×3.3 BILLION", "CANNOT FIT"),
                             (1e12, "×12 ZEROES", "MAKES NO SENSE"), (5e17, "×17 ZEROES", "MAKES NO SENSE"),
                             (1e18, "×18 ZEROES", "NOT ENOUGH ZEROES"), (2e20, "×20 ZEROES", "NOT ENOUGH ZEROES")):
            with self.subTest(r):
                self.assertEqual(ladder.multiplier_label(r), (text, tag))

    def test_smaller_next_sized_rung_is_an_order_problem(self):
        S = ladder.Step
        mk = lambda i, kind, km: S(id=i, kind=kind, label=i.upper(), note="N", number="1 KM", km=km, unit="km",  # noqa: E731
                                   chip=None, i_num=0, i_on=0)
        probs = ladder.sized_order_problems([mk("a", "body", 10.0), mk("g", "galaxy", 1e18), mk("s", "structure", 1e17)])
        self.assertTrue(any(p.startswith("LADDER_NOT_BIGGER:s") for p in probs), probs)
        self.assertEqual(ladder.sized_order_problems([mk("a", "body", 10.0), mk("g", "galaxy", 1e18)]), [])

    def test_old_ladder_has_chips_not_mults(self):
        _, tl = v2_timeline(lambda d: None)
        self.assertEqual(tl.mults, [])
        self.assertTrue(tl.chips)

    def test_v2_ladder_has_mults_not_chips(self):
        steps, tl = v2_timeline(lambda d: T.rung(d, "earth").update(draw="ant"))
        self.assertEqual((tl.chips, tl.levels), ([], []))
        by = {s.id: s for s in steps}
        jup = next(m for m in tl.mults if m["id"] == "jupiter")
        self.assertEqual(jup["ratio"], ladder.multiplier_label(by["jupiter"].km / by["earth"].km)[0])
        self.assertNotIn("neptune", [m["id"] for m in tl.mults])      # an orbit is a distance, not a size

    def test_no_chip_after_grid_card(self):
        _, tl = v2_timeline(lambda d: T.rung(d, "earth").update(draw="grid"))
        self.assertNotIn("jupiter", [m["id"] for m in tl.mults])
        self.assertIn("sun", [m["id"] for m in tl.mults])

    def test_a_note_plays_on_each_new_word_stage(self):
        steps, tl = v2_timeline(lambda d: T.rung(d, "earth").update(draw="ant"))
        notes = [c for c in ladder.plan_cues(tl) if c.id.startswith("sfx_ladder_note")]
        stages = [m for k, m in enumerate(tl.mults) if m["stage"] > max([0] + [x["stage"] for x in tl.mults[:k]])]
        self.assertEqual(sorted(c.t for c in notes), sorted(m["t"] for m in stages))


def with_structure(d: dict, figure: str = "10 billion light-years", after_galaxy: bool = True,
                   quote: str = "The Giant Arc spans 10 billion light-years and holds 36 billion solar masses.") -> dict:
    """The shipped ladder plus one structure rung (a test fact; the gate checks shape and quote, not the world)."""
    d["facts"].append({"id": "arc", "quote": quote, "source_url": "https://science.nasa.gov/universe/galaxies/"})
    d["beats"][-1]["text"] += " Beyond it: {q:arc|" + quote.rstrip(".") + "}."
    r = {"id": "arc", "kind": "structure", "label": "Giant Arc", "fact": "arc", "figure": figure, "note": "a wall"}
    if after_galaxy:
        d["ladder"]["rungs"].append(r)
    else:
        d["ladder"]["rungs"].insert(-1, r)
    return d


class OrderAndSound(unittest.TestCase):
    """Task 5: 16 jumps, structures after the galaxy, the sound pack; old ladders unchanged."""

    def test_old_ladders_identical(self):
        snap = json.loads(json.dumps(BASELINE))
        voyager_is_refused_for_its_radius(self)
        for name, d in (("shipped", T.doc()),):
            with self.subTest(name):
                steps, probs = T.resolved(d)
                scene = ladder.build_scene(steps)
                w = T.words(d)
                tl, _ = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1)
                got = {"timeline": tl.to_json(), "cues": [[c.id, c.t, c.gain_db, c.why] for c in ladder.plan_cues(tl)]}
                got = json.loads(json.dumps(got, sort_keys=True))
                self.assertEqual(got["timeline"], snap[name]["timeline"])
                self.assertEqual(got["cues"], snap[name]["cues"])

    def test_sixteen_jumps(self):
        from studio import sfxsynth
        self.assertEqual(sfxsynth.LADDER_STEPS, 16)
        self.assertEqual(len(sfxsynth.LADDER_RISER_SEC), 16)
        self.assertEqual(len(sfxsynth.LADDER_SCALE), 16)

    def test_steps_1_8_tables_unchanged(self):
        from studio import sfxsynth
        self.assertEqual(sfxsynth.LADDER_RISER_SEC[:8], (1.1, 1.3, 1.5, 1.6, 1.9, 2.2, 2.6, 3.2))
        self.assertEqual(sfxsynth.LADDER_SCALE[:8], (0, 2, 4, 7, 9, 12, 14, 16))

    def test_structure_after_galaxy_ok(self):
        steps, probs = T.resolved(with_structure(T.doc()))
        self.assertEqual(probs, [])
        self.assertEqual(steps[-1].kind, "structure")

    def test_body_after_galaxy_fails(self):
        d = T.doc()
        r = d["ladder"]["rungs"]
        r.append(dict(r[0], id="late"))
        self.assertIn("LADDER_ORDER", codes(T.resolved(d)[1]))

    def test_mass_on_structure_fails(self):
        d = with_structure(T.doc(), figure="36 billion solar masses")
        self.assertIn("LADDER_UNIT_UNDEFINED", codes(T.resolved(d)[1]))

    def test_sound_pack_16_peaks(self):
        from studio import sfxsynth
        import numpy as np
        for k in range(1, 17):
            for tid in (sfxsynth.ladder_riser_id(k), sfxsynth.ladder_note_id(k)):
                with self.subTest(tid):
                    x = sfxsynth.render(tid)
                    peak = float(np.abs(x).max())
                    self.assertLess(peak, 1.0)
                    self.assertLessEqual(20 * math.log10(peak), -3.0 + 0.01)


class Deep70sLadder(unittest.TestCase):
    """Task 8: a deep_70s script may carry a ladder (spec C7); its own rules apply unchanged."""

    def test_deep70s_ladder_validates(self):
        from studio.script import validate
        d = json.loads((ROOT / "studio_data/research/clinic-2026-12-17/scripts/orion-moons-A.json").read_text(encoding="utf-8"))
        self.assertEqual(d.get("duration_mode"), "deep_70s")
        lad = T.doc()
        d["facts"] += [f for f in lad["facts"] if f["id"] not in {x["id"] for x in d["facts"]}]
        before = validate(Script.model_validate(d), expected_channel=d["channel"], kind="mode_b")
        d["ladder"] = lad["ladder"]
        after = validate(Script.model_validate(d), expected_channel=d["channel"], kind="mode_b")
        self.assertEqual(sorted(set(after) - set(before)), [])      # the ladder adds no deep_70s conflict


class Description(unittest.TestCase):
    """Task 9: one Sources line per page, so twenty rungs on a few pages fit the description (spec D1)."""

    def test_sources_grouped_by_url(self):
        from studio.evidence import source_lines
        u, v = "https://science.nasa.gov/a/", "https://science.nasa.gov/b/"
        facts = [{"page_quote": "A is 1 km.", "url": u}, {"page_quote": "B is 2 km.", "url": v},
                 {"page_quote": "C is 3 km.", "url": u}, {"page_quote": "D is 4 km.", "url": u}]
        self.assertEqual(source_lines(facts), [f'- "A is 1 km." / "C is 3 km." / "D is 4 km." {u}',
                                               f'- "B is 2 km." {v}'])

    def test_one_fact_per_url_is_unchanged(self):
        from studio.evidence import source_lines
        facts = [{"page_quote": "A is 1 km.", "url": "https://x.gov/a"}, {"page_quote": "B.", "url": "https://x.gov/b"}]
        self.assertEqual(source_lines(facts), ['- "A is 1 km." https://x.gov/a', '- "B." https://x.gov/b'])

    def test_description_over_limit_refused_not_cut(self):
        from studio import publish
        sys.path.insert(0, str(ROOT / "tests"))
        from test_studio_publish import CH
        ex = {"surfaces": {"title": "A fine title here", "description": "x" * 3000},
              "cli_lines": {"sources": ["- \"" + "q" * 300 + "\" https://x.gov/a"] * 8}}
        with self.assertRaises(ValueError) as cm:
            publish.build_snippet(ex, {"beats": [], "created_at": "2026-12-17"}, CH)
        self.assertTrue(str(cm.exception).startswith("DESCRIPTION_TOO_LONG"))


PLANCK_FACTS = {"planck": "The Planck length is about 1.6 × 10⁻³⁵ meters.",
                "proton": "A proton is about 0.84 femtometers across.",
                "ant": "This ant is about 5 millimeters long.",
                "adult": "An adult stands about 1.7 meters tall.",
                "earthw": "Earth is 12,756 kilometers wide.",
                "sunw2": "The Sun is 1.4 million kilometers wide.",
                "mw2": "Our galaxy spans 100,000 light-years.",
                "arc": "The Giant Arc spans 3.3 billion light-years."}


def planck_doc() -> dict:
    """A test ladder from the Planck grid to a structure: the dive opening, shown-only figures, two silhouettes. Its
    quotes are written here (the resolver checks shape and verbatim pieces, not the world)."""
    d = T.doc()
    url = d["facts"][0]["source_url"]
    d["facts"] = [{"id": k, "quote": q, "source_url": url} for k, q in PLANCK_FACTS.items()]
    texts = ["You would think the atom is the end. Look closer, all the way down to the floor.",
             "Now climb back up. First a proton. Then a tiny ant.", "And then you. Then planet Earth.",
             "Then the Sun.", "Then our whole galaxy.", "And the Giant Arc beyond it."]
    for b, text in zip(d["beats"], texts):
        b["text"] = text
    R = lambda i, kind, label, fact, fig, on, **k: {"id": i, "kind": kind, "label": label, "fact": fact,  # noqa: E731
                                                    "figure": fig, "note": label, "on": on, **k}
    d["ladder"] = {"opening": "dive", "rungs": [
        R("planck", "body", "Planck length", "planck", "1.6 × 10⁻³⁵ meters", "floor", draw="grid", tint="gold"),
        R("proton", "body", "Proton", "proton", "0.84 femtometers", "proton", tint="red"),
        R("ant", "body", "Ant", "ant", "5 millimeters", "ant", draw="ant", tint="grey"),
        R("adult", "body", "You", "adult", "1.7 meters", "you", draw="adult", tint="grey"),
        R("earth", "body", "Earth", "earthw", "12,756 kilometers", "Earth", tint="blue"),
        R("sun", "body", "Sun", "sunw2", "1.4 million kilometers", "Sun", draw="star", tint="gold"),
        R("galaxy", "galaxy", "Milky Way", "mw2", "100,000 light-years", "galaxy"),
        R("arc", "structure", "Giant Arc", "arc", "3.3 billion light-years", "Arc")]}
    return d


def planck_plan(sec: float = 0.35):
    d = planck_doc()
    steps, probs = T.resolved(d)
    assert not probs, probs
    scene = ladder.build_scene(steps)
    w = T.words(d, sec)
    tl, tp = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1)
    assert not tp, tp
    sprites, _, drawn = ladder.load_sprites(scene, ROOT / "studio_data" / "cache", skip_cpu_sprites=True)
    return scene, tl, ladder.Painter(scene, tl, sprites, hud_from=0.0), drawn


def numbers_in(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        yield float(v)
    elif isinstance(v, dict):
        for x in v.values():
            yield from numbers_in(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from numbers_in(x)


class Geometry(unittest.TestCase):
    """Task 6: one plane from the Planck length up (D4), silhouettes and the grid (C5), the painter's refusal."""

    @classmethod
    def setUpClass(cls):
        cls.scene, cls.tl, cls.painter, cls.drawn = planck_plan()

    def test_painter_refuses_v2(self):
        with self.assertRaises(ladder.LadderError) as cm:
            ladder.render(self.painter, ROOT / "never-written.mp4")
        self.assertTrue(str(cm.exception).startswith("LADDER_PAINTER_V2:"), str(cm.exception))
        self.assertFalse((ROOT / "never-written.mp4").exists())

    def test_planck_to_proton_geometry_finite(self):
        for k in range(0, self.tl.frames, 3):
            st = self.painter.state(k / ladder.FPS)
            bad = [x for x in numbers_in(st) if not math.isfinite(x)]
            self.assertEqual(bad, [], f"frame {k}")
        arrivals = [(self.tl.to_json()["dive"][1], self.scene.steps[0])] + [
            (m["end"], next(s for s in self.scene.steps if s.id == m["id"])) for m in self.tl.moves]
        for t, s in arrivals:
            if s.kind in ladder.SIZED:
                with self.subTest(s.id):
                    share = max(ladder.extent(s)) / self.painter.camera(t)[0]
                    self.assertGreaterEqual(share, 0.05)
                    self.assertLessEqual(share, 0.9)

    def test_tiny_rungs_keep_their_place(self):
        x = self.scene.x
        self.assertEqual(x["planck"], 0.0)
        gap = x["proton"] - x["planck"]
        self.assertTrue(math.isclose(gap, 1.6e-38 / 2 + 8.4e-19 / 2 + ladder.GAP_OF_NEXT * 8.4e-19, rel_tol=1e-9))

    def test_dive_starts_on_the_atom_and_lands_on_the_grid(self):
        dive = self.tl.to_json()["dive"]
        self.assertEqual(dive[0], 0.0)
        self.assertTrue(math.isclose(self.painter.camera(0.0)[0], ladder.ATOM_KM / ladder.ATOM_SHARE, rel_tol=1e-9))
        self.assertTrue(math.isclose(self.painter.camera(dive[1])[0], self.scene.views["planck"][0], rel_tol=1e-9))
        self.assertIn("dive", ladder.v2_features(self.scene.steps))

    def test_old_scene_positions_unchanged(self):
        voyager_is_refused_for_its_radius(self)
        for name, doc in (("shipped", T.doc()),):
            sc = ladder.build_scene(T.resolved(doc)[0])
            got = json.loads(json.dumps({"x": sc.x, "views": sc.views, "place": sc.place}))
            for key in ("x", "views", "place"):
                self.assertEqual(got[key], BASELINE[name][key], f"{name} {key}")

    def test_hf_scene_data_has_mults_and_silhouettes(self):
        from studio import hf
        m = hf.meta(self.painter, {}, None)
        self.assertEqual(sorted(m["silhouettes"]), ["adult", "ant"])
        self.assertNotIn("ant", [b["id"] for b in m["bodies"]])
        self.assertNotIn("planck", [b["id"] for b in m["bodies"]])
        mv = next(x for x in self.tl.mults if x["id"] == "ant")
        st = self.painter.state(mv["t"] + 0.2)
        self.assertIn(mv["ratio"], [o["s"] for o in st["hud"] if o["op"] == "text"])
        self.assertIn("ant", [o["name"] for o in st["under"] if o["op"] == "sil"])
        self.assertIn("ILLUSTRATION", [o["s"] for o in st["under"] + st["over"] if o["op"] == "text"])

    def test_dive_frames_show_the_atom_then_the_grid(self):
        first = self.painter.state(0.0)
        self.assertIn("ATOM", [o["s"] for o in first["under"] + first["over"] if o["op"] == "text"])
        landed = self.painter.state(self.tl.to_json()["dive"][1] + 0.1)
        # one soft glowing cell, no lattice: a lattice read as "space is pixels", an unproven idea (video specialist,
        # 2026-12-18; Hossenfelder 2013 on minimal-length models)
        self.assertEqual([o for o in landed["under"] if o["op"] == "line"], [])
        self.assertTrue(any(o["op"] == "oval" and o.get("glow") for o in landed["under"]))

    def test_silhouette_contrast(self):
        from studio.hook_audit import wcag_contrast_ratio
        hexc = lambda c: "#%02x%02x%02x" % tuple(c)  # noqa: E731
        for name, (light, _) in ladder.TINTS.items():
            with self.subTest(name):
                self.assertGreaterEqual(wcag_contrast_ratio(hexc(light), hexc(ladder.SKY_RGB)), 3.0)

    def test_silhouettes_are_credited_not_claimed(self):
        self.assertEqual(ladder.silhouette_credits(self.scene), ["Ant (Openclipart)", "You (Openclipart)"])
        self.assertNotIn("Ant", self.drawn)
        self.assertNotIn("You", self.drawn)
        for name in ("Planck Length", "Proton", "Atom", "Giant Arc", "Milky Way"):
            self.assertIn(name, self.drawn)

    def test_every_silhouette_file_has_a_shape(self):
        for name in SILHOUETTES:
            with self.subTest(name):
                a = ladder.silhouette_aspect(name)
                self.assertTrue(0.2 < a < 6.0, a)

    def test_description_names_silhouette_sources(self):
        from studio import publish
        from test_studio_publish import CH
        ex = {"surfaces": {"title": "A fine title here", "description": "About scale."}, "cli_lines": {}}
        rc = {"beats": [], "created_at": "2026-12-17",
              "ladder": {"drawn": ["Proton"], "silhouettes": ["Ant (Openclipart)"]}}
        desc = publish.build_snippet(ex, rc, CH)["description"]
        self.assertIn("Illustrations drawn by this channel: Proton.", desc)
        self.assertIn("Silhouettes (public domain, CC0): Ant (Openclipart).", desc)

    def test_description_credits_a_real_map_and_does_not_claim_drawing_it(self):
        from studio import publish
        from test_studio_publish import CH
        m = {"map": "sdss_equatorial"}
        steps, probs = T.resolved(real_script_with(laniakea=m, sloan=m))
        self.assertEqual(probs, [])
        scene = ladder.build_scene(steps)
        _, _, drawn = ladder.load_sprites(scene, ROOT / "studio_data" / "cache", skip_cpu_sprites=True)
        self.assertNotIn("Sloan Great Wall", drawn)
        credits = ladder.map_credits(scene)
        self.assertEqual(credits, [ladder.load_map("sdss_equatorial")["credit"]])
        ex = {"surfaces": {"title": "A fine title here", "description": "About scale."}, "cli_lines": {}}
        rc = {"beats": [], "created_at": "2026-12-18", "ladder": {"drawn": drawn, "maps": credits}}
        desc = publish.build_snippet(ex, rc, CH)["description"]
        self.assertIn(credits[0] + ".", desc)


VOYAGER_REFUSAL = ("LADDER_RADIUS_AS_WIDTH:rung[1]=moon:the quote gives '1,740 kilometers' as a radius; set "
                   "`measure: radius` so it is drawn twice as wide")


def voyager_is_refused_for_its_radius(case: unittest.TestCase) -> None:
    """2026-12-18: the voyager ladder drew the Moon from its quoted RADIUS as a width (half size), which is also why
    Pluto could follow it as 'bigger'. Its baseline encoded a false picture, so it stops being an unchanged-geometry
    sample and must stay refused until its script is fixed."""
    d = json.loads((ROOT / "studio_data/scripts/mode_b/2026-12-16-voyager-1-light-day-wall.json").read_text(
        encoding="utf-8"))
    case.assertEqual(T.resolved(d)[1], [VOYAGER_REFUSAL])


class BarePower(unittest.TestCase):
    def test_a_bare_power_of_ten_parses(self):
        self.assertAlmostEqual(ladder.parse_figure("10⁻³³ cm").value, 1e-33)
        self.assertAlmostEqual(ladder.parse_figure("10^-33 cm").value, 1e-33)

    def test_plain_digits_after_ten_are_not_a_power(self):
        self.assertEqual(ladder.parse_figure("1035 m").value, 1035.0)
        self.assertIsNone(ladder.parse_figure("10-35 m"))


class RenderFindings(unittest.TestCase):
    """Task 11 test render, 2026-12-18: what the frames showed (contact sheet + frames at 4/9.2/10.5/12/40/55 s)."""

    def test_tiny_scale_bar_has_no_caret(self):
        # frames 9.2-12 s showed "5 × 10^-36 M": the caret is code, not a number a viewer reads
        label = ladder.bar_label(1.6e-38 / 0.3 * 3, [])[1]
        self.assertNotIn("^", label)
        self.assertIn("10⁻", label)

    def test_v2_bar_counts_light_years(self):
        # frame 55 s showed "10,000,000,000 TRILLION KM": a v2 ladder has no ruler, so km was the only unit
        steps, probs = T.resolved(planck_doc())
        self.assertEqual(probs, [])
        sc = ladder.build_scene(steps)
        self.assertTrue(ladder.bar_label(1e19, sc.units)[1].endswith("LIGHT-YEARS"))

    def _texts(self, painter, t):
        st = painter.state(t)
        return [o["s"] for part in ("under", "over", "hud") for o in st[part] if o["op"] == "text"]

    def test_first_label_waits_for_the_dive(self):
        # frame 4 s showed "PLANCK LENGTH" over empty sky: the grid is not drawn until the dive lands
        painter = planck_plan_painter()
        self.assertNotIn("PLANCK LENGTH", self._texts(painter, 1.5))
        self.assertIn("PLANCK LENGTH", self._texts(painter, painter.tl.dive[1] + 0.5))

    def test_chip_and_figure_of_a_rung_change_together(self):
        # video specialist, 38.1-44.6 s: "×15 THOUSAND" sat over "100,000 LIGHT-YEARS / MILKY WAY" because the chip
        # fired on arrival and the figure waited for its spoken number
        d = planck_doc()
        d["beats"][5]["text"] = "And the Giant Arc beyond it, a chain of galaxies. It spans 3.3 billion light-years."
        T.rung(d, "arc")["on"] = "Arc"
        steps, probs = T.resolved(d)
        self.assertEqual(probs, [])
        w = T.words(d)
        tl, tp = ladder.build_timeline(ladder.build_scene(steps), w, w[-1]["end"] + 0.1)
        self.assertEqual(tp, [])
        num_t = {n["id"]: n["t"] for n in tl.numbers}
        for m in tl.mults:
            self.assertEqual(m["t"], num_t[m["id"]], m["id"])

    def test_small_galaxy_carries_no_illustration_tag(self):
        # frames 40/55 s: the tag of a galaxy a few pixels wide sat on top of YOU ARE HERE
        painter = planck_plan_painter()
        arc = next(m for m in painter.tl.moves if m["id"] == "arc")
        st = painter.state(arc["end"] + 0.5)
        gal_px = float(painter.galaxy.km) * W_over(painter, arc["end"] + 0.5)
        self.assertLess(gal_px, 220)
        tags = [o for o in st["under"] if o["op"] == "text" and o["s"] == "ILLUSTRATION"]
        here = [o for o in st["over"] if o["op"] == "text" and o["s"] == "YOU ARE HERE"]
        for tg in tags:
            for h in here:
                self.assertGreater(abs(tg["xy"][1] - h["xy"][1]) + abs(tg["xy"][0] - h["xy"][0]), 80)


def W_over(painter, t) -> float:
    """Pixels per km at time t."""
    return ladder.W_PX / painter.camera(t)[0]


def planck_plan_painter():
    return planck_plan()[2]


class Radius(unittest.TestCase):
    """A quoted radius is drawn as twice itself; a radius drawn as a width is refused (test render 2026-12-18: the
    proton's 'radius of about 0.84 femtometers' was drawn 0.84 fm wide, half its size)."""

    def _doc(self, quote: str, **rung):
        d = planck_doc()
        next(f for f in d["facts"] if f["id"] == "proton")["quote"] = quote
        T.rung(d, "proton").update(rung)
        return d

    def test_radius_drawn_twice_its_figure(self):
        steps, probs = T.resolved(self._doc("A proton has a radius of about 0.84 femtometers.", measure="radius"))
        self.assertEqual(probs, [])
        self.assertAlmostEqual(next(s for s in steps if s.id == "proton").km, 2 * 0.84e-18)

    def test_radius_as_width_refused(self):
        _, probs = T.resolved(self._doc("A proton has a radius of about 0.84 femtometers."))
        self.assertTrue(any(p.startswith("LADDER_RADIUS_AS_WIDTH:") for p in probs), probs)

    def test_radius_claimed_without_the_quote_saying_so_refused(self):
        _, probs = T.resolved(self._doc("A proton is about 0.84 femtometers across.", measure="radius"))
        self.assertTrue(any(p.startswith("LADDER_RADIUS_UNQUOTED:") for p in probs), probs)


class NoSpaceFigure(unittest.TestCase):
    """'0.5mm' is how sources write sizes too (CfA on the tardigrade, 2026-12-18); the figure reads like '0.5 mm'."""

    def test_unit_glued_to_number(self):
        f = ladder.parse_figure("0.5mm")
        self.assertIsNotNone(f)
        self.assertAlmostEqual(f.value, 0.5)
        self.assertEqual(f.unit, "mm")

    def test_a_bare_number_is_still_no_figure(self):
        self.assertIsNone(ladder.parse_figure("1035"))


class Jump(unittest.TestCase):
    """Operator 2026-12-18: proton → elephant and Sun → galaxy lost the eye. A step over ×1000 between neighbouring
    rungs is named in the check as advice (taste), never a refusal."""

    def test_big_jump_is_advice_not_refusal(self):
        from studio import gate
        d = planck_doc()
        steps, probs = T.resolved(d)
        self.assertEqual(probs, [])
        seen = [s for s in steps if s.kind != "fill"]
        jumps = [f"LADDER_JUMP:{b.id}" for a, b in zip(seen, seen[1:]) if b.km / a.km > ladder.JUMP_ADVICE]
        self.assertTrue(jumps)
        got = ladder.jump_advice(steps)
        self.assertEqual([g.split(":")[0] + ":" + g.split(":")[1] for g in got], jumps)
        blocking, advice = gate.split(got)
        self.assertEqual(blocking, [])
        self.assertEqual(advice, got)


class FlashSafety(unittest.TestCase):
    """First real render 2026-12-18: arrivals 0.7 s apart flashed 5 times a second (WCAG allows 3). A hit flashes only
    FLASH_MIN_GAP_SEC after the last hit that flashed; every hit still shakes."""

    def test_close_hits_do_not_all_flash(self):
        painter = planck_plan_painter()
        painter.hit_times = [0.0, 1.0, 1.5, 2.0, 2.3, 4.0]
        painter.flashing = ladder.flashing_hits(painter.hit_times)
        flashed = [h for h in painter.hit_times if painter.state(h + 0.01)["flash"] > ladder.FLASH_SOFT]
        self.assertEqual(flashed, [0.0, 1.5, 4.0])
        self.assertTrue(all(b - a >= ladder.FLASH_MIN_GAP_SEC for a, b in zip(flashed, flashed[1:])))

    def test_a_short_zoom_gets_only_a_soft_flash(self):
        """Render 3 (2026-12-18): a body that enters big during a 0.7 s zoom is itself a rise and a fall; with the hit
        flash that made 4 transitions in a second. A hit after a zoom shorter than FLASH_MIN_ZOOM_SEC flashes soft:
        under WCAG's 10 % swing on any renderer (CPU blends `flash` whole, hyperframes at 0.65)."""
        self.assertEqual(ladder.flashing_hits([0.0, 2.0, 4.0], [1.5, 0.7]), {0, 1})
        painter = planck_plan_painter()
        painter.hit_times = [0.0, 2.0, 4.0]
        painter.flashing = {0, 1}
        self.assertGreater(painter.state(2.01)["flash"], 0.3)
        soft = painter.state(4.0)["flash"]
        self.assertGreater(soft, 0.0)
        self.assertLessEqual(soft * 240, 0.10 * 255)


def real_painter(d: dict | None = None):
    """The 2026-12-18 real script (Planck → Sloan Great Wall), or `d`, on the real render's word clock."""
    d = d or json.loads((ROOT / "studio_data/scripts/mode_b/2026-12-18-planck-length-to-sloan-great-wall.json")
                        .read_text(encoding="utf-8"))
    steps, probs = T.resolved(d)
    assert probs == [], probs
    clock = json.loads((ROOT / "tests/fixtures/ladder_v2/planck_to_wall_words.json").read_text(encoding="utf-8"))
    scene = ladder.build_scene(steps)
    tl, tp = ladder.build_timeline(scene, clock["words"], clock["audio_len"])
    assert tp == [], tp
    sprites, _, _ = ladder.load_sprites(scene, ROOT / "studio_data" / "cache", skip_cpu_sprites=True)
    return ladder.Painter(scene, tl, sprites, hud_from=0.0), tl


class RealRenderFindings(unittest.TestCase):
    """From the first render of the real script (QC 2026-12-18): HUD_CLIP on YOU ARE HERE, HUD_OVERLAP of
    YOU ARE HERE with a cloud's label after the camera left it, LADDER_HOLD over the wall's 20 s story."""

    @classmethod
    def setUpClass(cls):
        cls.painter, cls.tl = real_painter()
        cls.times = [k * 0.25 for k in range(int(cls.tl.end / 0.25))]

    def test_you_are_here_stays_in_frame(self):
        for t in self.times:
            for o in self.painter.state(t)["over"]:
                if o["op"] == "text" and o["s"] == "YOU ARE HERE" and o["a"] > 20:
                    self.assertTrue(190 <= o["xy"][0] <= 890, (t, o["xy"]))

    def test_a_structure_is_named_only_when_it_is_in_frame(self):
        names = {s.label for s in self.painter.scene.steps if s.kind == "structure"}
        for t in self.times:
            for o in self.painter.state(t)["over"]:
                if o["op"] == "text" and o["s"] in names and o["a"] > 20:
                    self.assertTrue(0 <= o["xy"][0] <= ladder.W_PX, (t, o["s"], o["xy"]))

    def test_a_cloud_label_leaves_with_its_moment(self):
        lan = next(m for m in self.tl.moves if m["id"] == "laniakea")
        nxt = next(m for m in self.tl.moves if m["start"] > lan["end"])
        st = self.painter.state(nxt["end"] + 0.5)
        self.assertNotIn("LANIAKEA", [o["s"] for o in st["over"] + st["under"] if o["op"] == "text" and o["a"] > 20])

    def test_the_wall_lights_up_late_in_its_story(self):
        sloan = next(m for m in self.tl.moves if m["id"] == "sloan")
        end = self.tl.home[0] if self.tl.home else self.tl.back[0] if self.tl.back else self.tl.end   # story's end
        early = [o for o in self.painter.state(sloan["end"] + 0.5)["under"] if o["op"] == "map"][0]
        late = [o for o in self.painter.state(end - 0.5)["under"] if o["op"] == "map"][0]
        self.assertLess(early["lit"], 0.1)
        self.assertGreater(late["lit"], 0.9)


class GalaxyMap(unittest.TestCase):
    """Operator 2026-12-18: during a structure's story the galaxies become dots on a map and the wall builds out of
    them (the test render held one still picture for 22.5 s)."""

    def test_structure_story_builds_a_map(self):
        d = planck_doc()
        d["beats"][5]["text"] += " " + " ".join(["It was found in quasar light, and nobody expected it there."] * 4)
        steps, probs = T.resolved(d)
        self.assertEqual(probs, [])
        w = T.words(d)
        scene = ladder.build_scene(steps)
        tl, _ = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1)
        sprites, _, _ = ladder.load_sprites(scene, ROOT / "studio_data" / "cache", skip_cpu_sprites=True)
        painter = ladder.Painter(scene, tl, sprites, hud_from=0.0)
        arc = next(m for m in tl.moves if m["id"] == "arc")
        end = tl.back[0] if tl.back else tl.end
        shown = []
        for t in (arc["end"] + 0.5, (arc["end"] + end) / 2, end - 1.0):
            maps = [o for o in painter.state(t)["under"] if o["op"] == "map"]
            self.assertEqual(len(maps), 1, t)
            shown.append(maps[0]["shown"])
        self.assertEqual(shown, sorted(shown))
        self.assertGreater(shown[-1] - shown[0], 0.5)
        self.assertEqual([o for o in painter.state(arc["start"] - 0.5)["under"] if o["op"] == "map"], [])

    def test_a_cloud_is_dots_without_an_arc(self):
        """A group or supercluster is no wall: `draw: cloud` shows only the dots, from its zoom on."""
        d = planck_doc()
        T.rung(d, "arc")["draw"] = "cloud"
        steps, probs = T.resolved(d)
        self.assertEqual(probs, [])
        w = T.words(d)
        scene = ladder.build_scene(steps)
        tl, _ = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1)
        sprites, _, _ = ladder.load_sprites(scene, ROOT / "studio_data" / "cache", skip_cpu_sprites=True)
        painter = ladder.Painter(scene, tl, sprites, hud_from=0.0)
        arc = next(m for m in tl.moves if m["id"] == "arc")
        st = painter.state(arc["end"] + 0.3)
        maps = [o for o in st["under"] if o["op"] == "map"]
        self.assertEqual(len(maps), 1)
        self.assertFalse(maps[0]["wall"])
        self.assertEqual([o for o in st["under"] if o["op"] == "line" and o["rgba"][:3] == [150, 200, 255]], [])

    def test_cloud_only_on_a_structure(self):
        d = planck_doc()
        T.rung(d, "ant")["draw"] = "cloud"
        with self.assertRaises(Exception):
            T.resolved(d)


class Story(unittest.TestCase):
    """Task 7: the giants get story time; an inset picture goes through the rights gate; the hold limit stays."""

    def test_max_hold_unchanged(self):
        self.assertEqual(ladder.MAX_HOLD_SEC, 9.0)

    def test_story_hold_allowed(self):
        d = planck_doc()
        story = " ".join(["It was found in quasar light, and nobody expected it there."] * 4)
        d["beats"][5]["text"] += " " + story          # ~10 s of story after the structure lands
        steps, probs = T.resolved(d)
        self.assertEqual(probs, [])
        w = T.words(d)
        tl, tp = ladder.build_timeline(ladder.build_scene(steps), w, w[-1]["end"] + 0.1)
        self.assertEqual(tp, [])
        arc = next(m for m in tl.moves if m["id"] == "arc")
        self.assertGreaterEqual(tl.end - arc["end"], 10.0)

    def _inset_scene(self, cache: Path):
        d = planck_doc()
        d["beats"][5]["text"] += " " + " ".join(["It was found in quasar light, and nobody expected it there."] * 4)
        T.rung(d, "arc")["inset"] = "PIA12345"
        steps, probs = T.resolved(d)
        assert not probs, probs
        (cache / "ladder_PIA12345.json").write_text(json.dumps({"record": {"nasa_id": "PIA12345", "title": "Arc"},
                                                                 "url": "https://images-assets.nasa.gov/x.jpg"}),
                                                     encoding="utf-8")
        from PIL import Image
        Image.new("RGB", (64, 48), (40, 60, 90)).save(cache / "ladder_PIA12345.jpg")
        return d, ladder.build_scene(steps)

    def test_inset_fetched_through_rights(self):
        import tempfile
        from types import SimpleNamespace
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            _, scene = self._inset_scene(Path(tmp))
            refuse = SimpleNamespace(cleared=False, reason="not public domain")
            with mock.patch.object(ladder.rights, "assess_nasa_record", return_value=refuse):
                with self.assertRaises(ladder.LadderError) as cm:
                    ladder.load_sprites(scene, Path(tmp), skip_cpu_sprites=True)
            self.assertTrue(str(cm.exception).startswith("LADDER_PICTURE_RIGHTS:PIA12345"), str(cm.exception))

    def test_inset_shown_during_the_story(self):
        import tempfile
        from types import SimpleNamespace
        from unittest import mock
        from studio import hf
        with tempfile.TemporaryDirectory() as tmp:
            d, scene = self._inset_scene(Path(tmp))
            ok = SimpleNamespace(cleared=True, reason="")
            with mock.patch.object(ladder.rights, "assess_nasa_record", return_value=ok):
                sprites, photos, _ = ladder.load_sprites(scene, Path(tmp), skip_cpu_sprites=True)
            self.assertEqual([(ph["rung"], ph.get("inset")) for ph in photos], [("arc", True)])
            w = T.words(d)
            tl, _ = ladder.build_timeline(scene, w, w[-1]["end"] + 0.1)
            painter = ladder.Painter(scene, tl, sprites, hud_from=0.0)
            arc = next(m for m in tl.moves if m["id"] == "arc")
            mid = (arc["end"] + tl.end) / 2
            self.assertIn("arc", [o["name"] for o in painter.state(mid)["over"] if o["op"] == "img"])
            self.assertNotIn("img", [o["op"] for o in painter.state(arc["start"])["over"]])
            self.assertEqual(hf.meta(painter, {}, None, insets={"arc": "assets/inset_0.jpg"})["insets"],
                             {"arc": "assets/inset_0.jpg"})



REAL_SCRIPT = ROOT / "studio_data/scripts/mode_b/2026-12-18-planck-length-to-sloan-great-wall.json"


def real_script_with(**rung_fields):
    """The real script with fields set on rungs: real_script_with(sloan={"map": "x"})."""
    d = json.loads(REAL_SCRIPT.read_text(encoding="utf-8"))
    for r in d["ladder"]["rungs"]:
        r.update(rung_fields.get(r["id"], {}))
    return d


class RealMap(unittest.TestCase):
    """Operator 2026-12-18: the wall is drawn from real SDSS galaxies (the equatorial slice of Gott et al. 2005), not
    made-up dots. The map ships as a reduced file; a structure rung opts in with `map`."""

    def test_shipped_map_loads_sorted_and_turned(self):
        m = ladder.load_map("sdss_equatorial")
        pts = m["points"]
        self.assertLessEqual(len(pts), 20000)
        self.assertEqual([p[1] for p in pts], sorted(p[1] for p in pts))
        wall = [p for p in pts if p[2]]
        self.assertGreaterEqual(len(wall), 1000)
        self.assertTrue(all(215 <= p[1] <= 370 for p in wall))
        self.assertLess(abs(m["wall_center"][0]), 0.02)
        self.assertTrue(all(abs(p[0]) <= math.radians(75 / 2) + 0.15 for p in wall))   # 5 h of RA, turned to 0
        self.assertEqual(m["tag"], "SDSS DATA: EACH DOT A REAL GALAXY")

    def test_unknown_map_is_refused(self):
        _, probs = T.resolved(real_script_with(sloan={"map": "nope"}))
        self.assertTrue(any(p.startswith("LADDER_MAP_UNKNOWN:sloan:nope") for p in probs), probs)

    def test_map_only_on_a_structure(self):
        d = real_script_with(earth={"map": "sdss_equatorial"})
        with self.assertRaises(ValidationError):
            Script.model_validate(d)



class MappedWall(unittest.TestCase):
    """A structure with a real map stands where the map puts it (the paper: the wall at a median 310 Mpc, not where a
    side-by-side line-up drops it) and draws the map's galaxies, nearest first, with the map's own tag."""

    @classmethod
    def setUpClass(cls):
        m = {"map": "sdss_equatorial"}
        cls.painter, cls.tl = real_painter(real_script_with(laniakea=m, sloan=m))
        cls.sc = cls.painter.scene
        cls.ids = {s.id: s for s in cls.sc.steps}
        cls.map = ladder.load_map("sdss_equatorial")
        cls.times = [k * 0.25 for k in range(int(cls.tl.end * 4))]

    def test_wall_stands_at_its_data_distance(self):
        got = self.sc.x["sloan"] - self.sc.x[self.sc.anchor.id]
        want = self.map["wall_center"][1] * ladder.MPC_KM
        self.assertLess(abs(got - want) / want, 0.02)

    def test_cloud_is_centred_on_us(self):
        self.assertEqual(self.sc.x["laniakea"], self.sc.x[self.sc.anchor.id])

    def test_cloud_never_draws_beyond_its_radius(self):
        r = float(self.ids["laniakea"].km) / 2 / ladder.MPC_KM
        inside = sum(1 for q in self.map["points"] if q[1] <= r)
        seen = 0
        for t in self.times:
            for o in self.painter.state(t)["under"]:
                if o["op"] == "map" and not o["wall"]:
                    self.assertLessEqual(o["n"], inside)
                    seen += 1
        self.assertGreater(seen, 0)

    def test_wall_tag_is_the_data_tag(self):
        shown = 0
        for t in self.times:
            st = self.painter.state(t)
            ops = st["under"] + st["over"]
            if not any(o["op"] == "map" and o["wall"] and o["n"] > 2000 for o in ops):
                continue
            texts = [o["s"] for o in ops if o["op"] == "text"]
            self.assertIn(self.map["tag"], texts)
            self.assertFalse([s for s in texts if s.startswith("ILLUSTRATION")], (t, texts))
            self.assertFalse([o for o in ops if o["op"] == "line" and list(o.get("rgba", o.get("c", [])))[:3]
                              == [150, 200, 255]], t)
            shown += 1
        self.assertGreater(shown, 0)

    def test_meta_carries_the_map_turned_and_on_screen_axes(self):
        from studio import hf
        pts = hf.meta(self.painter, {}, None)["maps"]["sdss_equatorial"]
        self.assertEqual(len(pts), len(self.map["points"]))
        th, d, w = self.map["points"][-1]
        self.assertAlmostEqual(pts[-1][0], d * math.cos(th), delta=0.06)
        self.assertAlmostEqual(pts[-1][1], -d * math.sin(th), delta=0.06)
        self.assertEqual(pts[-1][2], w)



def real_with_home(word: str) -> dict:
    d = real_script_with()
    d["ladder"]["home_on"] = word
    return d


class GoingHome(unittest.TestCase):
    """Operator 2026-12-18: "And the ladder does not end" connected to nothing. With `home_on`, the camera turns back
    to YOU ARE HERE on that spoken word, then descends through the whole ladder to the first frame, closing the loop."""

    @classmethod
    def setUpClass(cls):
        cls.painter, cls.tl = real_painter(real_with_home("us."))

    def test_home_word_pans_to_you_are_here(self):
        w, cx, _ = self.painter.camera(self.tl.home[1])
        self.assertLess(abs(cx - self.painter.scene.x[self.painter.scene.anchor.id]), 0.05 * w)
        self.assertEqual(self.tl.here_at, self.tl.home[0])

    def test_descent_lands_on_the_first_frame(self):
        self.assertEqual(self.tl.back[0], self.tl.home_stops[-1]["end"] if self.tl.home_stops else self.tl.home[1])
        got, want = self.painter.camera(self.tl.back[1]), self.painter.first_view
        self.assertAlmostEqual(math.log10(got[0]), math.log10(want[0]), places=6)

    def test_the_descent_stops_on_the_rungs_it_names(self):
        stops = [("galaxy", "galaxy,"), ("sun", "star,"), ("earth", "world,"), ("helium", "atoms.")]
        d = real_with_home("us.")
        d["ladder"]["home_stops"] = [{"rung": r, "on": w} for r, w in stops]
        painter, tl = real_painter(d)
        self.assertEqual([m["id"] for m in tl.home_stops], [r for r, _ in stops])
        for m in tl.home_stops:
            got, want = painter.camera(m["end"]), painter.scene.views[m["id"]]
            self.assertAlmostEqual(math.log10(got[0]), math.log10(want[0]), places=4, msg=m["id"])
        self.assertEqual(tl.back[0], tl.home_stops[-1]["end"])

    def test_a_stop_must_be_smaller_than_the_one_before(self):
        d = real_with_home("us.")
        d["ladder"]["home_stops"] = [{"rung": "earth", "on": "galaxy,"}, {"rung": "sun", "on": "star,"}]
        _, probs = T.resolved(d)
        self.assertTrue(any(p.startswith("LADDER_HOME_STOP:sun") for p in probs), probs)
        d["ladder"]["home_stops"] = [{"rung": "nope", "on": "galaxy,"}]
        _, probs = T.resolved(d)
        self.assertTrue(any(p.startswith("LADDER_HOME_STOP:nope") for p in probs), probs)

    def test_the_map_stays_while_the_camera_turns_home(self):
        ops = self.painter.state(self.tl.home[1] + 0.1)["under"]
        self.assertTrue(any(o["op"] == "map" and o.get("pts") for o in ops))

    def test_each_stop_draws_its_rung_and_the_top_number_has_left(self):
        painter, tl = real_painter()      # the real script stops on galaxy, sun, earth and helium
        for m in tl.home_stops:
            st = painter.state(m["end"] + 0.05)
            drawn = {b["id"] for b in st["bodies"]} | ({"galaxy"} if st["galaxy"] else set())
            drawn |= {o.get("id") for o in st["under"] + st["over"] if o.get("id")}
            self.assertTrue(m["id"] in drawn or any(o["op"] == "text" and o["s"] == painter.scene.steps[
                [s.id for s in painter.scene.steps].index(m["id"])].label for o in st["over"]), (m["id"], drawn))
            big = [o["s"] for o in st["hud"] if o["op"] == "text"]
            self.assertNotIn("1.5 BILLION LIGHT YEARS", big, m["id"])

    def test_the_last_frame_is_the_first_frame(self):
        # render 2026-12-18 003230Z: helium's sphere and the line-up labels stayed over the opening picture
        painter, tl = real_painter()
        first, last = painter.state(0.0), painter.state(tl.back[1])
        ids = lambda st: sorted(b["id"] for b in st["bodies"] if b["a"] > 0.02 and b["d"] > 1)
        texts = lambda st: sorted(o["s"] for o in st["over"] + st["under"] if o["op"] == "text")
        self.assertEqual(ids(last), ids(first))
        self.assertEqual(texts(last), texts(first))

    def test_a_stop_labels_only_itself_and_the_stop_ahead(self):
        painter, tl = real_painter()
        m = tl.home_stops[2]                                # earth, on "world,"
        labels = {o["s"] for o in painter.state(m["end"] + 0.05)["over"] if o["op"] == "text"}
        names = {s.label.upper() for s in painter.scene.steps}
        self.assertLessEqual(labels & names, {"EARTH", "HELIUM ATOM"}, labels & names)

    # final review 2026-12-18
    def test_the_way_home_keeps_the_zoom_room_gate(self):
        steps, probs = T.resolved(real_with_home("us."))
        self.assertEqual(probs, [])
        clock = json.loads((ROOT / "tests/fixtures/ladder_v2/planck_to_wall_words.json").read_text(encoding="utf-8"))
        words = [dict(w) for w in clock["words"]]
        by = {s.id: s for s in steps}
        words[by["bacteria"].i_on]["start"] = words[by["helium"].i_on]["start"] + 0.05   # no room for bacteria's zoom
        tl, tp = ladder.build_timeline(ladder.build_scene(steps), words, clock["audio_len"])
        self.assertIsNone(tl)
        self.assertTrue(any(x.startswith("LADDER_NO_ROOM_FOR_ZOOM:bacteria") for x in tp), tp)

    def test_a_stop_must_be_a_drawn_rung(self):
        for rid in ("proxima", "light_year"):
            d = real_with_home("us.")
            d["ladder"]["home_stops"] = [{"rung": rid, "on": "galaxy,"}]
            _, probs = T.resolved(d)
            self.assertTrue(any(x.startswith(f"LADDER_HOME_STOP:{rid}") for x in probs), (rid, probs))

    def test_home_on_alone_closes_the_loop_without_a_dive(self):
        d = real_with_home("us.")
        d["ladder"]["home_stops"] = []
        d["ladder"].pop("opening", None)
        painter, tl = real_painter(d)
        first, last = painter.state(0.0), painter.state(tl.back[1])
        ids = lambda st: sorted(b["id"] for b in st["bodies"] if b["a"] > 0.02 and b["d"] > 1)
        self.assertEqual(ids(last), ids(first))

    def test_home_word_is_not_found_inside_the_top_figure(self):
        steps, probs = T.resolved(real_with_home("years"))
        top = steps[-1] if steps else None
        self.assertTrue(probs or top.home_i >= top.i_num + 4, (probs, top and (top.i_num, top.home_i)))

    def test_a_top_story_picture_leaves_when_the_camera_turns_home(self):
        d = real_with_home("us.")
        for r in d["ladder"]["rungs"]:
            if r["id"] == "sloan":
                r["inset"] = next(x["picture"] for x in d["ladder"]["rungs"] if x["id"] == "earth")
        painter, tl = real_painter(d)
        self.assertTrue(any(sid == "sloan" for sid, _, _ in painter.insets), painter.insets)
        for sid, t0, t1 in painter.insets:
            if sid == "sloan":
                self.assertLessEqual(t1, tl.home[0] + 1e-6)

    def test_home_word_must_be_spoken_after_the_top(self):
        for word in ("zebra", "Now"):
            _, probs = T.resolved(real_with_home(word))
            self.assertTrue(any(p.startswith("LADDER_HOME_WORD") for p in probs), (word, probs))


if __name__ == "__main__":
    unittest.main()
