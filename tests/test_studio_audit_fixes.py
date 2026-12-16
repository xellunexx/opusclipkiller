"""Comprehensive adversarial regression tests verifying all 13 verified P0 audit fixes and Phase 2/3 upgrades."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import (  # noqa: E402
    assemble,
    audio,
    cli,
    evidence,
    experiments,
    footage,
    hf,
    ladder,
    layout,
    media,
    mixer,
    publish,
    qc,
    rights,
    scale,
    scout,
    sources,
    telemetry,
    vault,
    vision,
    voice,
    youtube,
)
from studio.config import Channel  # noqa: E402
from studio.ledger import Ledger, utc_now  # noqa: E402
from studio.script import Script, validate  # noqa: E402
from test_studio_gates import script_dict  # noqa: E402


CH = Channel(
    kind="mode_b",
    label="audit-test",
    vault_dir="unused",
    theme="t",
    voice="am_fenrir",
    speed=1.15,
    daily_cap=2,
    soak_hours=6,
    category_id="28",
    sources=["nasa_images"],
    source_domains={"nasa.gov": "NASA", "science.nasa.gov": "NASA"},
)


class P0ScriptEvidenceAndRightsTests(unittest.TestCase):
    def test_p0_1_hyphen_chain_prefix_never_strips_scale_suffix(self):
        self.assertEqual(
            evidence.display_quote("Voyager 1 is 15-billion-miles away from Earth"),
            "VOYAGER 1 IS 15-billion-miles AWAY FROM EARTH",
        )
        probs, _ = evidence.excerpt_problems(
            "From $1.20 to $6.23 per dozen", "$6.23 per dozen", "card", frozenset()
        )
        self.assertTrue(any("EXCERPT_DROPS_RANGE" in p for p in probs), probs)

    def test_p0_2_fetch_page_rejects_disallowed_redirect_hop(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = Ledger(Path(d) / "l.sqlite3")
            r1 = mock.Mock(
                status_code=302,
                headers={"Location": "https://evil.example.com/trap"},
                url="https://science.nasa.gov/sun/",
            )
            fake_sess = mock.Mock()
            fake_sess.get.return_value = r1
            with self.assertRaises(ValueError) as ctx:
                sources.fetch_page(
                    ledger,
                    "https://science.nasa.gov/sun/",
                    allowed_domains={"science.nasa.gov": "NASA"},
                    session=fake_sess,
                )
            self.assertIn("evil.example.com", str(ctx.exception))

    def test_p0_3_ladder_rejects_mass_ratio_as_diameter(self):
        from test_studio_ladder import doc, expansion

        bad = doc()
        rung = bad["ladder"]["rungs"][1]  # Jupiter '11 times' wider than Earth
        fid = rung["fact"]
        for f in bad["facts"]:
            if f["id"] == fid:
                f["quote"] = "Saturn is 95 times heavier than Earth in total mass."
        bad["beats"][1]["text"] = f"Earth is {{q:earth|12,756 kilometers}} wide. But {{q:{fid}|Jupiter is 95 times heavier}}."
        rung["figure"] = "95 times"
        s = Script.model_validate(bad)
        ex = expansion(bad)
        _, lprobs = ladder.resolve(s, ex)
        self.assertTrue(any(p.startswith("LADDER_DIMENSION_MISMATCH") for p in lprobs), lprobs)

    def test_svs_credit_fields_and_tier2_attribution(self):
        v_nasa = rights.assess_nasa_record({
            "nasa_id": "PIA99999",
            "title": "Deep Galaxy Field",
            "media_type": "image",
            "description": "Courtesy of NASA/JPL-Caltech",
            "center": "JPL",
        })
        self.assertTrue(v_nasa.cleared, v_nasa.reason)
        self.assertEqual(v_nasa.tier, "ATTRIBUTION_COMMERCIAL_OK")
        self.assertEqual(v_nasa.license_url, "https://www.jpl.nasa.gov/jpl-image-use-policy/")

        v_svs_credit_deny = rights.assess_svs_record({
            "svs_id": "99998",
            "title": "Clean NASA Animation",
            "description": "Goddard visualization.",
            "credits": [{"role": "Producer", "name": "Getty Images"}],
        })
        self.assertFalse(v_svs_credit_deny.cleared)
        self.assertIn("DENY_CUE", v_svs_credit_deny.reason)


class P0AudioAndSecurityTests(unittest.TestCase):
    def test_p0_4_cosine_twist_dropout_and_pre_mux_pcm_mastering(self):
        rate = 24000
        t = np.arange(int(5.0 * rate)) / rate
        vo = (0.3 * np.sin(2 * np.pi * 200 * t) * (np.sin(2 * np.pi * 2 * t) > 0)).astype(np.float64)
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            vo_wav = work / "vo.wav"
            mix_wav = work / "mix.wav"
            master_wav = work / "mix_master.wav"
            sf.write(str(vo_wav), vo, rate, subtype="PCM_16")
            cues = [mixer.Cue("sfx_sub_drop", 0.02, -8.0, "hook"), mixer.Cue("sfx_glitch_snap", 2.5, -6.0, "twist")]
            res = mixer.master_mix(vo_wav, mix_wav, bed=audio.select_track("cosmic"), cues=cues, twist_at=2.5)
            bed_stem, brate = sf.read(str(work / "stem_bed.wav"), always_2d=True)
            # Inside dropout core [2.30, 2.47], bed must be silent (<1e-4) without a single-sample discontinuity step
            drop_core = bed_stem[int(2.30 * brate):int(2.47 * brate)]
            self.assertLess(float(np.abs(drop_core).max()), 1e-4)
            self.assertEqual(res["voice"]["chain"] is not None, True)
            info = assemble.master_loudness_wav(mix_wav, master_wav, ceiling_db=-2.5, max_true_peak_db=-1.0)
            self.assertTrue(master_wav.is_file())
            self.assertIsNotNone(info["after"])
            self.assertLessEqual(info["true_peak"], -1.0)

    def test_p0_5_verify_track_rejects_spoofed_path_and_voice_hash_required(self):
        tr = audio.get_track("cosmic_tension_pulse")
        spoofed = audio.AudioTrack(
            id=tr.id, mood=tr.mood, path=tr.path.with_name("FAKE_COPY.wav"),
            sha256=tr.sha256, license=tr.license, kind=tr.kind,
        )
        with self.assertRaises(audio.RightsError):
            audio.verify_track(spoofed)
        # Missing / tampered voice SHA must fail validation even when there is only 1 audio input
        with tempfile.TemporaryDirectory() as d:
            vw = Path(d) / "vo.wav"
            vw.write_bytes(b"real voice bytes")
            probs_bad = audio.validate_audio_inputs([{"role": "voice", "path": str(vw), "sha256": "0" * 64}])
            self.assertTrue(any("sha256 mismatch" in p for p in probs_bad), probs_bad)


class P0VisualAndQCTests(unittest.TestCase):
    def test_p0_6_layout_safe_boxes_and_timeline(self):
        bad = [layout.PlacedBox("right_rail_leak", layout.Rect(800, 400, 960, 500), 0.0, 2.0)]
        probs = layout.check_layout_timeline(bad, layout.SHORTS_9_16)
        self.assertTrue(any("LAYOUT_OUT_OF_SAFE_BOX" in p for p in probs), probs)

        overlap = [
            layout.PlacedBox("a", layout.Rect(100, 400, 500, 500), 1.0, 3.0),
            layout.PlacedBox("b", layout.Rect(200, 450, 600, 550), 2.0, 4.0),
        ]
        probs2 = layout.check_layout_timeline(overlap, layout.SHORTS_9_16)
        self.assertTrue(any("LAYOUT_COLLISION" in p for p in probs2), probs2)

        x0, y0, x1, y1 = scale.panel_box()
        self.assertGreaterEqual(x0, 48)
        self.assertLessEqual(x1, 888)
        self.assertEqual(assemble.BADGE_MAX_W, 696)

    def test_p0_7_8_raw_video_blackdetect_dhash_vision_exact(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            raw_blk = work / "raw_black.mp4"
            final_cap = work / "final_cap.mp4"
            ass = work / "cap.ass"
            ass.write_text(
                assemble.ASS_HEADER + "Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,,SUN EXPLODES SOON\n",
                encoding="utf-8",
            )
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=30:d=16",
                 "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.05:d=16",
                 "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(raw_blk)],
                check=True, capture_output=True,
            )
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", raw_blk.name, "-vf", "ass=cap.ass",
                 "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "copy", final_cap.name],
                cwd=work, check=True, capture_output=True,
            )
            res = qc.check(final_cap, raw_video=raw_blk, ass_path=ass, expected_words=["SUN", "EXPLODES", "SOON"])
            self.assertTrue(any(p.startswith("BLACK:") for p in res["problems"]), res["problems"])
            self.assertFalse(res["passed"])

            res_bad_words = qc.check(final_cap, ass_path=ass, expected_words=["SUN", "VANISHES"])
            self.assertTrue(any(p.startswith("CAPTION_PARITY:") for p in res_bad_words["problems"]))

        # dHash detects near-identical frames cleanly
        buf_a, buf_b = io.BytesIO(), io.BytesIO()
        arr = np.tile(np.linspace(0, 255, 64, dtype=np.uint8), (64, 1))
        Image.fromarray(arr).convert("RGB").save(buf_a, format="JPEG")
        Image.fromarray(np.clip(arr.astype(int) + 3, 0, 255).astype(np.uint8)).convert("RGB").save(buf_b, format="JPEG")
        self.assertLessEqual(footage.hamming64(footage.dhash64(buf_a.getvalue()), footage.dhash64(buf_b.getvalue())), 4)

        # Vision rejects wrong model tag & includes MODEL in prompt_hash
        with mock.patch.object(vision.requests, "get") as get_mock:
            get_mock.return_value = mock.Mock(json=lambda: {"models": [{"name": "qwen3-vl:32b"}]})
            get_mock.return_value.raise_for_status = mock.Mock()
            with self.assertRaises(vision.OllamaUnavailable):
                vision.ensure_ready()
        h1 = vision.prompt_hash("hello")
        with mock.patch.object(vision, "MODEL", "other-model:1b"):
            h2 = vision.prompt_hash("hello")
        self.assertNotEqual(h1, h2)

        # FOOTAGE_NO_MATCH fails closed
        picks = [{"segment": "s.mp4", "span": [0.0, 2.0], "media_type": "video", "src_w": 1920, "src_h": 1080,
                  "fit": "no_match", "asset_key": "nasa:X"}]
        with mock.patch.object(qc.media, "duration", return_value=2.0), \
                mock.patch.object(qc.media, "sharp_coverage", return_value=0.8), \
                mock.patch.object(qc.media, "loudness_and_peak", return_value=(-14.0, -2.0)):
            mb = qc.mode_b_checks(Path("."), picks, Path("missing.mp4"), max_shot=3.0)
        self.assertIn("FOOTAGE_NO_MATCH:nasa:X", mb["problems"])


class P0ControlPlaneAndYpp2027Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.ledger = Ledger(self.d / "ledger.sqlite3")
        self.ledger.set_pin("mode_b", "UC_PIN", "Mode B", {"method": "test"})

    def tearDown(self):
        self.tmp.cleanup()

    def test_p0_9_10_youtube_insert_private_wires_publish_at_notify_and_1600_quota(self):
        req = mock.Mock()
        req.next_chunk.return_value = (None, {"id": "V1"})
        cap_req = mock.Mock()
        cap_req.execute.return_value = {"id": "CAP1"}
        svc = mock.Mock()
        svc.videos.return_value.insert.return_value = req
        svc.captions.return_value.insert.return_value = cap_req
        svc.channels.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "UC_PIN", "snippet": {"title": "Mode B"}}]
        }

        vd = self.d / "vault"
        vd.mkdir()
        mp4 = self.d / "v.mp4"
        mp4.write_bytes(b"mp4")
        srt = self.d / "v.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHI\n", encoding="utf-8")

        ch = CH.model_copy(update={"vault_dir": str(vd)})
        with mock.patch.object(youtube, "build_service", return_value=svc), \
                mock.patch.object(youtube, "load_credentials", return_value=mock.Mock(client_id="123-x")), \
                mock.patch("googleapiclient.http.MediaFileUpload", return_value=mock.Mock()):
            api = youtube.ChannelAPI("mode_b", ch, self.ledger)
            api.verify()
            api.insert_private(str(mp4), {"title": "T"}, publish_at="2026-12-20T20:00:00Z", notify_subscribers=False)
            ikw = svc.videos.return_value.insert.call_args.kwargs
            self.assertEqual(ikw["body"]["status"]["publishAt"], "2026-12-20T20:00:00Z")
            self.assertFalse(ikw["notifySubscribers"])

            api.insert_caption("V1", srt)
        svc.captions.return_value.insert.assert_called_once()

        with self.ledger.connect() as con:
            calls = dict(con.execute("SELECT endpoint, units FROM api_calls").fetchall())
        self.assertEqual(calls["videos.insert"], 1600)
        self.assertEqual(calls["captions.insert"], 400)

    def test_p0_11_telemetry_small_sample_and_latest_drops_batch(self):
        # Weak stats with <100 views -> INSUFFICIENT_DATA instead of premature action prescription
        d = telemetry.diagnose_video_behavior(
            {"views_data": 50, "views_analytics": 50, "stayed_rate_pct": 25.0, "avp_pct": 40.0}
        )
        self.assertEqual(d["code"], "INSUFFICIENT_DATA")
        # retention_drops_for returns ONLY latest pulled_at batch
        self.ledger.record_retention_drops("VID_X", "2026-12-10T00:00:00+00:00", [
            {"from_ratio": 0.1, "to_ratio": 0.2, "t_start_sec": 3.0, "t_end_sec": 6.0, "delta": -0.20, "words_at_drop": "old"}
        ])
        self.ledger.record_retention_drops("VID_X", "2026-12-14T00:00:00+00:00", [
            {"from_ratio": 0.5, "to_ratio": 0.6, "t_start_sec": 15.0, "t_end_sec": 18.0, "delta": -0.10, "words_at_drop": "new"}
        ])
        drops = self.ledger.retention_drops_for("VID_X")
        self.assertEqual(len(drops), 1)
        self.assertEqual(drops[0]["words_at_drop"], "new")

    def test_p0_12_reconcile_preserves_public_status(self):
        from test_studio_sync import seed_upload
        seed_upload(self.ledger, "r_pub", "VID_PUB", status="PUBLIC")

        fake_api = mock.Mock()
        fake_api.verify.return_value = "UC_PIN"
        fake_api.list_uploads.return_value = [{
            "id": "VID_PUB",
            "snippet": {"channelId": "UC_PIN", "title": "Pub", "publishedAt": "2026-12-01T00:00:00Z"},
            "status": {"privacyStatus": "public", "uploadStatus": "processed"},
            "contentDetails": {},
        }]
        ch_strict = CH.model_copy(update={"allow_manual_public": False})
        with mock.patch.object(publish, "ChannelAPI", return_value=fake_api):
            res = publish.reconcile_uploads("mode_b", ch_strict, self.ledger, apply=True)
        self.assertEqual(res["hazards"], [])
        self.assertEqual(len(res["unchanged"]), 1)
        with self.ledger.connect() as con:
            self.assertEqual(con.execute("SELECT status FROM uploads WHERE video_id='VID_PUB'").fetchone()[0], "PUBLIC")

    def test_p0_13_sweep_dry_run_makes_zero_db_mutations_on_hazard(self):
        from test_studio_sync import seed_upload
        seed_upload(self.ledger, "r_haz", "VID_HAZ", status="PRIVATE_SOAKING",
                    uploaded_at="2020-01-01T00:00:00+00:00")
        fake_api = mock.Mock()
        fake_api.verify.return_value = "UC_PIN"
        fake_api.videos_status.return_value = {
            "VID_HAZ": {"id": "VID_HAZ", "snippet": {"channelId": "UC_PIN"},
                        "status": {"privacyStatus": "private", "uploadStatus": "rejected", "rejectionReason": "copyright"},
                        "contentDetails": {}}
        }
        with mock.patch.object(publish, "ChannelAPI", return_value=fake_api):
            res = publish.sweep_channel("mode_b", CH, self.ledger, dry_run=True)
        self.assertEqual(res["report"][0]["action"], "would_halt")
        self.assertIsNone(self.ledger.get_halt("mode_b"))
        with self.ledger.connect() as con:
            self.assertEqual(con.execute("SELECT status FROM uploads WHERE video_id='VID_HAZ'").fetchone()[0], "PRIVATE_SOAKING")

    def test_phase3_scout_uush_word_boundary_experiments_vault_and_gc(self):
        # Word boundary prevents false substring matches ("Sunday" != "sun", "start" != "star")
        fit, _, _ = scout.classify_format_fit("Sunday vlog start test", "", [])
        self.assertEqual(fit, 0.0)

        # Real 24-char UC channel ID uses UUSH playlist first
        seen_pls = []
        fake_yt = mock.Mock()
        fake_yt.channels.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "UC1234567890123456789012", "snippet": {"title": "Real"},
                       "contentDetails": {"relatedPlaylists": {"uploads": "UU1234567890123456789012"}}}]
        }

        def pl_list(**kw):
            seen_pls.append(kw["playlistId"])
            m = mock.Mock()
            m.execute.return_value = {"items": [{"contentDetails": {"videoId": "VSHORT1"}}]}
            return m

        fake_yt.playlistItems.return_value.list.side_effect = pl_list
        fake_yt.videos.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "VSHORT1", "snippet": {"title": "Zoom Out", "publishedAt": utc_now()},
                       "contentDetails": {"duration": "PT45S"}, "statistics": {"viewCount": "100"}}]
        }
        shorts, _ = scout._fetch_channel_shorts(
            fake_yt, "@real", channel_key="mode_b", ledger=self.ledger,
            max_duration_sec=180, lookback_days=30, per_channel_limit=10, now=datetime.now(timezone.utc),
        )
        self.assertEqual(seen_pls, ["UUSH1234567890123456789012"])
        self.assertEqual(len(shorts), 1)

        # Vault 64-bit DPAPI ctypes binding
        vault._configure_dpapi()

        # cli gc dry-run vs apply protects QC_PASSED
        data_dir = self.d / "studio_data"
        (data_dir / "renders" / "old_fail").mkdir(parents=True)
        (data_dir / "renders" / "old_pass").mkdir(parents=True)
        old_ts = datetime.now(timezone.utc).timestamp() - 30 * 86400
        os.utime(data_dir / "renders" / "old_fail", (old_ts, old_ts))
        os.utime(data_dir / "renders" / "old_pass", (old_ts, old_ts))
        self.ledger.record_render({
            "render_id": "old_pass", "channel": "mode_b", "topic_key": "t-pass",
            "script_sha256": "0" * 64, "video_path": "p.mp4", "video_sha256": "0" * 64,
            "receipt_json": {}, "qc_json": {}, "status": "QC_PASSED", "created_at": utc_now(),
        })
        with mock.patch.object(cli, "DATA", data_dir), mock.patch.object(cli, "Ledger", return_value=self.ledger):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["gc", "--days", "14"])
            self.assertEqual(rc, 0)
            out1 = json.loads(buf.getvalue())
            self.assertEqual([c["render_id"] for c in out1["candidates"]], ["old_fail"])
            self.assertTrue((data_dir / "renders" / "old_fail").is_dir())
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                cli.main(["gc", "--days", "14", "--apply"])
            self.assertFalse((data_dir / "renders" / "old_fail").exists())
            self.assertTrue((data_dir / "renders" / "old_pass").is_dir())


if __name__ == "__main__":
    unittest.main()
