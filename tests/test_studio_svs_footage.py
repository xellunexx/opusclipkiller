"""Slice 3: NASA SVS native-9:16 footage, Ollama frame_verdicts cache & fail-fast preflight tests.
Rule J compliant: zero live network calls, isolated tempfile.TemporaryDirectory, zero sleeps >= 1s.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_svs_footage -v
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import requests

from studio import assemble, cli, footage, ledger as ledger_mod, media, qc, rights, vision


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=120)


class SvsFootageAndOllamaTests(unittest.TestCase):
    def test_render_fails_fast_within_2s_when_ollama_unreachable(self):
        """Oracle 1: Mocked ConnectionError on 127.0.0.1:11434 aborts cmd_render in < 2s with OLLAMA_UNREACHABLE and 0 render dirs."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            renders_dir = root / "renders"
            renders_dir.mkdir()
            db_path = root / "ledger.sqlite3"
            dummy_script = root / "dummy.json"
            dummy_script.write_text("{}", encoding="utf-8")

            ns = argparse.Namespace(channel="mode_b", script=str(dummy_script))
            buf = io.StringIO()
            t0 = time.monotonic()
            with mock.patch.object(cli, "DATA", root), \
                    mock.patch.object(cli, "Ledger", return_value=ledger_mod.Ledger(db_path)), \
                    mock.patch.object(vision.requests, "get",
                                      side_effect=requests.exceptions.ConnectionError("connection refused")), \
                    redirect_stdout(buf):
                rc = cli.cmd_render(ns)
            elapsed = time.monotonic() - t0
            created_renders = list(renders_dir.iterdir())

        self.assertNotEqual(rc, 0)
        self.assertLess(elapsed, 2.0)
        self.assertEqual(created_renders, [])
        payload = json.loads(buf.getvalue())
        self.assertFalse(payload["ok"])
        self.assertTrue(any("OLLAMA_UNREACHABLE" in p for p in payload["problems"]), payload)

    def test_native_vertical_svs_rendered_without_blurred_bars(self):
        """Oracle 2: 1080x1920 native vertical SVS source yields sharp_coverage == 1.0 (>= 0.60 gate) with no blurred bars."""
        cov = assemble.sharp_coverage_vertical(1080, 1920)
        self.assertGreaterEqual(cov, qc.MIN_SHARP_FRACTION)
        self.assertAlmostEqual(cov, 1.0, places=3)

        # Optional subtle top-left provenance badge (VISUALIZATION / CAMERA) renders cleanly on vertical video
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src = root / "svs_vert.mp4"
            out = root / "seg_vert.mp4"
            ff("-f", "lavfi", "-i", "color=c=navy:s=1080x1920:r=30:d=1",
               "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(src))
            assemble.render_native_vertical_segment(str(src), 0.0, 0.5, out, badge="VISUALIZATION")
            info = media.probe(out)
            vstreams = [s for s in info["streams"] if s["codec_type"] == "video"]
            self.assertEqual(len(vstreams), 1)
            self.assertEqual((vstreams[0]["width"], vstreams[0]["height"]), (1080, 1920))

    def test_cached_frame_verdict_skips_repeat_ollama_call(self):
        """Oracle 3: Second lookup of (asset_key, t_bucket, prompt_hash) hits SQLite frame_verdicts cache with 0 Ollama HTTP calls."""
        with tempfile.TemporaryDirectory() as d:
            led = ledger_mod.Ledger(Path(d) / "ledger.sqlite3")
            ok_ans = {
                "logo": False, "face": False, "person": False, "text": False, "blank": False,
                "describe": "solar flare loops in ultraviolet",
            }
            fit_ans = {"hardware": False, "matches": True, "describe": "solar flare loops"}

            def fake_post(url, json=None, timeout=None):
                resp = mock.Mock()
                resp.raise_for_status = mock.Mock()
                prompt = json["messages"][0]["content"]
                ans = fit_ans if "Narration:" in prompt else ok_ans
                resp.json.return_value = {"message": {"content": __import__("json").dumps(ans)}}
                return resp

            with mock.patch.object(vision.requests, "post", side_effect=fake_post) as post_mock, \
                    mock.patch.object(footage.media, "grab_frame", return_value=b"\xff\xd8\xff\xd9"):
                status1, checks1, _ = footage._frames_ok(
                    "https://svs.gsfc.nasa.gov/vis/a010000/a014000/a014001/flare.mp4",
                    5.0, 2.0, "The sun erupts in magnetic loops.", "solar flare",
                    ledger=led, asset_key="nasa_svs:14001",
                )
                first_calls = post_mock.call_count
                self.assertEqual(status1, "match")
                self.assertGreater(first_calls, 0)

                # Second evaluation of the same asset + window MUST hit SQLite cache with 0 new Ollama HTTP calls
                status2, checks2, _ = footage._frames_ok(
                    "https://svs.gsfc.nasa.gov/vis/a010000/a014000/a014001/flare.mp4",
                    5.0, 2.0, "The sun erupts in magnetic loops.", "solar flare",
                    ledger=led, asset_key="nasa_svs:14001",
                )
                self.assertEqual(status2, "match")
                self.assertEqual(post_mock.call_count, first_calls)
                self.assertEqual(len(checks2), len(checks1))

    def test_svs_audio_stripped_always(self):
        """Oracle 4: Video segment renderer passes -an unconditionally so SVS audio tracks are always stripped."""
        seen_cmds: list[list[str]] = []
        with mock.patch.object(assemble.media, "run", side_effect=lambda args, **kw: seen_cmds.append(args)):
            assemble.render_native_vertical_segment("https://svs.gsfc.nasa.gov/clip.mp4", 1.0, 2.0, Path("out.mp4"))
        self.assertEqual(len(seen_cmds), 1)
        self.assertIn("-an", seen_cmds[0])

        # Also verify end-to-end on a real synthetic video+audio clip: output MUST have 0 audio streams
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src = root / "svs_with_music.mp4"
            out = root / "svs_stripped.mp4"
            ff("-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=30:d=1",
               "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
               "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "128k", "-shortest", str(src))
            assemble.render_native_vertical_segment(str(src), 0.0, 0.5, out)
            info = media.probe(out)
            astreams = [s for s in info["streams"] if s["codec_type"] == "audio"]
            self.assertEqual(astreams, [])

    def test_svs_search_prioritizes_native_vertical_and_limit_30(self):
        """svs.search(query, vertical_first=True, limit=30) puts 1080x1920 native vertical items first; MAX_RECORDS_PER_QUERY == 30."""
        from studio import svs

        self.assertEqual(footage.MAX_RECORDS_PER_QUERY, 30)

        fake_payload = {
            "results": [
                {
                    "id": 14001,
                    "title": "Solar Flare 16x9",
                    "description": "Goddard visualization of a solar flare.",
                    "media_groups": [{
                        "items": [{
                            "url": "https://svs.gsfc.nasa.gov/vis/a010000/a014000/a014001/flare_1080p.mp4",
                            "width": 1920,
                            "height": 1080,
                            "media_type": "movie",
                        }],
                    }],
                },
                {
                    "id": 14002,
                    "title": "Solar Flare Vertical",
                    "description": "Goddard native vertical 9:16 visualization.",
                    "media_groups": [{
                        "items": [{
                            "url": "https://svs.gsfc.nasa.gov/vis/a010000/a014000/a014002/flare_vertical.mp4",
                            "width": 1080,
                            "height": 1920,
                            "media_type": "movie",
                        }],
                    }],
                },
            ]
        }
        resp = mock.Mock()
        resp.raise_for_status = mock.Mock()
        resp.json.return_value = fake_payload

        with mock.patch.object(svs.requests, "get", return_value=resp) as get_mock:
            items = svs.search("solar flare", vertical_first=True, limit=30)

        get_mock.assert_called_once()
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["svs_id"], "14002")
        self.assertTrue(items[0]["is_vertical"])
        self.assertEqual((items[0]["width"], items[0]["height"]), (1080, 1920))
        self.assertEqual(items[1]["svs_id"], "14001")
        self.assertFalse(items[1]["is_vertical"])

    def test_rights_policy_allowlists_nasa_svs_only_per_d3a(self):
        """Per Xel D3=A: rights_policy.yaml allowlists nasa_svs (no eso/jpl), assess_svs_record clears valid GSFC SVS and refuses deny cues."""
        rights.load_policy.cache_clear()
        pol = rights.load_policy()
        self.assertIn("nasa_svs", pol["sources"])
        self.assertNotIn("eso", pol["sources"])
        self.assertNotIn("jpl", pol["sources"])

        good = rights.assess_svs_record({
            "svs_id": "14002",
            "title": "Coronal Rain Loops",
            "description": "NASA Goddard Scientific Visualization Studio simulation.",
        })
        self.assertTrue(good.cleared, good.reason)

        bad = rights.assess_svs_record({
            "svs_id": "14003",
            "title": "Joint ESA Mission Visualization",
            "description": "Produced with European Space Agency partner.",
        })
        self.assertFalse(bad.cleared)
        self.assertIn("DENY_CUE", bad.reason)


if __name__ == "__main__":
    unittest.main()
