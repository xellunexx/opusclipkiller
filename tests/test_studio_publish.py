"""Publisher gates with a fake YouTube API (no network)."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import publish, vault, youtube  # noqa: E402
from studio.config import Channel  # noqa: E402
from studio.publish import TRUSTED_EVIDENCE_VERSION  # noqa: E402
from studio.ledger import Ledger, utc_now  # noqa: E402
from studio.media import sha256_file  # noqa: E402
from test_studio_gates import script_dict  # noqa: E402

def expanded_doc(**surfaces):
    """The part of a render's expanded.json that publish reads (surfaces + the CLI's own source lines)."""
    s = script_dict()
    g = {"title": s["title"], "hook_text": s["hook_text"], "description": s["description"], "tag[0]": "sun"}
    g.update(surfaces)
    return {"schema": "studio.expanded.v1", "surfaces": g,
            "cli_lines": {"sources": ["\"Solar flares release energy in minutes.\" (https://science.nasa.gov/sun/)"],
                          "series": [], "agencies": ["NASA"], "accessed": "2026-12-04"}}


CH = Channel(kind="mode_b", label="t", vault_dir="unused", theme="t", voice="am_michael", speed=1.1, daily_cap=1,
             soak_hours=6, category_id="28", sources=["nasa_images"],
             source_domains={"nasa.gov": "NASA"})


class FakeAPI:
    inserts = 0
    updates = 0
    seen_channel = "UC_GOOD"
    insert_channel = "UC_GOOD"

    def __init__(self, name, ch, ledger, creds=None):
        self.name, self.ledger = name, ledger
        self.verified_id = None
        self.project = "111"

    def whoami(self):
        return FakeAPI.seen_channel, "title"

    def verify(self):
        real = youtube.ChannelAPI.verify
        return real(self)

    def insert_private(self, path, snippet, **kw):
        FakeAPI.inserts += 1
        FakeAPI.last_kw = kw
        return {"response": {"id": "VID1", "snippet": {"channelId": FakeAPI.insert_channel},
                             "status": {"privacyStatus": "private"}}, "started": True}

    privacy: dict = {}

    def videos_status(self, ids):
        return {i: {"id": i, "snippet": {"channelId": "UC_GOOD"},
                    "status": {"privacyStatus": FakeAPI.privacy.get(i, "private"), "uploadStatus": "processed"},
                    "contentDetails": {}}
                for i in ids}

    def set_privacy(self, vid, st, privacy):
        FakeAPI.updates += 1
        FakeAPI.privacy[vid] = privacy
        return {}

    thumbs: list = []
    thumb_fail: str | None = None

    def set_thumbnail(self, vid, path):
        if FakeAPI.thumb_fail:
            raise RuntimeError(FakeAPI.thumb_fail)
        FakeAPI.thumbs.append((vid, Path(path).name))
        return {"items": [{"default": {"url": "x"}}]}

    comments: list = []
    comment_fail: str | None = None

    def insert_comment(self, vid, text):
        if FakeAPI.comment_fail:
            raise RuntimeError(FakeAPI.comment_fail)
        FakeAPI.comments.append((vid, text))
        return {"id": "C1"}


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.ledger = Ledger(d / "l.sqlite3")
        work = d / "r1"
        work.mkdir()
        (work / "script.json").write_text(json.dumps(script_dict()), encoding="utf-8")
        video = work / "final.mp4"
        video.write_bytes(b"fake mp4 bytes")
        exp = expanded_doc()
        exp_bytes = json.dumps(exp, sort_keys=True, separators=(",", ":")).encode("utf-8")
        (work / "expanded.json").write_bytes(exp_bytes)
        receipt = {"beats": [{"asset_key": "nasa_images:GSFC_A", "title": "Sun clip"}],
                   "caption_source": "script_text_aligned_to_asr",
                   "evidence": {"version": TRUSTED_EVIDENCE_VERSION, "ok": True,
                                "expanded_sha256": hashlib.sha256(exp_bytes).hexdigest(), "drawn": {"ok": True}}}
        self.ledger.record_render({"render_id": "r1", "channel": "mode_b", "topic_key": "sun-flare-test",
                                   "script_sha256": sha256_file(work / "script.json"), "video_path": str(video),
                                   "video_sha256": sha256_file(video), "receipt_json": receipt, "qc_json": {},
                                   "status": "QC_PASSED", "created_at": utc_now()})
        self.ledger.set_pin("mode_b", "UC_GOOD", "good", {"project": "111"})
        FakeAPI.inserts = FakeAPI.updates = 0
        FakeAPI.seen_channel = FakeAPI.insert_channel = "UC_GOOD"
        FakeAPI.privacy = {}
        self.patch = mock.patch.object(publish, "ChannelAPI", FakeAPI)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_happy_path_uploads_private_once(self):
        res = publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual((res["video_id"], res["privacy"], FakeAPI.inserts), ("VID1", "private", 1))
        with self.assertRaises(publish.Refused):  # same render again, and the daily cap
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(FakeAPI.inserts, 1)

    def test_the_renders_thumbnail_is_set_after_the_upload(self):
        work = Path(self.ledger.get_render("r1")["video_path"]).parent
        (work / "thumbnail.jpg").write_bytes(b"jpeg")
        FakeAPI.thumbs, FakeAPI.thumb_fail = [], None
        res = publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(FakeAPI.thumbs, [("VID1", "thumbnail.jpg")])
        self.assertEqual(res["thumbnail"], "set")

    def test_a_refused_thumbnail_leaves_the_upload_standing(self):
        work = Path(self.ledger.get_render("r1")["video_path"]).parent
        (work / "thumbnail.jpg").write_bytes(b"jpeg")
        FakeAPI.thumbs, FakeAPI.thumb_fail = [], "403 custom thumbnails not allowed"
        try:
            res = publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        finally:
            FakeAPI.thumb_fail = None
        self.assertEqual(res["video_id"], "VID1")
        self.assertIn("not allowed", res["thumbnail_error"])
        with self.ledger.connect() as con:
            self.assertIn("PRIVATE", con.execute("SELECT status FROM uploads").fetchone()[0])

    def test_a_new_thumbnail_goes_to_the_renders_uploaded_video_without_a_re_upload(self):
        publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        work = Path(self.ledger.get_render("r1")["video_path"]).parent
        (work / "thumbnail.jpg").write_bytes(b"jpeg")
        FakeAPI.thumbs, FakeAPI.thumb_fail = [], None
        res = publish.set_render_thumbnail("mode_b", CH, self.ledger, "r1")
        self.assertEqual((res["video_id"], FakeAPI.thumbs, FakeAPI.inserts), ("VID1", [("VID1", "thumbnail.jpg")], 1))
        with self.assertRaises(publish.Refused):        # a render that was never uploaded has no video to set
            publish.set_render_thumbnail("mode_b", CH, self.ledger, "nope")

    def test_guard_mismatch_halts_with_zero_inserts(self):
        FakeAPI.seen_channel = "UC_OTHER"
        with self.assertRaises(youtube.WrongChannel):
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(FakeAPI.inserts, 0)
        self.assertEqual(self.ledger.get_halt("mode_b")["reason"], "WRONG_CHANNEL")
        with self.ledger.connect() as con:
            self.assertEqual(con.execute("SELECT status FROM uploads").fetchone()[0], "RELEASED_BEFORE_UPLOAD")

    def test_wrong_channel_in_insert_response_halts(self):
        FakeAPI.insert_channel = "UC_OTHER"
        with self.assertRaises(youtube.WrongChannel):
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(self.ledger.get_halt("mode_b")["reason"], "WRONG_CHANNEL_UPLOADED")

    def test_halted_channel_refuses_before_any_api(self):
        self.ledger.halt("mode_b", "TEST")
        with self.assertRaises(publish.Refused):
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(FakeAPI.inserts, 0)

    def test_changed_bytes_refused(self):
        Path(self.ledger.get_render("r1")["video_path"]).write_bytes(b"tampered")
        with self.assertRaises(publish.Refused):
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(FakeAPI.inserts, 0)

    def test_sweep_publishes_clean_after_soak_and_halts_on_hazard(self):
        publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        res = publish.sweep_channel("mode_b", CH, self.ledger, dry_run=False)
        self.assertEqual(res, {"due": 0})  # not soaked yet
        with self.ledger.connect() as con:
            con.execute("UPDATE uploads SET uploaded_at='2000-01-01T00:00:00+00:00'")
        res = publish.sweep_channel("mode_b", CH, self.ledger, dry_run=False)
        self.assertEqual(res["report"][0]["action"], "published")
        self.assertEqual(FakeAPI.updates, 1)

    def test_hold_uploads_private_unscheduled_and_sweep_never_publishes_it(self):
        sched = CH.model_copy(update={"soak_mode": "scheduled_publish_at"})
        res = publish.publish_render("mode_b", sched, self.ledger, "r1", log=lambda *_: None, hold=True)
        self.assertEqual((res["privacy"], FakeAPI.last_kw.get("publish_at")), ("private", None))
        self.assertNotIn("publish_at", res)
        with self.ledger.connect() as con:
            con.execute("UPDATE uploads SET uploaded_at='2000-01-01T00:00:00+00:00'")
            self.assertEqual(con.execute("SELECT status FROM uploads").fetchone()[0], "PRIVATE_HOLD")
        self.assertEqual(publish.sweep_channel("mode_b", sched, self.ledger, dry_run=False), {"due": 0})
        self.assertEqual(FakeAPI.updates, 0)

    def test_held_upload_made_public_by_hand_reconciles_to_public_manual(self):
        manual = CH.model_copy(update={"allow_manual_public": True})
        publish.publish_render("mode_b", manual, self.ledger, "r1", log=lambda *_: None, hold=True)
        FakeAPI.privacy["VID1"] = "public"
        res = publish.reconcile_uploads("mode_b", manual, self.ledger, apply=True)
        self.assertEqual([r["from_status"] for r in res["reconciled"]], ["PRIVATE_HOLD"])
        with self.ledger.connect() as con:
            self.assertEqual(con.execute("SELECT status FROM uploads").fetchone()[0], "PUBLIC_MANUAL")


    def test_script_edited_after_render_refused(self):
        sp = Path(self.ledger.get_render("r1")["video_path"]).with_name("script.json")
        sp.write_text(json.dumps(script_dict(title="An edited title with $99 in it")), encoding="utf-8")
        with self.assertRaisesRegex(publish.Refused, "script.json changed"):
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(FakeAPI.inserts, 0)

    def _drop_evidence(self):
        rr = self.ledger.get_render("r1")
        rec = json.loads(rr["receipt_json"])
        rec.pop("evidence")
        self.ledger.update_render_receipt("r1", rec)

    def test_render_without_evidence_refused(self):
        self._drop_evidence()
        with self.assertRaisesRegex(publish.Refused, "evidence"):
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(FakeAPI.inserts, 0)

    def _patch_receipt(self, fn):
        rr = self.ledger.get_render("r1")
        rec = json.loads(rr["receipt_json"])
        fn(rec)
        self.ledger.update_render_receipt("r1", rec)

    def test_older_or_partial_proofs_refused(self):
        cases = {
            "v2 proof": lambda r: r["evidence"].update(version=2),
            "no expanded sha": lambda r: r["evidence"].pop("expanded_sha256"),
            "frames not proven": lambda r: r["evidence"].update(drawn={"ok": False}),
            "no drawn record": lambda r: r["evidence"].pop("drawn"),
            "asr captions": lambda r: r.update(caption_source="asr"),
        }
        good = json.loads(self.ledger.get_render("r1")["receipt_json"])
        for name, fn in cases.items():
            with self.subTest(name):
                self.ledger.update_render_receipt("r1", json.loads(json.dumps(good)))
                self._patch_receipt(fn)
                with self.assertRaisesRegex(publish.Refused, "evidence"):
                    publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
                self.assertEqual(FakeAPI.inserts, 0)

    def test_expanded_json_edited_after_render_refused(self):
        p = Path(self.ledger.get_render("r1")["video_path"]).with_name("expanded.json")
        doc = json.loads(p.read_bytes())
        doc["surfaces"]["title"] = "A different title nobody checked at all"
        p.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaisesRegex(publish.Refused, "EXPANDED_SHA_MISMATCH"):
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        p.unlink()
        with self.assertRaisesRegex(publish.Refused, "EXPANDED_SHA_MISMATCH"):
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(FakeAPI.inserts, 0)

    def test_min_gap_refuses_before_any_api(self):
        ch = CH.model_copy(update={"daily_cap": 5, "min_gap_hours": 40.0})  # the cap alone would allow it
        fake_upload(self.ledger, "r0", hours_ago=10)
        with self.assertRaisesRegex(publish.Refused, "MIN_GAP"):
            publish.publish_render("mode_b", ch, self.ledger, "r1", log=lambda *_: None)
        self.assertEqual(FakeAPI.inserts, 0)

    def test_force_bypasses_cadence_checks_only(self):
        ch = CH.model_copy(update={"daily_cap": 1, "min_gap_hours": 40.0})
        fake_upload(self.ledger, "r0", hours_ago=1)  # trips both daily_cap and MIN_GAP
        res = publish.publish_render("mode_b", ch, self.ledger, "r1", log=lambda *_: None, force=True)
        self.assertEqual((res["video_id"], res["privacy"], FakeAPI.inserts), ("VID1", "private", 1))

    def test_force_still_respects_halt_and_duplicate_topic(self):
        ch = CH.model_copy(update={"daily_cap": 1, "min_gap_hours": 40.0})
        self.ledger.halt("mode_b", "MANUAL_HALT")
        with self.assertRaisesRegex(publish.Refused, "halted"):
            publish.publish_render("mode_b", ch, self.ledger, "r1", log=lambda *_: None, force=True)
        with self.ledger.connect(immediate=True) as con:
            con.execute("DELETE FROM halts WHERE channel='mode_b'")
        publish.publish_render("mode_b", ch, self.ledger, "r1", log=lambda *_: None, force=True)
        with self.assertRaisesRegex(publish.Refused, "already has an upload row"):
            publish.publish_render("mode_b", ch, self.ledger, "r1", log=lambda *_: None, force=True)

    def _earlier_version(self, status):
        # operator 2026-12-18: a new render of a topic whose first upload is still private
        self.ledger.record_render({"render_id": "r0", "channel": "mode_b", "topic_key": "sun-flare-test",
                                   "script_sha256": "0" * 64, "video_path": "unused", "video_sha256": "0" * 64,
                                   "receipt_json": {}, "qc_json": {}, "status": "QC_PASSED", "created_at": utc_now()})
        with self.ledger.connect(immediate=True) as con:
            con.execute("INSERT INTO uploads(upload_id, render_id, channel, status, claim_owner, claimed_at) "
                        "VALUES('up-r0','r0','mode_b',?,'test','2000-01-01T00:00:00+00:00')", (status,))

    def test_hold_force_uploads_a_new_version_of_a_topic_still_private(self):
        self._earlier_version("PRIVATE_HOLD")
        res = publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None, force=True, hold=True)
        self.assertEqual((res["privacy"], FakeAPI.inserts), ("private", 1))

    def test_a_topic_already_public_or_without_hold_force_stays_refused(self):
        self._earlier_version("PUBLIC_MANUAL")
        with self.assertRaisesRegex(publish.Refused, "TOPIC_ALREADY_UPLOADED"):
            publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None, force=True, hold=True)
        with self.ledger.connect(immediate=True) as con:
            con.execute("UPDATE uploads SET status='PRIVATE_HOLD' WHERE upload_id='up-r0'")
        for kw in ({"force": True}, {"hold": True}, {}):
            with self.assertRaisesRegex(publish.Refused, "TOPIC_ALREADY_UPLOADED"):
                publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None, **kw)
        self.assertEqual(FakeAPI.inserts, 0)

    def test_sweep_holds_upload_without_evidence(self):
        publish.publish_render("mode_b", CH, self.ledger, "r1", log=lambda *_: None)
        self._drop_evidence()  # e.g. a video uploaded before the evidence gate existed
        with self.ledger.connect() as con:
            con.execute("UPDATE uploads SET uploaded_at='2000-01-01T00:00:00+00:00'")
        res = publish.sweep_channel("mode_b", CH, self.ledger, dry_run=False)
        self.assertEqual(res["report"][0]["action"], "hold_no_evidence")
        self.assertEqual(FakeAPI.updates, 0)
        self.assertIsNone(self.ledger.get_halt("mode_b"))


def fake_upload(ledger: Ledger, render_id: str, *, hours_ago: float, channel: str = "mode_b",
                status: str = "PRIVATE_SOAKING") -> None:
    """An earlier upload claim of `channel`, made `hours_ago` hours before now."""
    ledger.record_render({"render_id": render_id, "channel": channel, "topic_key": f"t-{render_id}",
                          "script_sha256": "0" * 64, "video_path": "unused", "video_sha256": "0" * 64,
                          "receipt_json": {}, "qc_json": {}, "status": "QC_PASSED", "created_at": utc_now()})
    claimed = (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat()
    with ledger.connect(immediate=True) as con:
        con.execute("INSERT INTO uploads(upload_id, render_id, channel, status, claim_owner, claimed_at) "
                    "VALUES(?,?,?,?,?,?)", (f"up-{render_id}", render_id, channel, status, "test", claimed))


class Cadence(unittest.TestCase):
    """Operator decision 2026-12-04: one Short per channel every 40 hours (`min_gap_hours`)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "l.sqlite3")
        self.ch = CH.model_copy(update={"min_gap_hours": 40.0})

    def tearDown(self):
        self.tmp.cleanup()

    def test_real_channels_gap(self):
        """The recipe of 2026-12-19 dropped the upload-count frame on mode_b; the original channel keeps 24 h."""
        from studio.config import load_channels
        chs = load_channels()
        self.assertEqual({n: c.min_gap_hours for n, c in chs.items()}, {"mode_b": 0.0, "original": 24.0})
        self.assertEqual({n: c.daily_cap for n, c in chs.items()}, {"mode_b": 0, "original": 1})

    def test_daily_cap_zero_is_no_cap(self):
        ch = self.ch.model_copy(update={"daily_cap": 0, "min_gap_hours": 0.0})
        for k in range(3):
            fake_upload(self.ledger, f"z{k}", hours_ago=1)
        with self.ledger.connect() as con:
            probs = publish._claim_problems(con, "mode_b", ch, {"render_id": "new", "topic_key": "fresh-topic"},
                                            force=False, hold=False)
        self.assertFalse([p for p in probs if "daily cap" in p], probs)

    def test_no_upload_yet_is_due(self):
        s = publish.next_slot(self.ledger, "mode_b", self.ch)
        self.assertTrue(s["due"])
        self.assertIsNone(s["last_claimed_at"])

    def test_due_only_after_the_gap(self):
        now = datetime.now(timezone.utc)
        fake_upload(self.ledger, "a", hours_ago=39)
        s = publish.next_slot(self.ledger, "mode_b", self.ch, now=now)
        self.assertFalse(s["due"])
        self.assertAlmostEqual((datetime.fromisoformat(s["next_due_at"]) - now).total_seconds(), 3600, delta=5)
        self.assertTrue(publish.next_slot(self.ledger, "mode_b", self.ch, now=now + timedelta(minutes=61))["due"])

    def test_released_claims_and_other_channels_do_not_count(self):
        fake_upload(self.ledger, "a", hours_ago=1, status="RELEASED_BEFORE_UPLOAD")
        fake_upload(self.ledger, "b", hours_ago=1, channel="original")
        self.assertTrue(publish.next_slot(self.ledger, "mode_b", self.ch)["due"])

    def test_no_gap_configured_is_always_due(self):
        fake_upload(self.ledger, "a", hours_ago=0.1)
        self.assertTrue(publish.next_slot(self.ledger, "mode_b", CH)["due"])


