"""The board's upload form: the preview shows exactly what an upload would send and what would stop it (nothing sent,
nothing written); the operator's own title / description / question go through the same gates; a typed number the
proof never said is refused (fake YouTube API, no network)."""

from __future__ import annotations

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import board, publish  # noqa: E402
import test_studio_publish as tp  # noqa: E402
from test_studio_publish import CH, FakeAPI  # noqa: E402

NOLOG = dict(log=lambda *_: None)


class Fixture(unittest.TestCase):
    """The publish tests' render r1, ledger, pin and fake API, without their test methods."""
    setUp = tp.PublishTests.setUp
    tearDown = tp.PublishTests.tearDown


class UploadForm(Fixture):
    def _rows(self):
        with self.ledger.connect() as con:
            return con.execute("SELECT COUNT(*) FROM uploads").fetchone()[0]

    def test_preview_shows_the_snippet_and_sends_and_writes_nothing(self):
        p = publish.preview("mode_b", CH, self.ledger, "r1")
        self.assertTrue(p["ok"], p["problems"])
        self.assertEqual(p["snippet"]["title"], p["surfaces"]["title"])
        self.assertEqual((FakeAPI.inserts, self._rows()), (0, 0))
        self.assertEqual(p["channel"]["id"], "UC_GOOD")

    def test_preview_names_what_would_stop_the_upload(self):
        publish.publish_render("mode_b", CH, self.ledger, "r1", **NOLOG)
        p = publish.preview("mode_b", CH, self.ledger, "r1")
        self.assertFalse(p["ok"])
        self.assertTrue(any("already has an upload row" in x for x in p["problems"]))
        self.assertTrue(any("daily cap" in x for x in p["problems"]))

    def test_the_operators_title_is_what_uploads_and_is_kept_with_its_sha(self):
        sent = {}
        orig = FakeAPI.insert_private

        def spy(api, path, snippet, **kw):
            sent.update(snippet)
            return orig(api, path, snippet, **kw)

        FakeAPI.insert_private = spy
        try:
            out = publish.publish_render("mode_b", CH, self.ledger, "r1", surfaces={"title": "The Sun Can Flip 🌞"}, **NOLOG)
        finally:
            FakeAPI.insert_private = orig
        self.assertEqual(sent["title"], "The Sun Can Flip 🌞")
        work = Path(self.ledger.get_render("r1")["video_path"]).parent
        kept = json.loads((work / "surfaces_operator.json").read_text(encoding="utf-8"))
        self.assertEqual((kept["sha256"], kept["surfaces"]), (out["operator_surfaces_sha256"], {"title": "The Sun Can Flip 🌞"}))

    def test_a_typed_number_the_proof_never_said_is_refused_before_any_row(self):
        with self.assertRaises(publish.Refused) as cm:
            publish.publish_render("mode_b", CH, self.ledger, "r1", surfaces={"title": "The Sun Has 47 Secrets ☀️"}, **NOLOG)
        self.assertIn("OPERATOR_NUMBER_UNPROVEN", str(cm.exception))
        self.assertEqual((FakeAPI.inserts, self._rows()), (0, 0))
        p = publish.preview("mode_b", CH, self.ledger, "r1", surfaces={"title": "The Sun Has 47 Secrets ☀️"})
        self.assertIn("OPERATOR_NUMBER_UNPROVEN", p["problems"][0])

    def test_only_title_description_and_question_can_be_edited(self):
        with self.assertRaises(publish.Refused):
            publish.publish_render("mode_b", CH, self.ledger, "r1", surfaces={"tags": "x"}, **NOLOG)


class BoardRoutes(Fixture):
    def _board(self, ch=CH):
        self.calls = []
        jobs = {"upload": lambda status, *a: self.calls.append(("upload", a)),
                "thumb": lambda status, *a: self.calls.append(("thumb", a))}
        renders = Path(self.ledger.get_render("r1")["video_path"]).parent.parent
        return board.Board(self.ledger, renders_dir=renders, token="t", ch_name="mode_b", jobs=jobs, ch=ch)

    def _wait(self, b):
        for _ in range(200):
            if not b._busy.get("upload"):
                return
            time.sleep(0.01)

    def test_approve_passes_the_operators_fields_and_hold_to_the_upload(self):
        b = self._board()
        code, _ = b.render_action("r1", {"action": "approve_upload", "title": "New title here 🌞", "hold": True, "x": 1})
        self._wait(b)
        self.assertEqual(code, 200)
        self.assertEqual(self.calls, [("upload", ("r1", {"title": "New title here 🌞"}, True, False))])
        self.assertIn("New title here", b.render_detail("r1")["decisions"][0]["note"])

    def test_skipping_the_rhythm_works_only_for_a_video_kept_private(self):
        b = self._board()
        b.render_action("r1", {"action": "approve_upload", "force": True})  # scheduled: force is dropped
        self._wait(b)
        b.render_action("r1", {"action": "approve_upload", "force": True, "hold": True})
        self._wait(b)
        self.assertEqual([c[1][2:] for c in self.calls], [(False, False), (True, True)])
        publish.publish_render("mode_b", CH, self.ledger, "r1", **NOLOG)  # the cap and the row now stop a second one
        p = self._board().upload_preview("r1", {"hold": True, "force": True})[1]
        self.assertFalse(any("daily cap" in x for x in p["problems"]))
        self.assertTrue(any("already has an upload row" in x for x in p["problems"]))

    def test_preview_route(self):
        self.assertEqual(self._board(ch=None).upload_preview("r1", {})[0], 503)
        self.assertEqual(self._board().upload_preview("nope", {})[0], 404)
        code, p = self._board().upload_preview("r1", {"title": "Edited title 🌞"})
        self.assertEqual((code, p["snippet"]["title"]), (200, "Edited title 🌞"))

    def test_thumbnail_runs_in_the_upload_slot_and_checks_its_second(self):
        b = self._board()
        self.assertEqual(b.thumbnail_action("r1", {"at": "x"})[0], 400)
        b.thumbnail_action("r1", {"text": "HOW SMALL", "at": "12.5"})
        self._wait(b)
        self.assertEqual(self.calls, [("thumb", ("r1", "HOW SMALL", 12.5))])
        self.assertIn("thumb", board.UPLOAD_SLOT_JOBS)


if __name__ == "__main__":
    unittest.main()
