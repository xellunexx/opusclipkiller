"""Caption, chart and `studio series` tests carried over from the v2 test modules (test_studio_evidence /
test_studio_hardening, removed with evidence gate v3): the mechanisms they test did not change, only the script
schema they were built on (now studio.script.v2 from the golden eggs script)."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from studio import assemble
from studio.script import Script

FIX = Path(__file__).parent / "fixtures"
EGGS = json.loads((FIX / "eggs_v3.json").read_text(encoding="utf-8"))
PTS = [tuple(p) for p in json.loads((FIX / "APU0000708111.json").read_text(encoding="utf-8"))["points"]]
SID = "APU0000708111"
PLAIN = ["Then the hens got sick.", "Here is the whole path.", "And that is the story."]


def mk(beat1: str = "Eggs got expensive.", **beat_edits) -> Script:
    """A 4-beat v2 script: the golden's first four beats with plain narration (no placeholders: align_words and the
    caption builder receive the EXPANDED text in a real render)."""
    d = copy.deepcopy(EGGS)
    d["beats"] = d["beats"][:4]
    d["beats"][3]["visual"]["marks"] = []
    for b, t in zip(d["beats"], [beat1, *PLAIN]):
        b["text"] = t
    for k, v in beat_edits.items():
        d["beats"][int(k[1:]) - 1]["visual"].update(v)
    return Script.model_validate(d)


class CaptionAlignment(unittest.TestCase):
    def _asr(self, tokens, t0=0.0, step=0.4):
        return [{"word": w, "start": t0 + i * step, "end": t0 + i * step + 0.3} for i, w in enumerate(tokens)]

    def test_script_words_replace_misheard_words(self):
        s = mk("Bird flu forced farms to cull 50.7 million egg-laying hens.")
        asr = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate(
            ["Bird", "flew", "forced", "farms", "to", "call", "50", ".7", "million", "egg", "-laying", "hens."])]
        rest = [t for b in s.beats[1:] for t in b.text.split()]
        asr += [{"word": w, "start": 6 + i * 0.5, "end": 6 + i * 0.5 + 0.4} for i, w in enumerate(rest)]
        al = assemble.align_words(s, asr)
        self.assertEqual([w["word"] for w in al[:10]], s.beats[0].text.split())
        self.assertTrue(all(al[i]["start"] <= al[i + 1]["start"] for i in range(len(al) - 1)))
        spans = assemble.beat_spans_aligned(s, al, 20.0)
        self.assertEqual(len(spans), 4)
        self.assertAlmostEqual(spans[1][0], 6.0)

    def test_recognizer_drops_and_adds_tokens(self):
        s = mk("Eggs rose from $1.20 in June 2019 to $6.23 a dozen in March 2025 — a record.")
        toks = [t for b in s.beats for t in b.text.split()]
        dropped = [t for t in toks if t not in ("—", "the")]          # 'delete': script-only tokens
        added = toks[:5] + ["uh"] + toks[5:7] + ["percent"] + toks[7:]  # 'insert': recognizer-only tokens
        for asr in (self._asr(dropped), self._asr(added)):
            al = assemble.align_words(s, asr)
            self.assertEqual([w["word"] for w in al], toks)
            self.assertTrue(all(al[i]["start"] <= al[i + 1]["start"] for i in range(len(al) - 1)))
            self.assertEqual(len(assemble.beat_spans_aligned(s, al, 30.0)), 4)

    def test_no_padding_shift(self):
        s = mk("Why?")
        toks = [t for b in s.beats for t in b.text.split()]
        al = [{"word": t, "start": i * 0.38, "end": i * 0.38 + 0.3} for i, t in enumerate(toks)]
        spans = assemble.beat_spans_aligned(s, al, 20.0)
        self.assertAlmostEqual(spans[1][0], al[1]["start"])  # beat 2's picture starts with its first word

    def test_caption_lines_stay_two_rows(self):
        words = [{"word": w, "start": i * 0.2, "end": i * 0.2 + 0.19}
                 for i, w in enumerate(["Transportation", "infrastructure", "unemployment", "eggs", "cost", "more"])]
        lines = assemble.caption_lines(words)
        for line in lines:
            if len(line) == 3:
                self.assertLessEqual(len(" ".join(w["word"] for w in line)), assemble.CAPTION_MAX_CHARS)
        self.assertEqual([w["word"] for w in lines[0]], ["Transportation", "infrastructure"])

    def test_blank_text_rejected(self):  # rebuilt from a valid v2 dict with exactly one bad field
        mk()  # the base is valid
        with self.assertRaises(ValidationError):
            mk(b2={"text": "   "})
        with self.assertRaises(ValidationError):
            mk("   ")


class ChartLayoutGate(unittest.TestCase):
    def test_detects_off_frame_caption_band_and_overlap(self):
        import matplotlib.pyplot as plt

        from studio import charts
        fig = charts._fig()
        fig.text(0.5, charts.fy(520), "SHELF PRICE, ONE MONTH LATER", ha="center", fontsize=60, family=charts.HEAVY)
        fig.text(0.5, charts.fy(1300), "IN THE CAPTION BAND", ha="center", fontsize=30)
        fig.text(0.5, charts.fy(700), "A", fontsize=40)
        fig.text(0.505, charts.fy(700), "B", fontsize=40)
        probs, _ = charts.frame_check(fig)
        plt.close(fig)
        self.assertTrue(any(p.startswith("OFF_FRAME") for p in probs), probs)
        self.assertTrue(any(p.startswith("IN_CAPTION_BAND") for p in probs), probs)
        self.assertTrue(any(p.startswith("OVERLAP") for p in probs), probs)


class Charts(unittest.TestCase):
    """Landing frame, text on the line, every frame checked."""

    def setUp(self):
        from studio import charts
        self.charts = charts
        self.frames = []
        test = self

        class Sink:
            def __init__(self):
                self.stdin = self

            def write(self, b):
                test.frames.append(len(b))

        self._pipe, self._finish = charts._pipe, charts._finish
        charts._pipe = lambda out: Sink()
        charts._finish = lambda proc, out: None

    def tearDown(self):
        self.charts._pipe, self.charts._finish = self._pipe, self._finish

    def test_landing_frame_is_on_screen(self):
        self.assertEqual(self.charts._reveal_frames(60, 0.3, 2.0, 2.0, default_to=0.6)[1], 59)

    def test_text_on_line_detected(self):
        import matplotlib.pyplot as plt
        fig = self.charts._fig()
        ax = fig.add_axes([0.1, 0.4, 0.8, 0.2])
        ax.plot([0, 1], [0, 1], linewidth=7)
        ax.text(0.5, 0.5, "$6.20", fontsize=36)
        probs, _ = self.charts.frame_check(fig)
        plt.close(fig)
        self.assertTrue(any(p.startswith("TEXT_ON_LINE") for p in probs), probs)

    def test_flat_top_line_renders_clean_on_every_frame(self):
        pts = [(f"{2020 + k // 12}-{k % 12 + 1:02d}", 2 + min(k, 14) * 0.3) for k in range(25)]
        with tempfile.TemporaryDirectory() as d:
            self.charts.line(pts, "Eggs", pts[0][0], pts[-1][0], [], 2.0, Path(d) / "x.mp4", "Data: test")
        self.assertEqual(len(self.frames), 60)  # every frame emitted (and each one gated)


class SeriesCommand(unittest.TestCase):
    """`studio series`: the writer reads the table row and the values exactly as the render formats them."""

    def _run(self, sid, since=None):
        import argparse
        import contextlib
        import io
        from unittest import mock

        from studio import cli
        buf = io.StringIO()
        with mock.patch("studio.cli.Ledger"), mock.patch("studio.bls.fetch", return_value=PTS), \
                contextlib.redirect_stdout(buf):
            rc = cli.cmd_series(argparse.Namespace(id=sid, since=since))
        return rc, json.loads(buf.getvalue())

    def test_lists_row_and_formatted_points(self):
        rc, out = self._run(SID, "2025-03")
        self.assertEqual(rc, 0)
        self.assertEqual(out["points"][0], ["2025-03", "$6.23"])
        self.assertEqual(out["points"][-1], ["2026-10", "$2.32"])
        self.assertIn("eggs", out["row"]["nouns"])
        self.assertEqual(out["row"]["unit_phrase"], "a dozen")

    def test_series_outside_the_table_refused(self):
        rc, out = self._run("LNS14000000")
        self.assertEqual(rc, 2)
        self.assertTrue(out["problems"][0].startswith("SERIES_NOT_IN_TABLE"))


if __name__ == "__main__":
    unittest.main()
