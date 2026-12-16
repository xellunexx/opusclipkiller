"""Unit tests for mode_b pillar rotation, anti-clone guard, and TTS number expansion."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.tts import expand_numbers_for_tts  # noqa: E402
from scripts.tts import expand_numbers_for_tts  # noqa: E402
from studio import diversity, voice  # noqa: E402
from studio.ledger import Ledger, utc_now  # noqa: E402


class _FakeLadder:
    def __init__(self, rungs):
        self.rungs = rungs


class _FakeScript:
    def __init__(self, topic_key: str, rungs: list[dict]):
        self.topic_key = topic_key
        self.ladder = _FakeLadder(rungs)
        self._doc = {"topic_key": topic_key, "ladder": {"rungs": rungs}}

    def model_dump(self, mode: str = "json"):
        return self._doc


def _record_uploaded_ladder(ledger: Ledger, base_dir: Path, render_id: str, topic_key: str,
                           rungs: list[dict], claimed_at: str) -> None:
    folder = base_dir / render_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "script.json").write_text(json.dumps({
        "topic_key": topic_key,
        "title": topic_key.replace("-", " "),
        "ladder": {"rungs": rungs},
        "beats": [],
    }), encoding="utf-8")
    video = folder / f"{topic_key}.mp4"
    video.write_bytes(b"00")
    ledger.record_render({
        "render_id": render_id,
        "channel": "mode_b",
        "topic_key": topic_key,
        "script_sha256": "0" * 64,
        "video_path": str(video),
        "video_sha256": "0" * 64,
        "receipt_json": {},
        "qc_json": {},
        "status": "QC_PASSED",
        "created_at": claimed_at,
    })
    with ledger.connect(immediate=True) as con:
        con.execute(
            "INSERT INTO uploads(upload_id, render_id, channel, status, claim_owner, claimed_at) VALUES(?,?,?,?,?,?)",
            (f"up-{render_id}", render_id, "mode_b", "PUBLIC_MANUAL", "test", claimed_at),
        )


class DiversityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.ledger = Ledger(self.base / "l.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_recommend_next_theme_rotates_away_from_recent_pillars(self):
        _record_uploaded_ladder(
            self.ledger, self.base, "r-earth", "zoom-out-earth-to-galaxy-scale",
            [{"id": "earth", "kind": "body", "label": "Earth"},
             {"id": "jupiter", "kind": "body", "label": "Jupiter"},
             {"id": "sun", "kind": "body", "label": "The Sun"}],
            "2026-12-14T23:00:00+00:00",
        )
        _record_uploaded_ladder(
            self.ledger, self.base, "r-sun", "sun-magnetic-field-twists-until-it-snaps",
            [],
            "2026-12-14T22:00:00+00:00",
        )
        rec = diversity.recommend_next_theme(self.ledger, "mode_b")
        self.assertNotIn(rec["recommended_pillar"], rec["recent_pillars"])
        self.assertEqual(rec["banned_opening_entity"], "earth")
        self.assertEqual(rec["recommended_pillar"], "black_holes_gravity")

    def test_clone_ladder_rejected_while_fresh_pillar_passes(self):
        _record_uploaded_ladder(
            self.ledger, self.base, "r-earth", "zoom-out-earth-to-galaxy-scale",
            [{"id": "earth", "kind": "body", "label": "Earth"},
             {"id": "jupiter", "kind": "body", "label": "Jupiter"},
             {"id": "sun", "kind": "body", "label": "The Sun"},
             {"id": "earth_orbit", "kind": "orbit", "label": "Earth's orbit"}],
            utc_now(),
        )
        clone = _FakeScript("jupiter-storm-earth-scale", [
            {"id": "earth", "kind": "body", "label": "Earth"},
            {"id": "jupiter", "kind": "body", "label": "Jupiter"},
            {"id": "sun", "kind": "body", "label": "Our Sun"},
            {"id": "jup_orbit", "kind": "orbit", "label": "Jupiter's orbit"},
        ])
        probs = diversity.check_diversity(clone, self.ledger, "mode_b")
        self.assertTrue(any("CLONE_OPENING_RUNG" in p for p in probs))
        self.assertTrue(any("CLONE_LADDER_CAST" in p for p in probs))

        fresh = _FakeScript("dead-star-to-black-hole-scale", [
            {"id": "neutron", "kind": "body", "label": "Neutron Star"},
            {"id": "sgr_a", "kind": "body", "label": "Sagittarius A*"},
            {"id": "ly", "kind": "ruler", "label": "One Light-Year"},
            {"id": "m87", "kind": "star", "label": "Messier 87"},
            {"id": "qso", "kind": "star", "label": "QSO J0313-1806"},
        ])
        self.assertEqual(diversity.check_diversity(fresh, self.ledger, "mode_b"), [])

    def test_full_channel_archive_blocks_reused_quotes_and_old_footage_subjects_beyond_2_video_window(self):
        # Record an older non-ladder upload (#5 back in history) + a manual YouTube upload in channel_archive
        folder = self.base / "r-old-flare"
        folder.mkdir(parents=True, exist_ok=True)
        old_quote = "In just minutes, a flare on the Sun can release enough energy to power the whole world for 20,000 years."
        (folder / "script.json").write_text(json.dumps({
            "topic_key": "solar-flare-magnetic-snap",
            "title": "Solar Flares Hide a Giant Snap",
            "beats": [{"text": f"{{q:p|{old_quote}}}"}, {"text": "Twisted magnetic fields snap and reconnect."}],
            "facts": [{"id": "p", "quote": old_quote, "source_url": "https://science.nasa.gov/sun/facts/"}],
        }), encoding="utf-8")
        vid_p = folder / "flare.mp4"
        vid_p.write_bytes(b"00")
        self.ledger.record_render({
            "render_id": "r-old-flare", "channel": "mode_b", "topic_key": "solar-flare-magnetic-snap",
            "script_sha256": "0" * 64, "video_path": str(vid_p), "video_sha256": "0" * 64,
            "receipt_json": {}, "qc_json": {}, "status": "QC_PASSED", "created_at": "2026-12-09T06:00:00+00:00",
        })
        with self.ledger.connect(immediate=True) as con:
            con.execute(
                "INSERT INTO uploads(upload_id, render_id, channel, status, video_id, claim_owner, claimed_at) VALUES(?,?,?,?,?,?,?)",
                ("up-flare", "r-old-flare", "mode_b", "PUBLIC_MANUAL", "l8LWu_8ww0w", "test", "2026-12-09T06:00:00+00:00"),
            )
        # Add 3 newer unrelated uploads so 2-video pillar cooldown alone would forget `r-old-flare`
        for idx, tk in enumerate(("hurricane-coriolis-spin", "moon-tidal-locking", "black-hole-horizon"), 1):
            _record_uploaded_ladder(self.ledger, self.base, f"r-mid-{idx}", tk, [], f"2026-12-1{idx}T00:00:00+00:00")

        # Also sync a manual YouTube upload that was never in `uploads`
        self.ledger.upsert_channel_archive_items("mode_b", [{
            "video_id": "DwG3peWma6c",
            "title": "voyager 1 light day wall #nasa #space",
            "description": "Voyager stopped sending data but kept sending a radio tone.",
        }])

        class _FootageDoc:
            def __init__(self, doc):
                self.topic_key = doc["topic_key"]
                self.ladder = None
                self._doc = doc
            def model_dump(self, mode="json"):
                return self._doc

        # 1) Rehashed solar flare + reused quote script is rejected even 4 uploads later
        rehash = _FootageDoc({
            "topic_key": "solar-superstorm-magnetic-shield",
            "title": "Why Solar Flares Snap Toward Earth",
            "beats": [{"text": f"{{q:p|{old_quote}}}"}],
            "facts": [{"id": "p", "quote": old_quote, "source_url": "https://science.nasa.gov/sun/facts/"}],
        })
        probs = diversity.check_diversity(rehash, self.ledger, "mode_b")
        self.assertTrue(any("ARCHIVE_FACT_QUOTE_REUSED" in p for p in probs), probs)
        self.assertTrue(any("ARCHIVE_SUBJECT_ALREADY_COVERED" in p for p in probs), probs)

        # 2) Radar/topic candidate matching the manual YouTube upload `DwG3peWma6c` is detected as covered
        cov = diversity.is_candidate_covered(
            "How Voyager 1 became the first spacecraft to reach one light-day",
            "Voyager 1 radio signal delay across interstellar space",
            self.ledger,
            "mode_b",
        )
        self.assertIsNotNone(cov)
        self.assertEqual(cov["video_id"], "DwG3peWma6c")

        # 3) Completely unrelated Titan prebiotic chemistry discovery passes cleanly
        unrelated = _FootageDoc({
            "topic_key": "titan-hydrocarbon-amino-acids",
            "title": "How Frozen Methane Lakes Build Prebiotic Molecules on Titan",
            "beats": [{"text": "Beneath orange nitrogen haze, liquid methane rain carves icy riverbeds across Titan."}],
            "facts": [{"id": "t1", "quote": "Titan is the only world besides Earth with standing liquid lakes on its surface.", "source_url": "https://science.nasa.gov/saturn/moons/titan/"}],
        })
        self.assertEqual(diversity.check_diversity(unrelated, self.ledger, "mode_b"), [])


class ArchiveSubjectGenericWordsTests(unittest.TestCase):
    """2026-12-16: 'solar' (-> sun) + 'coronal' (-> corona) made a CME-hits-Earth Short 'the same subject' as the
    corona-heating Short f5maPLp4XdI. A shared sun/star/planet word says where, not what happens."""

    CORONA = {"topic_key": "sun-corona-hotter-than-surface", "title": "Why Is the Sun's Corona Hotter Than Its Surface?",
              "lead": "The surface of the Sun is about ten thousand degrees. Its corona, the thin outer layer, "
                      "burns at millions of degrees. Nobody fully knows what heats it."}

    def corpus(self):
        head = f"{self.CORONA['topic_key'].replace('-', ' ')} {self.CORONA['title']}"
        return [{"video_id": "f5maPLp4XdI", "topic_key": self.CORONA["topic_key"], "title": self.CORONA["title"],
                 "headline_stems": diversity.subject_stems(head),
                 "subject_stems": diversity.subject_stems(f"{head} {self.CORONA['lead']}")}]

    def match(self, topic_key, title, lead):
        head = f"{topic_key.replace('-', ' ')} {title}"
        return diversity.archive_subject_match(f"{head} {lead}", self.corpus(), headline_only=head)

    def test_a_cme_short_is_not_the_corona_heating_short(self):
        self.assertIsNone(self.match(
            "carrington-class-coronal-mass-ejection", "Who Outran the Solar Wind?",
            "Which silent solar storm crosses space to shake the wires under your city? The obvious suspect is the "
            "solar wind, the steady breeze the sun blows past our planet every day. Yet the wind cannot be pushing, "
            "because these CMEs can travel faster than the background solar wind."))

    def test_a_second_corona_heating_short_is_still_caught(self):
        got = self.match("solar-corona-heat-mystery", "Why the Sun's Corona Is Hotter Than Its Surface",
                         "The corona above the Sun burns hotter than the surface below it. Millions of degrees.")
        self.assertIsNotNone(got)
        self.assertEqual(got["video_id"], "f5maPLp4XdI")


class TtsNumberExpansionTests(unittest.TestCase):
    def test_expand_numbers_for_tts(self):
        self.assertEqual(
            expand_numbers_for_tts("Your world: 12,756 kilometers."),
            "Your world: twelve thousand seven hundred fifty-six kilometers.",
        )
        self.assertEqual(
            expand_numbers_for_tts("Light travels 9.5 trillion kilometers past M87 and TON 618."),
            "Light travels nine point five trillion kilometers past M87 and TON 618.",
        )
        self.assertEqual(
            expand_numbers_for_tts("Only 20 kilometers wide, yet 26,000 light-years away."),
            "Only twenty kilometers wide, yet twenty-six thousand light-years away.",
        )

    def test_spoken_word_count_matches_expanded_numbers(self):
        text = "Horizon 12.5 million, plasma 156 million, span 24,000 light-years."
        # 12.5 -> three, 156 -> four, 24,000 -> three -> 17 total spoken tokens
        self.assertEqual(voice.spoken_word_count(text), 17)


if __name__ == "__main__":
    unittest.main()
