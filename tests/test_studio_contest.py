"""The automated five-pair script contest (docs/script-contest-procedure.md) on fake models and a real fact pack."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from studio import contest, hound_store, sources, writer
from studio.config import channel
from studio.ledger import Ledger

try:
    from test_studio_writer import ScriptedRunner
except ImportError:  # run as tests.test_studio_contest
    from tests.test_studio_writer import ScriptedRunner

URL = "https://science.nasa.gov/sun/facts/"
QUOTES = [
    "A large solar flare can release enough energy to power the whole world for 20,000 years.",
    "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.",
    "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second.",
]
SCORES = {"A": 8, "B": 7, "C": 6, "D": 5, "E": 4}


class ContestRunner:
    """Answers the contest's stages; drafts come from the writer test's scripted drafts."""

    checks_facts = True  # answers STAGE:FACT_CHECK itself instead of the real Claude CLI

    def __init__(self, *, refuse_pairs=(), fail_draft=(), bad_ballot_voter=None, false_claims=None, fact_check_fails=False):
        self.w = ScriptedRunner()
        self.refuse_pairs, self.fail_draft, self.bad_ballot_voter = set(refuse_pairs), set(fail_draft), bad_ballot_voter
        self.false_claims = dict(false_claims or {})  # pair -> "once" | "always" (or "*": every script)
        self.fact_check_fails = fact_check_fails
        self.prompts: list[str] = []

    def _fact_check(self, prompt, pair):
        if self.fact_check_fails:
            raise RuntimeError("fact checker fell over")
        how = self.false_claims.get(pair) or self.false_claims.get("*")
        if not how:
            return {"errors": []}
        if how == "once":
            self.false_claims[pair] = None
        line = re.search(r"^beat 1: (.+)$", prompt, re.M)[1]
        return {"errors": [{"beat": 1, "quote": " ".join(line.split()[:4]), "verdict": "false", "contradicts": "f_x: one way",
                            "why": "one-way time sold as a reply",
                            "fix": "say it takes two days"}]}

    def _slot_draft(self, prompt):
        head = "\n".join(l for l in prompt.splitlines() if l.split(":")[0] in ("BLUEPRINT", "LENS", "OPENING_KIND", "SLOT_INDEX"))
        return self.w.complete_json("STAGE:BLUEPRINT_WRITER\n" + head)

    def complete_json(self, prompt, *, system="", timeout_sec=0):
        self.prompts.append(prompt)
        pair = (re.search(r"^PAIR:(\w+)", prompt, re.M) or [None, None])[1]
        if "STAGE:FACT_CHECK" in prompt:
            return self._fact_check(prompt, pair)
        if "STAGE:CONTEST_DRAFT" in prompt:
            if pair in self.fail_draft:
                raise RuntimeError("model fell over")
            return self._slot_draft(prompt)
        if "STAGE:CONTEST_ATTACK" in prompt or "STAGE:CONTEST_REPAIR" in prompt:
            final = self._slot_draft(prompt)
            if pair in self.refuse_pairs:
                final["beats"][1]["text"] = "Your instinct blames nuclear fire from the core. 999 Walk past a campfire."
            return {"attacks": [f"{pair} attack"], "final": final}
        if "STAGE:CONTEST_BALLOT" in prompt or "STAGE:CONTEST_LEAD" in prompt:
            voter = (re.search(r"^VOTER:(\S+)", prompt, re.M) or [None, "lead"])[1]
            letters = re.findall(r"^=== SCRIPT ([A-E]) ===", prompt, re.M)
            if voter == self.bad_ballot_voter:
                return {"scores": [{"letter": "Z", "overall": 9}, {"letter": letters[0], "overall": 42}]}
            return {"scores": [{"letter": L, "hook": 7, "window": 7, "arc": 7, "ear": 7, "sense": 7, "honesty": 7,
                                "picture": 7, "ending": 7, "overall": SCORES[L], "strongest": "s", "flaw": "f"} for L in letters]}
        return self.w.complete_json(prompt, system=system, timeout_sec=timeout_sec)


class ContestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.ledger = Ledger(self.base / "l.sqlite")
        hound_store.ensure(self.ledger)
        body = f"<html><body><main><p>{' '.join(QUOTES)}</p></main></body></html>".encode()
        sha = sources.store_page_snapshot(self.ledger, URL, URL, "text/html", body)
        self.page = sources.page_by_sha(self.ledger, URL, sha)
        self.pack = writer.build_fact_pack("solar flare magnetic reconnection", pillar={"id": "sun", "keywords": ["sun"]},
                                           ch=channel("mode_b"), ledger=self.ledger, runner=ScriptedRunner(),
                                           pages_override=[self.page], footage_count_fn=lambda q: 20)

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, runner=None, **kw):
        runner = runner or ContestRunner()
        cid = contest.run_contest(self.ledger, runner, topic="solar flare", pack=self.pack, out_root=self.base / "contests", **kw)
        return cid, contest.load(self.ledger, cid), runner

    def test_the_full_contest_ends_waiting_for_the_operator_with_every_artifact(self):
        cid, c, _ = self._run(operator_ideas="mention the aurora over your city")
        self.assertEqual(c["status"], "awaiting_operator")
        folder = Path(c["folder"])
        for name in ["brief.md", "letters.json", "tally.json", "lead.json"] + [f"{p}-{k}.json" for p in contest.PAIRS for k in ("draft", "final", "check")]:
            self.assertTrue((folder / name).is_file(), name)
        self.assertEqual(len(list(folder.glob("ballot-*.json"))), 10)
        self.assertIn("the operator wants this", (folder / "brief.md").read_text(encoding="utf-8"))
        self.assertIn("mention the aurora over your city", (folder / "brief.md").read_text(encoding="utf-8"))
        self.assertEqual(c["tally"]["winner"], "A")

    def test_a_script_still_refused_after_its_repair_is_out_and_not_lettered(self):
        cid, c, runner = self._run(ContestRunner(refuse_pairs={"audio"}))
        self.assertEqual(c["pairs"]["audio"]["state"], "out")
        self.assertIn("FREE_CHAR", c["pairs"]["audio"]["reason"])
        self.assertNotIn("audio", c["letters"].values())
        self.assertEqual(sum("STAGE:CONTEST_REPAIR" in p and "PAIR:audio" in p for p in runner.prompts), 1)

    def test_when_no_script_passes_the_three_best_wait_for_you(self):
        """Operator, 2026-12-18: if nothing passed, show the three best and let me confirm which goes on."""
        cid, c, _ = self._run(ContestRunner(refuse_pairs=set(contest.PAIRS)))
        self.assertEqual(c["status"], "awaiting_operator")
        self.assertTrue(c["rescue"])
        self.assertEqual(len(c["letters"]), len(contest.PAIRS))
        self.assertEqual(c["top"], ["A", "B", "C"])

    def test_one_script_that_passed_goes_on_as_usual(self):
        cid, c, _ = self._run(ContestRunner(refuse_pairs=set(contest.PAIRS[1:])))
        self.assertFalse(c.get("rescue"))
        self.assertEqual(list(c["letters"].values()), [contest.PAIRS[0]])
        self.assertEqual(c["tally"]["winner"], "A")

    def test_choosing_a_refused_script_repairs_it_first_or_says_why_in_plain_words(self):
        runner = ContestRunner(refuse_pairs=set(contest.PAIRS))
        cid, c, _ = self._run(runner)
        with self.assertRaises(contest.ContestError) as e:   # the repair fails again: plain words, no code
            contest.act(self.ledger, runner, cid, "accept", letter="A", scripts_dir=self.base / "scripts")
        self.assertNotRegex(str(e.exception), r"[A-Z]{3,}_[A-Z]")
        runner.refuse_pairs.clear()                          # this time the repair works
        out = contest.act(self.ledger, runner, cid, "accept", letter="B", scripts_dir=self.base / "scripts")
        self.assertTrue(Path(out["script_path"]).is_file())
        self.assertEqual(contest.load(self.ledger, cid)["status"], "accepted")

    def test_accept_all_saves_every_one_it_can_and_names_the_rest(self):
        """Operator, 2026-12-19: "click approve all and just send them working"."""
        runner = ContestRunner(refuse_pairs=set(contest.PAIRS))
        cid, c, _ = self._run(runner)
        first = c["letters"][c["top"][0]]
        runner.refuse_pairs = {first}                       # the best one cannot be repaired, the other two can
        out = contest.act(self.ledger, runner, cid, "accept_all", scripts_dir=self.base / "scripts")
        self.assertEqual([L for L, _ in out["accepted"]], c["top"][1:])
        self.assertTrue(all(Path(p).is_file() for _, p in out["accepted"]))
        self.assertEqual(list(out["failed"]), [c["top"][0]])
        self.assertNotRegex(out["failed"][c["top"][0]], r"[A-Z]{3,}_[A-Z]")
        after = contest.load(self.ledger, cid)
        self.assertEqual(after["status"], "accepted")
        self.assertEqual(after["scripts_accepted"], [p for _, p in out["accepted"]])

    def test_accept_all_on_an_older_contest_takes_the_three_best_by_score(self):
        cid, c, runner = self._run()
        tally = {k: v for k, v in c["tally"].items() if k != "ranked"}          # as contests were before 2026-12-18
        tally["scripts"] = {L: {**s, "peer_mean": {"A": 1, "B": 9, "C": 5, "D": 7, "E": 3}[L]} for L, s in tally["scripts"].items()}
        contest._save(self.ledger, cid, payload={"tally": tally})
        out = contest.act(self.ledger, runner, cid, "accept_all", scripts_dir=self.base / "scripts")
        self.assertEqual([L for L, _ in out["accepted"]], ["B", "D", "C"])

    def test_accept_all_with_nothing_repaired_keeps_the_contest_waiting(self):
        runner = ContestRunner(refuse_pairs=set(contest.PAIRS))
        cid, _, _ = self._run(runner)
        with self.assertRaises(contest.ContestError):
            contest.act(self.ledger, runner, cid, "accept_all", scripts_dir=self.base / "scripts")
        self.assertEqual(contest.load(self.ledger, cid)["status"], "awaiting_operator")

    def test_a_refusal_reads_as_one_plain_line(self):
        for code in ("CLAIM_FALSE:beat 2 x", "NARRATION_LENGTH:80s", "ASK_TOO_TALL:rows", "LOOP_SEAM_STANDALONE:x", "ODD_THING:y"):
            line = contest.plain(code)
            self.assertNotIn("_", line)
            self.assertRegex(line, "[а-я]")

    def test_a_dug_card_lends_its_verified_pages_to_the_fact_pack(self):
        # live board 2026-12-17: every contest on a dug card failed at once ("'str' object has no attribute 'get'"):
        # the hound stores dig as {"angles": [...], "pages": [...]} and the contest read it as a list
        card = {"fact": {"quote": "", "url": "", "verified": False},
                "dig": {"angles": [{"angle": "a1", "first_line": "f", "why": "w",
                                    "fact": {"quote": QUOTES[0], "url": URL, "verified": True}}], "pages": [URL]}}
        pages = contest._card_pages(self.ledger, card, channel("mode_b").source_domains)
        self.assertEqual([pg.final_url for pg in pages], [URL])

    def test_a_card_without_a_verified_page_stops_at_the_brief_instead_of_searching_by_name(self):
        """Operator, 2026-12-17: the black hole card's contest wrote about Icarus. Measured on all 10 past card
        contests: 7 of 7 with the card's own verified page stayed on the card, 0 of 3 open searches by name did."""
        card = hound_store.add_card(self.ledger, {"topic": "primordial black hole star explosion", "score": 5,
                                                  "fact": {"quote": "", "url": "", "verified": False}})
        runner = ContestRunner()
        cid = contest.run_contest(self.ledger, runner, card_id=card, out_root=self.base / "contests")
        c = contest.load(self.ledger, cid)
        self.assertEqual(c["status"], "failed")
        self.assertTrue(c["note"].startswith("NO_CARD_SOURCE"), c["note"])
        self.assertEqual(runner.prompts, [])

    def test_a_false_claim_gets_one_repair_and_a_pair_that_keeps_it_is_out(self):
        cid, c, runner = self._run(ContestRunner(false_claims={"audio": "always", "visual": "once"}))
        self.assertEqual(c["pairs"]["audio"]["state"], "out")
        self.assertIn("CLAIM_FALSE", c["pairs"]["audio"]["reason"])
        self.assertEqual(c["pairs"]["visual"]["state"], "valid")
        repair = next(p for p in runner.prompts if "STAGE:CONTEST_REPAIR" in p and "PAIR:visual" in p)
        self.assertIn("CLAIM_FALSE:beat[1]", repair)
        self.assertIn("say it takes two days", repair)
        chk = json.loads((Path(c["folder"]) / "visual-check.json").read_text(encoding="utf-8"))
        self.assertTrue(chk["fact_check"]["ran"])

    def test_a_failed_fact_check_leaves_the_script_valid_and_marked(self):
        cid, c, _ = self._run(ContestRunner(fact_check_fails=True))
        self.assertEqual({v["state"] for v in c["pairs"].values()}, {"valid"})
        chk = json.loads((Path(c["folder"]) / "audio-check.json").read_text(encoding="utf-8"))
        self.assertFalse(chk["fact_check"]["ran"])
        self.assertIn("fell over", chk["fact_check"]["error"])

    def test_no_voter_sees_its_own_pairs_script_and_taste_reaches_the_ballot(self):
        _, c, runner = self._run()
        pair_of = c["letters"]
        for p in runner.prompts:
            if "STAGE:CONTEST_BALLOT" in p:
                voter_pair = re.search(r"^VOTER:(\w+)-", p, re.M)[1]
                shown = re.findall(r"^=== SCRIPT ([A-E]) ===", p, re.M)
                self.assertEqual(len(shown), 4)
                self.assertTrue(all(pair_of[L] != voter_pair for L in shown))
                self.assertIn("ADVICE", p)

    def test_the_lead_scores_without_seeing_any_ballot(self):
        _, _, runner = self._run()
        lead = [p for p in runner.prompts if "STAGE:CONTEST_LEAD" in p]
        self.assertEqual(len(lead), 1)
        self.assertNotIn("VOTER:", lead[0])
        self.assertNotIn("strongest", lead[0].split("Return JSON")[0])

    def test_a_failed_draft_drops_only_that_pair(self):
        _, c, _ = self._run(ContestRunner(fail_draft={"visual"}))
        self.assertEqual(c["pairs"]["visual"]["state"], "out")
        self.assertEqual(len(c["letters"]), 4)
        self.assertEqual(c["status"], "awaiting_operator")

    def test_with_no_script_written_there_is_no_vote(self):
        # operator 2026-12-18: only a script never written drops out; refused ones are scored when none passed
        _, c, runner = self._run(ContestRunner(fail_draft=set(contest.PAIRS)))
        self.assertEqual(c["status"], "awaiting_operator")
        self.assertIn("no script was written", c["note"])
        self.assertFalse(any("STAGE:CONTEST_BALLOT" in p for p in runner.prompts))

    def test_bad_ballot_scores_are_ignored_and_reported(self):
        cid, c, _ = self._run(ContestRunner(bad_ballot_voter="script-S"))
        events = [e for e in hound_store.recent_events(self.ledger, 200) if e["source"] == "contest" and e["kind"] == "ballot_problem"]
        self.assertTrue(events)
        self.assertNotIn("script-S", {v for s in c["tally"]["scripts"].values() for v in s["voters"]})

    def test_tally_follows_the_procedure_on_the_manual_carrington_ballots(self):
        rows = """visual-S,visual,,7,8,8,7
audio-S,audio,8,7,,6,8
platform-S,platform,8.5,7,8,,6.5
language-S,language,9,7,8,6,
script-S,script,8,,8,7,6
audio-H,audio,8,8,,6,7
script-H,script,8,,7.5,6.5,7
platform-H,platform,8,7,7,,6
visual-H,visual,,7,8,6,6
language-H,language,7,6,8,5,"""
        ballots = []
        for line in rows.splitlines():
            voter, pair, *vals = line.split(",")
            ballots.append({"voter": voter, "pair": pair, "scores": {L: float(v) for L, v in zip("ABCDE", vals) if v}})
        t = contest.tally(ballots, lead={"A": 8, "B": 7, "C": 8, "D": 6, "E": 6})
        # pair score = mean of its 2 members; script score = mean of the pairs that scored it
        self.assertAlmostEqual(t["scripts"]["A"]["peer_mean"], (8 + 8.25 + 8 + 8) / 4)
        self.assertAlmostEqual(t["scripts"]["C"]["peer_mean"], (8 + 7.5 + 8 + 7.75) / 4)
        self.assertAlmostEqual(t["scripts"]["A"]["all_mean"], (8 + 8.25 + 8 + 8 + 8) / 5)
        self.assertEqual(t["winner"], "A")


