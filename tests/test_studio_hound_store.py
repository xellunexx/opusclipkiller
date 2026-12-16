import tempfile
import unittest
from pathlib import Path

from studio import hound_store
from studio.ledger import Ledger


class HoundStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "l.sqlite")
        hound_store.ensure(self.ledger)

    def tearDown(self):
        self.tmp.cleanup()

    def _card(self, topic, score):
        return hound_store.add_card(self.ledger, {"kind": "hound", "topic": topic, "angle": f"angle {topic}", "score": score})

    def test_a_new_card_waits_in_the_reserve(self):
        cid = self._card("pulsar", 7)
        self.assertTrue(cid.startswith("hc-"))
        self.assertEqual([c["card_id"] for c in hound_store.cards(self.ledger)["reserve"]], [cid])

    def test_a_rejected_card_is_kept_not_deleted(self):
        cid = self._card("pulsar", 7)
        hound_store.set_status(self.ledger, cid, "rejected", "boring")
        by = hound_store.cards(self.ledger)
        self.assertEqual(by["reserve"], [])
        self.assertEqual(by["rejected"][0]["card_id"], cid)

    def test_next_topic_prefers_the_operator_choice_then_the_best_reserve(self):
        low = self._card("low", 3)
        high = self._card("high", 9)
        self.assertEqual(hound_store.next_topic(self.ledger)["card_id"], high)
        hound_store.set_status(self.ledger, low, "chosen")
        self.assertEqual(hound_store.next_topic(self.ledger)["card_id"], low)

    def test_next_topic_skips_used_and_rejected(self):
        a = self._card("a", 9)
        b = self._card("b", 8)
        hound_store.set_status(self.ledger, a, "used")
        hound_store.set_status(self.ledger, b, "rejected")
        self.assertIsNone(hound_store.next_topic(self.ledger))

    def test_every_status_change_is_a_recorded_decision(self):
        cid = self._card("pulsar", 7)
        hound_store.set_status(self.ledger, cid, "chosen", "love it")
        rows = hound_store.decisions(self.ledger)
        self.assertEqual((rows[0]["target_id"], rows[0]["action"], rows[0]["note"]), (cid, "chosen", "love it"))

    def test_events_come_back_newest_first_with_their_payload(self):
        hound_store.event(self.ledger, "hound", "read", "u1", title="first")
        hound_store.event(self.ledger, "hound", "drop", "u2", reason="admin news")
        ev = hound_store.recent_events(self.ledger, limit=5)
        self.assertEqual([e["kind"] for e in ev], ["drop", "read"])
        self.assertEqual(ev[0]["payload"]["reason"], "admin news")

    def test_a_card_payload_round_trips(self):
        cid = hound_store.add_card(self.ledger, {"kind": "combo", "topic": "t", "angle": "a", "score": 5,
                                                 "parts": [{"n": 1, "covers": "x"}]})
        card = hound_store.get_card(self.ledger, cid)
        self.assertEqual(card["parts"], [{"n": 1, "covers": "x"}])
        self.assertEqual(card["status"], "reserve")

    def test_write_takes_the_hound_topic_only_when_none_is_given(self):
        from studio import cli
        cid = self._card("pulsar spin", 7)
        hound_store.set_status(self.ledger, cid, "chosen")
        self.assertEqual(cli._hound_topic(self.ledger, None), ("pulsar spin", cid))
        self.assertEqual(cli._hound_topic(self.ledger, "titan rain"), ("titan rain", None))

    def test_a_card_is_used_only_after_a_good_write(self):
        from studio import cli
        cid = self._card("pulsar spin", 7)
        cli._hound_used(self.ledger, cid, {"ok": False})
        self.assertEqual(hound_store.get_card(self.ledger, cid)["status"], "reserve")
        cli._hound_used(self.ledger, cid, {"ok": True, "script": "x.json"})
        self.assertEqual(hound_store.get_card(self.ledger, cid)["status"], "used")
        self.assertIsNone(cli._hound_topic(self.ledger, None)[0])


if __name__ == "__main__":
    unittest.main()
