"""Adversarial Rule J tests for Slice 1: YouTube telemetry & retention-to-word ingestion."""

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio.config import Channel  # noqa: E402
from studio.ledger import Ledger, utc_now  # noqa: E402


CH = Channel(
    kind="mode_b",
    label="test-mode-b",
    vault_dir="unused",
    theme="t",
    voice="am_michael",
    speed=1.1,
    daily_cap=1,
    soak_hours=6,
    category_id="28",
    sources=["nasa_images"],
    source_domains={"nasa.gov": "NASA"},
)


class _Exec:
    def __init__(self, payload=None, exc: Exception | None = None):
        self._payload = payload
        self._exc = exc

    def execute(self):
        if self._exc is not None:
            raise self._exc
        return self._payload


class FakeResp:
    def __init__(self, status: int, headers: dict | None = None):
        self.status = status
        self.reason = "Error"
        self._headers = headers or {}

    def get(self, key: str, default=None):
        return self._headers.get(key, default)


class FakeCreds:
    token = "ya29.SUPER_SECRET_ACCESS_TOKEN_12345"
    refresh_token = "1//0gSUPER_SECRET_REFRESH_TOKEN_67890"
    client_secret = "GOCSPX-SUPER_SECRET_CLIENT_KEY"
    client_id = "123456789012-abc.apps.googleusercontent.com"
    granted_scopes = [
        "https://www.googleapis.com/auth/youtube.force-ssl",
        "https://www.googleapis.com/auth/yt-analytics.readonly",
    ]


class FakeYouTubeSvc:
    def __init__(self, videos: list[dict]):
        self._videos = videos

    def channels(self):
        return self

    def playlistItems(self):
        return self

    def videos(self):
        return self

    def list(self, **kwargs):
        if "playlistId" in kwargs:
            return _Exec({
                "items": [{"contentDetails": {"videoId": v["id"]}} for v in self._videos],
            })
        if "id" in kwargs and kwargs.get("part") == "contentDetails":
            return _Exec({
                "items": [{"id": "UC_PIN", "contentDetails": {"relatedPlaylists": {"uploads": "UU_PIN"}}}],
            })
        if "id" in kwargs:
            wanted = set(kwargs["id"].split(","))
            return _Exec({"items": [v for v in self._videos if v["id"] in wanted]})
        return _Exec({"items": []})


class FakeAnalyticsSvc:
    def __init__(self, handler):
        self._handler = handler

    def reports(self):
        return self

    def query(self, **kwargs):
        res = self._handler(kwargs)
        if isinstance(res, Exception):
            return _Exec(exc=res)
        return _Exec(res)


class FakeChannelAPI:
    def __init__(self, videos: list[dict], pinned: str = "UC_PIN"):
        self.svc = FakeYouTubeSvc(videos)
        self.creds = FakeCreds()
        self.verified_id = pinned
        self._pinned = pinned

    def verify(self) -> str:
        return self._pinned

    def videos_status(self, ids: list[str]) -> dict[str, dict]:
        return {}


