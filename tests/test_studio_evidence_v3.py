"""Evidence gate v3 (design_v2 §16): numbers are computed or quoted, never typed.

Offline: the pages are synthetic HTML around the real paragraphs that hold each golden quote (tests/fixtures/
pages_v3.json, U.S. government works), wrapped in nav/footer chrome and a data table the extractor must drop. The BLS
points are the stored egg series (tests/fixtures/APU0000708111.json). Each must-fail case edits ONE surface of a
golden script and asserts the specific refusal code; each must-pass case asserts no problem at all."""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import html
import json
import tempfile
import time
import unittest
from pathlib import Path

from studio import evidence, sources
from studio.config import load_channels
from studio.script import Script, load_script
from studio.values import ExpansionGuard, fmt, guard

FIX = Path(__file__).parent / "fixtures"
PTS = [tuple(p) for p in json.loads((FIX / "APU0000708111.json").read_text(encoding="utf-8"))["points"]]
EGGS = json.loads((FIX / "eggs_v3.json").read_text(encoding="utf-8"))
SUN = json.loads((FIX / "sun_v3.json").read_text(encoding="utf-8"))
PARAS = json.loads((FIX / "pages_v3.json").read_text(encoding="utf-8"))
CHANNELS = load_channels()
SID = "APU0000708111"
ERS = "https://www.ers.usda.gov/data-products/charts-of-note/112677"
FACTS_URL = "https://science.nasa.gov/sun/facts/"


def page_html(paras: list[str], extra: str = "") -> str:
    """A page the way the live ones are built: page-wide classes on <body>, chrome around <main>, a data table."""
    body = "".join(f"<p>{html.escape(p)}</p>" for p in paras)
    return ("<html><body class='has-header-image page-template'><header><p>NASA Science. 12 min read.</p></header>"
            "<nav class='menu'><ul><li>Related: 5 things to know about the Sun.</li></ul></nav>"
            f"<main><article><h1>Title</h1>{body}{extra}"
            "<table><tr><td>Egg prices were $9.99 in 2031.</td></tr></table>"
            "<div class='related-teaser'><p>Eggs cost $99.99 in March 2030.</p></div></article></main>"
            "<footer><p>Page last updated 2025.</p></footer></body></html>")


def make_page(url: str, raw: str, ctype: str = "text/html") -> sources.Page:
    return sources.Page(url, url, hashlib.sha256(raw.encode()).hexdigest(), "2026-12-04T00:00:00+00:00",
                        sources.extract_blocks(raw, ctype))


PAGES = {url: make_page(url, page_html(paras)) for url, paras in PARAS.items()}


def run(doc: dict, pages=None, points=None):
    s = Script.model_validate(doc)
    ch = CHANNELS[doc["channel"]]
    series = {SID: points if points is not None else PTS} if doc["channel"] == "original" else {}
    return evidence.expand(s, ch, series=series, series_sha={SID: "b" * 64}, pages=pages or PAGES,
                           accessed="2026-12-04")


def edit(base: dict, surface: str, beat: int | None, text: str) -> dict:
    s = copy.deepcopy(base)
    if surface == "beat":
        s["beats"][beat - 1]["text"] = text
    elif surface == "card":
        s["beats"][beat - 1]["visual"]["text"] = text
    elif surface == "label":
        s["beats"][beat - 1]["visual"]["label"] = text
    elif surface == "hook":
        s["hook_text"] = text
    else:
        s[surface] = text
    return s


