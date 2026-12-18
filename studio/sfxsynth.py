"""The studio's own audio pack: three music beds, six sound effects and the zoom-out ladder's build-ups and notes,
synthesized here from arithmetic.

Nothing is sampled, downloaded or copied from a recording: every sample is a sum of sines and seeded noise written by
this file, so the result is ours to dedicate to the public domain (CC0). The pack lives in studio_data/audio/ and each
file is registered with its SHA-256 in studio/music_library.yaml; studio.audio.verify_track refuses a file whose bytes
differ from the registered hash, so a rebuilt file only counts after `studio audio-pack --build` re-registers it.

Deterministic: the same code on the same numpy gives the same bytes (noise comes from a seeded generator's uniform
stream; there is no clock, no random seed from the OS, and the WAV header carries no date).
"""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any, Callable

import numpy as np

SR = 48000
LICENSE = "CC0"
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
ARTIST = "creator-tools studio (synthesized by studio/sfxsynth.py)"
BED_SEC = 84.0         # exceeds deep_70s qc max_sec (80s) so no 70s Short hits a loop-fade hole
BED_RMS_DB = -20.0     # every bed leaves here at the same loudness, so the mixer's one bed gain fits all beds
BED_PEAK_DB = -3.0
TAU = 2 * np.pi


# ---- small DSP helpers (numpy only: scipy is not in the project venv) ----------------------------------------------
def _t(n: int) -> np.ndarray:
    return np.arange(n, dtype=np.float64) / SR


def _db(x: float) -> float:
    return float(10 ** (x / 20))


def _noise(n: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).random(n) * 2.0 - 1.0


def _fade(x: np.ndarray, fade_in: float, fade_out: float) -> np.ndarray:
    """Raised-cosine fades at both ends (x is (n,) or (n, 2)); a file that starts or ends off zero clicks."""
    y = np.array(x, dtype=np.float64, copy=True)
    for sec, head in ((fade_in, True), (fade_out, False)):
        k = min(len(y), int(sec * SR))
        if k <= 0:
            continue
        ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(k) / k)
        ramp = ramp if head else ramp[::-1]
        ramp = ramp[:, None] if y.ndim == 2 else ramp
        if head:
            y[:k] *= ramp
        else:
            y[-k:] *= ramp
    return y