def make_data_video(vid: str, *, views: int = 162, likes: int = 4, comments: int = 1, duration: str = "PT40S") -> dict:
    return {
        "id": vid,
        "snippet": {"channelId": "UC_PIN", "title": f"Video {vid}", "publishedAt": "2026-12-12T20:00:00Z"},
        "contentDetails": {"duration": duration},
        "statistics": {"viewCount": str(views), "likeCount": str(likes), "commentCount": str(comments)},
        "status": {"privacyStatus": "public", "uploadStatus": "processed"},
    }


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "ledger.sqlite3")
        self.ledger.set_pin("mode_b", "UC_PIN", "Mode B", {"method": "test"})

    def tearDown(self):
        self.tmp.cleanup()

    def test_48h_analytics_lag_preserves_data_api_counts_without_crashing(self):
        from studio import telemetry

        api = FakeChannelAPI([make_data_video("0OmHmh30hdQ", views=162, likes=5, comments=0)])

        def empty_analytics(kwargs):
            return {"columnHeaders": [{"name": "video"}, {"name": "views"}], "rows": []}

        an = FakeAnalyticsSvc(empty_analytics)
        res = telemetry.pull_channel_telemetry(
            "mode_b", CH, self.ledger, include_retention=True, api=api, analytics_svc=an
        )
        self.assertEqual(res["analytics_status"], "OK")
        self.assertEqual(res["videos_count"], 1)
        v = res["videos"][0]
        self.assertEqual(v["video_id"], "0OmHmh30hdQ")
        self.assertEqual(v["views_data"], 162)
        self.assertIsNone(v["views_analytics"])
        self.assertEqual(v["status"], "PENDING_ANALYTICS")
        # the lag belongs to the Analytics API, not to the video: say so, and when to expect rows (operator,
        # 2026-12-17: Studio showed 70% stayed while this said 'pending')
        self.assertIn("Analytics API", v["pending_reason"])
        self.assertIn("YouTube Studio", v["pending_reason"])
        self.assertEqual(v["analytics_expected_after"], "2026-12-14T20:00:00Z")

        rows = self.ledger.latest_telemetry_snapshots("mode_b")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["views_data"], 162)
        self.assertIsNone(rows[0]["views_analytics"])

    def test_pull_refreshes_the_archive_publish_time_title_and_privacy(self):
        # the push check ages videos from channel_archive.published_at; the archive was last synced days earlier
        from studio import telemetry

        api = FakeChannelAPI([make_data_video("NEWVID", views=900)])
        an = FakeAnalyticsSvc(lambda kw: {"columnHeaders": [{"name": "video"}, {"name": "views"}], "rows": []})
        telemetry.pull_channel_telemetry("mode_b", CH, self.ledger, include_retention=False, api=api, analytics_svc=an)
        row = {r["video_id"]: r for r in self.ledger.list_channel_archive("mode_b")}["NEWVID"]
        self.assertEqual((row["published_at"], row["title"], row["privacy_status"]),
                         ("2026-12-12T20:00:00Z", "Video NEWVID", "public"))

    def test_scope_missing_403_degrades_cleanly(self):
        from googleapiclient.errors import HttpError
        from studio import telemetry

        api = FakeChannelAPI([make_data_video("l8LWu_8ww0w", views=1004, likes=19, comments=2)])

        def raise_403(kwargs):
            return HttpError(
                FakeResp(403),
                b'{"error":{"code":403,"message":"Insufficient Permission: yt-analytics.readonly"}}',
            )

        an = FakeAnalyticsSvc(raise_403)
        res = telemetry.pull_channel_telemetry(
            "mode_b", CH, self.ledger, include_retention=True, api=api, analytics_svc=an
        )
        self.assertEqual(res["analytics_status"], "SCOPE_MISSING")
        self.assertEqual(res["videos_count"], 1)
        v = res["videos"][0]
        self.assertEqual(v["views_data"], 1004)
        self.assertEqual(v["likes"], 19)
        self.assertIsNone(v["views_analytics"])

        rows = self.ledger.latest_telemetry_snapshots("mode_b")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["views_data"], 1004)

    def test_retention_drop_maps_to_exact_word_and_shot(self):
        from studio import telemetry

        render_dir = Path(self.tmp.name) / "render_1"
        render_dir.mkdir()
        (render_dir / "vo.words.json").write_text(
            json.dumps([
                {"word": "Every", "start": 0.0, "end": 0.4},
                {"word": "solar", "start": 5.9, "end": 6.2},
                {"word": "eruption", "start": 6.2, "end": 6.5},
                {"word": "later", "start": 20.0, "end": 20.5},
            ]),
            encoding="utf-8",
        )
        (render_dir / "shots.json").write_text(
            json.dumps([
                {"shot": 0, "start": 0.0, "end": 4.0, "asset": "nasa_images:SDO_01", "fit": "MATCH", "describe": "sun", "line": "hook"},
                {"shot": 1, "start": 4.0, "end": 8.0, "asset": "nasa_images:SDO_FLARE_02", "fit": "MATCH", "describe": "flare", "line": "beat1"},
            ]),
            encoding="utf-8",
        )

        # Synthetic 40s curve with -0.12 drop at 0.15 -> 0.16 (6.0s - 6.4s)
        curve = [
            {"elapsedVideoTimeRatio": 0.14, "audienceWatchRatio": 0.90},
            {"elapsedVideoTimeRatio": 0.15, "audienceWatchRatio": 0.88},
            {"elapsedVideoTimeRatio": 0.16, "audienceWatchRatio": 0.76},
            {"elapsedVideoTimeRatio": 0.17, "audienceWatchRatio": 0.75},
        ]
        t0 = time.perf_counter()
        drops = telemetry.map_retention_drops(render_dir, 40.0, curve)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertLess(elapsed_ms, 50.0)
        self.assertGreaterEqual(len(drops), 1)
        top = drops[0]
        self.assertAlmostEqual(top["from_ratio"], 0.15, places=3)
        self.assertAlmostEqual(top["to_ratio"], 0.16, places=3)
        self.assertAlmostEqual(top["t_start_sec"], 6.0, places=2)
        self.assertAlmostEqual(top["t_end_sec"], 6.4, places=2)
        self.assertAlmostEqual(top["delta"], -0.12, places=3)
        self.assertIn("solar", top["words_at_drop"])
        self.assertIn("eruption", top["words_at_drop"])
        self.assertEqual(top["shot_index"], 1)
        self.assertEqual(top["asset_key"], "nasa_images:SDO_FLARE_02")

    def test_no_secrets_serialized(self):
        from googleapiclient.errors import HttpError
        from studio import telemetry

        api = FakeChannelAPI([make_data_video("VID_SEC", views=50, likes=2, comments=0)])

        def leaky_error(kwargs):
            return HttpError(
                FakeResp(500),
                b'{"error":"leak ya29.SUPER_SECRET_ACCESS_TOKEN_12345 1//0gSUPER_SECRET_REFRESH_TOKEN_67890 GOCSPX-SUPER_SECRET_CLIENT_KEY"}',
            )

        an = FakeAnalyticsSvc(leaky_error)
        res = telemetry.pull_channel_telemetry(
            "mode_b", CH, self.ledger, include_retention=True, api=api, analytics_svc=an
        )
        serialized = json.dumps(res)
        for forbidden in ("ya29.", "1//0g", "GOCSPX-", "SUPER_SECRET", "refresh_token", "client_secret"):
            self.assertNotIn(forbidden, serialized)

        with self.ledger.connect() as con:
            for tbl in ("video_telemetry_snapshots", "video_retention_drops", "experiments"):
                rows = [dict(r) for r in con.execute(f"SELECT * FROM {tbl}")]
                blob = json.dumps(rows)
                for forbidden in ("ya29.", "1//0g", "GOCSPX-", "SUPER_SECRET", "refresh_token", "client_secret"):
                    self.assertNotIn(forbidden, blob)

    def test_full_analytics_and_retention_persisted_to_ledger(self):
        from studio import telemetry

        render_dir = Path(self.tmp.name) / "render_full"
        render_dir.mkdir()
        (render_dir / "vo.words.json").write_text(
            json.dumps([{"word": "plasma", "start": 4.0, "end": 4.5}]), encoding="utf-8"
        )
        (render_dir / "shots.json").write_text(
            json.dumps([{"shot": 2, "start": 3.5, "end": 6.0, "asset": "nasa_images:PLASMA_9"}]),
            encoding="utf-8",
        )
        self.ledger.record_render({
            "render_id": "r-full",
            "channel": "mode_b",
            "topic_key": "solar-plasma",
            "script_sha256": "0" * 64,
            "video_path": str(render_dir / "final.mp4"),
            "video_sha256": "0" * 64,
            "receipt_json": {},
            "qc_json": {"duration": 40.0},
            "status": "QC_PASSED",
            "created_at": utc_now(),
        })
        with self.ledger.connect(immediate=True) as con:
            con.execute(
                "INSERT INTO uploads(upload_id, render_id, channel, status, video_id, remote_channel_id, "
                "claim_owner, claimed_at, uploaded_at) VALUES(?,?,?,?,?,?,?,?,?)",
                ("up-full", "r-full", "mode_b", "PUBLIC", "l8LWu_8ww0w", "UC_PIN", "test", utc_now(), utc_now()),
            )

        api = FakeChannelAPI([make_data_video("l8LWu_8ww0w", views=1004, likes=19, comments=0, duration="PT40S")])

        def full_analytics(kwargs):
            dims = kwargs.get("dimensions")
            metrics = kwargs.get("metrics", "")
            if dims == "video" and "engagedViews" in metrics:
                return {"columnHeaders": [{"name": "video"}, {"name": "views"}, {"name": "engagedViews"}],
                        "rows": [["l8LWu_8ww0w", 1000, 536]]}
            if dims == "video":
                return {
                    "columnHeaders": [
                        {"name": "video"}, {"name": "views"}, {"name": "estimatedMinutesWatched"},
                        {"name": "averageViewDuration"}, {"name": "averageViewPercentage"},
                        {"name": "subscribersGained"}, {"name": "subscribersLost"},
                        {"name": "likes"}, {"name": "comments"}, {"name": "shares"},
                    ],
                    "rows": [["l8LWu_8ww0w", 1000, 400, 41.5, 101.1, 2, 0, 19, 0, 3]],
                }
            if dims == "insightTrafficSourceType":
                return {
                    "columnHeaders": [{"name": "insightTrafficSourceType"}, {"name": "views"}, {"name": "estimatedMinutesWatched"}],
                    "rows": [["SHORTS", 950, 380], ["YT_CHANNEL", 50, 20]],
                }
            if dims == "elapsedVideoTimeRatio":
                return {
                    "columnHeaders": [{"name": "elapsedVideoTimeRatio"}, {"name": "audienceWatchRatio"}, {"name": "relativeRetentionPerformance"}],
                    "rows": [[0.10, 0.90, 0.85], [0.11, 0.78, 0.80]],
                }
            return {"columnHeaders": [], "rows": []}

        an = FakeAnalyticsSvc(full_analytics)
        res = telemetry.pull_channel_telemetry(
            "mode_b", CH, self.ledger, include_retention=True, api=api, analytics_svc=an
        )
        self.assertEqual(res["analytics_status"], "OK")
        self.assertEqual(res["retention_drops_count"], 1)
        v = res["videos"][0]
        self.assertEqual(v["views_analytics"], 1000)
        self.assertEqual(v["engaged_views"], 536)
        self.assertAlmostEqual(v["stayed_rate_pct"], 53.6, places=2)
        self.assertEqual(v["shorts_feed_views"], 950)

        # the whole curve stays with the render, for the reward-map analysis (studio/drawn/rewards.py)
        curve = json.loads((render_dir / "retention_curve.json").read_text(encoding="utf-8"))
        self.assertEqual([p["elapsedVideoTimeRatio"] for p in curve["points"]], [0.10, 0.11])
        self.assertEqual(curve["duration"], 40.0)

        drops = self.ledger.retention_drops_for("l8LWu_8ww0w")
        self.assertEqual(len(drops), 1)
        self.assertEqual(drops[0]["words_at_drop"], "plasma")
        self.assertEqual(drops[0]["shot_index"], 2)
        self.assertEqual(drops[0]["asset_key"], "nasa_images:PLASMA_9")

        self.ledger.record_experiment({
            "channel": "mode_b", "video_id": "l8LWu_8ww0w", "render_id": "r-full",
            "length_arm": "STANDARD", "hook_archetype": "mystery", "publish_hour_utc": 20, "score_72h": 88.5,
        })
        exps = self.ledger.list_experiments("mode_b")
        self.assertEqual(len(exps), 1)
        self.assertEqual(exps[0]["length_arm"], "STANDARD")

    def test_extract_retention_spikes_and_behavioral_diagnosis_rules(self):
        from studio import telemetry

        curve = [
            {"elapsedVideoTimeRatio": 0.10, "audienceWatchRatio": 0.90},
            {"elapsedVideoTimeRatio": 0.15, "audienceWatchRatio": 0.78},
            {"elapsedVideoTimeRatio": 0.60, "audienceWatchRatio": 0.72},
            {"elapsedVideoTimeRatio": 0.62, "audienceWatchRatio": 0.81},
        ]
        spikes = telemetry.extract_retention_spikes(None, 40.0, curve)
        self.assertEqual(len(spikes), 1)
        self.assertAlmostEqual(spikes[0]["delta"], 0.09, places=3)
        self.assertIn("rewatch/share OR viewer confusion", spikes[0]["interpretation_note"])

        # 1. Low exposure with healthy stayed & APV -> DO NOT rewrite hook
        d_low = telemetry.diagnose_video_behavior(
            {"views_data": 90, "views_analytics": 85, "stayed_rate_pct": 64.0, "avp_pct": 78.0, "shorts_feed_views": 70}
        )
        self.assertEqual(d_low["code"], "LOW_EXPOSURE_DO_NOT_REWRITE_HOOK")

        # 2. Weak 0-1s stop -> WEAK_0_1S_STOP
        d_stop = telemetry.diagnose_video_behavior(
            {"views_data": 500, "views_analytics": 480, "stayed_rate_pct": 42.0, "avp_pct": 70.0, "shorts_feed_views": 450}
        )
        self.assertEqual(d_stop["code"], "WEAK_0_1S_STOP")

        # 3. 10-20% Second Decision drop -> SECOND_DECISION_DROP_10_20_PCT
        drops = telemetry.map_retention_drops(None, 40.0, curve)
        drops[0]["words_at_drop"] = "The easy guess is"
        d_sec = telemetry.diagnose_video_behavior(
            {"views_data": 500, "views_analytics": 500, "stayed_rate_pct": 62.0, "avp_pct": 68.0, "shorts_feed_views": 480},
            drops,
        )
        self.assertEqual(d_sec["code"], "SECOND_DECISION_DROP_10_20_PCT")
        self.assertIn("The easy guess is", d_sec["prescription"])

        # 4. High APV but low engagement/subs -> SATISFACTION_GAP_HIGH_APV_LOW_ACTION
        d_sat = telemetry.diagnose_video_behavior(
            {"views_data": 800, "views_analytics": 800, "engaged_views": 520, "stayed_rate_pct": 65.0,
             "avp_pct": 88.0, "shorts_feed_views": 760, "likes": 3, "comments": 0, "shares": 0, "subs_gained": 0}
        )
        self.assertEqual(d_sat["code"], "SATISFACTION_GAP_HIGH_APV_LOW_ACTION")


if __name__ == "__main__":
    unittest.main()
