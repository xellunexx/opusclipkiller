"""Operator rule (2026-12-19): a Short's description never contains a link. Sources are named in words; the URLs stay
in the render's receipt. Long 16:9 films may still list source URLs."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import publish  # noqa: E402
from studio.config import Channel, load_channels  # noqa: E402
from studio.drawn import make  # noqa: E402

CH = load_channels()["mode_b"]
RECEIPT = {"created_at": "2026-12-19T12:00:00Z", "beats": [], "audio_inputs": []}
BENCH = json.loads((Path(__file__).resolve().parents[1] / "studio/drawn/examples/hostile_worlds.json")
                   .read_text(encoding="utf-8"))


def expanded(desc="NASA data.", sources=()):
    return {"surfaces": {"title": "How Black Holes Twist Time", "description": desc, "tag[0]": "space"},
            "cli_lines": {"sources": list(sources)}}


class ShortSnippet(unittest.TestCase):
    def test_source_lines_keep_the_quote_and_name_the_source_instead_of_the_url(self):
        line = '- "Neptune is dark, cold and whipped by supersonic winds." https://science.nasa.gov/neptune/'
        d = publish.build_snippet(expanded(sources=[line]), RECEIPT, CH)["description"]
        self.assertNotIn("http", d)
        self.assertIn('"Neptune is dark, cold and whipped by supersonic winds." (NASA)', d)

    def test_no_related_video_link_in_a_short(self):
        ch = Channel.model_validate({**CH.model_dump(), "related_video_id": "dQw4w9WgXcQ"})
        self.assertNotIn("youtu.be", publish.build_snippet(expanded(), RECEIPT, ch)["description"])

    def test_the_upload_refuses_a_short_whose_description_has_a_link(self):
        for desc in ("Read more at https://example.com/x", "Full story: www.example.com", "See science.nasa.gov",
                     "Watch youtu.be/abc"):
            with self.assertRaises(ValueError) as e:
                publish._snippet(expanded(desc), RECEIPT, CH, False)
            self.assertIn("SHORT_DESC_LINK", str(e.exception))

    def test_words_that_only_look_like_links_pass(self):
        publish._snippet(expanded("From arXiv, MIT News and ESA/Webb. Not a simulation... probably."), RECEIPT, CH, False)


class DrawnShortThroughTheClassroomRoute(unittest.TestCase):
    """A drawn Short is imported by the classroom route (receipt path 'classroom', format 'short'): the upload treats
    it as long form, so the rule has to follow the format, not the route."""
    FACTS = [{"url": "https://science.nasa.gov/neptune/"}, {"url": "https://arxiv.org/abs/2509.0001"},
             {"url": "https://science.nasa.gov/venus/"}]
    DOC = {"surfaces": {"title": "Why Aliens Should Fear Earth", "description": "A tour.", "ask": "Which one?"}}

    def receipt(self, profile, fmt):
        return {"path": "classroom", "format": fmt, "qc": {"profile": profile}, "evidence": {"facts": self.FACTS}}

    def test_a_drawn_short_names_its_sources(self):
        sn = publish._snippet(self.DOC, self.receipt("short_9x16", "short"), CH, True)
        self.assertNotIn("http", sn["description"])
        self.assertIn("Sources: NASA, arXiv", sn["description"])

    def test_a_drawn_short_with_a_link_in_its_text_is_refused(self):
        doc = {"surfaces": {**self.DOC["surfaces"], "description": "More at www.example.com"}}
        with self.assertRaisesRegex(ValueError, "SHORT_DESC_LINK"):
            publish._snippet(doc, self.receipt("short_9x16", "short"), CH, True)

    def test_a_long_film_keeps_its_source_urls(self):
        sn = publish._snippet(self.DOC, self.receipt("classroom_16x9", "long"), CH, True)
        self.assertIn("https://science.nasa.gov/neptune/", sn["description"])


class DrawnCheck(unittest.TestCase):
    def test_a_short_document_with_a_link_goes_back_to_the_writer(self):
        doc = copy.deepcopy(BENCH)
        doc["surfaces"]["description"] += " Source: https://science.nasa.gov/neptune/"
        self.assertTrue(any(p.startswith("SURFACES: description has a link") for p in make.check(doc, None)))
        doc = copy.deepcopy(BENCH)
        doc["surfaces"]["ask"] = "Which planet? Vote at www.example.com"
        self.assertTrue(any(p.startswith("SURFACES: ask has a link") for p in make.check(doc, None)))

    def test_a_long_film_may_link_its_sources(self):
        doc = copy.deepcopy(BENCH)
        doc["film"]["format"] = "long_16x9"
        doc["surfaces"]["description"] += " Source: https://science.nasa.gov/neptune/"
        self.assertFalse(any("has a link" in p for p in make.check(doc, None)))


if __name__ == "__main__":
    unittest.main()
