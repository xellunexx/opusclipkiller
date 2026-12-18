"""Ask Studio: the operator's notes per video; a fix changes only the live title and description (tags, category and
languages go back as YouTube has them), behind verify(), with no typed number; writer notes reach every new brief."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import ask_studio, board, hound_store  # noqa: E402
from studio.ledger import Ledger  # noqa: E402
from studio.youtube import ChannelAPI  # noqa: E402

TOKEN = "k" * 32
SNIP = {"channelId": "UC_GOOD", "title": "The Sun Is 1.4 Million km Wide", "description": "Old words. 109 Earths.",
        "tags": ["sun", "space"], "categoryId": "28", "defaultLanguage": "en", "publishedAt": "2026-12-16T00:00:00Z",
        "thumbnails": {}}


class FakeAPI:
    def __init__(self, owner="UC_GOOD"):
        self.owner, self.updates = owner, []

    def verify(self):
        return "UC_GOOD"

    def videos_status(self, ids):
        return {i: {"id": i, "snippet": {**SNIP, "channelId": self.owner}} for i in ids}

    def update_snippet(self, video_id, current, *, title, description):
        self.updates.append((video_id, title, description))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.ledger = Ledger(base / "l.sqlite")
        hound_store.ensure(self.ledger)
        rdir = base / "renders" / "mode_b-sun-20261216T000000Z"
        rdir.mkdir(parents=True)
        (rdir / "script.json").write_text(json.dumps({"lines": ["It would take 1.3 million Earths to fill it."]}),
                                          encoding="utf-8")
        with self.ledger.connect() as con:
            con.execute("INSERT INTO channel_archive(channel, video_id, title, description, synced_at) VALUES "
                        "('mode_b','vid1',?,?,'x')", (SNIP["title"], SNIP["description"]))
            con.execute("INSERT INTO renders VALUES ('r1','mode_b','sun','s',?,'v','{}','{}','QC_PASSED','x')",
                        (str(rdir / "film.mp4"),))
            con.execute("INSERT INTO uploads(upload_id, render_id, channel, status, video_id, claim_owner, claimed_at) "
                        "VALUES ('u1','r1','mode_b','UPLOADED','vid1','t','x')")
        self.nid = ask_studio.add(self.ledger, "mode_b", "vid1", "The title buries the number; lead with the surprise.")

    def tearDown(self):
        self.tmp.cleanup()


class Notes(Base):
    def test_a_note_needs_text_and_a_video_of_this_channel(self):
        with self.assertRaises(ask_studio.Refused):
            ask_studio.add(self.ledger, "mode_b", "vid1", "   ")
        with self.assertRaises(ask_studio.Refused):
            ask_studio.add(self.ledger, "mode_b", "someone_elses", "x")

    def test_writer_notes_are_the_ones_sent_and_not_closed(self):
        self.assertEqual(ask_studio.writer_notes(self.ledger, "mode_b"), [])
        ask_studio.decide(self.ledger, "mode_b", self.nid, "writers")
        notes = ask_studio.writer_notes(self.ledger, "mode_b")
        self.assertEqual(len(notes), 1)
        self.assertIn("lead with the surprise", notes[0])
        self.assertIn(SNIP["title"], notes[0])
        from studio import contest
        self.assertIn("lead with the surprise", contest.build_brief.__globals__["ask_studio"].writer_notes(self.ledger, "mode_b")[0])
        ask_studio.decide(self.ledger, "mode_b", self.nid, "close")
        self.assertEqual(ask_studio.writer_notes(self.ledger, "mode_b"), [])


class Check(Base):
    def _p(self, title, desc=SNIP["description"]):
        return ask_studio.check_fix(self.ledger, "mode_b", "vid1", title, desc)

    def test_numbers_from_the_video_or_its_script_pass_a_typed_one_does_not(self):
        self.assertEqual(self._p("1.3 Million Earths Fit Inside the Sun"), [])  # the checked script says it
        self.assertEqual(self._p("109 Earths Across the Sun"), [])  # the live description says it
        self.assertTrue(any(p.startswith("NUMBER_UNPROVEN") for p in self._p("47 Earths Across the Sun")))

    def test_form_problems(self):
        self.assertTrue(any(p.startswith("NOTHING_CHANGED") for p in self._p(SNIP["title"])))
        self.assertTrue(any(p.startswith("ANGLE_BRACKETS") for p in self._p("The Sun <wow>")))
        self.assertTrue(any(p.startswith("TITLE_LENGTH") for p in self._p("x" * 101)))
        self.assertTrue(any(p.startswith("PLACEHOLDER") for p in self._p("The Sun {d:x}")))


class Fix(Base):
    def test_fix_changes_the_video_records_before_and_after_and_only_once(self):
        api = FakeAPI()
        r = ask_studio.apply_fix(api, self.ledger, "mode_b", self.nid, "1.3 Million Earths Fit Inside the Sun", "New words.")
        self.assertEqual(api.updates, [("vid1", "1.3 Million Earths Fit Inside the Sun", "New words.")])
        self.assertEqual(r["before"]["title"], SNIP["title"])
        self.assertEqual(ask_studio.get(self.ledger, "mode_b", self.nid)["status"], "fixed")
        self.assertEqual(ask_studio.live_text(self.ledger, "mode_b", "vid1")["title"], "1.3 Million Earths Fit Inside the Sun")
        with self.assertRaises(ask_studio.Refused):
            ask_studio.apply_fix(api, self.ledger, "mode_b", self.nid, "Again", "x")
        with self.assertRaises(ask_studio.Refused):
            ask_studio.decide(self.ledger, "mode_b", self.nid, "reopen")

    def test_a_video_of_another_channel_a_halt_or_a_typed_number_sends_nothing(self):
        api = FakeAPI(owner="UC_OTHER")
        with self.assertRaises(ask_studio.Refused):
            ask_studio.apply_fix(api, self.ledger, "mode_b", self.nid, "New title", "x")
        api = FakeAPI()
        with self.assertRaises(ask_studio.Refused):
            ask_studio.apply_fix(api, self.ledger, "mode_b", self.nid, "47 Earths", "x")
        self.ledger.halt("mode_b", "TEST", {})
        with self.assertRaises(ask_studio.Refused):
            ask_studio.apply_fix(api, self.ledger, "mode_b", self.nid, "New title", "x")
        self.assertEqual(api.updates, [])

    def test_the_update_sends_back_every_writable_field_youtube_has(self):
        sent = {}

        class Req:
            def execute(self):
                return {}

        class Videos:
            def update(self, part, body):
                sent.update(part=part, body=body)
                return Req()

        class Svc:
            def videos(self):
                return Videos()

        api = object.__new__(ChannelAPI)
        api.name, api.ledger, api.svc, api.verified_id = "mode_b", self.ledger, Svc(), "UC_GOOD"
        api.update_snippet("vid1", SNIP, title="New", description="New words.")
        snip = sent["body"]["snippet"]
        self.assertEqual(sent["part"], "snippet")
        self.assertEqual((snip["title"], snip["description"]), ("New", "New words."))
        self.assertEqual((snip["tags"], snip["categoryId"], snip["defaultLanguage"]), (["sun", "space"], "28", "en"))
        self.assertNotIn("publishedAt", snip)
        api.verified_id = None
        from studio.youtube import WrongChannel
        with self.assertRaises(WrongChannel):
            api.update_snippet("vid1", SNIP, title="New", description="x")


class Routes(Base):
    def setUp(self):
        super().setUp()
        self.fixes = []
        self.b = board.Board(self.ledger, renders_dir=Path(self.tmp.name) / "renders", token=TOKEN, ch_name="mode_b",
                             jobs={"metadata": lambda status, nid, t, d: self.fixes.append((nid, t, d)) or {"ok": True}},
                             ch=object())
        self.srv = board.make_server(0, self.b)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def _req(self, path, body=None, token=TOKEN):
        h = {"Content-Type": "application/json", **({"X-Board-Token": token} if token else {})} if body is not None else {}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=h, method="POST" if body is not None else "GET",
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_notes_decisions_check_and_fix_through_the_board(self):
        self.assertEqual(self._req("/api/askstudio/note", {"video_id": "vid1", "text": "x"}, token=None)[0], 403)
        code, r = self._req("/api/askstudio/note", {"video_id": "vid1", "text": "Shorter title."})
        self.assertEqual(code, 200)
        code, st = self._req("/api/askstudio")
        self.assertEqual((code, len(st["notes"])), (200, 2))
        self.assertEqual(self._req(f"/api/askstudio/note/{r['id']}", {"action": "writers"})[1]["status"], "writers")
        self.assertEqual(self._req(f"/api/askstudio/note/{r['id']}", {"action": "explode"})[0], 400)
        code, c = self._req(f"/api/askstudio/note/{self.nid}/check", {"title": "47 Earths", "description": "x"})
        self.assertTrue(any(p.startswith("NUMBER_UNPROVEN") for p in c["problems"]))
        code, f = self._req(f"/api/askstudio/note/{self.nid}/fix", {"title": "New title", "description": "x"})
        self.assertEqual((code, f.get("started")), (200, True))
        for _ in range(50):
            if self.fixes and not self.b.upload_status.get("running"):
                break
            time.sleep(0.05)
        self.assertEqual(self.fixes, [(self.nid, "New title", "x")])
        self.assertEqual(self.b.upload_status.get("job"), "metadata")


if __name__ == "__main__":
    unittest.main()
