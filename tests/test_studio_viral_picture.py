"""Viral craft v2 (2026-12-13), picture: frame-exact segments, camera moves, the grade, kinetic captions and badges.

Measured on the 2026-12-13 Sun render: 7 of 16 segments ran one frame long (975 frames planned, 982 rendered), so the
cuts drifted behind the words and QC saw one 29 s hold; no shot moved; captions were a static 3-word line.
"""

from __future__ import annotations

import io
import random
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

from studio import assemble, config, footage, look, media, qc


def _frames(path: Path) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                          "stream=nb_read_frames", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return int(out.stdout.strip())


def _events(ass: Path, layer: int = 0) -> list[tuple[float, float, str]]:
    def secs(ts: str) -> float:
        h, m, s = ts.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)

    out = []
    for line in ass.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"Dialogue: {layer},"):
            f = line.split(",", 9)
            out.append((secs(f[1]), secs(f[2]), f[9]))
    return out


def _words(text: str, groups: dict[str, int] | None = None, step: float = 0.3) -> list[dict]:
    """Caption words as cli._caption_words gives them; `groups`: token -> number-group id for the token and the two
    tokens after it ("25 EARTH DAYS")."""
    toks, out, g_until, g_id = text.split(), [], -1, None
    for i, t in enumerate(toks):
        w = {"word": t, "start": round(0.1 + i * step, 3), "end": round(0.1 + i * step + 0.26, 3), "show": t.upper()}
        if groups and t in groups:
            g_until, g_id = i + 2, groups[t]
        if i <= g_until:
            w["g"] = g_id
        out.append(w)
    return out


SUN = "The Sun twists. Until it snaps. But it takes 25 Earth days at the equator and 36 Earth days at the poles."


# ---- 1. a segment has exactly the planned number of frames ----------------------------------------------------------
class FrameExact(unittest.TestCase):
    def test_frame_count_rounds_to_the_nearest_frame(self):
        self.assertEqual(media.frame_count(1.567), 47)   # the length ffmpeg's -t turned into 48 frames
        self.assertEqual(media.frame_count(2.4), 72)
        self.assertEqual(media.frame_count(0.001), 1)

    def test_every_renderer_pins_the_frame_count(self):
        calls: list[list[str]] = []
        with mock.patch.object(media, "run", side_effect=lambda cmd, **k: calls.append(cmd)):
            media.render_video_segment("clip.mp4", 3.0, 1.567, Path("a.mp4"))
            media.render_image_segment(Path("still.jpg"), 1.567, Path("b.mp4"))
            assemble.render_native_vertical_segment("tall.mp4", 3.0, 1.567, Path("c.mp4"))
        self.assertEqual(len(calls), 3)
        for cmd in calls:
            self.assertEqual(cmd[cmd.index("-frames:v") + 1], "47", cmd)

    def test_real_segments_have_the_planned_frames_with_and_without_a_move(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            src, tall, still = work / "src.mp4", work / "tall.mp4", work / "still.jpg"
            for size, out in (("640x360", src), ("360x640", tall)):
                media.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                           f"testsrc2=size={size}:rate=30:duration=5", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                           str(out)])
            Image.fromarray((np.random.default_rng(1).random((360, 640, 3)) * 255).astype("uint8")).save(still)
            push = {"z0": 1.0, "z1": 1.1}
            punch = {"z0": 1.0, "z1": 1.03, "punch_at": 0.6, "punch": 0.15}
            total = 0
            for k, (dur, move) in enumerate(((1.567, None), (1.567, push), (2.067, punch))):
                planned = media.frame_count(dur)
                a, b, c = work / f"v{k}.mp4", work / f"n{k}.mp4", work / f"i{k}.mp4"
                media.render_video_segment(str(src), 0.5, dur, a, move=move)
                assemble.render_native_vertical_segment(str(tall), 0.5, dur, b, move=move)
                media.render_image_segment(still, dur, c, move=move)
                for seg in (a, b, c):
                    self.assertEqual(_frames(seg), planned, (seg.name, move))
                total += planned
            joined = work / "joined.mp4"
            assemble.concat([work / f"v{k}.mp4" for k in range(3)], joined)
            self.assertEqual(_frames(joined), total, "cuts land on the planned frames: nothing drifts")


