"""Chart findings of the second adversarial review (2026-12-04), on the real BLS egg series (tests/fixtures).

C34 rounding differs from the gate, C35 '$' pairs eaten by mathtext, C36 sub-cent y ticks, C38 value label
bound stricter than the layout gate, C39 mark tags collide, plus the per-frame record of drawn text that the
measured on-screen check reads."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from studio.script import Mark

PTS = [tuple(p) for p in json.loads((Path(__file__).parent / "fixtures" / "APU0000708111.json")
                                    .read_text(encoding="utf-8"))["points"]]


class _Charts(unittest.TestCase):
    def setUp(self):
        from studio import charts
        self.charts = charts

        class Sink:
            def __init__(self):
                self.stdin = self

            def write(self, b):
                pass

        self._pipe, self._finish = charts._pipe, charts._finish
        charts._pipe = lambda out: Sink()
        charts._finish = lambda proc, out: None
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "x.mp4"

    def tearDown(self):
        self.charts._pipe, self.charts._finish = self._pipe, self._finish
        self.tmp.cleanup()


class Rounding(_Charts):
    def test_half_cent_rounds_up_like_the_spoken_value(self):  # C34
        f = self.charts.fmt
        self.assertEqual(f(3.775, "currency"), "$3.78")
        self.assertEqual(f(2.005, "currency"), "$2.01")
        self.assertEqual(f(1.815, "currency"), "$1.82")
        self.assertEqual(f(1.625, "currency"), "$1.63")
        self.assertEqual(f(312.45, "index"), "312.5")
        self.assertEqual(f(6.227, "currency"), "$6.23")

    def test_counter_lands_on_the_half_up_value(self):  # C34 end to end
        drawn = self.charts.counter(PTS, "Eggs", "2025-03", "2025-06", 2.0, self.out, "Data: test")
        self.assertIn("$3.78", drawn["texts"][-1])
        self.assertNotIn("$3.77", drawn["texts"][-1])


class LiteralText(_Charts):
    def test_dollar_pairs_are_drawn_literally(self):  # C35
        import matplotlib.pyplot as plt
        fig = self.charts._fig()
        t = fig.text(0.5, 0.5, "$1.20 $6.23")
        self.assertFalse(t.get_parse_math())
        plt.close(fig)

    def test_card_records_its_literal_text(self):  # C35
        drawn = self.charts.card("$1.20 $6.23", 1.0, self.out, "Data: test")
        self.assertIn("$1.20 $6.23", drawn["texts"][-1])


class Ticks(_Charts):
    def test_line_draws_no_y_labels_only_real_points(self):  # C36: 1.404..1.414 used to print four '$1.41'
        for a, b in (("2017-03", "2017-05"), ("2019-06", "2025-03")):
            with self.subTest(f"{a}..{b}"):
                drawn = self.charts.line(PTS, "A dozen eggs", a, b, [], 2.0, self.out, "Data: test")
                real = {self.charts.fmt(v, "currency") for k, v in PTS if a <= k <= b}
                years = {y for _, y in self.charts.axis_years([k for k, _ in PTS if a <= k <= b])}
                shown = {t for frame in drawn["texts"] for t in frame if any(c.isdigit() for c in t)}
                money = {t for t in shown if t.startswith("$")}
                self.assertTrue(money, shown)  # the moving value label is drawn
                self.assertLessEqual(money, real)  # only real points of the range, never a tick value
                self.assertLessEqual(shown - money, years)  # the rest are the x-axis years


class Placement(_Charts):
    def test_value_label_bound_equals_the_gate(self):  # C38: 2023-01..2026-10 raised LayoutError on frame 49
        for dur in (3.0, 6.0):
            self.charts.line(PTS, "A dozen eggs", "2023-01", "2026-10", [], dur, self.out, "Data: test")

    def test_close_mark_tags_do_not_collide(self):  # C39
        self.charts.line(PTS, "A dozen eggs", "2017-01", "2026-10",
                         [Mark(date="2023-01", text="Bird flu"), Mark(date="2025-03", text="Record")], 3.0,
                         self.out, "Data: test")
        self.charts.line(PTS, "A dozen eggs", "2019-06", "2025-03",
                         [Mark(date="2020-04", text="Covid hoarding"), Mark(date="2023-01", text="Bird flu wave"),
                          Mark(date="2025-03", text="Record high")], 3.0, self.out, "Data: test")

    def test_impossible_tags_refused_before_any_voice(self):  # C39: preflight runs without frames
        from studio.charts import LayoutError
        marks = [Mark(date="2025-01", text="Bird flu wave peak"), Mark(date="2025-02", text="Record high price"),
                 Mark(date="2025-03", text="Another long tag")]
        with self.assertRaises(LayoutError):
            self.charts.line_preflight(PTS, "A dozen eggs", "2017-01", "2025-03", marks)


class DrawnRecord(_Charts):
    def test_every_frame_records_its_visible_text(self):
        drawn = self.charts.compare(PTS, "Shelf price", "2025-03", "2025-04", 2.0, self.out, "Data: test",
                                    t_from=0.5, t_to=1.5)
        self.assertEqual(len(drawn["texts"]), 60)
        self.assertNotIn("$5.12", drawn["texts"][0])
        self.assertIn("$5.12", drawn["texts"][-1])
        self.assertIn("$6.23", drawn["texts"][-1])


if __name__ == "__main__":
    unittest.main()