# (id, base, surface, beat, text, codes that must all be reported)
MUST_FAIL = [
    ("A1", EGGS, "beat", 1, "Eggs went from {d:jump.to} to {d:jump.from}.", ["PRE_WORD"]),
    ("A2", EGGS, "beat", 1, "Egg prices fell from {d:jump.from} to {d:jump.to}.", ["PRE_WORD"]),
    ("A3", EGGS, "beat", 1, "In June 2019 eggs were {d:jump.pct} higher than in March 2025.",
     ["POST_WORD", "FREE_CHAR", "FREE_DATE"]),
    ("A4", EGGS, "beat", 1, "Eggs got {d:jump.times} cheaper.", ["POST_WORD"]),
    ("A6", EGGS, "beat", 1, "Contrary to the headlines, eggs did not go {d:jump.pct}.", ["NEGATION_NEAR_VALUE"]),
    ("A7", EGGS, "beat", 1, "Eggs cost {d:jump.to_value}. That was in June 2019.", ["HEADLINE_FIELD_IN_PROSE"]),
    ("A8", EGGS, "beat", 1, "By April, eggs hit {d:jump.to}.", ["FREE_DATE"]),
    ("A9", EGGS, "beat", 1, "Eggs hit {d:jump.to}K at the peak.", ["PLACEHOLDER_GLUED"]),
    ("A9b", EGGS, "beat", 1, "Eggs went -{d:jump.pct}.", ["PLACEHOLDER_GLUED"]),
    ("A10", EGGS, "beat", 3, "Bird flu wiped out flocks of 2025 hens.", ["FREE_CHAR"]),
    ("A11", EGGS, "beat", 2, "A dozen states lost whole flocks.", ["FREE_QUANTITY"]),
    ("A12", EGGS, "beat", 2, "Eggs now cost a dollar more, one whole dollar.", ["FREE_QUANTITY", "FREE_NUMBER_WORD"]),
    ("A13", EGGS, "beat", 2, "Back then a carton cost a couple of bucks, now a grand per pallet.", ["FREE_QUANTITY"]),
    ("A14", EGGS, "beat", 1, "Eggs cost {d:jump.from} in March 2025.", ["FREE_DATE"]),
    ("A16", EGGS, "beat", 1, "At the peak, eggs hit {d:jump.to} per egg.", ["POST_WORD"]),
    ("A17", EGGS, "beat", 1, "Eggs cost less than {d:jump.from}.", ["PRE_WORD"]),
    ("A18", EGGS, "beat", 2, "It took fourty days for the flocks to recover.", ["FREE_WORD_UNKNOWN"]),
    ("A18b", EGGS, "beat", 2, "It took twentyfive days.", ["FREE_WORD_UNKNOWN"]),
    ("A19", EGGS, "beat", 1, "Milk {d:jump.move}.", ["SERIES_NOUN_MISSING", "SERIES_NOUN_OTHER"]),
    ("A20", EGGS, "beat", 1, "Eggs {d:jump.move}, unlike milk {d:jump.pct}.", ["SERIES_NOUN_OTHER"]),
    ("A21", EGGS, "beat", 8, "Today eggs cost {d:now.to}.", ["TIME_WORD_NEAR_VALUE"]),
    ("A22", EGGS, "beat", 1, "Eggs {d:jump.move}{d:jump.pct}.", ["PLACEHOLDER_GLUED"]),
    ("A23", EGGS, "beat", 1, "Eggs {d:nope.move}.", ["PLACEHOLDER_UNKNOWN_ID"]),
    ("A24", EGGS, "beat", 1, "Eggs {d:jump.move} {b1.to}.", ["PLACEHOLDER_SYNTAX"]),
    ("B1", EGGS, "beat", 3, "By October 2024, bird flu had killed {q:ers_hpai|50.7 million egg-laying hens}.",
     ["SPAN_START_NOT_CLAUSE", "FREE_DATE"]),
    ("B2", EGGS, "beat", 5, "Wholesale eggs fell to {q:ers_apr|$8.20 in February}.",
     ["SPAN_START_NOT_CLAUSE", "PRE_WORD"]),
    ("B3", EGGS, "beat", 5, "Wholesale eggs sank to {q:ers_apr|$3} a dozen.", ["SPAN_START_NOT_CLAUSE"]),
    ("B4", SUN, "beat", 4, "Parker moves about {q:speed|430} miles per hour.", ["SPAN_START_NOT_CLAUSE"]),
    ("B7", SUN, "beat", 4, "Parker Solar Probe flew through the corona in 2018.", ["FREE_CHAR"]),
    # an emoji in a spoken line: the voice would read it or skip it
    ("E4", SUN, "beat", 5, "One of them is tiny explosions 💥. The other is magnetic waves.", ["FREE_CHAR"]),
    ("B8", SUN, "beat", 4, "This was Parker's 25th pass through the corona.", ["FREE_CHAR"]),
    ("B9", SUN, "beat", 1, "The Sun's core is about {q:corona|3.5 million °F}.", ["SPAN_START_NOT_CLAUSE"]),
    ("B10", EGGS, "beat", 3, "Bird flu killed {q:ers_hpai|50} hens in one winter.", ["SPAN_START_NOT_CLAUSE"]),
    ("W1", EGGS, "beat", 3, "Bird flu forced farms to cull {q:ers_hpai|0.7 million egg-laying hens}.",
     ["SPAN_START_NOT_CLAUSE"]),
    ("W2", EGGS, "beat", 5, "Then the twist. Wholesale eggs fell to {q:ers_apr|$3.7}.", ["SPAN_START_NOT_CLAUSE"]),
    ("W3", EGGS, "beat", 5, "Then the twist. {q:ers_apr|the monthly average wholesale price had fallen to $3.74 per "
                            "dozen} by May.", ["FREE_DATE"]),
    ("W4", SUN, "beat", 5, "Scientists have {q:theories|two chief theories}.", ["SPAN_START_NOT_CLAUSE"]),
    ("W5", SUN, "beat", 5, "Scientists have two main suspects.", ["FREE_NUMBER_WORD"]),
    ("W6", SUN, "beat", 5, "The second suspect is magnetic waves.", ["FREE_NUMBER_WORD"]),
    ("W7", SUN, "beat", 5, "One is tiny explosions. The other is magnetic waves.", ["FREE_NUMBER_WORD"]),
    ("S1", EGGS, "beat", 2, "Eggs cost [a lot](/fˈɔɹti dˈɑləɹz/) in spring.", ["TTS_MARKUP", "FREE_CHAR"]),
    ("S2", EGGS, "beat", 2, "It was a 150-dollar shock.", ["FREE_CHAR"]),
    ("S3", SUN, "beat", 1, "The corona is {q:corona|the Corona reaches up to 3.5 million °F}.", ["SPAN_NOT_IN_QUOTE"]),
    ("H1", EGGS, "hook", None, "Eggs {d:jump.to_value} today", ["TIME_WORD_NEAR_VALUE"]),
    ("H2", EGGS, "hook", None, "{d:jump.range}. Why?", ["SERIES_NOUN_MISSING"]),
    ("H4", EGGS, "card", 5, "Wholesale {q:ers_apr|8.20 in February}", ["EXCERPT_CUTS_TOKEN"]),
    ("H5", SUN, "hook", None, "{q:corona|3.5 million °F}. Why?", ["EXCERPT_DROPS_MODIFIER"]),
    ("H7", EGGS, "label", 4, "Eggs, {d:jump.pct_short}", ["LABEL_OTHER_VISUAL"]),
    ("H8", EGGS, "description", None, "Eggs cost {d:jump.to_value} in the end.", ["HEADLINE_FIELD_IN_PROSE"]),
    # round-1 findings A-M, in v3 form
    ("r1-G", EGGS, "beat", 2, "Eggs cost eighty cents more.", ["FREE_NUMBER_WORD"]),
    ("r1-H", EGGS, "beat", 2, "Prices rose a percentage point.", ["FREE_QUANTITY"]),
    ("r1-J", EGGS, "beat", 2, "Eggs cost €5 in Paris.", ["FREE_CHAR"]),
    ("r1-M", EGGS, "beat", 2, "Prices rose 1,000% overall.", ["FREE_CHAR"]),
    ("tag", EGGS, "tags", None, None, ["PLACEHOLDER_NOT_ALLOWED"]),
    ("mark", EGGS, "beat", 4, None, ["PLACEHOLDER_NOT_ALLOWED"]),
]