# ---- 2. camera moves -------------------------------------------------------------------------------------------------
SHOTS = [(0.0, 1.6), (1.6, 3.2), (3.2, 5.6), (5.6, 8.0), (8.0, 10.4), (10.4, 12.0)]


class Moves(unittest.TestCase):
    def test_every_shot_moves_and_drifts_alternate(self):
        moves = look.plan_moves(SHOTS, emphasis=[], twist_at=None)
        self.assertEqual([m["kind"] for m in moves], ["push", "pull", "push", "pull", "push", "pull"])
        for m in moves:
            self.assertNotEqual(m["z0"], m["z1"])
            self.assertLessEqual(max(m["z0"], m["z1"]), 1.0 + look.PUSH + 1e-9)

    def test_a_number_punches_in_inside_its_shot(self):
        moves = look.plan_moves(SHOTS, emphasis=[4.4], twist_at=None)
        self.assertEqual(moves[2]["kind"], "punch")
        self.assertAlmostEqual(moves[2]["punch_at"], 1.2, places=3)
        self.assertGreaterEqual(1.0 + moves[2]["punch"], 1.12)
        self.assertLessEqual(1.0 + moves[2]["punch"], 1.18)

    def test_a_punch_never_sits_on_a_cut(self):
        moves = look.plan_moves(SHOTS, emphasis=[3.25, 5.55], twist_at=None)  # 0.05 s from either cut of shot 3
        self.assertNotEqual(moves[2]["kind"], "punch")

    def test_the_twist_shot_punches_in(self):
        moves = look.plan_moves(SHOTS, emphasis=[], twist_at=5.6)
        self.assertEqual((moves[3]["kind"], moves[3]["why"]), ("punch", "twist"))

    def test_zoom_expression(self):
        self.assertIsNone(media.zoom_expr(None, 47))
        self.assertEqual(media.zoom_expr({"z0": 1.0, "z1": 1.1}, 47), "1.0000+0.1000*on/46")
        z = media.zoom_expr({"z0": 1.0, "z1": 1.03, "punch_at": 0.6, "punch": 0.15}, 60)
        self.assertIn("+0.1500*gte(on,18)", z)

    def test_a_move_is_drawn_with_zoompan_and_no_move_is_not(self):
        calls: list[list[str]] = []
        with mock.patch.object(media, "run", side_effect=lambda cmd, **k: calls.append(cmd)):
            media.render_video_segment("clip.mp4", 3.0, 2.0, Path("a.mp4"))
            media.render_video_segment("clip.mp4", 3.0, 2.0, Path("b.mp4"), move={"z0": 1.0, "z1": 1.1})
        plain, moving = (c[c.index("-filter_complex") + 1] for c in calls)
        self.assertNotIn("zoompan", plain)
        self.assertIn("zoompan=z='1.0000+0.1000*on/59'", moving)
        self.assertEqual(plain, media.band_filter(), "without a move the segment filter is what it was")


# ---- 3. the grade and the flashes -------------------------------------------------------------------------------------
class Grade(unittest.TestCase):
    def test_grade_sharpen_vignette(self):
        vf = look.final_filter([])
        self.assertEqual(
            vf,
            "curves=master='0/0.03 0.25/0.27 0.75/0.79 1/1',"
            "eq=contrast=1.08:saturation=1.18:brightness=0.02,unsharp=5:5:0.6:3:3:0.0,vignette=PI/6.5",
        )

    def test_flash_only_on_hook_and_twist_and_four_frames_long(self):
        self.assertEqual(look.flash_times(14.2), [0.0, 14.2])
        self.assertEqual(look.flash_times(None), [0.0])
        vf = look.final_filter([0.0, 14.2])
        self.assertIn("eval=frame", vf)
        self.assertEqual(len(re.findall(r"between\(t,", vf)), 2)
        self.assertIn("between(t,14.200,14.333)", vf)   # 4 frames at 30 fps

    def test_final_mux_grades_before_the_captions_and_keeps_the_classic_path(self):
        calls: list[list[str]] = []
        with mock.patch.object(media, "run", side_effect=lambda cmd, **k: calls.append(cmd)), \
                mock.patch.object(media, "duration", return_value=30.0):
            assemble.final_mux(Path("v.mp4"), Path("vo.wav"), Path("c.ass"), Path("classic.mp4"))
            assemble.final_mux(Path("v.mp4"), Path("mix.wav"), Path("c.ass"), Path("craft.mp4"),
                               vf_pre=look.final_filter([0.0]), mastered=True)
        classic, craft = calls
        self.assertEqual(classic[classic.index("-filter:v") + 1], "ass=c.ass")
        self.assertTrue(classic[classic.index("-filter:a") + 1].startswith("loudnorm=I=-14"))
        vf = craft[craft.index("-filter:v") + 1]
        self.assertTrue(vf.startswith("curves=") and vf.endswith(",ass=c.ass"), vf)
        af = craft[craft.index("-filter:a") + 1]
        self.assertNotIn("loudnorm", af, "a mastered mix is not levelled again by the dynamic normalizer")
        self.assertTrue(af.endswith("apad=whole_dur=30.000000"), af)
        self.assertNotIn("-filter_complex", craft)


