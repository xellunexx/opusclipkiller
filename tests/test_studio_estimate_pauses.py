"""The length estimate counts the pauses the 70 s voice keeps (measured 2026-12-16 on the pulsar take)."""
import unittest
from types import SimpleNamespace

from studio import script as S
from studio import voice as V

# The spoken text of mode_b-pulsar-city-heavier-than-sun-20261216T181650Z (Kokoro am_michael, speed 1.05):
# the real voice ran 77.43 s; the old estimate said 62.2 s because it counted no pauses inside a beat.
PULSAR = [
    ("hook", "This city-sized ball weighs more than our Sun. It is a dead star's core."),
    ("setup", "When a giant star dies, it collapses under its own weight, crushing its core and triggering a "
              "supernova explosion."),
    ("twist", "Only the core survives, a ball the size of a city, but with up to twice the mass of the sun squeezed "
              "inside."),
    ("mechanism", "So one sugar cube of neutron star material would weigh about 1 trillion kilograms."),
    ("escalation", "Then it spins, sweeping beams from its magnetic poles. If that beam sweeps over Earth, we see it as "
                   "a regular pulse of light."),
    ("escalation", "What drives those beams? An extreme magnetic field. In a typical neutron star, the magnetic field "
                   "is trillions of times that of the Earth's magnetic field."),
    ("climax", "What is stranger than that field? Its gravity. The pulsar is so dense its gravity warps nearby "
               "space-time."),
    ("payoff", "That warp lets NASA weigh a pulsar. A team found that J0030 is 1.4 times the Sun’s mass, about "
               "16.2 miles (26 kilometers) wide and has two or three oval hot spots."),
    ("payoff", "So pulsars test gravity and matter at their limits. Yet the states of matter at neutron stars' inner "
               "cores remains a mystery."),
    ("loop", "And it all fits inside a city."),
]


def script_of(beats, mode):
    bs = [SimpleNamespace(role=r, text=t) for r, t in beats]
    return SimpleNamespace(beats=bs, narration=" ".join(t for _, t in beats), duration_mode=mode)


class EstimatePauses(unittest.TestCase):
    def test_pulsar_take_is_estimated_within_the_error_band(self):
        est = S.total_estimated_seconds(script_of(PULSAR, "deep_70s"), S.pace(1.05, True))
        self.assertLess(abs(est - 77.43) / 77.43, S.EST_ERR, est)

    def test_beat_gaps_come_from_the_voice(self):
        sc = script_of(PULSAR, "deep_70s")
        speech = S.estimate_seconds(sc.narration) * S.pace(1.05, True)
        gaps = sum(V.beat_gaps(len(PULSAR), 2, climax=6, deep_70s=True))
        self.assertAlmostEqual(S.total_estimated_seconds(sc, S.pace(1.05, True)),
                               speech * S.DEEP70S_PAUSE_FACTOR + gaps, places=6)

    def test_writing_score_length_uses_the_same_estimate(self):
        from studio import craft
        sc = script_of(PULSAR, "deep_70s")
        sc.hook_text, sc.title = "A city outweighs the Sun", "x"
        line = next(l for l in craft.script_score(sc, pace=S.pace(1.05, True))["lines"] if l["check"] == "length")
        self.assertIn(f"{S.total_estimated_seconds(sc, S.pace(1.05, True)):.1f}s", line["measured"])

    def test_standard_shorts_are_unchanged(self):
        sc = script_of(PULSAR[:6], "standard")
        self.assertAlmostEqual(S.total_estimated_seconds(sc, 0.9), S.estimate_seconds(sc.narration) * 0.9, places=6)


if __name__ == "__main__":
    unittest.main()
