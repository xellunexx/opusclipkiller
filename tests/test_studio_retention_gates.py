"""Slice 4 adversarial tests: Hook Punch Gate, Loop-Seam Check, Peak-Window Scheduling,
MAX_DESC_BYTES-safe Hashtags, and shifted original charts with v2 hook band.
Rule J compliant: synthetic inputs only, tempfile.TemporaryDirectory, zero network, zero sleeps."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import assemble, charts, publish, script as script_mod  # noqa: E402
from studio.config import Channel  # noqa: E402
from studio.script import Mark, Script  # noqa: E402
from test_studio_gates import script_dict  # noqa: E402
from test_studio_publish import expanded_doc  # noqa: E402

PTS = [
    tuple(p)
    for p in json.loads(
        (Path(__file__).parent / "fixtures" / "APU0000708111.json").read_text(encoding="utf-8")
    )["points"]
]


def _make_channel(**overrides) -> Channel:
    base = dict(
        kind="mode_b",
        label="test",
        vault_dir="unused",
        theme="test",
        voice="am_michael",
        speed=1.1,
        daily_cap=1,
        soak_hours=24.0,
        min_gap_hours=24.0,
        category_id="28",
        sources=["nasa_images"],
        source_domains={"nasa.gov": "NASA"},
    )
    base.update(overrides)
    return Channel(**base)


class HookPunchAndLoopSeamTests(unittest.TestCase):
    def test_marathon_beat1_like_solar_flare_or_corona_refused(self):
        # 25-word Beat 1 (~6.8s) mirroring the measured l8LWu_8ww0w / f5maPLp4XdI cliff
        marathon = (
            "The sun just threw a massive coronal mass ejection bigger than our entire planet "
            "and nobody standing on Earth right now felt a single thing"
        )
        short_beat = "Plasma arches rise and snap in minutes."
        d = script_dict(
            beats=[
                {"text": marathon, "footage": "solar flare"},
                {"text": short_beat, "footage": "solar corona"},
                {"text": short_beat, "footage": "sunspot magnetic"},
                {"text": short_beat, "footage": "solar wind"},
                {"text": short_beat, "footage": "earth magnetosphere"},
                {"text": "Watch that loop again.", "footage": "aurora"},
            ]
        )
        s = Script.model_validate(d)
        probs = script_mod.beat1_punch_problems(s)
        self.assertTrue(any(p.startswith("BEAT1_TOO_LONG") for p in probs), probs)

        # Also enforced via validate(..., enforce_beat1_punch=True)
        v_probs = script_mod.validate(s, expected_channel="mode_b", enforce_beat1_punch=True)
        self.assertTrue(any(p.startswith("BEAT1_TOO_LONG") for p in v_probs), v_probs)

        # Punchy Beat 1 (<= 14 words, <= 4.2s) passes cleanly
        punchy = Script.model_validate(
            script_dict(
                beats=[
                    {"text": "It rains fire on the Sun.", "footage": "solar flare"},
                    *[{"text": short_beat, "footage": "sun"} for _ in range(5)],
                ]
            )
        )
        self.assertEqual(script_mod.beat1_punch_problems(punchy), [])

    def test_loop_seam_check_flags_signoff_or_long_outro(self):
        base_beats = [
            {"text": "It rains fire on the Sun.", "footage": "solar flare"},
            {"text": "Hot plasma climbs magnetic loops.", "footage": "solar corona"},
            {"text": "Then it cools and falls back.", "footage": "sunspot"},
        ]
        signoff_script = Script.model_validate(
            script_dict(beats=base_beats + [{"text": "Thanks for watching and subscribe for more!", "footage": "sun"}])
        )
        probs = script_mod.loop_seam_problems(signoff_script)
        self.assertTrue(any(p.startswith("LOOP_SEAM_SIGNOFF") for p in probs), probs)

        long_outro_script = Script.model_validate(
            script_dict(
                beats=base_beats
                + [
                    {
                        "text": (
                            "And that is the complete scientific reason why astronomers keep studying "
                            "this remarkable phenomenon every single year."
                        ),
                        "footage": "sun",
                    }
                ]
            )
        )
        probs_long = script_mod.loop_seam_problems(long_outro_script)
        self.assertTrue(any(p.startswith("LOOP_SEAM_TOO_LONG") for p in probs_long), probs_long)

        clean_loop = Script.model_validate(
            script_dict(beats=base_beats + [{"text": "Which is exactly why...", "footage": "sun"}])
        )
        self.assertEqual(script_mod.loop_seam_problems(clean_loop), [])


class PeakWindowAndHashtagTests(unittest.TestCase):
    def test_peak_publish_at_never_violates_min_soak_or_dead_hours(self):
        for hour in range(24):
            for minute in (0, 1, 30, 59):
                now = datetime(2026, 12, 13, hour, minute, 0, tzinfo=timezone.utc)
                iso = publish.next_peak_publish_at(now, min_soak_hours=24.0, target_hour_utc=20)
                self.assertTrue(iso.endswith("T20:00:00Z"), f"hour={hour} min={minute} -> {iso}")
                dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
                self.assertGreaterEqual(dt, now + timedelta(hours=24.0))
                self.assertEqual((dt.hour, dt.minute, dt.second), (20, 0, 0))

    def test_snippet_hashtags_respect_max_desc_bytes(self):
        ch = _make_channel(append_hashtags=True, hashtags=["space", "nasa"])
        sn = publish.build_snippet(
            expanded_doc(),
            {"beats": [{"asset_key": "nasa_images:GSFC_A", "title": "Sun clip"}]},
            ch,
        )
        self.assertIn("#shorts", sn["description"])
        self.assertIn("#space", sn["description"])
        self.assertIn("#nasa", sn["description"])
        self.assertLessEqual(len(sn["description"].encode("utf-8")), script_mod.MAX_DESC_BYTES)

        # Near-limit description: hashtags must never push total bytes over MAX_DESC_BYTES=4900
        base_sn = publish.build_snippet(expanded_doc(description="a" * 30), {"beats": []}, _make_channel())
        overhead = len(base_sn["description"].encode("utf-8")) - 30
        tight_desc = "a" * (script_mod.MAX_DESC_BYTES - overhead - 5)
        tight_sn = publish.build_snippet(expanded_doc(description=tight_desc), {"beats": []}, ch)
        self.assertLessEqual(len(tight_sn["description"].encode("utf-8")), script_mod.MAX_DESC_BYTES)

    def test_scheduled_publish_at_mode_passes_publish_at_and_notify_flag(self):
        import hashlib
        from unittest import mock
        from studio.ledger import Ledger, utc_now
        from studio.media import sha256_file
        from studio.publish import TRUSTED_EVIDENCE_VERSION

        captured = {}

        class CaptureAPI:
            def __init__(self, name, ch, ledger, creds=None):
                self.name, self.ledger = name, ledger
                self.verified_id = "UC_SCHED"

            def verify(self):
                return "UC_SCHED"

            def insert_private(self, path, snippet, **kw):
                captured["kw"] = kw
                return {
                    "response": {
                        "id": "VID_SCHED",
                        "snippet": {"channelId": "UC_SCHED"},
                        "status": {"privacyStatus": "private"},
                    },
                    "started": True,
                }

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            led = Ledger(root / "l.sqlite3")
            led.set_pin("mode_b", "UC_SCHED", "sched", {"project": "111"})
            work = root / "r1"
            work.mkdir()
            (work / "script.json").write_text(json.dumps(script_dict()), encoding="utf-8")
            video = work / "final.mp4"
            video.write_bytes(b"mp4")
            exp = expanded_doc()
            exp_bytes = json.dumps(exp, sort_keys=True, separators=(",", ":")).encode("utf-8")
            (work / "expanded.json").write_bytes(exp_bytes)
            receipt = {
                "beats": [{"asset_key": "nasa_images:GSFC_A", "title": "Sun clip"}],
                "caption_source": "script_text_aligned_to_asr",
                "evidence": {
                    "version": TRUSTED_EVIDENCE_VERSION,
                    "ok": True,
                    "expanded_sha256": hashlib.sha256(exp_bytes).hexdigest(),
                    "drawn": {"ok": True},
                },
            }
            led.record_render(
                {
                    "render_id": "r1",
                    "channel": "mode_b",
                    "topic_key": "sun-flare-test",
                    "script_sha256": sha256_file(work / "script.json"),
                    "video_path": str(video),
                    "video_sha256": sha256_file(video),
                    "receipt_json": receipt,
                    "qc_json": {},
                    "status": "QC_PASSED",
                    "created_at": utc_now(),
                }
            )
            ch = _make_channel(
                soak_mode="scheduled_publish_at",
                schedule_peak_hour_utc=20,
                notify_subscribers=False,
            )
            with mock.patch.object(publish, "ChannelAPI", CaptureAPI):
                res = publish.publish_render("mode_b", ch, led, "r1", log=lambda *_: None)
        self.assertTrue(res["publish_at"].endswith("T20:00:00Z"))
        self.assertEqual(captured["kw"]["publish_at"], res["publish_at"])
        self.assertIs(captured["kw"]["notify_subscribers"], False)


class ShiftedChartsV2HookTests(unittest.TestCase):
    def setUp(self):
        class Sink:
            def __init__(self):
                self.stdin = self

            def write(self, b):
                pass

        self._pipe, self._finish = charts._pipe, charts._finish
        charts._pipe = lambda out: Sink()
        charts._finish = lambda proc, out: None
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "x.mp4"

    def tearDown(self):
        charts._pipe, charts._finish = self._pipe, self._finish
        self.tmp.cleanup()

    def test_original_v2_hook_zero_overlap_with_shifted_charts(self):
        # Verify shifted layout constants
        self.assertEqual(charts.TITLE_Y, 640)
        self.assertEqual(charts.AX_TOP, 740)

        # Check all 4 chart types against the v2 hook_band("mode_b") (y=396..644)
        orig_frame_check = charts.frame_check

        def v2_frame_check(fig):
            return orig_frame_check(fig, hook_kind="mode_b")

        old_fc = charts.frame_check
        charts.frame_check = v2_frame_check
        try:
            charts.counter(PTS, "A dozen eggs", "2019-06", "2025-03", 1.5, self.out, "Data: test")
            charts.line(
                PTS,
                "A dozen eggs",
                "2019-06",
                "2025-03",
                [Mark(date="2023-01", text="Bird flu"), Mark(date="2025-03", text="Record")],
                1.5,
                self.out,
                "Data: test",
            )
            charts.compare(PTS, "Shelf price", "2025-03", "2025-04", 1.5, self.out, "Data: test")
            charts.card("$1.20 to $6.23 in six years", 1.0, self.out, "Data: test")
        finally:
            charts.frame_check = old_fc

        # And assemble.hook_band("original_v2") sits below top 20% just like mode_b
        self.assertEqual(assemble.hook_band("original_v2"), assemble.hook_band("mode_b"))
        self.assertGreater(assemble.hook_band("original_v2")[0], assemble.hook_top_min())


if __name__ == "__main__":
    unittest.main()
