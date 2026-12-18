import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from studio import hound_store, sky_hound
from studio.ledger import Ledger

QUERY = {"id": "mergers", "question": "What happens when two galaxies collide?", "top": 2,
         "trust": "voted", "note": "classified by Galaxy Zoo volunteers",
         "sql": "SELECT TOP 20 objid,ra,dec,p_mg FROM zooVotes WHERE p_mg>0.9"}
ROWS = [{"objid": 1, "ra": 209.2214, "dec": 24.96597, "p_mg": 1},
        {"objid": 2, "ra": 189.0838, "dec": 42.59119, "p_mg": 0.95},
        {"objid": 3, "ra": 216.8464, "dec": 20.09664, "p_mg": 0.93}]
CARD = {"topic": "colliding galaxies", "angle": "Two galaxies are tearing each other apart.", "pull": ["awe"],
        "pull_evidence": "p_mg 1", "first_line": "These two galaxies are merging.", "scale": "like two cities",
        "fact_sid": None, "risks": [], "score": 7, "score_why": "real picture"}


class Runner:
    def __init__(self):
        self.prompts = []

    def complete_json(self, prompt, *, system="", timeout_sec=180.0):
        self.prompts.append(prompt)
        return dict(CARD)


def fake_get(url):
    q = parse_qs(urlparse(url).query)
    assert "cmd" in q and q["format"] == ["json"], url
    return json.dumps([{"TableName": "Table1", "Rows": ROWS}]).encode()


class SkyHound(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.led = Ledger(Path(self.tmp.name) / "l.sqlite3")
        self.pics = Path(self.tmp.name) / "pics"
        self.cut = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_once(self, runner=None):
        def cutout(ra, dec, path):
            self.cut.append((ra, dec)); path.write_bytes(b"jpg")
        return sky_hound.run(self.led, runner or Runner(), queries=[QUERY], http_get=fake_get, cutout=cutout,
                             pictures=self.pics)

    def test_each_object_becomes_a_sky_card_with_its_real_numbers_and_picture(self):
        counts = self.run_once()
        self.assertEqual(counts["cards"], 2)                                  # `top` per query
        cards = [c for g in hound_store.cards(self.led).values() for c in g if c.get("kind") == "sky"]
        self.assertEqual(len(cards), 2)
        c = next(c for c in cards if c["sky"]["row"]["objid"] == 1)
        self.assertEqual(c["sky"]["row"], ROWS[0])                            # numbers from SQL, not the model
        self.assertTrue(Path(c["sky"]["picture"]).is_file())
        self.assertIn("CC BY 4.0", c["sky"]["credit"])
        self.assertIn("ra=209.2214", c["sources"][0]["url"])

    def test_no_page_confirms_it_yet_so_the_card_says_unconfirmed(self):
        self.run_once()
        c = next(c for g in hound_store.cards(self.led).values() for c in g if c.get("kind") == "sky")
        self.assertFalse(c["fact"]["verified"])
        self.assertTrue(any("unconfirmed" in a for a in c["advice"]))
        self.assertIn("classified by Galaxy Zoo volunteers", c["risks"])

    def test_the_model_sees_the_row_and_the_question(self):
        r = Runner()
        self.run_once(r)
        self.assertIn("What happens when two galaxies collide?", r.prompts[0])
        self.assertIn("209.2214", r.prompts[0])

    def test_an_object_seen_before_is_not_carded_again(self):
        self.run_once()
        again = self.run_once()
        self.assertEqual(again["cards"], 1)                                   # only the third row is new
        self.assertEqual(len(self.cut), 3)

    def test_a_pipeline_query_carries_its_warning(self):
        q = dict(QUERY, trust="pipeline", note="")
        sky_hound.run(self.led, Runner(), queries=[q], http_get=fake_get,
                      cutout=lambda ra, dec, p: p.write_bytes(b"x"), pictures=self.pics)
        c = next(c for g in hound_store.cards(self.led).values() for c in g if c.get("kind") == "sky")
        self.assertTrue(any("fitting error" in r for r in c["risks"]))

    def test_shipped_queries_load(self):
        qs = sky_hound.load_queries()
        self.assertGreaterEqual(len(qs), 4)
        for q in qs:
            self.assertTrue({"id", "question", "sql", "top", "trust"} <= set(q), q)
            self.assertIn(q["trust"], ("voted", "pipeline"))


if __name__ == "__main__":
    unittest.main()
