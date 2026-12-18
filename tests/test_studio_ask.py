"""Operator 2026-12-18 ("Да, направи го"): every Short may end on a question that turns a watcher into a voter.

Script.ask: one short question with two real next topics. The evidence gate checks it like any on-screen text; the
render shows it as the top banner for the last ASK_SEC seconds; publish makes it the description's first line and
posts it as the channel's first comment (a refused comment never fails the upload).
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import test_studio_publish as P  # noqa: E402
from test_studio_evidence_v3 import SUN, run  # noqa: E402

from studio import assemble, publish  # noqa: E402

ASK = "Next: the corona or the core? You pick 👇"


def with_ask(ask: str) -> dict:
    d = copy.deepcopy(SUN)
    d["ask"] = ask
    return d


class AskGate(unittest.TestCase):
    def test_an_ask_is_checked_and_carried_like_the_hook(self):
        ex, probs = run(with_ask(ASK))
        self.assertEqual(probs, [])
        self.assertEqual(ex.surfaces["ask"], ASK)

    def test_an_unknown_word_in_the_ask_is_refused(self):
        _, probs = run(with_ask("Next: the corona or the zorblaxian core?"))
        self.assertTrue(any("ask" in p for p in probs), probs)

    def test_a_script_without_an_ask_has_no_ask_surface(self):
        ex, probs = run(copy.deepcopy(SUN))
        self.assertEqual(probs, [])
        self.assertNotIn("ask", ex.surfaces)


class AskOnScreen(unittest.TestCase):
    def test_the_ask_is_up_for_the_last_seconds(self):
        words = [{"word": "w", "start": 0.5 * k, "end": 0.5 * k + 0.4} for k in range(40)]   # last word ends 19.9 s
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "c.ass"
            assemble.build_ass(words, "HOOK", 2.0, path, ask=ASK)
            ev = [ln for ln in path.read_text(encoding="utf-8").splitlines() if "corona" in ln]
        self.assertEqual(len(ev), 1)
        start, end = ev[0].split(",")[1:3]
        self.assertEqual(end, assemble._ts(19.9))
        self.assertEqual(start, assemble._ts(19.9 - assemble.ASK_SEC))


class AskOnUpload(unittest.TestCase):
    def setUp(self):
        self.t = P.PublishTests("test_happy_path_uploads_private_once")
        self.t.setUp()
        self.addCleanup(self.t.tearDown)
        work = Path(self.t.tmp.name) / "r1"
        exp_bytes = json.dumps(P.expanded_doc(ask=ASK), sort_keys=True, separators=(",", ":")).encode("utf-8")
        (work / "expanded.json").write_bytes(exp_bytes)
        receipt = json.loads(self.t.ledger.get_render("r1")["receipt_json"])
        receipt["evidence"]["expanded_sha256"] = hashlib.sha256(exp_bytes).hexdigest()
        with self.t.ledger.connect(immediate=True) as con:
            con.execute("UPDATE renders SET receipt_json=? WHERE render_id='r1'", (json.dumps(receipt),))
        P.FakeAPI.comments, P.FakeAPI.comment_fail = [], None

    def test_the_ask_leads_the_description(self):
        sn = publish.build_snippet(P.expanded_doc(ask=ASK), {"beats": []}, P.CH)
        self.assertTrue(sn["description"].startswith(ASK + "\n\n"))
        self.assertNotIn(ASK, publish.build_snippet(P.expanded_doc(), {"beats": []}, P.CH)["description"])

    def test_the_ask_is_posted_as_the_first_comment(self):
        res = publish.publish_render("mode_b", P.CH, self.t.ledger, "r1", log=lambda *_: None)
        self.assertEqual(P.FakeAPI.comments, [("VID1", ASK)])
        self.assertEqual(res["ask_comment"], "posted")

    def test_a_refused_comment_does_not_fail_the_upload(self):
        P.FakeAPI.comment_fail = "403 comments disabled on a private video"
        res = publish.publish_render("mode_b", P.CH, self.t.ledger, "r1", log=lambda *_: None)
        self.assertEqual(res["video_id"], "VID1")
        self.assertIn("403", res["ask_comment_error"])


if __name__ == "__main__":
    unittest.main()