def _stereo(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    return np.stack([left, right], axis=1)


def _peak_norm(x: np.ndarray, peak_db: float) -> np.ndarray:
    peak = float(np.abs(x).max())
    return x if peak <= 0 else x * (_db(peak_db) / peak)


def _rms_norm(x: np.ndarray, rms_db: float, peak_db: float) -> np.ndarray:
    rms = float(np.sqrt(np.mean(np.square(x))))
    y = x if rms <= 0 else x * (_db(rms_db) / rms)
    peak = float(np.abs(y).max())
    return y if peak <= _db(peak_db) else y * (_db(peak_db) / peak)


def _swept_band(x: np.ndarray, centre_hz: np.ndarray, width_oct: float, n_fft: int = 2048, hop: int = 512
                ) -> np.ndarray:
    """Band-pass whose centre moves in time: overlap-added FFT blocks, each multiplied by a bell (in octaves) around
    the centre frequency at the block's middle. This is the "filter sweep" of the whoosh and the riser."""
    n = len(x)
    pad = np.concatenate([np.zeros(n_fft), x, np.zeros(n_fft)])
    out, norm = np.zeros(len(pad)), np.zeros(len(pad))
    win = np.hanning(n_fft)
    freqs = np.maximum(np.fft.rfftfreq(n_fft, 1.0 / SR), 1.0)
    for start in range(0, len(pad) - n_fft, hop):
        mid = min(n - 1, max(0, start + n_fft // 2 - n_fft))
        mask = np.exp(-0.5 * (np.log2(freqs / float(centre_hz[mid])) / width_oct) ** 2)
        out[start:start + n_fft] += np.fft.irfft(np.fft.rfft(pad[start:start + n_fft] * win) * mask, n_fft) * win
        norm[start:start + n_fft] += win * win
    return (out / np.maximum(norm, 1e-9))[n_fft:n_fft + n]


def _pluck(freq: float, sec: float, cutoff: float, attack: float = 0.004, decay: float = 0.085,
           harmonics: int = 24) -> np.ndarray:
    """One synth note: a saw built from its harmonics, each turned down above `cutoff` (a low-pass without a filter),
    under a fast attack and an exponential decay."""
    tt = _t(int(sec * SR))
    tone = np.zeros(len(tt))
    for h in range(1, harmonics + 1):
        f = freq * h
        if f >= SR / 2:
            break
        tone += np.sin(TAU * f * tt) / h / (1.0 + (f / cutoff) ** 4)
    return tone * (1.0 - np.exp(-tt / attack)) * np.exp(-tt / decay)


def _add(dst: np.ndarray, src: np.ndarray, at: int, gain: float = 1.0) -> None:
    if at >= len(dst):
        return
    k = min(len(src), len(dst) - at)
    dst[at:at + k] += gain * src[:k]


# ---- music beds ----------------------------------------------------------------------------------------------------
def cosmic_tension_pulse(sec: float = BED_SEC) -> np.ndarray:
    """A-minor tension bed for the space channel: a 55/110 Hz sub drone, an eighth-note synth pulse at 112 BPM whose
    filter opens over the whole length, and a dark pad that swells with a faint shimmer on top."""
    n = int(sec * SR)
    t = _t(n)
    prog = t / sec
    sub = (np.sin(TAU * 55.0 * t) + 0.5 * np.sin(TAU * 110.0 * t + 0.3)) * (1.0 + 0.12 * np.sin(TAU * 0.08 * t))
    sub = np.tanh(1.4 * sub) / 1.4
    step = 60.0 / 112.0 / 2.0
    notes = (110.0, 110.0, 110.0, 110.0, 110.0, 110.0, 130.81, 98.0)
    accents = (1.0, 0.55, 0.75, 0.55, 0.9, 0.55, 0.75, 0.6)
    pulse = np.zeros(n)
    k = 0
    while k * step < sec:
        cutoff = 520.0 + 2400.0 * (k * step / sec) ** 1.5
        _add(pulse, _pluck(notes[k % 8], 0.26, cutoff), int(round(k * step * SR)), accents[k % 8])
        k += 1
    pulse *= 0.55 + 0.45 * prog
    # a soft off-beat tick (band-passed noise, 25 ms) keeps the rhythm audible where the low notes are not
    tick_t = _t(int(0.03 * SR))
    tick = _swept_band(_noise(len(tick_t), 23), np.full(len(tick_t), 5200.0), 0.5) * np.exp(-tick_t / 0.007)
    ticks = np.zeros(n)
    k = 0
    while (k + 0.5) * 2 * step < sec:
        _add(ticks, tick, int(round((k + 0.5) * 2 * step * SR)), 1.0 if k % 2 else 0.6)
        k += 1
    ticks *= 0.4 + 0.6 * prog
    pad = [np.zeros(n), np.zeros(n)]
    for i, f in enumerate((220.0, 261.63, 329.63, 440.0)):
        swell = 0.6 + 0.4 * np.sin(TAU * 0.07 * t + 1.7 * i)
        late = np.clip((prog - 0.35) / 0.3, 0.0, 1.0) if f == 440.0 else 1.0
        for side, det in ((0, -0.0015), (1, 0.0015)):
            pad[side] += np.sin(TAU * f * (1.0 + det) * t + 0.9 * i + side) * swell * late
    grow = 0.25 + 0.75 * prog
    trem = 0.5 + 0.5 * np.sin(TAU * 5.5 * t)
    shim = (np.sin(TAU * 1318.51 * t) + np.sin(TAU * 1760.0 * t + 1.0) + 0.6 * np.sin(TAU * 2637.02 * t)) * trem
    shim *= prog ** 2
    left = 0.26 * sub + 1.0 * pulse + 0.2 * pad[0] * grow + 0.05 * shim + 0.5 * ticks
    right = 0.26 * sub + 1.0 * pulse + 0.2 * pad[1] * grow + 0.05 * shim * np.cos(TAU * 0.11 * t) + 0.5 * ticks
    return _rms_norm(_fade(_stereo(left, right), 0.4, 0.6), BED_RMS_DB, BED_PEAK_DB)


def cosmic_wonder_drift(sec: float = BED_SEC) -> np.ndarray:
    """D-major/Lydian wonder & awe bed: warm phone-audible harmonics, 96 BPM bell/pluck Lydian arpeggio, and a gentle
    stereo pad that swells without overwhelming the narrator."""
    n = int(sec * SR)
    t = _t(n)
    prog = t / sec
    bass_roots = (73.42, 73.42, 82.41, 65.41)
    bass_idx = np.minimum((prog * 8).astype(int), 7) % 4
    bf = np.take(bass_roots, bass_idx)
    phase = TAU * np.cumsum(bf) / SR
    sub = np.tanh(1.25 * (np.sin(phase) + 0.55 * np.sin(2.0 * phase) + 0.30 * np.sin(3.0 * phase))) / 1.25

    step = 60.0 / 96.0 / 2.0
    arp_notes = (293.66, 369.99, 440.0, 554.37, 659.25, 440.0, 369.99, 739.99)
    arp = [np.zeros(n), np.zeros(n)]
    k = 0
    while k * step < sec - 0.15:
        cutoff = 900.0 + 1800.0 * (k * step / sec)
        note = _pluck(arp_notes[k % 8], 0.32, cutoff, attack=0.008, decay=0.14, harmonics=14)
        g = 0.9 if k % 4 == 0 else 0.58
        _add(arp[0], note, int(round(k * step * SR)), g * (0.9 if k % 2 == 0 else 0.55))
        _add(arp[1], note, int(round(k * step * SR)), g * (0.55 if k % 2 == 0 else 0.9))
        k += 1

    pad = [np.zeros(n), np.zeros(n)]
    for i, f in enumerate((146.83, 220.0, 293.66, 369.99)):
        swell = 0.65 + 0.35 * np.sin(TAU * 0.06 * t + 1.3 * i)
        for side, det in ((0, -0.0018), (1, 0.0018)):
            pad[side] += np.sin(TAU * f * (1.0 + det) * t + 0.7 * i + side) * swell

    chime_t = _t(int(1.4 * SR))
    chimes = [np.zeros(n), np.zeros(n)]
    at = 1.8
    idx = 0
    while at < sec - 1.5:
        cf = (1479.98, 1760.0, 1174.66, 1318.51)[idx % 4]
        bell = (np.sin(TAU * cf * chime_t) + 0.25 * np.sin(TAU * 2.0 * cf * chime_t)) * np.exp(-chime_t / 0.42) * (1.0 - np.exp(-chime_t / 0.004))
        _add(chimes[idx % 2], bell, int(at * SR), 0.75)
        _add(chimes[1 - idx % 2], bell, int(at * SR), 0.35)
        at += 2.5
        idx += 1

    grow = 0.4 + 0.6 * prog
    left = 0.32 * sub + 0.78 * arp[0] * (0.65 + 0.35 * prog) + 0.24 * pad[0] * grow + 0.16 * chimes[0]
    right = 0.32 * sub + 0.78 * arp[1] * (0.65 + 0.35 * prog) + 0.24 * pad[1] * grow + 0.16 * chimes[1]
    return _rms_norm(_fade(_stereo(left, right), 0.4, 0.6), BED_RMS_DB, BED_PEAK_DB)


def cosmic_deep_horizon(sec: float = BED_SEC) -> np.ndarray:
    """E-minor 104 BPM deep-space scale bed: missing-fundamental sub drone, progressive muted eighth-note pulse,
    stereo sonar pings, and airy fifth harmonics."""
    n = int(sec * SR)
    t = _t(n)
    prog = t / sec
    drone = np.sin(TAU * 82.41 * t) + 0.55 * np.sin(TAU * 164.81 * t + 0.4) + 0.30 * np.sin(TAU * 247.22 * t)
    drone = np.tanh(1.35 * drone * (0.9 + 0.1 * np.sin(TAU * 0.09 * t))) / 1.35

    step = 60.0 / 104.0 / 2.0
    notes = (82.41, 82.41, 98.0, 82.41, 123.47, 110.0, 82.41, 146.83)
    acc = (1.0, 0.5, 0.75, 0.55, 0.9, 0.6, 0.7, 0.8)
    pulse = np.zeros(n)
    k = 0
    while k * step < sec - 0.1:
        cutoff = 480.0 + 2100.0 * (k * step / sec) ** 1.3
        _add(pulse, _pluck(notes[k % 8], 0.24, cutoff, decay=0.08), int(round(k * step * SR)), acc[k % 8])
        k += 1

    tick_t = _t(int(0.028 * SR))
    tick = _swept_band(_noise(len(tick_t), 41), np.full(len(tick_t), 4400.0), 0.55) * np.exp(-tick_t / 0.006)
    ticks = np.zeros(n)
    k = 0
    while (k + 0.5) * 2 * step < sec:
        _add(ticks, tick, int(round((k + 0.5) * 2 * step * SR)), 0.85 if k % 2 == 0 else 0.5)
        k += 1

    ping_t = _t(int(1.2 * SR))
    pings = [np.zeros(n), np.zeros(n)]
    at = 1.0
    idx = 0
    while at < sec - 1.3:
        pf = 1318.51 if idx % 2 == 0 else 987.77
        sonar = np.sin(TAU * pf * ping_t) * np.exp(-ping_t / 0.45) * (1.0 - np.exp(-ping_t / 0.005))
        _add(pings[idx % 2], sonar, int(at * SR), 0.8)
        _add(pings[1 - idx % 2], sonar, int(at * SR), 0.3)
        at += 2.0
        idx += 1

    pad = [np.zeros(n), np.zeros(n)]
    for i, f in enumerate((164.81, 247.22, 329.63)):
        sw = 0.6 + 0.4 * np.sin(TAU * 0.08 * t + 1.4 * i)
        for side, det in ((0, -0.0014), (1, 0.0014)):
            pad[side] += np.sin(TAU * f * (1.0 + det) * t + 0.8 * i) * sw

    left = 0.28 * drone + 0.95 * pulse * (0.55 + 0.45 * prog) + 0.18 * pad[0] * (0.35 + 0.65 * prog) + 0.45 * ticks + 0.18 * pings[0]
    right = 0.28 * drone + 0.95 * pulse * (0.55 + 0.45 * prog) + 0.18 * pad[1] * (0.35 + 0.65 * prog) + 0.45 * ticks + 0.18 * pings[1]
    return _rms_norm(_fade(_stereo(left, right), 0.4, 0.6), BED_RMS_DB, BED_PEAK_DB)


def cosmic_dissonant_horizon(sec: float = BED_SEC) -> np.ndarray:
    """F-minor / unresolved fifth & subtle minor-second tension drift for 70s deep-space investigations."""
    n = int(sec * SR)
    t = _t(n)
    prog = t / sec
    drone = (
        np.sin(TAU * 65.41 * t)
        + 0.55 * np.sin(TAU * 130.81 * t + 0.25)
        + 0.32 * np.sin(TAU * 196.00 * t + 0.6)
    )
    drone = np.tanh(1.3 * drone * (0.92 + 0.08 * np.sin(TAU * 0.07 * t))) / 1.3
    step = 60.0 / 100.0 / 2.0
    notes = (65.41, 65.41, 98.00, 65.41, 103.83, 98.00, 69.30, 98.00)  # subtle Gb (69.30) tension inflection
    acc = (0.95, 0.45, 0.72, 0.50, 0.85, 0.55, 0.78, 0.60)
    pulse = np.zeros(n)
    k = 0
    while k * step < sec - 0.1:
        cutoff = 460.0 + 1900.0 * (k * step / sec) ** 1.4
        _add(pulse, _pluck(notes[k % 8], 0.25, cutoff, decay=0.085), int(round(k * step * SR)), acc[k % 8])
        k += 1
    tension_sw = 0.5 + 0.5 * np.sin(TAU * 0.055 * t)
    pad_l = (
        np.sin(TAU * 196.00 * t)
        + 0.55 * np.sin(TAU * 261.63 * t + 0.5)
        + 0.28 * tension_sw * np.sin(TAU * 277.18 * t + 1.1)
    )
    pad_r = (
        np.sin(TAU * 196.25 * t + 0.3)
        + 0.55 * np.sin(TAU * 261.95 * t + 0.8)
        + 0.28 * (1.0 - tension_sw) * np.sin(TAU * 277.50 * t + 1.4)
    )
    left = 0.30 * drone + 0.88 * pulse * (0.55 + 0.45 * prog) + 0.20 * pad_l * (0.4 + 0.6 * prog)
    right = 0.30 * drone + 0.88 * pulse * (0.55 + 0.45 * prog) + 0.20 * pad_r * (0.4 + 0.6 * prog)
    return _rms_norm(_fade(_stereo(left, right), 0.4, 0.6), BED_RMS_DB, BED_PEAK_DB)


def mystery_reveal_bed(sec: float = BED_SEC) -> np.ndarray:
    """D-minor "wait, why?" bed: a slowly beating drone, two eerie tones that trade places, a quiet tick-tock twice a
    second and sparse soft bells."""
    n = int(sec * SR)
    t = _t(n)
    drone = [np.zeros(n), np.zeros(n)]
    for f, g in ((73.42, 1.0), (110.0, 0.6), (146.83, 0.45)):
        drone[0] += g * np.sin(TAU * f * t)
        drone[1] += g * np.sin(TAU * (f + 0.3) * t + 0.4)
    cross = 0.5 + 0.5 * np.sin(TAU * 0.05 * t)
    eerie = np.sin(TAU * 349.23 * t) * cross + np.sin(TAU * 440.0 * t + 0.7) * (1.0 - cross)
    eerie *= 0.6 + 0.4 * np.sin(TAU * 0.31 * t)
    ticks = [np.zeros(n), np.zeros(n)]
    tt = _t(int(0.03 * SR))
    k = 0
    while k * 0.5 < sec:
        ping = np.sin(TAU * (2100.0 if k % 2 == 0 else 1650.0) * tt) * np.exp(-tt / 0.006)
        _add(ticks[k % 2], ping, int(k * 0.5 * SR), 1.0)
        _add(ticks[1 - k % 2], ping, int(k * 0.5 * SR), 0.35)
        k += 1
    rng = np.random.default_rng(1859)
    bells = [np.zeros(n), np.zeros(n)]
    bt = _t(int(1.6 * SR))
    at = 1.2
    while at < sec - 1.8:
        f = (587.33, 698.46, 880.0, 1174.66)[int(rng.random() * 4)]
        pan = float(rng.random())
        bell = (np.sin(TAU * f * bt) + 0.3 * np.sin(TAU * 2.76 * f * bt)) * np.exp(-bt / 0.45) * (1 - np.exp(-bt / 0.003))
        _add(bells[0], bell, int(at * SR), 1.0 - 0.7 * pan)
        _add(bells[1], bell, int(at * SR), 0.3 + 0.7 * pan)
        at += 2.0 + 2.0 * float(rng.random())
    left = 0.3 * drone[0] + 0.3 * eerie + 0.5 * ticks[0] + 0.45 * bells[0]
    right = 0.3 * drone[1] + 0.3 * eerie + 0.5 * ticks[1] + 0.45 * bells[1]
    return _rms_norm(_fade(_stereo(left, right), 0.4, 0.6), BED_RMS_DB, BED_PEAK_DB)


def economic_pulse_bed(sec: float = BED_SEC) -> np.ndarray:
    """Clean documentary pulse for the prices channel: a marimba figure in eighth notes at 100 BPM over a round bass
    on the quarters and a soft C-major pad."""
    n = int(sec * SR)
    t = _t(n)
    step = 60.0 / 100.0 / 2.0
    figure = (261.63, 329.63, 392.0, 329.63, 440.0, 392.0, 329.63, 392.0,
              293.66, 349.23, 440.0, 349.23, 392.0, 329.63, 293.66, 329.63)
    mt = _t(int(0.7 * SR))
    mar = [np.zeros(n), np.zeros(n)]
    k = 0
    while k * step < sec:
        f = figure[k % 16]
        note = (np.sin(TAU * f * mt) + 0.35 * np.sin(TAU * 3.93 * f * mt) * np.exp(-mt / 0.05)
                + 0.2 * np.sin(TAU * 2.0 * f * mt)) * np.exp(-mt / 0.22) * (1.0 - np.exp(-mt / 0.002))
        g = 1.0 if k % 4 == 0 else 0.7
        _add(mar[0], note, int(round(k * step * SR)), g * (0.85 if k % 2 == 0 else 0.55))
        _add(mar[1], note, int(round(k * step * SR)), g * (0.55 if k % 2 == 0 else 0.85))
        k += 1
    bass = np.zeros(n)
    roots = (65.41, 65.41, 55.0, 55.0, 43.65, 43.65, 49.0, 49.0)
    bt = _t(int(0.55 * SR))
    k = 0
    while k * 2 * step < sec:
        f = roots[(k // 4) % 8]
        _add(bass, (np.sin(TAU * f * bt) + 0.4 * np.sin(TAU * 2 * f * bt)) * np.exp(-bt / 0.25)
             * (1.0 - np.exp(-bt / 0.004)), int(round(k * 2 * step * SR)), 1.0 if k % 4 == 0 else 0.75)
        k += 1
    pad = sum(np.sin(TAU * f * t + i) for i, f in enumerate((130.81, 164.81, 196.0))) * (0.7 + 0.3 * np.sin(TAU * 0.06 * t))
    left = 0.5 * mar[0] + 0.7 * bass + 0.07 * pad
    right = 0.5 * mar[1] + 0.7 * bass + 0.07 * pad
    return _rms_norm(_fade(_stereo(left, right), 0.3, 0.6), BED_RMS_DB, BED_PEAK_DB)


# ---- sound effects -------------------------------------------------------------------------------------------------
def sfx_sub_drop() -> np.ndarray:
    """Cinematic impact: a sine falling from 80 to 32 Hz layered with 160-360 Hz phone-audible punch harmonics."""
    n = int(1.4 * SR)
    t = _t(n)
    freq = 32.0 + 48.0 * np.exp(-t / 0.16)
    phase = TAU * np.cumsum(freq) / SR
    wave = np.sin(phase) + 0.55 * np.sin(2.0 * phase) + 0.45 * np.sin(3.0 * phase) + 0.35 * np.sin(5.0 * phase)
    body = np.tanh(2.8 * wave * np.exp(-t / 0.42))
    punch_freq = 135.0 + 185.0 * np.exp(-t / 0.05)
    punch_phase = TAU * np.cumsum(punch_freq) / SR
    phone_punch = (np.sin(punch_phase) + 0.5 * np.sin(2.0 * punch_phase)) * np.exp(-t / 0.085) * 0.95
    click = _swept_band(_noise(n, 7), np.full(n, 1400.0), 1.2) * np.exp(-t / 0.012) * 3.0
    thud = _swept_band(_noise(n, 29), np.full(n, 280.0), 0.7) * np.exp(-t / 0.07) * 6.5
    x = 0.75 * body + 0.85 * phone_punch + 0.55 * click + 0.65 * thud
    return _peak_norm(_fade(_stereo(x, x), 0.0005, 0.25), -1.0)


def sfx_whoosh_fast() -> np.ndarray:
    """Air whoosh for a transition: noise through a band that sweeps up, loudest at 60% of its 0.32 s, moving from
    the left ear to the right."""
    n = int(0.32 * SR)
    t = _t(n)
    p = t / t[-1]
    centre = 350.0 * (7000.0 / 350.0) ** p
    air = _swept_band(_noise(n, 11), centre, 0.7)
    env = np.exp(-0.5 * ((p - 0.6) / 0.2) ** 2)
    x = air * env
    return _peak_norm(_fade(_stereo(x * np.cos(0.5 * np.pi * p), x * np.sin(0.5 * np.pi * p)), 0.01, 0.03), -3.0)


def sfx_riser_tension() -> np.ndarray:
    """1.8 s swell into a reveal: a tone and a noise band both climbing while the level grows, then a hard stop. The
    mixer ends it exactly on the twist."""
    n = int(1.8 * SR)
    t = _t(n)
    p = t / t[-1]
    freq = 180.0 * (1700.0 / 180.0) ** p
    phase = TAU * np.cumsum(freq) / SR
    tone = np.sin(phase) + 0.5 * np.sin(2.0 * phase + 0.4)
    air = _swept_band(_noise(n, 13), 400.0 * (9000.0 / 400.0) ** p, 0.8)
    env = p ** 2.2
    left = (0.55 * tone + 1.6 * air) * env
    right = (0.55 * tone + 1.6 * _swept_band(_noise(n, 17), 400.0 * (9000.0 / 400.0) ** p, 0.8)) * env
    return _peak_norm(_fade(_stereo(left, right), 0.05, 0.006), -3.0)


def sfx_text_pop() -> np.ndarray:
    """Small zero-mean tactile tick for a number that appears on screen (no DC step click)."""
    n = int(0.06 * SR)
    t = _t(n)
    freq = 1250.0 + 950.0 * np.exp(-t / 0.007)
    snap = np.sin(TAU * 2400.0 * t) * np.exp(-t / 0.0018) * 0.45
    x = np.sin(TAU * np.cumsum(freq) / SR) * np.exp(-t / 0.011) + snap
    return _peak_norm(_fade(_stereo(x, x), 0.0003, 0.01), -6.0)


def sfx_glitch_snap() -> np.ndarray:
    """Metallic electrical snap with decorrelated L/R crackle (zero mono comb cancellation)."""
    n = int(0.22 * SR)
    t = _t(n)
    ring_l = sum(g * np.sin(TAU * 620.0 * r * t + i) for i, (r, g) in
                 enumerate(((1.0, 1.0), (2.76, 0.7), (5.4, 0.5), (8.93, 0.35)))) * np.exp(-t / 0.03)
    ring_r = sum(g * np.sin(TAU * 626.0 * r * t + i + 0.35) for i, (r, g) in
                 enumerate(((1.0, 1.0), (2.76, 0.7), (5.4, 0.5), (8.93, 0.35)))) * np.exp(-t / 0.03)
    crush_l = np.round(_noise(n, 19) * 3.0) / 3.0
    crush_r = np.round(_noise(n, 23) * 3.0) / 3.0
    gate = ((t % 0.03) < 0.018) & (t < 0.1)
    env = gate * np.exp(-t / 0.05)
    left = ring_l + 0.7 * crush_l * env
    right = ring_r + 0.7 * crush_r * env
    return _peak_norm(_fade(_stereo(left, right), 0.0003, 0.03), -3.0)


def sfx_heartbeat_thump() -> np.ndarray:
    """Low double thump (lub-dub) for a held breath before a reveal."""
    n = int(0.75 * SR)
    x = np.zeros(n)
    bt = _t(int(0.3 * SR))
    for at, gain in ((0.0, 1.0), (0.26, 0.7)):
        freq = 45.0 + 30.0 * np.exp(-bt / 0.04)
        ph = TAU * np.cumsum(freq) / SR
        beat = np.tanh(2.0 * (np.sin(ph) + 0.6 * np.sin(2.0 * ph) + 0.4 * np.sin(4.0 * ph)) * np.exp(-bt / 0.09)
                       * (1.0 - np.exp(-bt / 0.003)))
        _add(x, beat, int(at * SR), gain)
    return _peak_norm(_fade(_stereo(x, x), 0.0005, 0.05), -3.0)


def sfx_ras_transient() -> np.ndarray:
    """Ear-canal-resonant (2.4-3.8 kHz, Shaw 1974 pinna band) telemetry crystal snap for Wave-2 climax orienting."""
    n = int(0.075 * SR)
    t = _t(n)
    env = (1.0 - np.exp(-t / 0.0008)) * np.exp(-t / 0.014)
    partials_l = (
        1.00 * np.sin(TAU * 2680.0 * t)
        + 0.82 * np.sin(TAU * 3240.0 * t + 0.4)
        + 0.65 * np.sin(TAU * 3710.0 * t + 1.1)
        + 0.22 * np.sin(TAU * 1480.0 * t)
    )
    partials_r = (
        1.00 * np.sin(TAU * 2692.0 * t + 0.25)
        + 0.82 * np.sin(TAU * 3255.0 * t + 0.7)
        + 0.65 * np.sin(TAU * 3695.0 * t + 1.4)
        + 0.22 * np.sin(TAU * 1486.0 * t + 0.2)
    )
    burst_l = _swept_band(_noise(n, 71), np.full(n, 3100.0), 0.35) * np.exp(-t / 0.007)
    burst_r = _swept_band(_noise(n, 73), np.full(n, 3150.0), 0.35) * np.exp(-t / 0.007)
    left = partials_l * env + 0.9 * burst_l
    right = partials_r * env + 0.9 * burst_r
    return _peak_norm(_fade(_stereo(left, right), 0.0004, 0.012), -3.0)


def sfx_riser_dissonant() -> np.ndarray:
    """2.2 s upward looming harmonic swell (Neuhoff 1998) with unresolved tritone/minor-second beating into Wave-2 silence."""
    n = int(2.2 * SR)
    t = _t(n)
    p = t / t[-1]
    freq = 165.0 * (1850.0 / 165.0) ** (p ** 1.15)
    ph = TAU * np.cumsum(freq) / SR
    tone_l = np.sin(ph) + 0.55 * np.sin(1.414 * ph + 0.3) + 0.42 * np.sin(2.06 * ph + 0.8)
    tone_r = np.sin(ph + 0.2) + 0.55 * np.sin(1.420 * ph + 0.6) + 0.42 * np.sin(2.05 * ph + 1.1)
    centre = 380.0 * (8800.0 / 380.0) ** p
    air_l = _swept_band(_noise(n, 83), centre, 0.75)
    air_r = _swept_band(_noise(n, 89), centre, 0.75)
    flutter = 0.72 + 0.28 * np.sin(TAU * np.cumsum(5.0 + 14.0 * p) / SR)
    env = (p ** 2.15) * flutter
    left = (0.62 * tone_l + 1.45 * air_l) * env
    right = (0.62 * tone_r + 1.45 * air_r) * env
    return _peak_norm(_fade(_stereo(left, right), 0.05, 0.008), -3.0)


# ---- zoom-out ladder (studio.ladder): a build-up and a note for every jump in magnitude ----------------------------
LADDER_STEPS = 16
# Length of each step's build-up. They grow, so the wait before a bigger jump is longer; studio.ladder ends each one
# exactly on its zoom's arrival. Steps 9-16 (ladder v2) are appended only: steps 1-8 stay byte-identical. The quick
# climb of a scale ladder gets short build-ups again; its giants grow back to the 3.2 s maximum.
LADDER_RISER_SEC = (1.1, 1.3, 1.5, 1.6, 1.9, 2.2, 2.6, 3.2) + (1.1, 1.1, 1.2, 1.3, 1.6, 2.2, 2.6, 3.2)
# major pentatonic, semitones above the root: each note is a step up (v2: one more octave)
LADDER_SCALE = (0, 2, 4, 7, 9, 12, 14, 16) + (19, 21, 24, 26, 28, 31, 33, 36)
LADDER_COUNT_SEC = 1.6


def sfx_ladder_riser(step: int) -> np.ndarray:
    """Build-up into magnitude step `step` (1..LADDER_STEPS): a tone and an air band climbing an octave and a half,
    starting two semitones higher at every step, under pulses that speed up from 4 to 16 a second, then a hard stop."""
    k = step - 1
    n = int(LADDER_RISER_SEC[k] * SR)
    t = _t(n)
    p = t / t[-1]
    freq = 150.0 * 2 ** (k * 2 / 12) * 2 ** (1.5 * p ** 1.3)
    ph = TAU * np.cumsum(freq) / SR
    tone = np.sin(ph) + 0.5 * np.sin(2 * ph + 0.4) + 0.3 * np.sin(3 * ph + 1.1) + 0.5 * np.sin(1.5 * ph)
    centre = np.minimum((500.0 + 120.0 * k) * (16.0 ** p), 15000.0)
    air_l = _swept_band(_noise(n, 101 + k), centre, 0.8)
    air_r = _swept_band(_noise(n, 211 + k), centre, 0.8)
    pulse = 0.5 + 0.5 * np.cos(TAU * np.cumsum(4.0 * 4.0 ** p) / SR)
    gate = (1 - 0.75 * p) + 0.75 * p * pulse ** 3          # the pulsing takes over as it climbs
    env = p ** 1.9
    left = (0.6 * tone * gate + 1.5 * air_l) * env
    right = (0.6 * tone * gate + 1.5 * air_r) * env
    return _peak_norm(_fade(_stereo(left, right), 0.03, 0.005), -3.0)


def sfx_ladder_note(step: int) -> np.ndarray:
    """The struck note of a magnitude: a bell with a fifth and an octave above it, one scale step higher per step."""
    n = int(1.6 * SR)
    t = _t(n)
    f = 196.0 * 2 ** (LADDER_SCALE[step - 1] / 12)
    x = np.zeros(n)
    for ratio, gain, decay in ((1.0, 1.0, 0.55), (1.5, 0.55, 0.42), (2.0, 0.6, 0.34), (3.01, 0.3, 0.2),
                               (4.02, 0.2, 0.13), (0.5, 0.7, 0.6)):
        x += gain * np.sin(TAU * f * ratio * t) * np.exp(-t / decay)
    x *= 1 - np.exp(-t / 0.002)
    wide = np.roll(x, int(0.011 * SR))
    return _peak_norm(_fade(_stereo(x + 0.3 * wide, wide + 0.3 * x), 0.0005, 0.2), -3.0)


def sfx_ladder_count() -> np.ndarray:
    """A counter running up: ticks speeding from 9 to 38 a second, each a little higher than the last, moving from
    the left ear to the right. studio.ladder ends it on the number the count stops at."""
    n = int(LADDER_COUNT_SEC * SR)
    x = np.zeros(n)
    tt = _t(int(0.03 * SR))
    at = 0.0
    while at < LADDER_COUNT_SEC - 0.03:
        p = at / LADDER_COUNT_SEC
        tick = np.sin(TAU * 900.0 * 2 ** (1.6 * p) * tt) * np.exp(-tt / 0.006)
        _add(x, tick, int(at * SR), 0.45 + 0.55 * p)
        at += 1.0 / (9.0 * (38.0 / 9.0) ** p)
    pan = np.linspace(-0.6, 0.6, n)
    return _peak_norm(_fade(_stereo(x * np.sqrt(0.5 - 0.5 * pan), x * np.sqrt(0.5 + 0.5 * pan)), 0.001, 0.01), -4.0)


PULSE_TRAIN_SEC = 2.0
PULSE_RATES = (716,)   # shortcut: one entry per real spin rate a script quotes; add a rate, then `audio-pack --build`


def sfx_pulse_train(rate_hz: float) -> np.ndarray:
    """A pulsar heard the way radio astronomers play one: one short click per turn, at the measured rate, not sped
    up. Above about 30 a second the clicks fuse into a tone whose pitch is the spin rate."""
    n = int(PULSE_TRAIN_SEC * SR)
    width = int(0.0005 * SR)
    click = 0.5 - 0.5 * np.cos(TAU * np.arange(width) / width)
    x = np.zeros(n)
    for k in range(int(PULSE_TRAIN_SEC * rate_hz)):
        _add(x, click, int(round(k * SR / rate_hz)))
    return _peak_norm(_fade(_stereo(x, x), 0.08, 0.35), -6.0)


def pulse_train_id(rate_hz: int) -> str:
    return f"sfx_pulse_train_{rate_hz}"


def ladder_riser_id(step: int) -> str:
    return f"sfx_ladder_riser_{step}"


def ladder_note_id(step: int) -> str:
    return f"sfx_ladder_note_{step}"


PACK: dict[str, dict[str, Any]] = {
    "cosmic_tension_pulse": {"fn": cosmic_tension_pulse, "kind": "music", "mood": "cosmic", "also": ["tension"],
                             "title": "Cosmic Tension Pulse"},
    "cosmic_wonder_drift": {"fn": cosmic_wonder_drift, "kind": "music", "mood": "cosmic", "also": ["wonder"],
                            "title": "Cosmic Wonder Drift"},
    "cosmic_deep_horizon": {"fn": cosmic_deep_horizon, "kind": "music", "mood": "cosmic",
                            "title": "Cosmic Deep Horizon"},
    "cosmic_dissonant_horizon": {"fn": cosmic_dissonant_horizon, "kind": "music", "mood": "cosmic",
                                 "title": "Cosmic Dissonant Horizon"},
    "mystery_reveal_bed": {"fn": mystery_reveal_bed, "kind": "music", "mood": "mystery",
                           "title": "Mystery Reveal Bed"},
    "economic_pulse_bed": {"fn": economic_pulse_bed, "kind": "music", "mood": "focus",
                           "title": "Economic Pulse Bed"},
    "sfx_sub_drop": {"fn": sfx_sub_drop, "kind": "sfx", "mood": "sfx", "title": "Sub Drop"},
    "sfx_whoosh_fast": {"fn": sfx_whoosh_fast, "kind": "sfx", "mood": "sfx", "title": "Whoosh Fast"},
    "sfx_riser_tension": {"fn": sfx_riser_tension, "kind": "sfx", "mood": "sfx", "title": "Riser Tension"},
    "sfx_text_pop": {"fn": sfx_text_pop, "kind": "sfx", "mood": "sfx", "title": "Text Pop"},
    "sfx_glitch_snap": {"fn": sfx_glitch_snap, "kind": "sfx", "mood": "sfx", "title": "Glitch Snap"},
    "sfx_heartbeat_thump": {"fn": sfx_heartbeat_thump, "kind": "sfx", "mood": "sfx", "title": "Heartbeat Thump"},
    "sfx_ras_transient": {"fn": sfx_ras_transient, "kind": "sfx", "mood": "sfx", "title": "RAS Pinna Transient"},
    "sfx_riser_dissonant": {"fn": sfx_riser_dissonant, "kind": "sfx", "mood": "sfx", "title": "Riser Dissonant"},
    "sfx_ladder_count": {"fn": sfx_ladder_count, "kind": "sfx", "mood": "sfx", "title": "Ladder Count"},
    **{ladder_riser_id(k): {"fn": partial(sfx_ladder_riser, k), "kind": "sfx", "mood": "sfx",
                            "title": f"Ladder Riser {k}"} for k in range(1, LADDER_STEPS + 1)},
    **{ladder_note_id(k): {"fn": partial(sfx_ladder_note, k), "kind": "sfx", "mood": "sfx",
                           "title": f"Ladder Note {k}"} for k in range(1, LADDER_STEPS + 1)},
    **{pulse_train_id(r): {"fn": partial(sfx_pulse_train, r), "kind": "sfx", "mood": "sfx", "sec": PULSE_TRAIN_SEC,
                           "title": f"Pulse Train {r} per second"} for r in PULSE_RATES},
}


def render(track_id: str) -> np.ndarray:
    """(n, 2) float samples in -1..1 of one pack sound."""
    fn: Callable[[], np.ndarray] = PACK[track_id]["fn"]
    x = fn()
    if x.ndim != 2 or x.shape[1] != 2 or not np.isfinite(x).all() or float(np.abs(x).max()) > 1.0:
        raise ValueError(f"{track_id}: synthesis must give finite stereo samples within -1..1")
    return x


def write_wav(path: Path, samples: np.ndarray) -> None:
    import soundfile as sf

    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), samples, SR, subtype="PCM_16")


def build_pack(out_dir: Path, ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """Synthesize the pack (or `ids`) into out_dir. Returns id -> library entry (path, sha256, license, ...)."""
    from . import media

    entries: dict[str, dict[str, Any]] = {}
    for track_id in ids or list(PACK):
        meta = PACK[track_id]
        path = out_dir / f"{track_id}.wav"
        write_wav(path, render(track_id))
        entries[track_id] = {"id": track_id, "kind": meta["kind"], "mood": meta["mood"],
                             **({"also": meta["also"]} if meta.get("also") else {}), "path": path.name,
                             "sha256": media.sha256_file(path), "license": LICENSE, "license_url": LICENSE_URL,
                             "title": meta["title"], "artist": ARTIST}
    return entries


LIBRARY_HEADER = """schema_version: studio.music.v1
# Strict SHA-256 allowlist for background music & subtle SFX beds (Slice 2, D4=A).
# Only verified YouTube Audio Library (YT_AUDIO_LIBRARY) or public-domain (CC0) files are permitted.
# Any unlisted file or 1-byte SHA-256 mismatch fails closed with RightsError("AUDIO_NOT_ALLOWLISTED").
#
# The entries whose artist is "creator-tools studio" are the studio's own pack: synthesized from arithmetic by
# studio/sfxsynth.py (no samples, no downloads) and dedicated to the public domain. `studio audio-pack` verifies
# them; `studio audio-pack --build` re-synthesizes them into studio_data/audio/ and rewrites their hashes here.
allowed_licenses:
  - YT_AUDIO_LIBRARY
  - CC0

# Each track entry:
#   - id: unique_slug
#     kind: music | sfx            (default music; only music is picked by a channel's music_mood)
#     mood: cosmic | mystery | focus | tension | wonder | neutral | sfx
#     also: [other moods this bed also serves]  (optional; a script's music_mood may pick it by these too)
#     path: relative/to/studio_data/audio/track.wav (or absolute path)
#     sha256: "<64-char lowercase hex>"
#     license: YT_AUDIO_LIBRARY | CC0
#     license_url: "https://..."
#     title: "Track Title"
#     artist: "Artist Name"
"""


def register(entries: dict[str, dict[str, Any]], policy_path: Path) -> None:
    """Write `entries` into the library file, replacing entries of the same id and keeping every other track."""
    import yaml

    old = yaml.safe_load(policy_path.read_text(encoding="utf-8")) if policy_path.is_file() else {}
    kept = [t for t in ((old or {}).get("tracks") or []) if isinstance(t, dict) and t.get("id") not in entries]
    tracks = kept + [entries[k] for k in entries]
    body = yaml.safe_dump({"tracks": tracks}, sort_keys=False, allow_unicode=True, width=120)
    policy_path.write_text(LIBRARY_HEADER + body, encoding="utf-8")