MUST_PASS = [
    ("P1", EGGS, "beat", 1, "Eggs cost {d:jump.times}."),
    ("P2", EGGS, "beat", 1, "Egg prices went {d:jump.pct}."),
    ("P3", EGGS, "beat", 1, "Egg prices went {d:jump.change}."),
    ("P4", SUN, "beat", 4, "Parker Solar Probe flew through the corona {q:first|in 2021}."),
    ("W8", SUN, "beat", 5, "One of them is tiny explosions. The other is magnetic waves."),
    ("H3", EGGS, "title", None, "Why Did Eggs Hit {d:jump.to}? And Why the Price Stuck"),
    ("H6", SUN, "hook", None, "{q:corona|up to 3.5 million °F}. Why?"),
    # Title Case capitalises the modal verb: 'May Be' is not the month (the month needs a date context, see W3/A8)
    ("H7", SUN, "title", None, "The Corona May Be Hotter Than You Think"),
    # documented limits L1/L2 (design_v2 §14): these pass by design and are asserted so a change is noticed
    ("A5-limit", EGGS, "beat", 1, "When demand jumped, egg prices eased {d:jump.pct}."),
    ("B9-limit", SUN, "beat", 1, "The Sun's core is hot. {q:corona|The corona reaches up to 3.5 million °F}."),
    # operator 2026-12-18: emojis in the title, the hook and the description (never spoken, never in a label)
    ("E1", SUN, "title", None, "Why Is the Sun's Atmosphere Hotter Than Its Surface? 🔥💀"),
    ("E2", SUN, "hook", None, "This should be impossible 😳"),
    ("E3", SUN, "description", None, "The corona is hotter than the surface below it ☀️👀"),
]


class SpanCase(unittest.TestCase):
    def test_plural_word_at_quote_start_may_be_lower_cased(self):
        # the span finder and known_word must agree on what a dictionary word is ('electron' -> 'electrons')
        quote = "Electrons in the surrounding space environment excite sodium atoms, causing them to glow."
        probs, sub = evidence.span_problems(quote, "electrons in the surrounding space environment excite sodium atoms",
                                            "beat[1].text", evidence.dictionary())
        self.assertEqual(probs, [])
        self.assertEqual(sub, "electrons in the surrounding space environment excite sodium atoms")

    def test_clause_may_end_at_a_comma_inside_the_closing_quote_mark(self):
        # press releases write  ratios,” explains X  : the comma that ends the clause sits inside the quote mark
        quote = "“Unlike comets from our Solar System, this visitor carries high isotopic ratios,” explains a researcher."
        probs, _ = evidence.span_problems(quote, "this visitor carries high isotopic ratios", "beat[1].text",
                                          evidence.dictionary())
        self.assertEqual(probs, [])

    def test_first_word_followed_by_a_comma_may_be_lower_cased(self):
        # 2026-12-18 contest: "Neptune is {q|dark, cold, ...}" was refused because the token "Dark," is not letters-only
        quote = "Dark, cold, and whipped by supersonic winds, ice giant Neptune is the eighth planet."
        probs, sub = evidence.span_problems(quote, "dark, cold, and whipped by supersonic winds", "beat[1].text",
                                            evidence.dictionary())
        self.assertEqual(probs, [])
        self.assertEqual(sub, "dark, cold, and whipped by supersonic winds")

    def test_a_name_with_digits_still_keeps_its_case(self):
        probs, _ = evidence.span_problems("Kepler-78b, a lava world, circles fast.", "kepler-78b, a lava world",
                                          "beat[1].text", evidence.dictionary())
        self.assertIn("SPAN_NOT_IN_QUOTE", " ".join(probs))

    def test_comma_inside_a_number_is_still_not_a_clause_end(self):
        probs, _ = evidence.span_problems("The probe flew 1,000 km closer.", "The probe flew 1", "beat[1].text",
                                          evidence.dictionary())
        self.assertIn("SPAN_END_NOT_CLAUSE", " ".join(probs))


