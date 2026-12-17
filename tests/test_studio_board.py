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
        self.contests, self.rendered = [], []

        def slow_hound(status):
            status.update(running=True, now="reading: test")
            self.gate.wait(5)
            return {"carded": 0}

        self.b = board.Board(self.ledger, renders_dir=self.renders, token=TOKEN, ch_name="mode_b",
                             jobs={"hound": slow_hound, "dig": lambda status, cid: {}, "idea": lambda status, text: "hc-x",
                                   "upload": lambda status, rid: self.published.append(rid) or {"ok": True},
                                   "contest": lambda status, card_id, idea, cid: self.contests.append((card_id, idea, cid)) or cid,
                                   "contest_act": lambda status, cid, body: {"ok": True},
                                   "render": lambda status, cid: self.rendered.append(cid) or {"ok": True}},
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
        self.assertIn("const btn=`<button class=\"btn\" title=", page)
        self.assertIn("onclick=\"copyCard(this)\">Копирай</button>`+(", page)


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


class ContestViewOrder(unittest.TestCase):
    """Operator, 2026-12-17: the scripts and their accept buttons sat under the event log and the brief."""

    def test_scores_and_scripts_come_before_the_pairs_log_and_brief(self):
        page = (Path(board.__file__).parent / "board" / "index.html").read_text(encoding="utf-8")
        body = page[page.index("function drawContest()"):page.index("function pick(")]
        self.assertLess(body.index("${tally}${scripts}"), body.index("<h2>Двойки</h2>"))
