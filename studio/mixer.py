"""The sound of a Short beyond the dry voice: the vocal chain, the cue sheet and the stereo mix.

Before this module a render was the Kokoro voice alone (measured on the 2026-12-13 Sun render: one mono voice input,
-55 to -66 dB in every pause, no bed, no effect). Here the voice gets a broadcast chain, a music bed sits under it
and ducks while it speaks, and sound effects land on the moments the script makes: frame 0, every beat change, the
swell into the twist, and each number that pops on screen.

Every sound that is not the voice comes from studio/music_library.yaml and is verified (license + SHA-256) before a
single ffmpeg call; an unlisted or altered file raises audio.RightsError and nothing is mixed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from . import audio, media

# The vocal chain (Pillar 2): 48 kHz soxr resample first, rumble out, gentle de-ess that never clips "sh" fricatives,
# warm chest body preserved for baritone authority, mild presence, and natural compression.
VO_CHAIN = ("aresample=48000:resampler=soxr:precision=28,"
            "highpass=f=80,"
            "deesser=i=0.18:m=0.35:f=0.5:s=o,"
            "equalizer=f=280:t=q:w=1.2:g=-1.0,"
            "equalizer=f=4200:t=q:w=0.9:g=1.6,"
            "highshelf=f=10000:g=0.9,"
            "acompressor=threshold=-18dB:ratio=2.4:attack=12:release=90:makeup=1.35")
VO_LUFS = -16.0        # the mastered voice stem; the finished mix is brought to -14 LUFS before single AAC encode
BED_DB = -8.5          # unobtrusive cosmic bed under documentary baritone (~-28.5 dBFS in pauses, +22 dB speech SNR)
DUCK = "sidechaincompress=threshold=0.015:ratio=8:attack=10:release=200:mix=0.6"
MIX_HEADROOM_DB = -4.0
# operator 2026-12-18: the music carries the mood where the voice is silent (before the first word, in gaps of
# LIFT_MIN_GAP_SEC or more); under the voice it ducks as before, so the speech margin is unchanged
LIFT_DB = 6.0
LIFT_MIN_GAP_SEC = 0.6
LIFT_FADE_SEC = 0.15
RISER_SEC = 1.8        # length of sfx_riser_tension: ends BEFORE the silent pre-twist dropout window
CLIMAX_RISER_SEC = 2.2 # length of sfx_riser_dissonant: ends BEFORE the silent pre-climax blackout
WHOOSH_LEAD_SEC = 0.19
MIN_CUE_GAP_SEC = 0.15
PIVOT_POP_GUARD_SEC = 0.35
MAX_POPS = 10
TWIST_DROPOUT_PRE_SEC = 0.23   # 220 ms pre-twist silent gap [t - 0.23, t - 0.01]
CLIMAX_DROPOUT_PRE_SEC = 0.28  # 270 ms pre-climax silent blackout [t - 0.28, t - 0.01]
TWIST_DROPOUT_END_SEC = 0.01
TWIST_DROPOUT_FADE_SEC = 0.015  # 15 ms smooth ramp eliminates hard-step +38..+47 dB digital clicks

GAINS_DB = {"sfx_sub_drop": -8.0, "sfx_whoosh_fast": -13.0, "sfx_riser_tension": -12.0, "sfx_text_pop": -12.0,
            "sfx_glitch_snap": -11.0, "sfx_heartbeat_thump": -13.0, "sfx_ras_transient": -10.5,
            "sfx_riser_dissonant": -11.5}
LISTEN_GAIN_DB = -9.0   # a listen-pause sound plays alone in the silence: under the hook hit's -8


@dataclass(frozen=True)
class Cue:
    id: str        # a `kind: sfx` id in music_library.yaml
    t: float       # seconds from the start of the Short at which the file starts playing
    gain_db: float
    why: str


def plan_cues(
    spans: list[tuple[float, float]],
    *,
    twist: int | None,
    climax: int | None = None,
    pops: list[float],
    documentary: bool = False,
) -> list[Cue]:
    """The cue sheet of one Short, from its beat spans (seconds), Wave-1 twist index, optional Wave-2 climax index,
    and number pop timestamps:
      frame 0         sub drop (the hook lands with a hit)
      beat change     whoosh whose peak sits on the cut (suppressed in `documentary` mode — zero arcade whoosh spam)
      before wave 1   heartbeats + sfx_riser_tension -> silence blackout -> sfx_sub_drop + sfx_glitch_snap
      before wave 2   heartbeats + sfx_riser_dissonant -> silence blackout -> stronger sfx_sub_drop + sfx_ras_transient
      number pop      a small tick (suppressed in `documentary` mode and near Wave-1/Wave-2 pivots)"""
    doc_atten = -1.5 if documentary else 0.0
    cues = [Cue("sfx_sub_drop", 0.02, GAINS_DB["sfx_sub_drop"] + doc_atten, "hook")]
    has_twist = twist is not None and 0 < twist < len(spans)
    has_climax = (
        climax is not None
        and 0 < climax < len(spans)
        and (not has_twist or climax >= twist + 2)
    )
    pivot_times: list[float] = []
    climax_riser_start: float | None = None
    for i in range(1, len(spans)):
        t = float(spans[i][0])
        if has_twist and i == twist:
            pivot_times.append(t)
            riser_end = t - TWIST_DROPOUT_PRE_SEC
            if riser_end - RISER_SEC >= 0.3:
                cues.append(Cue("sfx_riser_tension", riser_end - RISER_SEC, GAINS_DB["sfx_riser_tension"] + doc_atten, "into the twist"))
            cues.append(Cue("sfx_sub_drop", t, GAINS_DB["sfx_sub_drop"] - 1.0 + doc_atten, "twist"))
            cues.append(Cue("sfx_glitch_snap", t, GAINS_DB["sfx_glitch_snap"] + doc_atten, "twist"))
        elif has_climax and i == climax:
            pivot_times.append(t)
            riser_end = t - CLIMAX_DROPOUT_PRE_SEC
            min_start = (float(spans[twist][0]) + 0.35) if (has_twist and twist < climax) else 0.3
            if riser_end - CLIMAX_RISER_SEC >= min_start:
                climax_riser_start = riser_end - CLIMAX_RISER_SEC
                cues.append(Cue("sfx_riser_dissonant", climax_riser_start, GAINS_DB["sfx_riser_dissonant"] + doc_atten, "into the climax"))
            elif riser_end - RISER_SEC >= min_start:
                climax_riser_start = riser_end - RISER_SEC
                cues.append(Cue("sfx_riser_tension", climax_riser_start, GAINS_DB["sfx_riser_tension"] + doc_atten, "into the climax"))
            cues.append(Cue("sfx_sub_drop", t, GAINS_DB["sfx_sub_drop"] + 0.5 + doc_atten, "climax"))
            cues.append(Cue("sfx_ras_transient", t, GAINS_DB["sfx_ras_transient"] + doc_atten, "climax"))
        elif not documentary:
            cues.append(Cue("sfx_whoosh_fast", max(0.0, t - WHOOSH_LEAD_SEC), GAINS_DB["sfx_whoosh_fast"],
                            f"beat {i + 1}"))
    if not documentary and has_twist and twist >= 2:
        a = float(spans[twist - 1][0]) + 0.15
        b = float(spans[twist][0]) - TWIST_DROPOUT_PRE_SEC - 0.80
        if float(spans[twist][0]) - TWIST_DROPOUT_PRE_SEC - RISER_SEC >= 0.3:
            b = min(b, float(spans[twist][0]) - TWIST_DROPOUT_PRE_SEC - RISER_SEC - 0.25)
        k = 0
        while a + 0.9 * k < b and k < 3:
            cues.append(Cue("sfx_heartbeat_thump", a + 0.9 * k, GAINS_DB["sfx_heartbeat_thump"], "build-up"))
            k += 1
    if has_climax and climax >= 2:
        a = float(spans[climax - 1][0]) + 0.15
        b = float(spans[climax][0]) - CLIMAX_DROPOUT_PRE_SEC - 0.80
        if climax_riser_start is not None:
            b = min(b, climax_riser_start - 0.25)
        max_hb = 2 if documentary else 3
        hb_gain = GAINS_DB["sfx_heartbeat_thump"] - (2.0 if documentary else 0.0)
        k = 0
        while a + 0.85 * k < b and k < max_hb:
            cues.append(Cue("sfx_heartbeat_thump", a + 0.85 * k, hb_gain, "climax build-up"))
            k += 1
    if not documentary:
        taken = [c.t for c in cues if c.id != "sfx_heartbeat_thump"]
        pop_cap = MAX_POPS if has_climax else 6
        valid_pops = [float(t) for t in sorted(pops) if float(t) >= 0.0]
        for t in valid_pops[:pop_cap]:
            if pivot_times and any(abs(t - pt) < PIVOT_POP_GUARD_SEC for pt in pivot_times):
                continue
            if all(abs(t - u) >= MIN_CUE_GAP_SEC for u in taken):
                cues.append(Cue("sfx_text_pop", t, GAINS_DB["sfx_text_pop"], "number"))
                taken.append(t)
    return sorted((Cue(c.id, round(c.t, 3), c.gain_db, c.why) for c in cues), key=lambda c: (c.t, c.id))


def master_voice(voice_wav: Path, out_wav: Path, *, chain: bool = True) -> dict[str, Any]:
    """The voice stem the mix is built on: 48 kHz mono, through VO_CHAIN (when `chain`), at VO_LUFS."""
    raw = out_wav.with_name(out_wav.stem + ".chain.wav")
    af = (VO_CHAIN + "," if chain else "") + "aresample=48000"
    media.run(["ffmpeg", "-y", "-v", "error", "-i", str(voice_wav), "-af", af, "-ac", "1", "-c:a", "pcm_f32le",
               str(raw)], timeout=300)
    before, _ = media.loudness_and_peak(raw)
    gain = 0.0 if before is None else round(VO_LUFS - before, 2)
    # 32-bit float: the chain's presence lift and make-up gain put peaks at or over full scale, which an integer
    # file would clip
    media.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af", f"volume={gain}dB", "-ar", "48000", "-ac", "1",
               "-c:a", "pcm_f32le", str(out_wav)], timeout=300)
    raw.unlink(missing_ok=True)
    return {"chain": VO_CHAIN if chain else "", "lufs_before_gain": before, "gain_db": gain, "target_lufs": VO_LUFS}


def lift_spans(words: list[dict[str, Any]], total: float, *, min_gap: float = LIFT_MIN_GAP_SEC
               ) -> list[tuple[float, float]]:
    """The silent stretches where the bed rises: before the first word (when it is long enough to hear) and every
    gap between words of `min_gap` seconds or more. `words`: [{"start", "end"}] in seconds."""
    if not words:
        return []
    out = []
    first = float(words[0]["start"])
    if first >= 2 * LIFT_FADE_SEC:
        out.append((0.0, round(min(first, total), 3)))
    for a, b in zip(words, words[1:]):
        if float(b["start"]) - float(a["end"]) >= min_gap:
            out.append((round(float(a["end"]), 3), round(float(b["start"]), 3)))
    return out


def master_mix(voice_wav: Path, out_wav: Path, *, bed: audio.AudioTrack | None, cues: list[Cue],
               chain: bool = True, policy_path: Path | None = None, stems: bool = True,
               twist_at: float | None = None, climax_at: float | None = None,
               breathing_spans: list[tuple[float, float]] | None = None,
               mute_voice: bool = False, lift_spans: list[tuple[float, float]] | None = None) -> dict[str, Any]:
    """Mix the mastered voice, the ducked bed and the cue sheet into out_wav (48 kHz stereo, exactly as long as the
    voice, so the hard loop cut is kept). Returns {"inputs": provenance entries for the receipt and QC (music and
    effects; the caller adds the voice), "voice": the vocal-chain record, "stems": {name: path}}.
    With `stems`, the ducked bed and the effects are also written on their own (stem_bed.wav, stem_sfx.wav): QC
    measures the bed's level and its ducking on them.
    With `mute_voice` the voice keeps its length but is silent, so it neither sounds nor ducks the bed (a silent Short)."""
    pol = audio.MUSIC_FILE if policy_path is None else policy_path
    # verify first: no ffmpeg call is made for a sound the library does not list (fail closed)
    verified_bed = audio.verify_track(bed, policy_path=pol) if bed is not None else None
    tracks = {tid: audio.get_track(tid, policy_path=pol) for tid in sorted({c.id for c in cues})}
    for tid, tr in tracks.items():
        if tr.kind != "sfx":
            raise audio.RightsError(f"AUDIO_NOT_ALLOWLISTED: cue {tid!r} is registered as {tr.kind!r}, not as sfx")

    work = out_wav.parent
    vo = work / "vo_master.wav"
    voice_info = master_voice(voice_wav, vo, chain=chain)
    if mute_voice:
        voice_info = {**voice_info, "muted": True}
    dur = media.duration(vo)
    trim = f"atrim=start=0:end={dur:.6f},asetpts=PTS-STARTPTS"

    args = ["ffmpeg", "-y", "-v", "error", "-i", str(vo)]
    fc = [f"[0:a]aformat=channel_layouts=stereo{',volume=0' if mute_voice else ''},asplit=2[vo][key]"]
    mix_in, n_in = ["[vo]"], 1
    outputs: list[tuple[str, Path]] = []
    twist_dropout: list[float] | None = None
    climax_dropout: list[float] | None = None
    blackout_windows: list[tuple[float, float]] = []
    mute_windows: list[tuple[float, float]] = []
    if breathing_spans:
        for b0, b1 in breathing_spans:
            if b1 - b0 >= 0.08:
                mute_windows.append((max(0.0, float(b0)), min(dur, float(b1))))
    if twist_at is not None and twist_at >= 0.5:
        d0 = max(0.0, twist_at - TWIST_DROPOUT_PRE_SEC)
        d1 = max(d0 + 0.05, twist_at - TWIST_DROPOUT_END_SEC)
        mute_windows.append((d0, d1))
        blackout_windows.append((d0, d1))
        twist_dropout = [round(d0, 3), round(d1, 3)]
    if climax_at is not None and climax_at >= 0.5:
        c0 = max(0.0, climax_at - CLIMAX_DROPOUT_PRE_SEC)
        c1 = max(c0 + 0.05, climax_at - TWIST_DROPOUT_END_SEC)
        mute_windows.append((c0, c1))
        blackout_windows.append((c0, c1))
        climax_dropout = [round(c0, 3), round(c1, 3)]
    merged_mutes: list[tuple[float, float]] = []
    for s0, s1 in sorted(mute_windows):
        if merged_mutes and s0 <= merged_mutes[-1][1] + 0.02:
            merged_mutes[-1] = (merged_mutes[-1][0], max(merged_mutes[-1][1], s1))
        else:
            merged_mutes.append((s0, s1))
    if verified_bed is not None:
        args += ["-stream_loop", "-1", "-i", str(verified_bed.path)]
        lifts = []
        gain = 10 ** (LIFT_DB / 20) - 1.0
        for s0, s1 in lift_spans or []:
            fade = min(LIFT_FADE_SEC, 0.5 * (s1 - s0))
            if fade > 0.001:
                env = f"max(0,min(1,min((t-{s0:.4f})/{fade:.4f},({s1:.4f}-t)/{fade:.4f})))"
                lifts.append(f"volume='1+{gain:.4f}*{env}':eval=frame")
        lift = (",asetnsamples=n=120:p=0," + ",".join(lifts)) if lifts else ""
        fc.append(f"[{n_in}:a]aresample=48000,aformat=channel_layouts=stereo,volume={BED_DB:.2f}dB{lift}[bedraw]")
        dropout_filters = []
        for s0, s1 in merged_mutes:
            fade = min(TWIST_DROPOUT_FADE_SEC, 0.25 * (s1 - s0))
            if fade <= 0.001:
                continue
            f0, f1 = s0 + fade, s1 - fade
            ramp_expr = (
                f"if(lt(t,{s0:.4f}),1,"
                f"if(lt(t,{f0:.4f}),0.5+0.5*cos(PI*(t-{s0:.4f})/{fade:.4f}),"
                f"if(lt(t,{f1:.4f}),0,"
                f"if(lt(t,{s1:.4f}),0.5-0.5*cos(PI*(t-{f1:.4f})/{fade:.4f}),1))))"
            )
            dropout_filters.append(f"volume='{ramp_expr}':eval=frame")
        dropout = (",asetnsamples=n=120:p=0," + ",".join(dropout_filters)) if dropout_filters else ""
        fc.append(f"[bedraw][key]{DUCK}{dropout}[bedduck]")
        n_in += 1
        if stems:
            fc.append("[bedduck]asplit=2[bed][bedtap]")
            fc.append(f"[bedtap]{trim}[bedstem]")
            outputs.append(("[bedstem]", work / "stem_bed.wav"))
        else:
            fc.append("[bedduck]anull[bed]")
        mix_in.append("[bed]")
    else:
        fc.append("[key]anullsink")
    if cues:
        labels = []
        for k, c in enumerate(cues):
            args += ["-i", str(tracks[c.id].path)]
            ms = max(0, round(c.t * 1000))
            fc.append(f"[{n_in}:a]aresample=48000,aformat=channel_layouts=stereo,volume={c.gain_db:.2f}dB,"
                      f"adelay={ms}|{ms}[c{k}]")
            labels.append(f"[c{k}]")
            n_in += 1
        # apad: the effects bus runs to the end of the voice even when the last cue ends early
        bus = "".join(labels) + (f"amix=inputs={len(labels)}:duration=longest:dropout_transition=0:normalize=0,"
                                 if len(labels) > 1 else "") + f"apad=whole_dur={dur:.6f}"
        sfx_blackouts = []
        for s0, s1 in blackout_windows:
            fade = min(TWIST_DROPOUT_FADE_SEC, 0.25 * (s1 - s0))
            if fade <= 0.001:
                continue
            f0, f1 = s0 + fade, s1 - fade
            ramp_expr = (
                f"if(lt(t,{s0:.4f}),1,"
                f"if(lt(t,{f0:.4f}),0.5+0.5*cos(PI*(t-{s0:.4f})/{fade:.4f}),"
                f"if(lt(t,{f1:.4f}),0,"
                f"if(lt(t,{s1:.4f}),0.5-0.5*cos(PI*(t-{f1:.4f})/{fade:.4f}),1))))"
            )
            sfx_blackouts.append(f"volume='{ramp_expr}':eval=frame")
        if sfx_blackouts:
            bus += ",asetnsamples=n=120:p=0," + ",".join(sfx_blackouts)
        if stems:
            fc.append(f"{bus},asplit=2[sfx][sfxtap]")
            fc.append(f"[sfxtap]{trim}[sfxstem]")
            outputs.append(("[sfxstem]", work / "stem_sfx.wav"))
        else:
            fc.append(f"{bus}[sfx]")
        mix_in.append("[sfx]")
    fc.append("".join(mix_in) + f"amix=inputs={len(mix_in)}:duration=first:dropout_transition=0:normalize=0,"
              f"volume={MIX_HEADROOM_DB:.1f}dB,{trim}[out]")
    args += ["-filter_complex", ";".join(fc), "-map", "[out]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
             str(out_wav)]
    for label, path in outputs:
        args += ["-map", label, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(path)]
    media.run(args, cwd=work, timeout=600)

    inputs: list[dict[str, Any]] = []
    if verified_bed is not None:
        music_meta: dict[str, Any] = {"role": "music", "id": verified_bed.id, "path": str(verified_bed.path),
                                      "sha256": verified_bed.sha256, "license": verified_bed.license,
                                      "license_url": verified_bed.license_url, "music_db": BED_DB, "duck": DUCK}
        if twist_dropout is not None:
            music_meta["twist_dropout"] = twist_dropout
        if climax_dropout is not None:
            music_meta["climax_dropout"] = climax_dropout
        if merged_mutes:
            music_meta["breathing_spans"] = [[round(a, 3), round(b, 3)] for a, b in merged_mutes]
        inputs.append(music_meta)
    for tid, tr in tracks.items():
        inputs.append({"role": "sfx", "id": tid, "path": str(tr.path), "sha256": tr.sha256, "license": tr.license,
                       "license_url": tr.license_url,
                       "cues": [{k: v for k, v in asdict(c).items() if k != "id"} for c in cues if c.id == tid]})
    return {"inputs": inputs, "voice": voice_info, "voice_stem": str(vo),
            "breathing_spans": [[round(a, 3), round(b, 3)] for a, b in merged_mutes],
            "stems": {Path(p).stem: str(p) for _, p in outputs}}


def stem_levels(stem: Path, speech: list[tuple[float, float]], total: float, *,
                reference: Path | None = None, reference_db: float = BED_DB) -> dict[str, float | None]:
    """RMS (dBFS) of a stem while the voice speaks and while it pauses (`speech`: the spoken (start, end) windows),
    so the bed's level and its ducking are measured, not assumed.
    `duck_db` is how far the voice pushes the bed down. With `reference` (the bed's own file, played at
    `reference_db` as the mix plays it) it is the un-ducked bed against the ducked one over the same spoken
    windows. Without it, it is pauses against speech, which reads low on a tightened voice: its pauses are 0.1 s
    and the bed takes longer than that to come back up (measured 2026-12-13: 5.1 dB by pauses on a voice whose bed
    sat 10 dB down while it spoke)."""
    import numpy as np
    import soundfile as sf

    data, rate = sf.read(str(stem), always_2d=True)
    mono = data.mean(axis=1)
    mask = np.zeros(len(mono), dtype=bool)
    for a, b in speech:
        mask[max(0, int((a + 0.05) * rate)):max(0, int((b - 0.05) * rate))] = True
    end = min(len(mono), int(total * rate))
    mask, mono = mask[:end], mono[:end]

    def db(x: "np.ndarray") -> float | None:
        return None if len(x) < rate // 20 else round(float(10 * np.log10(np.mean(np.square(x)) + 1e-12)), 1)

    under, gaps = db(mono[mask]), db(mono[~mask])
    duck = None if under is None or gaps is None else round(gaps - under, 1)
    if reference is not None and under is not None:
        ref, ref_rate = sf.read(str(reference), always_2d=True)
        ref = ref.mean(axis=1)
        if ref_rate == rate and len(ref):
            ref = np.resize(ref, end) * (10 ** (reference_db / 20))   # np.resize repeats: the mix loops the bed
            dry = db(ref[mask])
            duck = None if dry is None else round(dry - under, 1)
    return {"under_voice_db": under, "in_pauses_db": gaps, "duck_db": duck}
