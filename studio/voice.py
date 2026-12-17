"""Kokoro voiceover and word timings, through the existing creator-tools CLIs (child processes free the GPU)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Callable

from .config import SCRIPTS, VENV_PY
from .media import run


def make_voice(
    text: str,
    workdir: Path,
    *,
    voice: str,
    speed: float,
    engine: str = "kokoro",
    model: str | None = None,
    instruct: str | None = None,
    stability: float | None = None,
    similarity: float | None = None,
) -> Path:
    from .values import guard

    guard(text)  # an unexpanded placeholder must never be spoken
    txt = workdir / "narration.txt"
    txt.write_text(text, encoding="utf-8")
    wav = workdir / "vo.wav"
    cmd = [
        str(VENV_PY), str(SCRIPTS / "tts.py"), "--file", str(txt), "-o", str(wav),
        "--engine", engine, "--voice", voice, "--speed", f"{speed}",
    ]
    if model:
        cmd += ["--model", model]
    if instruct:
        cmd += ["--instruct", instruct]
    if stability is not None:
        cmd += ["--stability", f"{stability}"]
    if similarity is not None:
        cmd += ["--similarity", f"{similarity}"]
    run(cmd, timeout=900)
    trim_leading_silence(wav)
    level_opening(wav)
    return wav


# shorts v2 (2026-12-13): speech started within 0.05 s of the first frame. Whole-sentence Shorts (2026-12-16): the
# first word hit at once and loud ("sharp, high, shouting"), so speech now starts LEAD_IN_SEC in.
SPEECH_THRESHOLD = 0.02   # peak amplitude (about -34 dBFS) that counts as speech
SPEECH_WINDOW_SEC = 0.005
PRE_ROLL_SEC = 0.02       # kept before each beat's first speech when beats are cut and joined
LEAD_IN_SEC = 0.15        # silence before the Short's first word


def trim_leading_silence(wav: Path) -> float:
    """Set the silence before the first speech in `wav` to LEAD_IN_SEC, in place (same rate and sample format): cut
    what is longer, pad what is shorter. Returns the seconds the speech moved earlier (negative when padded; 0.0 for
    a silent file)."""
    import numpy as np
    import soundfile as sf

    info = sf.info(str(wav))
    data, rate = sf.read(str(wav), always_2d=True)
    loud = np.abs(data).max(axis=1) > SPEECH_THRESHOLD
    if not loud.any():
        return 0.0
    win = max(1, int(rate * SPEECH_WINDOW_SEC))
    first = int(np.argmax(loud)) // win * win
    cut = first - int(rate * LEAD_IN_SEC)
    if cut == 0:
        return 0.0
    if cut > 0:
        out = data[cut:].copy()
        k = min(len(out), max(1, int(rate * EDGE_FADE_SEC)))
        ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(k) / k)
        out[:k] *= ramp[:, None]
    else:
        out = np.concatenate([np.zeros((-cut, data.shape[1])), data])
    sf.write(str(wav), out if out.shape[1] > 1 else out[:, 0], rate, subtype=info.subtype)
    return cut / rate


LOOP_SEAM_TAIL_SEC = 0.08  # loop Shorts: silence kept after the last word; with LEAD_IN_SEC the seam stays <= 0.25 s


def edge_silence(wav: Path) -> tuple[float, float]:
    """Seconds of silence before the first and after the last speech in `wav` (whole length twice when silent)."""
    import numpy as np
    import soundfile as sf

    data, rate = sf.read(str(wav), always_2d=True)
    loud = np.abs(data).max(axis=1) > SPEECH_THRESHOLD
    if not loud.any():
        return len(data) / rate, len(data) / rate
    last = len(loud) - 1 - int(np.argmax(loud[::-1]))
    return int(np.argmax(loud)) / rate, (len(loud) - 1 - last) / rate


def trim_trailing_silence(wav: Path, keep_sec: float) -> float:
    """Set the silence after the last speech in `wav` to `keep_sec`, in place (cut or pad, short fade-out kept).
    Returns the seconds removed (negative when padded; 0.0 for a silent file)."""
    import numpy as np
    import soundfile as sf

    info = sf.info(str(wav))
    data, rate = sf.read(str(wav), always_2d=True)
    loud = np.abs(data).max(axis=1) > SPEECH_THRESHOLD
    if not loud.any():
        return 0.0
    end = len(loud) - int(np.argmax(loud[::-1])) + int(rate * keep_sec)
    if end <= len(data):
        out = data[:end].copy()
        k = min(len(out), max(1, int(rate * EDGE_FADE_SEC)))
        out[-k:] *= (0.5 + 0.5 * np.cos(np.pi * np.arange(k) / k))[:, None]
    else:
        out = np.concatenate([data, np.zeros((end - len(data), data.shape[1]))])
    sf.write(str(wav), out if out.shape[1] > 1 else out[:, 0], rate, subtype=info.subtype)
    return (len(data) - len(out)) / rate


def level_opening(wav: Path, *, window: float = 0.6, ramp: float = 0.3, fade: float = 0.04,
                  min_body: float = 1.5) -> float:
    """Turn the first `window` seconds of speech down to the level of the rest, in place (measured 2026-12-16: the
    opening was +2.7 dB over the body on average across 40 renders). Levels are medians of 50 ms RMS over voiced
    frames; the gain is never above 1, returns to 1 over `ramp` seconds, and the first word fades in over `fade`.
    Returns the dB applied (<= 0); 0.0 and unchanged when the opening is not louder, the file is silent, or less than
    `min_body` seconds follow the window."""
    import numpy as np
    import soundfile as sf

    info = sf.info(str(wav))
    data, rate = sf.read(str(wav), always_2d=True)
    mono = np.abs(data).max(axis=1)
    loud = np.flatnonzero(mono > SPEECH_THRESHOLD)
    if not len(loud):
        return 0.0
    s0, s1 = int(loud[0]), int(loud[0]) + int(rate * window)
    if len(data) - s1 < rate * min_body:
        return 0.0
    hop = int(rate * 0.05)

    def level(a: int, b: int) -> float:
        n = (b - a) // hop
        seg = data[a:a + n * hop].mean(axis=1).reshape(n, hop)
        voiced = np.abs(seg).max(axis=1) > SILENCE_THRESHOLD
        return float(np.median(np.sqrt((seg[voiced] ** 2).mean(axis=1)))) if voiced.any() else 0.0

    opening, body = level(s0, s1), level(s1, len(data))
    if opening <= 0 or body <= 0 or body >= opening:
        return 0.0
    g = body / opening
    env = np.ones(len(data))
    env[:s1] = g
    r = min(len(data) - s1, int(rate * ramp))
    env[s1:s1 + r] = g + (1 - g) * np.arange(r) / r
    f = int(rate * fade)
    env[s0:s0 + f] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(f) / f)
    sf.write(str(wav), (data * env[:, None]) if data.shape[1] > 1 else data[:, 0] * env, rate, subtype=info.subtype)
    return round(20 * float(np.log10(g)), 2)


def make_captions(wav: Path, workdir: Path, *, align_text: Path | None = None) -> tuple[Path, list[dict]]:
    cmd = [str(VENV_PY), str(SCRIPTS / "captions.py"), str(wav), "--out-dir", str(workdir), "--language", "en",
           "--words", "3", "--upper", "--words-only"]
    if align_text is not None:
        cmd += ["--align-text", str(align_text)]
    run(cmd, timeout=900)
    ass = workdir / f"{wav.stem}.ass"
    words = json.loads((workdir / f"{wav.stem}.words.json").read_text(encoding="utf-8"))
    if not words:
        raise RuntimeError("captions produced no words")
    return ass, words


# ---- viral craft v2 (2026-12-13): the voice is spoken beat by beat and its dead air is cut --------------------------
# Measured on the last three whole-script renders (32.5 s each): 6-7 pauses of 0.25 s or more per Short (2.3-2.8 s in
# all, the longest 0.62-0.99 s) and 0.65 s of silence after the last word, which sat between the end and the loop
# back to the first line. Speaking each beat on its own makes the pause between two beats the editor's choice, and
# tighten_dead_air shortens the pauses inside a beat. Everything here runs BEFORE the recognizer times the words, so
# captions, cuts and sound effects are all placed on the tightened voice.
SILENCE_THRESHOLD = 0.012   # peak amplitude (about -38 dBFS) under which a 5 ms window counts as silence
GAP_MAX_SEC = 0.24          # an inner pause longer than this is dead air ...
GAP_KEEP_SEC = 0.09         # ... and is shortened to this (default fallback)
ROLE_GAP_KEEP = {           # prosodic breathing room per beat role
    "hook": 0.08,
    "setup": 0.11,
    "twist": 0.14,
    "mechanism": 0.11,
    "escalation": 0.09,
    "climax": 0.14,
    "payoff": 0.12,
    "loop": 0.08,
}
SPLICE_FADE_SEC = 0.014     # raised-cosine crossfade over every splice: no click
BEAT_GAP_SEC = 0.10         # silence between two beats (legacy fast standard)
TWIST_GAP_SEC = 0.24        # Wave-1 held breath before twist (240ms omission-MMN break)
CLIMAX_GAP_SEC = 0.28       # Wave-2 total silence blackout before climax (280ms RAS contrast reset)
POST_ANCHOR_GAP_SEC = 0.34  # Rey 2019 320-400ms cognitive consolidation gap after anchor/twist figure
DEEP70S_SILENCE_THRESHOLD = 0.005  # -46 dBFS: never mistake quiet 'sh'/'f'/'s' fricatives ('shield') for silence
DEEP70S_GAP_MAX_SEC = 0.48  # preserve natural 0.30-0.45s Kokoro sentence breaths untouched
DEEP70S_GAP_KEEP_SEC = 0.34
DEEP70S_BEAT_GAP_SEC = 0.34 # 340ms natural documentary air between beats so facts sink in (l8LWu_8ww0w tempo)
DEEP70S_TWIST_GAP_SEC = 0.38
DEEP70S_CLIMAX_GAP_SEC = 0.42
TAIL_PAD_SEC = 0.08         # kept after the last speech of a beat, so a word's end is not clipped
EDGE_FADE_SEC = 0.004
HOOK_SPEED, TWIST_SPEED, CLIMAX_SPEED, LOOP_SPEED = 1.02, 0.97, 0.94, 1.01
ROLE_SPEED_FACTORS = {
    "hook": 1.02,
    "setup": 0.99,
    "twist": 0.96,
    "mechanism": 0.98,
    "escalation": 1.00,
    "climax": 0.94,
    "payoff": 0.97,
    "loop": 1.00,
}
ROLE_STABILITY_OFFSETS = {
    "hook": -0.06,
    "setup": +0.06,
    "twist": -0.06,
    "mechanism": +0.08,
    "escalation": -0.04,
    "climax": -0.08,
    "payoff": +0.03,
    "loop": -0.04,
}
MAX_SPEED = 1.3


def silent_runs(mono: "np.ndarray", rate: int, *, threshold: float = SILENCE_THRESHOLD,
                window: float = SPEECH_WINDOW_SEC) -> list[tuple[int, int]]:
    """(start, end) sample ranges where every 5 ms window's peak is under `threshold`."""
    import numpy as np

    win = max(1, int(rate * window))
    n = len(mono) // win
    if n == 0:
        return []
    quiet = np.abs(mono[:n * win]).reshape(n, win).max(axis=1) < threshold
    runs, start = [], None
    for k, q in enumerate(quiet):
        if q and start is None:
            start = k
        elif not q and start is not None:
            runs.append((start * win, k * win))
            start = None
    if start is not None:
        runs.append((start * win, len(mono)))
    return runs