class Goldens(unittest.TestCase):
    def test_both_goldens_pass(self):
        for doc in (EGGS, SUN):
            with self.subTest(doc["topic_key"]):
                ex, probs = run(doc)
                self.assertEqual(probs, [])

    def test_eggs_expansions(self):
        ex, _ = run(EGGS)
        g = ex.surfaces
        self.assertEqual(g["beat[1].text"],
                         "Eggs rose from $1.20 in June 2019 to $6.23 a dozen in March 2025. That looked like simple "
                         "greed.")
        self.assertEqual(g["title"], "Why Did Eggs Hit $6.23? And Why the Price Stuck")
        self.assertEqual(g["hook_text"], "Eggs $1.20 to $6.23. Why?")
        self.assertEqual(g["beat[8].label"], "Eggs, down 63%")
        self.assertEqual(g["beat[5].card"], "Wholesale $8.20 in February, then $3.74 per dozen")
        self.assertIn("50.7 million egg-laying hens", g["beat[3].text"])

    def test_derived_values_from_displayed_endpoints(self):
        cases = {"change": "up $5.03 from June 2019 to March 2025", "pct": "up 419% from June 2019 to March 2025",
                 "times": "5.2 times as much in March 2025 as in June 2019"}
        for fld, want in cases.items():
            with self.subTest(fld):
                ex, probs = run(edit(EGGS, "beat", 1, f"Egg prices went {{d:jump.{fld}}}."))
                self.assertEqual(probs, [])
                self.assertIn(want, ex.surfaces["beat[1].text"])

    def test_pct_rounding(self):
        row = CHANNELS["original"].series[SID]

        class V:
            from_date, to_date = "2000-01", "2000-02"
        # derived from the DISPLAYED (cent-rounded) endpoints: 9.94% -> 1 decimal, 9.96% -> whole percent
        for v0, v1, want in ((100.00, 109.94, "up 9.9%"), (100.00, 109.96, "up 10%"), (2.00, 1.80, "down 10%"),
                             (1.00, 1.0994, "up 10%")):
            with self.subTest(want):
                text, _, err = evidence.expand_data(row, {"2000-01": v0, "2000-02": v1}, V, "pct_short")
                self.assertEqual((text, err), (want, None))

    def test_display_case_changes_only_what_cannot_change_meaning(self):
        # measured on the real renders: everything after a quote's first digit kept the page's lower case
        # ('50.7 million egg-laying hens LOST', 'down from', 'than the surface.'); only a token whose meaning can
        # change with case keeps it: digits, inner capitals ('mW'), a short symbol right after a number ('mph', 'm')
        ex, _ = run(SUN)
        self.assertIn("UP TO 3.5 MILLION °F", ex.display["beat[1].text"])
        self.assertIn("430,000 mph", ex.display["beat[4].text"])
        ex, _ = run(EGGS)
        self.assertIn("$6.23 A DOZEN IN MARCH 2025", ex.display["beat[1].text"])
        self.assertIn("$3.74 PER DOZEN, DOWN FROM $8.20 IN FEBRUARY.", ex.display["beat[5].text"])
        self.assertEqual(ex.display["beat[3].card"], "50.7 MILLION EGG-LAYING HENS LOST")
        self.assertIn("FROM MID-OCTOBER 2024 THROUGH EARLY MARCH 2025", ex.display["beat[3].text"])  # was 'mid-October'
        # a quote with no digit is display text like any other: upper case (measured: 'By April,' stayed lower case)
        self.assertTrue(ex.display["beat[5].text"].startswith("THEN THE TWIST. BY APRIL, THE MONTHLY"),
                        ex.display["beat[5].text"])
        url = "https://science.nasa.gov/probe/"
        pages = dict(PAGES)
        pages[url] = make_page(url, page_html(["The ring is 10 m wide; the laser draws 5 mW of power."]))
        doc = copy.deepcopy(SUN)
        doc["facts"].append({"id": "probe", "quote": "The ring is 10 m wide; the laser draws 5 mW of power.",
                             "source_url": url})
        doc["beats"][1]["text"] = "{q:probe|The ring is 10 m wide}, {q:probe|the laser draws 5 mW of power}."
        ex, probs = run(doc, pages=pages)
        self.assertEqual(probs, [])
        self.assertEqual(ex.display["beat[2].text"], "THE RING IS 10 m WIDE, THE LASER DRAWS 5 mW OF POWER.")

    def test_cli_lines_name_sources_and_series(self):
        ex, _ = run(EGGS)
        # both facts quote the same ERS page: one Sources line holds both quotes (ladder v2, spec D1)
        self.assertEqual(len(ex.cli_lines["sources"]), 1)
        self.assertEqual(ex.cli_lines["sources"][0].count('" / "'), 1)
        self.assertTrue(all(ERS in line for line in ex.cli_lines["sources"]))
        self.assertEqual(len(ex.cli_lines["series"]), 1)
        line = ex.cli_lines["series"][0]
        for want in (SID, "Jun 2019 $1.20", "Mar 2025 $6.23", "Oct 2026 $2.32"):
            self.assertIn(want, line)
        ex, _ = run(SUN)
        self.assertEqual(ex.cli_lines["series"], [])
        self.assertEqual(ex.cli_lines["agencies"], ["NASA"])

    def test_expanded_json_is_canonical(self):
        a, _ = run(EGGS)
        b, _ = run(copy.deepcopy(EGGS))
        self.assertEqual(a.to_json("s" * 64), b.to_json("s" * 64))
        doc = json.loads(a.to_json("s" * 64))
        self.assertEqual(doc["evidence_version"], evidence.EVIDENCE_VERSION)
        for k, v in doc["surfaces"].items():
            self.assertFalse("{" in v or "}" in v, (k, v))


