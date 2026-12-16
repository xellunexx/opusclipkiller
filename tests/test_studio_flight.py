"""studio.flight: the script's scenes are checked and timed, the route is the real one, the picture follows it."""
from __future__ import annotations

import unittest
from types import SimpleNamespace as NS

import numpy as np

from studio import flight
from studio.script import Flight, FlightScene

BEATS = ["It went quiet.", "It left home. Yet we heard it.", "It was silent in 1981 and 2023.", "Nobody knows why"]
QUOTE = "Twice before, in 1981 and 2023, it stopped sending data."


def script(scenes, **kw):
    return NS(flight=Flight(craft="voyager-1", scenes=scenes), facts=[NS(id="old", quote=QUOTE)],
              beats=[NS(text=b) for b in BEATS], ladder=None, compare=None, **kw)


EX = NS(surfaces={f"beat[{i + 1}].text": b for i, b in enumerate(BEATS)})
GOOD = [{"kind": "silence", "beat": 1}, {"kind": "route", "beat": 2}, {"kind": "signal", "beat": 2, "on": "yet"},
        {"kind": "history", "beat": 3, "fact": "old", "years": ["1981", "2023"]}, {"kind": "silence", "beat": 4}]


def words(step=1.0):
    n = sum(len(b.split()) for b in BEATS)
    return [{"start": k * step, "end": k * step + 0.3} for k in range(n)], n * step


class ScriptScenes(unittest.TestCase):
    def codes(self, scenes):
        return [p.split(":")[0] for p in flight.resolve(script(scenes), EX)[1]]

    def test_a_good_flight_has_no_problems_and_starts_on_its_words(self):
        scenes, probs = flight.resolve(script(GOOD), EX)
        self.assertEqual(probs, [])
        self.assertEqual([s.i_on for s in scenes], [0, 3, 6, 10, 17])
        self.assertEqual(scenes[3].years, (("1981", 14), ("2023", 16)))
        self.assertTrue(scenes[-1].last)

    def test_no_flight_is_no_problem(self):
        self.assertEqual(flight.resolve(NS(), EX), ([], []))

    def test_a_word_nobody_says_is_refused(self):
        self.assertIn("FLIGHT_ON", self.codes([*GOOD[:2], {"kind": "signal", "beat": 2, "on": "tomorrow"}, *GOOD[3:]]))

    def test_a_year_needs_the_quote_and_the_voice(self):
        self.assertIn("FLIGHT_YEAR", self.codes([*GOOD[:3], {**GOOD[3], "years": ["1990"]}, GOOD[4]]))
        self.assertIn("FLIGHT_YEAR", self.codes([GOOD[0], {**GOOD[3], "beat": 2}, GOOD[3], GOOD[4]]))

    def test_a_number_word_cannot_reach_the_screen_as_a_label(self):
        self.assertIn("FLIGHT_NUMBER_WORD", self.codes([*GOOD[:3], {"kind": "relay", "beat": 3, "labels": ["Ten days"]},
                                                       GOOD[4]]))

    def test_scenes_keep_their_order_and_begin_with_the_video(self):
        self.assertIn("FLIGHT_ORDER", self.codes([GOOD[1], GOOD[0], *GOOD[3:]]))

    def test_years_belong_to_history_only(self):
        with self.assertRaises(ValueError):
            FlightScene(kind="route", beat=1, fact="old", years=["1981"])
        with self.assertRaises(ValueError):
            FlightScene(kind="history", beat=1)

    def test_a_beat_that_is_not_there_is_refused(self):
        self.assertIn("FLIGHT_BEAT", self.codes([*GOOD[:4], {"kind": "silence", "beat": 9}]))


class Clock(unittest.TestCase):
    def timeline(self, step=1.0):
        scenes, _ = flight.resolve(script(GOOD), EX)
        return flight.build_timeline(scenes, *words(step))

    def test_scenes_fill_the_video_without_gaps_and_years_come_when_spoken(self):
        tl, probs = self.timeline()
        self.assertEqual(probs, [])
        self.assertEqual(tl.scenes[0].t0, 0.0)
        self.assertEqual([s.t1 for s in tl.scenes[:-1]], [s.t0 for s in tl.scenes[1:]])
        self.assertEqual(tl.scenes[-1].t1, tl.end)
        self.assertEqual(tl.scenes[3].marks, (("1981", 14.0), ("2023", 16.0)))
        self.assertIn(14.0, tl.picture_events())

    def test_a_flicker_of_a_scene_is_refused(self):
        tl, probs = self.timeline(0.2)
        self.assertIsNone(tl)
        self.assertTrue(probs[0].startswith("FLIGHT_SCENE_SHORT"))

    def test_every_sound_is_inside_the_video_and_in_the_library(self):
        from studio.mixer import GAINS_DB
        tl, _ = self.timeline()
        cues = flight.plan_cues(tl)
        self.assertTrue(all(0 <= c.t < tl.end and c.id in GAINS_DB for c in cues))