class OperatorActionTests(ContestTests):
    """After scoring the contest waits for the operator (operator, 2026-12-16: "Да чака мен")."""

    def _awaiting(self, runner=None):
        card = hound_store.add_card(self.ledger, {"topic": "solar flare", "angle": "magnetic snap", "score": 8})
        hound_store.set_status(self.ledger, card, "chosen")
        runner = runner or ContestRunner()
        cid = contest.run_contest(self.ledger, runner, card_id=card, pack=self.pack, out_root=self.base / "contests")
        return cid, card, runner

    def _act(self, cid, action, runner=None, **kw):
        return contest.act(self.ledger, runner or ContestRunner(), cid, action, scripts_dir=self.base / "scripts", **kw)

    def test_accept_writes_a_script_the_gate_passes_and_uses_the_card(self):
        cid, card, _ = self._awaiting()
        out = self._act(cid, "accept", letter="B")
        path = Path(out["script_path"])
        self.assertTrue(path.is_file())
        doc = json.loads(path.read_text(encoding="utf-8"))
        _s, blocking, _a, _e, _c = writer.check_candidate(doc, ch_name="mode_b", ch=channel("mode_b"), ledger=self.ledger,
                                                         pages=self.pack.pages, allow_repeat_cast=True)
        self.assertEqual(blocking, [])
        c = contest.load(self.ledger, cid)
        self.assertEqual((c["status"], c["winner"]), ("accepted", "B"))
        self.assertEqual(hound_store.get_card(self.ledger, card)["status"], "used")
        self.assertTrue(any(d["target_id"] == cid and d["action"] == "accept" for d in hound_store.decisions(self.ledger)))

    def test_an_edit_is_rechecked_and_a_refused_script_is_repaired_when_accepted(self):
        cid, _, _ = self._awaiting()
        good = self._act(cid, "edit", letter="A", beat=2, text="Your instinct blames nuclear fire from the core.")
        self.assertEqual(good["blocking"], [])
        bad = self._act(cid, "edit", letter="A", beat=2, text="Your instinct blames 999 fires from the core.")
        self.assertTrue(any(p.startswith("FREE_CHAR") for p in bad["blocking"]))
        out = self._act(cid, "accept", letter="A")               # operator 2026-12-18: repaired first, then saved
        self.assertTrue(Path(out["script_path"]).is_file())
        self.assertNotIn("999", Path(out["script_path"]).read_text(encoding="utf-8"))

    def test_for_the_operator_a_false_claim_is_a_warning_not_a_lock(self):
        # operator, 2026-12-16: the fact check blocks the machines; the operator sees it and stays the judge
        cid, _, _ = self._awaiting()
        flagging = ContestRunner(false_claims={"*": "always"})
        out = self._act(cid, "edit", flagging, letter="A", beat=2, text="Your instinct blames nuclear fire from the core.")
        self.assertEqual(out["blocking"], [])
        self.assertTrue(any(w.startswith("CLAIM_FALSE:beat[1]") for w in out["warnings"]), out)
        self.assertTrue(any("STAGE:FACT_CHECK" in p for p in flagging.prompts))
        self.assertTrue(Path(self._act(cid, "accept", letter="A")["script_path"]).is_file())

    def test_send_back_makes_exactly_one_repair_call_with_the_note(self):
        cid, _, _ = self._awaiting()
        runner = ContestRunner()
        out = self._act(cid, "send_back", runner, letter="A", note="name the aurora in the climax")
        calls = [p for p in runner.prompts if "STAGE:CONTEST_REPAIR" in p]
        self.assertEqual(len(calls), 1)
        self.assertIn("name the aurora in the climax", calls[0])
        self.assertEqual(out["blocking"], [])

    def test_reject_returns_the_card_to_the_reserve(self):
        cid, card, _ = self._awaiting()
        self._act(cid, "reject", note="none of these")
        self.assertEqual(contest.load(self.ledger, cid)["status"], "rejected")
        self.assertEqual(hound_store.get_card(self.ledger, card)["status"], "reserve")

    def test_actions_on_a_finished_contest_are_refused(self):
        cid, _, _ = self._awaiting()
        self._act(cid, "reject")
        with self.assertRaises(contest.ContestError):
            self._act(cid, "accept", letter="A")