class MustFail(unittest.TestCase):
    def test_each_attack_reports_its_code(self):
        for cid, base, surface, beat, text, codes in MUST_FAIL:
            with self.subTest(cid):
                if cid == "tag":
                    doc = copy.deepcopy(base)
                    doc["tags"] = ["eggs {d:jump.to_value}"]
                elif cid == "mark":
                    doc = copy.deepcopy(base)
                    doc["beats"][3]["visual"]["marks"][0]["text"] = "Peak {d:climb.to_value}"
                else:
                    doc = edit(base, surface, beat, text)
                _, probs = run(doc)
                self.assertTrue(probs, "expected a refusal")
                for c in codes:
                    self.assertTrue(any(p.startswith(c + ":") for p in probs), (c, probs))
                self.assertTrue(all(" | fix: " in p for p in probs if p.split(":")[0] in evidence.HINTS), probs)


class MustPass(unittest.TestCase):
    def test_natural_forms_pass(self):
        for cid, base, surface, beat, text in MUST_PASS:
            with self.subTest(cid):
                doc = edit(base, surface, beat, text)
                # the edit may replace a fact's only quote; that fact is the test's leftover, not the form under test
                body = json.dumps({k: v for k, v in doc.items() if k != "facts"})
                doc["facts"] = [f for f in doc["facts"] if "{q:" + f["id"] + "|" in body]
                _, probs = run(doc)
                self.assertEqual(probs, [])


class DataFields(unittest.TestCase):
    def test_times_on_a_fall_and_equal_endpoints(self):
        doc = edit(EGGS, "beat", 8, "Eggs cost {d:now.times}.")
        self.assertTrue(any(p.startswith("TIMES_NEEDS_RISE:") for p in run(doc)[1]))
        flat = [(d, 2.0 if d in ("2025-03", "2026-10") else v) for d, v in PTS]
        self.assertTrue(any(p.startswith("PLACEHOLDER_NO_CHANGE:") for p in run(EGGS, points=flat)[1]))

    def test_series_outside_the_table_refused(self):
        doc = copy.deepcopy(EGGS)
        doc["beats"][0]["visual"]["series"] = "APU0000720111"
        self.assertTrue(any(p.startswith("SERIES_NOT_IN_TABLE:") for p in run(doc)[1]))

    def test_missing_month_refused(self):
        self.assertTrue(any(p.startswith("NO_BLS_VALUE:") for p in run(EGGS, points=[p for p in PTS if p[0] != "2025-03"])[1]))

    def test_length_limits_after_expansion(self):
        long_title = "Why Did Eggs Hit {d:jump.to}? " + "And Why the Price Stuck So Long " * 3
        self.assertTrue(any(p.startswith("TITLE_LEN:") for p in run(edit(EGGS, "title", None, long_title))[1]))
        card9 = "Follow the hens and the farms and the barns"
        self.assertTrue(any(p.startswith("CARD_WORDS:") for p in run(edit(EGGS, "card", 2, card9))[1]))
        self.assertTrue(any(p.startswith("HOOK_LEN:")
                            for p in run(edit(EGGS, "hook", None, "Eggs {d:jump.range}. Why did that happen?"))[1]))