# ---- 4. kinetic captions ----------------------------------------------------------------------------------------------
class Kinetic(unittest.TestCase):
    def _build(self, **kw) -> tuple[list, list, list, str]:
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / "c.ass"
            assemble.build_ass(_words(SUN, {"25": 1, "36": 2}), "THE SUN TWISTS UNTIL IT SNAPS", 2.6, ass, **kw)
            return _events(ass, 0), _events(ass, 1), _events(ass, 2), ass.read_text(encoding="utf-8")

    def test_classic_captions_are_unchanged(self):
        caps, hook, badges, _ = self._build()
        self.assertEqual(badges, [])
        self.assertEqual(hook[0][2], "THE SUN TWISTS UNTIL IT SNAPS")
        for _, _, text in caps:
            self.assertNotIn("\\t(", text)
            self.assertNotIn("\\fscx", text)
            self.assertEqual(text.count("{\\c&H0000FFFF&}"), 1, text)

    def test_every_new_line_pops_in_once(self):
        caps, *_ = self._build(kinetic=True)
        plain = lambda t: re.sub(r"\{[^}]*\}", "", t)
        seen, pops = None, 0
        for _, _, text in caps:
            first_of_line = plain(text) != seen
            self.assertEqual(text.startswith(assemble.LINE_POP), first_of_line, text)
            pops += first_of_line
            seen = plain(text)
        self.assertGreaterEqual(pops, 6)
        self.assertIn(r"\fscx92\fscy92\t(0,70,\fscx104\fscy104)\t(70,130,\fscx100\fscy100)", assemble.LINE_POP)

    def test_spoken_word_is_gold_and_power_words_are_orange(self):
        caps, *_ = self._build(kinetic=True)
        said = {}
        for _, _, text in caps:
            m = re.search(r"\{\\c(&H00[0-9A-F]{6}&)[^}]*\}([^{]+)\{\\c&H00FFFFFF&", text)
            said[m.group(2)] = m.group(1)
        self.assertEqual(said["SUN"], assemble.GOLD)
        self.assertEqual(said["EQUATOR"], assemble.GOLD)
        for power in ("UNTIL", "SNAPS.", "BUT", "25", "36"):
            self.assertEqual(said[power], assemble.ORANGE, power)
        self.assertEqual((assemble.GOLD, assemble.ORANGE), ("&H0000D4FF&", "&H001F5AFF&"))  # #FFD400, #FF5A1F as BGR

    def test_a_line_never_runs_past_a_sentence_end(self):
        caps, *_ = self._build(kinetic=True)
        for _, _, text in caps:
            shown = re.sub(r"\{[^}]*\}", "", text).split()
            self.assertFalse(any(w.endswith(".") for w in shown[:-1]), shown)

    def test_burned_words_still_reads_the_spoken_word(self):
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / "c.ass"
            words = _words(SUN, {"25": 1, "36": 2})
            assemble.build_ass(words, "HOOK", 2.6, ass, kinetic=True, badges=assemble.plan_badges(
                words, hook_until=2.6, end=8.0))
            burned = qc.burned_words(ass)
        self.assertEqual([str(b["word"] if isinstance(b, dict) else b) for b in burned][:3], ["THE", "SUN", "TWISTS."])
        self.assertEqual(len(burned), len(SUN.split()))

    def test_hook_is_black_on_a_gold_box_and_pops_in(self):
        _, hook, _, raw = self._build(kinetic=True)
        self.assertTrue(hook[0][2].startswith(assemble.HOOK_POP))
        self.assertIn(r"\1c&H00000000&\3c&H0000D4FF&", assemble.HOOK_POP)
        styles = [ln for ln in raw.splitlines() if ln.startswith("Style:")]
        self.assertTrue(styles[-1].startswith("Style: Hook,"), "the hook style stays the last style line")
        self.assertTrue(any(s.startswith("Style: Badge,") for s in styles))

    def test_text_never_carries_a_placeholder_or_a_stray_brace(self):
        caps, hook, badges, _ = self._build(kinetic=True, badges=[{"text": "25 EARTH DAYS", "start": 2.7, "end": 5.3,
                                                                   "row": 0, "with_hook": False}])
        for _, _, text in [*caps, *hook, *badges]:
            self.assertNotRegex(re.sub(r"\{\\[^}]*\}", "", text), r"[{}]")


