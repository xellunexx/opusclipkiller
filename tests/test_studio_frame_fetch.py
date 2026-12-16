"""Parallel frame fetch in the frame gate (footage._frames_ok): the frames are fetched up to GRAB_WORKERS at a time, but
the vision model is asked in the same order, about the same frames, with the same early stop as the one-by-one fetch."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import footage  # noqa: E402

LINE = "Titan has lakes of liquid methane."


def fake_grab(src, t, *, band=False):
    return f"{t:.2f}:{'band' if band else 'full'}".encode()


def run_gate(workers: int, *, safety=None, fits=None, grab=fake_grab, line=LINE, topic=None):
    """(result, the frames the safety question saw, the frames the fit question saw), with GRAB_WORKERS=workers."""
    seen_safety, seen_fit = [], []
    safety = list(safety or [])
    fits = list(fits or [])

    def check_frame(jpeg):
        seen_safety.append(jpeg)
        return dict(safety.pop(0)) if safety else {"ok": True}

    def check_fit(jpeg, words):
        seen_fit.append((jpeg, words))
        return dict(fits.pop(0)) if fits else {"ok": True, "fallback_ok": True}

    with mock.patch.object(footage, "GRAB_WORKERS", workers), \
            mock.patch.object(footage.media, "grab_frame", side_effect=grab), \
            mock.patch.object(footage.vision, "check_frame", side_effect=check_frame), \
            mock.patch.object(footage.vision, "check_fit", side_effect=check_fit):
        got = footage._frames_ok("src", 10.0, 4.0, line, topic)
    return got, seen_safety, seen_fit


class ParallelFetchKeepsTheVerdicts(unittest.TestCase):
    def test_same_verdicts_questions_and_frames_as_one_by_one(self):
        miss = {"ok": False, "fallback_ok": True}
        cases = [
            dict(),                                                   # every frame fits
            dict(safety=[{"ok": True}, {"ok": False}]),               # refused on the 2nd frame
            dict(fits=[{"ok": True, "fallback_ok": True}, miss], topic="titan"),   # off the line, topic asked
            dict(line=None),                                          # no line: safety question only
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(run_gate(1, **case), run_gate(4, **case))

    def test_stops_asking_at_the_first_refused_frame(self):
        (status, checks, _), seen, _ = run_gate(4, safety=[{"ok": True}, {"ok": False}, {"ok": True}])
        self.assertEqual(status, "refused")
        self.assertEqual(len(seen), 2)
        self.assertEqual(len(checks), 2)

    def test_a_failed_fetch_refuses_the_frame(self):
        def grab(src, t, *, band=False):
            if t > 11.0:
                raise RuntimeError("ffmpeg failed")
            return fake_grab(src, t, band=band)

        for workers in (1, 4):
            with self.subTest(workers=workers):
                (status, checks, _), _, _ = run_gate(workers, grab=grab)
                self.assertEqual(status, "refused")
                self.assertIn("ffmpeg failed", checks[-1]["error"])

    def test_fetches_really_overlap(self):
        import threading
        import time
        live, peak, lock = [0], [0], threading.Lock()

        def slow_grab(src, t, *, band=False):
            with lock:
                live[0] += 1
                peak[0] = max(peak[0], live[0])
            time.sleep(0.05)
            with lock:
                live[0] -= 1
            return fake_grab(src, t, band=band)

        run_gate(4, grab=slow_grab)
        self.assertGreater(peak[0], 1)


class ChannelMemory(unittest.TestCase):
    def test_clips_already_shown_go_last_in_their_order(self):
        items = ["a", "old1", "b", "old2", "c"]
        self.assertEqual(footage.shown_last(items, {"old1", "old2"}, lambda x: x), ["a", "b", "c", "old1", "old2"])
        self.assertEqual(footage.shown_last(items, frozenset(), lambda x: x), items)

    def test_ledger_lists_clips_of_other_topics_qc_passed_renders_only(self):
        import json
        import tempfile
        from studio import ledger as ledger_mod
        with tempfile.TemporaryDirectory() as d:
            led = ledger_mod.Ledger(Path(d) / "ledger.sqlite3")
            rows = [("r1", "sun", "QC_PASSED", ["nasa_images:A", "nasa_svs:1"]),
                    ("r2", "titan", "QC_PASSED", ["nasa_images:T"]),
                    ("r3", "moon", "QC_FAILED", ["nasa_images:M"])]
            with led.connect() as con:
                for rid, topic, status, keys in rows:
                    receipt = json.dumps({"beats": [{"picks": [{"asset_key": k} for k in keys]}]})
                    con.execute("INSERT INTO renders(render_id, channel, topic_key, script_sha256, video_path, "
                                "video_sha256, receipt_json, qc_json, status, created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (rid, "mode_b", topic, "s", "v", "h", receipt, "{}", status, "2026-12-16"))
            self.assertEqual(led.shown_assets("mode_b", except_topic="titan"), {"nasa_images:A", "nasa_svs:1"})
            self.assertEqual(led.shown_assets("other"), set())


class CostCounters(unittest.TestCase):
    def test_pick_shot_logs_what_the_shot_cost(self):
        lines = []

        def fake_pick(query, dur, *, log, **kw):
            footage.STATS["vision"] += 3
            footage.STATS["passes"] += 1
            return "pick", query

        with mock.patch.object(footage, "_pick_shot", side_effect=fake_pick):
            self.assertEqual(footage.pick_shot("titan", 2.0, log=lines.append), ("pick", "titan"))
        self.assertTrue(lines[-1].startswith("  cost: 3 model questions, 0 reused, 0 frames fetched, 1 passes, "))

    def test_counts_questions_and_fetches(self):
        footage.STATS.clear()
        (status, checks, _), seen, fit = run_gate(4)
        self.assertEqual(status, "match")
        self.assertEqual(footage.STATS["vision"], len(seen) + len(fit))
        self.assertEqual(footage.STATS["fetched"], 2 * len(checks))   # full frame + viewer band per frame


if __name__ == "__main__":
    unittest.main()
