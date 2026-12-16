"""mode_b picture and sound, after the review of the neutron-star render (2026-12-04):
1 fill the frame, 2 no long holds, 3 the picture matches the words, 4 show the idea (scale picture), 5 headroom.
Run: .venv\\Scripts\\python.exe -m unittest discover -s tests   (needs ffmpeg; no Ollama: the model is faked)"""

from __future__ import annotations

import copy
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from studio import assemble, footage, media, qc, scale, vision
from studio.script import Compare, Script, validate

FIX = Path(__file__).parent / "fixtures"


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=120)


def fake_model(*answers: dict):
    resps = []
    for a in answers:
        r = mock.Mock()
        r.raise_for_status = mock.Mock()
        r.json.return_value = {"message": {"content": json.dumps(a)}}
        resps.append(r)
    return mock.patch.object(vision.requests, "post", side_effect=resps)


# ---- 1. fill the frame ---------------------------------------------------------------------------------------------
class FillTheFrame(unittest.TestCase):
    def test_sharp_picture_covers_at_least_60_percent_for_any_source_shape(self):
        # measured before the change: 0.411 (16:9 footage zoomed 1.3x into a 790 px band)
        for kind, w, h in (("video", 1920, 1080), ("video", 1080, 1920), ("image", 3000, 2000)):
            with self.subTest(kind=kind, size=f"{w}x{h}"):
                self.assertGreaterEqual(media.sharp_coverage(kind, w, h), qc.MIN_SHARP_FRACTION)

    def test_the_fit_check_sees_the_band_as_shown(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "wide.mp4"
            ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=1", "-pix_fmt", "yuv420p", str(src))
            im = Image.open(io.BytesIO(media.grab_frame(str(src), 0.5, band=True)))
        self.assertEqual(im.width, 768)
        self.assertAlmostEqual(im.height / im.width, media.BAND_H / media.W, delta=0.01)


# ---- 2. no long holds ----------------------------------------------------------------------------------------------
class NoLongHolds(unittest.TestCase):
    def test_no_planned_shot_is_longer_than_the_limit(self):
        self.assertEqual(assemble.MAX_SHOT_SEC, 2.4)  # shorts v2 2026-12-13 (was 4.0)
        for span in ((0, 4.0), (0, 4.05), (3.0, 14.17), (25.13, 33.49)):
            with self.subTest(span=span):
                self.assertLessEqual(max(assemble.sub_shots(span)), assemble.MAX_SHOT_SEC + 1 / media.FPS)

    def test_holds_join_shots_that_look_the_same(self):
        spans = [[0, 4], [4, 8], [8, 12]]
        self.assertEqual(qc.visual_holds(spans, [True, False]), [8, 4])
        self.assertEqual(qc.visual_holds(spans, [False, False]), [4, 4, 4])

    def test_same_look(self):
        rng = np.random.default_rng(1)
        a = rng.integers(0, 255, (100, 192, 3)).astype(float)
        self.assertTrue(media.same_look(a, a.copy()))
        self.assertFalse(media.same_look(a, 255 - a))
        self.assertFalse(media.same_look(np.zeros((100, 192, 3)), np.full((100, 192, 3), 200.0)))

    def _checks(self, lens, same, cover, peak):
        picks = [{"segment": f"s{k}.mp4", "span": [4.0 * k, 4.0 * k + lens[k]], "media_type": "video",
                  "src_w": 1920, "src_h": 1080} for k in range(len(lens))]
        corr = 0.9 if same else 0.0
        with mock.patch.object(qc.media, "duration", side_effect=lens), \
                mock.patch.object(qc.media, "video_band_jpeg", return_value=b""), \
                mock.patch.object(qc.media, "look_features", return_value=None), \
                mock.patch.object(qc.media, "look_similarity", return_value=(corr, 0.9)), \
                mock.patch.object(qc.media, "sharp_coverage", return_value=cover), \
                mock.patch.object(qc.media, "loudness_and_peak", return_value=(-14.0, peak)):
            return [p.split(":")[0] for p in qc.mode_b_checks(Path("."), picks, Path("f.mp4"), max_shot=4.0)["problems"]]

    def test_qc_fails_each_measured_limit(self):
        self.assertEqual(self._checks([3.9, 3.9], False, 0.625, -1.9), [])
        self.assertIn("SHOT_TOO_LONG", self._checks([3.9, 4.6], False, 0.625, -1.9))
        self.assertIn("VISUAL_HOLD", self._checks([3.9, 3.9], True, 0.625, -1.9))   # two shots, one picture
        self.assertIn("SHARP_COVERAGE", self._checks([3.9, 3.9], False, 0.411, -1.9))
        self.assertIn("TRUE_PEAK", self._checks([3.9, 3.9], False, 0.625, 0.6))
        self.assertIn("TRUE_PEAK", self._checks([3.9, 3.9], False, 0.625, None))  # not measured = fail


# ---- 3. the picture matches the words ------------------------------------------------------------------------------
class PictureMatchesTheWords(unittest.TestCase):
    LINE = "Here's the trick. Normal atoms are almost entirely empty space."

    def test_fit_verdicts(self):
        cases = [
            ({"hardware": False, "matches": True, "describe": "x"}, self.LINE, True, True),
            ({"hardware": False, "matches": False, "describe": "x"}, self.LINE, False, True),
            ({"hardware": True, "matches": True, "describe": "x"}, self.LINE, False, False),
            ({"hardware": True, "matches": True, "describe": "x"}, "NASA's Parker Solar Probe flew in.", True, True),
            ({"hardware": False, "describe": "x"}, self.LINE, False, False),       # unanswered: fails closed
            ({"hardware": "no", "matches": True, "describe": "x"}, self.LINE, False, False),
        ]
        for ans, line, ok, fallback in cases:
            with self.subTest(ans=ans, line=line[:20]), fake_model(ans):
                got = vision.check_fit(b"jpeg", line)
                self.assertEqual((got["ok"], got["fallback_ok"]), (ok, fallback))

    def test_shot_status_from_its_frames(self):
        safe = {"ok": True}
        fit, miss = {"ok": True, "fallback_ok": True}, {"ok": False, "fallback_ok": True}
        hard = {"ok": False, "fallback_ok": False}
        with mock.patch.object(footage.media, "grab_frame", return_value=b"j"):
            for fits, want in (([fit, fit, fit], "match"), ([fit, miss, fit], "no_match"), ([fit, hard], "refused")):
                with self.subTest(want=want), mock.patch.object(footage.vision, "check_frame", return_value=safe), \
                        mock.patch.object(footage.vision, "check_fit", side_effect=[dict(f) for f in fits]):
                    self.assertEqual(footage._frames_ok("src", 10.0, 2.5, self.LINE)[0], want)
            with mock.patch.object(footage.vision, "check_frame", return_value={"ok": False}):
                self.assertEqual(footage._frames_ok("src", 10.0, 2.5, self.LINE)[0], "refused")

    def test_a_shot_off_the_line_must_still_show_the_beat_subject(self):
        # render 2026-12-04T200034Z: nothing for "massive star" fit "...gravity squeezes that space out", and the
        # fallback took an exoplanet VOLCANO (safe, no hardware, but not the subject at all)
        safe = {"ok": True}
        fit, miss = {"ok": True, "fallback_ok": True}, {"ok": False, "fallback_ok": True}
        calls = []

        def judge(jpeg, words):
            calls.append(words)
            if words == "massive star":
                return dict(fit if on_topic else miss)
            return dict(fit if line_fits.pop(0) else miss)

        with mock.patch.object(footage.media, "grab_frame", return_value=b"j"), \
                mock.patch.object(footage.vision, "check_frame", return_value=safe), \
                mock.patch.object(footage.vision, "check_fit", side_effect=judge):
            for line_fit, on_topic, want in (([True, True, True], False, "match"),       # fits: no topic call
                                             ([True, False, True], True, "no_match"),    # off the line, on subject
                                             ([True, False, True], False, "refused")):   # off both: never a fallback
                with self.subTest(want=want):
                    line_fits, calls[:] = list(line_fit), []
                    got = footage._frames_ok("src", 10.0, 2.5, self.LINE, topic="massive star")[0]
                    self.assertEqual(got, want)
                    self.assertEqual(calls.count("massive star"), 0 if want == "match" else 1)

    def test_each_shot_gets_the_sentences_spoken_over_it(self):
        text = "Here's the trick. Normal atoms are almost entirely empty space."
        words = [{"start": 0.4 * k, "end": 0.4 * k + 0.3} for k in range(len(text.split()))]  # 10 words, 4 s
        lines = assemble.shot_lines(text, words, [1.0, 3.0])
        self.assertEqual(lines[0], "Here's the trick.")
        self.assertEqual(lines[1], "Here's the trick. Normal atoms are almost entirely empty space.")  # 1.0-1.1 s overlap
        self.assertEqual(assemble.shot_lines(text, words, [0.7, 1.0, 2.3])[2], "Normal atoms are almost entirely empty space.")


class NoBeatEndsTheRender(unittest.TestCase):
    # render 2026-12-04 (attempt 8): nothing among the "pulsar" results passed for the first shot of beat 3 (captions,
    # people, JPL, hardware; the one safe still did not show a pulsar), and LookupError ended the whole render
    QUERIES = ["supernova explosion", "neutron star", "pulsar", "massive star", "supernova", "neutron star"]

    def test_other_beats_queries_nearest_first(self):
        self.assertEqual(footage.nearest_first(self.QUERIES, 2),
                         ["neutron star", "massive star", "supernova explosion", "supernova"])
        self.assertEqual(footage.nearest_first(self.QUERIES, 5), ["supernova", "massive star", "pulsar",
                                                                  "supernova explosion"])

    def _pick(self, failing, used):
        calls = []

        def fake(q, dur, *, used, **kw):
            calls.append((q, len(used)))
            if q in failing:
                raise LookupError(q)
            return SimpleNamespace(asset_key=f"nasa_images:{q}")

        with mock.patch.object(footage, "pick_for_beat", side_effect=fake):
            got = footage.pick_shot("pulsar", 2.3, others=["neutron star", "massive star"], ledger=None, used=used,
                                    cache=None, rng=None, log=lambda m: None, line="Normal atoms are empty space.")
        return got, calls

    def test_a_beat_with_nothing_on_its_subject_borrows_from_the_short(self):
        used = {"nasa_images:a"}
        (pick, q), calls = self._pick({"pulsar"}, used)
        self.assertEqual(q, "neutron star")
        # its own query first, then the nearest other beat's query; shorts v2: never with reuse allowed
        self.assertEqual(calls, [("pulsar", 1), ("neutron star", 1)])
        self.assertIn(pick.asset_key, used)

    def test_own_query_first_and_nothing_left_still_fails(self):
        (_, q), calls = self._pick(set(), set())
        self.assertEqual((q, calls), ("pulsar", [("pulsar", 0)]))
        with self.assertRaises(LookupError):
            self._pick({"pulsar", "neutron star", "massive star"}, set())


class NetworkBlips(unittest.TestCase):
    def test_a_dns_blip_is_retried_not_fatal(self):
        # 2026-12-04 20:55: one failed name lookup of images-api.nasa.gov ended a render at its first search
        import requests
        blip = requests.exceptions.ConnectionError("Failed to resolve 'images-api.nasa.gov'")
        with mock.patch.object(footage.nasa, "search", side_effect=[blip, blip, []]) as s, \
                mock.patch.object(footage.time, "sleep") as slept:
            self.assertEqual(footage._retry(footage.nasa.search, "pulsar", "video"), [])
        self.assertEqual(s.call_count, 3)
        self.assertEqual([c.args[0] for c in slept.call_args_list], list(footage.RETRY_WAITS))

    def test_a_lasting_outage_still_fails(self):
        import requests
        down = requests.exceptions.ConnectionError("down")
        with mock.patch.object(footage.nasa, "search", side_effect=down), mock.patch.object(footage.time, "sleep"):
            with self.assertRaises(requests.exceptions.ConnectionError):
                footage._retry(footage.nasa.search, "pulsar", "video")

    def test_other_errors_are_not_retried(self):
        with mock.patch.object(footage.nasa, "search", side_effect=ValueError("bad json")) as s, \
                mock.patch.object(footage.time, "sleep"):
            with self.assertRaises(ValueError):
                footage._retry(footage.nasa.search, "pulsar", "video")
        self.assertEqual(s.call_count, 1)


# ---- 4. show the idea itself ---------------------------------------------------------------------------------------
BEAT1 = ("One sugar cube of neutron star material would weigh about 1 trillion kilograms (or 1 billion tons) on Earth "
         "– about as much as a mountain. The reason is a star that crushed itself.")
RAW1 = "{q:cube|" + BEAT1.split(". The")[0] + "}. The reason is a star that crushed itself."


def _ex():
    disp = " ".join(t if any(c.isdigit() for c in t) else t.upper() for t in BEAT1.split())
    return SimpleNamespace(surfaces={"beat[1].text": BEAT1}, display={"beat[1].text": disp})


def _script(**cmp):
    c = Compare(**{"small": "cube", "small_label": "sugar cube", "big": "mountain", "big_label": "mountain",
                   "figure": "{q:cube|1 billion tons}", **cmp})
    return SimpleNamespace(compare=c, facts=[SimpleNamespace(id="cube")], beats=[SimpleNamespace(text=RAW1)])


class ShowTheIdea(unittest.TestCase):
    def test_figure_and_labels_must_be_spoken_in_beat_1(self):
        self.assertEqual(scale.compare_problems(_script(), _ex()), [])
        self.assertEqual(scale.figure_text(_script(), _ex()), "1 BILLION TONS")  # brackets dropped like captions
        for bad in ({"figure": "{q:cube|2 billion tons}"}, {"figure": "{q:moon|1 billion tons}"},
                    {"figure": "1 billion tons"}, {"big_label": "Everest"}):
            with self.subTest(bad=bad):
                self.assertTrue(scale.compare_problems(_script(**bad), _ex()))

    def test_shown_at_the_start_and_on_the_closing_line(self):
        text = "This collapse leaves behind the densest object known. Now imagine holding a sugar cube of it."
        words = [{"start": 0.35 * k, "end": 0.35 * k + 0.3} for k in range(len(text.split()))]
        w = scale.windows(text, words, 35.0, 43.4)
        self.assertEqual(w[0], (0.0, scale.OPEN_SEC))
        self.assertAlmostEqual(w[1][0], 35.0 + 0.35 * 8)   # "Now" is the 9th token
        self.assertEqual(w[1][1], 43.4)

    def test_picture_keeps_the_hook_and_captions_clear(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            png = scale.draw_compare(_script().compare, "1 BILLION TONS", Path(d) / "c.png")
            alpha = np.asarray(Image.open(png))[..., 3]
        self.assertEqual(alpha.shape, (media.H, media.W))
        h0, h1 = assemble.hook_band()
        c0, c1 = assemble.caption_band()
        self.assertEqual(alpha[h0:h1].max(), 0)
        self.assertEqual(alpha[c0:c1].max(), 0)
        self.assertGreater(alpha[h1:c0].mean(), 100)

    def test_compare_is_mode_b_only(self):
        d = json.loads((FIX / "sun_v3.json").read_text(encoding="utf-8"))
        d["compare"] = {"small": "cube", "small_label": "sun", "big": "city", "big_label": "corona",
                        "figure": "{q:x|1 y}"}
        s = Script.model_validate(copy.deepcopy(d))
        self.assertIn("COMPARE_IS_MODE_B_ONLY", validate(s, expected_channel="mode_b", kind="original"))
        self.assertNotIn("COMPARE_IS_MODE_B_ONLY", validate(s, expected_channel="mode_b", kind="mode_b"))


# ---- 5. sound -----------------------------------------------------------------------------------------------------
class Headroom(unittest.TestCase):
    def test_mode_b_loudness_step_leaves_headroom(self):
        # measured before: the old step's limiter auto-levelled to 0 dBFS (+0.6 dBTP on the neutron-star render)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "loud.mp4"
            ff("-f", "lavfi", "-i", f"color=c=gray:s={media.W}x{media.H}:r=30:d=20",
               "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.25:d=20,volume=-6dB",
               "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(f))
            res = assemble.normalize_loudness(f, true_peak_db=-2.0)
            lufs, peak = media.loudness_and_peak(f)
        self.assertLessEqual(peak, qc.MAX_TRUE_PEAK_DB)
        self.assertAlmostEqual(lufs, assemble.TARGET_LUFS, delta=1.5)
        self.assertEqual(res["true_peak"], peak)

    def test_mode_b_loudness_lands_on_target_after_the_limiter(self):
        # render 20261204T200034Z: -15.8 LUFS + 1.8 dB gain -> the limiter took 0.8 LU back -> -14.8. Speech-like
        # pulsing noise loses about the same (-14.7 measured with one pass); the step must add it back without
        # crossing the QC peak limit.
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "speech.mp4"
            ff("-f", "lavfi", "-i", f"color=c=gray:s={media.W}x{media.H}:r=30:d=20",
               "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.5:d=20,"
               "volume='0.2+0.8*(0.5+0.5*sin(2*PI*4*t))':eval=frame,volume=-12dB",
               "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
               "-shortest", str(f))
            res = assemble.normalize_loudness(f, true_peak_db=-2.0, max_true_peak_db=qc.MAX_TRUE_PEAK_DB)
            lufs, peak = media.loudness_and_peak(f)
            left = sorted(p.name for p in Path(d).iterdir())
        self.assertAlmostEqual(lufs, assemble.TARGET_LUFS, delta=0.5)
        self.assertLessEqual(peak, qc.MAX_TRUE_PEAK_DB)
        self.assertEqual((res["after"], res["true_peak"]), (lufs, peak))
        self.assertEqual(left, ["speech.mp4"])   # no pass files left behind


if __name__ == "__main__":
    unittest.main()
