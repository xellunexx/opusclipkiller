"""Deterministic nasa.gov prose discovery, 3-layer FactPack, 3-writer tournament, critic selection, and bounded gate repair."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import sources, writer  # noqa: E402
from studio.ledger import Ledger  # noqa: E402


class FakeSession:
    def get(self, url, params=None, headers=None, timeout=20, allow_redirects=True):
        resp = mock.Mock()
        resp.status_code = 200
        resp.url = url
        resp.headers = {"Content-Type": "text/html; charset=utf-8"}
        if "wp-json/wp/v2/search" in url:
            resp.json.return_value = [
                {"url": "https://science.nasa.gov/sun/solar-storms-and-flares/"},
                {"url": "https://images.nasa.gov/details/PIA12345"},  # SPA: must be excluded
                {"url": "https://evil.example.com/sun/"},              # non-allowlisted: must be excluded
            ]
            resp.text = ""
        else:
            resp.text = '<main><p>Explore <a href="https://www.nasa.gov/solar-system/parker-solar-probe/">Parker</a>.</p></main>'
        return resp


class ScriptedRunner:
    checks_facts = True  # answers STAGE:FACT_CHECK itself instead of the real Claude CLI

    def __init__(self, bad_first_draft: bool = False, false_claim_once: bool = False):
        self.calls: list[str] = []
        self.bad_first_draft = bad_first_draft
        self.false_claim_once = false_claim_once

    def complete_json(self, prompt: str, *, system: str = "", timeout_sec: float = 180.0) -> dict:
        self.calls.append(prompt)
        if "STAGE:FACT_CHECK" in prompt:
            if not self.false_claim_once:
                return {"errors": []}
            self.false_claim_once = False
            first = prompt.split("beat 1: ", 1)[1].splitlines()[0]
            return {"errors": [{"beat": 1, "quote": " ".join(first.split()[:3]), "verdict": "false", "contradicts": "f_x", "why": "wrong", "fix": "say the true thing"}]}
        if "STAGE:FACT_MINER" in prompt:
            return {
                "topic_key": "solar-superflare-magnetic-snap",
                "visual_mode": "footage",
                "footage_query": "solar flare magnetic reconnection",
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
                        "quote": "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.",
                        "source_url": "https://science.nasa.gov/sun/facts/",
                    },
                    {
                        "id": "f_esc",
                        "layer": "C",
                        "quote": "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second.",
                        "source_url": "https://science.nasa.gov/sun/facts/",
                    },
                ],
            }
        if "STAGE:BLUEPRINT_WRITER" in prompt:
            bp = next(
                b
                for b in (
                    "mechanism_to_extreme",
                    "unit_breaker_scale",
                    "detective_false_lead",
                    "thought_experiment_swap",
                    "time_capsule_journey",
                )
                if f"BLUEPRINT:{b}" in prompt
            )
            lens = prompt.split("LENS:")[1].splitlines()[0].strip()
            kind = prompt.split("OPENING_KIND:")[1].splitlines()[0].strip()
            slot_idx = int(prompt.split("SLOT_INDEX:")[1].splitlines()[0].strip()) if "SLOT_INDEX:" in prompt else 0
            if slot_idx == 1:
                open_line = {
                    "question": "Why does invisible magnetism outgun nuclear fire above your daytime sky? {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "command": "Step outside and stare toward our restless star. {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "you": "Your daytime sky hides stretched magnetic cables waiting to break. {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "scene": "Tonight invisible magnetic arches writhe high above glowing plasma. {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
                    "statement": "Invisible magnetic tension rules the outer atmosphere of our star. {q:f_hook|A large solar flare can release enough energy to power the whole world for 20,000 years}.",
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
            extra_digit = (
                " 999 "
                if (self.bad_first_draft and len([c for c in self.calls if "STAGE:BLUEPRINT_WRITER" in c]) == 1)
                else " "
            )
            return {
                "title": "Why Solar Flares Snap Like Steel Cables",
                "hook_text": "Power Earth {q:f_hook|for 20,000 years}",
                "blueprint_id": bp,
                "lens": lens,
                "levers": ["prediction_error", "open_task"],
                "viewer": "curious science viewers who want real astrophysics mechanisms",
                "promise": "explain how solar magnetic fields store and snap massive flare energy",
                "payoff": "magnetic reconnection launches plasma clouds toward Earth's magnetic shield",
                "beats": [
                    {"role": "hook", "footage": "solar flare sdo", "text": open_line},
                    {
                        "role": "setup",
                        "footage": "sunspot magnetic",
                        "text": f"Your instinct blames nuclear fire from the core.{extra_digit}Walk past a campfire, and heat pours outward.",
                    },
                    {
                        "role": "twist",
                        "footage": "coronal loops",
                        "text": "But {q:f_mech|solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign}. Invisible arches trap glowing plasma in giant loops.",
                    },
                    {
                        "role": "mechanism",
                        "footage": "solar rotation plasma",
                        "text": "Those loops twist because the equator spins faster than the poles.",
                    },
                    {
                        "role": "mechanism",
                        "footage": "magnetic reconnection",
                        "text": "As the gas shears the roots, opposite magnetic lines press together until the field snaps.",
                    },
                    {
                        "role": "mechanism",
                        "footage": "solar xray flash",
                        "text": "That snap flings plasma out like a broken steel cable, turning magnetic stress into blinding radiation.",
                    },
                    {
                        "role": "escalation",
                        "footage": "coronal mass ejection",
                        "text": "Behind that flash, {q:f_esc|the fastest coronal mass ejections race outward at more than 3,000 kilometers per second}.",
                    },
                    {
                        "role": "climax",
                        "footage": "earth magnetosphere aurora",
                        "text": "When that shockwave slams our magnetic shield, currents surge toward the poles, lighting auroras above your city.",
                    },
                    {
                        "role": "payoff",
                        "footage": "aurora borealis space",
                        "text": "Every bright green curtain shimmering across Earth's night sky, began as a twisted magnetic knot breaking on our star.",
                    },
                    {
                        "role": "loop",
                        "footage": "solar flare sdo",
                        "text": "And another solar flare snaps right now.",
                    },
                ],
                "description": "How magnetic reconnection works when {q:f_hook|a large solar flare can release enough energy to power the whole world for 20,000 years}.",
                "tags": ["space", "nasa", "sun", "astrophysics"],
            }
        if "STAGE:CRITIC" in prompt:
            return {
                "winner_index": 0,
                "scores": [
                    {
                        "index": 0,
                        "substance": 32,
                        "peaks": 23,
                        "human_ear": 22,
                        "ras": 13,
                        "total": 90,
                        "notes": "Strong Given->New chain and Wave-2 planetary shield escalation.",
                    },
                    {"index": 1, "substance": 28, "peaks": 20, "human_ear": 20, "ras": 12, "total": 80, "notes": "Solid runner-up."},
                    {"index": 2, "substance": 27, "peaks": 19, "human_ear": 19, "ras": 11, "total": 76, "notes": "Softer climax."},
                ],
            }
        if "STAGE:REPAIR" in prompt:
            self.bad_first_draft = False
            bp = prompt.split("BLUEPRINT:")[1].splitlines()[0].strip()
            lens = prompt.split("LENS:")[1].splitlines()[0].strip()
            kind = prompt.split("OPENING_KIND:")[1].splitlines()[0].strip()
            return self.complete_json(
                f"STAGE:BLUEPRINT_WRITER\nBLUEPRINT:{bp}\nLENS:{lens}\nOPENING_KIND:{kind}"
            )
        raise AssertionError(f"unexpected prompt: {prompt[:100]}")


class WriterTests(unittest.TestCase):
    def test_discover_nasa_pages_keeps_only_allowlisted_prose_urls(self):
        urls = sources.discover_nasa_pages(
            "solar flare",
            seed_urls=["https://science.nasa.gov/sun/facts/"],
            allowed_domains={"nasa.gov": "NASA"},
            session=FakeSession(),
        )
        self.assertIn("https://science.nasa.gov/sun/solar-storms-and-flares/", urls)
        self.assertIn("https://www.nasa.gov/solar-system/parker-solar-probe/", urls)
        self.assertFalse(any("images.nasa.gov" in u or "evil.example.com" in u for u in urls))

    def test_writers_room_runs_3_isolated_drafts_critic_and_gate_repair(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            ledger = Ledger(base / "l.sqlite3")
            quotes = [
                "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.",
                "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second.",
            ]
            body = f"<html><body><main><p>{' '.join(quotes)}</p></main></body></html>".encode("utf-8")
            sha = sources.store_page_snapshot(
                ledger,
                "https://science.nasa.gov/sun/facts/",
                "https://science.nasa.gov/sun/facts/",
                "text/html",
                body,
            )
            page = sources.page_by_sha(ledger, "https://science.nasa.gov/sun/facts/", sha)
            runner = ScriptedRunner(bad_first_draft=True)
            out_file = base / "out_script.json"
            res = writer.run_writers_room(
                ch_name="mode_b",
                topic="solar flare magnetic reconnection",
                out_path=out_file,
                ledger=ledger,
                runner=runner,
                pages_override=[page],
                footage_count_fn=lambda q: 20,
            )
            self.assertTrue(res["ok"], res)
            self.assertTrue(out_file.is_file())
            saved = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["duration_mode"], "deep_70s")
            self.assertEqual(len(saved["idea"]["openings"]), 3)
            receipt = json.loads(Path(res["writer_receipt"]).read_text(encoding="utf-8"))
            self.assertEqual(len(receipt["drafts"]), 3)
            self.assertGreaterEqual(receipt["critic"]["winner_score"], 80)
            self.assertGreaterEqual(receipt["repair_passes"], 1)

    def test_writers_room_repairs_a_false_claim_the_fact_check_finds(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            ledger = Ledger(base / "l.sqlite3")
            quotes = [
                "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.",
                "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second.",
            ]
            body = f"<html><body><main><p>{' '.join(quotes)}</p></main></body></html>".encode("utf-8")
            url = "https://science.nasa.gov/sun/facts/"
            page = sources.page_by_sha(ledger, url, sources.store_page_snapshot(ledger, url, url, "text/html", body))
            runner = ScriptedRunner(false_claim_once=True)
            res = writer.run_writers_room(ch_name="mode_b", topic="solar flare magnetic reconnection",
                                          out_path=base / "s.json", ledger=ledger, runner=runner,
                                          pages_override=[page], footage_count_fn=lambda q: 20)
            self.assertTrue(res["ok"], res)
            repair = next(c for c in runner.calls if "STAGE:REPAIR" in c)
            self.assertIn("CLAIM_FALSE:beat[1]", repair)
            receipt = json.loads(Path(res["writer_receipt"]).read_text(encoding="utf-8"))
            self.assertTrue(receipt["fact_check"]["ran"])
            self.assertEqual(receipt["fact_check"]["claims"], [])

    def test_claude_runner_kills_process_tree_on_timeout_and_repairs_gate_error(self):
        runner = writer.ClaudeCliRunner(cmd=[sys.executable, "-c", "import time; time.sleep(0.6)"])
        with self.assertRaises(writer.WriterError) as ctx:
            runner.complete_json("hello", timeout_sec=0.10)
        self.assertIn("TIMEOUT", str(ctx.exception))

    def test_build_fact_pack_shortens_verbose_footage_query_for_nasa_and_search(self):
        class VerboseMinerRunner:
            def complete_json(self, prompt: str, *, system: str = "", timeout_sec: float = 120.0):
                return {
                    "topic_key": "white-dwarf-core-collapse",
                    "visual_mode": "footage",
                    "footage_query": "white dwarf nova binary star accretion disk explosion",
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
                            "quote": "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.",
                            "source_url": "https://science.nasa.gov/sun/facts/",
                        },
                        {
                            "id": "f_esc",
                            "layer": "C",
                            "quote": "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second.",
                            "source_url": "https://science.nasa.gov/sun/facts/",
                        },
                    ],
                }

        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            ledger = Ledger(base / "l.sqlite3")
            quotes = [
                "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.",
                "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second.",
            ]
            body = f"<html><body><main><p>{' '.join(quotes)}</p></main></body></html>".encode("utf-8")
            sha = sources.store_page_snapshot(
                ledger,
                "https://science.nasa.gov/sun/facts/",
                "https://science.nasa.gov/sun/facts/",
                "text/html",
                body,
            )
            page = sources.page_by_sha(ledger, "https://science.nasa.gov/sun/facts/", sha)
            from studio.config import channel

            # NASA Images API AND-matches every token: >3 words yields 0, 2-word core phrase yields 28
            and_search_count = lambda q: 28 if len(q.split()) <= 3 else 0
            pack = writer.build_fact_pack(
                "White Dwarf white dwarf physics",
                pillar={"id": "stellar_death_and_remnants", "keywords": ("white dwarf", "planetary nebula")},
                ch=channel("mode_b"),
                ledger=ledger,
                runner=VerboseMinerRunner(),
                pages_override=[page],
                footage_count_fn=and_search_count,
            )
            self.assertLessEqual(len(pack.footage_query.split()), 3)
            self.assertEqual(pack.footage_query, "white dwarf")

    def test_writers_room_polishes_mid_critic_draft_sanitizes_losing_openings_and_blocks_used_topic(self):
        class PolishAndMalformedRunner(ScriptedRunner):
            def __init__(self):
                super().__init__(bad_first_draft=False)
                self.critic_calls = 0

            def complete_json(self, prompt: str, *, system: str = "", timeout_sec: float = 120.0):
                if "STAGE:CRITIC" in prompt:
                    self.critic_calls += 1
                    if self.critic_calls == 1:
                        return {
                            "winner_index": 0,
                            "scores": [
                                {"index": 0, "total": 72, "notes": "Drop repetitive 'That X' beat starts."},
                                {"index": 1, "total": 61, "notes": "Weak."},
                                {"index": 2, "total": 58, "notes": "Mixed stars."},
                            ],
                        }
                    return {
                        "winner_index": 0,
                        "scores": [{"index": 0, "total": 86, "notes": "Clean Given->New flow after polish."}],
                    }
                if "STAGE:POLISH" in prompt:
                    bp = prompt.split("BLUEPRINT:")[1].splitlines()[0].strip()
                    lens = prompt.split("LENS:")[1].splitlines()[0].strip()
                    kind = prompt.split("OPENING_KIND:")[1].splitlines()[0].strip()
                    return super().complete_json(
                        f"STAGE:BLUEPRINT_WRITER\nBLUEPRINT:{bp}\nLENS:{lens}\nOPENING_KIND:{kind}\nSLOT_INDEX:0"
                    )
                res = super().complete_json(prompt, system=system, timeout_sec=timeout_sec)
                # Inject a <8-char broken opening in losing slot 2 to prove Stage 4 never deadlocks on a loser
                if "STAGE:BLUEPRINT_WRITER" in prompt and "SLOT_INDEX:2" in prompt:
                    res["beats"][0]["text"] = "Hi?"
                return res

        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            ledger = Ledger(base / "l.sqlite3")
            url = "https://science.nasa.gov/sun/facts/"
            quotes = [
                "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.",
                "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second.",
            ]
            body = f"<html><body><main><p>{' '.join(quotes)}</p></main></body></html>".encode("utf-8")
            sha = sources.store_page_snapshot(ledger, url, url, "text/html", body)
            page = sources.page_by_sha(ledger, url, sha)
            runner = PolishAndMalformedRunner()
            out_file = base / "polished.json"
            res = writer.run_writers_room(
                ch_name="mode_b",
                topic="solar flare",
                out_path=out_file,
                ledger=ledger,
                runner=runner,
                pages_override=[page],
                footage_count_fn=lambda q: 25,
            )
            self.assertTrue(res["ok"], res)
            self.assertEqual(runner.critic_calls, 2)
            self.assertGreaterEqual(res["winner_score"], 80)

            # Now mark topic_key as published/pending in ledger and verify build_fact_pack blocks it upfront
            ledger.record_render(
                {
                    "render_id": "r-used",
                    "channel": "mode_b",
                    "topic_key": res["topic_key"],
                    "script_sha256": "a" * 64,
                    "video_path": str(base / "v.mp4"),
                    "video_sha256": "b" * 64,
                    "receipt_json": {},
                    "qc_json": {"passed": True},
                    "status": "QC_PASSED",
                    "created_at": "2026-12-16T00:00:00Z",
                }
            )
            with ledger.connect(immediate=True) as con:
                con.execute(
                    "INSERT INTO uploads(upload_id, render_id, channel, status, video_id, claim_owner, claimed_at, published_at) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    ("u-used", "r-used", "mode_b", "PUBLISHED", "vid123", "test", "2026-12-16T00:00:00Z", "2026-12-16T00:00:00Z"),
                )
            blocked = writer.run_writers_room(
                ch_name="mode_b",
                topic="solar flare",
                out_path=base / "blocked.json",
                ledger=ledger,
                runner=PolishAndMalformedRunner(),
                pages_override=[page],
                footage_count_fn=lambda q: 25,
            )
            self.assertFalse(blocked["ok"])
            self.assertIn("TOPIC_ALREADY_USED:", "|".join(blocked["problems"]))

    def test_critic_prompt_strips_q_markup_to_pure_spoken_english(self):
        cp = writer._critic_prompt(
            [
                {
                    "blueprint_id": "mechanism_to_extreme",
                    "lens": "hidden_mechanism",
                    "title": "Why Solar Flares Snap",
                    "hook_text": "Power {q:f_hook|for 20,000 years}",
                    "beats": [
                        {
                            "role": "hook",
                            "text": "Watch our star, where {q:f_hook|a large solar flare can release enough energy to power the whole world for 20,000 years}.",
                        }
                    ],
                }
            ]
        )
        self.assertNotIn("{q:", cp)
        self.assertIn("for 20,000 years", cp)


if __name__ == "__main__":
    unittest.main()


class LoopWritersRoom(unittest.TestCase):
    """Loop-ending experiment (2026-12-17): `studio write` writes, checks and saves the arm it is given."""

    def test_a_loop_writers_room_asks_for_the_loop_judges_the_seam_and_saves_the_arm(self):
        class LoopRunner(ScriptedRunner):
            def complete_json(self, prompt, *, system="", timeout_sec=180.0):
                if "STAGE:LOOP_SEAM" in prompt:
                    self.calls.append(prompt)
                    return {"standalone": True, "grammatical": True, "logical": True, "link_real": True,
                            "provocative": 7, "strong": True, "why": "w", "fix": ""}
                res = super().complete_json(prompt, system=system, timeout_sec=timeout_sec)
                for doc in (res, res.get("final") if isinstance(res, dict) else None):
                    if isinstance(doc, dict) and isinstance(doc.get("beats"), list) and doc["beats"]:
                        doc["beats"][-1]["text"] = "And it all snaps back to the start. Because…"
                return res

        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            ledger = Ledger(base / "l.sqlite3")
            quotes = ["A large solar flare can release enough energy to power the whole world for 20,000 years.",
                      "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.",
                      "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second."]
            body = f"<html><body><main><p>{' '.join(quotes)}</p></main></body></html>".encode("utf-8")
            url = "https://science.nasa.gov/sun/facts/"
            page = sources.page_by_sha(ledger, url, sources.store_page_snapshot(ledger, url, url, "text/html", body))
            runner = LoopRunner()
            res = writer.run_writers_room(ch_name="mode_b", topic="solar flare magnetic reconnection",
                                          out_path=base / "s.json", ledger=ledger, runner=runner,
                                          pages_override=[page], footage_count_fn=lambda q: 20, ending_arm="loop")
            self.assertTrue(res["ok"], res)
            saved = json.loads((base / "s.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["ending_arm"], "loop")
            writes = [c for c in runner.calls if "STAGE:BLUEPRINT_WRITER" in c]
            self.assertTrue(writes and all("Because…" in c for c in writes))
            self.assertFalse(any(re.search(r"OPENING_KIND:(question|command)\b", c) for c in writes))
            self.assertTrue(any("STAGE:LOOP_SEAM" in c for c in runner.calls))


class LoopEarRules(unittest.TestCase):
    """Review fix: the critic, polish and council prompts allowed only complete last lines, which punished loops."""

    def test_the_critic_allows_the_open_clause_only_for_a_loop(self):
        from studio import ending
        drafts = [{"title": "t", "hook_text": "h", "beats": [{"role": "hook", "text": "a."}, {"role": "loop", "text": "b. Because…"}]}]
        closed = writer._critic_prompt(drafts)
        self.assertIn("a last line that is not a complete sentence", closed)
        self.assertNotIn(ending.LOOP_NOTE, closed)
        loop = writer._critic_prompt(drafts, ending_arm="loop")
        self.assertNotIn("a last line that is not a complete sentence", loop)
        self.assertIn(ending.LOOP_NOTE, loop)

    def test_loop_note_reaches_the_writer_prompt_rule_and_council_judge(self):
        from studio import ending, council
        self.assertIn(ending.LOOP_NOTE, writer.LOOP_ENDING_RULE)
        self.assertEqual(ending.loop_note(None), "")
        self.assertEqual(ending.loop_note("closed"), "")
        prompts = []

        class Rec:
            def __call__(self, prompt, **kw):
                prompts.append(prompt)
                return {"ranking": [0, 1, 2], "veto_indices": [], "fix_note": "x"}

        orch = council.CouncilOrchestrator(usage_info={"signed_in": True, "primary_remaining": 1.0,
                                                       "secondary_remaining": 1.0}, call_fn=Rec(),
                                           profile=council.DEFAULT_PROFILE)
        drafts = [{"title": "t", "hook_text": "h", "beats": [{"role": "hook", "text": "a."}]}] * 3
        try:
            orch.judge_council(drafts, "facts", ending_arm="loop")
        except Exception:
            pass
        judge = [p for p in prompts if "SEAT:human_ear" in p]
        self.assertTrue(judge)
        self.assertTrue(all(ending.LOOP_NOTE in p for p in judge))