def tighten_dead_air(data: "np.ndarray", rate: int, *, max_gap: float = GAP_MAX_SEC, keep: float = GAP_KEEP_SEC,
                     fade: float = SPLICE_FADE_SEC, threshold: float = SILENCE_THRESHOLD) -> tuple["np.ndarray", list[dict]]:
    """Shorten every inner silence longer than `max_gap` to exact `keep` seconds, cutting from its middle and
    crossfading the splice."""
    import numpy as np

    x = np.asarray(data, dtype=np.float64)
    f = max(1, int(rate * fade))
    keep_n = max(f, int(round(rate * keep)))
    side = (keep_n + f) // 2
    out, cuts, pos = [], [], 0
    for a, b in silent_runs(x, rate, threshold=threshold):
        if a == 0 or b >= len(x) or (b - a) <= int(rate * max_gap):
            continue
        cut0, cut1 = a + side, b - ((keep_n + f) - side)
        if cut1 - cut0 <= f or cut0 - f < pos:
            continue
        ramp = 0.5 - 0.5 * np.cos(np.pi * (np.arange(f) + 0.5) / f)
        out.append(x[pos:cut0 - f])
        out.append(x[cut0 - f:cut0] * ramp[::-1] + x[cut1:cut1 + f] * ramp)
        pos = cut1 + f
        cuts.append({"at": round(a / rate, 3), "was": round((b - a) / rate, 3), "now": round(keep_n / rate, 3)})
    out.append(x[pos:])
    return np.concatenate(out), cuts