class Badges(unittest.TestCase):
    def setUp(self):
        self.words = _words(SUN, {"25": 1, "36": 2})

    def test_one_badge_per_quoted_number_with_its_own_words(self):
        badges = assemble.plan_badges(self.words, hook_until=2.6, end=9.0)
        self.assertEqual([b["text"] for b in badges], ["25 EARTH DAYS", "36 EARTH DAYS"])
        start_25 = next(w["start"] for w in self.words if w["word"] == "25")
        self.assertAlmostEqual(badges[0]["start"], start_25 - 0.04, places=2)

    def test_two_figures_are_up_together_on_two_rows(self):
        a, b = assemble.plan_badges(self.words, hook_until=2.6, end=9.0)
        self.assertLess(b["start"], a["end"], "the first figure is still up when the second arrives")
        self.assertNotEqual(a["row"], b["row"])

    def test_a_badge_under_the_hook_uses_the_lower_rows(self):
        words = _words("It takes 25 Earth days. Then it snaps.", {"25": 1})
        badge = assemble.plan_badges(words, hook_until=2.6, end=6.0)[0]
        self.assertTrue(badge["with_hook"])
        self.assertGreaterEqual(badge["end"], 2.6)
        self.assertGreater(assemble.BADGE_ROWS_WITH_HOOK[0], assemble.hook_band()[1])
        self.assertEqual(assemble.plan_badges(words, hook_until=2.6, end=6.0, hook_blocked=True), [])

    def test_a_group_without_a_digit_gets_no_badge(self):
        words = _words("The north and south poles swap.")
        for w in words[1:4]:
            w["g"] = 7
        self.assertEqual(assemble.plan_badges(words, hook_until=0.0, end=5.0), [])

    def test_badges_are_drawn_in_the_upper_middle_and_clear_of_the_captions(self):
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / "c.ass"
            badges = assemble.plan_badges(self.words, hook_until=2.6, end=9.0)
            assemble.build_ass(self.words, "HOOK", 2.6, ass, kinetic=True, badges=badges)
            drawn = _events(ass, 2)
        texts = [t for _, _, t in drawn if "\\p1" not in t]
        self.assertEqual(len(texts), 2)
        self.assertEqual(len(drawn), 4, "each badge has its bar")
        for t in texts:
            y = int(re.search(r"\\pos\(\d+,(\d+)\)", t).group(1))
            self.assertGreaterEqual(y, assemble.HOOK_TOP_MIN)
            self.assertLess(y + 160, 1130, "above the caption line")

    def test_a_long_badge_is_shrunk_to_fit_the_frame(self):
        long = [{"text": "ABOUT 27 MILLION DEGREES FAHRENHEIT", "start": 3.0, "end": 5.6, "row": 0,
                 "with_hook": False}]
        event = assemble._badge_events(long)[0]
        size = int(re.search(r"\\fs(\d+)", event).group(1))
        self.assertLess(size, assemble.BADGE_FONT)
        self.assertLessEqual(assemble._text_width("ABOUT 27 MILLION DEGREES FAHRENHEIT", size), assemble.BADGE_MAX_W + 1)

    def test_the_caption_font_is_installed(self):
        """libass falls back silently when a font is missing; the styles name Arial Black, so it must be there."""
        self.assertTrue(assemble.ARIAL_BLACK_FILE.is_file())
        self.assertIn("Arial Black", assemble.ASS_HEADER)

    def test_eye_tracking_caption_and_right_rail_safe_zone_defaults(self):
        self.assertEqual(assemble.CAPTION_FONT, 76)
        self.assertEqual(assemble.BADGE_MAX_W, 696)
        default_line = [ln for ln in assemble.ASS_HEADER.splitlines() if ln.startswith("Style: Default,")][0]
        self.assertIn(",48,192,", default_line)

    def test_single_line_kinetic_captions_clamp_width_without_breaking_number_groups(self):
        words = _words("Extraordinary gravity swallows 25 Earth days instantly.", {"25": 1}, step=0.25)
        lines = assemble.caption_lines(words, sentence_break=True, single_line=True)
        for ln in lines:
            has_group = any(w.get("g") is not None for w in ln)
            if not has_group and len(ln) > 1:
                self.assertLessEqual(len(" ".join(w["word"] for w in ln)), assemble.CAPTION_KINETIC_MAX_CHARS)
        grouped = [ln for ln in lines if any(w.get("g") == 1 for w in ln)]
        self.assertEqual(len(grouped), 1)
        self.assertEqual([w["word"] for w in grouped[0]], ["25", "Earth", "days"])


