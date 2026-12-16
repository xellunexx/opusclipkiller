"""Unit tests for the studio gates (no network, no GPU). Run: .venv\\Scripts\\python.exe -m unittest discover -s tests"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import assemble, config, rights  # noqa: E402
from studio.ledger import Ledger  # noqa: E402
from studio.script import Script, validate  # noqa: E402

GOOD_REC = {"nasa_id": "GSFC_X", "title": "Sun erupts with a solar flare", "media_type": "video", "center": "GSFC",
            "description": "Credit: NASA's Goddard Space Flight Center/SDO", "keywords": ["sun", "flare"]}


def rec(**kw):
    r = dict(GOOD_REC)
    r.update(kw)
    return r


def script_dict(**kw):
    words = "The sun just threw a flare bigger than our whole planet and nobody on Earth felt it at all"
    d = {
        "schema_version": "studio.script.v2", "channel": "mode_b", "topic_key": "sun-flare-test",
        "title": "The Sun Just Threw Something Bigger Than Earth", "hook_text": "BIGGER THAN EARTH",
        "beats": [{"text": words, "footage": "solar flare"} for _ in range(6)],  # ~32 s by the phoneme estimate
        "facts": [{"id": "flares", "quote": "Solar flares release energy in minutes.", "source_url": "https://science.nasa.gov/sun/"}],
        "description": "A short look at solar flares and why they do not hurt us on the ground.",
        "tags": ["sun"],
    }
    d.update(kw)
    return d


class RightsGate(unittest.TestCase):
    def test_clean_record_is_cleared(self):
        self.assertTrue(rights.assess_nasa_record(rec()).cleared)

    def test_missing_center_refused(self):
        v = rights.assess_nasa_record(rec(center=""))
        self.assertEqual((v.cleared, v.reason), (False, "NO_CENTER"))

    def test_jpl_center_requires_attribution_tier(self):
        v = rights.assess_nasa_record(rec(center="JPL"))
        self.assertTrue(v.cleared, v.reason)
        self.assertEqual(v.tier, "ATTRIBUTION_COMMERCIAL_OK")
        self.assertEqual(v.required_credit, "Credit: NASA/JPL-Caltech")

    def test_unknown_center_refused(self):
        v = rights.assess_nasa_record(rec(center="ZZZ_UNKNOWN"))
        self.assertEqual((v.cleared, v.reason), (False, "CENTER_NOT_ALLOWED:ZZZ_UNKNOWN"))

    def test_missing_id_refused(self):
        self.assertEqual(rights.assess_nasa_record(rec(nasa_id="")).reason, "MISSING_FIELD:nasa_id")

    def test_deny_cues(self):
        cases = {
            "copyright": rec(description="© 2020 Somebody"),
            "courtesy_non_nasa": rec(description="Video courtesy of SpaceX"),
            "partners": rec(keywords=["ESA", "sun"]),
            "logos": rec(title="NASA insignia animation"),
            "likeness": rec(title="Astronaut portrait session"),
            "university": rec(description="Credit: NASA/University of Arizona"),
        }
        for name, r in cases.items():
            with self.subTest(name):
                v = rights.assess_nasa_record(r)
                self.assertFalse(v.cleared, v.reason)
                self.assertTrue(v.reason.startswith("DENY_CUE:"), v.reason)

    def test_courtesy_of_nasa_allowed(self):
        self.assertTrue(rights.assess_nasa_record(rec(description="Courtesy of NASA Goddard")).cleared)

    def test_esa_word_boundary(self):
        # 'research' and 'mesa' contain 'esa' but are not the agency
        self.assertTrue(rights.assess_nasa_record(rec(description="Research from a mesa in Utah")).cleared)


class ScriptGate(unittest.TestCase):
    def test_good_script_passes(self):
        self.assertEqual(validate(Script.model_validate(script_dict()), expected_channel="mode_b"), [])

    def test_wrong_channel(self):
        probs = validate(Script.model_validate(script_dict()), expected_channel="original")
        self.assertTrue(any(p.startswith("CHANNEL_MISMATCH") for p in probs))

    def test_too_short(self):
        d = script_dict(beats=[{"text": "Short line here.", "footage": "sun"} for _ in range(4)])
        probs = validate(Script.model_validate(d), expected_channel="mode_b")
        self.assertTrue(any(p.startswith("NARRATION_LENGTH") for p in probs))

    def test_endorsement_refused(self):
        d = script_dict(description="Official NASA explainer about flares, really long enough.")
        probs = validate(Script.model_validate(d), expected_channel="mode_b")
        self.assertIn("ENDORSEMENT_LEXICON:official nasa", probs)

    def test_bad_topic_key_and_missing_fact_url(self):
        with self.assertRaises(Exception):
            Script.model_validate(script_dict(topic_key="Sun Flare"))
        with self.assertRaises(Exception):
            Script.model_validate(script_dict(facts=[{"id": "x", "quote": "no url given here", "source_url": "not a url"}]))

    def test_unknown_field_refused(self):
        with self.assertRaises(Exception):
            Script.model_validate(script_dict(extra_field=1))


class Timing(unittest.TestCase):
    def test_beat_spans_cover_audio_in_order(self):
        s = Script.model_validate(script_dict())
        words = [{"word": w, "start": i * 0.35, "end": i * 0.35 + 0.3}
                 for i, w in enumerate(" ".join(b.text for b in s.beats).split())]
        spans = assemble.beat_spans_aligned(s, words, audio_len=len(words) * 0.35)
        self.assertEqual(len(spans), len(s.beats))
        self.assertEqual(spans[0][0], 0.0)
        self.assertAlmostEqual(spans[-1][1], len(words) * 0.35 + assemble.TAIL_SEC)
        for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
            self.assertLessEqual(e1, s2 + 1e-9)
            self.assertLess(s2, e2)


class CaptionsAndShots(unittest.TestCase):
    def test_number_tokens_are_glued(self):
        words = [{"word": "about", "start": 0.0, "end": 0.3}, {"word": "10", "start": 0.3, "end": 0.5},
                 {"word": ",000", "start": 0.5, "end": 0.9}, {"word": "degrees.", "start": 0.9, "end": 1.3}]
        merged = assemble.merge_tokens(words)
        self.assertEqual([w["word"] for w in merged], ["about", "10,000", "degrees."])
        self.assertEqual(merged[1]["end"], 0.9)

    def test_caption_lines_max_three_and_gap_split(self):
        words = [{"word": f"w{i}", "start": i * 0.3, "end": i * 0.3 + 0.25} for i in range(7)]
        words[5] = {"word": "late", "start": 5.0, "end": 5.2}
        words[6] = {"word": "later", "start": 5.3, "end": 5.5}
        lines = assemble.caption_lines(words)
        self.assertTrue(all(len(line) <= 3 for line in lines))
        self.assertEqual([w["word"] for w in lines[-1]], ["late", "later"])

    def test_sub_shots_cap_length(self):
        shots = assemble.sub_shots((19.8, 32.28))
        self.assertEqual(len(shots), 6)  # 12.48 s at the 2.4 s limit (shorts v2 2026-12-13; was 4 at 4.0 s, 3 at 4.5 s)
        self.assertTrue(all(s <= assemble.MAX_SHOT_SEC + 1 / 30 for s in shots))
        # shots end on the frame of the absolute cut, so they sum to the span's frame-exact length
        self.assertAlmostEqual(sum(shots), (round(32.28 * 30) - round(19.8 * 30)) / 30, places=9)
        self.assertEqual(assemble.sub_shots((0.0, 2.0)), [2.0])  # shorts v2: under the 2.4 s limit (was 3.0 under 4.0)

    def test_frame_samples_cover_segment(self):
        from studio.footage import sample_times
        ts = sample_times(40.0, 8.7)
        self.assertGreaterEqual(len(ts), 7)
        self.assertTrue(40.0 <= ts[0] < ts[-1] <= 48.7)
        self.assertEqual(sample_times(0.0, 0.0), [0.0])


class LedgerAndConfig(unittest.TestCase):
    def test_halt_is_latched_until_resume(self):
        with tempfile.TemporaryDirectory() as d:
            led = Ledger(Path(d) / "l.sqlite3")
            led.halt("mode_b", "TEST")
            led.halt("mode_b", "SECOND")  # first reason kept
            self.assertEqual(led.get_halt("mode_b")["reason"], "TEST")
            self.assertTrue(led.resume("mode_b"))
            self.assertIsNone(led.get_halt("mode_b"))

    def test_pin_ids_unique_across_channels(self):
        with tempfile.TemporaryDirectory() as d:
            led = Ledger(Path(d) / "l.sqlite3")
            led.set_pin("original", "UC_A", "old", {})
            with self.assertRaises(Exception):
                led.set_pin("mode_b", "UC_A", "same id", {})

    def test_shared_vault_dir_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.yaml"
            ch = {"kind": "mode_b", "label": "x", "vault_dir": d, "theme": "t", "voice": "am_michael", "speed": 1.0,
                  "daily_cap": 1, "soak_hours": 6, "category_id": "28", "sources": [],
                  "source_domains": {"nasa.gov": "NASA"}}
            # the file must be valid except for the shared vault dir, so the refusal is for that reason
            config.Channel.model_validate(ch)
            p.write_text(json.dumps({"schema_version": "studio.channels.v1",
                                     "channels": {"a": ch, "b": dict(ch, kind="original")}}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "share vault_dir"):
                config.load_channels(p)

    def test_real_channels_file_loads(self):
        chans = config.load_channels()
        self.assertEqual(set(chans), {"mode_b", "original"})


if __name__ == "__main__":
    unittest.main()
