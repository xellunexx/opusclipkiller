"""The board's Statistics tab: what the channel's pulled telemetry says, read from the ledger (nothing fetched); the
pull itself is a job in the upload slot, started only with the board token."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import board, hound_store  # noqa: E402
from studio.ledger import Ledger  # noqa: E402

TOKEN = "t" * 32
P1, P2, P3 = "2026-12-16T10:00:00+00:00", "2026-12-17T10:00:00+00:00", "2026-12-18T10:00:00+00:00"


def _snap(con, vid, at, views, traffic=()):
    con.execute("INSERT INTO video_telemetry_snapshots(channel, video_id, pulled_at, privacy_status, views_data, "
                "engaged_views, stayed_rate_pct, avd_sec, avp_pct, likes, comments, shares, subs_gained, subs_lost, "
                "shorts_feed_views, traffic_json) VALUES ('mode_b',?,?,'public',?,?,50,30,80,1,0,0,1,0,?,?)",
                (vid, at, views, views // 2, views, json.dumps(list(traffic))))


def _drop(con, vid, at, delta, words):
    con.execute("INSERT INTO video_retention_drops(video_id, pulled_at, from_ratio, to_ratio, t_start_sec, t_end_sec, "
                "delta, words_at_drop, shot_index) VALUES (?,?,0.1,0.2,3,4,?,?,1)", (vid, at, delta, words))


class Stats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.ledger = Ledger(base / "l.sqlite")
        hound_store.ensure(self.ledger)
        self.renders = base / "renders"
        rdir = self.renders / "mode_b-b-20261216T000000Z"
        rdir.mkdir(parents=True)
        (rdir / "script.json").write_text(json.dumps({"title": "B from its script"}), encoding="utf-8")
        with self.ledger.connect() as con:
            _snap(con, "vidA", P1, 100)
            _snap(con, "vidA", P2, 250, [{"insightTrafficSourceType": "YT_SEARCH", "views": 20},
                                         {"insightTrafficSourceType": "SHORTS", "views": 230}])
            _snap(con, "vidB", P2, 40)
            _snap(con, "vidA", P3, 300)  # this pull missed vidB
            con.execute("INSERT INTO channel_archive(channel, video_id, title, synced_at) VALUES "
                        "('mode_b','vidA','A from the channel', ?)", (P2,))
            con.execute("INSERT INTO renders VALUES ('rB','mode_b','b','s',?,'v','{}','{}','QC_PASSED',?)",
                        (str(rdir / "film.mp4"), P1))
            con.execute("INSERT INTO uploads(upload_id, render_id, channel, status, video_id, claim_owner, claimed_at, "
                        "uploaded_at) VALUES ('u1','rB','mode_b','UPLOADED','vidB','t',?,?)", (P1, P1))
            _drop(con, "vidA", P1, -0.5, "old pull")
            for i, d in enumerate((-0.01, -0.09, 0.04, -0.03, -0.02, -0.05, -0.04)):
                _drop(con, "vidA", P2, d, f"w{i}")
        self.pulls = []
        self.b = board.Board(self.ledger, renders_dir=self.renders, token=TOKEN, ch_name="mode_b",
                             jobs={"telemetry": lambda status: self.pulls.append(1) or {"ok": True}})
        self.srv = board.make_server(0, self.b)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _req(self, path, body=None, token=TOKEN):
        h = {"Content-Type": "application/json", **({"X-Board-Token": token} if token else {})} if body is not None else {}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=h, method="POST" if body is not None else "GET",
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, None

    def test_one_row_per_video_with_its_title_and_views_over_time(self):
        s = self.b.stats()
        v = {x["video_id"]: x for x in s["videos"]}
        self.assertEqual(set(v), {"vidA", "vidB"})
        self.assertEqual(v["vidA"]["title"], "A from the channel")
        self.assertEqual(v["vidB"]["title"], "B from its script")  # not yet in the archive: the render's own script
        self.assertEqual([p[1] for p in v["vidA"]["series"]], [100, 250, 300])
        self.assertEqual(v["vidA"]["views_data"], 300)
        self.assertEqual([list(t) for t in s["totals"]], [[P1, 100], [P2, 290], [P3, 340]])  # vidB keeps its 40
        self.assertEqual((s["pulled_at"], s["pulls"]), (P3, 3))

    def test_drops_are_the_deepest_losses_of_the_last_pull(self):
        d = {x["video_id"]: x for x in self.b.stats()["videos"]}["vidA"]["drops"]
        self.assertEqual([x["words_at_drop"] for x in d], ["w1", "w5", "w6", "w3", "w4"])  # deepest first, max 5
        self.assertTrue(all(x["delta"] < 0 for x in d))  # a rise is not a drop; the older pull is not shown

    def test_traffic_is_ordered_by_views(self):
        t = {x["video_id"]: x for x in self.b.stats()["videos"]}["vidA"]["traffic"]
        self.assertEqual([x["source"] for x in t], ["SHORTS", "YT_SEARCH"])

    def test_no_pull_yet_is_an_empty_page_not_an_error(self):
        with self.ledger.connect() as con:
            con.execute("DELETE FROM video_telemetry_snapshots")
        s = self.b.stats()
        self.assertEqual((s["videos"], s["pulled_at"], s["totals"]), ([], None, []))

    def test_routes_read_freely_and_pull_only_with_the_token(self):
        code, s = self._req("/api/stats")
        self.assertEqual((code, len(s["videos"])), (200, 2))
        self.assertEqual(self._req("/api/stats/pull", {}, token=None)[0], 403)
        self.assertEqual(self.pulls, [])
        code, r = self._req("/api/stats/pull", {})
        self.assertEqual((code, r.get("started")), (200, True))
        for _ in range(50):
            if self.pulls and not self.b.upload_status.get("running"):
                break
            time.sleep(0.05)
        self.assertEqual(self.pulls, [1])
        self.assertEqual(self.b.upload_status.get("job"), "telemetry")  # the upload slot: never beside an upload



class NoRetentionIsNotHealthy(unittest.TestCase):
    """2026-12-18: five videos with 642-1274 views and no retention numbers yet (Analytics lags ~2 days) were called
    HEALTHY_BASELINE: every problem check needs those numbers, so missing evidence fell through to 'healthy'."""

    def test_missing_retention_is_insufficient_data(self):
        from studio.telemetry import diagnose_video_behavior
        d = diagnose_video_behavior({"views_data": 1274, "views_analytics": None, "stayed_rate_pct": None, "avp_pct": None})
        self.assertEqual(d["code"], "INSUFFICIENT_DATA")

    def test_with_retention_a_balanced_video_is_still_healthy(self):
        from studio.telemetry import diagnose_video_behavior
        d = diagnose_video_behavior({"views_data": 1274, "views_analytics": 1270, "engaged_views": 600,
                                     "stayed_rate_pct": 55.0, "avp_pct": 70.0, "shorts_feed_views": 1200, "likes": 20})
        self.assertEqual(d["code"], "HEALTHY_BASELINE")


if __name__ == "__main__":
    unittest.main()