class RealRoute(unittest.TestCase):
    """Checked against dates NASA publishes: the Jupiter and Saturn passes and the day it left the bubble."""

    @classmethod
    def setUpClass(cls):
        cls.r = flight.Route("voyager-1")

    def test_it_meets_jupiter_and_saturn_on_the_day_of_each_pass(self):
        for planet, jd in (("jupiter", 2443938.0), ("saturn", 2444556.5)):      # 1979-03-05, 1980-11-12
            gap = np.linalg.norm(self.r.at(jd) - self.r.planet(planet, jd))
            self.assertLess(gap, 0.12, planet)

    def test_the_bubble_edge_is_where_it_was_that_day(self):
        self.assertAlmostEqual(self.r.edge, 121.6, delta=0.5)

    def test_it_only_gets_farther_after_saturn(self):
        d = np.linalg.norm(self.r.xyz[self.r.jd > 2444560], axis=1)
        self.assertTrue((np.diff(d) > 0).all())

    def test_the_far_view_holds_the_whole_route_in_the_safe_zone(self):
        cam = flight.far_camera(self.r)
        for creep in (1.0, 1.05):
            cam.scale *= creep
            x, y = cam.project(self.r.xyz[-1])[0]
            self.assertTrue(48 < x < 888 and 288 < y < 1150, (x, y))
        self.assertLess(cam.project(self.r.xyz[-1])[0][1], cam.origin[1] - 400, "the route climbs")


class Picture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scenes, _ = flight.resolve(script(GOOD), EX)
        cls.tl, _ = flight.build_timeline(scenes, *words())
        cls.p = flight.Painter("voyager-1", cls.tl)

    def test_every_kind_draws_a_frame_that_moves(self):
        kinds = [k for k in FlightScene.model_fields["kind"].annotation.__args__]
        for kind in kinds:
            s = flight.Scene(kind, 0, t0=0.0, t1=4.0, marks=(("1981", 0.5),) if kind == "history" else ())
            p = flight.Painter.__new__(flight.Painter)
            p.__dict__.update(self.p.__dict__)
            p.tl = flight.Timeline([s], 4.0, 120)
            a, b = (np.asarray(p.frame(t), float) for t in (1.0, 1.5))
            self.assertEqual(a.shape, (1920, 1080, 3), kind)
            self.assertGreater(a.max(), 200, kind)
            self.assertGreater(np.abs(a - b).mean(), 0.3, f"{kind} stands still")

    def test_the_last_frame_runs_into_the_first(self):
        first = np.asarray(self.p.frame(0.0), float)[288:1150]
        last = np.asarray(self.p.frame(self.tl.end - 1 / flight.FPS), float)[288:1150]
        middle = np.asarray(self.p.frame(8.0), float)[288:1150]
        self.assertLess(np.abs(first - last).mean(), 0.35 * np.abs(first - middle).mean())

    def test_neighbouring_scenes_do_not_look_alike(self):
        """Render 20261215T231923Z: bubble, relay and history shared one view and QC measured an 11.5 s hold."""
        from io import BytesIO

        from studio import media
        kinds = ["bubble", "relay", "history", "signal"]
        scenes = [flight.Scene(k, i, t0=4.0 * i, t1=4.0 * i + 4) for i, k in enumerate(kinds)]
        scenes[2].marks = (("1981", 9.5), ("2023", 10.6))
        p = flight.Painter("voyager-1", flight.Timeline(scenes, 16.0, 480, [4.0, 8.0, 12.0]))

        def looks(t):
            out = BytesIO()
            p.frame(t).save(out, "JPEG", quality=92)
            return media.look_features(out.getvalue())
        for a, b in ((3.8, 5.6), (5.6, 8.8), (8.8, 11.5), (11.5, 13.0)):
            corr, colour = media.look_similarity(looks(a), looks(b))
            self.assertFalse(corr >= media.SAME_LOOK_CORR and colour >= media.SAME_LOOK_COLOUR, (a, b, corr, colour))

    def test_the_first_frame_is_bright_enough_to_be_seen(self):
        luma = np.asarray(self.p.frame(0.2).convert("L"), float)[660:1120]
        self.assertGreater(luma.mean(), 40)

    def test_text_stays_clear_of_the_edges_and_itself(self):
        from studio import qc
        audit = qc.hud_layout_audit(self.p)
        self.assertEqual((audit["hard_clip_count"], audit["overlap_count"]), (0, 0), audit["clips"])


if __name__ == "__main__":
    unittest.main()