class Sources(unittest.TestCase):
    def test_chrome_tables_and_sup_are_not_quotable(self):
        doc = copy.deepcopy(SUN)
        for q in ("Related: 5 things to know about the Sun.", "Egg prices were $9.99 in 2031.",
                  "Page last updated 2025.", "NASA Science. 12 min read."):
            with self.subTest(q):
                doc["facts"][0]["quote"] = q
                self.assertTrue(any(p.startswith("QUOTE_NOT_ON_PAGE:fact[photo]") for p in run(doc)[1]))

    def test_container_that_has_a_sidebar_is_not_itself_chrome(self):
        # 'gutter-lock--has-sidebar' wraps the whole CfA article (measured 2026-12-17: 2 blocks left, date + label);
        # a 'has-X' class says what a box contains, not what it is. A real sidebar stays dropped.
        raw = ("<html><body><div class='gutter-lock gutter-lock--has-sidebar'><p>Webb saw three dips.</p>"
               "<div class='sidebar'><p>Read more stories.</p></div></div></body></html>")
        texts = [b.text for b in sources.extract_blocks(raw, "text/html")]
        self.assertEqual(texts, ["Webb saw three dips."])

    def test_unused_fact_refused(self):
        # every fact is printed under 'Sources:' in the description, so a quote used nowhere would be published out of
        # context (measured 2026-12-16: 5 of 33 scripts carried one)
        doc = copy.deepcopy(SUN)
        doc["facts"].append(dict(doc["facts"][0], id="spare"))
        self.assertTrue(any(p.startswith("FACT_UNUSED:fact[spare]") for p in run(doc)[1]))

    def test_fact_used_only_in_description_passes(self):
        doc = copy.deepcopy(SUN)
        f = doc["facts"][0]
        doc["facts"].append(dict(f, id="spare"))
        clause = f["quote"].split(",")[0].rstrip(".")
        doc["description"] = doc["description"].rstrip() + " {q:spare|" + clause + "}."
        probs = [p for p in run(doc)[1] if "spare" in p]
        self.assertEqual(probs, [])

    def test_body_class_does_not_drop_the_page(self):  # measured 2026-12-04: 0 blocks on the NASA facts page
        self.assertGreaterEqual(len(PAGES[FACTS_URL].blocks), 2)

    def test_quote_must_be_whole_sentences(self):
        doc = copy.deepcopy(SUN)
        doc["facts"][2]["quote"] = ("Scientists calculated that such high levels of ionization would require coronal "
                                    "temperatures around 2 million degrees Fahrenheit — nearly 200 times hotter than "
                                    "the surface.")
        self.assertTrue(any(p.startswith("QUOTE_NOT_ON_PAGE:fact[green]") for p in run(doc)[1]))

    def test_no_nfkc_or_casefold_matching(self):
        pairs = [("The ring is 10 mm wide.", "The ring is 10 Mm wide."), ("It uses 5 mW of power.", "It uses 5 MW of power."),
                 ("It is 1 mK cold.", "It is 1 MK cold."), ("It reaches 10⁶ K at most.", "It reaches 106 K at most."),
                 ("The pipe is 1½ inches wide.", "The pipe is 11⁄2 inches wide.")]
        for on_page, quoted in pairs:
            with self.subTest(quoted):
                url = "https://science.nasa.gov/probe/"
                pages = dict(PAGES)
                pages[url] = make_page(url, page_html([on_page]))
                doc = copy.deepcopy(SUN)
                doc["facts"].append({"id": "probe", "quote": quoted, "source_url": url})
                self.assertTrue(any(p.startswith("QUOTE_NOT_ON_PAGE:fact[probe]") for p in run(doc, pages=pages)[1]))

    def test_superscripts_cannot_be_quoted(self):
        url = "https://science.nasa.gov/probe/"
        pages = dict(PAGES)
        pages[url] = make_page(url, page_html([], "<p>The core reaches 10<sup>7</sup> kelvin.</p>"))
        doc = copy.deepcopy(SUN)
        doc["facts"].append({"id": "probe", "quote": "The core reaches 107 kelvin.", "source_url": url})
        probs = run(doc, pages=pages)[1]
        self.assertTrue(any(p.startswith(("QUOTE_NOT_ON_PAGE:fact[probe]", "QUOTE_SUPSUB:fact[probe]")) for p in probs),
                        probs)

    def _probe(self, html_p: str, quote: str) -> list[str]:
        url = "https://science.nasa.gov/probe/"
        pages = dict(PAGES)
        pages[url] = make_page(url, page_html([], html_p))
        doc = copy.deepcopy(SUN)
        doc["facts"].append({"id": "probe", "quote": quote, "source_url": url})
        return [p for p in run(doc, pages=pages)[1] if "probe" in p and not p.startswith("FACT_UNUSED")]

    def test_a_power_of_ten_is_quotable_as_written(self):
        # a <sup> of digits is the page's power of ten: it reads as 10⁻³³, never as "10-33" (measured 2026-12-18: the
        # NED Planck essay and every arXiv formula were unquotable, so no Planck figure could reach a script)
        self.assertEqual(self._probe("<p>The Planck length is around 10<sup>-33</sup> cm.</p>",
                                     "The Planck length is around 10⁻³³ cm."), [])

    def test_a_word_in_superscript_is_still_refused(self):
        probs = self._probe("<p>The star holds 2 M<sub>sun</sub> of gas.</p>", "The star holds 2 Msun of gas.")
        self.assertTrue(any(p.startswith(("QUOTE_NOT_ON_PAGE", "QUOTE_SUPSUB")) for p in probs), probs)

    def test_a_formula_is_read_once_with_its_power(self):
        # arXiv HTML: the rendered MathML plus a hidden LaTeX annotation read as "1.62×10−351.62\times 10^{-35}"
        raw = ("<html><body><p>It is approximately <math><semantics><mrow><mn>1.62</mn><mo>×</mo><msup><mn>10</mn>"
               "<mrow><mo>−</mo><mn>35</mn></mrow></msup></mrow><annotation encoding='application/x-tex'>"
               "1.62\\times 10^{-35}</annotation></semantics></math> m in SI units.</p></body></html>")
        self.assertEqual([b.text for b in sources.extract_blocks(raw, "text/html")],
                         ["It is approximately 1.62×10⁻³⁵ m in SI units."])

    def test_bls_series_pages_are_not_facts(self):
        for url in ("https://data.bls.gov/timeseries/APU0000708111", "https://beta.bls.gov/dataViewer/view/x",
                    "https://www.bls.gov/x/SurveyOutputServlet?series_id=APU0000708111",
                    "https://www.bls.gov/data/APU0000708111/"):
            with self.subTest(url):
                self.assertTrue(any(p.startswith("FACT_IS_BLS_SERIES") for p in sources.url_problems("f", url, ["bls.gov"])))
        self.assertEqual(sources.url_problems("f", "https://www.bls.gov/cpi/", ["bls.gov"]), [])

    def test_url_forms(self):
        self.assertTrue(sources.url_problems("f", "http://science.nasa.gov/sun/", ["nasa.gov"])[0].startswith("SOURCE_NOT_HTTPS"))
        self.assertTrue(sources.url_problems("f", "https://science.nasa.gov/sun/#x", ["nasa.gov"])[0]
                        .startswith("SOURCE_URL_FRAGMENT"))
        self.assertTrue(sources.url_problems("f", "https://nasa.gov.evil.com/", ["nasa.gov"])[0]
                        .startswith("SOURCE_DOMAIN_NOT_ALLOWED"))

    def test_unfetched_page_refused(self):
        pages = {u: p for u, p in PAGES.items() if u != ERS}
        self.assertTrue(any(p.startswith("SOURCE_NOT_FETCHED:") for p in run(EGGS, pages=pages)[1]))

    def test_a_page_with_no_prose_is_unreadable_not_a_missing_quote(self):
        pages = dict(PAGES)
        pages[ERS] = dataclasses.replace(PAGES[ERS], blocks=[])  # a bot wall served instead of the article
        probs = run(EGGS, pages=pages)[1]
        self.assertTrue(any(p.startswith("SOURCE_NO_TEXT:") for p in probs), probs)
        self.assertFalse(any(p.startswith("QUOTE_NOT_ON_PAGE:") for p in probs))

    def test_a_chrome_looking_wrapper_does_not_drop_the_main_text(self):
        # arXiv abstract pages: <div class="flex-wrap-footer"> wraps <main> and the abstract
        raw = ('<html><body><div class="flex-wrap-footer"><nav><p>Menu item.</p></nav><main><div>'
               '<blockquote class="abstract">Adinkras are graphs. They carry codes.</blockquote>'
               '<div class="share"><p>Share this.</p></div></div></main><footer><p>Footer text.</p></footer>'
               '</div></body></html>')
        texts = [b.text for b in sources.extract_blocks(raw, "text/html")]
        self.assertEqual(texts, ["Adinkras are graphs. They carry codes."])

    def test_a_citation_marker_after_the_full_stop_ends_the_sentence(self):
        # ar5iv 1606.09442 (2026-12-19): "...textbooks.[14] In short, when the apparatus/observer acquires ..."
        text = ("Treatments can be found in textbooks.[14] In short, when the observer acquires information the "
                "pattern disappears. Others agree.[2, 3] Yes. See refs.[4–6] The end.")
        self.assertEqual(sources.split_sentences(text),
                         ["Treatments can be found in textbooks.[14]",
                          "In short, when the observer acquires information the pattern disappears.",
                          "Others agree.[2, 3]", "Yes.", "See refs.[4–6]", "The end."])
        blocks = sources.extract_blocks(text, "text/plain")
        self.assertIsNotNone(sources.find_quote(
            blocks, "In short, when the observer acquires information the pattern disappears."))

    def test_big_page_is_linear(self):
        para = "The corona is hot, and it stays hot. " * 40
        raw = page_html([para] * 140)  # ~200 KB
        t = time.perf_counter()
        blocks = sources.extract_blocks(raw, "text/html")
        sources.find_quote(blocks, "Nothing like this sentence is on the page.")
        self.assertLess(time.perf_counter() - t, 1.0)
        self.assertGreater(len(raw), 190_000)

    def test_huge_digit_runs_do_not_crash(self):
        doc = edit(EGGS, "beat", 2, "Eggs " + "9" * 1100 + " cost more.")  # just under the raw 1200 cap
        t = time.perf_counter()
        self.assertTrue(any(p.startswith("FREE_CHAR:") for p in run(doc)[1]))
        self.assertLess(time.perf_counter() - t, 1.0)
        with tempfile.TemporaryDirectory() as d:  # over the cap: a schema problem, not a traceback
            p = Path(d) / "s.json"
            p.write_text(json.dumps(edit(EGGS, "beat", 2, "Eggs " + "9" * 5000 + " cost more.")), encoding="utf-8")
            s, _, probs = load_script(p)
            self.assertIsNone(s)
            self.assertTrue(probs[0].startswith("SCRIPT_SCHEMA"), probs)


