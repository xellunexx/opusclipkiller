"""Operator, 2026-12-18: the council ran out of credit mid-contest ("run me claude agents then. haiku/opus/sonnet 5.5")."""
import unittest
from unittest import mock

from studio import hound
from studio.writer import WriterError


class Rec:
    def __init__(self, model, calls):
        self.model, self.calls = model, calls

    def complete_json(self, prompt, *, system="", timeout_sec=0):
        self.calls.append(self.model)
        return {"model": self.model}


class ClaudeStages(unittest.TestCase):
    def test_each_stage_gets_its_model(self):
        calls = []
        r = hound.ClaudeStageRunner(make=lambda m: Rec(m, calls))
        for stage in ("CONTEST_BALLOT", "CONTEST_ATTACK", "CONTEST_REPAIR", "CONTEST_LEAD", "CONTEST_DRAFT", "FACT_CHECK"):
            r.complete_json(f"STAGE:{stage}\nPAIR:x\nhello")
        r.complete_json("no stage line")
        self.assertEqual(calls, ["claude-haiku-5-5", "claude-opus-5-5", "claude-opus-5-5", "claude-opus-5-5",
                                 "claude-sonnet-5-5", "claude-sonnet-5-5", "claude-sonnet-5-5"])

    def test_out_of_council_credit_the_calls_go_to_claude_and_stay_there(self):
        calls = []
        orch = mock.Mock(plan={"miner": ("gemini-x", "high"), "exhausted": False})
        orch.call_with_failover.side_effect = WriterError("COUNCIL_QUOTA_ERROR:gemini-x:credits too low")
        real = hound.ClaudeStageRunner
        with mock.patch("studio.council.CouncilOrchestrator", return_value=orch), \
                mock.patch.object(hound, "ClaudeStageRunner", lambda: real(make=lambda m: Rec(m, calls))):
            r = hound.default_runner()
            self.assertEqual(r.complete_json("STAGE:CONTEST_BALLOT\nx"), {"model": "claude-haiku-5-5"})
            r.complete_json("STAGE:CONTEST_DRAFT\nx")
        self.assertEqual(orch.call_with_failover.call_count, 1)   # the second call did not try the council again
        self.assertEqual(calls, ["claude-haiku-5-5", "claude-sonnet-5-5"])

    def test_any_other_council_error_is_not_hidden(self):
        orch = mock.Mock(plan={"miner": ("gemini-x", "high"), "exhausted": False})
        orch.call_with_failover.side_effect = WriterError("COUNCIL_CLI_FAILED:gemini-x:exit=1")
        with mock.patch("studio.council.CouncilOrchestrator", return_value=orch):
            with self.assertRaises(WriterError):
                hound.default_runner().complete_json("STAGE:CONTEST_DRAFT\nx")


if __name__ == "__main__":
    unittest.main()
