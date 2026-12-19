import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from studio import board, contest, hound_store
from studio.ledger import Ledger

TOKEN = "t0k3n"


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.ledger = Ledger(base / "l.sqlite")
        hound_store.ensure(self.ledger)
        self.renders = base / "renders"
        r = self.renders / "mode_b-x-20261216T000000Z"
        r.mkdir(parents=True)
        (r / "x.mp4").write_bytes(bytes(range(256)) * 40)
        (r / "script.json").write_text(json.dumps({"title": "X title", "beats": []}), encoding="utf-8")
        (r / "secret.env").write_text("KEY=1", encoding="utf-8")
        self.gate = threading.Event()
        self.published = []
        self.contests, self.rendered, self.drawn = [], [], []

        def slow_hound(status):
            status.update(running=True, now="reading: test")
            self.gate.wait(5)
            return {"carded": 0}

        self.b = board.Board(self.ledger, renders_dir=self.renders, token=TOKEN, ch_name="mode_b",
                             jobs={"hound": slow_hound, "dig": lambda status, cid: {}, "idea": lambda status, text: "hc-x",
                                   "upload": lambda status, rid, *rest: self.published.append(rid) or {"ok": True},
                                   "contest": lambda status, card_id, idea, cid: self.contests.append((card_id, idea, cid)) or cid,
                                   "contest_act": lambda status, cid, body: {"ok": True},
                                   "render": lambda status, cid: self.rendered.append(cid) or {"ok": True},
                                   "drawn": lambda status, text: self.drawn.append(text) or {"ok": True}},
                             scripts_dir=base / "scripts")
        self.srv = board.make_server(0, self.b)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.gate.set()
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _req(self, path, *, body=None, token=TOKEN, headers=None):
        h = dict(headers or {})
        if body is not None:
            h["Content-Type"] = "application/json"
            if token:
                h["X-Board-Token"] = token
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=h,
                                     data=None if body is None else json.dumps(body).encode(), method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def _json(self, *a, **kw):
        code, raw, _ = self._req(*a, **kw)
        return code, json.loads(raw)

    def test_state_has_the_four_parts(self):
        code, st = self._json("/api/state")
        self.assertEqual(code, 200)
        self.assertTrue({"hound", "events", "cards", "renders", "decisions"} <= set(st))
        self.assertEqual(st["renders"][0]["title"], "X title")

    def test_an_idea_goes_straight_to_a_drawn_film_beside_the_hound(self):
        """Recipe, 2026-12-19: "🎨 Нарисувай филм" draws the idea without hound or contest; it takes the render slot,
        so the hound keeps working."""
        self.assertEqual(self._json("/api/drawn", body={"text": "  "})[0], 400)
        self.assertEqual(self._json("/api/hound/run", body={}), (200, {"started": True}))
        self.assertEqual(self._json("/api/drawn", body={"text": "my morning coffee"}), (200, {"started": True}))
        for _ in range(100):
            if self.drawn:
                break
            time.sleep(0.02)
        self.assertEqual(self.drawn, ["my morning coffee"])
        self.assertIn("sendDrawn()", (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8"))

    def test_a_post_without_the_token_is_refused(self):
        code, _, _ = self._req("/api/hound/run", body={}, token=None)
        self.assertEqual(code, 403)
        code, _, _ = self._req("/api/hound/run", body={}, token="wrong")
        self.assertEqual(code, 403)

    def test_a_foreign_host_header_is_refused(self):
        code, _, _ = self._req("/api/state", headers={"Host": "evil.example:80"})
        self.assertEqual(code, 403)

    def test_media_outside_the_allowlist_is_not_served(self):
        for path in ("/media/mode_b-x-20261216T000000Z/secret.env", "/media/mode_b-x-20261216T000000Z/..%2Fl.sqlite",
                     "/media/..%2F..%2Fl.sqlite/x.mp4", "/media/nope/x.mp4"):
            self.assertEqual(self._req(path)[0], 404, path)

    def test_video_supports_range_requests(self):
        code, raw, h = self._req("/media/mode_b-x-20261216T000000Z/x.mp4", headers={"Range": "bytes=10-19"})
        self.assertEqual((code, raw), (206, bytes(range(10, 20))))
        self.assertEqual(h["Content-Range"], f"bytes 10-19/{256 * 40}")

    def test_a_second_hound_run_while_one_runs_is_busy(self):
        self.assertEqual(self._json("/api/hound/run", body={})[1]["started"], True)
        time.sleep(0.1)
        self.assertEqual(self._json("/api/hound/run", body={})[1], {"started": False, "busy": "hound"})

    def test_choosing_a_card_sets_it_and_records_the_decision(self):
        cid = hound_store.add_card(self.ledger, {"topic": "t", "angle": "a", "score": 5})
        code, res = self._json(f"/api/card/{cid}", body={"action": "choose", "note": "yes"})
        self.assertEqual(code, 200)
        self.assertEqual(hound_store.get_card(self.ledger, cid)["status"], "chosen")
        self.assertEqual(hound_store.decisions(self.ledger)[0]["note"], "yes")

    def test_an_unknown_card_action_is_a_400(self):
        cid = hound_store.add_card(self.ledger, {"topic": "t", "angle": "a", "score": 5})
        self.assertEqual(self._json(f"/api/card/{cid}", body={"action": "explode"})[0], 400)

    def test_approving_an_upload_calls_publish_and_records_it(self):
        rid = "mode_b-x-20261216T000000Z"
        code, res = self._json(f"/api/render/{rid}", body={"action": "approve_upload", "note": "go"})
        self.assertEqual((code, res["started"]), (200, True))
        for _ in range(50):
            if self.published:
                break
            time.sleep(0.02)
        self.assertEqual(self.published, [rid])
        self.assertEqual(hound_store.decisions(self.ledger)[0]["action"], "approve_upload")

    def test_render_detail_reads_the_render_folder(self):
        code, d = self._json("/api/render/mode_b-x-20261216T000000Z")
        self.assertEqual((code, d["script"]["title"], d["video"]), (200, "X title", "x.mp4"))

    def _awaiting_contest(self):
        cid = contest.start(self.ledger, card_id=None, topic="solar flare")
        folder = Path(self.tmp.name) / "contests" / cid
        folder.mkdir(parents=True)
        doc = {"topic_key": "solar-flare", "title": "T", "beats": [{"role": "hook", "text": "x"}]}
        (folder / "script-current.json").write_text(json.dumps({"doc": doc, "blocking": [], "advice": [], "slot": {}, "version": 0}))
        contest._save(self.ledger, cid, status="awaiting_operator", payload={"folder": str(folder), "letters": {"A": "script"}})
        return cid

    def test_contest_start_needs_the_token_and_waits_for_the_hound(self):
        self.assertEqual(self._req("/api/contest/start", body={"topic": "x"}, token=None)[0], 403)
        self._req("/api/hound/run", body={})
        code, raw, _ = self._req("/api/contest/start", body={"card_id": "", "idea": "more aurora"})
        self.assertEqual(json.loads(raw), {"started": False, "busy": "hound"})
        self.gate.set()
        time.sleep(0.3)
        card = hound_store.add_card(self.ledger, {"topic": "aurora", "angle": "a", "score": 5})
        code, raw, _ = self._req("/api/contest/start", body={"card_id": card, "idea": "more aurora"})
        reply = json.loads(raw)
        self.assertTrue(reply["started"])
        time.sleep(0.2)
        self.assertEqual(self.contests, [(card, "more aurora", reply["contest_id"])])

    def test_contest_start_returns_the_new_contest_which_already_exists(self):
        """Operator, 2026-12-17: "пуснах конкурс през страницата и нищо не стана". The row was written inside the job
        thread, so the page's first poll found the previous contest on the same card and opened that one."""
        self.gate.set()
        card = hound_store.add_card(self.ledger, {"topic": "aurora", "angle": "a", "score": 5})
        old = contest.start(self.ledger, card_id=card, topic=None)
        self.b.jobs["contest"] = lambda status, card_id, idea, cid: self.gate.wait(5)  # job not finished yet
        self.gate.clear()
        code, raw, _ = self._req("/api/contest/start", body={"card_id": card, "idea": ""})
        reply = json.loads(raw)
        self.assertTrue(reply["started"])
        self.assertNotEqual(reply["contest_id"], old)
        self.assertEqual(contest.contests(self.ledger, 1)[0]["contest_id"], reply["contest_id"])
        self.assertEqual(contest.load(self.ledger, reply["contest_id"])["status"], "running")
        self.gate.set()

    def test_a_contest_with_no_card_takes_the_next_card_or_says_there_is_none(self):
        self.gate.set()
        reply = json.loads(self._req("/api/contest/start", body={"card_id": "", "idea": ""})[1])
        self.assertEqual((reply["started"], reply["error"]), (False, "no card chosen and none in the reserve"))
        card = hound_store.add_card(self.ledger, {"topic": "aurora", "angle": "a", "score": 5})
        reply = json.loads(self._req("/api/contest/start", body={"card_id": "", "idea": ""})[1])
        self.assertTrue(reply["started"])
        self.assertEqual(contest.load(self.ledger, reply["contest_id"])["card_id"], card)

    def test_a_contest_on_an_unknown_card_says_why_and_frees_the_hound(self):
        self.gate.set()
        code, raw, _ = self._req("/api/contest/start", body={"card_id": "hc-none", "idea": ""})
        reply = json.loads(raw)
        self.assertFalse(reply["started"])
        self.assertIn("hc-none", reply["error"])
        self.assertEqual(contest.contests(self.ledger, 5), [])
        self.assertTrue(json.loads(self._req("/api/hound/run", body={})[1])["started"])

    def test_contest_start_passes_the_chosen_ending(self):
        """Loop-ending experiment: the board's select sets the arm; automatic lets the experiment choose."""
        card = hound_store.add_card(self.ledger, {"topic": "aurora", "angle": "a", "score": 5})
        self.b.jobs["contest"] = lambda status, card_id, idea, cid: None
        for ending, arm, override in (("closed", "closed", True), ("loop", "loop", True), ("", "loop", False)):
            reply = json.loads(self._req("/api/contest/start", body={"card_id": card, "idea": "", "ending": ending})[1])
            self.assertTrue(reply["started"], reply)
            c = contest.load(self.ledger, reply["contest_id"])
            self.assertEqual((c["ending_arm"], c["ending_override"]), (arm, override), ending)
            time.sleep(0.2)
        code, raw, _ = self._req("/api/contest/start", body={"card_id": card, "idea": "", "ending": "bogus"})
        self.assertEqual(code, 400)
        self.assertIn("ending", json.loads(raw)["error"])

    def test_stop_asks_a_running_contest_to_stop_and_refuses_one_that_is_not_running(self):
        """Operator, 2026-12-17: "i should be able to STOP a конкурс not only deny it"."""
        cid = contest.start(self.ledger, card_id=None, topic="x")
        code, raw, _ = self._req(f"/api/contest/{cid}", body={"action": "stop"})
        self.assertEqual(code, 200, raw)
        self.assertTrue(contest.load(self.ledger, cid)["stop_requested"])
        contest._save(self.ledger, cid, status="awaiting_operator")
        self.assertEqual(self._req(f"/api/contest/{cid}", body={"action": "stop"})[0], 409)
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        self.assertIn("cAct({action:'stop'})", page)

    def test_each_contest_in_the_list_carries_its_cards_line(self):
        """Operator, 2026-12-17: the list showed topic keys ("primordial black hole star explosion") that did not
        say which candidate ran."""
        card = hound_store.add_card(self.ledger, {"topic": "pbh", "angle": "An atom-sized black hole eats a star.",
                                                  "score": 5})
        contest.start(self.ledger, card_id=card, topic=None)
        contest.start(self.ledger, card_id=None, topic="solar flare")
        rows = {c["card_id"] or c["topic"]: c for c in json.loads(self._req("/api/state")[1])["contests"]}
        self.assertEqual(rows[card]["title"], "An atom-sized black hole eats a star.")
        self.assertEqual(rows["solar flare"]["title"], "solar flare")
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        self.assertIn("esc(c.title||c.topic)", page)

    def test_state_carries_the_experiment_counts(self):
        sd = Path(self.b.scripts_dir) / "mode_b"
        sd.mkdir(parents=True, exist_ok=True)
        (sd / "2026-12-18-a.json").write_text(json.dumps({"ending_arm": "loop"}), encoding="utf-8")
        st = json.loads(self._req("/api/state")[1])
        self.assertEqual(st["ending_experiment"], {"on": True, "loop": 1, "closed": 0})

    def test_contest_actions_refuse_unknown_and_unfinished_contests(self):
        self.assertEqual(self._req("/api/contest/ct-none", body={"action": "reject"})[0], 404)
        cid = contest.start(self.ledger, card_id=None, topic="solar flare")  # still running
        self.assertEqual(self._req(f"/api/contest/{cid}", body={"action": "accept", "letter": "A"})[0], 409)

    def test_accepting_writes_the_script_and_starts_the_render(self):
        cid = self._awaiting_contest()
        code, raw, _ = self._req(f"/api/contest/{cid}", body={"action": "accept", "letter": "A"})
        self.assertEqual(code, 200, raw)
        time.sleep(0.3)
        self.assertEqual(self.rendered, [cid])
        self.assertTrue(Path(json.loads(raw)["script_path"]).is_file())

    def test_state_lists_contests_and_detail_shows_one(self):
        cid = self._awaiting_contest()
        state = json.loads(self._req("/api/state")[1])
        self.assertEqual(state["contests"][0]["contest_id"], cid)
        d = json.loads(self._req(f"/api/contest/{cid}")[1])
        self.assertEqual(d["status"], "awaiting_operator")
        self.assertEqual(d["scripts"]["A"]["doc"]["title"], "T")

    def test_detail_shows_how_each_hook_came_to_be(self):
        cid = self._awaiting_contest()
        folder = Path(self.tmp.name) / "contests" / cid
        cur = json.loads((folder / "script-current.json").read_text())
        cur.update(slot={"opening_kind": "question", "lens": "swap", "levers": ["awe"]}, attacks=["too slow"],
                   craft={"score": 80, "of": 100, "lines": [{"check": "length", "points": 4, "of": 4, "measured": "50s"}]})
        (folder / "script-current.json").write_text(json.dumps(cur))
        (folder / "script-draft.json").write_text(json.dumps({"doc": {"hook_text": "first try"}}))
        s = self._json(f"/api/contest/{cid}")[1]["scripts"]["A"]
        self.assertEqual((s["slot"]["opening_kind"], s["attacks"], s["draft_hook"]), ("question", ["too slow"], "first try"))
        self.assertEqual(s["craft"]["lines"][0]["check"], "length")
        self.assertTrue(s["drafted_at"] and s["checked_at"])

    def test_item_verdicts_are_recorded_newest_wins_and_clear_removes(self):
        cid = self._awaiting_contest()
        url = f"/api/contest/{cid}/item"
        self.assertEqual(self._req(url, body={"letter": "Z", "kind": "hook", "key": "hook", "verdict": "drop"})[0], 400)
        self.assertEqual(self._req(url, body={"letter": "A", "kind": "nope", "key": "k", "verdict": "drop"})[0], 400)
        self.assertEqual(self._req(url, body={"letter": "A", "kind": "hook", "key": "hook", "verdict": "drop"}, token=None)[0], 403)
        self._req(url, body={"letter": "A", "kind": "hook", "key": "hook", "verdict": "take"})
        code, j = self._json(url, body={"letter": "A", "kind": "hook", "key": "hook", "verdict": "drop", "note": "too vague"})
        self.assertEqual((code, j["items"]["A:hook:hook"]["verdict"]), (200, "drop"))
        self.assertEqual(self._json(f"/api/contest/{cid}")[1]["items"]["A:hook:hook"]["note"], "too vague")
        j = self._json(url, body={"letter": "A", "kind": "hook", "key": "hook", "verdict": "clear"})[1]
        self.assertNotIn("A:hook:hook", j["items"])

    def test_accepting_a_refused_script_runs_with_a_model_then_renders(self):
        """Live board 2026-12-19: "Продължи с този" said "'NoneType' object has no attribute 'complete_json'": the
        board called accept without a model, and a refused script needs one to be repaired."""
        cid = self._awaiting_contest()
        cur = Path(contest.load(self.ledger, cid)["folder"]) / "script-current.json"
        cur.write_text(json.dumps({**json.loads(cur.read_text()), "blocking": ["ASK_TOO_TALL:rows"]}))
        sent = []
        self.b.jobs["contest_act"] = lambda status, c, body: sent.append(body) or {"ok": True}
        code, j = self._json(f"/api/contest/{cid}", body={"action": "accept", "letter": "A"})
        self.assertEqual((code, j.get("started")), (200, True))
        time.sleep(0.3)
        self.assertEqual(sent[0]["action"], "accept")
        self.assertEqual(self.rendered, [cid])

    def test_a_failed_job_can_be_run_again_with_the_same_choice(self):
        """Operator, 2026-12-19: "if something fails i should be able to retrigger the process"."""
        cid = self._awaiting_contest()
        calls = []

        def flaky(status, c, body):
            calls.append((c, body))
            if len(calls) == 1:
                raise RuntimeError("model fell over")
            return {"ok": True}
        self.b.jobs["contest_act"] = flaky
        self.assertEqual(self._json("/api/job/retry", body={"slot": "hound"})[0], 409)   # nothing ran yet
        self._req(f"/api/contest/{cid}", body={"action": "send_back", "letter": "A", "note": "shorter"})
        time.sleep(0.3)
        self.assertTrue(self._json("/api/state")[1]["hound"]["error"])
        self.assertTrue(self._json("/api/state")[1]["hound"]["can_retry"])
        code, j = self._json("/api/job/retry", body={"slot": "hound"})
        self.assertEqual((code, j.get("started")), (200, True))
        time.sleep(0.3)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], calls[1])

    def test_accept_all_runs_with_a_model_then_renders(self):
        cid = self._awaiting_contest()
        sent = []
        self.b.jobs["contest_act"] = lambda status, c, body: sent.append(body) or {"ok": True}
        code, j = self._json(f"/api/contest/{cid}", body={"action": "accept_all"})
        self.assertEqual((code, j.get("started")), (200, True))
        time.sleep(0.3)
        self.assertEqual(sent[0]["action"], "accept_all")
        self.assertEqual(self.rendered, [cid])

    def test_send_back_carries_the_operators_marks_to_the_writers(self):
        cid = self._awaiting_contest()
        sent = []
        self.b.jobs["contest_act"] = lambda status, c, body: sent.append(body) or {"ok": True}
        self._req(f"/api/contest/{cid}/item", body={"letter": "A", "kind": "beat", "key": "3", "verdict": "drop", "note": "wrong number"})
        self._req(f"/api/contest/{cid}/item", body={"letter": "A", "kind": "title", "key": "title", "verdict": "take"})
        self._req(f"/api/contest/{cid}", body={"action": "send_back", "letter": "A", "note": "shorter"})
        time.sleep(0.3)
        note = sent[0]["note"]
        self.assertTrue(note.startswith("shorter"))
        self.assertIn("beat 3: wrong number", note)
        self.assertIn("title title", note)