def trim_edges(data: "np.ndarray", rate: int, *, pre: float = PRE_ROLL_SEC, tail: float = TAIL_PAD_SEC
               ) -> "np.ndarray":
    """The samples from just before the first speech to just after the last, with a short fade at both ends."""
    import numpy as np

    x = np.asarray(data, dtype=np.float64)
    loud_start = np.flatnonzero(np.abs(x) > SPEECH_THRESHOLD)
    if not len(loud_start):
        return x[:0]
    loud_end = np.flatnonzero(np.abs(x) > SILENCE_THRESHOLD * 0.35)
    last_idx = int(loud_end[-1]) if len(loud_end) else int(loud_start[-1])
    a = max(0, int(loud_start[0]) - int(rate * pre))
    b = min(len(x), last_idx + 1 + int(rate * tail))
    y = x[a:b].copy()
    k = min(len(y) // 2, max(1, int(rate * EDGE_FADE_SEC)))
    ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(k) / k)
    y[:k] *= ramp
    y[-k:] *= ramp[::-1]
    return y


def join_beats(parts: list["np.ndarray"], rate: int, gaps: list[float]) -> tuple["np.ndarray", list[list[float]]]:
    """Beats laid end to end with gaps[i] seconds of silence before beat i (gaps[0] is ignored: the voice starts on
    frame 0). Returns (samples, [[start, end] of each beat in seconds])."""
    import numpy as np

    out, bounds, pos = [], [], 0
    for i, p in enumerate(parts):
        if i:
            pad = int(rate * gaps[i])
            out.append(np.zeros(pad))
            pos += pad
        out.append(p)
        bounds.append([round(pos / rate, 4), round((pos + len(p)) / rate, 4)])
        pos += len(p)
    return (np.concatenate(out) if out else np.zeros(0)), bounds


