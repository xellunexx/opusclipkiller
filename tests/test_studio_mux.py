"""Final mux (assemble.final_mux) and the QC audio checks. Uses ffmpeg on small generated inputs.
Run: .venv\\Scripts\\python.exe -m unittest discover -s tests

2026-12-04 (neutron-star render): with the voice chain (loudnorm, aresample, endless apad) in the same
-filter_complex graph as the video, ffmpeg put six ~3 s jumps into the audio timestamps and stopped feeding the
video at frame 1118 of 1301; -shortest never saw the video end and the mux ran into its 30-minute timeout."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import assemble, media, qc


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=120)


def make_video(path: Path, seconds: float) -> None:
    ff("-f", "lavfi", "-i", f"color=c=gray:s={media.W}x{media.H}:r={media.FPS}:d={seconds}",
       "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path))


def make_av(path: Path, video_s: float, audio_s: float, audio_filter: str = "anull") -> None:
    ff("-f", "lavfi", "-i", f"color=c=gray:s={media.W}x{media.H}:r={media.FPS}:d={video_s}",
       "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={audio_s}",
       "-af", audio_filter, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", str(path))


def codes(result: dict) -> list[str]:
    return [p.split(":", 1)[0] for p in result["problems"]]


class QcAudioChecks(unittest.TestCase):
    def test_audio_with_a_timestamp_jump_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "jump.mp4"
            # 17 s of tone; every frame after 5 s is shifted 3 s later: the same defect as the neutron-star mux
            make_av(f, 20, 17, r"asetpts=PTS+if(gte(T\,5)\,3/TB\,0)")
            self.assertTrue(media.audio_pts_gaps(f))
            self.assertIn("AUDIO_GAPS", codes(qc.check(f, expected_audio_inputs=1)))

    def test_audio_longer_than_the_video_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "long.mp4"
            make_av(f, 20, 26)
            self.assertIn("AV_LENGTH", codes(qc.check(f, expected_audio_inputs=1)))

    def test_clean_audio_passes_both_checks(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "clean.mp4"
            make_av(f, 20, 20)
            self.assertEqual(media.audio_pts_gaps(f), [])
            got = codes(qc.check(f, expected_audio_inputs=1))
            self.assertNotIn("AUDIO_GAPS", got)
            self.assertNotIn("AV_LENGTH", got)


class FinalMux(unittest.TestCase):
    def test_voice_has_its_own_graph_and_a_finite_pad(self):
        # the illness: audio and video in one -filter_complex graph, audio padded forever, ending left to -shortest
        seen = []
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(assemble.media, "run", side_effect=lambda a, **k: seen.append(a)), \
                mock.patch.object(assemble.media, "duration", return_value=43.366667):
            assemble.final_mux(Path(d) / "v.mp4", Path(d) / "vo.wav", Path(d) / "c.ass", Path(d) / "final.mp4")
        args = seen[0]
        self.assertNotIn("-filter_complex", args)
        af = args[args.index("-filter:a") + 1]
        self.assertTrue(af.endswith("apad=whole_dur=43.366667"), af)
        self.assertIn("ass=c.ass", args[args.index("-filter:v") + 1])

    def test_output_audio_matches_the_video_with_no_jumps(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            make_video(d / "video_noaudio.mp4", 20)
            ff("-f", "lavfi", "-i", "sine=frequency=300:sample_rate=24000:duration=18", "-ac", "1",
               "-c:a", "pcm_s16le", str(d / "vo.wav"))  # Kokoro writes 24 kHz mono 16-bit, shorter than the video
            assemble.build_ass([], "Test hook", 1.0, d / "captions.ass")
            assemble.final_mux(d / "video_noaudio.mp4", d / "vo.wav", d / "captions.ass", d / "final.mp4")
            streams = {s["codec_type"]: s for s in media.probe(d / "final.mp4")["streams"]}
            self.assertAlmostEqual(float(streams["audio"]["duration"]), float(streams["video"]["duration"]),
                                   delta=0.1)
            self.assertEqual(int(streams["video"]["nb_frames"]), 20 * media.FPS)
            self.assertEqual(media.audio_pts_gaps(d / "final.mp4"), [])


if __name__ == "__main__":
    unittest.main()
