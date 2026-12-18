"""Operator, 2026-12-19: "approve all" sends the three to work; a failed render can be run again without redoing
the ones that already rendered."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from studio import cli, contest, hound_store, proc
from studio.ledger import Ledger


class RenderAccepted(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.ledger = Ledger(base / "l.sqlite")
        hound_store.ensure(self.ledger)
        self.cid = contest.start(self.ledger, card_id=None, topic="t")
        contest._save(self.ledger, self.cid, status="accepted", script_path="a.json",
                      payload={"scripts_accepted": ["a.json", "b.json"]})
        self.data, self.ran, self.fail = base, [], {"b.json"}

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self):
        def spawn(cmd, cwd, log_base):
            script = cmd[cmd.index("--script") + 1]
            self.ran.append(script)
            log_base.parent.mkdir(parents=True, exist_ok=True)
            ok = script not in self.fail
            log_base.with_suffix(".out").write_text(json.dumps({"ok": ok, "render_id": f"r-{script}" if ok else None,
                                                                "problems": [] if ok else ["boom"]}))
            log_base.with_suffix(".err").write_text("")
            return SimpleNamespace(pid=1)
        with mock.patch.object(cli, "DATA", self.data), mock.patch.object(proc, "spawn", spawn), \
                mock.patch.object(proc, "follow", lambda p, err, status: 0):
            return cli._render_contest_proc(self.ledger, "mode_b", self.cid, {})

    def test_each_accepted_script_renders_and_a_retry_does_only_what_is_left(self):
        out = self._run()
        self.assertFalse(out["ok"])
        self.assertEqual(self.ran, ["a.json", "b.json"])
        c = contest.load(self.ledger, self.cid)
        self.assertEqual((c["status"], c["render_id"]), ("rendered", "r-a.json"))
        self.assertEqual(c["rendered_scripts"], {"a.json": "r-a.json"})
        self.fail.clear()
        self.assertTrue(self._run()["ok"])
        self.assertEqual(self.ran, ["a.json", "b.json", "b.json"])
        self.assertEqual(contest.load(self.ledger, self.cid)["rendered_scripts"], {"a.json": "r-a.json", "b.json": "r-b.json"})


if __name__ == "__main__":
    unittest.main()