def beat_speeds(n: int, base: float, twist: int | None, *, climax: int | None = None) -> list[float]:
    """Speaking speed of each beat: the hook a little faster, the twist/climax slower for gravitas, the
    closing loop line a little faster again."""
    out = [base] * n
    if n:
        out[0] = base * HOOK_SPEED
        out[-1] = base * LOOP_SPEED
    if twist is not None and 0 < twist < n - 1:
        out[twist] = base * TWIST_SPEED
    if climax is not None and 0 < climax < n - 1:
        out[climax] = base * CLIMAX_SPEED
    return [round(min(MAX_SPEED, s), 3) for s in out]


def role_prosody(
    roles: list[str | None] | None,
    n: int,
    base_speed: float,
    base_stability: float | None,
    *,
    twist: int | None = None,
    climax: int | None = None,
) -> tuple[list[float], list[float | None]]:
    """Per-beat (speeds, stabilities) driven by narrative role so 70s delivery never habituates into monotone."""
    if not roles or all(r is None for r in roles):
        return beat_speeds(n, base_speed, twist, climax=climax), [base_stability] * n
    speeds: list[float] = []
    stabs: list[float | None] = []
    for i in range(n):
        role = roles[i] if i < len(roles) else None
        if i == climax and role is None:
            role = "climax"
        elif i == twist and role is None:
            role = "twist"
        factor = ROLE_SPEED_FACTORS.get(role or "", 1.0)
        speeds.append(round(min(MAX_SPEED, max(0.75, base_speed * factor)), 3))
        if base_stability is None:
            stabs.append(None)
        else:
            off = ROLE_STABILITY_OFFSETS.get(role or "", 0.0)
            stabs.append(round(min(0.95, max(0.15, base_stability + off)), 3))
    return speeds, stabs


