"""70s script contract, Phase-2 SceneInsert seam, channel config, and targeted mode_b immediacy rules."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import config, evidence, script  # noqa: E402
from studio.sources import Block, Page  # noqa: E402


class Deep70sContractTests(unittest.TestCase):
    def test_legacy_standard_script_unchanged_when_channel_has_deep_70s(self):
        ch = config.channel("mode_b")
        self.assertIsNotNone(ch.deep_70s)
        self.assertTrue(ch.deep_70s.enabled)
        doc = {
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "topic_key": "legacy-sun-snap",
            "title": "Why Solar Flares Snap",
            "hook_text": "20,000 years of power",
            "beats": [
                {"text": "Watch this loop snap.", "footage": "solar flare", "role": "hook"},
                *(
                    {"text": "Magnetic fields twist and store huge energy inside the corona.", "footage": "sun corona"}
                    for _ in range(5)
                ),
            ],
            "description": "Legacy six-beat mode_b script.",
        }
        s = script.Script.model_validate(doc)
        self.assertEqual(s.duration_mode, "standard")
        self.assertEqual(script.duration_bounds(s, ch), (25.0, 62.0))

    def test_deep70s_validates_two_wave_roles_beat1_shock_and_scene_inserts(self):
        ch = config.channel("mode_b")
        raw = {
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "duration_mode": "deep_70s",
            "blueprint_id": "mechanism_to_extreme",
            "topic_key": "solar-superflare-snap",
            "title": "Solar Flares Hide a Giant Snap",
            "hook_text": "Power the world {q:f1|for 20,000 years}",
            "facts": [
                {
                    "id": "f1",
                    "quote": "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                    "source_url": "https://science.nasa.gov/sun/facts/",
                },
                {
                    "id": "f2",
                    "quote": "Our star is huge: 1.4 million kilometers across.",
                    "source_url": "https://science.nasa.gov/sun/facts/",
                },
            ],
            "beats": [
                {
                    "role": "hook",
                    "footage": "solar flare",
                    "text": "Right now, {q:f1|a large solar flare can release enough energy to power the whole world for 20,000 years}. Why does it snap?",
                },
                {
                    "role": "setup",
                    "footage": "sun surface",
                    "text": "Your first instinct blames nuclear fire exploding outward from the glowing surface.",
                },
                {
                    "role": "twist",
                    "footage": "magnetic loops",
                    "text": "But plasma cannot cross twisted magnetic ropes, so the energy gets trapped high above the surface.",
                },
                {
                    "role": "mechanism",
                    "footage": "sdo corona",
                    "text": "Those magnetic ropes shear past each other because the solar equator spins faster than the poles.",
                },
                {
                    "role": "mechanism",
                    "footage": "reconnection",
                    "text": "That shear stretches the field thin until opposite lines touch and snap back like steel cables.",
                },
                {
                    "role": "escalation",
                    "footage": "cme",
                    "insert": {
                        "kind": "hf_diagram",
                        "insert_id": "act3_snap",
                        "diagram": "magnetic_snap",
                        "fact": "f2",
                        "figures": ["1.4 million kilometers across"],
                        "labels": ["Magnetic loop", "Solar disc"],
                    },
                    "text": "Across a star {q:f2|1.4 million kilometers across}, a giant magnetic snap hurls plasma toward Earth.",
                },
                {
                    "role": "climax",
                    "footage": "magnetosphere",
                    "insert": {
                        "kind": "hf_diagram",
                        "insert_id": "act3_snap",
                        "diagram": "magnetic_snap",
                        "fact": "f2",
                        "figures": ["1.4 million kilometers across"],
                        "labels": ["Magnetic loop", "Solar disc"],
                    },
                    "text": "When that wall slams our magnetic shield tonight, auroras ignite above mid-latitude cities while satellites ride out the storm.",
                },
                {
                    "role": "payoff",
                    "footage": "earth aurora",
                    "text": "Every northern light dancing above your city began as a magnetic knot breaking on our star.",
                },
                {
                    "role": "loop",
                    "footage": "solar flare",
                    "text": "And the next knot is twisting right now...",
                },
            ],
            "description": "How magnetic reconnection powers solar flares across {q:f2|1.4 million kilometers across}.",
        }
        s = script.Script.model_validate(raw)
        pages = {
            "https://science.nasa.gov/sun/facts/": Page(
                url="https://science.nasa.gov/sun/facts/",
                final_url="https://science.nasa.gov/sun/facts/",
                body_sha256="a" * 64,
                fetched_at="2026-12-16T00:00:00Z",
                blocks=[
                    Block(
                        text="A large solar flare can release enough energy to power the whole world for 20,000 years. Our star is huge: 1.4 million kilometers across.",
                        sentences=[
                            "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                            "Our star is huge: 1.4 million kilometers across.",
                        ],
                    )
                ],
            )
        }
        ex, ev_probs = evidence.expand(s, ch, series={}, series_sha={}, pages=pages, accessed="2026-12-16")
        self.assertEqual(ev_probs, [])
        xs = ex.apply(s)
        p = script.pace(ch.speed, ch.vo_chain, tts_engine=ch.tts_engine)
        probs = script.validate(
            xs,
            expected_channel="mode_b",
            kind="mode_b",
            enforce_beat1_punch=True,
            pace=p,
            ch=ch,
            raw_script=s,
        )
        self.assertNotIn("BEAT1_TOO_LONG", "|".join(probs))
        non_len = [x for x in probs if not x.startswith("NARRATION_LENGTH:")]
        self.assertEqual(non_len, [])

    def test_mode_b_allows_immediacy_on_undated_quote_but_blocks_dated_quote(self):
        ch = config.channel("mode_b")
        page = Page(
            url="https://science.nasa.gov/mission/voyager/",
            final_url="https://science.nasa.gov/mission/voyager/",
            body_sha256="b" * 64,
            fetched_at="2026-12-16T00:00:00Z",
            blocks=[
                Block(
                    text="Voyager 1 launched in September 1977.",
                    sentences=["Voyager 1 launched in September 1977."],
                )
            ],
        )
        s = script.Script.model_validate(
            {
                "schema_version": "studio.script.v2",
                "channel": "mode_b",
                "topic_key": "voyager-dated-test",
                "title": "Voyager Launch Test",
                "hook_text": "Voyager launch",
                "facts": [
                    {
                        "id": "v1",
                        "quote": "Voyager 1 launched in September 1977.",
                        "source_url": "https://science.nasa.gov/mission/voyager/",
                    }
                ],
                "beats": [
                    {"footage": "voyager", "text": "Right now {q:v1|Voyager 1 launched in September 1977}."},
                    *({"footage": "voyager", "text": "It keeps flying outward."} for _ in range(3)),
                ],
                "description": "Test dated quote immediacy guard on mode_b.",
            }
        )
        _, probs = evidence.expand(
            s, ch, series={}, series_sha={}, pages={"https://science.nasa.gov/mission/voyager/": page}
        )
        self.assertTrue(any(p.startswith("TIME_WORD_NEAR_VALUE:") for p in probs), probs)

    def test_deep70s_rejects_adjacent_or_inverted_twist_and_climax(self):
        ch = config.channel("mode_b")
        s = script.Script.model_validate(
            {
                "schema_version": "studio.script.v2",
                "channel": "mode_b",
                "duration_mode": "deep_70s",
                "topic_key": "bad-wave-order",
                "title": "Bad Wave Order Test",
                "hook_text": "Bad wave order",
                "beats": [
                    {"role": "hook", "footage": "sun", "text": "Watch the corona burn."},
                    {"role": "twist", "footage": "sun", "text": "But magnetic lines trap the heat."},
                    {"role": "climax", "footage": "sun", "text": "Then it snaps immediately."},
                    *({"role": "mechanism", "footage": "sun", "text": "Plasma travels across space."} for _ in range(5)),
                ],
                "description": "Invalid wave order between twist and climax.",
            }
        )
        probs = script.validate(s, expected_channel="mode_b", kind="mode_b", ch=ch)
        self.assertTrue(any(p.startswith("DEEP70S_WAVE_ORDER:") for p in probs), probs)

    def test_scene_insert_rejects_unspoken_or_unquoted_figure(self):
        ch = config.channel("mode_b")
        s = script.Script.model_validate(
            {
                "schema_version": "studio.script.v2",
                "channel": "mode_b",
                "duration_mode": "deep_70s",
                "topic_key": "bad-insert-figure",
                "title": "Bad Insert Figure Test",
                "hook_text": "Bad insert",
                "facts": [
                    {
                        "id": "f2",
                        "quote": "The Sun measures 1.4 million kilometers across.",
                        "source_url": "https://science.nasa.gov/sun/facts/",
                    }
                ],
                "beats": [
                    {"role": "hook", "footage": "sun", "text": "Watch the corona burn."},
                    {"role": "setup", "footage": "sun", "text": "Plasma fills the loop."},
                    {"role": "twist", "footage": "sun", "text": "But magnetic lines trap the heat."},
                    {"role": "mechanism", "footage": "sun", "text": "Shear twists the loop tighter."},
                    {"role": "mechanism", "footage": "sun", "text": "Lines press together and snap."},
                    {
                        "role": "escalation",
                        "footage": "sun",
                        "insert": {
                            "kind": "hf_diagram",
                            "insert_id": "bad_fig",
                            "diagram": "magnetic_snap",
                            "fact": "f2",
                            "figures": ["9.9 million kilometers"],
                            "labels": ["Solar disc"],
                        },
                        "text": "Plasma races outward fast.",
                    },
                    {"role": "climax", "footage": "sun", "text": "It slams Earth's magnetic shield."},
                    {"role": "payoff", "footage": "sun", "text": "Auroras glow above your city."},
                    {"role": "loop", "footage": "sun", "text": "And another loop twists now..."},
                ],
                "description": "Invalid insert figure outside quoted NASA text.",
            }
        )
        probs = script.validate(s, expected_channel="mode_b", kind="mode_b", ch=ch)
        self.assertTrue(any(p.startswith("INSERT_FIGURE_NOT_IN_QUOTE:") for p in probs), probs)

    def test_historical_short_mode_b_recheck_passes_with_byte_identical_expanded_json(self):
        import argparse
        import hashlib
        import io
        import json
        import tempfile
        from contextlib import redirect_stdout
        from pathlib import Path
        from unittest.mock import patch
        from studio import cli, sources
        from studio.ledger import Ledger

        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            ledger = Ledger(base / "l.sqlite3")
            url = "https://science.nasa.gov/sun/facts/"
            quote = "A large solar flare can release enough energy to power the whole world for 20,000 years."
            body = f"<html><body><main><p>{quote}</p></main></body></html>".encode("utf-8")
            sha_page = sources.store_page_snapshot(ledger, url, url, "text/html", body)
            page = sources.page_by_sha(ledger, url, sha_page)
            doc = {
                "schema_version": "studio.script.v2",
                "channel": "mode_b",
                "topic_key": "solar-legacy-short",
                "title": "Why Solar Flares Snap Fast",
                "hook_text": "Giant solar flare",
                "facts": [{"id": "f1", "quote": quote, "source_url": url}],
                "beats": [
                    {"footage": "sun", "text": "Watch this magnetic loop snap."},
                    {"footage": "sun", "text": "{q:f1|A large solar flare can release enough energy to power the whole world for 20,000 years}. Giant arches glow bright."},
                    {"footage": "sun", "text": "Superheated plasma rises rapidly from deep inside the spinning yellow star and twists bright magnetic arches."},
                    {"footage": "sun", "text": "But those twisted magnetic arches cannot hold back that crushing pressure forever and suddenly break apart."},
                    {"footage": "sun", "text": "When opposite magnetic lines touch and snap they hurl blazing plasma clouds straight toward our planetary shield."},
                    {"footage": "sun", "text": "Why does it snap?"},
                ],
                "description": "Legacy short solar flare script test.",
            }
            work = base / "render_dir"
            work.mkdir()
            script_bytes = json.dumps(doc, indent=2).encode("utf-8")
            (work / "script.json").write_bytes(script_bytes)
            script_sha = hashlib.sha256(script_bytes).hexdigest()
            sc = script.Script.model_validate_json(script_bytes)
            ch = config.channel("mode_b")
            ex, ev_probs = evidence.expand(sc, ch, series={}, series_sha={}, pages={url: page}, accessed="2026-12-10")
            self.assertEqual(ev_probs, [])
            exp_bytes = ex.to_json(script_sha)
            (work / "expanded.json").write_bytes(exp_bytes)
            exp_sha = hashlib.sha256(exp_bytes).hexdigest()
            vid_path = work / "out.mp4"
            vid_path.write_bytes(b"mp4")
            receipt = {
                "schema": "studio.receipt.v1",
                "render_id": "mode_b-legacy-short",
                "channel": "mode_b",
                "audio_len": 28.4,
                "audio_inputs": [{"kind": "tts", "engine": "kokoro-82m", "speed": 1.05}],
                "evidence": {"expanded_sha256": exp_sha},
            }
            (work / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
            ledger.record_render(
                {
                    "render_id": "mode_b-legacy-short",
                    "channel": "mode_b",
                    "topic_key": "solar-legacy-short",
                    "script_sha256": script_sha,
                    "video_path": str(vid_path),
                    "video_sha256": "c" * 64,
                    "receipt_json": receipt,
                    "qc_json": {"passed": True},
                    "status": "QC_PASSED",
                    "created_at": "2026-12-10T00:00:00Z",
                }
            )
            buf = io.StringIO()
            with patch.object(cli, "Ledger", return_value=ledger), redirect_stdout(buf):
                rc = cli.cmd_recheck(argparse.Namespace(render="mode_b-legacy-short"))
            out = json.loads(buf.getvalue())
            self.assertEqual(rc, 0, out)
            self.assertTrue(out["ok"], out)
            self.assertEqual(out["expanded_sha256"], exp_sha)

    def test_scene_insert_rejects_mismatched_or_non_contiguous_insert_id_and_validates_hf_compare(self):
        from studio import assemble

        ch = config.channel("mode_b")
        quote = "The Sun measures 1.4 million kilometers across, while Earth spans 12,742 kilometers."
        page = Page(
            url="https://science.nasa.gov/sun/facts/",
            final_url="https://science.nasa.gov/sun/facts/",
            body_sha256="d" * 64,
            fetched_at="2026-12-16T00:00:00Z",
            blocks=[Block(text=quote, sentences=[quote])],
        )
        # 1) Mismatched payloads sharing insert_id + non-contiguous reuse + unspoken compare label
        raw = script.Script.model_validate(
            {
                "schema_version": "studio.script.v2",
                "channel": "mode_b",
                "duration_mode": "deep_70s",
                "topic_key": "insert-seam-checks",
                "title": "Insert Seam Checks",
                "hook_text": "Sun scale",
                "facts": [{"id": "f1", "quote": quote, "source_url": "https://science.nasa.gov/sun/facts/"}],
                "beats": [
                    {"role": "hook", "footage": "sun", "text": "Watch our star dwarf everything nearby."},
                    {
                        "role": "setup",
                        "footage": "sun",
                        "insert": {
                            "kind": "hf_compare",
                            "insert_id": "cmp1",
                            "compare": {
                                "small": "cube",
                                "small_label": "cube",
                                "big": "mountain",
                                "big_label": "mountain",
                                "figure": "1.4 million kilometers",
                            },
                        },
                        "text": "{q:f1|The Sun measures 1.4 million kilometers across}.",
                    },
                    {"role": "twist", "footage": "sun", "text": "But magnetic arches tower above Earth."},
                    {
                        "role": "mechanism",
                        "footage": "sun",
                        "insert": {
                            "kind": "hf_diagram",
                            "insert_id": "cmp1",
                            "diagram": "magnetic_snap",
                            "fact": "f1",
                            "figures": ["1.4 million kilometers"],
                            "labels": ["Sun"],
                        },
                        "text": "Plasma spans {q:f1|while Earth spans 12,742 kilometers}.",
                    },
                    *({"role": "mechanism", "footage": "sun", "text": "Magnetic lines twist tight."} for _ in range(2)),
                    {"role": "climax", "footage": "sun", "text": "Then the stretched field snaps violently."},
                    {"role": "payoff", "footage": "sun", "text": "Auroras dance above your city."},
                    {"role": "loop", "footage": "sun", "text": "And the next loop twists..."},
                ],
                "description": "Seam validation check.",
            }
        )
        ex, _ = evidence.expand(raw, ch, series={}, series_sha={}, pages={"https://science.nasa.gov/sun/facts/": page})
        xs = ex.apply(raw)
        probs = script.validate(xs, expected_channel="mode_b", kind="mode_b", ch=ch, raw_script=raw)
        joined = "|".join(probs)
        self.assertIn("INSERT_NON_CONTIGUOUS:", joined)
        self.assertIn("INSERT_FIGURE_UNQUOTED:", joined)
        self.assertIn("INSERT_LABEL_UNSPOKEN:", joined)

        # 2) plan_segments monotonic non-overlapping frames + dispatch_segments routing
        segs = assemble.plan_segments(xs, [(0.0, 0.005), (0.005, 1.0), *[(float(k), float(k + 1)) for k in range(1, 8)]])
        for prev_s, next_s in zip(segs, segs[1:]):
            self.assertLessEqual(prev_s.end_frame, next_s.start_frame)
        seen_kinds = []
        assemble.dispatch_segments(
            segs,
            render_footage_fn=lambda seg: seen_kinds.append(("footage", seg.beat_indices)),
            render_insert_fn=lambda seg: seen_kinds.append(("hf_insert", seg.insert_id)),
        )
        self.assertTrue(any(k == "hf_insert" for k, _ in seen_kinds))

    def test_dated_quote_after_comma_immediacy_adverbial_and_1781_or_1970s_flags_time_word(self):
        ch = config.channel("mode_b")
        quotes = [
            "Voyager 1 launched in September 1977.",
            "William Herschel spotted Uranus in 1781.",
            "Twin probes left Earth in the 1970s.",
        ]
        url = "https://science.nasa.gov/mission/voyager/"
        page = Page(
            url=url,
            final_url=url,
            body_sha256="e" * 64,
            fetched_at="2026-12-16T00:00:00Z",
            blocks=[Block(text=" ".join(quotes), sentences=quotes)],
        )
        for line, fid, q in (
            ("Right now, {q:f1|Voyager 1 launched in September 1977}.", "f1", quotes[0]),
            ("Today {q:f1|William Herschel spotted Uranus in 1781}.", "f1", quotes[1]),
            ("Tonight {q:f1|Twin probes left Earth in the 1970s}.", "f1", quotes[2]),
        ):
            s = script.Script.model_validate(
                {
                    "schema_version": "studio.script.v2",
                    "channel": "mode_b",
                    "topic_key": "dated-comma-test",
                    "title": "Dated Comma Test",
                    "hook_text": "Probe history",
                    "facts": [{"id": fid, "quote": q, "source_url": url}],
                    "beats": [
                        {"footage": "voyager", "text": line},
                        *({"footage": "voyager", "text": "It keeps flying outward."} for _ in range(3)),
                    ],
                    "description": "Dated quote immediacy guard verification test.",
                }
            )
            _, probs = evidence.expand(s, ch, series={}, series_sha={}, pages={url: page})
            self.assertTrue(any(p.startswith("TIME_WORD_NEAR_VALUE:") for p in probs), (line, probs))


if __name__ == "__main__":
    unittest.main()
