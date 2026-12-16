"""Caption findings of the second adversarial review (2026-12-04): C41 overlapping caption events."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from studio import assemble, qc


def _events(ass: Path) -> list[tuple[float, float, str]]:
    def secs(ts: str) -> float:
        h, m, s = ts.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)

    out = []
    for line in ass.read_text(encoding="utf-8").splitlines():
        if line.startswith("Dialogue: 0,"):
            f = line.split(",", 9)
            out.append((secs(f[1]), secs(f[2]), f[9]))
    return out


class NoOverlap(unittest.TestCase):
    def test_dropped_dash_with_gapless_timings_never_overlaps(self):  # C41
        script = SimpleNamespace(beats=[SimpleNamespace(text="In June 2019 eggs cost $1.20 — a record.")])
        heard = ["In", "June", "2019", "eggs", "cost", "$1.20", "a", "record."]  # the dash is not transcribed
        asr = [{"word": w, "start": round(i * 0.3, 3), "end": round((i + 1) * 0.3, 3)} for i, w in enumerate(heard)]
        words = assemble.align_words(script, asr)
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / "c.ass"
            assemble.build_ass(words, "HOOK", 1.0, ass)
            ev = _events(ass)
        for (s0, e0, t0), (s1, e1, t1) in zip(ev, ev[1:]):
            self.assertLessEqual(e0, s1 + 1e-9, (t0, t1))
            self.assertGreater(e0, s0, t0)
        self.assertTrue(any("RECORD" in t for _, _, t in ev))

    def test_every_word_still_highlighted_when_it_has_time(self):
        words = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate("a b c d e f".split())]
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / "c.ass"
            assemble.build_ass(words, "HOOK", 1.0, ass)
            self.assertEqual(qc.burned_words(ass), [w.upper() for w in "a b c d e f".split()])


class NoBracketHalves(unittest.TestCase):
    def test_brackets_never_reach_the_screen(self):
        # 2026-12-04 neutron-star render: the NASA quote "(or 1 billion tons)" was split into 3-word caption lines, so
        # viewers read "(OR" on one line and "1 BILLION TONS)" on the next. Brackets are dropped from what is drawn;
        # the words, their order and the highlight per word stay.
        toks = "about 1 trillion kilograms (or 1 billion tons) on Earth [roughly]".split()
        words = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate(toks)]
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / "c.ass"
            assemble.build_ass(words, "HOOK", 1.0, ass)
            texts = [t for _, _, t in _events(ass)]
            burned = qc.burned_words(ass)
        self.assertFalse([t for t in texts if any(c in t for c in "()[]")], texts)
        self.assertEqual(burned, [w.upper().strip("()[]") for w in toks])


if __name__ == "__main__":
    unittest.main()