class DrawnSubsetOfProven(unittest.TestCase):
    """G5: every digit-bearing string any frame draws is a proven one. Runs the real chart code (frames go to a sink,
    not ffmpeg) for every beat of the golden eggs script, then shows the check catches a tween value."""

    def setUp(self):
        from studio import charts

        class Sink:
            def __init__(self):
                self.stdin = self

            def write(self, b):
                pass

        self.charts = charts
        self._pipe, self._finish = charts._pipe, charts._finish
        charts._pipe = lambda out: Sink()
        charts._finish = lambda proc, out: None
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.charts._pipe, self.charts._finish = self._pipe, self._finish
        self.tmp.cleanup()

    def _draw_all(self):
        from studio import cli
        ex, probs = run(EGGS)
        self.assertEqual(probs, [])
        xs = ex.apply(Script.model_validate(EGGS))
        credit = "Data: U.S. Bureau of Labor Statistics; USDA ERS"
        out = []
        for i, b in enumerate(xs.beats, 1):
            v, seg = b.visual, Path(self.tmp.name) / f"s{i}.mp4"
            if v.type == "card":
                key = f"beat[{i}].card"
                groups = cli._spans(cli._number_groups(ex.surfaces[key], ex.slots_for(key)))
                rec, pts = self.charts.card(ex.display[key], 1.5, seg, credit, groups), []
            else:
                label = ex.display[f"beat[{i}].label"]
                if v.type == "line":
                    rec = self.charts.line(PTS, label, v.from_date, v.to_date, v.marks, 1.5, seg, credit)
                else:
                    fn = self.charts.counter if v.type == "counter" else self.charts.compare
                    rec = fn(PTS, label, v.from_date, v.to_date, 1.5, seg, credit, t_from=0.3, t_to=1.0)
                pts = PTS
            out.append((v, ex, i, pts, credit, rec))
        return out

    def test_golden_frames_draw_only_proven_strings(self):
        from studio import cli
        for v, ex, i, pts, credit, rec in self._draw_all():
            with self.subTest(beat=i, visual=v.type):
                seen, bad = cli.drawn_check(v, ex, i, pts, "currency", credit, rec)
                self.assertEqual(bad, [])
                if v.type != "card" or any(c.isdigit() for c in ex.surfaces[f"beat[{i}].card"]):
                    self.assertTrue(any(any(c.isdigit() for c in t) for t in seen), seen)  # a value was drawn

    def test_tween_or_tick_value_is_caught(self):
        from studio import cli
        for v, ex, i, pts, credit, rec in self._draw_all():
            with self.subTest(beat=i, visual=v.type):
                forged = {"frames": rec["frames"], "texts": rec["texts"] + [["$3.33"], ["$4.00", "2031"]]}
                _, bad = cli.drawn_check(v, ex, i, pts, "currency", credit, forged)
                self.assertEqual(sorted(set(bad)), ["$3.33", "$4.00", "2031"])


