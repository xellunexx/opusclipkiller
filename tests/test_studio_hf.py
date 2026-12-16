"""The hyperframes look of the zoom-out ladder (studio.hf) and the frame state both renderers draw from
(ladder.Painter.state). No network and no voice. The tests that start the real renderer are skipped where the pinned
tools are not installed (studio/hf: npm ci --ignore-scripts)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio import hf, ladder  # noqa: E402
from studio.config import Channel, load_channels  # noqa: E402
from test_studio_ladder import ROOT, drawn_sprites, plan  # noqa: E402

READY = not hf.problems()
NEEDS_TOOLS = unittest.skipUnless(READY, f"hyperframes tools not installed ({hf.INSTALL})")
OPS = {"text", "oval", "line", "rrect", "dots"}


def painter(frames: int | None = None) -> ladder.Painter:
    scene, (tl, probs), _ = plan()
    assert not probs, probs
    if frames is not None:
        tl.frames = frames
    return ladder.Painter(scene, tl, drawn_sprites(scene), hud_from=2.6)


def busy_times(tl: ladder.Timeline) -> list[float]:
    """Moments of every kind: holds, zooms, arrivals, the count, the unit break, the marker, the snap back."""
    ts = {0.0, 1.0, tl.end - 0.03}
    for m in tl.moves:
        ts |= {m["start"] + 0.1, (m["start"] + m["end"]) / 2, m["end"], m["end"] + 0.3}
    for f in tl.fills:
        ts |= {f["start"] + 0.3, f["end"] - 0.1}
    for a, b in tl.glitches:
        ts.add((a + b) / 2)
    if tl.here_at:
        ts.add(tl.here_at + 0.1)
    if tl.back:
        ts |= {tl.back[0] + 0.1, tl.back[1] - 0.02}
    return sorted(t for t in ts if 0 <= t < tl.end)


class State(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = painter()
        cls.tl = cls.p.tl

    def test_every_kind_of_moment_is_plain_data_made_of_known_steps(self):
        seen = set()
        for t in busy_times(self.tl):
            st = self.p.state(t)
            json.dumps(hf._plain(st), allow_nan=False)
            for part in ("under", "over", "hud"):
                seen |= {o["op"] for o in st[part]}
                for o in st[part]:
                    if o["op"] == "text":
                        self.assertIn(o["font"], ladder.FONTS)
                        self.assertTrue(2 < o["a"] <= 255)
        self.assertEqual(seen, OPS)      # the shipped script exercises every drawing step

    def test_the_camera_and_the_bodies_are_the_painters_own(self):
        t = self.tl.moves[0]["end"] + 0.3
        st, (w, camx, camy) = self.p.state(t), self.p.camera(t)
        self.assertEqual(st["view"], [w, camx, camy])
        scene = self.p.scene
        self.assertEqual([b["id"] for b in st["bodies"]], [b.id for b in scene.bodies])
        for b, s in zip(st["bodies"], scene.bodies):
            self.assertAlmostEqual(b["xy"][0], ladder.AX + (scene.x[s.id] - camx) * ladder.W_PX / w, places=6)
            self.assertAlmostEqual(b["d"], float(s.km) * ladder.W_PX / w, places=6)

    def test_the_big_number_on_screen_is_the_rungs_own_figure(self):
        quiet = lambda t: not any(a <= t < b for a, b in self.tl.glitches) and \
            not any(f["start"] <= t < f["end"] for f in self.tl.fills)      # noqa: E731
        checked = 0
        for n in self.tl.numbers:
            t = n["t"] + 0.1
            if t < self.p.hud_from + 0.3 or not quiet(t) or (self.tl.back and t >= self.tl.back[0]):
                continue
            big = [o["s"] for o in self.p.state(t)["hud"] if o["op"] == "text" and o["xy"][1] == 478]
            self.assertEqual(big, [n["text"]])
            checked += 1
        self.assertGreaterEqual(checked, 5)

    def test_nothing_is_on_the_hud_before_the_hook_ends(self):
        self.assertEqual(self.p.state(1.0)["hud"], [])

    def test_an_arrival_flashes_and_shakes_then_settles(self):
        hit = self.tl.hits[0]
        at, after = self.p.state(hit), self.p.state(hit + 1.0)
        self.assertGreater(at["flash"], 0.3)
        self.assertNotEqual(at["shake"], [0, 0])
        self.assertEqual((after["flash"], after["shake"]), (0.0, [0, 0]))

    def test_the_ring_of_light_is_only_for_a_body_that_arrives(self):
        steps = {s.id: s for s in self.p.scene.steps}
        for m in self.tl.moves:
            ring = self.p.state(m["end"] + 0.1)["fx"]["ring"]
            self.assertEqual(ring is not None, steps[m["id"]].kind == "body", m["id"])

    def test_an_unknown_drawing_step_is_refused(self):
        with self.assertRaises(ladder.LadderError):
            self.p._draw(Image.new("RGBA", (8, 8)), [{"op": "spiral"}])

    def test_a_frame_is_drawn_from_its_state(self):
        t = self.tl.numbers[1]["t"] + 0.2
        with mock.patch.object(self.p, "state", wraps=self.p.state) as spy:
            im = self.p.frame(t)
        spy.assert_called_once_with(t)
        self.assertEqual(im.size, (ladder.W_PX, ladder.H_PX))


class WideSprite(unittest.TestCase):
    """A body far wider than the frame slides in from the edge (until 2026-12-15 it was not drawn at all)."""

    @classmethod
    def setUpClass(cls):
        cls.p = painter()
        cls.sid = cls.p.scene.bodies[1].id

    def lit(self, im, xy) -> bool:
        return sum(im.getpixel(xy)[:3]) > 60

    def canvas(self):
        return Image.new("RGBA", (ladder.W_PX, ladder.H_PX), (0, 0, 0, 255))

    def test_the_part_in_view_is_drawn(self):
        im = self.canvas()
        self.p._sprite(im, self.sid, ladder.W_PX + 1000.0, 960.0, 4000.0)      # its left edge is at x = 80
        self.assertGreater(4000.0, ladder.WHOLE_SPRITE_PX)
        self.assertTrue(self.lit(im, (400, 960)))
        self.assertTrue(self.lit(im, (1000, 960)))
        self.assertFalse(self.lit(im, (30, 960)))

    def test_it_matches_the_whole_sprite_just_under_the_limit(self):
        under, over = self.canvas(), self.canvas()
        self.p._sprite(under, self.sid, 1500.0, 960.0, ladder.WHOLE_SPRITE_PX - 4.0)
        self.p._sprite(over, self.sid, 1500.0, 960.0, ladder.WHOLE_SPRITE_PX + 4.0)
        a, b = (np.asarray(x.convert("RGB").resize((54, 96)), dtype=float) for x in (under, over))
        self.assertLess(np.abs(a - b).mean(), 3.0)
        self.assertGreater(a.mean(), 10.0)

    def test_a_body_outside_the_frame_draws_nothing(self):
        im = self.canvas()
        self.p._sprite(im, self.sid, ladder.W_PX + 5000.0, 960.0, 4000.0)
        self.assertEqual(im.getextrema()[:3], ((0, 0), (0, 0), (0, 0)))


class Setting(unittest.TestCase):
    def test_a_channel_draws_with_the_painter_unless_it_says_otherwise(self):
        self.assertEqual(Channel.model_fields["ladder_renderer"].default, "painter")
        base = load_channels()["mode_b"].model_dump()
        with self.assertRaises(ValidationError):
            Channel.model_validate({**base, "ladder_renderer": "crayons"})

    def test_mode_b_draws_with_hyperframes(self):
        self.assertEqual(load_channels()["mode_b"].ladder_renderer, "hyperframes")

    def test_the_render_command_checks_the_tools_first_and_never_falls_back(self):
        src = (ROOT / "studio" / "cli.py").read_text(encoding="utf-8")
        for piece in ('if rungs and ch.ladder_renderer == "hyperframes":\n                problems += hf.problems()',
                      'hf.render(painter, photos, video, work / "hyperframes", log=_log)',
                      "except hf.HyperframesError as exc:", '"drawn": drawn_objects, **drawn_by}'):
            self.assertIn(piece, src)
        fail = src[src.index("except hf.HyperframesError as exc:"):]
        self.assertTrue(fail.split("\n")[1].strip().startswith('return _out({"ok": False, "stage": "ladder"'))


class Tools(unittest.TestCase):
    def test_missing_tools_are_named_with_the_command_that_installs_them(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(hf, "MODULES", Path(tmp)), \
                mock.patch.object(hf, "CLI", Path(tmp) / "hyperframes" / "bin" / "hyperframes.mjs"):
            probs = hf.problems()
            self.assertTrue(any(p.startswith("HYPERFRAMES_NOT_INSTALLED:") and hf.INSTALL in p for p in probs), probs)
            with self.assertRaises(hf.HyperframesError):
                hf.export(painter(3), [], Path(tmp) / "film")

    def test_the_pinned_version_is_exact_and_locked(self):
        pin = hf.pinned_version()
        self.assertRegex(pin, r"^\d+\.\d+\.\d+$")
        lock = json.loads((hf.HF_DIR / "package-lock.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["packages"]["node_modules/hyperframes"]["version"], pin)
        for name, pkg in lock["packages"].items():
            if name:      # every package comes from the npm registry with its checksum
                self.assertTrue(pkg["resolved"].startswith("https://registry.npmjs.org/"), name)
                self.assertTrue(pkg["integrity"].startswith("sha512-"), name)

    def test_numbers_that_are_not_numbers_never_reach_the_page(self):
        with self.assertRaises(hf.HyperframesError):
            hf._plain({"a": [1.0, float("nan")]})
        self.assertEqual(hf._plain({"x": 1.23456789, "far": 9.4607e12, "n": 3, "s": "KM"}),
                         {"x": 1.235, "far": 9.4607e12, "n": 3, "s": "KM"})

    def test_the_light_at_a_bodys_edge_keeps_its_hue_and_gains_colour(self):
        self.assertEqual(hf._rim((255, 255, 255)), [255, 255, 255])
        r, g, b = hf._rim((243, 251, 255))        # a blue-white body
        self.assertEqual(b, 255)
        self.assertLess(r, g)
        self.assertLess(r, 140)
        self.assertEqual(hf._rim((255, 144, 127))[0], 255)      # a red one stays red


@NEEDS_TOOLS
class Film(unittest.TestCase):
    def test_export_writes_a_page_that_holds_every_frame_and_no_clock_of_its_own(self):
        p = painter(6)
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "film"
            info = hf.export(p, [], proj)
            self.assertEqual(info["frames"], 6)
            page = (proj / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-duration="0.200000"', page)
            self.assertNotIn("__DURATION__", page)
            raw = (proj / "data.js").read_text(encoding="utf-8")
            data = json.loads(raw[raw.index("{"):raw.rindex(";")])
            self.assertEqual(len(data["frames"]), 6)
            self.assertEqual([round(f["t"] * ladder.FPS) for f in data["frames"]], list(range(6)))
            self.assertEqual({b["kind"] for b in data["meta"]["bodies"]} - {"banded", "plain"}, set())
            self.assertEqual(data["meta"]["galaxy"], {"tex": "assets/galaxy.png"})
            for f in ("scene.js", "lib/three.module.js", "lib/three.core.js", "lib/gsap.min.js", "assets/galaxy.png",
                      "assets/fonts/big.ttf", "assets/fonts/label.ttf"):
                self.assertTrue((proj / f).is_file(), f)
            scene_js = (proj / "scene.js").read_text(encoding="utf-8")
            for clock in ("requestAnimationFrame", "setTimeout", "setInterval", "Date.now", "performance.now",
                          "Math.random"):
                self.assertNotIn(clock, scene_js)

    def test_the_renderer_writes_every_planned_frame(self):
        p = painter(6)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "video_noaudio.mp4"
            info = hf.render(p, [], out, Path(tmp) / "film")
            self.assertEqual((info["frames"], info["version"]), (6, hf.pinned_version()))
            self.assertEqual(hf._video_frames(out), (6, ladder.W_PX, ladder.H_PX))
            # the first frame is the hit flash over the first body: a picture, not a black page
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-frames:v", "1", "-vf",
                                  "scale=27:48,format=gray", "-f", "rawvideo", "-"], stdin=subprocess.DEVNULL,
                                 capture_output=True, check=True).stdout
            self.assertGreater(np.frombuffer(raw, dtype=np.uint8).mean(), 40)

    def test_a_renderer_that_fails_stops_the_render(self):
        p = painter(3)
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "broken.mjs"
            broken.write_text("console.error('no browser today'); process.exit(3);\n", encoding="utf-8")
            with mock.patch.object(hf, "CLI", broken), self.assertRaises(hf.HyperframesError) as caught:
                hf.render(p, [], Path(tmp) / "video_noaudio.mp4", Path(tmp) / "film")
            self.assertIn("HYPERFRAMES_RENDER:exit 3", str(caught.exception))
            self.assertIn("no browser today", str(caught.exception))
            self.assertFalse((Path(tmp) / "video_noaudio.mp4").exists())

    def test_a_film_of_the_wrong_length_is_refused(self):
        p = painter(6)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(hf, "_video_frames", return_value=(5, 1080, 1920)), \
                self.assertRaises(hf.HyperframesError) as caught:
            hf.render(p, [], Path(tmp) / "video_noaudio.mp4", Path(tmp) / "film")
        self.assertIn("HYPERFRAMES_OUTPUT:5 frames", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