if __name__ == "__main__":
    unittest.main()


class BoardToken(unittest.TestCase):
    """Operator, 2026-12-17: the board's link broke after a restart ("missing or wrong token") and had no bookmark."""

    def test_the_token_stays_the_same_across_restarts(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "board_token"
            first = board.stable_token(p)
            self.assertGreaterEqual(len(first), 20)
            self.assertEqual(board.stable_token(p), first)
            self.assertEqual(p.read_text(encoding="utf-8").strip(), first)

    def test_a_broken_token_file_gets_a_fresh_token(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "board_token"
            for bad in ("", "short", "has spaces and $ymbols in it!!"):
                p.write_text(bad, encoding="utf-8")
                tok = board.stable_token(p)
                self.assertRegex(tok, r"^[A-Za-z0-9_-]{20,}$")
                self.assertEqual(board.stable_token(p), tok)

    def test_the_page_says_plainly_when_its_link_has_no_or_a_wrong_token(self):
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="tokenwarn"', page)
        self.assertIn("r.status===403", page)


class CardCopy(unittest.TestCase):
    """Operator, 2026-12-17: "добави copy бутон на всяка карта"."""

    def test_every_card_has_a_copy_button_whatever_its_status(self):
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function copyCard(b)", page)
        # the status buttons (act1) vary; the copy button sits after them in the row every card has
        self.assertRegex(page, r'<div class="row">\$\{act1\}.*onclick="copyCard\(this\)">Копирай</button></div></div>`')


class BoardEnding(unittest.TestCase):
    """Loop-ending experiment: the page sets the arm and shows the seam."""

    def test_page_has_the_arm_select_and_the_seam_copy(self):
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        for text in ("край: автоматично", "превъртане", "цяло изречение", "шевът не е проверен", "опит с края:",
                     "готови", 'id="cend"', "ending:"):
            self.assertIn(text, page)


class KeepSectionsOpen(unittest.TestCase):
    """Operator, 2026-12-17 (screen recording): "бриф" closed again on every 2-second refresh."""

    def test_the_page_remembers_each_sections_open_state_across_redraws(self):
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function restoreOpen()", page)
        self.assertIn("addEventListener('toggle'", page)
        self.assertIn("new MutationObserver(restoreOpen)", page)


class HoverText(unittest.TestCase):
    """Operator, 2026-12-17: "make sure every single button/method function has a clear descriptor on hover"."""

    def test_every_button_control_and_clickable_has_a_title(self):
        import re
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        tags = re.findall(r"<(?:button|select|textarea|input)\b[^>]*>", page)
        tags += [t for t in re.findall(r"<(?:div|tr|span|td)\b[^<>]*>", page) if "onclick=" in t]
        missing = [t[:90] for t in tags if "title=" not in t]
        self.assertGreater(len(tags), 25)
        self.assertEqual(missing, [])


class PageScriptParses(unittest.TestCase):
    """2026-12-18: a second top-level `const ST` made the browser drop the whole script (no tab worked) while every
    Python test passed. The page's script is now parsed on every run."""

    def test_the_page_script_has_no_syntax_error(self):
        import re
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
        self.assertTrue(scripts)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "page.js"
            f.write_text("\n".join(scripts), encoding="utf-8")
            r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])