# ---- 5. the first frame ------------------------------------------------------------------------------------------------
class Opening(unittest.TestCase):
    def test_the_brighter_start_wins_between_equal_shots(self):
        def clip(src: str, t: float) -> np.ndarray:  # same structure and motion; the second half is brighter
            x = np.linspace(0, 6 * np.pi, 160)
            base = 0.10 if t < 30 else 0.40
            return np.clip(base + 0.08 * np.sin(x[None, :] + int(t * 10) * 0.7) * np.ones((120, 1)), 0, 1)

        with mock.patch.object(footage, "_gray_frame", side_effect=clip):
            start, scores = footage.opening_start("clip.mp4", 5.0, 55.0, 2.0)
        self.assertGreaterEqual(start, 30.0)
        self.assertTrue(all("brightness" in s for s in scores))

    def test_a_clip_that_only_opens_dark_is_called_dim(self):
        dark = [{"start": 1.0, "rejected": False, "brightness": 0.05}, {"start": 2.0, "rejected": False,
                                                                        "brightness": 0.09}]
        lit = dark + [{"start": 3.0, "rejected": False, "brightness": 0.31}]
        flash_only = dark + [{"start": 3.0, "rejected": True, "brightness": 0.9}]
        self.assertTrue(footage.opening_is_dim(dark))
        self.assertFalse(footage.opening_is_dim(lit))
        self.assertTrue(footage.opening_is_dim(flash_only), "a rejected flash does not count as a bright opening")
        self.assertFalse(footage.opening_is_dim([]))


def _jpeg(level: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (96, 54), (level, level, level)).save(buf, "JPEG")
    return buf.getvalue()


