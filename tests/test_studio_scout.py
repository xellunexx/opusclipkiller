"""Tests for the Statistical Outlier Topic & Format Scout (studio/scout.py)."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from studio import scout
from studio.config import Channel
from studio.ledger import Ledger


class _FakeReq:
    def __init__(self, payload):
        self._payload = payload

    def execute(self):
        return self._payload


class _FakeYT:
    def __init__(self, now: datetime):
        self.calls: list[tuple[str, dict]] = []
        self.now = now

    def channels(self):
        parent = self

        class _C:
            def list(self, **kw):
                parent.calls.append(("channels.list", kw))
                h = kw["forHandle"]
                return _FakeReq({
                    "items": [{
                        "id": f"UC_{h.strip('@')}",
                        "snippet": {"title": f"Channel {h}"},
                        "contentDetails": {"relatedPlaylists": {"uploads": f"UU_{h.strip('@')}"}},
                    }]
                })
        return _C()

    def playlistItems(self):
        parent = self

        class _P:
            def list(self, **kw):
                parent.calls.append(("playlistItems.list", kw))
                pl = kw["playlistId"]
                n = 6
                return _FakeReq({"items": [{"contentDetails": {"videoId": f"{pl}_{i}"}} for i in range(n)]})
        return _P()

    def videos(self):
        parent = self

        class _V:
            def list(self, **kw):
                parent.calls.append(("videos.list", kw))
                ids = kw["id"].split(",")
                items = []
                for idx, vid in enumerate(ids):
                    is_outlier = idx == 0
                    is_small = vid.startswith("UU_small")
                    views = 120000 if (is_small and is_outlier) else (10000 if is_small else (900000 if not is_outlier else 800000))
                    title = "Zoom Out From Earth Until The Sun Vanishes" if (is_small and is_outlier) else "Daily Space Q&A Podcast Reacts"
                    pub = (parent.now - timedelta(days=5 if is_outlier else 30)).isoformat()
                    items.append({
                        "id": vid,
                        "snippet": {"title": title, "description": "scale comparison across stars", "publishedAt": pub, "tags": ["space"]},
                        "contentDetails": {"duration": "PT42S"},
                        "statistics": {"viewCount": str(views), "likeCount": str(views // 15), "commentCount": str(views // 200)},
                    })
                return _FakeReq({"items": items})
        return _V()


class ScoutTests(unittest.TestCase):
    def test_small_channel_outlier_beats_mega_channel_underperformer(self):
        now = datetime(2026, 12, 15, 3, 0, tzinfo=timezone.utc)
        small_shorts = []
        for i, v in enumerate([5000, 6000, 5500, 4800, 62000]):
            small_shorts.append({
                "video_id": f"s{i}",
                "source_handle": "@smallspace",
                "source_channel_id": "UCs",
                "source_channel_title": "Small Space",
                "title": "Zoom Out Until Jupiter Swallows 1300 Earths" if i == 4 else "Weekly Sky Update",
                "description": "planetary scale comparison",
                "published_at": (now - timedelta(days=4 if i == 4 else 40)).isoformat(),
                "duration_sec": 38,
                "views": v,
                "likes": v // 12,
                "comments": v // 150,
                "tags": ["space", "scale"],
            })
        mega_shorts = []
        for i, v in enumerate([1_000_000, 1_100_000, 950_000, 1_050_000, 750_000]):
            mega_shorts.append({
                "video_id": f"m{i}",
                "source_handle": "@megaspace",
                "source_channel_id": "UCm",
                "source_channel_title": "Mega Space",
                "title": "NASA Mars Podcast Interview Reaction",
                "description": "podcast clip",
                "published_at": (now - timedelta(days=20)).isoformat(),
                "duration_sec": 55,
                "views": v,
                "likes": v // 50,
                "comments": v // 1000,
                "tags": ["podcast"],
            })
        s_scored = scout.score_channel_shorts(small_shorts, now=now)
        m_scored = scout.score_channel_shorts(mega_shorts, now=now)

        small_top = max(s_scored, key=lambda x: x["scout_score"])
        mega_under = next(x for x in m_scored if x["video_id"] == "m4")
        self.assertEqual(small_top["video_id"], "s4")
        self.assertGreater(small_top["outlier_ratio"], 10.0)
        self.assertGreater(small_top["mad_z"], 2.0)
        self.assertEqual(small_top["archetype"], "hyperframes_ladder")
        self.assertLess(mega_under["mad_z"], 0.0)
        self.assertGreater(small_top["scout_score"], mega_under["scout_score"] + 40.0)

    def test_topic_dedup_catches_already_rendered_topics(self):
        known = {"zoom-out-earth-to-galaxy-scale", "solar-flare-magnetic-snap"}
        self.assertTrue(scout.is_topic_covered("Zoom Out From Earth To Galaxy Scale!", known))
        self.assertFalse(scout.is_topic_covered("How Heavy Is A Neutron Star Spoonful", known))

    def test_end_to_end_run_scout_persists_snapshots_and_quota_calls(self):
        now = datetime(2026, 12, 15, 3, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as d:
            ledger = Ledger(Path(d) / "ledger.sqlite3")
            ch = Channel(
                kind="mode_b",
                label="test",
                vault_dir=d,
                theme="t",
                voice="am_fenrir",
                speed=1.15,
                daily_cap=1,
                soak_hours=24,
                category_id="28",
                sources=[],
                source_domains={"nasa.gov": "NASA"},
            )
            fake_yt = _FakeYT(now)
            res = scout.run_scout(
                "mode_b",
                ch,
                ledger,
                handles=["@small", "@mega"],
                yt=fake_yt,
                now=now,
                limit=10,
            )
            self.assertEqual(res["quota_units"], 6)  # 2 * (channels + playlistItems + videos), zero search.list
            self.assertFalse(any(name == "search.list" for name, _ in fake_yt.calls))
            self.assertEqual(res["candidates"][0]["video_id"], "UU_small_0")
            self.assertGreater(res["candidates"][0]["format_fit"], 0.7)

            off = scout.run_scout("mode_b", ch, ledger, offline=True, limit=5)
            self.assertEqual(off["quota_units"], 0)
            self.assertEqual(off["candidates"][0]["video_id"], "UU_small_0")


if __name__ == "__main__":
    unittest.main()
