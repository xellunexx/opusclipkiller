import json
import tempfile
import unittest
from pathlib import Path

from studio import hound, hound_store
from studio.ledger import Ledger
from studio.radar import FeedSource
from studio.sources import Block, Page

FEED_A = FeedSource("nasa_x", "NASA X", "https://www.nasa.gov/feed-x/", "primary", "t")
FEED_B = FeedSource("press_y", "Press Y", "https://press.example.org/feed/", "scout", "t")

RSS_A = """<rss><channel>
<item><title>Pulsar spins 716 times a second</title><link>https://science.nasa.gov/pulsar-story</link>
<description>A neutron star clocked spinning.</description></item>
<item><title>NASA budget committee hearing</title><link>https://www.nasa.gov/budget</link>
<description>The budget for next year.</description></item>
<item><title>Bake sale results announced</title><link>https://www.nasa.gov/bake</link>
<description>Cookies were sold.</description></item>
</channel></rss>"""
RSS_B = """<rss><channel>
<item><title>Strange magnetar flare puzzles astronomers</title><link>https://press.example.org/magnetar</link>
<description>A magnetar burst.</description></item>
</channel></rss>"""
ARTICLE_B = '<p>The burst was seen.</p><a href="https://www.nasa.gov/magnetar-release">release</a>'

PAGES = {
    "https://science.nasa.gov/pulsar-story": ["The fastest pulsar spins 716 times per second.", "It is a dead star."],
    "https://www.nasa.gov/magnetar-release": ["A magnetar released more energy in a tenth of a second than the Sun in 100,000 years."],
}

CARD_KEYS = {"topic": "pulsar spin", "angle": "A city-sized star spinning faster than a blender",
             "pull": ["human_scale", "awe", "not_a_lever"], "pull_evidence": "spins 716 times per second",
             "first_line": "This dead star spins 716 times a second.", "scale": "like a city in a blender",
             "risks": ["none"], "format_idea": "listen moment", "parts": [{"n": 1, "covers": "spin"}],
             "score": 8, "score_why": "number plus a sound"}


def fake_http(feeds_down=()):
    def get(url):
        if url in feeds_down:
            raise TimeoutError("timed out")
        return {FEED_A.url: RSS_A, FEED_B.url: RSS_B, "https://press.example.org/magnetar": ARTICLE_B}[url]
    return get


def fake_pages(ledger, url):
    if url not in PAGES:
        raise RuntimeError("404")
    return Page(url, url, "sha", "now", [Block(" ".join(PAGES[url]), PAGES[url])])


class FakeRunner:
    def __init__(self, sid="S1", bad_for=(), combo=None):
        self.sid, self.bad_for, self.combo, self.prompts = sid, bad_for, combo, []

    def complete_json(self, prompt, *, system="", timeout_sec=240.0):
        self.prompts.append(prompt)
        if "COMBINE" in prompt:
            return self.combo or {"combos": []}
        if any(b in prompt for b in self.bad_for):
            return {"oops": True}
        return {**CARD_KEYS, "fact_sid": self.sid}


class HoundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.tmp.name) / "l.sqlite")
        hound_store.ensure(self.ledger)

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, runner=None, **kw):
        kw.setdefault("http_get", fake_http())
        return hound.run(self.ledger, runner or FakeRunner(), feeds=(FEED_A, FEED_B), page_fetch=fake_pages,
                         footage_count_fn=lambda q: 0, cover_fn=lambda t, s: None, workers=1, **kw)

    def _events(self, kind):
        return [e for e in hound_store.recent_events(self.ledger, 100) if e["kind"] == kind]

    def test_the_sieve_names_its_reason(self):
        self.assertEqual(hound.sieve("NASA budget committee hearing", ""), "admin news")
        self.assertEqual(hound.sieve("Bake sale results announced", "Cookies"), "not about space")
        self.assertIsNone(hound.sieve("Pulsar spins", ""))

    def test_dropped_items_are_recorded_with_their_reason(self):
        res = self._run()
        self.assertEqual(res["dropped"], 2)
        self.assertEqual(sorted(e["payload"]["reason"] for e in self._events("drop")), ["admin news", "not about space"])

    def _all_cards(self):
        return [c for group in hound_store.cards(self.ledger).values() for c in group]

    def test_a_card_carries_a_verified_verbatim_fact_from_the_primary_page(self):
        self._run()
        card = next(c for c in self._all_cards() if c["sources"][0]["url"].endswith("pulsar-story"))
        self.assertEqual(card["fact"], {"quote": "The fastest pulsar spins 716 times per second.",
                                        "url": "https://science.nasa.gov/pulsar-story", "verified": True})
        self.assertEqual(card["pull"], ["human_scale", "awe"])  # unknown lever names are not kept

    def test_a_press_article_is_traced_to_its_primary_source(self):
        self._run()
        card = next(c for c in self._all_cards() if c["sources"][0]["url"].endswith("/magnetar"))
        self.assertEqual(card["fact"]["url"], "https://www.nasa.gov/magnetar-release")
        self.assertTrue(card["fact"]["verified"])

    def test_an_article_already_carded_is_not_read_again(self):
        self._run()
        runner = FakeRunner()
        res = self._run(runner)
        self.assertEqual(res["carded"], 0)
        self.assertEqual([p for p in runner.prompts if "COMBINE" not in p], [])

    def test_no_footage_never_drops_a_card(self):
        res = self._run()
        self.assertEqual(res["carded"], 2)
        self.assertTrue(all(c["footage_count"] == 0 for c in hound_store.cards(self.ledger)["reserve"]))

    def test_a_fact_id_the_page_does_not_have_is_flagged_not_verified(self):
        self._run(FakeRunner(sid="S99"))
        cards = hound_store.cards(self.ledger)["reserve"]
        self.assertEqual(len(cards), 2)
        self.assertTrue(all(not c["fact"]["verified"] for c in cards))
        self.assertTrue(all("no verified fact yet" in " ".join(c["advice"]) for c in cards))

    def test_bad_model_json_is_an_error_event_and_the_run_goes_on(self):
        res = self._run(FakeRunner(bad_for=("Pulsar spins",)))
        self.assertEqual((res["carded"], res["errors"]), (1, 1))
        self.assertEqual(len(self._events("error")), 1)

    def test_a_dead_feed_is_skipped_and_the_run_goes_on(self):
        res = self._run(http_get=fake_http(feeds_down=(FEED_A.url,)))
        self.assertEqual(res["carded"], 1)
        self.assertTrue(any("timed out" in e["payload"]["reason"] for e in self._events("skip")))

    def test_an_archive_lookalike_gets_advice_not_a_drop(self):
        hound.run(self.ledger, FakeRunner(), feeds=(FEED_A,), page_fetch=fake_pages, http_get=fake_http(),
                  footage_count_fn=lambda q: 3, cover_fn=lambda t, s: {"video_id": "abc", "title": "Old pulsar video"}, workers=1)
        card = hound_store.cards(self.ledger)["reserve"][0]
        self.assertIn("close to video", " ".join(card["advice"]))

    def test_the_combining_pass_cites_two_cards_and_keeps_their_facts(self):
        self._run()
        ids = [c["card_id"] for c in hound_store.cards(self.ledger)["reserve"]]
        combo = {"combos": [
            {"uses": ids[:2], "topic": "dead stars", "angle": "spin plus flare", "pull": ["awe"], "first_line": "x",
             "why": "two extremes", "format_idea": "comparison", "parts": [{"n": 1, "covers": "a"}, {"n": 2, "covers": "b"}],
             "score": 9, "score_why": "contrast"},
            {"uses": [ids[0], "hc-nope"], "topic": "bad", "angle": "bad", "pull": [], "first_line": "", "why": "",
             "score": 1, "score_why": ""}]}
        res = self._run(FakeRunner(combo=combo))
        combos = [c for c in hound_store.cards(self.ledger)["reserve"] if c["kind"] == "combo"]
        self.assertEqual(len(combos), 1)
        self.assertEqual(sorted(f["card_id"] for f in combos[0]["facts"]), sorted(ids[:2]))
        self.assertTrue(all(f["verified"] for f in combos[0]["facts"]))
        self.assertEqual(len(combos[0]["parts"]), 2)

    def test_dig_writes_more_angles_each_on_a_checked_sentence(self):
        self._run()
        cid = hound_store.cards(self.ledger)["reserve"][0]["card_id"]

        class DigRunner:
            def complete_json(self, prompt, *, system="", timeout_sec=0):
                return {"angles": [{"angle": "a1", "first_line": "f", "fact_sid": "S1", "why": "w"},
                                   {"angle": "a2", "first_line": "f", "fact_sid": "S42", "why": "w"}]}
        dug = hound.dig(self.ledger, DigRunner(), cid, domains={"nasa.gov": "NASA"}, page_fetch=fake_pages,
                        discover=lambda q: ["https://science.nasa.gov/pulsar-story", "https://gone.nasa.gov/x"])
        self.assertEqual([a["fact"]["verified"] for a in dug["angles"]], [True, False])
        self.assertEqual(hound_store.get_card(self.ledger, cid)["dig"]["angles"][0]["angle"], "a1")
        self.assertTrue(any(e["kind"] == "skip" for e in hound_store.recent_events(self.ledger, 50)))

    def test_the_operator_idea_is_a_card_at_once_and_the_hound_fills_it(self):
        cid = hound.operator_idea(self.ledger, FakeRunner(), "pulsars as cosmic clocks", domains={"nasa.gov": "NASA"},
                                  page_fetch=fake_pages, discover=lambda q: ["https://science.nasa.gov/pulsar-story"])
        card = hound_store.get_card(self.ledger, cid)
        self.assertEqual((card["kind"], card["status"], card["operator_text"]), ("operator", "reserve", "pulsars as cosmic clocks"))
        self.assertTrue(card["fact"]["verified"])
        self.assertEqual(card["score"], 8)
        self.assertEqual(hound_store.decisions(self.ledger)[0]["action"], "added")

    def test_the_operator_idea_survives_a_model_failure(self):
        cid = hound.operator_idea(self.ledger, FakeRunner(bad_for=("cosmic",)), "cosmic clocks", domains={},
                                  page_fetch=fake_pages, discover=lambda q: [])
        self.assertEqual(hound_store.get_card(self.ledger, cid)["angle"], "cosmic clocks")


if __name__ == "__main__":
    unittest.main()
