"""Push check (operator, 2026-12-19): does YouTube push the videos where >=70% stayed to watch? The operator types the
Studio "Stayed to watch" % (not in the API); where none is typed, the API proxy (engaged views / views) stands in,
labelled. A video is pushed when its views reach 1.5x the channel's usual ceiling (75th percentile of settled videos)."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import board, hound_store, push_check  # noqa: E402
from studio.ledger import Ledger  # noqa: E402

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
TOKEN = "k" * 32


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "l.sqlite")
        for vid, views, proxy, pub, privacy in [
            ("A", 1300, 55.0, "2026-12-17T00:00:00Z", "public"),
            ("B", 1200, 52.0, "2026-12-17T00:00:00Z", "public"),
            ("C", 1100, 50.0, "2026-12-16T00:00:00Z", "public"),
            ("D", 2400, 60.0, "2026-12-18T23:15:00Z", "public"),
            ("E", 200, 40.0, "2026-12-15T00:00:00Z", "public"),
            ("F", 1500, 58.0, "2026-12-20T02:00:00Z", "public"),   # 10 h old: too young to judge
            ("G", 3000, 70.0, "2026-12-15T00:00:00Z", "private"),  # not in the feed
        ]:
            self._seed(vid, views, proxy, pub, privacy)
        # deleted before the archive refresh: a public snapshot, no archive row
        self.ledger.record_telemetry_snapshot({"channel": "mode_b", "video_id": "GONE", "pulled_at": "2026-12-16T00:00:00+00:00",
                                               "privacy_status": "public", "views_data": 46})

    def tearDown(self):
        self.tmp.cleanup()

    def _seed(self, vid, views, proxy, pub, privacy):
        self.ledger.upsert_channel_archive_items("mode_b", [
            {"video_id": vid, "title": f"T{vid}", "privacy_status": privacy, "published_at": pub}])
        self.ledger.record_telemetry_snapshot({
            "channel": "mode_b", "video_id": vid, "pulled_at": "2026-12-20T11:00:00+00:00", "privacy_status": privacy,
            "views_data": views, "stayed_rate_pct": proxy})


class Enter(Base):
    def test_stores_replaces_and_records_hours_after_publish(self):
        push_check.enter(self.ledger, "mode_b", "D", 69.2, now=datetime(2026, 12, 19, 7, 15, tzinfo=timezone.utc))
        push_check.enter(self.ledger, "mode_b", "D", 71.5, now=datetime(2026, 12, 19, 9, 15, tzinfo=timezone.utc))
        e = push_check.entries(self.ledger, "mode_b")["D"]
        self.assertEqual((e["stayed_pct"], e["hours_after_publish"]), (71.5, 10.0))

    def test_refuses_out_of_range_and_unknown_videos(self):
        for pct in (-1, 100.1, "x"):
            with self.assertRaises(push_check.Refused):
                push_check.enter(self.ledger, "mode_b", "A", pct)
        with self.assertRaises(push_check.Refused):
            push_check.enter(self.ledger, "mode_b", "nope", 70)


class Check(Base):
    def test_ceiling_pushed_sources_and_buckets(self):
        push_check.enter(self.ledger, "mode_b", "A", 68.2)
        push_check.enter(self.ledger, "mode_b", "C", 71.0)
        push_check.enter(self.ledger, "mode_b", "D", 72.0)
        r = push_check.check(self.ledger, "mode_b", now=NOW)
        self.assertEqual(r["ceiling_views"], 1300)
        self.assertEqual(r["pushed_from_views"], 1950)
        rows = {v["video_id"]: v for v in r["videos"]}
        self.assertNotIn("G", rows)
        self.assertNotIn("GONE", rows)
        self.assertEqual(rows["F"]["status"], "pending")
        self.assertIsNone(rows["F"]["pushed"])
        self.assertEqual((rows["D"]["pushed"], rows["D"]["stayed_source"], rows["D"]["stayed_pct"]), (True, "studio", 72.0))
        self.assertEqual((rows["B"]["pushed"], rows["B"]["stayed_source"], rows["B"]["stayed_pct"]), (False, "api_proxy", 52.0))
        self.assertEqual(r["buckets"]["studio"], {"at_or_above": {"videos": 2, "pushed": 1},
                                                  "below": {"videos": 1, "pushed": 0}})
        self.assertEqual(r["buckets"]["api_proxy"], {"at_or_above": {"videos": 0, "pushed": 0},
                                                     "below": {"videos": 2, "pushed": 0}})

    def test_threshold_is_a_parameter(self):
        push_check.enter(self.ledger, "mode_b", "A", 68.2)
        r = push_check.check(self.ledger, "mode_b", threshold=68.0, now=NOW)
        self.assertEqual(r["buckets"]["studio"]["at_or_above"]["videos"], 1)

    def test_no_ceiling_from_fewer_than_three_settled_videos(self):
        led = Ledger(Path(self.tmp.name) / "l2.sqlite")
        self.ledger, keep = led, self.ledger
        self._seed("A", 1300, 55.0, "2026-12-17T00:00:00Z", "public")
        self._seed("B", 2600, 55.0, "2026-12-17T00:00:00Z", "public")
        self.ledger = keep
        r = push_check.check(led, "mode_b", now=NOW)
        self.assertIsNone(r["ceiling_views"])
        self.assertTrue(all(v["pushed"] is None for v in r["videos"]))


class Routes(Base):
    def setUp(self):
        super().setUp()
        hound_store.ensure(self.ledger)
        self.b = board.Board(self.ledger, renders_dir=Path(self.tmp.name) / "renders", token=TOKEN, ch_name="mode_b",
                             jobs={})
        self.srv = board.make_server(0, self.b)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def _req(self, path, body=None, token=TOKEN):
        h = {"Content-Type": "application/json", **({"X-Board-Token": token} if token else {})} if body is not None else {}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=h,
                                     method="POST" if body is not None else "GET",
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_enter_through_the_board_and_see_it_in_stats(self):
        self.assertEqual(self._req("/api/stats/stayed", {"video_id": "D", "pct": 72}, token=None)[0], 403)
        self.assertEqual(self._req("/api/stats/stayed", {"video_id": "D", "pct": 120})[0], 400)
        self.assertEqual(self._req("/api/stats/stayed", {"video_id": "D", "pct": 72})[0], 200)
        code, st = self._req("/api/stats")
        self.assertEqual(code, 200)
        d = {v["video_id"]: v for v in st["push_check"]["videos"]}["D"]
        self.assertEqual((d["stayed_source"], d["stayed_pct"]), ("studio", 72.0))


if __name__ == "__main__":
    unittest.main()
