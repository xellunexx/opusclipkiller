"""Whole-sentence Shorts, task 2 (2026-12-16): caption lines break at phrases.

Measured reason: the planet render showed "NEEDS LIGHT, A" / "DOT DIMMING A" / "STAR." because caption_lines filled
3 words and broke only at a full stop. Now a line also ends after a comma, semicolon, colon or dash, and a line never
ends on a small joining word ("a", "the", "of"...): that word starts the next line.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_studio_caption_phrases -v
"""

from __future__ import annotations

import unittest

from studio import assemble


def words(text: str, groups: dict[int, int] | None = None) -> list[dict]:
    out = []
    for k, t in enumerate(text.split()):
        w = {"word": t, "start": 0.15 * k, "end": 0.15 * k + 0.12}
        if groups and k in groups:
            w["g"] = groups[k]
        out.append(w)
    return out


def lines(ws, **kw):
    return [" ".join(w["word"] for w in line) for line in assemble.caption_lines(ws, **kw)]


PLANET = "You'd think a planet hunt needs light, a dot dimming a star."


class CaptionPhrases(unittest.TestCase):
    def test_planet_sentence_lines(self):
        want = ["You'd think", "a planet hunt", "needs light,", "a dot dimming", "a star."]
        self.assertEqual(lines(words(PLANET)), want)
        self.assertEqual(lines(words(PLANET), sentence_break=True, single_line=True), want)

    def test_comma_ends_a_line(self):
        got = lines(words("Dead stars spin, the planet wobbles, and space rings."))
        for line in got:
            self.assertFalse(any(tok.endswith(",") for tok in line.split()[:-1]), got)

    def test_no_line_ends_on_a_joining_word_when_the_next_has_room(self):
        got = lines(words("It packs the mass of the Sun into a city."))
        for line in got[:-1]:
            self.assertNotIn(line.split()[-1].lower(), assemble.WEAK_LINE_END, got)

    def test_number_group_stays_whole(self):
        # "1.4 times the Sun's mass" is one evidence group (g=7): never split, even though it holds "the"
        ws = words("It holds 1.4 times the Sun's mass now.", groups={2: 7, 3: 7, 4: 7, 5: 7, 6: 7})
        got = assemble.caption_lines(ws)
        grouped = [line for line in got if any(w.get("g") == 7 for w in line)]
        self.assertEqual(len(grouped), 1)
        self.assertEqual(sum(1 for w in grouped[0] if w.get("g") == 7), 5)

    def test_a_joining_word_that_ends_a_sentence_stays_with_it(self):
        # review 2026-12-16: "is." / "from?" end a sentence; they never move onto the next sentence's line
        self.assertIn("what it is.", lines(words("Nobody knows what it is. Not yet."), sentence_break=True,
                                         single_line=True))
        got = lines(words("Where does it come from? Dust."), sentence_break=True, single_line=True)
        self.assertNotIn("from? Dust.", got)
        self.assertIn("Dust.", got)

    def test_kinetic_single_line_char_limit_still_holds(self):
        got = lines(words("A teaspoon of neutron star would weigh over a billion tons on Earth."), single_line=True)
        for line in got:
            if len(line.split()) > 1:
                self.assertLessEqual(len(line), assemble.CAPTION_KINETIC_MAX_CHARS, got)


if __name__ == "__main__":
    unittest.main()