class HazardRules(unittest.TestCase):
    def base(self, **status):
        st = {"privacyStatus": "private", "uploadStatus": "processed"}
        st.update(status)
        return {"snippet": {"channelId": "UC"}, "status": st, "contentDetails": {}}

    def test_clean(self):
        self.assertEqual(publish.hazards(self.base(), "UC"), [])

    def test_each_hazard(self):
        cases = {
            "missing": (None, "VIDEO_MISSING"),
            "rejected": (self.base(rejectionReason="copyright", uploadStatus="rejected"), "REJECTED:copyright"),
            "region": ({**self.base(), "contentDetails": {"regionRestriction": {"blocked": ["DE"]}}},
                       "REGION_RESTRICTED"),
            "privacy": (self.base(privacyStatus="public"), "PRIVACY_CHANGED:public"),
            "channel": ({**self.base(), "snippet": {"channelId": "UC_X"}}, "CHANNEL:UC_X"),
        }
        for name, (item, expected) in cases.items():
            with self.subTest(name):
                self.assertIn(expected, publish.hazards(item, "UC"))


class BindAndVault(unittest.TestCase):
    def test_project_number(self):
        self.assertEqual(vault.project_number("123456789012-abc.apps.googleusercontent.com"), "123456789012")
        self.assertIsNone(vault.project_number("abc-def"))
        self.assertIsNone(vault.project_number(None))

    def test_same_channel_or_project_refused(self):
        with tempfile.TemporaryDirectory() as d:
            led = Ledger(Path(d) / "l.sqlite3")
            led.set_pin("original", "UC_OLD", "old", {"project": "222"})
            with self.assertRaises(publish.Refused):
                publish._check_against_others(led, "mode_b", "UC_OLD", "333")
            with self.assertRaises(publish.Refused):
                publish._check_against_others(led, "mode_b", "UC_NEW", "222")
            publish._check_against_others(led, "mode_b", "UC_NEW", "333")  # passes

    def test_vault_roundtrip_and_no_implicit_mkdir(self):
        with tempfile.TemporaryDirectory() as d:
            missing = Path(d) / "nope"
            with self.assertRaises(FileNotFoundError):
                vault.Vault(missing)
            self.assertFalse(missing.exists())
            v = vault.Vault(missing, create=True)
            v.store_json("x", {"a": 1})
            self.assertEqual(v.load_json("x"), {"a": 1})
            self.assertNotIn(b'"a"', (missing / "x.dpapi").read_bytes())  # encrypted on disk

    def test_channel_tags_ride_on_every_upload(self):
        # operator 2026-12-18: "authentic" and "unique" on every Short of the channel, as tags
        ch = CH.model_copy(update={"tags": ["authentic", "unique"]})
        doc = expanded_doc(**{f"tag[{k}]": f"t{k}" for k in range(15)})
        sn = publish.build_snippet(doc, {"beats": []}, ch)
        self.assertEqual(sn["tags"][-2:], ["authentic", "unique"])
        self.assertEqual(len(sn["tags"]), 15)
        sn = publish.build_snippet(expanded_doc(**{"tag[1]": "Authentic"}), {"beats": []}, ch)
        self.assertEqual(sn["tags"], ["sun", "Authentic", "unique"])     # no tag twice, whatever its case

    def test_snippet_has_credits_and_no_endorsement(self):
        sn = publish.build_snippet(expanded_doc(), {"beats": [{"asset_key": "nasa_images:GSFC_A", "title": "Sun clip"}]},
                                   CH)
        self.assertIn("Sun clip (GSFC_A)", sn["description"])
        self.assertIn("not endorsed by NASA", sn["description"])
        self.assertIn('"Solar flares release energy in minutes." (NASA)', sn["description"])  # named, no link
        self.assertNotIn("http", sn["description"])
        self.assertEqual(sn["categoryId"], "28")
        self.assertEqual(sn["tags"], ["sun"])

    def test_snippet_refuses_unexpanded_text_and_bad_title(self):
        with self.assertRaises(Exception):  # a placeholder that reached the surface is never published as text
            publish.build_snippet(expanded_doc(title="Eggs cost {d:now.to} now, here is why"), {"beats": []}, CH)
        with self.assertRaisesRegex(ValueError, "TITLE_LEN"):
            publish.build_snippet(expanded_doc(title="Short"), {"beats": []}, CH)
        with self.assertRaisesRegex(ValueError, "DESCRIPTION_TOO_LONG"):  # raised, never cut
            publish.build_snippet(expanded_doc(description="x" * 4800), {"beats": []}, CH)  # + CLI lines > 4900 B

    def test_original_snippet_names_bls_only_when_a_series_was_drawn(self):
        och = Channel(kind="original", label="o", vault_dir="unused2", theme="t", voice="am_michael", speed=1.1,
                      daily_cap=1, soak_hours=6, category_id="27", sources=["bls"], source_domains={"bls.gov": "BLS"})
        no_series = publish.build_snippet(expanded_doc(), {"created_at": "2026-12-04T00:00:00+00:00"}, och)
        self.assertNotIn("Bureau of Labor Statistics", no_series["description"])
        self.assertNotIn("cannot vouch", no_series["description"])
        doc = expanded_doc()
        doc["cli_lines"]["series"] = ["BLS series APU0000708111 (eggs, a dozen): $1.20 in Jun 2019, $6.23 in Mar 2025"]
        with_series = publish.build_snippet(doc, {"created_at": "2026-12-04T00:00:00+00:00"}, och)
        self.assertIn("Data: U.S. Bureau of Labor Statistics", with_series["description"])
        self.assertIn("cannot vouch", with_series["description"])
        self.assertIn("APU0000708111", with_series["description"])