def beat_gaps(
    n: int,
    twist: int | None,
    *,
    climax: int | None = None,
    anchor_after: int | None = None,
    deep_70s: bool = False,
    holds: list[float] | None = None,
) -> list[float]:
    base_gap = DEEP70S_BEAT_GAP_SEC if deep_70s else BEAT_GAP_SEC
    tw_gap = DEEP70S_TWIST_GAP_SEC if deep_70s else TWIST_GAP_SEC
    cx_gap = DEEP70S_CLIMAX_GAP_SEC if deep_70s else CLIMAX_GAP_SEC
    out = [0.0]
    for i in range(1, n):
        if climax is not None and i == climax:
            out.append(cx_gap)
        elif twist is not None and i == twist:
            out.append(tw_gap)
        else:
            out.append(base_gap)
    if anchor_after is not None and 0 <= anchor_after + 1 < n and (anchor_after + 1) not in (twist, climax):
        out[anchor_after + 1] = max(base_gap, POST_ANCHOR_GAP_SEC)
    for i, hold in enumerate((holds or [])[: n - 1]):   # a listen pause after beat i is the silence before beat i+1
        out[i + 1] = max(out[i + 1], float(hold))
    return out


def select_voice(default_voice: str, pool: list[str], topic_key: str) -> str:
    """Deterministically rotate voices across a verified pool by topic_key to prevent single-voice monotonicity."""
    clean = [v.strip() for v in pool if v and v.strip()]
    if not clean:
        return default_voice
    import hashlib
    idx = hashlib.sha256(str(topic_key).encode("utf-8")).digest()[0] % len(clean)
    return clean[idx]