if __name__ == "__main__":
    unittest.main()


class AutoTests(unittest.TestCase):
    """`studio auto` never waits in-process: it skips while a contest waits, renders an accepted one, else starts one."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "l.sqlite")
        contest.ensure(self.ledger)
        self.started, self.rendered = [], []

    def tearDown(self):
        self.tmp.cleanup()

    def _step(self, topic=None):
        from studio import cli

        def render(ledger, ch_name, cid):
            self.rendered.append(cid)
            return {"ok": True, "render_id": "r-1"}

        return cli._auto_contest(self.ledger, "mode_b", topic, render=render)

    def test_it_skips_while_a_contest_waits_for_the_operator(self):
        cid = contest.start(self.ledger, card_id=None, topic="x")
        contest._save(self.ledger, cid, status="awaiting_operator")
        r_doc, rep = self._step()
        self.assertIsNone(r_doc)
        self.assertEqual((rep["skipped"], rep["contest"]), ("awaiting_operator", cid))
        self.assertEqual((self.started, self.rendered), ([], []))

    def test_it_renders_an_accepted_contest(self):
        cid = contest.start(self.ledger, card_id=None, topic="x")
        contest._save(self.ledger, cid, status="accepted", script_path="s.json")
        r_doc, rep = self._step()
        self.assertEqual(r_doc["render_id"], "r-1")
        self.assertEqual(self.rendered, [cid])

    def test_it_never_starts_a_contest_itself(self):
        """Operator, 2026-12-17: "no Конкурси can run unless i started it"."""
        hound_store.add_card(self.ledger, {"topic": "good", "score": 9})
        r_doc, rep = self._step()
        self.assertIsNone(r_doc)
        self.assertEqual(contest.contests(self.ledger, 5), [])
        self.assertEqual(rep["skipped"], "no_contest")
        self.assertIn("board", rep["note"])

    def test_a_contest_left_running_by_a_dead_process_does_not_block_forever(self):
        cid = contest.start(self.ledger, card_id=None, topic="x")
        with self.ledger.connect() as con:
            con.execute("UPDATE contests SET ts='2026-01-01T00:00:00+00:00' WHERE contest_id=?", (cid,))
        _, rep = self._step(topic="fresh")
        self.assertEqual(contest.load(self.ledger, cid)["status"], "failed")
        self.assertEqual(rep["skipped"], "no_contest")
        self.assertEqual(len(contest.contests(self.ledger, 5)), 1)


SEAM_OK = {"standalone": True, "grammatical": True, "logical": True, "link_real": True, "provocative": 7,
           "strong": True, "why": "w", "fix": ""}


class LoopRunner(ContestRunner):
    """A contest runner whose finals end on an open clause and that answers STAGE:LOOP_SEAM (loop experiment)."""

    def __init__(self, *, seam=None, **kw):
        super().__init__(**kw)
        self.seam = dict(seam or SEAM_OK)

    def complete_json(self, prompt, *, system="", timeout_sec=0):
        if "STAGE:LOOP_SEAM" in prompt:
            self.prompts.append(prompt)
            return self.seam
        res = super().complete_json(prompt, system=system, timeout_sec=timeout_sec)
        if "STAGE:CONTEST_ATTACK" in prompt or "STAGE:CONTEST_REPAIR" in prompt:
            res["final"]["beats"][-1]["text"] = "And it all snaps back to the start. Because…"
        return res


class LoopContestTests(unittest.TestCase):
    """Loop-ending experiment, task 4: the contest writes, checks and keeps the ending arm it was started with."""

    setUp, tearDown = ContestTests.setUp, ContestTests.tearDown
    _awaiting, _act = OperatorActionTests._awaiting, OperatorActionTests._act

    def _loop(self, runner=None):
        card = hound_store.add_card(self.ledger, {"topic": "solar flare", "angle": "magnetic snap", "score": 8})
        runner = runner or LoopRunner()
        cid = contest.start(self.ledger, card_id=card, topic=None, ending_arm="loop")
        contest.run_contest(self.ledger, runner, card_id=card, pack=self.pack, out_root=self.base / "contests", contest_id=cid)
        return cid, runner

    def test_contest_start_records_the_arm(self):
        cid = contest.start(self.ledger, card_id=None, topic="x", ending_arm="closed", ending_override=True)
        c = contest.load(self.ledger, cid)
        self.assertEqual((c["ending_arm"], c["ending_override"]), ("closed", True))
        self.assertIsNone(contest.load(self.ledger, contest.start(self.ledger, card_id=None, topic="y"))["ending_arm"])

    def test_a_loop_contest_asks_for_the_loop_and_never_opens_with_a_question(self):
        cid, runner = self._loop()
        c = contest.load(self.ledger, cid)
        self.assertEqual(c["status"], "awaiting_operator", c["note"])
        drafts = [p for p in runner.prompts if "STAGE:CONTEST_DRAFT" in p]
        self.assertEqual(len(drafts), 5)
        for p in drafts:
            self.assertIn("Because…", p)
            self.assertNotIn("MUST be ONE complete sentence", p)
            self.assertNotRegex(p, r"OPENING_KIND:(question|command)\b")
        attacks = [p for p in runner.prompts if "STAGE:CONTEST_ATTACK" in p]
        self.assertTrue(all("as one sentence" in p for p in attacks))
        self.assertTrue(any("STAGE:LOOP_SEAM" in p for p in runner.prompts))
        self.assertTrue(any("as one sentence" in p for p in runner.prompts if "STAGE:CONTEST_BALLOT" in p))
        self.assertGreaterEqual(sum(1 for v in c["pairs"].values() if v["state"] == "valid"), 2)

    def test_a_closed_contest_has_no_loop_rule_and_no_seam_call(self):
        cid, _, runner = self._awaiting()
        self.assertIsNone(contest.load(self.ledger, cid).get("ending_arm"))
        self.assertFalse(any("STAGE:LOOP_SEAM" in p for p in runner.prompts))
        self.assertTrue(all("MUST be ONE complete sentence" in p for p in runner.prompts if "STAGE:CONTEST_DRAFT" in p))

    def test_a_failed_seam_refuses_the_pair(self):
        cid, _ = self._loop(LoopRunner(seam={**SEAM_OK, "logical": False, "fix": "use so"}))
        c = contest.load(self.ledger, cid)
        self.assertTrue(all(v["state"] == "out" for v in c["pairs"].values()), c["pairs"])
        self.assertTrue(all("LOOP_SEAM_LOGIC" in v.get("reason", "") for v in c["pairs"].values()))

    def test_operator_edit_seam_only_warns_and_accept_keeps_the_arm(self):
        cid, _ = self._loop()
        bad = LoopRunner(seam={**SEAM_OK, "logical": False})
        out = self._act(cid, "edit", bad, letter="A", beat=2, text="Your instinct blames nuclear fire from the core.")
        self.assertEqual(out["blocking"], [])
        self.assertTrue(any(w.startswith("LOOP_SEAM_LOGIC") for w in out["warnings"]), out)
        acc = self._act(cid, "accept", LoopRunner(), letter="A")
        self.assertEqual(json.loads(Path(acc["script_path"]).read_text(encoding="utf-8"))["ending_arm"], "loop")

    def test_send_back_keeps_the_contest_arm_even_after_a_malformed_version(self):
        """Review fix: send_back read the arm from the current doc; a version with doc None lost it."""
        cid, _ = self._loop()
        folder = Path(contest.load(self.ledger, cid)["folder"])
        pair = contest.load(self.ledger, cid)["letters"]["A"]
        cur = json.loads((folder / f"{pair}-current.json").read_text(encoding="utf-8"))
        (folder / f"{pair}-current.json").write_text(json.dumps({**cur, "doc": None}), encoding="utf-8")
        runner = LoopRunner()
        self._act(cid, "send_back", runner, letter="A", note="shorter")
        repair = next(c for c in runner.prompts if "STAGE:CONTEST_REPAIR" in c)
        self.assertIn("Because…", repair)
        self.assertNotIn("MUST be ONE complete sentence", repair)


class StopTests(unittest.TestCase):
    """Operator, 2026-12-17: "i should be able to STOP a конкурс not only deny it"."""

    setUp, tearDown = ContestTests.setUp, ContestTests.tearDown

    def test_a_stop_request_halts_the_contest_at_its_next_model_call(self):
        cid = contest.start(self.ledger, card_id=None, topic="solar flare")
        runner = ContestRunner()
        real = runner.complete_json
        calls = []

        def stop_after_three(prompt, **kw):
            calls.append(prompt)
            if len(calls) == 3:
                self.assertTrue(contest.request_stop(self.ledger, cid))
            return real(prompt, **kw)

        runner.complete_json = stop_after_three
        contest.run_contest(self.ledger, runner, ch_name="mode_b", topic="solar flare", pack=self.pack,
                            out_root=self.base / "contests", contest_id=cid, workers=1)
        c = contest.load(self.ledger, cid)
        self.assertEqual(c["status"], "stopped")
        self.assertIn("stopped by the operator", c["note"])
        self.assertLessEqual(len(calls), 4)  # the call in flight finishes; nothing new starts
        self.assertFalse(any("CONTEST_BALLOT" in p for p in calls))

    def test_only_a_running_contest_can_be_stopped(self):
        cid = contest.start(self.ledger, card_id=None, topic="x")
        contest._save(self.ledger, cid, status="awaiting_operator")
        self.assertFalse(contest.request_stop(self.ledger, cid))
        self.assertEqual(contest.load(self.ledger, cid)["status"], "awaiting_operator")