if __name__ == "__main__":
    unittest.main()


class _Creds:
    refresh_token = "rt"
    granted_scopes = list(vault.SCOPES)

    def __init__(self, client_id):
        self.client_id = client_id

    def to_json(self):
        return json.dumps({"token": "fake", "client_id": self.client_id})


class RotateClientTests(unittest.TestCase):
    """rotate_client: a pinned channel moves to a new OAuth client only if Google returns the SAME channel."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.ledger = Ledger(d / "l.sqlite3")
        self.main = d / "main"
        self.stage = d / "stage"
        self.ch = Channel(kind="mode_b", label="t", vault_dir=str(self.main), theme="t", voice="am_michael",
                          speed=1.1, daily_cap=1, soak_hours=6, category_id="28", sources=["nasa_images"],
             source_domains={"nasa.gov": "NASA"})
        mv = vault.Vault(self.main, create=True)
        mv.store_json("client_secrets", {"installed": {"client_id": "111-old.apps.googleusercontent.com"}})
        mv.store_json("youtube_token", {"token": "old"})
        vault.Vault(self.stage, create=True).store_json(
            "client_secrets", {"installed": {"client_id": "999-new.apps.googleusercontent.com"}})
        self.ledger.set_pin("mode_b", "UC_GOOD", "good", {"method": "interactive_consent", "project": "111"})
        FakeAPI.seen_channel = "UC_GOOD"
        self.patch = mock.patch.object(publish, "ChannelAPI", FakeAPI)
        self.patch.start()
        self.consent_calls = 0

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def consent(self, cfg, **kw):
        self.consent_calls += 1
        return _Creds(cfg["installed"]["client_id"])

    def rotate(self):
        return publish.rotate_client("mode_b", self.ch, self.ledger, self.stage, consent=self.consent)

    def main_state(self):
        mv = vault.Vault(self.main)
        return mv.load_json("client_secrets"), mv.load_json("youtube_token"), dict(self.ledger.get_pin("mode_b"))

    def test_happy_path_swaps_client_keeps_channel(self):
        res = self.rotate()
        cfg, tok, pin = self.main_state()
        self.assertEqual(cfg["installed"]["client_id"], "999-new.apps.googleusercontent.com")
        self.assertEqual(tok["client_id"], "999-new.apps.googleusercontent.com")
        self.assertEqual(pin["channel_id"], "UC_GOOD")
        ev = json.loads(pin["evidence_json"])
        self.assertEqual((ev["project"], ev["previous_projects"], ev["method"]), ("999", ["111"], "client_rotation"))
        self.assertEqual(res["channel_id"], "UC_GOOD")
        self.assertEqual(len(list(self.main.glob("client_secrets.dpapi.bak-*"))), 1)
        self.assertEqual(len(list(self.main.glob("youtube_token.dpapi.bak-*"))), 1)
        self.assertFalse((self.stage / "client_secrets.dpapi").exists())

    def test_other_channel_refused_and_nothing_stored(self):
        before = self.main_state()
        FakeAPI.seen_channel = "UC_OTHER"
        with self.assertRaises(publish.Refused):
            self.rotate()
        self.assertEqual(self.main_state(), before)
        self.assertTrue((self.stage / "client_secrets.dpapi").exists())

    def test_unpinned_refused_before_consent(self):
        with self.assertRaises(publish.Refused):
            publish.rotate_client("original", self.ch, self.ledger, self.stage, consent=self.consent)
        self.assertEqual(self.consent_calls, 0)

    def test_same_project_refused_before_consent(self):
        vault.Vault(self.stage).store_json("client_secrets", {"installed": {"client_id": "111-again.apps.googleusercontent.com"}})
        with self.assertRaises(publish.Refused):
            self.rotate()
        self.assertEqual(self.consent_calls, 0)

    def test_project_of_another_channel_refused_before_consent(self):
        self.ledger.set_pin("original", "UC_OLD", "old", {"project": "999"})
        with self.assertRaises(publish.Refused):
            self.rotate()
        self.assertEqual(self.consent_calls, 0)
