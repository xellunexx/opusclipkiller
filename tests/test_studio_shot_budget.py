"""Operator 2026-12-18 ("Да, спри го"): the "hostile worlds" render spent 5,315 s (728 model questions, 3,032 frames,
23 passes) on ONE shot of the 'Venus surface' beat. When no shot fit the line, the picker walked every other query of
the Short and threw away the safe shots it had already judged. Now a shot has a time budget: past it, the best safe
shot already judged is used; with none, the safe-shot search stops at a hard cap and the beat fails fast."""

from __future__ import annotations

import random
import unittest
from types import SimpleNamespace
from unittest import mock

from studio import footage


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


OTHERS = [f"q{k}" for k in range(10)]


def run_pick(fake, clock):
    with mock.patch.object(footage, "pick_for_beat", side_effect=fake), \
            mock.patch.object(footage, "_remember", lambda *a, **k: None):
        return footage._pick_shot("Venus surface", 2.0, others=OTHERS, ledger=None, used=set(), cache=None, rng=None,
                                  log=lambda m: None, line="hot enough to melt lead", clock=clock)


class ShotBudget(unittest.TestCase):
    def test_past_the_budget_the_best_safe_shot_already_judged_is_used(self):
        clock, calls = Clock(), []
        safe = SimpleNamespace(asset_key="nasa_images:safe", fit="no_match", url="u")

        def fake(q, dur, *, stop=None, reserve=None, **kw):
            calls.append(q)
            clock.t += 100.0
            if reserve is not None and "fb" not in reserve:
                reserve.update(fb=(safe, {"nasa_id": "safe"}, None, None, None, "nasa_images"), q=q)
            raise LookupError(q)

        pick, q = run_pick(fake, clock)
        self.assertIs(pick, safe)
        self.assertEqual(q, "Venus surface")
        self.assertLessEqual(len(calls), 4, calls)          # not the 22 passes the old cascade would make

    def test_with_no_safe_shot_at_all_the_search_ends_at_the_hard_cap(self):
        clock, calls = Clock(), []

        def fake(q, dur, *, stop=None, reserve=None, **kw):
            calls.append(q)
            if stop is not None and stop():
                raise LookupError(q)
            clock.t += 100.0
            raise LookupError(q)

        with self.assertRaises(LookupError):
            run_pick(fake, clock)
        self.assertLessEqual(clock.t, footage.SHOT_HARD_CAP_SEC + 100.0)

    def test_inside_one_search_the_budget_stops_the_frame_checks(self):
        items = [{"record": {"nasa_id": f"n{k}", "title": "Venus"}, "href": "h"} for k in range(6)]
        checks = []

        def frames_ok(*a, **k):
            checks.append(a)
            return "no_match", [{"fit": {"describe": "a planet"}}], []

        reserve: dict = {}
        with mock.patch.object(footage.nasa, "search", lambda q, mt: items if mt == "image" else []), \
                mock.patch.object(footage, "assess_nasa_record", lambda r: SimpleNamespace(cleared=True)), \
                mock.patch.object(footage.nasa, "collection_urls", lambda h: ["u.jpg"]), \
                mock.patch.object(footage.nasa, "pick_rendition", lambda urls, mt: "http://x/u.jpg"), \
                mock.patch.object(footage, "_frames_ok", frames_ok), \
                mock.patch.object(footage, "_remember", lambda *a, **k: None), \
                mock.patch.object(footage.media, "sha256_file", lambda p: "s"), \
                mock.patch("PIL.Image.open") as im_open, \
                mock.patch("pathlib.Path.exists", lambda self: True):
            im_open.return_value.__enter__.return_value.size = (100, 100)
            with self.assertRaises(LookupError):
                footage.pick_for_beat("Venus surface", 2.0, ledger=None, used=set(), cache=footage.Path("."),
                                      rng=random.Random(1), log=lambda m: None, line="melt lead",
                                      allow_no_match=False, stop=lambda: len(checks) >= 2, reserve=reserve)
        self.assertEqual(len(checks), 2)                     # it stopped; it did not judge all six
        self.assertEqual(reserve["q"], "Venus surface")      # and kept the safe shot it had for later
        self.assertEqual(reserve["fb"][0].fit, "no_match")


if __name__ == "__main__":
    unittest.main()