class ContestViewOrder(unittest.TestCase):
    """Operator, 2026-12-17: the scripts and their accept buttons sat under the event log and the brief."""

    def test_scores_and_scripts_come_before_the_pairs_log_and_brief(self):
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        body = page[page.index("function drawContest()"):page.index("function pick(")]
        self.assertLess(body.index("${tally}"), body.index("${scripts}"))
        self.assertLess(body.index("${scripts}"), body.index("<h2>Двойки</h2>"))


class RenderProcess(unittest.TestCase):
    """Operator, 2026-12-18: "I want to see the renders, the process". A board render ran inside the board, its
    progress lines were lost and nothing could stop it."""

    def test_progress_reads_the_newest_stage_and_its_frame_counter(self):
        from studio import proc
        log = "[1/5] voice (120 words)\n[2/5] pictures for 9 beats\nframe 30/600\nframe 300/600\n"
        self.assertEqual(proc.progress(log), {"stage": 2, "of": 5, "label": "pictures for 9 beats", "frame": 300, "frames": 600})
        self.assertEqual(proc.progress("[3/5] assemble\n"), {"stage": 3, "of": 5, "label": "assemble"})  # frames of stage 2 are not carried
        self.assertEqual(proc.progress("starting"), {})

    def test_kill_tree_stops_a_process_and_its_child(self):
        import subprocess
        import sys
        from studio import proc
        tmp = Path(tempfile.mkdtemp())
        child = tmp / "child.pid"
        code = (f"import subprocess,sys,time;p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);"
                f"open(r'{child}','w').write(str(p.pid));time.sleep(60)")
        p = proc.spawn([sys.executable, "-c", code], cwd=tmp, log_base=tmp / "job")
        for _ in range(100):
            if child.is_file() and child.read_text():
                break
            time.sleep(0.1)
        cpid = int(child.read_text())
        self.assertTrue(proc.kill_tree(p.pid))
        p.wait(10)
        alive = subprocess.run(["tasklist", "/FI", f"PID eq {cpid}", "/NH"], capture_output=True, text=True).stdout \
            if sys.platform == "win32" else ("" if subprocess.run(["kill", "-0", str(cpid)]).returncode else str(cpid))
        self.assertNotIn(str(cpid), alive)


