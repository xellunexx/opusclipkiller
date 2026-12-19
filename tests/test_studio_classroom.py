"""The classroom path: every number on screen proven by an exact quote, the 16:9 QC profile, and the upload through
publish_render's own gates (fake YouTube API, fake pages, no network)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import classroom, publish, sources  # noqa: E402
from studio.ledger import Ledger  # noqa: E402
from test_studio_publish import CH, FakeAPI  # noqa: E402

PAGES = {
    "https://science.nasa.gov/earth/facts/":
        "With an equatorial diameter of 7,926 miles (12,756 kilometers), Earth is the biggest of the terrestrial planets.",
    "https://science.nasa.gov/galaxies/":
        "It's a spiral galaxy with a disk of stars spanning more than 100,000 light-years. "
        "The Milky Way is only one of the billions of galaxies in our universe.",
}
FACTS = [
    {"id": "earth", "url": "https://science.nasa.gov/earth/facts/",
     "quote": "With an equatorial diameter of 7,926 miles (12,756 kilometers), Earth is the biggest of the terrestrial planets."},
    {"id": "disk", "url": "https://science.nasa.gov/galaxies/",
     "quote": "It's a spiral galaxy with a disk of stars spanning more than 100,000 light-years."},
    {"id": "many", "url": "https://science.nasa.gov/galaxies/",
     "quote": "The Milky Way is only one of the billions of galaxies in our universe."},
]
CLAIMS = [{"says": "12,756", "fact": "earth"}, {"says": "100,000", "fact": "disk", "over": True},
          {"says": "billions", "fact": "many"}, {"says": "two", "exempt": "counts the two stars drawn on the slide"}]
TEXTS = ["Earth is 12,756 kilometers wide,", "more than 100,000 light-years wide.", "one of billions of galaxies.",
         "these two stars live together", "Milky Way disk: >100,000 light-years across"]
GOOD_QC = {"width": 1920, "height": 1080, "fps": 60.0, "duration": 153.1, "has_audio": True, "lufs": -15.6,
           "true_peak": -1.1, "color": {"color_primaries": "bt709", "color_transfer": "bt709", "color_space": "bt709"}}


def fetch(url):
    if url not in PAGES:
        raise LookupError(url)
    return sources.Page(url, url, "sha-" + url[-12:], "2026-12-18T00:00:00+00:00",
                        sources.extract_blocks(PAGES[url], "text/plain"))


def doc(**kw):
    return {"texts": kw.get("texts", TEXTS), "facts": kw.get("facts", FACTS), "claims": kw.get("claims", CLAIMS)}


class Numbers(unittest.TestCase):
    def test_numbers_are_read_as_shown(self):
        got = [(n["says"], n["value"], n["over"]) for n in classroom.numbers_in(
            "In 2020, over four years, 4.5 billion km, 40,208,000,000,000 km, a billion, billions, one tiny world, tens")]
        self.assertEqual(got, [("2020", 2020.0, False), ("four", 4.0, True), ("4.5 billion", 4.5e9, False),
                               ("40,208,000,000,000", 4.0208e13, False), ("a billion", None, False),
                               ("billions", None, False)])


class Verify(unittest.TestCase):
    def test_every_number_on_screen_proven_passes(self):
        ev = classroom.verify(doc(), fetch)
        self.assertTrue(ev["ok"], ev["problems"])
        self.assertTrue(classroom.evidence_ok({"evidence": ev}, doc()))

    def test_a_number_the_quote_does_not_say_fails(self):
        ev = classroom.verify(doc(texts=["Earth is 12,757 kilometers wide,"],
                                  claims=[{"says": "12,757", "fact": "earth"}]), fetch)
        self.assertFalse(ev["ok"])
        self.assertIn("CLAIM_UNPROVEN:12,757", " ".join(ev["problems"]))

    def test_a_lower_bound_needs_a_larger_or_equally_bounded_number(self):
        ok = classroom.verify(doc(texts=["over 90,000 light-years"], claims=[{"says": "90,000", "fact": "disk", "over": True}]), fetch)
        bad = classroom.verify(doc(texts=["over 200,000 light-years"], claims=[{"says": "200,000", "fact": "disk", "over": True}]), fetch)
        self.assertEqual((ok["ok"], bad["ok"]), (True, False))

    def test_a_number_nobody_claimed_fails(self):
        ev = classroom.verify(doc(texts=TEXTS + ["Neptune is 4.5 billion kilometers out"]), fetch)
        self.assertEqual([u["says"] for u in ev["unclaimed"]], ["4.5 billion"])
        self.assertFalse(classroom.evidence_ok({"evidence": ev}))

    def test_a_quote_that_is_not_on_its_page_fails(self):
        facts = [dict(FACTS[0], quote="Earth is 12,756 kilometers wide.")] + FACTS[1:]
        ev = classroom.verify(doc(facts=facts), fetch)
        self.assertIn("QUOTE_NOT_ON_PAGE:earth", " ".join(ev["problems"]))

    def test_a_page_with_no_prose_is_unreadable_not_a_missing_quote(self):
        # pmc.ncbi.nlm.nih.gov served a reCAPTCHA page (2026-12-19): no prose, so the quote cannot be judged at all
        wall = lambda url: sources.Page(url, url, "sha", "2026-12-19T00:00:00+00:00",
                                        sources.extract_blocks("<html><script>x()</script></html>", "text/html"))
        probs = " ".join(classroom.verify(doc(), wall)["problems"])
        self.assertIn("PAGE_UNREADABLE:earth", probs)
        self.assertIn("another copy", probs)
        self.assertNotIn("QUOTE_NOT_ON_PAGE", probs)

    def test_an_exemption_needs_a_reason(self):
        claims = CLAIMS[:3] + [{"says": "two", "exempt": " "}]
        self.assertFalse(classroom.verify(doc(claims=claims), fetch)["ok"])

    def test_proof_of_other_texts_does_not_count(self):
        ev = classroom.verify(doc(), fetch)
        self.assertFalse(classroom.evidence_ok({"evidence": ev}, doc(texts=TEXTS[:2])))


class Qc(unittest.TestCase):
    def test_the_16x9_profile(self):
        self.assertEqual(classroom.qc_problems(GOOD_QC), [])
        bad = dict(GOOD_QC, fps=30.0, lufs=-20.0, color={"color_primaries": "bt470bg"})
        self.assertEqual([p.split(":")[0] for p in classroom.qc_problems(bad)], ["QC_FPS", "QC_LOUDNESS", "QC_COLOR"])


GOOD_SHORT = dict(GOOD_QC, width=1080, height=1920, fps=30.0, duration=78.8)


class ShortProfile(unittest.TestCase):
    def test_the_9x16_profile(self):
        self.assertEqual(classroom.qc_problems(GOOD_SHORT, "short_9x16"), [])
        self.assertEqual([p.split(":")[0] for p in classroom.qc_problems(GOOD_SHORT)], ["QC_SIZE", "QC_FPS"])
        long = dict(GOOD_SHORT, duration=200.0)
        self.assertEqual([p.split(":")[0] for p in classroom.qc_problems(long, "short_9x16")], ["QC_DURATION"])


class ImportAndPublish(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.d = Path(self.tmp.name)
        self.ledger = Ledger(d / "l.sqlite3")
        self.ledger.set_pin("mode_b", "UC_GOOD", "good", {"project": "111"})
        src = d / "engine"
        src.mkdir()
        lines = "\n".join(f"subs.append(({i}.0, {i}.9, 'T', {t!r}))" for i, t in enumerate(TEXTS[:4]))
        (src / "timeline.py").write_text("subs = []\n" + lines + "\n", encoding="utf-8")
        (src / "film.py").write_text("def text(c, s, *a): pass\ntext(None, 'Milky Way disk: >100,000 light-years across', 1, 2)\n",
                                     encoding="utf-8")
        self.video = d / "film.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=60:duration=1",
                        "-pix_fmt", "yuv420p", str(self.video)], check=True)
        self.src = src
        FakeAPI.inserts, FakeAPI.thumbs, FakeAPI.comments, FakeAPI.thumb_fail = 0, [], [], None
        self.patch = mock.patch.object(publish, "ChannelAPI", FakeAPI)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def _import(self, claims=CLAIMS):
        surfaces = {"title": "How Small Is Earth? 🌍", "description": "A class zooms out.", "tags": ["space"],
                    "ask": "Which number surprised you?"}
        return classroom.import_film(self.ledger, "mode_b", video=self.video, source=self.src,
                                     claims_doc={"facts": FACTS, "claims": claims}, surfaces=surfaces,
                                     topic_key="zoom-out-classroom", renders_dir=self.d / "renders", fetch=fetch,
                                     thumb_at=0.5, thumb_text="HOW SMALL ARE WE?", measure=lambda _p: GOOD_QC)

    def test_a_proven_film_uploads_private_as_a_long_video_with_its_sources(self):
        res = self._import()
        self.assertEqual(res["status"], "QC_PASSED", res["problems"])
        work = Path(res["folder"])
        self.assertTrue((work / "thumbnail.jpg").is_file() and (work / "captions.srt").is_file())
        sent = {}
        orig = FakeAPI.insert_private

        def spy(api, path, snippet, **kw):
            sent.update(snippet)
            return orig(api, path, snippet, **kw)

        with mock.patch.object(FakeAPI, "insert_private", spy):
            out = publish.publish_render("mode_b", CH, self.ledger, res["render_id"], log=lambda *_: None, hold=True)
        self.assertEqual((out["privacy"], out.get("thumbnail"), FakeAPI.inserts), ("private", "set", 1))
        self.assertNotIn("#shorts", sent["description"].lower())
        self.assertIn("https://science.nasa.gov/earth/facts/", sent["description"])
        self.assertEqual(FakeAPI.comments, [("VID1", "Which number surprised you?")])

    def test_a_drawn_short_uses_the_texts_its_engine_recorded(self):
        from PIL import Image

        vert = self.d / "short.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=180x320:rate=30:duration=1",
                        "-pix_fmt", "yuv420p", str(vert)], check=True)
        engine = {"subs": [{"t0": 0.0, "t1": 0.9, "speaker": "N", "text": "Earth is 12,756 kilometers wide,"}],
                  "labels": ["one of billions of galaxies.", "these two stars live together"]}
        surfaces = {"title": "Why Aliens Should Fear Earth 🦠", "description": "Drawn in code.", "tags": ["space"]}
        res = classroom.import_film(self.ledger, "mode_b", video=vert, source=self.d / "no-engine-here",
                                    claims_doc={"facts": FACTS, "claims": CLAIMS}, surfaces=surfaces,
                                    topic_key="hostile-worlds", renders_dir=self.d / "renders", fetch=fetch,
                                    thumb_at=0.5, measure=lambda _p: GOOD_SHORT, profile="short_9x16", engine=engine)
        self.assertEqual(res["status"], "QC_PASSED", res["problems"])
        with Image.open(Path(res["folder"]) / "thumbnail.jpg") as im:
            self.assertEqual(im.size, (720, 1280))
        sent = {}
        orig = FakeAPI.insert_private

        def spy(api, path, snippet, **kw):
            sent.update(snippet)
            return orig(api, path, snippet, **kw)

        with mock.patch.object(FakeAPI, "insert_private", spy):
            out = publish.publish_render("mode_b", CH, self.ledger, res["render_id"], log=lambda *_: None, hold=True)
        self.assertEqual(out["privacy"], "private")
        self.assertIn("none is a photograph", sent["description"])
        self.assertNotIn("teacher", sent["description"])
        self.assertIn("#shorts", sent["description"].splitlines()[-1] if CH.append_hashtags else "#shorts")
        with self.ledger.connect() as con:
            arm, meta = con.execute("SELECT length_arm, meta_json FROM experiments WHERE render_id=?",
                                    (res["render_id"],)).fetchone()
        self.assertEqual((arm, json.loads(meta)["picture_format"]), ("DEEP_70S", "drawn"))

    def test_the_operator_deletes_an_upload_and_may_upload_the_topic_again(self):
        deleted = []
        FakeAPI.delete_video = lambda api, vid: deleted.append(vid) or {}
        self.addCleanup(lambda: delattr(FakeAPI, "delete_video"))
        first = self._import(CLAIMS)
        publish.publish_render("mode_b", CH, self.ledger, first["render_id"], log=lambda *_: None, hold=True)
        out = publish.delete_upload("mode_b", CH, self.ledger, "VID1", log=lambda *_: None)
        self.assertEqual((deleted, out["from_status"]), (["VID1"], "PRIVATE_HOLD"))
        with self.ledger.connect() as con:
            self.assertEqual(con.execute("SELECT status FROM uploads WHERE video_id='VID1'").fetchone()[0],
                             "DELETED_BY_OPERATOR")
        time.sleep(1.1)  # render ids are stamped to the second
        again = self._import(CLAIMS)
        self.assertNotEqual(again["render_id"], first["render_id"], "two imports in one second share an id")
        with self.ledger.connect() as con:
            r = con.execute("SELECT * FROM renders WHERE render_id=?", (again["render_id"],)).fetchone()
            self.assertEqual(publish._claim_problems(con, "mode_b", CH, r, force=True, hold=True), [])
        self.assertFalse(self.ledger.topic_published_or_pending("mode_b", r["topic_key"]))
        with self.assertRaises(ValueError):
            publish.delete_upload("mode_b", CH, self.ledger, "NOT_OURS", log=lambda *_: None)

    def test_a_video_already_deleted_in_studio_is_recorded_not_raised(self):
        class NotFound(Exception):
            resp = type("R", (), {"status": 404})()

        def gone(api, vid):
            raise NotFound("videoNotFound")

        FakeAPI.delete_video = gone
        self.addCleanup(lambda: delattr(FakeAPI, "delete_video"))
        rid = self._import(CLAIMS)["render_id"]
        publish.publish_render("mode_b", CH, self.ledger, rid, log=lambda *_: None, hold=True)
        out = publish.delete_upload("mode_b", CH, self.ledger, "VID1", log=lambda *_: None)
        self.assertTrue(out["already_gone"])
        with self.ledger.connect() as con:
            self.assertEqual(con.execute("SELECT status FROM uploads WHERE video_id='VID1'").fetchone()[0],
                             "DELETED_BY_OPERATOR")

    def test_a_drawn_short_with_an_unclaimed_number_fails(self):
        engine = {"subs": [], "labels": ["1 YEAR = 8.5 HOURS"]}  # nobody claims 1 or 8.5
        res = classroom.import_film(self.ledger, "mode_b", video=self.video, source=self.d / "x",
                                    claims_doc={"facts": FACTS, "claims": CLAIMS}, surfaces={"title": "Why Aliens Should Fear Earth"},
                                    topic_key="hostile-worlds", renders_dir=self.d / "renders", fetch=fetch,
                                    measure=lambda _p: GOOD_SHORT, profile="short_9x16", engine=engine)
        self.assertEqual(res["status"], "QC_FAILED")
        self.assertTrue(any(p.startswith("NUMBER_UNCLAIMED") for p in res["problems"]), res["problems"])

    def test_an_unproven_film_is_qc_failed_and_never_uploads(self):
        res = self._import(claims=CLAIMS[:3])  # "two" is on screen and nobody claims it
        self.assertEqual(res["status"], "QC_FAILED")
        with self.assertRaises(publish.Refused):
            publish.publish_render("mode_b", CH, self.ledger, res["render_id"], log=lambda *_: None, hold=True)
        self.assertEqual(FakeAPI.inserts, 0)

    def test_a_changed_proof_is_refused_at_upload(self):
        res = self._import()
        with self.ledger.connect() as con:  # the recorded proof is edited after QC
            rec = json.loads(con.execute("SELECT receipt_json FROM renders WHERE render_id=?", (res["render_id"],)).fetchone()[0])
        rec["evidence"]["claims"][0]["ok"] = False
        self.ledger.update_render_receipt(res["render_id"], rec)
        with self.assertRaises(publish.Refused):
            publish.publish_render("mode_b", CH, self.ledger, res["render_id"], log=lambda *_: None, hold=True)
        self.assertEqual(FakeAPI.inserts, 0)


if __name__ == "__main__":
    unittest.main()