class DimShot(unittest.TestCase):
    """Render 20261213T211227Z ended on a particle simulation on black (band luma 0.042): the floor guarded only the
    opening shot. Every shot has one now, and a dark clip is used only when nothing brighter fits."""

    def _pick(self, lumas: dict[str, int], logs: list[str] | None = None):
        ok = SimpleNamespace(cleared=True, reason="ok")
        items = [{"record": {"nasa_id": i, "title": i, "media_type": "video"}, "href": i} for i in lumas]
        frames = lambda url, *a, **k: ("match", [{"ok": True}], [_jpeg(lumas[url.rsplit("/", 1)[-1]])] * 3)
        patches = [
            mock.patch.object(footage.nasa, "search", side_effect=lambda q, mt: items if mt == "video" else []),
            mock.patch.object(footage, "assess_nasa_record", return_value=ok),
            mock.patch.object(footage.nasa, "collection_urls", side_effect=lambda h: [h]),
            mock.patch.object(footage.nasa, "pick_rendition", side_effect=lambda urls, mt: "http://x/" + urls[0]),
            mock.patch.object(footage.media, "probe", return_value={
                "format": {"duration": "60"}, "streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}),
            mock.patch.object(footage, "_frames_ok", side_effect=frames),
            mock.patch.object(footage, "_remember"),
            mock.patch.object(footage, "record_sha256", return_value="sha"),
        ]
        for x in patches:
            x.start()
        try:
            return footage.pick_for_beat("sun corona", 1.8, ledger=None, used=set(), cache=Path("."),
                                         rng=random.Random(1), log=(logs.append if logs is not None else str),
                                         line="The winding starts over.")
        finally:
            for x in reversed(patches):
                x.stop()

    def test_band_luma_and_the_floor(self):
        self.assertAlmostEqual(footage.band_luma([_jpeg(10), _jpeg(30)]), 20 / 255, delta=0.01)
        self.assertIsNone(footage.band_luma([]))
        self.assertTrue(footage.shot_is_dim([_jpeg(10)] * 3))       # 0.039: the measured black shot was 0.042
        self.assertFalse(footage.shot_is_dim([_jpeg(22)] * 3))      # 0.086: the next darkest shot was 0.087
        self.assertFalse(footage.shot_is_dim([]), "no frames to judge: not called dim")
        self.assertFalse(footage.shot_is_dim([_jpeg(5), _jpeg(60), _jpeg(60)]), "judged on the whole shot, not a frame")

    def test_a_brighter_clip_is_taken_over_a_nearly_black_one(self):
        logs: list[str] = []
        pick = self._pick({"Black": 9, "Lit": 70}, logs)
        self.assertEqual(pick.asset_key, "nasa_images:Lit")
        self.assertTrue(any("dim shot: Black" in m for m in logs), logs)

    def test_the_black_clip_is_still_used_when_nothing_brighter_fits(self):
        logs: list[str] = []
        pick = self._pick({"Black": 9}, logs)
        self.assertEqual(pick.asset_key, "nasa_images:Black")
        self.assertEqual(pick.fit, "match")
        self.assertTrue(any("no brighter shot" in m for m in logs), logs)

    def test_the_search_for_a_brighter_clip_is_bounded(self):
        """After OPENING_DIM_SKIPS dark clips the next fitting one is taken as it is: the first dark one stays the
        fallback only while the search runs."""
        lumas = {f"Black{i}": 9 for i in range(footage.OPENING_DIM_SKIPS + 1)}
        pick = self._pick(lumas)
        self.assertEqual(pick.asset_key, f"nasa_images:Black{footage.OPENING_DIM_SKIPS}")


# ---- 6. the switches ---------------------------------------------------------------------------------------------------
class Switches(unittest.TestCase):
    def test_every_switch_is_off_unless_a_channel_turns_it_on(self):
        fields = config.Channel.model_fields
        self.assertEqual([fields[k].default for k in ("vo_chain", "kinetic_captions", "visual_motion",
                                                      "craft_min_score", "sfx_enabled", "music_mood")],
                         [False, False, False, None, False, None])

    def test_the_price_channel_is_untouched_and_the_space_channel_opts_in(self):
        old, new = config.channel("original"), config.channel("mode_b")
        self.assertFalse(old.vo_chain or old.kinetic_captions or old.visual_motion or old.sfx_enabled)
        self.assertIsNone(old.music_mood)
        self.assertTrue(new.vo_chain and new.kinetic_captions and new.visual_motion and new.sfx_enabled)
        self.assertEqual(new.music_mood, "cosmic")
        self.assertGreaterEqual(new.speed, 1.0)
        self.assertLessEqual(new.speed, 1.18)
        if new.tts_engine == "elevenlabs":
            self.assertEqual(new.voice, "Brian")
            self.assertEqual(new.wpm_min, 155.0)
        else:
            self.assertGreaterEqual(new.speed, 1.08)


if __name__ == "__main__":
    unittest.main()
