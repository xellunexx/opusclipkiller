"""Offline deterministic unit tests for `studio/council.py` Multi-Model Writers' Room & 3-Seat Council."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from studio import cli, council, evidence, sources, writer
from studio.ledger import Ledger


class FakeCouncilBackend:
    """Deterministic in-memory multi-model backend recording which model ran each seat."""

    def __init__(self, *, fail_first_primary_quota: bool = False):
        self.calls: list[tuple[str, str, str]] = []
        self.fail_first_primary_quota = fail_first_primary_quota

    def __call__(self, prompt: str, *, system: str = "", model: str = "", effort: str = "high", timeout_sec: float = 180.0):
        self.calls.append((model, effort, prompt[:120]))
        if self.fail_first_primary_quota and model.startswith("pool-a-"):
            self.fail_first_primary_quota = False
            raise writer.WriterError("COUNCIL_QUOTA_ERROR:RESOURCE_EXHAUSTED 429 quota exceeded for pool-a")

        if "STAGE:FACT_MINER" in prompt:
            return {
                "topic_key": "solar-flare-magnetic-snap-70s",
                "visual_mode": "footage",
                "footage_query": "solar flare",
                "facts": [
                    {
                        "id": "f_hook",
                        "layer": "A",
                        "quote": "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                        "source_url": "https://science.nasa.gov/sun/facts/",
                    },
                    {
                        "id": "f_mech",
                        "layer": "B",
                        "quote": "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign, hurling hot plasma outward.",
                        "source_url": "https://science.nasa.gov/sun/facts/",
                    },
                    {
                        "id": "f_esc",
                        "layer": "C",
                        "quote": "We were aware of a series of 5 coronal mass ejections between July 12, 2012, and August 1, 2012, racing across space.",
                        "source_url": "https://science.nasa.gov/sun/facts/",
                    },
                ],
            }

        if "STAGE:BLUEPRINT_WRITER" in prompt or "STAGE:COUNCIL_POLISH" in prompt or "STAGE:REPAIR" in prompt:
            bp = prompt.split("BLUEPRINT:")[1].splitlines()[0].strip()
            lens = prompt.split("LENS:")[1].splitlines()[0].strip()
            kind = prompt.split("OPENING_KIND:")[1].splitlines()[0].strip()
            slot_idx = int(prompt.split("SLOT_INDEX:")[1].splitlines()[0].strip()) if "SLOT_INDEX:" in prompt else 0
            if slot_idx == 1:
                open_line = {
                    "question": "Why do magnetic arches store catastrophic stress above your daytime sky?",
                    "command": "Step outside and picture invisible magnetic cables twisting above our star.",
                    "you": "Your daytime sky hides stretched magnetic cables waiting to break.",
                    "scene": "Tonight invisible magnetic arches writhe high above glowing solar plasma.",
                    "statement": "Invisible magnetic tension rules the outer atmosphere of our star.",
                }[kind]
            elif slot_idx == 2:
                open_line = {
                    "question": "Why do northern auroras suddenly ignite above mid-latitude city roofs? {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "command": "Look north when a magnetic storm slams our planetary shield. {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "you": "Your compass needle trembles when a solar storm hits Earth. {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "scene": "Right now charged solar clouds race toward our planetary shield. {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "statement": "Planetary auroras begin inside violent magnetic knots on our star. {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
                }[kind]
            else:
                open_line = {
                    "question": "Why does our star flash, when {q:f_hook|a large solar flare can release enough energy to power the whole world for 20,000 years}?",
                    "command": "Watch our star closely, where {q:f_hook|a large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "you": "Your entire planet could run, when {q:f_hook|a large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "scene": "Right now above the Sun, {q:f_hook|a large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "statement": "Across the solar atmosphere, {q:f_hook|a large solar flare can release enough energy to power the whole world for 20,000 years}.",
                }[kind]
            return {
                "title": "Why Solar Flares Snap Like Steel Cables",
                "hook_text": "Power Earth {q:f_hook|for 20,000 years}",
                "blueprint_id": bp,
                "lens": lens,
                "levers": ["prediction_error", "open_task"],
                "viewer": "curious science viewers who want real astrophysics mechanisms",
                "promise": "explain how solar magnetic fields store and snap massive flare energy",
                "payoff": "cleared interplanetary lanes let coronal mass ejections slam Earth's magnetic shield",
                "beats": [
                    {"role": "hook", "footage": "solar flare", "text": open_line},
                    {
                        "role": "setup",
                        "footage": "sunspot magnetic",
                        "text": "Your instinct blames nuclear fire boiling straight up from the core. Walk past a campfire, and heat simply pours outward.",
                    },
                    {
                        "role": "twist",
                        "footage": "coronal loops",
                        "text": "But {q:f_mech|solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign}. Invisible arches trap glowing plasma in giant loops.",
                    },
                    {
                        "role": "mechanism",
                        "footage": "solar plasma",
                        "text": "Giant loops twist fast because the solar equator spins faster than the poles, dragging magnetic roots through electrically charged gas.",
                    },
                    {
                        "role": "mechanism",
                        "footage": "magnetic reconnection",
                        "text": "As charged gas shears the roots, opposite magnetic lines press into a thin sheet, until the stretched field breaks and snaps.",
                    },
                    {
                        "role": "mechanism",
                        "footage": "solar flash",
                        "text": "Reconnecting lines fling trapped plasma outward like a broken steel cable, turning stored magnetic tension into blinding radiation.",
                    },
                    {
                        "role": "escalation",
                        "footage": "coronal mass ejection",
                        "text": "Earlier blasts sweep interplanetary gas aside. {q:f_esc|We were aware of a series of 5 coronal mass ejections}, clearing an open highway.",
                    },
                    {
                        "role": "climax",
                        "footage": "aurora from space",
                        "text": "Down that cleared lane, the fastest plasma cloud races unchecked toward planetary orbits, slamming magnetic shields head-on.",
                    },
                    {
                        "role": "payoff",
                        "footage": "aurora borealis",
                        "text": "Every green curtain shimmering above your city roof, began as a twisted magnetic knot breaking on our star.",
                    },
                    {
                        "role": "loop",
                        "footage": "solar flare",
                        "text": "And another knot winds right now...",
                    },
                ],
                "description": "How magnetic reconnection works when {q:f_hook|a large solar flare can release enough energy to power the whole world for 20,000 years}.",
                "tags": ["space", "nasa", "sun", "astrophysics"],
            }

        if "STAGE:COUNCIL_JUDGE" in prompt:
            if "SEAT:scroller" in prompt:
                return {"ranking": [0, 2, 1], "veto_indices": [], "fix_note": "Keep Beat 1 punch tight."}
            if "SEAT:physics" in prompt:
                return {"ranking": [0, 1, 2], "veto_indices": [], "fix_note": "Clear causal chain from shear to cleared lane."}
            return {"ranking": [2, 0, 1], "veto_indices": [], "fix_note": "Smooth human cadence."}

        raise AssertionError(f"unexpected prompt: {prompt[:120]}")


class CouncilTests(unittest.TestCase):
    def test_extract_valid_clauses_and_snap_quote_spans_eliminate_clause_boundary_errors(self):
        q = "We were aware of a series of 5 coronal mass ejections between July 12, 2012, and August 1, 2012, racing across space."
        chips = writer.extract_valid_clauses(q)
        self.assertTrue(chips)
        words = evidence.dictionary()
        for chip in chips:
            probs, _ = evidence.span_problems(q, chip, "probe", words)
            self.assertEqual(probs, [], (chip, probs))

        broken = "Earlier blasts cleared space. {q:f_esc|We were aware of a series of 5 coronal mass ejections}."
        snapped = writer.snap_quote_spans(broken, {"f_esc": q})
        self.assertIn("August 1, 2012", snapped)
        span_inside = snapped.split("{q:f_esc|")[1].split("}")[0]
        probs, _ = evidence.span_problems(q, span_inside, "probe", words)
        self.assertEqual(probs, [], probs)

    def test_quota_router_balances_pools_and_switches_when_one_pool_exhausted(self):
        prof = council.DEFAULT_PROFILE
        plan_both = council.plan_council_models(
            {"signed_in": True, "primary_remaining": 0.21, "secondary_remaining": 1.0},
            profile=prof,
        )
        self.assertFalse(plan_both["exhausted"])
        writer_models = [m for m, _ in plan_both["writers"]]
        self.assertEqual(len(set(writer_models)), 3)
        self.assertTrue(any(m.startswith("pool-a-") for m in writer_models))
        self.assertTrue(any(m.startswith("pool-b-") for m in writer_models))

        plan_sec_only = council.plan_council_models(
            {"signed_in": True, "primary_remaining": 0.01, "secondary_remaining": 0.90},
            profile=prof,
        )
        self.assertFalse(plan_sec_only["exhausted"])
        self.assertTrue(all(m.startswith("pool-b-") for m, _ in plan_sec_only["writers"]))
        self.assertTrue(all(m.startswith("pool-b-") for m, _ in plan_sec_only["council"].values()))

        plan_key = council.plan_council_models(
            {"signed_in": False, "primary_remaining": 0.0, "secondary_remaining": 0.0, "has_api_key": True},
            profile=prof,
        )
        self.assertFalse(plan_key["exhausted"])
        self.assertTrue(plan_key["use_api_key"])

        plan_dead = council.plan_council_models(
            {"signed_in": True, "primary_remaining": 0.01, "secondary_remaining": 0.0, "has_api_key": False},
            profile=prof,
        )
        self.assertTrue(plan_dead["exhausted"])

    def test_writers_room_runs_3_model_council_and_auto_snaps_clauses(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            ledger = Ledger(base / "l.sqlite3")
            url = "https://science.nasa.gov/sun/facts/"
            quotes = [
                "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign, hurling hot plasma outward.",
                "We were aware of a series of 5 coronal mass ejections between July 12, 2012, and August 1, 2012, racing across space.",
            ]
            body = f"<html><body><main><p>{' '.join(quotes)}</p></main></body></html>".encode("utf-8")
            sha = sources.store_page_snapshot(ledger, url, url, "text/html", body)
            page = sources.page_by_sha(ledger, url, sha)

            backend = FakeCouncilBackend(fail_first_primary_quota=True)
            orch = council.CouncilOrchestrator(
                usage_info={"signed_in": True, "account": "test@example.com", "primary_remaining": 0.25, "secondary_remaining": 1.0},
                call_fn=backend,
                profile=council.DEFAULT_PROFILE,
            )
            out_file = base / "council_70s.json"
            res = writer.run_writers_room(
                ch_name="mode_b",
                topic="solar flare magnetic reconnection",
                out_path=out_file,
                ledger=ledger,
                provider="council",
                council=orch,
                pages_override=[page],
                footage_count_fn=lambda q: 30,
            )
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["provider"], "council")
            self.assertGreaterEqual(res["winner_score"], 80)
            receipt = json.loads(Path(res["writer_receipt"]).read_text(encoding="utf-8"))
            self.assertEqual(len(receipt["critic"]["seats"]), 3)
            models_used = {m for m, _, _ in backend.calls if m}
            self.assertGreaterEqual(len(models_used), 3, models_used)

    def test_cli_council_auth_and_auto_dry_run_commands(self):
        fake_status = {
            "ok": True,
            "signed_in": True,
            "account": "operator@example.com",
            "primary_remaining": 0.21,
            "secondary_remaining": 1.0,
            "has_api_key": False,
            "groups": [],
        }
        buf = io.StringIO()
        with patch.object(council, "auth_status", return_value=fake_status), redirect_stdout(buf):
            rc = cli.cmd_council_auth(argparse.Namespace(switch=False, no_browser=False))
        out = json.loads(buf.getvalue())
        self.assertEqual(rc, 0)
        self.assertTrue(out["ok"])
        self.assertEqual(out["account"], "operator@example.com")
        self.assertFalse(out["council_plan"]["exhausted"])

        buf2 = io.StringIO()
        with tempfile.TemporaryDirectory() as d:
            led = Ledger(Path(d) / "l.sqlite3")
            with (
                patch.object(cli, "Ledger", return_value=led),
                patch.object(council, "auth_status", return_value=fake_status),
                redirect_stdout(buf2),
            ):
                rc2 = cli.cmd_auto(
                    argparse.Namespace(
                        channel="mode_b",
                        provider="council",
                        topic=None,
                        use_radar=False,
                        render_only=False,
                        dry_run=True,
                        force=False,
                        allow_repeat_cast=False,
                    )
                )
        out2 = json.loads(buf2.getvalue())
        self.assertEqual(rc2, 0, out2)
        self.assertTrue(out2["ok"], out2)
        self.assertTrue(out2["dry_run"])


if __name__ == "__main__":
    unittest.main()
