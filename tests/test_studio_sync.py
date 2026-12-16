"""Adversarial Rule J tests for Slice 0: ledger-YouTube reconciliation and allow_manual_public policy."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import publish  # noqa: E402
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


def seed_upload(
    ledger: Ledger,
    render_id: str,
    video_id: str,
    *,
    channel: str = "mode_b",
    status: str = "PRIVATE_SOAKING",
    uploaded_at: str = "2026-12-01T00:00:00+00:00",
) -> str:
    receipt = {
        "evidence": {
            "version": publish.TRUSTED_EVIDENCE_VERSION,
            "ok": True,
            "expanded_sha256": "0" * 64,
            "drawn": {"ok": True},
        },
        "caption_source": "script_text_aligned_to_asr",
    }
    ledger.record_render({
        "render_id": render_id,
        "channel": channel,
        "topic_key": f"topic-{render_id}",
        "script_sha256": "0" * 64,
        "video_path": "unused.mp4",
        "video_sha256": "0" * 64,
        "receipt_json": receipt,
        "qc_json": {},
        "status": "QC_PASSED",
        "created_at": utc_now(),
    })
    upload_id = f"up-{render_id}"
    with ledger.connect(immediate=True) as con:
        con.execute(
            "INSERT INTO uploads(upload_id, render_id, channel, status, video_id, remote_channel_id, "
            "claim_owner, claimed_at, uploaded_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (upload_id, render_id, channel, status, video_id, "UC_PIN", "test-owner", uploaded_at, uploaded_at),
        )
    return upload_id


class FakeSyncAPI:
    pinned_id = "UC_PIN"
    remote_videos: list[dict] = []
    status_map: dict[str, dict] = {}
    updates = 0

    def __init__(self, name, ch, ledger, *, creds=None):
        self.name, self.ch, self.ledger = name, ch, ledger

    def verify(self) -> str:
        return self.pinned_id

    def list_uploads(self) -> list[dict]:
        return list(self.remote_videos)

    def videos_status(self, ids: list[str]) -> dict[str, dict]:
        out = {}
        for vid in ids:
            if vid in self.status_map:
                out[vid] = self.status_map[vid]
            else:
                for it in self.remote_videos:
                    if it.get("id") == vid:
                        out[vid] = it
                        break
        return out

    def set_privacy(self, video_id: str, current_status: dict, privacy: str) -> dict:
        type(self).updates += 1
        return {"id": video_id, "status": {"privacyStatus": privacy}}


def make_video(
    vid: str,
    *,
    channel_id: str = "UC_PIN",
    privacy: str = "public",
    upload_status: str = "processed",
    title: str = "Sample Video",
    rejection: str | None = None,
    region_blocked: list[str] | None = None,
) -> dict:
    st: dict = {"privacyStatus": privacy, "uploadStatus": upload_status}
    if rejection:
        st["rejectionReason"] = rejection
    cd: dict = {}
    if region_blocked:
        cd["regionRestriction"] = {"blocked": region_blocked}
    return {
        "id": vid,
        "snippet": {
            "channelId": channel_id,
            "title": title,
            "publishedAt": "2026-12-05T20:00:00Z",
        },
        "status": st,
        "contentDetails": cd,
    }


class StudioSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "ledger.sqlite3")
        self.ledger.set_pin("mode_b", "UC_PIN", "Mode B", {"method": "test"})
        FakeSyncAPI.pinned_id = "UC_PIN"
        FakeSyncAPI.remote_videos = []
        FakeSyncAPI.status_map = {}
        FakeSyncAPI.updates = 0
        self.patch = mock.patch.object(publish, "ChannelAPI", FakeSyncAPI)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_manual_public_reconciles_without_halting(self):
        ch = CH.model_copy(update={"allow_manual_public": True})
        self.assertTrue(ch.allow_manual_public)
        seed_upload(self.ledger, "r1", "ObMfnjyW77w")
        FakeSyncAPI.remote_videos = [make_video("ObMfnjyW77w", privacy="public")]

        # Dry-run makes no DB writes
        dry = publish.reconcile_uploads("mode_b", ch, self.ledger, apply=False)
        self.assertEqual(len(dry["reconciled"]), 1)
        self.assertEqual(dry["reconciled"][0]["action"], "would_reconcile")
        self.assertEqual(dry["hazards"], [])
        with self.ledger.connect() as con:
            row = con.execute("SELECT status, published_at FROM uploads WHERE video_id='ObMfnjyW77w'").fetchone()
        self.assertEqual(row["status"], "PRIVATE_SOAKING")
        self.assertIsNone(row["published_at"])
        self.assertIsNone(self.ledger.get_halt("mode_b"))

        # Apply transitions to PUBLIC_MANUAL without halting
        res = publish.reconcile_uploads("mode_b", ch, self.ledger, apply=True)
        self.assertEqual(len(res["reconciled"]), 1)
        self.assertEqual(res["reconciled"][0]["to_status"], "PUBLIC_MANUAL")
        self.assertEqual(res["hazards"], [])
        self.assertIsNone(self.ledger.get_halt("mode_b"))
        with self.ledger.connect() as con:
            row = con.execute("SELECT status, published_at FROM uploads WHERE video_id='ObMfnjyW77w'").fetchone()
        self.assertEqual(row["status"], "PUBLIC_MANUAL")
        self.assertIsNotNone(row["published_at"])

    def test_sweep_reconciles_manual_public_without_halting_or_updating(self):
        ch = CH.model_copy(update={"allow_manual_public": True})
        seed_upload(self.ledger, "r1", "ObMfnjyW77w", uploaded_at="2000-01-01T00:00:00+00:00")
        FakeSyncAPI.remote_videos = [make_video("ObMfnjyW77w", privacy="public")]

        res = publish.sweep_channel("mode_b", ch, self.ledger, dry_run=False)
        self.assertEqual(res["report"][0]["action"], "reconciled_manual_public")
        self.assertEqual(FakeSyncAPI.updates, 0)
        self.assertIsNone(self.ledger.get_halt("mode_b"))
        with self.ledger.connect() as con:
            status = con.execute("SELECT status FROM uploads WHERE video_id='ObMfnjyW77w'").fetchone()[0]
        self.assertEqual(status, "PUBLIC_MANUAL")

    def test_real_hazard_still_halts_even_when_manual_public_allowed(self):
        ch = CH.model_copy(update={"allow_manual_public": True})
        cases = {
            "rejected": (
                make_video("VID_REJ", privacy="public", upload_status="rejected", rejection="copyright"),
                "REJECTED:copyright",
            ),
            "region_restricted": (
                make_video("VID_REG", privacy="public", region_blocked=["DE"]),
                "REGION_RESTRICTED",
            ),
            "channel_mismatch": (
                make_video("VID_CH", channel_id="UC_OTHER", privacy="public"),
                "CHANNEL:UC_OTHER",
            ),
        }
        for label, (item, expected_prob) in cases.items():
            with self.subTest(label):
                with tempfile.TemporaryDirectory() as d:
                    led = Ledger(Path(d) / "l.sqlite3")
                    led.set_pin("mode_b", "UC_PIN", "Mode B", {"method": "test"})
                    seed_upload(led, f"r-{label}", item["id"])
                    FakeSyncAPI.remote_videos = [item]

                    res = publish.reconcile_uploads("mode_b", ch, led, apply=True)
                    self.assertEqual(len(res["hazards"]), 1)
                    self.assertIn(expected_prob, res["hazards"][0]["problems"])
                    halt = led.get_halt("mode_b")
                    self.assertIsNotNone(halt)
                    with led.connect() as con:
                        st = con.execute("SELECT status FROM uploads WHERE video_id=?", (item["id"],)).fetchone()[0]
                    self.assertEqual(st, "HAZARD")

    def test_manual_public_halts_when_policy_disables_it(self):
        ch = CH.model_copy(update={"allow_manual_public": False})
        seed_upload(self.ledger, "r1", "VID_PUB")
        FakeSyncAPI.remote_videos = [make_video("VID_PUB", privacy="public")]

        res = publish.reconcile_uploads("mode_b", ch, self.ledger, apply=True)
        self.assertEqual(len(res["hazards"]), 1)
        self.assertIn("PRIVACY_CHANGED:public", res["hazards"][0]["problems"])
        self.assertIsNotNone(self.ledger.get_halt("mode_b"))

    def test_untracked_youtube_video_flagged_in_sync_report(self):
        ch = CH.model_copy(update={"allow_manual_public": True})
        seed_upload(self.ledger, "r1", "l8LWu_8ww0w", status="PUBLIC")
        FakeSyncAPI.remote_videos = [
            make_video("l8LWu_8ww0w", privacy="public", title="Tracked Short"),
            make_video("rqgx-Hecqdw", privacy="public", title="final"),
        ]

        res = publish.reconcile_uploads("mode_b", ch, self.ledger, apply=True)
        self.assertEqual(len(res["external_uploads"]), 1)
        ext = res["external_uploads"][0]
        self.assertEqual(ext["video_id"], "rqgx-Hecqdw")
        self.assertEqual(ext["title"], "final")
        self.assertEqual(ext["privacy_status"], "public")
        # Ensure foreign keys were never violated and uploads table still has only the tracked upload
        with self.ledger.connect() as con:
            vids = [r[0] for r in con.execute("SELECT video_id FROM uploads")]
        self.assertEqual(vids, ["l8LWu_8ww0w"])
        self.assertIsNone(self.ledger.get_halt("mode_b"))


if __name__ == "__main__":
    unittest.main()
