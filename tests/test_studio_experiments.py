"""Slice 5 adversarial tests: Supremacy Score, 70/30 Experiment Arm Recommender,
Weekly 4-6m Long-Form Compilation Planner (D7=A), and CLI report/next-arm/compile-plan.
Rule J compliant: synthetic inputs only, tempfile.TemporaryDirectory, zero network, zero sleeps."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import cli, experiments  # noqa: E402
from studio.ledger import Ledger, utc_now  # noqa: E402


def _seed_settled_video(
    ledger: Ledger,
    *,
    channel: str,
    video_id: str,
    topic_key: str,
    arm: str,
    duration_sec: float,
    views_analytics: int,
    engaged_views: int,
    avp_pct: float,
    likes: int = 10,
    comments: int = 0,
    shares: int = 0,
    subs_gained: int = 0,
) -> None:
    now = utc_now()
    rid = f"r-{video_id}"
    ledger.record_render(
        {
            "render_id": rid,
            "channel": channel,
            "topic_key": topic_key,
            "script_sha256": "0" * 64,
            "video_path": f"/tmp/{video_id}.mp4",
            "video_sha256": "0" * 64,
            "receipt_json": {"audio_len": duration_sec},
            "qc_json": {},
            "status": "QC_PASSED",
            "created_at": now,
        }
    )
    with ledger.connect(immediate=True) as con:
        con.execute(
            "INSERT INTO uploads(upload_id, render_id, channel, status, video_id, claim_owner, claimed_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (f"up-{video_id}", rid, channel, "PUBLIC_MANUAL", video_id, "test", now),
        )
    stayed = round(100.0 * engaged_views / views_analytics, 2) if views_analytics > 0 else 0.0
    avd = round(duration_sec * (avp_pct / 100.0), 2)
    ledger.record_telemetry_snapshot(
        {
            "channel": channel,
            "video_id": video_id,
            "pulled_at": now,
            "privacy_status": "public",
            "views_data": views_analytics,
            "views_analytics": views_analytics,
            "engaged_views": engaged_views,
            "stayed_rate_pct": stayed,
            "avd_sec": avd,
            "avp_pct": avp_pct,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "subs_gained": subs_gained,
            "subs_lost": 0,
            "shorts_feed_views": views_analytics,
            "traffic_json": {"SHORTS": views_analytics},
        }
    )
    ledger.record_experiment(
        {
            "channel": channel,
            "video_id": video_id,
            "render_id": rid,
            "length_arm": arm,
            "hook_archetype": "wait_why",
            "publish_hour_utc": 20,
        }
    )


class SupremacyScoreTests(unittest.TestCase):
    def test_winner_l8LWu_scores_higher_than_corona_and_final(self):
        # Exact measured telemetry from DESIGN-yt-supremacy.md §1
        winner = {
            "video_id": "l8LWu_8ww0w",
            "views_data": 1004,
            "views_analytics": 1004,
            "engaged_views": 538,
            "stayed_rate_pct": 53.6,
            "avp_pct": 101.1,
            "likes": 18,
            "comments": 0,
            "shares": 0,
            "subs_gained": 0,
        }
        corona = {
            "video_id": "f5maPLp4XdI",
            "views_data": 247,
            "views_analytics": 247,
            "engaged_views": 67,
            "stayed_rate_pct": 27.1,
            "avp_pct": 78.0,
            "likes": 4,
            "comments": 0,
            "shares": 0,
            "subs_gained": 0,
        }
        final_vid = {
            "video_id": "rqgx-Hecqdw",
            "views_data": 101,
            "views_analytics": 101,
            "engaged_views": 3,
            "stayed_rate_pct": 3.0,
            "avp_pct": 35.0,
            "likes": 0,
            "comments": 0,
            "shares": 0,
            "subs_gained": 0,
        }
        s_win = experiments.score_video(winner)
        s_cor = experiments.score_video(corona)
        s_fin = experiments.score_video(final_vid)
        self.assertGreater(s_win["score"], s_cor["score"])
        self.assertGreater(s_cor["score"], s_fin["score"])
        self.assertTrue(s_win["settled"])


class ExperimentArmTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "l.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_under_6_settled_videos_keeps_balanced_arm_alternation(self):
        # Seed only 2 settled videos where SHORT massively outperforms STANDARD -> must NOT lock in early
        _seed_settled_video(
            self.ledger,
            channel="original",
            video_id="v1",
            topic_key="t1",
            arm="SHORT",
            duration_sec=32.0,
            views_analytics=1000,
            engaged_views=800,
            avp_pct=105.0,
        )
        _seed_settled_video(
            self.ledger,
            channel="original",
            video_id="v2",
            topic_key="t2",
            arm="SHORT",
            duration_sec=33.0,
            views_analytics=900,
            engaged_views=720,
            avp_pct=102.0,
        )
        rec = experiments.recommend_next_arm(self.ledger, "original")
        self.assertEqual(rec["mode"], "explore_balanced")
        self.assertEqual(rec["settled_count"], 2)
        self.assertEqual(rec["weights"], {"SHORT": 0.5, "STANDARD": 0.5})
        # Since SHORT already has 2 and STANDARD has 0, balanced exploration picks STANDARD
        self.assertEqual(rec["recommended_arm"], "STANDARD")

    def test_over_6_settled_videos_shifts_70_30_toward_winning_arm(self):
        # 3 SHORT winners (high stayed_rate * avp_pct) + 3 STANDARD losers
        for idx in range(3):
            _seed_settled_video(
                self.ledger,
                channel="original",
                video_id=f"short-{idx}",
                topic_key=f"short-topic-{idx}",
                arm="SHORT",
                duration_sec=32.0,
                views_analytics=1000,
                engaged_views=750,
                avp_pct=102.0,
                likes=40,
            )
            _seed_settled_video(
                self.ledger,
                channel="original",
                video_id=f"std-{idx}",
                topic_key=f"std-topic-{idx}",
                arm="STANDARD",
                duration_sec=43.0,
                views_analytics=500,
                engaged_views=150,
                avp_pct=70.0,
                likes=5,
            )
        rec = experiments.recommend_next_arm(self.ledger, "original")
        self.assertEqual(rec["mode"], "exploit_70_30")
        self.assertEqual(rec["settled_count"], 6)
        self.assertEqual(rec["winning_arm"], "SHORT")
        self.assertAlmostEqual(rec["weights"]["SHORT"], 0.70, places=2)
        self.assertAlmostEqual(rec["weights"]["STANDARD"], 0.30, places=2)
        self.assertEqual(rec["recommended_arm"], "SHORT")


class CompilationAndCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "l.sqlite3")
        # Seed 10 settled Shorts of 40s each with decreasing performance
        for i in range(10):
            _seed_settled_video(
                self.ledger,
                channel="mode_b",
                video_id=f"vid-{i:02d}",
                topic_key=f"space-topic-{i:02d}",
                arm="SHORT" if i % 2 == 0 else "STANDARD",
                duration_sec=40.0,
                views_analytics=1000 - i * 50,
                engaged_views=750 - i * 60,
                avp_pct=100.0 - i * 4.0,
                likes=30 - i * 2,
            )

    def tearDown(self):
        self.tmp.cleanup()

    def test_plan_compilation_selects_4_to_6_min_top_winners(self):
        plan = experiments.plan_compilation(self.ledger, "mode_b", min_sec=240.0, max_sec=360.0)
        self.assertTrue(plan["ready"])
        self.assertGreaterEqual(plan["total_sec"], 240.0)
        self.assertLessEqual(plan["total_sec"], 360.0)
        # Top scorer vid-00 must be first
        self.assertEqual(plan["segments"][0]["video_id"], "vid-00")
        scores = [s["score"] for s in plan["segments"]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_cli_report_next_arm_and_compile_plan(self):
        with mock.patch.object(cli, "Ledger", return_value=self.ledger):
            for argv in (
                ["report", "--channel", "mode_b"],
                ["next-arm", "--channel", "mode_b"],
                ["compile-plan", "--channel", "mode_b"],
            ):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = cli.main(argv)
                self.assertEqual(rc, 0, argv)
                payload = json.loads(buf.getvalue())
                self.assertTrue(payload["ok"], (argv, payload))


if __name__ == "__main__":
    unittest.main()
