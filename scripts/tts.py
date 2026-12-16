"""Kokoro text-to-speech -> WAV (24 kHz).

Kokoro-82M weights are Apache-2.0, so the output may be used in monetized videos.
Usage:  yt-tts "Your line here" -o voice.wav [--voice af_heart] [--speed 1.0]
        yt-tts --file script.txt -o voice.wav
        yt-tts --plan plan.json -o voice.wav     (one WAV per plan item: voice_00.wav, voice_01.wav, ...)

A plan is {"items": [{"text": "...", "speed": 1.15}, ...]}: each item is spoken on its own, at its own speed, in one
process (the model loads once). The studio uses it to speak a Short beat by beat, so the gap between two beats is
set by the editor (studio.voice.join_beats) and not left to the voice.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

_ONES = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
         "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
         "seventeen", "eighteen", "nineteen")
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_GROUPS = ("", "thousand", "million", "billion", "trillion")


def _int_to_words(n: int) -> str:
    if n < 0:
        return "minus " + _int_to_words(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        t, r = divmod(n, 10)
        return _TENS[t] if r == 0 else f"{_TENS[t]}-{_ONES[r]}"
    if n < 1000:
        h, r = divmod(n, 100)
        return f"{_ONES[h]} hundred" if r == 0 else f"{_ONES[h]} hundred {_int_to_words(r)}"
    parts: list[str] = []
    idx = 0
    while n > 0 and idx < len(_GROUPS):
        n, rem = divmod(n, 1000)
        if rem:
            g = f" {_GROUPS[idx]}" if _GROUPS[idx] else ""
            parts.append(f"{_int_to_words(rem)}{g}")
        idx += 1
    return " ".join(reversed(parts)) if parts else str(n)


def expand_numbers_for_tts(text: str) -> str:
    """Spell out standalone numbers and decimals so fast neural TTS never drops digits or slurs 12,756."""
    def _rep(m: re.Match[str]) -> str:
        raw = m.group(0).replace(",", "")
        if "." in raw:
            whole_s, frac_s = raw.split(".", 1)
            whole_w = _int_to_words(int(whole_s))
            frac_w = " ".join(_ONES[int(ch)] for ch in frac_s if ch.isdigit())
            return f"{whole_w} point {frac_w}"
        return _int_to_words(int(raw))

    return re.sub(r"(?<![A-Z]{2}\s)(?<![A-Za-z0-9.])\d+(?:,\d{3})*(?:\.\d+)?(?![A-Za-z0-9.])", _rep, text)

TARGET_SR = 24000
ELEVENLABS_VOICE_ALIASES = {
    "George": "JBFqnCBsd6RMkjVDRZzb",
    "am_fenrir": "JBFqnCBsd6RMkjVDRZzb",
    "bm_george": "JBFqnCBsd6RMkjVDRZzb",
    "Brian": "nPczCjzI2devNBz1zQrb",
    "am_michael": "nPczCjzI2devNBz1zQrb",
    "Adam": "pNInz6obpgDQGcFmaJgB",
    "Liam": "TX3LPaxmHKxFdv7VOQHJ",
    "Charlie": "IKne3meq5aSn9XLyUdCD",
    "Chris": "iP95p4xoKVk53GoZ742B",
    "Callum": "N2lVS1w4EtoT3dr4eOWO",
    "Mark": "UgBBYS2sOqTuMpoF3BR0",
    "Daniel": "onwK4e9ZLuTAKqWW03F9",
}


def resolve_elevenlabs_voice_id(voice: str) -> str:
    return ELEVENLABS_VOICE_ALIASES.get(voice, voice)


def _load_dotenv(env_path: Path | None = None) -> None:
    """Populate ELEVENLABS_API_KEY / XI_API_KEY from project .env without external dependencies or printing secrets."""
    target = env_path or (Path(__file__).resolve().parents[1] / ".env")
    if not target.is_file():
        return
    try:
        for raw_line in target.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            if k in ("ELEVENLABS_API_KEY", "XI_API_KEY") and k not in os.environ:
                os.environ.setdefault(k, v.strip().strip('"').strip("'"))
    except OSError:
        return


def synthesize_elevenlabs(
    text: str,
    *,
    voice_id: str,
    model_id: str | None = None,
    speed: float = 1.0,
    stability: float = 0.40,
    similarity: float = 0.80,
    style: float = 0.15,
    api_key: str | None = None,
):
    """Synthesize 24 kHz float32 mono speech via ElevenLabs REST API (pcm_24000)."""
    import numpy as np

    if api_key is None:
        _load_dotenv()
    key = (api_key or os.environ.get("ELEVENLABS_API_KEY") or os.environ.get("XI_API_KEY") or "").strip()
    if not key:
        raise RuntimeError(
            "ELEVENLABS_API_KEY (or XI_API_KEY) is not set; export an ElevenLabs sk_... API key before running --engine elevenlabs"
        )
    if not key.startswith("sk_"):
        raise RuntimeError(
            "ELEVENLABS_API_KEY does not start with 'sk_' — do not pass the API Key ID; copy the secret key starting with 'sk_'"
        )
    resolved_vid = resolve_elevenlabs_voice_id(voice_id)
    chosen_model = (model_id or "eleven_v4").strip()
    spoken_text = expand_numbers_for_tts(text)
    voice_settings: dict[str, object] = {
        "stability": max(0.0, min(1.0, float(stability))),
        "similarity_boost": max(0.0, min(1.0, float(similarity))),
    }
    if not chosen_model.startswith("eleven_v4"):
        voice_settings["style"] = max(0.0, min(1.0, float(style)))
        voice_settings["use_speaker_boost"] = True
        voice_settings["speed"] = max(0.7, min(1.2, float(speed)))
    payload = json.dumps({
        "text": spoken_text,
        "model_id": chosen_model,
        "voice_settings": voice_settings,
    }).encode("utf-8")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{resolved_vid}?output_format=pcm_24000"
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "xi-api-key": key,
            "Content-Type": "application/json",
            "Accept": "application/octet-stream",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            pcm = resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"ElevenLabs API error HTTP {exc.code}: {body}") from exc
    if not pcm or len(pcm) < 2:
        raise RuntimeError("ElevenLabs API returned empty audio")
    if len(pcm) % 2:
        pcm = pcm[:-1]
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0


def _aggregate_el_words(alignment: dict) -> list[dict]:
    """Convert ElevenLabs character-level alignment arrays into word timings [{'word','start','end','prob'}]."""
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    words: list[dict] = []
    cur_chars: list[str] = []
    cur_s: float | None = None
    cur_e: float | None = None
    for ch, st, en in zip(chars, starts, ends):
        c = str(ch)
        if c.isspace():
            if cur_chars and cur_s is not None and cur_e is not None:
                words.append({"word": "".join(cur_chars), "start": round(float(cur_s), 3),
                              "end": round(max(float(cur_s) + 0.02, float(cur_e)), 3), "prob": 1.0})
                cur_chars, cur_s, cur_e = [], None, None
        else:
            if not cur_chars:
                cur_s = float(st)
            cur_chars.append(c)
            cur_e = float(en)
    if cur_chars and cur_s is not None and cur_e is not None:
        words.append({"word": "".join(cur_chars), "start": round(float(cur_s), 3),
                      "end": round(max(float(cur_s) + 0.02, float(cur_e)), 3), "prob": 1.0})
    return words


def synthesize_elevenlabs_with_timestamps(
    text: str,
    *,
    voice_id: str,
    model_id: str | None = None,
    speed: float = 1.0,
    stability: float = 0.40,
    similarity: float = 0.80,
    style: float = 0.15,
    api_key: str | None = None,
    cache_dir: Path | None = None,
):
    """Single-take ElevenLabs synthesis via /with-timestamps?output_format=pcm_24000 with optional SHA-256 disk cache."""
    import base64
    import hashlib
    import numpy as np

    resolved_vid = resolve_elevenlabs_voice_id(voice_id)
    chosen_model = (model_id or "eleven_v4").strip()
    spoken_text = expand_numbers_for_tts(text)
    cache_key = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        blob = json.dumps({
            "v": 2, "voice": resolved_vid, "model": chosen_model,
            "speed": round(float(speed), 3), "stability": round(float(stability), 3),
            "similarity": round(float(similarity), 3), "style": round(float(style), 3), "text": spoken_text,
        }, sort_keys=True, ensure_ascii=False).encode("utf-8")
        cache_key = hashlib.sha256(blob).hexdigest()
        pcm_p = cache_dir / f"{cache_key}.f32"
        ali_p = cache_dir / f"{cache_key}.words.json"
        if pcm_p.is_file() and ali_p.is_file():
            arr = np.fromfile(pcm_p, dtype=np.float32)
            words = json.loads(ali_p.read_text(encoding="utf-8"))
            if len(arr) > 0 and words:
                return arr, words

    if api_key is None:
        _load_dotenv()
    key = (api_key or os.environ.get("ELEVENLABS_API_KEY") or os.environ.get("XI_API_KEY") or "").strip()
    if not key:
        raise RuntimeError(
            "ELEVENLABS_API_KEY (or XI_API_KEY) is not set; export an ElevenLabs sk_... API key before running --engine elevenlabs"
        )
    if not key.startswith("sk_"):
        raise RuntimeError(
            "ELEVENLABS_API_KEY does not start with 'sk_' — do not pass the API Key ID; copy the secret key starting with 'sk_'"
        )
    voice_settings: dict[str, object] = {
        "stability": max(0.0, min(1.0, float(stability))),
        "similarity_boost": max(0.0, min(1.0, float(similarity))),
    }
    if not chosen_model.startswith("eleven_v4"):
        voice_settings["style"] = max(0.0, min(1.0, float(style)))
        voice_settings["use_speaker_boost"] = True
        voice_settings["speed"] = max(0.7, min(1.2, float(speed)))
    payload = json.dumps({
        "text": spoken_text,
        "model_id": chosen_model,
        "voice_settings": voice_settings,
    }).encode("utf-8")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{resolved_vid}/with-timestamps?output_format=pcm_24000"
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "xi-api-key": key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"ElevenLabs API error HTTP {exc.code}: {body}") from exc
    b64 = doc.get("audio_base64") or ""
    pcm = base64.b64decode(b64) if b64 else b""
    if len(pcm) % 2:
        pcm = pcm[:-1]
    if not pcm:
        raise RuntimeError("ElevenLabs /with-timestamps returned empty audio")
    arr = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    align = doc.get("alignment") or doc.get("normalized_alignment") or {}
    words = _aggregate_el_words(align)
    if cache_dir is not None and cache_key is not None and words:
        (cache_dir / f"{cache_key}.f32").write_bytes(arr.tobytes())
        (cache_dir / f"{cache_key}.words.json").write_text(json.dumps(words, indent=1), encoding="utf-8")
    return arr, words


def _resample_24k(wav, sr: int):
    import shutil
    import subprocess
    import numpy as np

    arr = np.asarray(wav, dtype=np.float32)
    if arr.ndim > 1:
        arr = arr.mean(axis=-1)
    if sr == TARGET_SR or len(arr) == 0:
        return arr
    links = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
    ffmpeg = shutil.which("ffmpeg") or (str(links) if links.is_file() else None)
    if ffmpeg:
        r = subprocess.run(
            [ffmpeg, "-nostdin", "-v", "error", "-f", "f32le", "-ar", str(int(sr)), "-ac", "1", "-i", "pipe:0",
             "-af", f"aresample={TARGET_SR}:resampler=soxr:precision=28", "-f", "f32le", "pipe:1"],
            input=arr.tobytes(), capture_output=True, timeout=60,
        )
        if r.returncode == 0 and r.stdout:
            return np.frombuffer(r.stdout, dtype=np.float32).copy()
    raise RuntimeError(f"anti-aliased resampling to {TARGET_SR} Hz failed (ffmpeg soxr unavailable)")


def main() -> None:
    p = argparse.ArgumentParser(description="TTS (Kokoro-82M, Qwen3-TTS, or ElevenLabs): text -> WAV (24 kHz)")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("text", nargs="?", help="text to speak")
    src.add_argument("--file", help="read the text from a UTF-8 file")
    src.add_argument("--plan", help="JSON plan of items spoken one by one into <out stem>_NN.wav")
    p.add_argument("-o", "--out", required=True, help="output .wav path")
    p.add_argument("--engine", choices=("kokoro", "elevenlabs"), default="kokoro", help="TTS backend (default kokoro)")
    p.add_argument("--model", help="model id/repo override (e.g. eleven_flash_v2_5)")
    p.add_argument("--instruct", default="Clear, gripping documentary narrator, crisp diction.",
                   help="optional style note")
    p.add_argument("--stability", type=float, default=0.40, help="ElevenLabs voice stability (0.0-1.0, default 0.40)")
    p.add_argument("--similarity", type=float, default=0.80, help="ElevenLabs similarity_boost (0.0-1.0, default 0.80)")
    p.add_argument("--style", type=float, default=0.15, help="ElevenLabs style exaggeration (0.0-1.0, default 0.15)")
    p.add_argument("--voice", default="af_heart",
                   help="voice id (Kokoro, Qwen3 speaker, or ElevenLabs name/voice_id)")
    p.add_argument("--speed", type=float, default=1.0, help="speaking speed (default 1.0)")
    p.add_argument("--lang", default="a", help="a = US English (default), b = UK English")
    a = p.parse_args()

    items = None
    if a.plan:
        items = json.loads(Path(a.plan).read_text(encoding="utf-8")).get("items") or []
        if not items or any(not str(it.get("text") or "").strip() for it in items):
            sys.exit("yt-tts: the plan needs at least one item and every item needs text")
        text = None
    else:
        text = Path(a.file).read_text(encoding="utf-8") if a.file else a.text
        if not text or not text.strip():
            sys.exit("yt-tts: no text given")

    import numpy as np
    import soundfile as sf

    if a.engine == "elevenlabs":
        device = "api"

        def speak(what: str, speed: float, instruct: str | None = None, stability: float | None = None):
            return synthesize_elevenlabs(
                what,
                voice_id=a.voice,
                model_id=a.model,
                speed=speed,
                stability=a.stability if stability is None else float(stability),
                similarity=a.similarity,
                style=a.style,
            )
    else:
        import torch
        from kokoro import KPipeline

        device = "cuda" if torch.cuda.is_available() else "cpu"
        pipe = KPipeline(lang_code=a.lang, repo_id="hexgrad/Kokoro-82M", device=device)

        def speak(what: str, speed: float, instruct: str | None = None, stability: float | None = None):
            parts = []
            for result in pipe(what, voice=a.voice, speed=speed):
                audio = result.audio if hasattr(result, "audio") else result[2]
                if audio is None:
                    continue
                parts.append(audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio))
            if not parts:
                sys.exit("yt-tts: Kokoro produced no audio")
            return np.concatenate(parts)

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if items is not None:
        total = 0.0
        for k, it in enumerate(items):
            wav = speak(str(it["text"]), float(it.get("speed") or a.speed), it.get("instruct"), it.get("stability"))
            sf.write(str(out.with_name(f"{out.stem}_{k:02d}.wav")), np.clip(wav, -1.0, 1.0), TARGET_SR)
            total += len(wav) / TARGET_SR
        print(f"yt-tts: wrote {len(items)} items next to {out} ({total:.2f}s, engine={a.engine}, voice={a.voice}, device={device})")
        return

    wav = speak(text, a.speed, a.instruct)
    sf.write(str(out), np.clip(wav, -1.0, 1.0), TARGET_SR)
    print(f"yt-tts: wrote {out} ({len(wav) / TARGET_SR:.2f}s, engine={a.engine}, voice={a.voice}, device={device})")


if __name__ == "__main__":
    main()
