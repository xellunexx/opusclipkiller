import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from studio import board, hound_store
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

        def slow_hound(status):
            status.update(running=True, now="reading: test")
            self.gate.wait(5)
            return {"carded": 0}

        self.b = board.Board(self.ledger, renders_dir=self.renders, token=TOKEN, ch_name="mode_b",
                             jobs={"hound": slow_hound, "dig": lambda status, cid: {}, "idea": lambda status, text: "hc-x",
                                   "upload": lambda status, rid: self.published.append(rid) or {"ok": True}})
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


if __name__ == "__main__":
    unittest.main()