class BoardFlow(unittest.TestCase):
    """Operator, 2026-12-18: order and flow of operations, user control, a topic's age and support at a glance."""

    def setUp(self):
        import subprocess
        import sys
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.ledger = Ledger(base / "l.sqlite")
        hound_store.ensure(self.ledger)
        contest.ensure(self.ledger)
        r = base / "renders" / "mode_b-x-20261216T000000Z"
        r.mkdir(parents=True)
        (r / "thumbnail.jpg").write_bytes(b"\xff\xd8thumb")
        (r / "hook_xray.html").write_text("<script>alert(1)</script>", encoding="utf-8")
        self.procs = []

        def slow_render(status, cid):  # a stand-in for `studio render`: a real child process the board can stop
            p = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(60)"])
            self.procs.append(p)
            status.update(pid=p.pid)
            p.wait()
            return {"ok": not status.get("stopped")}

        self.b = board.Board(self.ledger, renders_dir=base / "renders", token=TOKEN, ch_name="mode_b",
                             jobs={"render": slow_render}, scripts_dir=base / "scripts")
        self.srv = board.make_server(0, self.b)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    _req = BoardTests._req
    _json = BoardTests._json

    def test_stop_refuses_when_nothing_runs_and_stops_a_running_render(self):
        code, j = self._json("/api/job/stop", body={"slot": "upload"})
        self.assertEqual(code, 409)
        self.assertEqual(self._json("/api/job/stop", body={"slot": "nope"})[0], 400)
        self.assertTrue(self.b.start("render", "ct-1")["started"])
        for _ in range(50):
            if self.b.upload_status.get("pid"):
                break
            time.sleep(0.1)
        code, j = self._json("/api/job/stop", body={"slot": "upload"})
        self.assertEqual(code, 200)
        self.procs[0].wait(10)
        for _ in range(50):
            if not self.b.upload_status.get("running"):
                break
            time.sleep(0.1)
        self.assertEqual(self.b.upload_status["result"], {"ok": False})
        self.assertIn("stop", [d["action"] for d in hound_store.decisions(self.ledger) if d["target_kind"] == "job"])

    def test_one_row_per_topic_and_an_uploaded_topic_does_not_wait(self):
        """Operator, 2026-12-18: the same Short listed 4 times on every tab. A topic is one row; a topic already
        uploaded waits for nothing; the version kept is the newest that passed its checks."""
        base = Path(self.tmp.name) / "renders"

        def rnd(topic, stamp, status=None, mtime=0):
            rid = f"mode_b-{topic}-{stamp}"
            (base / rid).mkdir(parents=True)
            if status:
                with self.ledger.connect() as con:
                    con.execute("INSERT INTO renders VALUES (?,?,?,?,?,?,?,?,?,?)",
                                (rid, "mode_b", topic, "s", "v", "h", "{}", "{}", status, stamp))
            import os
            os.utime(base / rid, (mtime, mtime))
            return rid

        old_ok = rnd("galaxy", "20261218T001739Z", "QC_PASSED", 100)
        up = rnd("galaxy", "20261218T003849Z", "QC_PASSED", 200)
        rnd("galaxy", "20261218T003230Z", "QC_PASSED", 150)
        good = rnd("planets", "20261218T211414Z", "QC_PASSED", 300)
        rnd("planets", "20261218T234804Z", None, 400)          # killed half-way: newer, never finished
        a = rnd("planck-a", "20261217T100000Z", "QC_FAILED", 50)  # another folder, the same title on screen
        b = rnd("planck-b", "20261217T110000Z", "QC_PASSED", 60)
        for rid in (a, b):
            (base / rid / "script.json").write_text(json.dumps({"title": "Planck Wall"}), encoding="utf-8")
        with self.ledger.connect() as con:
            con.execute("INSERT INTO uploads(upload_id, render_id, channel, status, claim_owner, claimed_at) "
                        "VALUES ('u1', ?, 'mode_b', 'PRIVATE_HOLD', 'me', 'now')", (up,))
        st = self._json("/api/state")[1]
        ids = [r["id"] for r in st["renders"] if r["id"] != "mode_b-x-20261216T000000Z"]
        self.assertEqual(sorted(ids), sorted([up, good, b]))
        self.assertNotIn(old_ok, [i["id"] for i in st["inbox"]])
        self.assertEqual(sorted(i["id"] for i in st["inbox"] if i["kind"] == "render"), sorted([good, b]))

    def test_one_contest_per_topic_and_the_one_waiting_for_you_is_kept(self):
        with self.ledger.connect() as con:
            for cid, ts, status in (("ct-1", "2026-12-17T02:51", "rejected"), ("ct-2", "2026-12-17T03:03", "awaiting_operator"),
                                    ("ct-3", "2026-12-17T04:00", "failed")):
                con.execute("INSERT INTO contests(contest_id, ts, card_id, topic, status, payload_json) VALUES (?,?,?,?,?,?)",
                            (cid, ts, "", "black hole", status, "{}"))
        st = self._json("/api/state")[1]
        self.assertEqual([c["contest_id"] for c in st["contests"]], ["ct-2"])

    def test_a_card_shows_its_age_and_its_path_and_a_chosen_card_waits_in_the_inbox(self):
        from datetime import datetime, timedelta, timezone
        old = (datetime.now(timezone.utc) - timedelta(days=400)).strftime("%a, %d %b %Y %H:%M:%S +0000")
        fresh = hound_store.add_card(self.ledger, {"topic": "a", "angle": "A", "score": 7, "published": datetime.now(timezone.utc).isoformat()})
        stale = hound_store.add_card(self.ledger, {"topic": "b", "angle": "B", "score": 6, "published": old})
        none = hound_store.add_card(self.ledger, {"topic": "c", "angle": "C", "score": 5, "kind": "combo"})
        hound_store.set_status(self.ledger, fresh, "chosen")
        st = self._json("/api/state")[1]
        by = {c["card_id"]: c for g in st["cards"].values() for c in g}
        self.assertEqual(by[fresh]["freshness"], "fresh")
        self.assertEqual(by[stale]["freshness"], "old")
        self.assertAlmostEqual(by[stale]["age_days"], 400, delta=1)
        self.assertEqual(by[none]["freshness"], "unknown")
        self.assertEqual(by[fresh]["journey"], {"contest": None, "render": None, "upload": None})
        self.assertEqual([(i["step"], i["id"]) for i in st["inbox"]], [("topics", fresh)])

    def test_quota_counts_todays_units_for_this_channel_only(self):
        from studio.ledger import utc_now
        with self.ledger.connect() as con:
            con.execute("INSERT INTO api_calls(channel, endpoint, units, called_at) VALUES ('mode_b','videos.insert',1600,?)", (utc_now(),))
            con.execute("INSERT INTO api_calls(channel, endpoint, units, called_at) VALUES ('original','videos.insert',1600,?)", (utc_now(),))
            con.execute("INSERT INTO api_calls(channel, endpoint, units, called_at) VALUES ('mode_b','videos.insert',1600,'2020-01-01T00:00:00+00:00')")
        q = self._json("/api/state")[1]["quota"]
        self.assertEqual((q["used"], q["left"]), (1600, board.QUOTA_PER_DAY - 1600))

    def test_the_event_log_leaves_out_later_notes(self):
        hound_store.event(self.ledger, "hound", "later", "x", titles=["t"])
        hound_store.event(self.ledger, "hound", "card", "y", title="kept")
        self.assertEqual([e["kind"] for e in self._json("/api/state")[1]["events"]], ["card"])
        self.assertEqual(len(hound_store.recent_events(self.ledger, 10)), 2)

    def test_the_thumbnail_is_served_and_the_hook_report_cannot_run_script(self):
        code, raw, _ = self._req("/media/mode_b-x-20261216T000000Z/thumbnail.jpg")
        self.assertEqual((code, raw[:2]), (200, b"\xff\xd8"))
        code, _, h = self._req("/media/mode_b-x-20261216T000000Z/hook_xray.html")
        self.assertEqual(code, 200)
        self.assertIn("sandbox", h.get("Content-Security-Policy", ""))
        d = self.b.render_detail("mode_b-x-20261216T000000Z")
        self.assertTrue(d["has_thumbnail"] and d["has_xray"])


class HoundDates(unittest.TestCase):
    def test_parse_published_reads_rfc822_and_iso_and_gives_none_otherwise(self):
        from studio import hound
        self.assertEqual(hound.parse_published("Tue, 15 Dec 1998 00:00:00 -0800").year, 1998)
        self.assertEqual(hound.parse_published("2026-12-18T10:00:00Z").day, 18)
        self.assertIsNone(hound.parse_published(""))
        self.assertIsNone(hound.parse_published("soon"))


class CraftRecord(unittest.TestCase):
    """2026-12-18: the contest kept `score["total"]`, a key craft.combine never had, so every script's craft was None."""

    def test_the_contest_keeps_the_methods_line_by_line(self):
        from studio import craft
        half = {"score": 30, "lines": [{"check": "length", "points": 4, "of": 4, "measured": "50s"}], "cliches": [], "hook_audit": {"beat1_sec": 2.1}}
        rec = contest._craft_record(craft.combine(half, None))
        self.assertEqual((rec["score"], rec["of"], rec["lines"][0]["check"], rec["hook_audit"]["beat1_sec"]), (60, 100, "length", 2.1))
        self.assertIsNone(contest._craft_record(None))
