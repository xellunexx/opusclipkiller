"""Offline tests for scripts/yt_transcript_scraper.py (zero live network)."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import yt_transcript_scraper as scraper  # noqa: E402


SAMPLE_VTT = """WEBVTT
Kind: captions
Language: en

00:00:00.000 --> 00:00:02.500
How the <00:00:00.500><c>YouTube</c> algorithm decides

00:00:02.500 --> 00:00:05.000
How the YouTube algorithm decides
which Shorts explode past ten million views.

00:00:05.000 --> 00:00:08.000
which Shorts explode past ten million views.
First three seconds matter most.
"""


def _yt_mock(search_rows: list[tuple[str, int, str, str, str, str | None]]):
    """Build fake YouTube Data API v3 client from `(vid, views, title, dur, audio_lang, published_at)` tuples."""
    recent = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    by_id = {}
    for vid, views, title, dur, lang, pub in search_rows:
        by_id[vid] = {
            "id": vid,
            "snippet": {
                "title": title,
                "description": "Deep dive on retention and viral algorithm mechanics.",
                "channelTitle": f"Creator {vid}",
                "channelId": f"UC_{vid}",
                "publishedAt": pub or recent,
                **({"defaultAudioLanguage": lang} if lang else {}),
            },
            "contentDetails": {"duration": dur},
            "statistics": {"viewCount": str(views), "likeCount": str(views // 20), "commentCount": "100"},
        }

    search_exec = mock.MagicMock()
    search_exec.execute.return_value = {"items": [{"id": {"videoId": vid}} for vid, *_ in search_rows]}

    def videos_list(**kwargs):
        req = mock.MagicMock()
        req.execute.return_value = {"items": [by_id[v] for v in str(kwargs["id"]).split(",") if v in by_id]}
        return req

    yt = mock.MagicMock()
    yt.search.return_value.list.return_value = search_exec
    yt.videos.return_value.list.side_effect = videos_list
    return yt


class YtTranscriptScraperTests(unittest.TestCase):
    def test_is_relevant_video_filters_noise_and_keeps_creator_breakdowns(self):
        good = {
            "snippet": {"title": "Why Videos Go Viral — The YouTube Algorithm Explained", "defaultAudioLanguage": "en"},
            "contentDetails": {"duration": "PT18M30S"},
        }
        self.assertEqual(scraper.is_relevant_video(good), (True, "ok"))

        for bad_title, bad_dur, bad_lang in (
            ("Short meme", "PT12S", "en"),
            ("Viral fails compilation 2026", "PT10M", "en"),
            ("Viral Masala Imli Drink #explore #comedy #funny #shorts", "PT2M21S", ""),
            ("Can Quantum Computers Break 256-Bit AES? Grover's Algorithm Explained", "PT3M", "en"),
            ("England vs wetandies history of the match #youtubeshorts #cricket #algorithm", "PT1M30S", "en"),
            ("Taylor Swift - Official Music Video", "PT4M", "en"),
            ("How YouTube Algorithm Works in Hindi", "PT8M", "en"),
            ("Como funciona el algoritmo", "PT8M", "es"),
        ):
            ok, _ = scraper.is_relevant_video({
                "snippet": {"title": bad_title, **({"defaultAudioLanguage": bad_lang} if bad_lang else {})},
                "contentDetails": {"duration": bad_dur},
            })
            self.assertFalse(ok, bad_title)

    def test_default_fetch_does_not_call_ytdlp_on_missing_transcript(self):
        with mock.patch.object(scraper, "_fetch_via_yt_transcript_api", return_value=([], "no_transcript")), \
             mock.patch.object(scraper, "_fetch_via_yt_dlp") as mock_dlp:
            segs, reason = scraper.fetch_transcript("abc123")
        self.assertEqual((segs, reason), ([], "no_transcript"))
        mock_dlp.assert_not_called()

    def test_parse_vtt_deduplicates_rolling_captions_and_strips_tags(self):
        segs = scraper.parse_vtt(SAMPLE_VTT)
        self.assertGreaterEqual(len(segs), 3)
        joined = scraper.segments_to_text(segs)
        self.assertEqual(joined.count("which Shorts explode past ten million views."), 1)
        self.assertNotIn("<00:00", joined)
        self.assertNotIn("<c>", joined)

    def test_run_scrape_sorts_by_views_enforces_90d_backfills_and_resumes(self):
        old_pub = (datetime.now(timezone.utc) - timedelta(days=140)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = [
            ("v_low", 500_000, "How to Hook Viewers on Shorts", "PT5M", "en", None),
            ("v_old", 99_000_000, "Old YouTube Algorithm Video", "PT12M", "en", old_pub),
            ("v_nocap", 9_000_000, "YouTube Algorithm Secrets Explained", "PT12M", "en", None),
            ("v_top", 12_000_000, "MrBeast on How Videos Go Viral", "PT20M", "en", None),
            ("v_junk", 80_000_000, "Try Not To Laugh Viral TikTok Compilation", "PT10M", "en", None),
        ]
        yt = _yt_mock(rows)
        calls: list[str] = []

        def fake_fetch(vid: str):
            calls.append(vid)
            if vid == "v_nocap":
                return [], "no_transcript"
            return [{"start": 0.0, "duration": 2.0, "text": f"Transcript body for {vid}."}], "manual_en"

        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            res = scraper.run_scrape(
                yt=yt, queries=["youtube algorithm explained"], out_dir=out, top=2, days=90, delay=0.0, fetcher=fake_fetch
            )
            search_kwargs = yt.search.return_value.list.call_args.kwargs
            self.assertIn("publishedAfter", search_kwargs)
            self.assertEqual(res["collected"], 2)
            self.assertEqual([it["video_id"] for it in res["items"]], ["v_top", "v_low"])
            self.assertEqual(calls, ["v_top", "v_nocap", "v_low"])

            # Verify corpus artifacts on disk
            self.assertTrue((out / "index.json").is_file())
            self.assertTrue((out / "index.csv").is_file())
            self.assertTrue((out / "corpus.jsonl").is_file())
            self.assertTrue((out / "skipped.json").is_file())
            lines = (out / "corpus.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["video_id"], "v_top")
            with (out / "index.csv").open(encoding="utf-8-sig") as fh:
                csv_rows = list(csv.DictReader(fh))
            self.assertEqual([r["video_id"] for r in csv_rows], ["v_top", "v_low"])

            # Resume run should reuse cached JSONs cleanly without refetching v_top / v_low
            calls.clear()
            res2 = scraper.run_scrape(
                yt=yt, queries=["youtube algorithm explained"], out_dir=out, top=2, days=90, delay=0.0, fetcher=fake_fetch
            )
            self.assertEqual(res2["collected"], 2)
            self.assertEqual(calls, ["v_nocap"])

    def test_space_preset_and_discover_only_never_fetches_transcripts(self):
        rows = [
            ("s_good", 4_200_000, "Inside the Most Terrifying Black Hole in the Universe", "PT14M", "en", None),
            ("s_sleep", 9_900_000, "10 Hours Deep Space Sleep Ambient Music", "PT10H", "en", None),
            ("s_astrol", 2_000_000, "Scorpio Horoscope & Astrology Universe Reading", "PT12M", "en", None),
        ]
        yt = _yt_mock(rows)
        never_called = mock.MagicMock(side_effect=AssertionError("fetcher must not run in discover_only"))
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            res = scraper.run_scrape(
                yt=yt, queries=["black hole explained space"], out_dir=out,
                top=50, days=90, preset="space", discover_only=True, fetcher=never_called,
            )
            self.assertTrue(res["discover_only"])
            self.assertEqual([it["video_id"] for it in res["items"]], ["s_good"])
            self.assertTrue((out / "candidates.json").is_file())
            self.assertTrue((out / "index.json").is_file())
            self.assertTrue((out / "index.csv").is_file())
        never_called.assert_not_called()

    def test_from_candidates_append_preserves_prior_ranks_and_fetches_only_new(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            seed_yt = _yt_mock([
                ("v1", 2_000_000, "How to Go Viral on YouTube", "PT10M", "en", None),
                ("v2", 1_000_000, "YouTube Shorts Algorithm", "PT8M", "en", None),
            ])
            scraper.run_scrape(
                yt=seed_yt, queries=["youtube algorithm explained"], out_dir=out, top=2, delay=0.0,
                fetcher=lambda vid: ([{"start": 0.0, "duration": 2.0, "text": f"Seed {vid}"}], "manual_en"),
            )
            cands = out / "remaining_test.json"
            cands.write_text(json.dumps([
                {"video_id": "v2", "title": "Already collected", "channel": "C", "view_count": 1_000_000,
                 "like_count": 100, "comment_count": 10, "duration_sec": 480, "published_at": "2026-12-01T00:00:00Z",
                 "url": "https://www.youtube.com/watch?v=v2"},
                {"video_id": "v3", "title": "New Video Three", "channel": "C3", "view_count": 800_000,
                 "like_count": 80, "comment_count": 5, "duration_sec": 300, "published_at": "2026-12-02T00:00:00Z",
                 "url": "https://www.youtube.com/watch?v=v3"},
                {"video_id": "v4", "title": "New Video Four", "channel": "C4", "view_count": 600_000,
                 "like_count": 60, "comment_count": 5, "duration_sec": 300, "published_at": "2026-12-03T00:00:00Z",
                 "url": "https://www.youtube.com/watch?v=v4"},
            ]), encoding="utf-8")
            seen_calls: list[str] = []

            def append_fetch(vid: str):
                seen_calls.append(vid)
                return [{"start": 0.0, "duration": 2.0, "text": f"Appended {vid}"}], "auto_en"

            res = scraper.run_scrape(
                yt=None, queries=[], out_dir=out, top=2, delay=0.0,
                from_candidates=cands, append=True, fetcher=append_fetch,
            )
            self.assertEqual(seen_calls, ["v3", "v4"])
            self.assertEqual(res["collected"], 4)
            self.assertEqual(res["newly_collected"], 2)
            self.assertEqual([(it["rank"], it["video_id"]) for it in res["items"]],
                             [(1, "v1"), (2, "v2"), (3, "v3"), (4, "v4")])
            corpus_lines = [json.loads(ln) for ln in (out / "corpus.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([c["transcript"] for c in corpus_lines], ["Seed v1", "Seed v2", "Appended v3", "Appended v4"])


if __name__ == "__main__":
    unittest.main()