class CaptionGroups(unittest.TestCase):
    """Measured on the real eggs render (2026-12-04T015406Z): captions read '$1.20 IN JUNE' | '2019 TO $6.23' and
    '18% FROM MARCH' | '2025 TO APRIL' - a month split from its year, and a line pairing 2019 with $6.23. A month and
    the number after it are one unit; so are a value and the words right after it."""

    MONTHS = {m.lower() for m in ("January February March April May June July August September October November "
                                  "December").split()}

    def _lines(self, doc, key):
        from studio import assemble, cli
        ex, probs = run(doc)
        self.assertEqual(probs, [])
        toks, shows = ex.surfaces[key].split(), ex.display[key].split()
        groups = cli._number_groups(ex.surfaces[key], ex.slots_for(key))
        words = [{"word": t, "show": s, "start": i * 0.3, "end": i * 0.3 + 0.25, **({"g": groups[i]} if i in groups
                                                                                    else {})}
                 for i, (t, s) in enumerate(zip(toks, shows))]
        return [[w["word"] for w in ln] for ln in assemble.caption_lines(words)]

    def _month_year_together(self, lines):
        for a, b in zip(lines, lines[1:]):
            last = a[-1].strip(".,;:").split("-")[-1].lower()
            self.assertFalse(last in self.MONTHS and any(c.isdigit() for c in b[0]), (a, b))

    def test_month_never_split_from_its_year(self):
        cases = [(EGGS, "beat[1].text", None), (edit(EGGS, "beat", 6, "The egg shelf price went {d:month.pct}."),
                                                 "beat[6].text", None), (EGGS, "beat[3].text", None)]
        for doc, key, _ in cases:
            with self.subTest(key):
                lines = self._lines(doc, key)
                self._month_year_together(lines)
                for ln in lines:  # no line starts with a bare year that belongs to the month before it
                    self.assertFalse(len(ln) > 1 and ln[0].strip(".,").isdigit() and len(ln[0].strip(".,")) == 4
                                     and any(c.isdigit() for c in ln[-1]) and ln[0] != ln[-1], lines)


class Guards(unittest.TestCase):
    def test_braces_never_reach_a_renderer(self):
        with self.assertRaises(ExpansionGuard):
            guard("Eggs hit {d:jump.to}")
        guard("Eggs hit $6.23 a dozen in March 2025")
        from studio import assemble
        with tempfile.TemporaryDirectory() as d, self.assertRaises(ExpansionGuard):
            assemble.build_ass([{"word": "{q:x|y}", "start": 0.0, "end": 0.3}], "HOOK", 1.0, Path(d) / "c.ass")

    def test_v1_script_is_a_problem_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            v1 = copy.deepcopy(SUN)
            v1["schema_version"] = "studio.script.v1"
            v1["facts"] = [{"claim": "x", "source_url": FACTS_URL}]
            p.write_text(json.dumps(v1), encoding="utf-8")
            s, sha, probs = load_script(p)
            self.assertIsNone(s)
            self.assertTrue(probs and probs[0].startswith("SCRIPT_SCHEMA"), probs)
            p.write_text("{not json", encoding="utf-8")
            s, sha, probs = load_script(p)
            self.assertIsNone(s)
            self.assertTrue(probs)

    def test_fmt_matches_the_gate(self):  # C34: one formatter for spoken, drawn and published values
        self.assertEqual(fmt(6.225, "currency"), "$6.23")
        self.assertEqual(fmt(1.2, "currency"), "$1.20")
        self.assertEqual(fmt(313.0485, "index"), "313.0")


if __name__ == "__main__":
    unittest.main()
