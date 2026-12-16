"""faster-whisper -> captions for YouTube / Shorts.

Writes next to the input (or into --out-dir):
  <name>.srt         normal subtitles (upload to YouTube or import into an editor)
  <name>.words.json  every word with start/end seconds
  <name>.ass         burn-in captions: short lines, current word highlighted

Usage:  yt-captions video.mp4 [--model large-v3-turbo] [--words 3] [--upper]
Burn in (run ffmpeg from the folder holding the .ass file):
  ffmpeg -i video.mp4 -vf "ass=video.ass" -c:v libx264 -crf 18 -c:a copy out.mp4
"""
import argparse
import json
import os
import sys
from pathlib import Path


def enable_cuda_dlls() -> bool:
    """ctranslate2 needs cuBLAS 12 + cuDNN 9; the CUDA build of torch ships both in torch/lib."""
    try:
        import torch
    except Exception:
        return False
    lib = Path(torch.__file__).parent / "lib"
    if lib.is_dir():
        os.add_dll_directory(str(lib))
        os.environ["PATH"] = str(lib) + os.pathsep + os.environ.get("PATH", "")
    return torch.cuda.is_available()


def decode_audio(path: Path, sample_rate: int):
    """Any audio or video -> mono float32 PCM at sample_rate, decoded by FFmpeg.

    faster-whisper's own decoder calls av.open(metadata_errors=...), which PyAV 19 removed while
    faster-whisper still allows any av>=11. Decoding here keeps captions independent of that API.
    """
    import shutil
    import subprocess

    import numpy as np

    links = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
    ffmpeg = shutil.which("ffmpeg") or str(links)
    r = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(path), "-vn", "-ac", "1",
                        "-ar", str(sample_rate), "-f", "f32le", "-"],
                       stdin=subprocess.DEVNULL, capture_output=True)
    if r.returncode != 0:
        sys.exit(f"yt-captions: ffmpeg could not decode {path}: {r.stderr.decode(errors='replace')[-600:]}")
    audio = np.frombuffer(r.stdout, dtype=np.float32).copy()
    if audio.size == 0:
        sys.exit(f"yt-captions: no audio track in {path}")
    return audio


def ts_srt(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def ts_ass(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def ass_safe(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")")


def group_words(words, max_words: int, max_gap: float = 0.6):
    lines, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w["start"] - cur[-1]["end"] > max_gap):
            lines.append(cur)
            cur = []
        cur.append(w)
        if w["word"].rstrip().endswith((".", "!", "?")):
            lines.append(cur)
            cur = []
    if cur:
        lines.append(cur)
    return lines


def main() -> None:
    p = argparse.ArgumentParser(description="faster-whisper -> .srt / .words.json / .ass captions")
    p.add_argument("input", help="video or audio file")
    p.add_argument("--out-dir", help="where to write the caption files (default: next to the input)")
    p.add_argument("--model", help="whisper model (default: large-v3-turbo on GPU, small on CPU)")
    p.add_argument("--language", help="force a language code, e.g. en (default: auto-detect)")
    p.add_argument("--cpu", action="store_true", help="force CPU even if a GPU is available")
    p.add_argument("--words", type=int, default=3, help="max words per caption line (default 3)")
    p.add_argument("--upper", action="store_true", help="UPPERCASE captions")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1920)
    p.add_argument("--font", default="Arial Black")
    p.add_argument("--size", type=int, default=92, help="font size in pixels at --height")
    p.add_argument("--margin", type=int, default=560, help="distance of captions from the bottom edge")
    p.add_argument("--highlight", default="&H0000FFFF&", help="ASS colour of the spoken word (default yellow)")
    p.add_argument("--align-text", help="ground-truth transcript file to force-align with stable-ts instead of blind ASR")
    p.add_argument("--words-only", action="store_true", help="write only <stem>.words.json (skip intermediate .srt/.ass)")
    a = p.parse_args()

    src = Path(a.input)
    if not src.is_file():
        sys.exit(f"yt-captions: file not found: {src}")
    out_dir = Path(a.out_dir) if a.out_dir else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    gpu = (not a.cpu) and enable_cuda_dlls()
    align_text = Path(a.align_text).read_text(encoding="utf-8").strip() if a.align_text else ""

    if align_text:
        import stable_whisper

        device = "cuda" if gpu else "cpu"
        model_name = a.model or ("base" if gpu else "tiny")
        model = stable_whisper.load_model(model_name, device=device)
        audio = decode_audio(src, 16000)
        result = model.align(audio, align_text, language=a.language or "en", verbose=False)
        if result is None or not result.segments:
            sys.exit("yt-captions: forced alignment produced no segments")
        segments = list(result.segments)
        words = []
        last_t = 0.0
        for seg in segments:
            for w in (seg.words or []):
                tok = str(getattr(w, "word", "") or "").strip()
                if not tok:
                    continue
                st = max(last_t, round(float(w.start), 3))
                en = round(max(st + 0.02, float(w.end)), 3)
                raw_p = getattr(w, "probability", None)
                prob = round(1.0 if raw_p is None else float(raw_p), 3)
                words.append({"word": tok, "start": st, "end": en, "prob": prob})
                last_t = en
        if not words:
            sys.exit("yt-captions: forced alignment produced no words")
        lang_out = a.language or "en"
    else:
        from faster_whisper import WhisperModel

        device, compute = ("cuda", "float16") if gpu else ("cpu", "int8")
        model_name = a.model or ("large-v3-turbo" if gpu else "small")
        model = WhisperModel(model_name, device=device, compute_type=compute)
        audio = decode_audio(src, model.feature_extractor.sampling_rate)
        segments, info = model.transcribe(audio, word_timestamps=True, vad_filter=True, language=a.language)
        segments = list(segments)
        words = [
            {"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3), "prob": round(w.probability, 3)}
            for seg in segments for w in (seg.words or []) if w.word.strip()
        ]
        lang_out = info.language

    stem = out_dir / src.stem
    Path(f"{stem}.words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    if not a.words_only:
        srt_lines = []
        for i, seg in enumerate(segments, 1):
            srt_lines += [str(i), f"{ts_srt(seg.start)} --> {ts_srt(seg.end)}", seg.text.strip(), ""]
        Path(f"{stem}.srt").write_text("\n".join(srt_lines), encoding="utf-8")

        outline = max(2, a.size // 15)
        header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {a.width}
PlayResY: {a.height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{a.font},{a.size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{outline},2,2,60,60,{a.margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        events = []
        for line in group_words(words, a.words):
            for i, w in enumerate(line):
                start = w["start"]
                end = line[i + 1]["start"] if i + 1 < len(line) else w["end"]
                if end <= start:
                    end = start + 0.05
                shown = []
                for j, other in enumerate(line):
                    t = ass_safe(other["word"].upper() if a.upper else other["word"])
                    shown.append(f"{{\\c{a.highlight}}}{t}{{\\c&H00FFFFFF&}}" if j == i else t)
                events.append(f"Dialogue: 0,{ts_ass(start)},{ts_ass(end)},Default,,0,0,0,,{' '.join(shown)}")
        Path(f"{stem}.ass").write_text(header + "\n".join(events) + "\n", encoding="utf-8")

    mode_label = "forced-align" if align_text else "asr"
    print(f"yt-captions: {len(words)} words, mode={mode_label}, language={lang_out}, model={model_name}, device={device}")
    print(f"yt-captions: wrote {stem}.words.json" + ("" if a.words_only else f", {stem}.srt, {stem}.ass"))


if __name__ == "__main__":
    main()
