"""Operator 2026-12-18 ("Да, направи ги"): the first shot of a render cost 19 min (1,145 s) for 3 model questions.

For every candidate clip, opening_start fetched 9 candidate starts x 3 frames = 27 remote frames, one at a time, before
the model was asked anything; 8 clips in a row were then refused (diagrams with text, people, logos), and the same work
was redone on every render. Now:
- a clip is first probed by the frame gate at the middle of its usable window; a refused clip is skipped unscored;
- opening_start fetches its frames GRAB_WORKERS at a time and counts them in STATS["fetched"];
- with a cache folder, a clip's scores are kept, so a second render of the same clip fetches nothing.
"""

from __future__ import annotations

import random
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from studio import footage


def flat(src, t):
    return np.full((8, 8), 0.3)


class OpeningScores(unittest.TestCase):
    def test_frames_are_counted_and_fetched_together(self):
        live, peak, lock = [0], [0], threading.Lock()

        def slow(src, t):
            with lock:
                live[0] += 1
                peak[0] = max(peak[0], live[0])
            threading.Event().wait(0.02)
            with lock:
                live[0] -= 1
            return flat(src, t)

        before = footage.STATS["fetched"]
        with mock.patch.object(footage, "_gray_frame", slow):
            footage.opening_start("clip.mp4", 5.0, 55.0, 2.0)
        self.assertEqual(footage.STATS["fetched"] - before, footage.OPENING_CANDIDATES * 3)
        self.assertGreater(peak[0], 1)

    def test_a_cached_clip_fetches_nothing_the_second_time(self):
        calls = []
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(footage, "_gray_frame", lambda s, t: calls.append(t) or flat(s, t)):
            a = footage.opening_start("clip.mp4", 5.0, 55.0, 2.0, cache_dir=Path(d))
            n = len(calls)
            b = footage.opening_start("clip.mp4", 5.0, 55.0, 2.0, cache_dir=Path(d))
        self.assertEqual(n, footage.OPENING_CANDIDATES * 3)
        self.assertEqual(len(calls), n)
        self.assertEqual(a, b)


class OpeningProbe(unittest.TestCase):
    def test_a_clip_refused_at_its_middle_is_never_scored(self):
        items = [{"record": {"nasa_id": f"n{k}", "title": "Solar System"}, "href": "h"} for k in range(2)]
        scored, gate = [], []

        def frames_ok(url, start, dur, line, topic, **kw):
            gate.append((kw["asset_key"], round(start, 2)))
            if kw["asset_key"].endswith("n0"):
                return "refused", [{"text": True}], []
            return "match", [{"fit": {}}], [b"x"]

        def scores(url, lo, hi, dur, **kw):
            scored.append(url)
            return lo, [{"start": lo, "rejected": False, "score": 1.0, "brightness": 0.5}]

        info = {"format": {"duration": "60"}, "streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}
        with mock.patch.object(footage.nasa, "search", lambda q, mt: items if mt == "video" else []), \
                mock.patch.object(footage, "assess_nasa_record", lambda r: SimpleNamespace(cleared=True)), \
                mock.patch.object(footage.nasa, "collection_urls", lambda h: ["u"]), \
                mock.patch.object(footage.nasa, "pick_rendition", lambda urls, mt: f"http://x/{urls[0]}{len(gate)}.mp4"), \
                mock.patch.object(footage.media, "probe", lambda u: info), \
                mock.patch.object(footage, "_frames_ok", frames_ok), \
                mock.patch.object(footage, "opening_start", scores), \
                mock.patch.object(footage, "shot_is_dim", lambda b: False), \
                mock.patch.object(footage, "_looks_like", lambda *a: False), \
                mock.patch.object(footage, "_remember", lambda *a, **k: None), \
                mock.patch.object(footage.media, "look_features", lambda b: None):
            pick = footage.pick_for_beat("Solar System", 2.0, ledger=None, used=set(), cache=Path("."),
                                         rng=random.Random(1), log=lambda m: None, line="the solar system",
                                         opening=True)
        self.assertEqual(pick.asset_key, "nasa_images:n1")
        self.assertEqual(len(scored), 1)                          # n0 was refused by its probe and never scored
        self.assertEqual(gate[0][0], "nasa_images:n0")
        lo, hi = footage._usable_window(60.0)
        self.assertAlmostEqual(gate[0][1], round((lo + hi - 2.0) / 2, 2))


if __name__ == "__main__":
    unittest.main()