def make_voice_beats(
    beats: list[str],
    workdir: Path,
    *,
    voice: str,
    speed: float,
    twist: int | None = None,
    climax: int | None = None,
    anchor_after: int | None = None,
    engine: str = "kokoro",
    model: str | None = None,
    instruct: str | None = None,
    roles: list[str | None] | None = None,
    stability: float | None = None,
    similarity: float | None = None,
    deep_70s: bool | None = None,
    holds: list[float] | None = None,
) -> tuple[Path, dict]:
    """Speak the Short beat by beat (one TTS child process), cut the dead air inside each beat, and join the beats with
    chosen gaps into vo.wav (24 kHz mono). Returns (wav, info): info["beats"] are the exact [start, end] of each
    beat, info["cuts"] the shortened pauses."""
    import numpy as np
    import soundfile as sf

    from .values import guard

    guard(*beats)  # an unexpanded placeholder must never be spoken
    (workdir / "narration.txt").write_text(" ".join(b.strip() for b in beats), encoding="utf-8")
    is_deep70s = bool(roles and any(r in ("escalation", "climax", "payoff") for r in roles if r)) if deep_70s is None else bool(deep_70s)
    speeds, stabs = role_prosody(roles, len(beats), speed, stability, twist=twist, climax=climax)
    gaps = beat_gaps(len(beats), twist, climax=climax, anchor_after=anchor_after, deep_70s=is_deep70s, holds=holds)
    insts = [instruct] * len(beats)
    plan = workdir / "vo_plan.json"
    plan.write_text(json.dumps({
        "voice": voice,
        "engine": engine,
        "items": [
            {
                "text": b.strip(),
                "speed": s,
                **({"instruct": ins} if ins else {}),
                **({"stability": st} if st is not None else {}),
            }
            for b, s, ins, st in zip(beats, speeds, insts, stabs)
        ],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    wav = workdir / "vo.wav"
    cmd = [
        str(VENV_PY), str(SCRIPTS / "tts.py"), "--plan", str(plan), "-o", str(wav),
        "--engine", engine, "--voice", voice, "--speed", f"{speed}",
    ]
    if model:
        cmd += ["--model", model]
    if instruct:
        cmd += ["--instruct", instruct]
    if stability is not None:
        cmd += ["--stability", f"{stability}"]
    if similarity is not None:
        cmd += ["--similarity", f"{similarity}"]
    run(cmd, timeout=900)
    parts, cuts, rate = [], [], 24000
    for k in range(len(beats)):
        piece = wav.with_name(f"{wav.stem}_{k:02d}.wav")
        data, rate = sf.read(str(piece), always_2d=True)
        tail_pad = 0.14 if k == len(beats) - 1 else TAIL_PAD_SEC
        mono = trim_edges(data.mean(axis=1), rate, tail=tail_pad)
        if not len(mono):
            raise RuntimeError(f"the voice produced no speech for beat {k + 1}")
        role_name = (roles[k] if roles and k < len(roles) else "") or ""
        if is_deep70s:
            keep_sec = max(DEEP70S_GAP_KEEP_SEC, ROLE_GAP_KEEP.get(role_name, DEEP70S_GAP_KEEP_SEC))
            mono, beat_cuts = tighten_dead_air(
                mono, rate, max_gap=DEEP70S_GAP_MAX_SEC, keep=keep_sec, threshold=DEEP70S_SILENCE_THRESHOLD
            )
        else:
            keep_sec = ROLE_GAP_KEEP.get(role_name, GAP_KEEP_SEC)
            mono, beat_cuts = tighten_dead_air(mono, rate, keep=keep_sec)
        cuts += [{"beat": k + 1, **c} for c in beat_cuts]
        parts.append(mono)
        piece.unlink()
    joined, bounds = join_beats(parts, rate, gaps)
    sf.write(str(wav), np.clip(joined, -1.0, 1.0), rate, subtype="PCM_16")
    opening_db = level_opening(wav)
    moved = trim_leading_silence(wav)  # the lead-in moves every beat by the same amount
    bounds = [[round(s - moved, 3), round(e - moved, 3)] for s, e in bounds]
    info = {"beats": bounds, "opening_db": opening_db, "lead_in_sec": LEAD_IN_SEC, "speeds": speeds, "stabilities": stabs, "gaps": gaps, "cuts": cuts,
            "removed_sec": round(sum(c["was"] - c["now"] for c in cuts), 3)}
    (workdir / "vo.beats.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    return wav, info


def voice_code_sha() -> str:
    """sha256 of the code that turns text into vo.wav (this module and scripts/tts.py): a change to either makes new
    voices instead of reusing ones the old code made."""
    h = hashlib.sha256()
    for p in (Path(__file__), SCRIPTS / "tts.py"):
        h.update(p.read_bytes())
    return h.hexdigest()


def cached_voice(make: Callable[[], Any], workdir: Path, cache_dir: Path, shape: dict) -> tuple[Any, str, bool]:
    """(make()'s result, key, reused): run `make` once per `shape` (everything that shapes the voice) and reuse it after.
    The files `make` writes into `workdir` are stored under the key and copied back into a later `workdir`, so
    `studio check --voice` and `studio render` judge and use the very same take (an ElevenLabs take is paid for once)."""
    key = hashlib.sha256(json.dumps({**shape, "code": voice_code_sha()}, sort_keys=True,
                                    ensure_ascii=False).encode("utf-8")).hexdigest()[:32]
    store = cache_dir / key
    if (store / "result.json").is_file():
        for f in store.iterdir():
            if f.name != "result.json":
                shutil.copy2(f, workdir / f.name)
        return json.loads((store / "result.json").read_text(encoding="utf-8")), key, True
    before = {p.name for p in workdir.iterdir()}
    result = make()
    tmp = cache_dir / f".{key}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for p in workdir.iterdir():
        if p.is_file() and p.name not in before:
            shutil.copy2(p, tmp / p.name)
    (tmp / "result.json").write_text(json.dumps(result), encoding="utf-8")
    if store.exists():  # another run stored the same key meanwhile; theirs is as good as ours
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        tmp.rename(store)
    return result, key, False


def spoken_word_count(text: str) -> int:
    """Count spoken words after expanding numeric literals (`12.5`, `156`, `24,000`) to words."""
    root = str(SCRIPTS.parent)
    if root not in sys.path:
        sys.path.insert(0, root)
    from scripts.tts import expand_numbers_for_tts

    expanded = expand_numbers_for_tts(text)
    return len(re.findall(r"[A-Za-z0-9']+", expanded))


def apply_pronunciation(beats: list[str], extra: dict[str, str] | None = None) -> tuple[list[str], list[dict]]:
    """Build pronunciation plans per beat, returning `(spoken_beats, plans)` for caption restoration."""
    from . import pronounce

    plans = [pronounce.say_plan(b, extra=extra) for b in beats]
    return [p["spoken"] for p in plans], plans


def audit_voice_wav(
    wav: Path,
    word_count: int,
    *,
    wpm_min: float = 155.0,
    wpm_max: float = 190.0,
    max_silence_pct: float = 32.0,
    min_presence_pct: float = 2.0,
) -> dict:
    """Data-backed objective voice quality gate: speaking pace (WPM), silence fraction, and 2-5 kHz presence."""
    import numpy as np
    import soundfile as sf

    data, sr = sf.read(str(wav), always_2d=True)
    x = data.mean(axis=1).astype(np.float64)
    if len(x):
        x = x - float(np.mean(x))  # remove DC offset before spectral/VAD checks
    dur = len(x) / float(sr) if sr else 0.0
    rms_lin = float(np.sqrt(np.mean(x**2))) if len(x) else 0.0
    rms_db = round(float(20.0 * np.log10(rms_lin + 1e-12)), 1) if len(x) else -120.0
    peak_lin = float(np.max(np.abs(data))) if len(data) else 0.0
    peak_db = round(float(20.0 * np.log10(peak_lin + 1e-12)), 1) if len(data) else -120.0
    hop = max(1, int(sr * 0.02))
    sil_thresh = min(10.0 ** (-35.0 / 20.0), max(10.0 ** (-48.0 / 20.0), rms_lin * 10.0 ** (-22.0 / 20.0)))
    frames = [float(np.sqrt(np.mean(x[i:i + hop] ** 2))) for i in range(0, max(0, len(x) - hop + 1), hop)]
    silence_pct = round(100.0 * sum(1 for f in frames if f < sil_thresh) / max(len(frames), 1), 1)
    spec = np.abs(np.fft.rfft(x)) if len(x) else np.zeros(1)
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr) if len(x) else np.zeros(1)
    speech_band = freqs >= 80.0
    e_total = float(np.sum(spec[speech_band] ** 2)) + 1e-12
    e_voiced = float(np.sum(spec[(freqs >= 70) & (freqs <= 350)] ** 2)) / e_total
    e_low = float(np.sum(spec[(freqs >= 80) & (freqs <= 250)] ** 2)) / e_total
    e_pres = float(np.sum(spec[(freqs >= 2000) & (freqs <= 5000)] ** 2)) / e_total
    low_pct = round(100.0 * e_low, 1)
    pres_pct = round(100.0 * e_pres, 1)
    voiced_pct = round(100.0 * e_voiced, 1)
    clipped_frac = float(np.mean(np.abs(data.mean(axis=1)) >= 0.995)) if len(data) else 0.0
    wpm = round(float(word_count) / (dur / 60.0), 1) if dur > 0 else 0.0

    problems: list[str] = []
    if wpm < wpm_min:
        problems.append(f"VOICE_TOO_SLOW_WPM:{wpm:.1f} < {wpm_min:.1f}")
    if wpm > wpm_max:
        problems.append(f"VOICE_TOO_FAST_WPM:{wpm:.1f} > {wpm_max:.1f}")
    if silence_pct > max_silence_pct:
        problems.append(f"VOICE_TOO_MUCH_SILENCE:{silence_pct:.1f}% > {max_silence_pct:.1f}%")
    if pres_pct < min_presence_pct:
        problems.append(f"VOICE_MUFFLED_LOW_PRESENCE:{pres_pct:.1f}% < {min_presence_pct:.1f}%")
    if voiced_pct < 8.0:
        problems.append(f"VOICE_NO_FUNDAMENTAL_NOISE:{voiced_pct:.1f}% < 8.0%")
    if clipped_frac > 0.01:
        problems.append(f"VOICE_CLIPPED:{100.0 * clipped_frac:.1f}% samples clipped")

    return {
        "passed": not problems,
        "problems": problems,
        "duration_sec": round(dur, 2),
        "words": int(word_count),
        "wpm": wpm,
        "silence_pct": silence_pct,
        "rms_db": rms_db,
        "peak_db": peak_db,
        "low_80_250_pct": low_pct,
        "presence_2_5k_pct": pres_pct,
        "voiced_70_350_pct": voiced_pct,
        "clipped_pct": round(100.0 * clipped_frac, 2),
    }
