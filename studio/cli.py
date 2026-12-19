"""studio CLI. Every gate is enforced here, whatever the caller (a person or a scheduled Claude run) asks."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import assemble, craft, diversity, gate, flight, hf, hook_audit, ideas, ladder, look, media, publish, qc, scale, sheet, thumbnail, voice
from .config import DATA, MUSIC_FILE, TOOLS, channel, load_channels
from . import footage
from .footage import nearest_first, pick_shot
from .ledger import Ledger, utc_now
from .script import beat_holds, duration_bounds, load_script, measured_length_problems, total_estimated_seconds, validate, word_count
from .script import pace as script_pace
from .values import MONTHS_FULL


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _out(obj) -> int:
    # The result is UTF-8 whatever the console's code page: a NASA page's "³" (as in g/cm³) raised
    # UnicodeEncodeError when stdout was redirected under cp1251 (measured 2026-12-13, `studio source` on the Sun
    # facts page), so the command printed nothing and exited 1.
    text = json.dumps(obj, indent=1, ensure_ascii=False, default=str)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    print(text)
    return 0 if obj.get("ok") else 2


def _credit(script, ch, series: dict) -> str:
    """On-screen credit names every source behind the numbers: BLS for charted series, plus each fact's agency."""
    from .sources import host_allowed

    names: list[str] = []
    if series:
        names.append(ch.source_domains.get("bls.gov", "U.S. Bureau of Labor Statistics"))
    for f in script.facts:
        d = host_allowed(str(f.source_url), ch.source_domains)
        if d and ch.source_domains[d] not in names:
            names.append(ch.source_domains[d])
    return f"Data: {'; '.join(names)}, accessed {datetime.now(timezone.utc):%Y-%m-%d}"


# ---- gather, expand, check (no voice) ------------------------------------------------------------------------------
def _gather(script, ch, ledger: Ledger, *, stored: dict | None = None):
    """Series points and fact pages. Live: today's cache with an append-only snapshot of the exact bytes. Recheck
    (`stored` = a render's expanded.json): only the stored snapshots, never a fetch."""
    from . import bls, sources

    problems: list[str] = []
    series, series_sha, pages = {}, {}, {}
    for b in script.beats:
        v = b.visual
        if v is None or not v.series or v.series in series or v.series not in ch.series:
            continue
        if stored is not None:
            sha = (stored.get("series", {}).get(v.series) or {}).get("raw_sha256")
            pts = bls.snapshot_points(ledger, v.series, sha) if sha else None
            if pts is None:
                problems.append(f"SNAPSHOT_MISSING:bls:{v.series}")
                continue
            series[v.series], series_sha[v.series] = pts, sha
            continue
        try:
            series[v.series], series_sha[v.series] = bls.fetch_snapshot(ledger, v.series)
        except (LookupError, RuntimeError, OSError) as exc:
            problems.append(f"NO_BLS_DATA:{v.series}:{str(exc)[:160]}")
    by_url = {f["url"]: f for f in (stored or {}).get("facts", [])}
    for f in script.facts:
        url = str(f.source_url)
        if url in pages or sources.url_problems(f"fact[{f.id}]", url, ch.source_domains):
            continue  # url problems are reported by evidence.expand
        if stored is not None:
            rec = by_url.get(url)
            page = sources.page_by_sha(ledger, url, rec["body_sha256"]) if rec else None
            if page is None:
                problems.append(f"SNAPSHOT_MISSING:page:{url}")
                continue
            if rec.get("extractor_version") != sources.EXTRACTOR_VERSION:
                problems.append(f"EXTRACTOR_CHANGED:{url}")
                continue
            pages[url] = page
            continue
        try:
            pages[url] = sources.fetch_page(ledger, url, allowed_domains=ch.source_domains)
        except Exception as exc:  # fail closed: an unreadable source is no source
            problems.append(f"SOURCE_UNREACHABLE:fact[{f.id}]:{type(exc).__name__}:{str(exc)[:120]}")
    return series, series_sha, pages, problems


def _prepare(
    script,
    ch,
    ledger: Ledger,
    *,
    stored: dict | None = None,
    accessed: str = "",
    tts_engine_override: str | None = None,
    speed_override: float | None = None,
    new_short: bool = True,
):
    """(expanded script, Expanded, series, problems): every number check runs here, before any voice is made."""
    from . import evidence

    series, series_sha, pages, problems = _gather(script, ch, ledger, stored=stored)
    try:
        ex, ev_problems = evidence.expand(script, ch, series=series, series_sha=series_sha, pages=pages,
                                          accessed=accessed)
    except Exception as exc:  # never a traceback for a bad script: a refusal the writer can act on
        return None, None, series, problems + [f"INTERNAL:{type(exc).__name__}:{str(exc)[:200]}"]
    problems += ev_problems
    xs = ex.apply(script) if not problems else None
    if xs is not None:
        eff_engine = tts_engine_override if tts_engine_override is not None else ch.tts_engine
        eff_speed = float(speed_override) if speed_override is not None else ch.speed
        problems += validate(xs, expected_channel=script.channel, kind=ch.kind,
                             enforce_beat1_punch=ch.enforce_beat1_punch,
                             pace=script_pace(eff_speed, ch.vo_chain, tts_engine=eff_engine,
                                              deep_70s=(script.duration_mode == "deep_70s")),
                             ch=ch, raw_script=script, new_short=new_short)
    return xs, ex, series, problems


_MONTH_TOKENS = {m.lower() for m in MONTHS_FULL} | {"jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept",
                                                    "oct", "nov", "dec"}


def _is_month(tok: str) -> bool:
    return tok.strip(".,;:!?()\"'“”‘’").split("-")[-1].lower() in _MONTH_TOKENS   # 'mid-October' too


def _number_groups(text: str, slots) -> dict[int, int]:
    """token index -> group id: tokens that are never split across caption lines or card rows. A token with a digit
    starts a group with up to 2 following tokens of the same slot; a month right before it joins the group, and a
    group never ends on a month whose year comes next. In English the month comes BEFORE the year, so the old rule
    ('digit + 2 following') split 'June | 2019' and put '2019 TO $6.23' on one caption line (measured on the real eggs
    render, 2026-12-04)."""
    from .evidence import token_index

    groups: dict[int, int] = {}
    gid = 0
    toks = text.split()
    for s in slots:
        toks_start, toks_end = token_index(text, s.char_start), token_index(text, max(s.char_start, s.char_end - 1))
        k = toks_start
        while k <= toks_end:
            if any(c.isdigit() for c in toks[k]) and k not in groups:
                start = k - 1 if k > toks_start and _is_month(toks[k - 1]) and (k - 1) not in groups else k
                max_end = min(k + (1 if start < k else 2), toks_end)
                end = k
                while end < max_end:
                    # Stop at clause/sentence punctuation unless it is a month-day comma before a year ("July 12, 2012")
                    if toks[end][-1:] in ",;:!?. )]" and not (
                        toks[end][-1:] == "," and start < k and any(c.isdigit() for c in toks[end + 1])
                    ):
                        break
                    end += 1
                while end < toks_end and _is_month(toks[end]) and any(c.isdigit() for c in toks[end + 1]):
                    end += 1
                for j in range(start, end + 1):
                    groups[j] = gid
                gid += 1
                k = end + 1
            else:
                k += 1
    return groups


def _preflight(xs, ex, ch, series: dict) -> list[str]:
    """Static layout checks that need no voice: the hook band (measured with libass), each card's layout and each
    line chart's tags."""
    import tempfile

    from . import charts

    problems: list[str] = []
    if any(beat_holds(xs)) and not (ch.vo_chain and ch.sfx_enabled):
        problems.append("LISTEN_NEEDS_MIX:a listen pause needs a channel with vo_chain and sfx_enabled")
    hook_kind = "original_v2" if (ch.kind == "original" and ch.original_v2_hook) else ch.kind
    with tempfile.TemporaryDirectory(prefix="studio_hook_") as tmp:
        problems += assemble.hook_problems(ex.display["hook_text"], Path(tmp), kind=hook_kind)
        if ex.display.get("ask"):   # the ask is drawn in the hook's band: the same fit
            problems += [p.replace("HOOK_", "ASK_", 1)
                         for p in assemble.hook_problems(ex.display["ask"], Path(tmp), kind=hook_kind)]
    for i, b in enumerate(xs.beats, 1):
        v = b.visual
        if v is None:
            continue
        try:
            if v.type == "card":
                key = f"beat[{i}].card"
                groups = _number_groups(ex.surfaces[key], ex.slots_for(key))
                charts.card_preflight(ex.display[key], _spans(groups), hook_kind=hook_kind)
            elif v.type == "line":
                charts.line_preflight(series[v.series], ex.display[f"beat[{i}].label"], v.from_date, v.to_date,
                                      v.marks, unit=ch.series[v.series].kind)
        except (charts.LayoutError, LookupError) as exc:
            problems.append(f"LAYOUT:beat[{i}]:{str(exc)[:200]}")
    return problems


def _checkpoint(work: Path, stage: str, **info: Any) -> None:
    p = work / "checkpoint.json"
    doc = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"stages": {}}
    doc["last_stage"] = stage
    doc["updated_at"] = utc_now()
    doc.setdefault("stages", {})[stage] = {"at": doc["updated_at"], **info}
    p.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")


def _spans(groups: dict[int, int]) -> list[tuple[int, int]]:
    out: dict[int, list[int]] = {}
    for k, g in groups.items():
        out.setdefault(g, []).append(k)
    return [(min(v), max(v) + 1) for v in out.values()]


# ---- render ----------------------------------------------------------------------------------------------------
def _allowed_drawn(v, ex, i: int, pts: list, kind: str, credit: str) -> tuple[set[str], list[str]]:
    """Strings a frame may draw that contain a digit: real points, month labels, axis years, the counter sub-line,
    the credit; plus any run of consecutive tokens of the expanded card / label text."""
    from .values import axis_years, fmt, month_label

    allowed = {credit}
    texts = []
    if v.type == "card":
        texts.append(ex.display[f"beat[{i}].card"])
    else:
        texts.append(ex.display[f"beat[{i}].label"].upper())
        sel = [(d, val) for d, val in pts if v.from_date <= d <= v.to_date]
        allowed |= {fmt(val, kind) for _, val in sel}
        allowed |= {month_label(v.from_date), month_label(v.to_date)}
        allowed |= {y for _, y in axis_years([d for d, _ in sel])}
        d = dict(pts)
        allowed.add(f"{fmt(d[v.from_date], kind)} in {month_label(v.from_date)}  →  {month_label(v.to_date)}")
    runs = []
    for t in texts:
        toks = t.split()
        runs += [" ".join(toks[a:b]) for a in range(len(toks)) for b in range(a + 1, len(toks) + 1)]
    return allowed, runs


def drawn_check(v, ex, i: int, pts: list, kind: str, credit: str, rec: dict) -> tuple[dict[str, int], list[str]]:
    """(every string the frames drew with its frame count, the digit-bearing ones nothing proves)."""
    allowed, runs = _allowed_drawn(v, ex, i, pts, kind, credit)
    seen: dict[str, int] = {}
    for frame in rec["texts"]:
        for t in frame:
            seen[t] = seen.get(t, 0) + 1
    bad = sorted(t for t in seen if any(c.isdigit() for c in t) and t not in allowed and t not in runs)
    return seen, bad


def _original_segments(xs, ex, spans, bwords, work: Path, series: dict, credit: str, ch):
    """Draw one code-made visual per beat; every plotted number comes from the snapshotted BLS series. Counters and
    comparisons land on a value at the word where the narration's own {d:...} slot says it. Every string a frame draws
    that holds a digit must be one the expansion or the series proves (DRAWN_NOT_PROVEN)."""
    from . import charts
    from .evidence import token_index

    picks, drawn, problems = [], [], []
    for i, (beat, (s, e)) in enumerate(zip(xs.beats, spans), 1):
        v, dur = beat.visual, assemble.frame_dur(s, e)
        seg = work / f"seg_{i - 1:02d}_0.mp4"
        timing: dict = {}
        if v.type == "card":
            key = f"beat[{i}].card"
            groups = _spans(_number_groups(ex.surfaces[key], ex.slots_for(key)))
            rec = charts.card(ex.display[key], dur, seg, credit, groups)
            pts, kind = [], "currency"
        else:
            pts, kind = series[v.series], ch.series[v.series].kind
            label = ex.display[f"beat[{i}].label"]
            if v.type in ("counter", "compare"):
                key = f"beat[{i}].text"
                text = ex.surfaces[key]
                for sl in ex.slots_for(key):
                    if sl.kind == "data" and sl.ref == v.id:
                        for which, pos in sl.values.items():
                            k = token_index(text, pos)
                            if k < len(bwords[i - 1]) and f"t_{which}" not in timing:
                                timing[f"t_{which}"] = float(bwords[i - 1][k]["start"]) + 0.15
                fn = charts.counter if v.type == "counter" else charts.compare
                rec = fn(pts, label, v.from_date, v.to_date, dur, seg, credit, unit=kind,
                         t_from=timing.get("t_from"), t_to=timing.get("t_to"))
            else:
                rec = charts.line(pts, label, v.from_date, v.to_date, v.marks, dur, seg, credit, unit=kind)
        seen, bad = drawn_check(v, ex, i, pts, kind, credit, rec)
        if bad:
            problems.append(f"DRAWN_NOT_PROVEN:beat[{i}]:{bad[:4]}")
        drawn.append({"beat": i, "frames": rec["frames"], "texts": seen})
        _log(f" beat {i}: {dur:.2f}s visual={v.type} {timing or ''}")
        picks.append({"beat": i, "shot": 1, "span": [round(s, 3), round(e, 3)], "visual": v.model_dump(),
                      "timing": timing, "segment_sha256": media.sha256_file(seg), "segment": seg.name})
    return picks, drawn, problems


def _caption_words(words: list[dict], xs, ex) -> list[dict]:
    """Aligned words + their display form ("show") + number groups ("g"), beat by beat."""
    out, acc, gbase = [], 0, 0
    for i, b in enumerate(xs.beats, 1):
        key = f"beat[{i}].text"
        toks, shows = ex.surfaces[key].split(), ex.display[key].split()
        if len(toks) != len(shows):
            raise RuntimeError(f"display tokens differ from spoken tokens in {key}")
        groups = _number_groups(ex.surfaces[key], ex.slots_for(key))
        for k, show in enumerate(shows):
            w = dict(words[acc + k])
            w["show"] = show
            if k in groups:
                w["g"] = gbase + groups[k]
            out.append(w)
        acc += len(toks)
        gbase += 1000
    return out


def _receipt_evidence(ex, expanded_sha: str, drawn_sha: str | None, drawn_ok: bool, series: dict, ledger) -> dict:
    from . import bls
    from .evidence import EVIDENCE_VERSION

    return {"version": EVIDENCE_VERSION, "ok": True, "expanded_sha256": expanded_sha,
            "drawn": {"ok": drawn_ok, "sha256": drawn_sha},
            "sources": [{k: f[k] for k in ("id", "url", "body_sha256", "extractor_version")} for f in ex.facts],
            "bls": {sid: {"points": len(pts), "first": pts[0][0], "last": pts[-1][0],
                          "raw_sha256": (ex.series.get(sid) or {}).get("raw_sha256"), **bls.meta(ledger, sid)}
                    for sid, pts in series.items()}}


def cmd_check(a: argparse.Namespace) -> int:
    """Every check that needs no voice, plus a preview of every expanded surface. Not a render attempt."""
    ch, ledger = channel(a.channel), Ledger()
    script, _, problems = load_script(Path(a.script))
    if script is None:
        return _out({"ok": False, "stage": "schema", "problems": problems})
    xs, ex, series, problems = _prepare(script, ch, ledger)
    problems, advice = gate.split(problems, test=getattr(a, "test", False))  # taste is advice, never a refusal
    if xs is not None and not problems:
        problems += _preflight(xs, ex, ch, series)
        if ch.kind == "mode_b":
            if not getattr(a, "allow_repeat_cast", False):
                problems += diversity.check_diversity(script, ledger, a.channel)
            problems += scale.compare_problems(script, ex)
            problems += ladder.problems(script, ex)
            problems += flight.problems(script, ex)
    if ch.idea_gate and not getattr(a, "no_idea_gate", False):
        problems += ideas.problems(script, ledger, a.channel)
    problems, adv = gate.split(problems, test=getattr(a, "test", False))
    advice += adv
    if xs is not None and {"nasa_images", "nasa_svs"} & set(ch.sources):  # before the render's hours of frame checks
        advice += footage.scarcity_advice([b.footage for b in script.beats], ch.sources)
    preview = ex.surfaces if ex is not None else {}
    pace = script_pace(ch.speed, ch.vo_chain, tts_engine=ch.tts_engine,
                       deep_70s=(script.duration_mode == "deep_70s") if script is not None else False)
    score = None
    if xs is not None:  # the script half of the viral-craft score, doubled to read on the same 0-100 scale
        score = craft.combine(craft.script_score(xs, pace=pace), None)
        if not problems and ch.enforce_bible_rules:
            problems += craft.bible_problems(score["script"], raw_beats=[b.text for b in script.beats],
                                             duration_mode=script.duration_mode)
        advice += craft.floor_problems(score, ch.craft_min_score)
        problems, adv = gate.split(problems, test=getattr(a, "test", False))
        advice += adv
    title_lint = publish.lint_title(ex.surfaces["title"]) if ex is not None else None
    measured = None
    if getattr(a, "voice", False) and xs is not None and not problems:
        # the render's own voice step on a scratch folder; the take is cached and the render reuses it
        (DATA / "cache").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=DATA / "cache") as d:
            vs = _voice_step(ch, xs, Path(d), test=getattr(a, "test", False))
        problems += vs["problems"]
        measured = {"seconds": round(vs["audio_len"], 2), "cached": vs["cached"], "key": vs["key"],
                    "voice": vs["active_voice"], "engine": ch.tts_engine, "speed": ch.speed,
                    **({k: vs["audit"][k] for k in ("wpm", "silence_pct", "passed")} if vs["audit"] else {})}
    return _out({"ok": not problems, "problems": problems, "advice": advice, "expanded": preview,
                 "narration_seconds_estimate": round(total_estimated_seconds(xs, pace), 1) if xs else None,
                 "voice_measured": measured,
                 "title_lint": title_lint,
                 "craft": score})


VOICE_FIXES = {
    # WPM is spoken words over spoken seconds: cutting words cuts seconds too, so only pace or pauses move it
    "VOICE_TOO_FAST_WPM": "slow the voice (channel speed) or give the lines more pauses (full stops, commas); cutting "
                          "words alone keeps the same pace",
    "VOICE_TOO_SLOW_WPM": "speed the voice up (channel speed) or tighten the lines (fewer pauses)",
}


def script_voice(ch, xs) -> str:
    """The script's own narrator when it names one, else the channel's voice (rotated over its pool)."""
    return getattr(xs, "voice", None) or voice.select_voice(ch.voice, ch.voice_pool, xs.topic_key)


def _voice_step(ch, xs, work: Path, test: bool = False) -> dict:
    """Make the narration exactly as the render speaks it (or reuse that very take, voice.cached_voice) and judge it:
    the real length, then the voice audit. `studio check --voice` and `studio render` both run this, so a check
    measures the take the render will use."""
    active_voice = script_voice(ch, xs)
    is_deep70s = xs.duration_mode == "deep_70s"
    twist = craft.twist_index(xs)
    climax = craft.climax_index(xs) if is_deep70s else None
    anchor_after = twist if ch.breathing_score else None
    spoken_beats, pron_plans = voice.apply_pronunciation([b.text for b in xs.beats])
    tts = dict(voice=active_voice, speed=ch.speed, engine=ch.tts_engine, model=ch.tts_model, instruct=ch.tts_instruct,
               stability=ch.tts_stability, similarity=ch.tts_similarity)
    take = getattr(xs, "voice_take", None)
    if take:   # operator 2026-12-18: a recorded take is used as it is; its pauses are the performance
        if not Path(take).is_file():
            return {"wav": work / "vo.wav", "vo_info": None, "key": None, "cached": False, "audio_len": 0.0,
                    "audit": None, "problems": [f"VOICE_TAKE_MISSING:voice_take:{take} | fix: give the path of the "
                                                f"recorded narration"], "active_voice": "voice_take",
                    "spoken_beats": spoken_beats, "pron_plans": pron_plans, "has_pron": False,
                    "spoken_text": " ".join(spoken_beats), "is_deep70s": is_deep70s, "twist": twist,
                    "climax": climax, "anchor_after": anchor_after, "bypassed": []}
        media.run(["ffmpeg", "-y", "-v", "error", "-i", str(take), "-ac", "1", "-ar", "24000", str(work / "vo.wav")])
        (work / "narration.txt").write_text(" ".join(spoken_beats), encoding="utf-8")   # the captions align to it
        _log(f"  voice: the recorded take {take}")
        vo_info, key, cached, active_voice = None, "take:" + media.sha256_file(Path(take)), False, "voice_take"
    elif ch.vo_chain:  # beat by beat, dead air cut, gaps chosen (voice.make_voice_beats)
        chain = dict(twist=twist, climax=climax, anchor_after=anchor_after, roles=[b.role for b in xs.beats],
                     deep_70s=is_deep70s)
        if any(beat_holds(xs)):   # only then: every other script keeps its cached voice key
            chain["holds"] = beat_holds(xs)

        def make():
            return voice.make_voice_beats(spoken_beats, work, **tts, **chain)[1]
    else:
        chain = {}

        def make():
            voice.make_voice(" ".join(spoken_beats), work, **tts)
            return None

    if not take:
        vo_info, key, cached = voice.cached_voice(make, work, DATA / "cache" / "voice",
                                                  {"beats": spoken_beats, "chain": bool(ch.vo_chain), **tts, **chain})
    wav = work / "vo.wav"
    if cached:
        _log(f"  voice reused from cache {key[:12]} (same text, voice and settings as an earlier check or render)")
    if vo_info is not None:
        _log(f"  dead air: {len(vo_info['cuts'])} pause(s) shortened, {vo_info['removed_sec']:.2f}s removed")
    if getattr(xs, "ending_arm", None) == "loop":  # loop-ending experiment: no dead air at the seam
        voice.trim_trailing_silence(wav, voice.LOOP_SEAM_TAIL_SEC)
    audio_len = media.duration(wav)
    min_s, max_s = duration_bounds(xs, ch)
    problems, bypassed = gate.split(measured_length_problems(audio_len, min_sec=min_s, max_sec=max_s), test=test)
    spoken_text = " ".join(spoken_beats)
    audit = None
    if not problems:
        audit = voice.audit_voice_wav(wav, voice.spoken_word_count(spoken_text), wpm_min=ch.wpm_min,
                                      wpm_max=ch.wpm_max)
        _log(f"  voice audit: WPM={audit['wpm']}, silence={audit['silence_pct']}%, "
             f"presence={audit['presence_2_5k_pct']}%, passed={audit['passed']}")
        if ch.enforce_voice_audit and not audit["passed"] and not getattr(xs, "silent", False):  # unheard: pace is moot
            problems = [f"{p} | fix: {VOICE_FIXES[p.split(':')[0]]}" if p.split(":")[0] in VOICE_FIXES else p
                        for p in audit["problems"]]
    return {"wav": wav, "vo_info": vo_info, "key": key, "cached": cached, "audio_len": audio_len, "audit": audit,
            "problems": problems, "active_voice": active_voice, "spoken_beats": spoken_beats,
            "pron_plans": pron_plans, "has_pron": any(p["written"] != p["spoken"] for p in pron_plans),
            "spoken_text": spoken_text, "is_deep70s": is_deep70s, "twist": twist, "climax": climax,
            "anchor_after": anchor_after, "bypassed": [b for b in bypassed if b.startswith("TEST_BYPASS:")]}


def _craft_measurements(*, work: Path, final: Path, wav: Path, picks: list[dict], moves: list[dict],
                        flashes: list[float], loudness: dict, mix: dict | None, cues: list, twist_at: float | None,
                        words: list[dict], audio_len: float, kinetic: bool, badges: list[dict],
                        cap_words: list[dict], allow_gap_windows: list[tuple[float, float]] | None = None,
                        uncluttered: bool = False, min_gap_sec: float | None = None) -> dict:
    """What the media half of the viral-craft score is computed from: every value is measured on this render's own
    files (the voice it was built on, the bed stem, the finished video), none is taken from a setting."""
    from . import mixer

    gaps, tail = craft.voice_gaps(
        wav,
        min_gap=craft.DEAD_AIR_SEC if min_gap_sec is None else float(min_gap_sec),
        allow_windows=allow_gap_windows,
    )
    shots = [(float(p["span"][0]), float(p["span"][1])) for p in picks]
    punches = [round(s + m["punch_at"], 3) for (s, _), m in zip(shots, moves) if m.get("punch_at") is not None]
    frame = work / "craft_frame0.jpg"
    media.run(["ffmpeg", "-y", "-v", "error", "-ss", "0.2", "-i", str(final), "-frames:v", "1", "-q:v", "2",
               str(frame)])
    # rows 660-1120: the picture between the hook box and the caption line, so neither is measured as "brightness"
    frame0 = craft.frame_stats(frame, rows=(660, 1120))
    bed: dict = {"present": False}
    stem = work / "stem_bed.wav"
    if mix is not None and stem.is_file():
        speech: list[list[float]] = []
        for w in words:
            if speech and float(w["start"]) - speech[-1][1] < 0.12:
                speech[-1][1] = float(w["end"])
            else:
                speech.append([float(w["start"]), float(w["end"])])
        track = next((Path(x["path"]) for x in mix["inputs"] if x["role"] == "music"), None)
        bed = {"present": True, **mixer.stem_levels(stem, [(a, b) for a, b in speech], audio_len, reference=track)}
    lines = assemble.caption_lines(assemble.merge_tokens(cap_words), sentence_break=kinetic, single_line=kinetic)
    return {"dead_air": gaps, "tail_silence": tail, "shots": shots, "punches": punches, "frame0": frame0,
            "lufs": loudness.get("after"), "true_peak_db": loudness.get("true_peak"), "bed": bed,
            "cues": [{"id": c.id, "t": c.t} for c in cues], "twist_at": twist_at,
            "captions": {"kinetic": kinetic, "badges": len(badges), "uncluttered": uncluttered,
                         "numbers": len({w["g"] for w in cap_words if w.get("g") is not None
                                         and any(ch.isdigit() for ch in str(w.get("show", "")))}),
                         "max_line_words": max((len(x) for x in lines), default=0)},
            "motion": {"moving_shots": sum(1 for m in moves if m), "shots": len(shots), "flashes": len(flashes)}}


# mode_b limiter ceiling (assemble.normalize_loudness): -2.0 dBFS measured -1.9 dBTP after AAC; the QC gate is
# qc.MAX_TRUE_PEAK_DB = -1.0 dBTP
MODE_B_CEILING_DB = -2.0


def video_name(topic_key: str) -> str:
    """File name of a render's finished video: its topic, so the file says what it is wherever it is copied or sent
    (it was "final.mp4" for every render until 2026-12-14). The ledger stores the full path; nothing reads the name."""
    return f"{topic_key}.mp4"


def cmd_render(a: argparse.Namespace) -> int:
    ch = channel(a.channel)
    script, script_sha, problems = load_script(Path(a.script))
    if ch.kind == "mode_b" and (script is None or (script.ladder is None and script.flight is None)):
        # the frame checker judges picked footage; a ladder or a flight draws its own and picks none
        from . import vision
        try:
            vision.ensure_ready(timeout=3.0)
        except vision.OllamaUnavailable as exc:
            return _out({"ok": False, "stage": "preflight", "problems": [str(exc)]})
    ledger = Ledger()
    if script is None:
        return _out({"ok": False, "stage": "schema", "problems": problems})
    if not getattr(a, "allow_existing_topic", False) and ledger.topic_published_or_pending(a.channel, script.topic_key):
        problems.append(f"TOPIC_ALREADY_USED:{script.topic_key}")
    if ch.idea_gate and not getattr(a, "no_idea_gate", False):
        problems += ideas.problems(script, ledger, a.channel)
    problems, advice = gate.split(problems, test=getattr(a, "test", False))  # taste is advice, never a refusal
    accessed = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    xs = ex = None
    series: dict = {}
    if not problems:  # every number is expanded and checked before anything is rendered
        xs, ex, series, problems = _prepare(script, ch, ledger, accessed=accessed)
        problems, adv = gate.split(problems, test=getattr(a, "test", False))
        advice += adv
    rungs: list = []
    route: list = []
    if not problems and xs is not None:
        pace_pre = script_pace(ch.speed, ch.vo_chain, tts_engine=ch.tts_engine,
                               deep_70s=(script.duration_mode == "deep_70s"))
        pre_craft = craft.combine(craft.script_score(xs, pace=pace_pre), None)
        if ch.enforce_bible_rules:
            problems += craft.bible_problems(pre_craft["script"], raw_beats=[b.text for b in script.beats],
                                             duration_mode=script.duration_mode)
        problems += craft.floor_problems(pre_craft, ch.craft_min_score)
        problems, adv = gate.split(problems, test=getattr(a, "test", False))
        advice += adv
    if not problems:
        problems += _preflight(xs, ex, ch, series)
        if ch.kind == "mode_b":
            if not getattr(a, "allow_repeat_cast", False):
                problems += diversity.check_diversity(script, ledger, a.channel)
            problems += scale.compare_problems(script, ex)
            rungs, ladder_problems = ladder.resolve(script, ex)
            problems += ladder_problems
            route, flight_problems = flight.resolve(script, ex)
            problems += flight_problems
            if rungs and ch.ladder_renderer == "hyperframes":
                problems += hf.problems()      # known before the voice is made, not after
    problems, adv = gate.split(problems, test=getattr(a, "test", False))
    advice += adv
    if problems:
        return _out({"ok": False, "stage": "script", "problems": problems, "advice": advice})
    for note in advice:
        _log(f"  advice (not a refusal): {note[:160]}")


    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    render_id = f"{a.channel}-{script.topic_key}-{stamp}"
    work = DATA / "renders" / render_id
    work.mkdir(parents=True, exist_ok=False)
    cache = DATA / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    (work / "script.json").write_bytes(Path(a.script).read_bytes())
    expanded_bytes = ex.to_json(script_sha)
    (work / "expanded.json").write_bytes(expanded_bytes)
    expanded_sha = hashlib.sha256(expanded_bytes).hexdigest()

    from . import pronounce

    pace = script_pace(ch.speed, ch.vo_chain, tts_engine=ch.tts_engine,
                       deep_70s=(script.duration_mode == "deep_70s") if script is not None else False)
    _log(f"[1/5] voice ({word_count(xs.narration)} words, est {total_estimated_seconds(xs, pace):.1f}s, "
         f"voice={script_voice(ch, xs)})")
    vs = _voice_step(ch, xs, work, test=getattr(a, "test", False))  # before any picture is drawn
    if vs["problems"]:
        if vs["audit"] is None:  # the real length is out of bounds
            return _out({"ok": False, "stage": "voice", "render_id": render_id, "problems": vs["problems"],
                         "narration_seconds_estimate": round(total_estimated_seconds(xs, pace), 1)})
        return _out({"ok": False, "stage": "voice", "render_id": render_id,
                     "problems": vs["problems"], "voice_audit": vs["audit"]})
    wav, vo_info, vo_audit, audio_len = vs["wav"], vs["vo_info"], vs["audit"], vs["audio_len"]
    active_voice, spoken_beats, pron_plans, has_pron = (vs["active_voice"], vs["spoken_beats"], vs["pron_plans"],
                                                        vs["has_pron"])
    spoken_text, is_deep70s, twist, climax, anchor_after = (vs["spoken_text"], vs["is_deep70s"], vs["twist"],
                                                            vs["climax"], vs["anchor_after"])
    align_path = None
    if ch.align_mode == "forced":
        if has_pron:
            spoken_align = work / "narration_spoken.txt"
            spoken_align.write_text(spoken_text, encoding="utf-8")
            align_path = spoken_align
        else:
            align_path = work / "narration.txt"
    _, asr_words = voice.make_captions(wav, work, align_text=align_path)
    if has_pron:
        full_plan = {
            "written": " ".join(p["written"] for p in pron_plans),
            "spoken": spoken_text,
            "groups": [g for p in pron_plans for g in p["groups"]],
        }
        asr_words = pronounce.restore_words(asr_words, full_plan)
    _checkpoint(work, "voice_done", audio_len=round(audio_len, 3))
    words = assemble.align_words(xs, asr_words)  # captions show the expanded script's words, timed by the recognizer
    spans = assemble.beat_spans_aligned(xs, words, audio_len)
    if vo_info is not None:
        # the beats were joined by this program, so each beat's first sample is known exactly; the recognizer's
        # word times (20-60 ms of jitter) no longer decide where a cut, a whoosh or the twist flash lands
        starts = [0.0] + [float(b[0]) for b in vo_info["beats"][1:]]
        spans = [(st, starts[k + 1] if k + 1 < len(starts) else audio_len) for k, st in enumerate(starts)]
    bwords = assemble.beat_words(xs, words, spans)
    cap_words = _caption_words(words, xs, ex)
    twist_at = spans[twist][0] if twist is not None else None
    climax_at = spans[climax][0] if climax is not None else None
    until = assemble.hook_until(spans)
    badges: list[dict] = []
    if ch.kinetic_captions and not (is_deep70s and ch.kind == "mode_b"):
        badges = assemble.plan_badges(cap_words, hook_until=until, end=audio_len)
        if ch.kind == "mode_b" and script.compare is not None:  # the scale picture owns that part of the frame
            shown_at = scale.windows(xs.beats[-1].text, bwords[-1], spans[-1][0], audio_len)
            badges = [b for b in badges if all(b["end"] <= w0 or b["start"] >= w1 for w0, w1 in shown_at)]
    scene = timeline = None
    silent = bool(getattr(script, "silent", False))   # no voice heard: no spoken-word captions, no caption track
    if rungs:  # a zoom-out ladder: one continuous drawn picture; its own numbers replace the stat badges
        scene = ladder.build_scene(rungs)
        timeline, ladder_problems = ladder.build_timeline(scene, cap_words, audio_len, long_count=silent)
        if ladder_problems:
            return _out({"ok": False, "stage": "ladder", "render_id": render_id, "problems": ladder_problems})
        badges = []
    elif route:  # a flight path: drawn scenes on the voice's clock, with their own few words on screen
        timeline, flight_problems = flight.build_timeline(route, cap_words, audio_len)
        if flight_problems:
            return _out({"ok": False, "stage": "flight", "render_id": render_id, "problems": flight_problems})
        badges = []
    drawn_video = bool(rungs or route)
    footage_shots = ch.kind == "mode_b" and not drawn_video
    segment_plan = assemble.plan_segments(xs, spans) if footage_shots else []
    beat_shots = [
        assemble.sub_shots_for_role(span, b.role, deep_70s=is_deep70s, words=bw)
        for b, span, bw in zip(xs.beats, spans, bwords)
    ] if footage_shots else []
    moves: list[dict] = []
    if ch.visual_motion and footage_shots:
        flat, t_abs = [], 0.0
        for span, durs in zip(spans, beat_shots):
            t_abs = span[0]
            for d in durs:
                flat.append((t_abs, t_abs + d))
                t_abs += d
        moves = look.plan_moves(flat, emphasis=[b["start"] + 0.06 for b in badges], twist_at=twist_at, climax_at=climax_at)

    _log(f"[2/5] pictures for {len(spans)} beats (audio {audio_len:.2f}s)")
    rng = random.Random(script_sha)
    used: set[str] = set()
    shown = ledger.shown_assets(a.channel, except_topic=script.topic_key)
    _log(f"  {len(shown)} clips already shown in other Shorts: tried last")
    asset_counts: dict[str, int] = {}
    last_asset_key: str | None = None
    max_asset_uses = 2 if is_deep70s else 1
    segments, picks, drawn, draw_problems = [], [], [], []
    if ch.kind == "original":
        picks, drawn, draw_problems = _original_segments(xs, ex, spans, bwords, work, series,
                                                         _credit(xs, ch, series), ch)
        segments = [work / p["segment"] for p in picks]
    previous_look = None
    seen_hashes = ledger.recent_shot_hashes(a.channel, limit=500) if footage_shots else []
    pending_shot_hashes: list[tuple[str, int]] = []
    shot_no = 0
    def _render_footage_segment(seg_spec: assemble.SegmentSpec) -> None:
        nonlocal last_asset_key, previous_look, shot_no
        for i in seg_spec.beat_indices:
            beat, span = xs.beats[i], spans[i]
            shots = beat_shots[i]
            lines = assemble.shot_lines(beat.text, bwords[i], shots)
            holds = assemble.shot_hold_limits(span, bwords[i], shots,
                                              assemble.role_max_shot(beat.role, deep_70s=is_deep70s))
            _log(f" beat {i + 1}: {span[1] - span[0]:.2f}s in {len(shots)} shot(s), query={beat.footage!r}")
            t0 = span[0]
            others = nearest_first([b.footage for b in xs.beats], i)
            for k, dur in enumerate(shots):
                prev_hash_len = len(seen_hashes)
                # the operator's own clip first, for as long as it lasts (beat.clip, 2026-12-17)
                pick = footage.pick_clip(beat.clip, t0 - span[0], dur, line=lines[k], ledger=ledger) if beat.clip else None
                query = f"clip:{Path(beat.clip).name}" if pick else ""
                if pick is None:
                    # own query; then reuse; then the Short's other queries, nearest beat first (footage.pick_shot)
                    pick, query = pick_shot(beat.footage, dur, others=others, ledger=ledger, used=used, cache=cache,
                                            rng=rng, log=_log, line=lines[k], previous=previous_look,
                                            opening=(i == 0 and k == 0), sources=ch.sources, seen_hashes=seen_hashes,
                                            max_asset_uses=max_asset_uses, asset_counts=asset_counts,
                                            last_asset_key=last_asset_key, shown=shown, generate_missing=True,
                                            generate_only=bool(getattr(a, "generated", False)))
                last_asset_key = pick.asset_key
                previous_look = pick.last_look
                if len(seen_hashes) > prev_hash_len:
                    pending_shot_hashes.append((pick.asset_key, seen_hashes[-1]))
                seg = work / f"seg_{i:02d}_{k}.mp4"
                move = moves[shot_no] if moves else None
                shot_no += 1
                if pick.media_type == "video":
                    if pick.src_w > 0 and pick.src_h > pick.src_w:
                        assemble.render_native_vertical_segment(
                            pick.url, pick.start, dur, seg, badge=pick.provenance_badge or None, move=move
                        )
                    else:
                        media.render_video_segment(pick.url, pick.start, dur, seg, move=move)
                else:
                    media.render_image_segment(Path(pick.local_path), dur, seg, move=move,
                                               badge=pick.provenance_badge if pick.asset_key.startswith("generated:") else None)
                segments.append(seg)
                picks.append({"beat": i + 1, "shot": k + 1, "span": [round(t0, 3), round(t0 + dur, 3)],
                              "asset_key": pick.asset_key, "media_type": pick.media_type, "url": pick.url,
                              "start": round(pick.start, 3), "title": pick.title, "record_sha256": pick.record_sha256,
                              "frame_checks": pick.frame_checks, "segment_sha256": media.sha256_file(seg),
                              "segment": seg.name, "src_w": pick.src_w, "src_h": pick.src_h, "line": lines[k],
                              "max_hold": holds[k],
                              "fit": pick.fit, "query": query, **({"move": move} if move else {})})
                t0 += dur

    if footage_shots:
        try:
            assemble.dispatch_segments(segment_plan, render_footage_fn=_render_footage_segment)
        except footage.ClipRefused as exc:
            return _out({"ok": False, "stage": "clip", "render_id": render_id, "problems": [str(exc)]})

    ladder_info = flight_info = None
    video = work / "video_noaudio.mp4"
    if rungs:
        try:
            sprites, photos, drawn_objects = ladder.load_sprites(
                scene, cache, skip_cpu_sprites=(ch.ladder_renderer == "hyperframes")
            )
        except ladder.LadderError as exc:
            return _out({"ok": False, "stage": "ladder", "render_id": render_id, "problems": [str(exc)]})
        _log(f" ladder: {len(rungs)} rungs, {len(timeline.moves)} jumps, {len(photos)} NASA photo(s), "
             f"{len(drawn_objects)} drawn")
        painter = ladder.Painter(scene, timeline, sprites, hud_from=until)
        drawn_by: dict = {"renderer": ch.ladder_renderer}
        if ch.ladder_renderer == "hyperframes":
            try:
                drawn_by["hyperframes"] = hf.render(painter, photos, video, work / "hyperframes", log=_log)
            except hf.HyperframesError as exc:      # no other look takes its place: the render stops here
                return _out({"ok": False, "stage": "ladder", "render_id": render_id, "problems": [str(exc)]})
        else:
            try:
                ladder.render(painter, video, log=_log)
            except ladder.LadderError as exc:      # a v2 ladder on the CPU painter: refused, never half drawn
                return _out({"ok": False, "stage": "ladder", "render_id": render_id, "problems": [str(exc)]})
        picks = [{"beat": 1, "shot": n + 1, "span": [0.0, round(audio_len, 3)], "asset_key": ph["asset_key"],
                  "media_type": "image", "url": ph["url"], "start": 0.0, "title": ph["title"],
                  "record_sha256": ph["record_sha256"], "frame_checks": [], "segment_sha256": ph["file_sha256"],
                  "segment": None, "rung": ph["rung"], "fit": "ladder", "query": None}
                 for n, ph in enumerate(photos)]
        ladder_info = {"rungs": [{"id": r.id, "kind": r.kind, "label": r.label, "number": r.number, "km": r.km}
                                 for r in rungs],
                       "timeline": timeline.to_json(), "photos": photos,
                       "silhouettes": ladder.silhouette_credits(scene), "maps": ladder.map_credits(scene),
                       "drawn": drawn_objects, **drawn_by}

    elif route:
        _log(f" flight: {script.flight.craft}, {len(route)} scenes, {timeline.frames} frames")
        painter = flight.Painter(script.flight.craft, timeline)
        try:
            flight.render(painter, video, log=_log)
        except flight.FlightError as exc:
            return _out({"ok": False, "stage": "flight", "render_id": render_id, "problems": [str(exc)]})
        flight_info = {"craft": script.flight.craft, "timeline": timeline.to_json(),
                       "drawn": flight.drawn_objects(script.flight.craft)}

    _log("[3/5] assemble")
    _checkpoint(work, "footage_done", segments=len(segments), ladder=bool(rungs), flight=bool(route))
    if not drawn_video:
        assemble.concat(segments, video)
    listens = [(i, b.listen) for i, b in enumerate(xs.beats) if b.listen is not None and vo_info is not None]
    # a listen pause: its note on screen for the silence after the beat, drawn as a badge (no digits, see Listen)
    notes = [{"text": ln.label, "start": round(float(vo_info["beats"][i][1]) + 0.05, 3),
              "end": round(float(vo_info["beats"][i + 1][0]) - 0.05, 3), "row": 0, "with_hook": False}
             for i, ln in listens]
    ass = work / "captions.ass"
    srt_path = work / "captions.srt"
    if not silent:
        assemble.write_srt(cap_words, srt_path)
    burned_cap_words = ([] if silent else
                        assemble.signaling_words(cap_words) if ch.caption_mode == "signaling" else cap_words)
    hook_kind = "original_v2" if (ch.kind == "original" and ch.original_v2_hook) else ch.kind
    assemble.build_ass(burned_cap_words, ex.display["hook_text"], until, kind=hook_kind, path=ass,
                       kinetic=ch.kinetic_captions, badges=badges + notes, twist_at=twist_at, climax_at=climax_at,
                       deep_70s=is_deep70s, ask=ex.display.get("ask"))
    shown = video
    if ch.kind == "mode_b" and script.compare is not None:
        png = scale.draw_compare(script.compare, scale.figure_text(script, ex), work / "compare.png")
        windows = scale.windows(xs.beats[-1].text, bwords[-1], spans[-1][0], audio_len)
        shown = work / "video_graphic.mp4"
        assemble.overlay_graphic(video, png, windows, shown)
        _log(f"  scale picture shown {', '.join(f'{a:.2f}-{b:.2f}s' for a, b in windows)}")
    final = work / video_name(script.topic_key)
    if ch.tts_engine == "elevenlabs":
        engine_tag = f"elevenlabs:{ch.tts_model or 'eleven_v4'}"
    else:
        engine_tag = "kokoro-82m"
    audio_inputs = [{"role": "voice", "path": str(wav), "sha256": media.sha256_file(wav), "engine": engine_tag,
                     "voice": active_voice, "speed": ch.speed, "cache_key": vs["key"], "reused": vs["cached"],
                     **({"muted": True} if silent else {})}]
    mux_wav = wav
    mix = None
    cues: list = []
    # a drawn video has its own look and its own hit flashes: the footage grade and the twist flash are not laid over it
    graded = ch.visual_motion and not drawn_video
    flashes = look.flash_times(twist_at, climax_at) if graded else []
    calm_spans = [
        (s0, s1) for b_item, (s0, s1) in zip(xs.beats, spans)
        if is_deep70s and getattr(b_item, "role", None) == "mechanism"
    ]
    vf_grade = look.final_filter(flashes, climax_at=climax_at, calm_spans=calm_spans or None) if graded else ""
    breathing_spans: list[tuple[float, float]] = []
    if ch.breathing_score:
        from . import mixer

        for k, (b_item, (s0, s1)) in enumerate(zip(xs.beats, spans)):
            if k not in (twist, climax) and getattr(b_item, "role", None) == "mechanism" and (
                is_deep70s or any(c.isdigit() for c in b_item.text)
            ):
                end_s = s1
                if twist_at and s0 < twist_at <= s1 + 0.05:
                    end_s = min(end_s, twist_at - mixer.TWIST_DROPOUT_PRE_SEC - 0.1)
                if climax_at and s0 < climax_at <= s1 + 0.05:
                    end_s = min(end_s, climax_at - mixer.CLIMAX_DROPOUT_PRE_SEC - 0.1)
                if end_s - s0 >= 0.4:
                    breathing_spans.append((s0, end_s))
                if len(breathing_spans) >= (4 if is_deep70s else 2):
                    break
    mood = getattr(script, "music_mood", None) or ch.music_mood
    if ch.vo_chain or ch.sfx_enabled or mood or silent:
        # the mastered mix (studio.mixer): vocal chain, ducked bed, effects on the beats; one stereo file
        from . import audio, mixer
        track = audio.select_track(mood, seed=script.topic_key) if mood else None
        if track is None and mood and ch.music_mood and mood != ch.music_mood:
            _log(f"  advice: the library has no '{mood}' bed; the channel's '{ch.music_mood}' plays")
            track = audio.select_track(ch.music_mood, seed=script.topic_key)
        if ch.sfx_enabled:
            cues = ladder.plan_cues(timeline) if rungs else flight.plan_cues(timeline) if route else \
                mixer.plan_cues(spans, twist=twist, climax=climax, pops=[b["start"] for b in badges],
                                documentary=bool(is_deep70s and ch.kind == "mode_b"))
        cues = cues + [mixer.Cue(ln.sound, round(float(vo_info["beats"][i][1]) + 0.1, 3), mixer.LISTEN_GAIN_DB,
                                 "listen") for i, ln in listens]
        mux_wav = work / "mix.wav"
        mix = mixer.master_mix(wav, mux_wav, bed=track, cues=cues, chain=ch.vo_chain, twist_at=twist_at,
                               climax_at=climax_at, breathing_spans=breathing_spans or None, mute_voice=silent,
                               lift_spans=None if silent else mixer.lift_spans(words, audio_len))
        audio_inputs.extend(mix["inputs"])
        _log(f"  mix: bed={'-' if track is None else track.id}, {len(cues)} effect cue(s)")
    if mix is not None:
        master_wav = work / "mix_master.wav"
        loudness = assemble.master_loudness_wav(mux_wav, master_wav, ceiling_db=MODE_B_CEILING_DB - 0.5,
                                                max_true_peak_db=qc.MAX_TRUE_PEAK_DB)
        assemble.final_mux(shown, master_wav, ass, final, vf_pre=vf_grade,
                           mastered=True)
        final_lufs, final_tp = media.loudness_and_peak(final)
        if final_lufs is not None and final_tp is not None:
            loudness = {**loudness, "after": final_lufs, "true_peak": final_tp}
        if final_tp is None or final_tp > qc.MAX_TRUE_PEAK_DB:
            loudness = assemble.normalize_loudness(final, true_peak_db=MODE_B_CEILING_DB,
                                                   max_true_peak_db=qc.MAX_TRUE_PEAK_DB)
    else:
        assemble.final_mux(shown, mux_wav, ass, final, vf_pre=vf_grade,
                           mastered=False)
        loudness = assemble.normalize_loudness(final, true_peak_db=MODE_B_CEILING_DB, max_true_peak_db=qc.MAX_TRUE_PEAK_DB)
    drawn_sha = None
    if drawn:
        drawn_bytes = json.dumps(drawn, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        (work / "drawn.json").write_bytes(drawn_bytes)
        drawn_sha = hashlib.sha256(drawn_bytes).hexdigest()

    _log("[4/5] QC")
    _checkpoint(work, "mux_done", video=final.name)
    # verify EVERY audio input (voice + any music bed/effects) against hash & music library policy,
    # plus pre-caption blackdetect & burned-caption word parity
    # Always verify burned-in captions against the FULL spoken script (`cap_words`, never `burned_cap_words`)
    qc_max_sec = qc.SHORTS_PLATFORM_MAX_SEC  # recipe, 2026-12-19: no length frame but YouTube's own Shorts limit
    result = qc.check(final, expected_audio_inputs=len(audio_inputs), audio_inputs=audio_inputs,
                      policy_path=MUSIC_FILE, raw_video=shown, ass_path=ass,
                      expected_words=None if silent else [w["word"] for w in cap_words],
                      max_caption_gap=3.0, loudness=loudness, max_sec=qc_max_sec)
    flash_audit = qc.flash_safety_audit(final)
    result["flash_safety"] = flash_audit
    if not flash_audit["passed"]:
        result["passed"] = False
        result["problems"].append(f"WCAG_FLASH_VIOLATION:{flash_audit['max_flashes_in_1s']} flashes/s > 3")
    vw_audit = {"silent_word_count": 0, "skipped": "silent Short"} if silent else qc.voice_word_audit(wav, words)
    result["voice_word_audit"] = vw_audit
    if vw_audit["silent_word_count"] >= 3:
        result["passed"] = False
        result["problems"].append(f"VOICE_WORD_GAPS:{vw_audit['silent_word_count']} silent aligned words")
    if draw_problems:
        result = {**result, "passed": False, "problems": [*result.get("problems", []), *draw_problems]}
    shots, shot_moves, shot_flashes = picks, moves, flashes
    if drawn_video:
        # the shot gates (length, hold across cuts, sharp coverage) measure cut footage; a drawn video has its own
        mb = qc.ladder_checks(work, final, timeline.frames, loudness=loudness,
                              max_hold=ladder.MAX_HOLD_SEC if rungs else flight.MAX_HOLD_SEC)
        result = {**result, "passed": result["passed"] and not mb["problems"],
                  "problems": [*result.get("problems", []), *mb["problems"]],
                  "mode_b": {k: v for k, v in mb.items() if k != "problems"}}
        result["mode_b"]["contact_sheet"] = ladder.contact_sheet(final, timeline, work / "contact_sheet.jpg").name
        hud_audit = qc.hud_layout_audit(painter)
        mot_audit = qc.motion_audit(work / "video_noaudio.mp4")
        result["mode_b"]["hud_audit"] = hud_audit
        result["mode_b"]["motion_audit"] = mot_audit
        if hud_audit["hard_clip_count"] > 0:
            result["passed"] = False
            result["problems"].append(f"HUD_CLIP:{hud_audit['hard_clip_count']} hard viewport clip(s)")
        if hud_audit.get("overlap_count", 0) > 0:
            result["passed"] = False
            result["problems"].append(f"HUD_OVERLAP:{hud_audit['overlap_count']} text overlap(s)")
        if mot_audit.get("freeze_stretches"):
            result["passed"] = False
            result["problems"].append(f"LADDER_MOTION_FREEZE:{len(mot_audit['freeze_stretches'])} static stretch(es)")
        # what the score calls a shot is, in one continuous picture, the stretch between two picture events (a zoom
        # starts or lands, a number appears, a count starts); every stretch moves (the view creeps or zooms)
        events = timeline.picture_events()
        shots = [{"span": [a_, b_]} for a_, b_ in zip(events, events[1:])]
        shot_moves = [{"zoom": True} for _ in shots]
        shot_flashes = [0.0, *timeline.hits]
    elif ch.kind == "mode_b":
        eff_max_shot = assemble.DEEP70S_CALM_MAX_SHOT_SEC if is_deep70s else assemble.MAX_SHOT_SEC
        vo = work / "vo.wav"
        mb = qc.mode_b_checks(work, picks, final, max_shot=eff_max_shot, loudness=loudness,
                              ending_arm=getattr(xs, "ending_arm", None),
                              seam_silence_sec=sum(voice.edge_silence(vo)) if vo.is_file() else None)
        result = {**result, "passed": result["passed"] and not mb["problems"],
                  "problems": [*result.get("problems", []), *mb["problems"]],
                  "mode_b": {k: v for k, v in mb.items() if k != "problems"}}
        result["mode_b"]["contact_sheet"] = sheet.make(work, final, picks, mb).name
    allow_gap_windows: list[tuple[float, float]] = []
    if vo_info is not None:
        if is_deep70s:
            for idx_b in range(len(vo_info["beats"]) - 1):
                allow_gap_windows.append((
                    max(0.0, float(vo_info["beats"][idx_b][1]) - 0.12),
                    float(vo_info["beats"][idx_b + 1][0]) + 0.12,
                ))
        else:
            if anchor_after is not None and 0 <= anchor_after + 1 < len(vo_info["beats"]) and (anchor_after + 1) not in (twist, climax):
                allow_gap_windows.append((
                    max(0.0, float(vo_info["beats"][anchor_after][1]) - 0.05),
                    float(vo_info["beats"][anchor_after + 1][0]) + 0.05,
                ))
            if climax is not None and 0 < climax < len(vo_info["beats"]):
                allow_gap_windows.append((
                    max(0.0, float(vo_info["beats"][climax - 1][1]) - 0.05),
                    float(vo_info["beats"][climax][0]) + 0.05,
                ))
    score = craft.combine(craft.script_score(xs, pace=pace), craft.media_score(_craft_measurements(
        work=work, final=final, wav=wav, picks=shots, moves=shot_moves, flashes=shot_flashes, loudness=loudness,
        mix=mix, cues=cues, twist_at=twist_at, words=words, audio_len=audio_len, kinetic=ch.kinetic_captions,
        badges=badges + notes, cap_words=burned_cap_words, allow_gap_windows=allow_gap_windows or None,
        uncluttered=bool(is_deep70s and ch.kind == "mode_b"),
        min_gap_sec=0.50 if is_deep70s else None)))
    low = craft.floor_problems(score, ch.craft_min_score)
    result = {**result, "advice": low, "craft": score}  # the craft floor is taste: advice, never a QC failure
    _log(f"  viral craft score {score['score']:.0f}/100 ({score['verdict']})")
    wr_receipt = None
    wr_cand = Path(a.script).with_suffix(".writer_receipt.json")
    if wr_cand.is_file():
        try:
            wr_receipt = json.loads(wr_cand.read_text(encoding="utf-8"))
        except Exception:
            wr_receipt = None
    ha_vo_wav = (
        Path(mix["voice_stem"])
        if (mix is not None and mix.get("voice_stem") and Path(mix["voice_stem"]).is_file())
        else wav
    )
    ha_doc = hook_audit.audit_render(
        work=work,
        script=script,
        xs=xs,
        spans=spans,
        words=words,
        mix_wav=master_wav if (mix is not None and master_wav.is_file()) else None,
        vo_wav=ha_vo_wav,
        bed_stem=(work / "stem_bed.wav") if (work / "stem_bed.wav").is_file() else None,
        cues=cues,
        flashes=shot_flashes,
        badges=badges,
        flash_safety=flash_audit,
        twist=twist,
        climax=climax,
        writer_receipt=wr_receipt,
        vo_chain_enabled=bool(ch.vo_chain and vo_info is not None),
        pivot_av_sync_enabled=bool(ch.sfx_enabled and footage_shots),
    )
    (work / "hook_audit.json").write_text(json.dumps(ha_doc, indent=1, ensure_ascii=False), encoding="utf-8")
    xray_path = hook_audit.write_xray_html(ha_doc, video_name=final.name, out_path=work / "hook_xray.html")
    result["hook_audit"] = {"passed": ha_doc["passed"], "problems": ha_doc["problems"], "xray": xray_path.name}
    if silent:   # nothing is spoken, so nothing can be masked
        ha_doc = {**ha_doc, "problems": [p for p in ha_doc["problems"] if not p.startswith("HOOK_SPEECH_MASKED")]}
        ha_doc["passed"] = not ha_doc["problems"]
    if not ha_doc["passed"]:
        result["passed"] = False
        result["problems"] = [*result.get("problems", []), *ha_doc["problems"]]
    test_bypassed: list[str] = []
    if getattr(a, "test", False):   # QC's feed guesses become advice; every other QC finding still fails it
        kept, qc_adv = gate.split(result["problems"], test=True)
        qc_bypassed = [x for x in qc_adv if x.startswith("TEST_BYPASS:")]
        result = {**result, "problems": kept, "passed": not kept, "test_bypassed": qc_bypassed}
        test_bypassed = [x for x in advice if x.startswith("TEST_BYPASS:")] + vs["bypassed"] + qc_bypassed
    video_sha = media.sha256_file(final)
    thumb_info = _make_thumbnail(work, final, ex.surfaces["title"])
    receipt = {"schema": "studio.receipt.v1", "render_id": render_id, "channel": a.channel,
               "topic_key": script.topic_key, "script_sha256": script_sha, "audio_len": round(audio_len, 3),
               "beats": picks, "audio_inputs": audio_inputs, "captions": ass.name, "srt": None if silent else srt_path.name, "silent": silent,
               "caption_mode": ch.caption_mode, "hook_text": ex.display["hook_text"],
               "loudness": loudness, "video_sha256": video_sha, "created_at": utc_now(),
               "caption_source": "script_text_aligned_to_asr",
               "craft": {"score": score["score"], "verdict": score["verdict"]},
               "hook_xray": xray_path.name,
               "thumbnail": thumb_info,
               "voice_audit": vo_audit,
               "voice": vo_info, "look": {"flashes": flashes, "badges": badges, "twist_at": twist_at,
                                          "climax_at": climax_at, "kinetic_captions": ch.kinetic_captions,
                                          "visual_motion": ch.visual_motion,
                                          "segments": [s.kind for s in segment_plan] if segment_plan else [],
                                          "mix": None if mix is None else {"voice": mix["voice"]}},
               "evidence": _receipt_evidence(ex, expanded_sha, drawn_sha, not draw_problems, series, ledger)}
    if getattr(a, "test", False):
        receipt["test"] = {"bypassed": test_bypassed}   # a test render: what it was allowed to break
    if ladder_info is not None:
        receipt["ladder"] = ladder_info
    if flight_info is not None:
        receipt["flight"] = flight_info
    (work / "receipt.json").write_text(json.dumps(receipt, indent=1, ensure_ascii=False), encoding="utf-8")

    _log("[5/5] ledger")
    _checkpoint(work, "qc_done", passed=bool(result["passed"]))
    ledger.record_render({"render_id": render_id, "channel": a.channel, "topic_key": script.topic_key,
                          "script_sha256": script_sha, "video_path": str(final), "video_sha256": video_sha,
                          "receipt_json": receipt, "qc_json": result,
                          "status": "QC_PASSED" if result["passed"] else "QC_FAILED", "created_at": utc_now()})
    if result["passed"]:
        for asset_k, dh in pending_shot_hashes:
            ledger.record_shot_hash(a.channel, render_id, asset_k, dh)
    return _out({"ok": result["passed"], "render_id": render_id, "video": str(final),
                 "hook_xray": str(xray_path), "qc": result})


def cmd_recheck(a: argparse.Namespace) -> int:
    """Re-prove an existing render from its stored snapshots only (never a fetch): the expansion must come out
    byte-identical to the expanded.json the video was made from. Renders from an older gate cannot be rechecked;
    render them again."""
    ledger = Ledger()
    r = ledger.get_render(a.render)
    if r is None:
        return _out({"ok": False, "problems": [f"NO_RENDER:{a.render}"]})
    ch = channel(r["channel"])
    work = Path(r["video_path"]).parent
    script, sha, problems = load_script(work / "script.json")
    if script is None:
        return _out({"ok": False, "render_id": a.render, "problems": problems})
    if sha != r["script_sha256"]:
        return _out({"ok": False, "problems": ["SCRIPT_CHANGED_SINCE_RENDER"]})
    receipt = json.loads(r["receipt_json"])
    ev = receipt.get("evidence") or {}
    stored_path = work / "expanded.json"
    if not stored_path.exists() or not ev.get("expanded_sha256"):
        return _out({"ok": False, "render_id": a.render,
                     "problems": ["NO_EXPANDED_PROOF: made by an older evidence gate; render the topic again"]})
    stored_bytes = stored_path.read_bytes()
    if hashlib.sha256(stored_bytes).hexdigest() != ev["expanded_sha256"]:
        return _out({"ok": False, "render_id": a.render, "problems": ["EXPANDED_SHA_MISMATCH"]})
    stored = json.loads(stored_bytes)
    hist_engine: str | None = None
    hist_speed: float | None = None
    for inp in (receipt.get("audio_inputs") or []):
        if isinstance(inp, dict) and (inp.get("engine") or inp.get("voice")):
            eng_raw = str(inp.get("engine") or "").lower()
            hist_engine = "elevenlabs" if ("eleven" in eng_raw and getattr(script, "duration_mode", "standard") == "deep_70s") else "kokoro"
            if inp.get("speed") is not None:
                try:
                    hist_speed = float(inp["speed"])
                except (TypeError, ValueError):
                    pass
            break
    if hist_engine is None and getattr(script, "duration_mode", "standard") == "standard":
        hist_engine = "kokoro"
    _, ex, _, problems = _prepare(
        script,
        ch,
        ledger,
        stored=stored,
        accessed=(stored.get("cli_lines") or {}).get("accessed", ""),
        tts_engine_override=hist_engine,
        speed_override=hist_speed,
        new_short=False,  # an existing render keeps the format rules it was made under
    )
    problems, _advice = gate.split(problems)
    if not problems and ex.to_json(sha) != stored_bytes:
        problems.append("EXPANSION_CHANGED")
    if problems:
        return _out({"ok": False, "render_id": a.render, "problems": problems})
    receipt["evidence"] = {**ev, "rechecked_at": utc_now()}
    ledger.update_render_receipt(a.render, receipt)
    (work / "receipt.json").write_text(json.dumps(receipt, indent=1, ensure_ascii=False), encoding="utf-8")
    return _out({"ok": True, "render_id": a.render, "expanded_sha256": ev["expanded_sha256"]})


def cmd_source(a: argparse.Namespace) -> int:
    """Fetch an allowlisted page and print its prose as numbered blocks of sentences: quotes are copied from here."""
    from . import sources

    ch = channel(a.channel)
    probs = sources.url_problems("source", a.url, ch.source_domains)
    if probs:
        return _out({"ok": False, "problems": probs})
    try:
        page = sources.fetch_page(Ledger(), a.url)
    except Exception as exc:
        return _out({"ok": False, "problems": [f"SOURCE_UNREACHABLE:{type(exc).__name__}:{str(exc)[:160]}"]})
    grep = (a.grep or "").lower()
    blocks = [{"block": k, "sentences": b.sentences} for k, b in enumerate(page.blocks)
              if not grep or grep in b.text.lower()]
    return _out({"ok": True, "url": a.url, "body_sha256": page.body_sha256, "blocks": blocks})


def cmd_status(a: argparse.Namespace) -> int:
    ledger = Ledger()
    chans = load_channels()
    out = {"ok": True, "channels": {}}
    for name, ch in chans.items():
        pin = ledger.get_pin(name)
        halt = ledger.get_halt(name)
        out["channels"][name] = {"kind": ch.kind, "label": ch.label, "theme": ch.theme,
                                 "pinned_channel_id": pin["channel_id"] if pin else None,
                                 "halted": dict(halt) if halt else None}
    return _out(out)


def cmd_bind(a: argparse.Namespace) -> int:
    from .publish import Refused, bind_from_legacy, bind_interactive

    ch, ledger = channel(a.channel), Ledger()
    try:
        if a.legacy_db:
            res = bind_from_legacy(a.channel, ch, ledger, Path(a.legacy_db))
        else:
            res = bind_interactive(a.channel, ch, ledger, timeout=a.timeout, open_browser=not a.no_browser)
    except Refused as exc:
        return _out({"ok": False, "refused": str(exc)})
    return _out({"ok": True, "pinned": res})


def cmd_rotate_client(a: argparse.Namespace) -> int:
    from .publish import Refused, rotate_client

    ch, ledger = channel(a.channel), Ledger()
    try:
        res = rotate_client(a.channel, ch, ledger, Path(a.staging_dir), timeout=a.timeout,
                            open_browser=not a.no_browser)
    except Refused as exc:
        return _out({"ok": False, "refused": str(exc)})
    return _out({"ok": True, "rotated": res})


def _make_thumbnail(work: Path, final: Path, title: str) -> dict:
    """thumbnail.jpg from the clean picture (no burned hook or captions) and the title; a failure is recorded, never fatal."""
    clean = work / "video_noaudio.mp4"
    try:
        out = thumbnail.make(clean if clean.is_file() else final, title, work / "thumbnail.jpg")
        return {"file": out.name, "title": title}
    except thumbnail.ThumbnailError as exc:
        _log(f"  thumbnail not made: {exc}")
        return {"file": None, "error": str(exc)[:300]}


def _board_telemetry(name: str, ch, ledger: Ledger, status: dict) -> dict:
    """The Statistics tab's 'Дърпай сега': the same read-only pull as `studio telemetry`; the page gets a summary."""
    from .telemetry import pull_channel_telemetry

    status.update(now="дърпам статистиките от YouTube")
    res = pull_channel_telemetry(name, ch, ledger, include_retention=True)
    return {k: res.get(k) for k in ("pulled_at", "analytics_status", "videos_count", "retention_drops_count", "notes")}


def _board_metadata(name: str, ch, ledger: Ledger, nid: int, title: str, desc: str, status: dict) -> dict:
    """Ask Studio's fix: the live video's title and description, behind verify() (studio/ask_studio.py)."""
    from . import ask_studio

    status.update(now="сменям заглавието и описанието в YouTube")
    return ask_studio.apply_fix(ChannelAPI(name, ch, ledger), ledger, name, nid, title, desc)


def _board_thumbnail(ledger: Ledger, rid: str, text: str, at: float, status: dict) -> dict:
    """The board's 'Нова миниатюра': a classroom film gets the frame at `at` with `text`; a Short gets the usual
    title card with `text` (or its own title). The video and its proofs are untouched."""
    from . import classroom

    r = ledger.get_render(rid)
    if r is None:
        raise ValueError(f"unknown render {rid}")
    work, video = Path(r["video_path"]).parent, Path(r["video_path"])
    status.update(now=f"миниатюра: {rid}")
    if json.loads(r["receipt_json"]).get("path") == "classroom":
        classroom.thumbnail(video, at, work / "thumbnail.jpg", text)
        return {"ok": True, "file": "thumbnail.jpg", "at": at, "text": text}
    title = text or json.loads((work / "expanded.json").read_text(encoding="utf-8"))["surfaces"]["title"]
    info = _make_thumbnail(work, video, title)
    if info["file"] is None:
        raise RuntimeError(info.get("error") or "thumbnail not made")
    return {"ok": True, **info}


def cmd_thumbnail(a: argparse.Namespace) -> int:
    """Remake a render's thumbnail (a new title) without a re-render; --upload sends it to the render's video."""
    ch, ledger = channel(a.channel), Ledger()
    r = ledger.get_render(a.render)
    if r is None:
        return _out({"ok": False, "problems": [f"unknown render {a.render}"]})
    work = Path(r["video_path"]).parent
    title = a.title or json.loads((work / "expanded.json").read_text(encoding="utf-8"))["surfaces"]["title"]
    info = _make_thumbnail(work, Path(r["video_path"]), title)
    if info["file"] is None:
        return _out({"ok": False, **info})
    res = {"ok": True, "thumbnail": str(work / info["file"]), "title": title}
    if a.upload:
        try:
            res.update(publish.set_render_thumbnail(a.channel, ch, ledger, a.render))
        except publish.Refused as exc:
            return _out({**res, "ok": False, "refused": str(exc)})
    return _out(res)


def cmd_classroom_import(a: argparse.Namespace) -> int:
    """A finished classroom film becomes a render: QC (16:9 profile) and every number on screen proven by its quote."""
    from . import classroom, sources

    ch, ledger = channel(a.channel), Ledger()
    claims = json.loads(Path(a.claims).read_text(encoding="utf-8"))
    res = classroom.import_film(
        ledger, a.channel, video=Path(a.video), source=Path(a.source),
        claims_doc={"facts": claims["facts"], "claims": claims["claims"]}, surfaces=claims["surfaces"],
        topic_key=a.topic, renders_dir=DATA / "renders",
        fetch=lambda url: sources.fetch_page(ledger, url, allowed_domains=ch.source_domains),
        thumb_at=a.thumb_at, thumb_text=a.thumb_text)
    return _out(res)


def cmd_drawn(a: argparse.Namespace) -> int:
    """An idea (or a written film document) to a drawn film render: write, check every cue and number, voice, draw,
    mix, QC and import. The render waits on the board for the operator's upload."""
    from datetime import datetime, timezone

    from . import sources
    from .drawn import make, writer

    ch, ledger = channel(a.channel), Ledger()
    fetch = lambda url: sources.fetch_page(ledger, url, allowed_domains=ch.source_domains)
    docs = DATA / "drawn" / a.channel
    docs.mkdir(parents=True, exist_ok=True)
    if a.doc:
        doc = json.loads(Path(a.doc).read_text(encoding="utf-8"))
    else:
        base = json.loads(Path(a.from_doc).read_text(encoding="utf-8")) if a.from_doc else None
        wr = writer.write(a.idea, runner=writer.runner_with_web(a.model or None), domains=ch.source_domains,
                          fetch=fetch, log=_log, base=base)
        doc = wr["doc"]
        stem = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{doc.get('topic_key') or 'draft'}"
        (docs / f"{stem}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        if not wr["ok"]:
            return _out({"ok": False, "stage": "write", "doc": str(docs / f"{stem}.json"),
                         "problems": wr["problems"]})
    if a.seconds:
        def rewrite(instruction: str, d: dict) -> dict | None:
            wr = writer.write(f"{instruction}\n\nTHE FILM'S IDEA:\n{d.get('idea') or ''}",
                              runner=writer.runner_with_web(a.model or None), domains=ch.source_domains, fetch=fetch,
                              log=_log, base=d)
            return wr["doc"] if wr["ok"] else None

        lw = DATA / "cache" / "drawn" / "length" / f"{doc.get('topic_key')}-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
        doc, measured = make.fit_length(doc, float(a.seconds), lw, ch=ch, rewrite=rewrite, log=_log)
        doc.setdefault("idea", "")
        stem = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{doc.get('topic_key') or 'draft'}-{round(measured)}s"
        (docs / f"{stem}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.write_only:
        return _out({"ok": True, "stage": "write", "doc": doc})
    work = DATA / "cache" / "drawn" / "work" / f"{doc.get('topic_key')}-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    try:
        res = make.build(doc, work, ch=ch, ch_name=a.channel, ledger=ledger, renders_dir=DATA / "renders", fetch=fetch,
                         workers=int(a.workers), log=_log)
    except make.DrawnError as exc:
        return _out({"ok": False, "stage": "build", "problems": exc.problems})
    return _out(res)


def cmd_publish(a: argparse.Namespace) -> int:
    from .publish import Refused, publish_render

    ch, ledger = channel(a.channel), Ledger()
    try:
        res = publish_render(a.channel, ch, ledger, a.render, log=_log, force=bool(getattr(a, "force", False)),
                             hold=bool(getattr(a, "hold", False)))
    except Refused as exc:
        return _out({"ok": False, "refused": str(exc)})
    return _out({"ok": True, **res})


def cmd_due(a: argparse.Namespace) -> int:
    from .publish import next_slot

    return _out({"ok": True, "channel": a.channel, **next_slot(Ledger(), a.channel, channel(a.channel))})


def cmd_sweep(a: argparse.Namespace) -> int:
    from .publish import sweep_channel

    ledger = Ledger()
    names = [a.channel] if a.channel else list(load_channels())
    out = {"ok": True, "channels": {}}
    for name in names:
        try:
            out["channels"][name] = sweep_channel(name, channel(name), ledger, dry_run=a.dry_run, log=_log)
        except Exception as exc:
            out["ok"] = False
            out["channels"][name] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    return _out(out)


def cmd_sync(a: argparse.Namespace) -> int:
    from .publish import reconcile_uploads

    ledger = Ledger()
    names = [a.channel] if a.channel else list(load_channels())
    out = {"ok": True, "channels": {}}
    for name in names:
        try:
            out["channels"][name] = reconcile_uploads(name, channel(name), ledger, apply=a.apply)
        except Exception as exc:
            out["ok"] = False
            out["channels"][name] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    return _out(out)


def cmd_telemetry(a: argparse.Namespace) -> int:
    from . import push_check
    from .telemetry import pull_channel_telemetry

    ledger = Ledger()
    if a.studio_stayed or a.push_check or a.rewards:  # read the ledger only; nothing is pulled from YouTube
        name = a.channel or "mode_b"
        out: dict = {"ok": True}
        try:
            if a.studio_stayed:
                out["entered"] = push_check.enter(ledger, name, a.studio_stayed[0], a.studio_stayed[1])
        except push_check.Refused as e:
            return _out({"ok": False, "error": str(e)})
        if a.push_check:
            out["push_check"] = push_check.check(ledger, name, threshold=a.threshold)
        if a.rewards:
            from .drawn import rewards
            out["rewards"] = rewards.for_channel(ledger, name)
        return _out(out)
    names = [a.channel] if a.channel else list(load_channels())
    out = {"ok": True, "channels": {}}
    for name in names:
        try:
            out["channels"][name] = pull_channel_telemetry(
                name, channel(name), ledger, include_retention=a.retention
            )
        except Exception as exc:
            out["ok"] = False
            out["channels"][name] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    return _out(out)


def _ending_arm(ch_name: str, override: str | None = None) -> str | None:
    """The loop-ending experiment's arm for the next script of `ch_name` (None while the experiment is off)."""
    from . import ending

    return ending.choose_arm(channel(ch_name), DATA / "scripts" / ch_name, override=override)


def cmd_report(a: argparse.Namespace) -> int:
    from . import experiments

    ledger = Ledger()
    names = [a.channel] if a.channel else list(load_channels())
    out = {"ok": True, "channels": {name: experiments.channel_report(ledger, name) for name in names}}
    return _out(out)


def cmd_next_arm(a: argparse.Namespace) -> int:
    from . import experiments

    ledger = Ledger()
    rec = experiments.recommend_next_arm(ledger, a.channel)
    return _out({"ok": True, **rec})


def cmd_plan(a: argparse.Namespace) -> int:
    from . import experiments, publish

    ch, ledger = channel(a.channel), Ledger()
    return _out({
        "ok": True,
        "channel": a.channel,
        "arm": experiments.recommend_next_arm(ledger, a.channel),
        "theme": diversity.recommend_next_theme(ledger, a.channel),
        "slot": publish.next_slot(ledger, a.channel, ch),
        "harness": [
            "1. CREATIVE PITCH (unchanged by linter rules): run `studio ideas` and write competing openings through its free lenses, using `theme.recommended_pillar`, `studio scout` and `studio diagnose`, without recycling `banned_opening_entity` or `recent_ladder_cast`.",
            "2. CRITIC SELECTION: pick the strongest 0-3s hook + natural story with zero clone overlap.",
            "3. BIBLE & EVIDENCE COMPILE: fetch verbatim NASA pages (`studio source`), compile through `mode_b.md` + `rules_v3.md`, run `studio check` + `studio render`, then watch/listen to the full MP4 before publishing.",
        ],
    })


def cmd_ideas(a: argparse.Namespace) -> int:
    """Read-only: free lenses, levers with their evidence, what to avoid, and each lens's result on this channel."""
    channel(a.channel)
    return _out({"ok": True, **ideas.brief(Ledger(), a.channel)})


def cmd_sky_hound(a: argparse.Namespace) -> int:
    """Ask the SDSS archive for strange real objects; each becomes an unconfirmed topic card with its real picture."""
    from . import hound, sky_hound

    return _out({"ok": True, **sky_hound.run(Ledger(), hound.default_runner(), status=lambda **k: print(k.get("now", ""), file=sys.stderr))})


def cmd_radar(a: argparse.Namespace) -> int:
    """Scan Tier-1 primary observatory feeds and Tier-2 science discovery wires, resolving to primary provenance URLs."""
    from . import radar

    ch = channel(a.channel)
    led = Ledger()
    diversity.sync_channel_archive(led, a.channel, ch, fetch_remote=True)
    items = radar.scan_radar(
        limit=int(a.limit),
        resolve_scouts=not bool(getattr(a, "no_resolve", False)),
        allowed_domains=ch.source_domains,
        ledger=led,
        channel=a.channel,
        exclude_covered=True,
    )
    return _out({"ok": True, "count": len(items), "items": [x.to_dict() for x in items]})


def _hound_topic(ledger: Ledger, explicit: str | None) -> tuple[str | None, str | None]:
    """The topic a write uses: the one given, else the operator's chosen hound card, else the best card in the reserve."""
    if explicit and explicit.strip():
        return explicit, None
    from . import hound_store

    hound_store.ensure(ledger)
    card = hound_store.next_topic(ledger)
    return (card["topic"], card["card_id"]) if card else (None, None)


def _hound_used(ledger: Ledger, card_id: str | None, res: dict) -> None:
    if card_id and res.get("ok"):
        from . import hound_store

        hound_store.set_status(ledger, card_id, "used", str(res.get("script") or ""))


def _render_contest(ledger: Ledger, ch_name: str, contest_id: str, *, allow_repeat_cast: bool = False) -> dict:
    """Render the script the operator accepted in a contest; the contest then records its render."""
    import io
    from contextlib import redirect_stdout
    from . import contest

    c = contest.load(ledger, contest_id)
    if c["status"] != "accepted" or not c["script_path"]:
        return {"ok": False, "problems": [f"contest {contest_id} is {c['status']}, not accepted"]}
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cmd_render(argparse.Namespace(channel=ch_name, script=c["script_path"], allow_existing_topic=False,
                                           allow_repeat_cast=allow_repeat_cast, no_idea_gate=False))
    doc = json.loads(buf.getvalue() or "{}")
    if rc == 0 and doc.get("ok") and doc.get("render_id"):
        contest._save(ledger, contest_id, status="rendered", render_id=doc["render_id"])
    return doc


def _render_contest_proc(ledger: Ledger, ch_name: str, contest_id: str, status: dict) -> dict:
    """The board's render of an accepted contest: `studio render` as its own process, so the page sees its progress
    and can stop it (`proc.kill_tree` on status["pid"]). Same contest bookkeeping as `_render_contest`."""
    from datetime import datetime, timezone
    from . import contest, proc

    c = contest.load(ledger, contest_id)
    # "Приеми всички" (operator 2026-12-19) accepts up to three: each is rendered in turn; one already rendered is
    # skipped, so "Опитай пак" after a failure renders only what is left
    paths = c.get("scripts_accepted") or ([c["script_path"]] if c["script_path"] else [])
    done = dict(c.get("rendered_scripts") or {})
    todo = [p for p in paths if p not in done]
    if c["status"] not in ("accepted", "rendered") or not todo:
        return {"ok": False, "problems": [f"contest {contest_id} is {c['status']}, nothing left to render"]}
    docs = []
    for n, script in enumerate(todo, 1):
        log_base = DATA / "board_jobs" / f"render-{contest_id}-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
        p = proc.spawn(proc.python_cmd("render", "--channel", ch_name, "--script", str(script)), cwd=TOOLS, log_base=log_base)
        status.update(pid=p.pid, log=log_base.with_suffix(".err").name,
                      now=f"рендер {n}/{len(todo)}: старт" if len(todo) > 1 else "рендер: старт")
        rc = proc.follow(p, log_base.with_suffix(".err"), status)
        try:
            doc = json.loads(log_base.with_suffix(".out").read_text(encoding="utf-8") or "{}")
        except (OSError, ValueError):
            doc = {}
        if status.get("stopped"):
            return {"ok": False, "stopped": True, "problems": ["stopped by the operator"], "log": status["log"]}
        if rc == 0 and doc.get("ok") and doc.get("render_id"):
            done[script] = doc["render_id"]
            first = c["render_id"] or doc["render_id"]
            contest._save(ledger, contest_id, status="rendered", render_id=first, payload={"rendered_scripts": done})
            c["render_id"] = first
        docs.append(doc or {"ok": False, "problems": [f"render exited with code {rc} and no result; see {status['log']}"]})
    if len(docs) == 1:
        return docs[0]
    return {"ok": all(d.get("ok") for d in docs), "render_id": c["render_id"], "renders": docs,
            "problems": [x for d in docs for x in (d.get("problems") or [])]}


def _drawn_proc(ch_name: str, idea: str, status: dict) -> dict:
    """The board's "Нарисувай филм": `studio drawn --idea` as its own process, so the page sees its progress and the
    stop button can end it."""
    from datetime import datetime, timezone
    from . import proc

    log_base = DATA / "board_jobs" / f"drawn-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    p = proc.spawn(proc.python_cmd("drawn", "--channel", ch_name, "--idea", idea), cwd=TOOLS, log_base=log_base)
    status.update(pid=p.pid, log=log_base.with_suffix(".err").name, now="рисуван филм: пише се сценарият")
    rc = proc.follow(p, log_base.with_suffix(".err"), status)
    try:
        doc = json.loads(log_base.with_suffix(".out").read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        doc = {}
    if status.get("stopped"):
        return {"ok": False, "stopped": True, "problems": ["stopped by the operator"], "log": status["log"]}
    return doc or {"ok": False, "problems": [f"studio drawn exited with code {rc} and no result; see {status['log']}"]}


def _auto_contest(ledger: Ledger, ch_name: str, topic: str | None, *, render) -> tuple[dict | None, dict]:
    """The contest step of `studio auto`: (a render to publish, or None; the report). It never waits in-process and
    never starts a contest: only the operator does, from the board or `studio contest` (operator, 2026-12-17: "no
    Конкурси can run unless i started it"). While a contest runs or waits it skips; an accepted one is rendered."""
    from datetime import datetime, timedelta, timezone
    from . import contest

    contest.ensure(ledger)
    rows = contest.contests(ledger, 500)
    stale = datetime.now(timezone.utc) - timedelta(hours=6)
    for c in rows:
        if c["status"] == "running" and datetime.fromisoformat(c["ts"]) < stale:
            contest._save(ledger, c["contest_id"], status="failed", payload={"note": "stale: the process running it stopped"})
            c["status"] = "failed"
    live = [c for c in rows if c["status"] in ("running", "awaiting_operator")]
    if live:
        return None, {"ok": True, "skipped": "awaiting_operator", "contest": live[0]["contest_id"], "status": live[0]["status"]}
    accepted = [c for c in rows if c["status"] == "accepted" and not c["render_id"]]
    if accepted:
        cid = accepted[0]["contest_id"]
        doc = render(ledger, ch_name, cid)
        if not doc.get("ok"):
            return None, {"ok": False, "stage": "render", "contest": cid, "render": doc}
        return doc, {"ok": True, "contest": cid}
    return None, {"ok": True, "skipped": "no_contest",
                  "note": "no accepted contest to render: start one in the board (Конкурс) and accept a script"}


def cmd_contest(a: argparse.Namespace) -> int:
    """Run the five-pair script contest, list contests, or act on one as the operator."""
    from . import contest, hound

    led = Ledger()
    contest.ensure(led)
    if a.list:
        return _out({"ok": True, "contests": contest.contests(led, 30)})
    if a.act:
        if not a.id:
            raise SystemExit("--act needs --id")
        try:
            res = contest.act(led, hound.default_runner() if a.act in ("send_back", "accept") else None, a.id, a.act,
                              letter=a.letter, beat=a.beat, text=a.text or "", note=a.note or "", ch_name=a.channel)
        except contest.ContestError as exc:
            return _out({"ok": False, "problems": [str(exc)]})
        if a.act == "accept":
            res["render"] = _render_contest(led, a.channel, a.id)
        return _out({"ok": True, **res})
    topic, card_id = (a.topic, None) if a.topic else _hound_topic(led, None)
    if a.card:
        topic, card_id = None, a.card
    if not (topic or card_id):
        return _out({"ok": False, "problems": ["no topic: give --card or --topic, or choose a card on the board"]})
    cid = contest.run_contest(led, hound.default_runner(), ch_name=a.channel, card_id=card_id, topic=topic,
                              operator_ideas=a.idea or "", status=lambda m: _log(f"contest: {m}"),
                              ending_arm=_ending_arm(a.channel))
    c = contest.load(led, cid)
    return _out({"ok": c["status"] == "awaiting_operator", "contest": cid, "status": c["status"], "note": c["note"],
                 "folder": c.get("folder"), "pairs": {p: v.get("state") for p, v in c["pairs"].items()},
                 "letters": c["letters"], "winner": c["winner"],
                 "peer": {L: v["peer_mean"] for L, v in (c["tally"].get("scripts") or {}).items()}})


def cmd_board(a: argparse.Namespace) -> int:
    """Open the local studio board: watch the hound and the renders, choose topics, add ideas, approve uploads."""
    from functools import lru_cache

    from . import board, contest, hound, hound_store
    from .publish import publish_render
    from .youtube import ChannelAPI

    ch = channel(a.channel)
    led = Ledger()
    domains = dict(ch.source_domains)
    runner = lru_cache(maxsize=1)(hound.default_runner)  # the model is picked on first use, so the page opens without one

    def run_hound(status):
        corpus = diversity.channel_archive_corpus(led, a.channel)
        cover = (lambda t, s: diversity.is_candidate_covered(t, s, led, a.channel, corpus=corpus)) if corpus else None
        return hound.run(led, runner(), domains=domains, cover_fn=cover, max_articles=int(a.max_articles), status=status)

    def run_contest(status, card_id, idea, contest_id=None):  # the board resolves the card and writes the row
        return contest.run_contest(led, runner(), ch_name=a.channel, card_id=card_id, operator_ideas=idea, contest_id=contest_id,
                                   status=lambda m: status.update(now=f"contest: {m}"))

    def contest_act(status, cid, body):
        status.update(now=f"contest {cid}: {body.get('action')}")
        return contest.act(led, runner(), cid, str(body.get("action") or ""), letter=body.get("letter"),
                           note=str(body.get("note") or "")[:2000], ch_name=a.channel)

    jobs = {
        "contest": run_contest,
        "contest_act": contest_act,
        "render": lambda status, cid: _render_contest_proc(led, a.channel, cid, status),
        "drawn": lambda status, text: _drawn_proc(a.channel, text, status),
        "hound": run_hound,
        "dig": lambda status, cid: hound.dig(led, runner(), cid, domains=domains, status=status),
        "idea": lambda status, text: hound.operator_idea(led, runner(), text, domains=domains, status=status),
        "upload": lambda status, rid, surfaces=None, hold=False, force=False: publish_render(
            a.channel, ch, led, rid, log=lambda m: status.update(now=str(m)[:300]), surfaces=surfaces, hold=hold,
            force=force),
        "thumb": lambda status, rid, text, at: _board_thumbnail(led, rid, text, at, status),
        "verify": lambda status: {"channel_id": ChannelAPI(a.channel, ch, led).verify()},
        "telemetry": lambda status: _board_telemetry(a.channel, ch, led, status),
        "metadata": lambda status, nid, title, desc: _board_metadata(a.channel, ch, led, nid, title, desc, status),
    }
    token = board.stable_token(DATA / ".board_token")  # same link after a restart; git-ignored
    b = board.Board(led, renders_dir=DATA / "renders", token=token, ch_name=a.channel, jobs=jobs, ch=ch)
    srv = board.make_server(int(a.port), b)
    print(f"studio board: http://127.0.0.1:{srv.server_address[1]}/?t={token}  (Ctrl+C stops it)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        b.shutdown()  # a render it started is a child process: it stops with the board
        srv.server_close()
    return 0


def cmd_write(a: argparse.Namespace) -> int:
    """Automated 3-Layer 70s Writers' Room tournament + 3-Seat Multi-Model Council + Evidence/Craft gate check."""
    from . import writer

    led = Ledger()
    topic, card_id = _hound_topic(led, a.topic)
    try:
        res = writer.run_writers_room(
            ch_name=a.channel,
            topic=topic,
            ending_arm=_ending_arm(a.channel),
            use_radar=bool(getattr(a, "use_radar", False)),
            ledger=led,
            out_path=Path(a.out) if a.out else None,
            provider=a.provider,
            auto_fallback=not bool(getattr(a, "no_provider_fallback", False)),
            allow_repeat_cast=bool(a.allow_repeat_cast),
        )
    except writer.WriterError as exc:
        return _out({"ok": False, "stage": "writer", "problems": [str(exc)]})
    _hound_used(led, card_id, res)
    return _out({**res, "hound_card": card_id} if card_id else res)


def cmd_council_auth(a: argparse.Namespace) -> int:
    """Inspect active council CLI account & model-pool quotas, or switch accounts (`--switch [--no-browser]`)."""
    from . import council

    if getattr(a, "switch", False):
        st = council.switch_account(no_browser=bool(getattr(a, "no_browser", False)))
    else:
        st = council.auth_status()
    plan = council.plan_council_models(st)
    ok = bool(st.get("ok")) and not plan.get("exhausted")
    return _out({
        **st,
        "ok": ok,
        "council_plan": plan,
        "switch_hint": "Run `python -m studio council-auth --switch` (or `--switch --no-browser`) to sign in with another account when quota is exhausted, or configure a fallback API key in `.env`.",
    })


def cmd_auto(a: argparse.Namespace) -> int:
    """100% hands-off daily pipeline: halt check -> council quota preflight -> sweep -> due check -> write -> render -> publish."""
    import io
    from contextlib import redirect_stdout
    from . import council, publish, writer

    ch_name = a.channel
    ch = channel(ch_name)
    ledger = Ledger()
    halt = ledger.get_halt(ch_name)
    if halt is not None:
        return _out({"ok": False, "stage": "halted", "channel": ch_name, "halt": dict(halt)})

    auth_st = council.auth_status() if a.provider == "council" else {"ok": True}
    council_plan = council.plan_council_models(auth_st) if a.provider == "council" else {"mode": a.provider, "exhausted": False}
    slot = publish.next_slot(ledger, ch_name, ch)

    if getattr(a, "dry_run", False):
        return _out({
            "ok": True,
            "dry_run": True,
            "channel": ch_name,
            "provider": a.provider,
            "council_account": auth_st.get("account"),
            "council_plan": council_plan,
            "slot": slot,
        })

    sweep_res = None
    if not getattr(a, "render_only", False) and ledger.get_pin(ch_name) is not None:
        try:
            sweep_res = publish.sweep_channel(ch_name, ch, ledger, dry_run=False, log=_log)
        except Exception as exc:
            return _out({"ok": False, "stage": "sweep", "problems": [f"{type(exc).__name__}: {str(exc)[:260]}"]})

    if not getattr(a, "render_only", False) and not getattr(a, "force", False) and not slot.get("due", True):
        return _out({"ok": True, "skipped": "not_due", "channel": ch_name, "slot": slot, "sweep": sweep_res})

    if getattr(a, "writer", "contest") == "contest":
        r_doc, step = _auto_contest(
            ledger, ch_name, a.topic,
            render=lambda led, chn, cid: _render_contest(led, chn, cid, allow_repeat_cast=bool(getattr(a, "allow_repeat_cast", False))))
        if r_doc is None:
            return _out({**step, "channel": ch_name, "sweep": sweep_res})
        return _publish_auto(a, ch_name, ch, ledger, sweep_res, step, r_doc)

    topic, card_id = _hound_topic(ledger, a.topic)
    try:
        wr_res = writer.run_writers_room(
            ch_name=ch_name,
            topic=topic,
            ending_arm=_ending_arm(ch_name),
            use_radar=bool(getattr(a, "use_radar", False)),
            ledger=ledger,
            provider=a.provider,
            allow_repeat_cast=bool(getattr(a, "allow_repeat_cast", False)),
        )
    except writer.WriterError as exc:
        return _out({"ok": False, "stage": "write", "problems": [str(exc)]})
    if not wr_res.get("ok"):
        return _out(wr_res)
    _hound_used(ledger, card_id, wr_res)

    render_buf = io.StringIO()
    with redirect_stdout(render_buf):
        r_rc = cmd_render(
            argparse.Namespace(
                channel=ch_name,
                script=wr_res["script"],
                allow_existing_topic=False,
                allow_repeat_cast=bool(getattr(a, "allow_repeat_cast", False)),
                no_idea_gate=False,
            )
        )
    r_doc = json.loads(render_buf.getvalue() or "{}")
    if r_rc != 0 or not r_doc.get("ok"):
        return _out({"ok": False, "stage": "render", "write": wr_res, "render": r_doc})
    return _publish_auto(a, ch_name, ch, ledger, sweep_res, wr_res, r_doc)


def _publish_auto(a: argparse.Namespace, ch_name: str, ch, ledger: Ledger, sweep_res, wr_res: dict, r_doc: dict) -> int:
    from . import publish

    pub_doc = None
    if not getattr(a, "render_only", False) and ledger.get_pin(ch_name) is not None:
        try:
            pub_doc = publish.publish_render(
                ch_name, ch, ledger, r_doc["render_id"], log=_log, force=bool(getattr(a, "force", False))
            )
        except publish.Refused as exc:
            return _out({"ok": False, "stage": "publish", "write": wr_res, "render": r_doc, "problems": [str(exc)]})

    return _out({
        "ok": True,
        "channel": ch_name,
        "sweep": sweep_res,
        "write": wr_res,
        "render": r_doc,
        "publish": pub_doc,
    })


def cmd_compile_plan(a: argparse.Namespace) -> int:
    from . import experiments

    ledger = Ledger()
    plan = experiments.plan_compilation(ledger, a.channel, min_sec=a.min_sec, max_sec=a.max_sec)
    return _out({"ok": True, **plan})


def cmd_scout(a: argparse.Namespace) -> int:
    from . import scout

    ledger = Ledger()
    handles = [h.strip() for h in a.handles.split(",") if h.strip()] if a.handles else None
    res = scout.run_scout(
        a.channel,
        channel(a.channel),
        ledger,
        handles=handles,
        max_channels=a.max_channels,
        limit=a.limit,
        format_only=a.format_only,
        offline=a.offline,
    )
    return _out({"ok": True, **res})


def cmd_diagnose(a: argparse.Namespace) -> int:
    from .telemetry import diagnose_channel

    channel(a.channel)
    res = diagnose_channel(a.channel, Ledger(), limit=a.limit)
    return _out({"ok": True, **res})


def cmd_voice_audit(a: argparse.Namespace) -> int:
    from . import voice

    if a.text:
        wc = word_count(Path(a.text).read_text(encoding="utf-8"))
    elif a.words is not None:
        wc = int(a.words)
    else:
        raise SystemExit("voice-audit requires either --text <file> or --words <int>")
    res = voice.audit_voice_wav(Path(a.wav), wc, wpm_min=a.wpm_min, wpm_max=a.wpm_max)
    return _out({"ok": res["passed"], **res})


def cmd_resume(a: argparse.Namespace) -> int:
    ledger = Ledger()
    halt = ledger.get_halt(a.channel)
    if halt is None:
        return _out({"ok": True, "note": "not halted"})
    ledger.resume(a.channel)
    return _out({"ok": True, "cleared": dict(halt)})


def cmd_topics(a: argparse.Namespace) -> int:
    ledger = Ledger()
    with ledger.connect() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT r.topic_key, json_extract(r.receipt_json,'$.render_id') AS render_id, u.status, u.video_id "
            "FROM renders r LEFT JOIN uploads u ON u.render_id=r.render_id WHERE r.channel=? "
            "ORDER BY r.created_at DESC", (a.channel,))]
    used = sorted({r["topic_key"] for r in rows if r["status"]})
    return _out({"ok": True, "channel": a.channel, "uploaded_topics": used, "renders": rows[:100]})


def cmd_series(a: argparse.Namespace) -> int:
    """Read-only: the monthly values of a table series exactly as the render will draw and say them (same cache, same
    formatter), plus its table row (the nouns a sentence must use)."""
    from . import bls
    from .values import fmt

    ch = channel("original")
    row = ch.series.get(a.id)
    if row is None:
        return _out({"ok": False, "problems": [f"SERIES_NOT_IN_TABLE:{a.id} | fix: use one of {sorted(ch.series)}"]})
    try:
        pts = bls.fetch(Ledger(), a.id)
    except (LookupError, RuntimeError) as exc:
        return _out({"ok": False, "problems": [f"NO_BLS_DATA:{a.id}:{str(exc)[:200]}"]})
    pts = [(d, fmt(v, row.kind)) for d, v in pts if (not a.since or d >= a.since)]
    return _out({"ok": True, "series": a.id, "row": row.model_dump(),
                 "source_url": f"https://data.bls.gov/timeseries/{a.id}", "points": pts})


def cmd_audio_pack(a: argparse.Namespace) -> int:
    """The studio's own synthesized beds and effects (studio.sfxsynth). Default: verify every pack file against its
    registered SHA-256. --build: synthesize the pack into studio_data/audio/ and register the new hashes."""
    from . import audio, sfxsynth

    out_dir = DATA / "audio"
    if a.build:
        entries = sfxsynth.build_pack(out_dir)
        sfxsynth.register(entries, audio.MUSIC_FILE)
    report, ok = [], True
    for track_id, meta in sfxsynth.PACK.items():
        try:
            tr = audio.get_track(track_id)
            report.append({"id": track_id, "kind": tr.kind, "mood": tr.mood, "ok": True, "sha256": tr.sha256,
                           "path": str(tr.path)})
        except audio.RightsError as exc:
            ok = False
            report.append({"id": track_id, "kind": meta["kind"], "ok": False, "problem": str(exc)})
    fix = None if ok else "run `studio audio-pack --build` to synthesize the pack and register its hashes"
    return _out({"ok": ok, "built": bool(a.build), "dir": str(out_dir), "tracks": report, "fix": fix})


def _fmt_chapter_ts(sec: float) -> str:
    tot = max(0, int(sec))
    m, s = divmod(tot, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def cmd_compile(a: argparse.Namespace) -> int:
    """Assemble selected QC_PASSED Shorts into a true 1920x1080 (16:9) long-form compilation + chapters.txt."""
    from . import experiments

    channel(a.channel)
    ledger = Ledger()
    sources: list[dict[str, Any]] = []
    if a.renders:
        for rid in [x.strip() for x in a.renders.split(",") if x.strip()]:
            rr = ledger.get_render(rid)
            if rr is None or rr["status"] != "QC_PASSED":
                return _out({"ok": False, "problems": [f"RENDER_NOT_READY:{rid}"]})
            sources.append({
                "video_id": rid,
                "topic_key": rr["topic_key"],
                "video_path": rr["video_path"],
                "duration_sec": float((json.loads(rr["qc_json"] or "{}")).get("duration") or media.duration(Path(rr["video_path"]))),
            })
    else:
        plan = experiments.plan_compilation(ledger, a.channel, min_sec=a.min_sec, max_sec=a.max_sec)
        if not plan["segments"]:
            return _out({"ok": False, "problems": ["NO_SETTLED_SEGMENTS"], "plan": plan})
        sources = plan["segments"]

    out_path = Path(a.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="studio_compile_") as tmp:
        work = Path(tmp)
        norm_segs: list[Path] = []
        chapters: list[str] = []
        offset = 0.0
        for idx, seg in enumerate(sources):
            src = Path(str(seg["video_path"]))
            if not src.is_file():
                return _out({"ok": False, "problems": [f"MISSING_VIDEO:{src}"]})
            dur = float(seg.get("duration_sec") or media.duration(src))
            chapters.append(f"{_fmt_chapter_ts(offset)} {seg.get('topic_key') or seg.get('video_id') or f'Part {idx + 1}'}")
            offset += dur
            part = work / f"part_{idx:02d}.mp4"
            # Blurred 16:9 backdrop behind centered 9:16 foreground (or native 16:9 scale), stereo 48kHz PCM -> AAC
            fc = (
                "[0:v]split=2[bg][fg];"
                "[bg]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=24:4,eq=brightness=-0.12[b];"
                "[fg]scale=-2:1080:force_original_aspect_ratio=decrease[f];"
                "[b][f]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30,format=yuv420p[v]"
            )
            media.run([
                "ffmpeg", "-y", "-v", "error", "-i", str(src), "-filter_complex", fc,
                "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", str(part),
            ], timeout=600)
            norm_segs.append(part)
        lst = work / "concat.txt"
        lst.write_text("".join(f"file '{p.name}'\n" for p in norm_segs), encoding="utf-8")
        media.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy",
                   "-movflags", "+faststart", str(out_path)], cwd=work, timeout=600)
    chap_path = out_path.with_name(f"{out_path.stem}_chapters.txt")
    chap_path.write_text("\n".join(chapters) + "\n", encoding="utf-8")
    return _out({"ok": True, "video": str(out_path), "chapters_file": str(chap_path),
                 "segments": len(sources), "total_sec": round(offset, 1)})


def cmd_gc(a: argparse.Namespace) -> int:
    """Prune old QC_FAILED or unrecorded orphan render folders older than --days (dry-run unless --apply)."""
    import shutil
    from datetime import timedelta

    renders_dir = DATA / "renders"
    if not renders_dir.is_dir():
        return _out({"ok": True, "apply": bool(a.apply), "candidates": [], "removed": []})
    cutoff = datetime.now(timezone.utc) - timedelta(days=int(a.days))
    ledger = Ledger()
    protected: set[str] = set()
    statuses: dict[str, str] = {}
    with ledger.connect() as con:
        for r in con.execute("SELECT render_id, status FROM renders"):
            statuses[r["render_id"]] = r["status"]
            if r["status"] == "QC_PASSED":
                protected.add(r["render_id"])
        for u in con.execute("SELECT render_id FROM uploads"):
            protected.add(u["render_id"])

    candidates: list[dict[str, Any]] = []
    removed: list[str] = []
    for child in sorted(renders_dir.iterdir()):
        if not child.is_dir():
            continue
        rid = child.name
        if rid in protected:
            continue
        mtime = datetime.fromtimestamp(child.stat().st_mtime, tz=timezone.utc)
        if mtime >= cutoff:
            continue
        candidates.append({"render_id": rid, "status": statuses.get(rid, "UNRECORDED"),
                           "mtime": mtime.isoformat()})
        if a.apply:
            shutil.rmtree(child)
            removed.append(rid)
    return _out({"ok": True, "apply": bool(a.apply), "days": int(a.days),
                 "candidates": candidates, "removed": removed})


def cmd_uploads(a: argparse.Namespace) -> int:
    ledger = Ledger()
    with ledger.connect() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT u.upload_id, u.channel, u.status, u.video_id, u.claimed_at, u.uploaded_at, u.published_at, "
            "r.topic_key FROM uploads u JOIN renders r ON r.render_id=u.render_id ORDER BY u.claimed_at DESC LIMIT 50")]
    return _out({"ok": True, "uploads": rows})


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="studio")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bind", help="pin a channel (legacy uploads anchor, or one-time Google sign-in)")
    b.add_argument("--channel", required=True)
    b.add_argument("--legacy-db", help="factory clip_jobs.sqlite3 whose uploads anchor the pin")
    b.add_argument("--timeout", type=int, default=900)
    b.add_argument("--no-browser", action="store_true",
                   help="do not open the default browser; the sign-in link is written to stderr (SIGN_IN_URL ...)")
    b.set_defaults(fn=cmd_bind)
    rc = sub.add_parser("rotate-client", help="move a pinned channel to a new OAuth client; same channel required")
    rc.add_argument("--channel", required=True)
    rc.add_argument("--staging-dir", required=True, help="DPAPI vault dir holding the new client_secrets.dpapi")
    rc.add_argument("--timeout", type=int, default=900)
    rc.add_argument("--no-browser", action="store_true",
                    help="do not open the default browser; the sign-in link is written to stderr (SIGN_IN_URL ...)")
    rc.set_defaults(fn=cmd_rotate_client)
    pu = sub.add_parser("publish", help="upload a QC-passed render as private")
    pu.add_argument("--channel", required=True)
    pu.add_argument("--render", required=True)
    pu.add_argument("--force", action="store_true", help="bypass daily_cap and min_gap_hours cadence checks")
    pu.add_argument("--hold", action="store_true",
                    help="keep it private: no scheduled publish time, and the sweep never makes it public")
    pu.set_defaults(fn=cmd_publish)
    ci = sub.add_parser("classroom-import", help="make a render of a finished 16:9 classroom film (QC + every number proven)")
    ci.add_argument("--channel", required=True)
    ci.add_argument("--video", required=True, help="the finished film (.mp4)")
    ci.add_argument("--source", required=True, help="the engine folder that rendered it (timeline.py, film.py)")
    ci.add_argument("--claims", required=True, help="JSON: facts (url + exact quote), claims, surfaces (title, description, tags)")
    ci.add_argument("--topic", required=True, help="topic key, e.g. zoom-out-classroom")
    ci.add_argument("--thumb-at", type=float, default=0.0, help="second of the film the thumbnail is taken from")
    ci.add_argument("--thumb-text", default="", help="words set large on the thumbnail (optional)")
    ci.set_defaults(fn=cmd_classroom_import)
    dr = sub.add_parser("drawn", help="an idea to a film drawn in code: write, prove every number, voice, draw, QC, import")
    dr.add_argument("--channel", default="mode_b")
    src = dr.add_mutually_exclusive_group(required=True)
    src.add_argument("--idea", help="the idea, in any words; the writer finds and quotes the facts")
    src.add_argument("--doc", help="a written film document (docs/drawn-films.md) to build as it is")
    dr.add_argument("--from-doc", help="with --idea: start from this film document and change only what the idea asks "
                    "(a shorter cut, another ending); its facts and quotes carry over")
    dr.add_argument("--seconds", type=float, help="the film's length: the narration is voiced and measured first, and "
                    "the writer cuts or extends the same document until it runs this long (±1.5 s)")
    dr.add_argument("--write-only", action="store_true", help="write and check the document, make no film")
    dr.add_argument("--model", default="claude-opus-5-5", help="the writer's model ('' = the CLI's default)")
    dr.add_argument("--workers", type=int, default=8, help="processes drawing frames")
    dr.set_defaults(fn=cmd_drawn)
    th = sub.add_parser("thumbnail", help="remake a render's thumbnail.jpg (no re-render); --upload sends it to its video")
    th.add_argument("--channel", default="mode_b")
    th.add_argument("--render", required=True)
    th.add_argument("--title", help="text for the thumbnail (default: the render's own title)")
    th.add_argument("--upload", action="store_true", help="set it on the video this render was uploaded as")
    th.set_defaults(fn=cmd_thumbnail)
    sw = sub.add_parser("sweep", help="check soaked private uploads; publish clean ones, halt on hazards")
    sw.add_argument("--channel")
    sw.add_argument("--dry-run", action="store_true")
    sw.set_defaults(fn=cmd_sweep)
    sy = sub.add_parser("sync", help="reconcile ledger uploads against live YouTube state (read-only unless --apply)")
    sy.add_argument("--channel")
    sy.add_argument("--apply", action="store_true", help="persist reconciled statuses and hazards to ledger")
    sy.set_defaults(fn=cmd_sync)
    tl = sub.add_parser("telemetry", help="pull read-only YouTube Data v3 + Analytics v2 telemetry into ledger")
    tl.add_argument("--channel")
    tl.add_argument("--retention", action="store_true", help="also pull retention curves and map drops to words/shots")
    tl.add_argument("--push-check", action="store_true",
                    help="no pull: does YouTube push the videos at or above --threshold stayed %% (Studio's if typed, "
                         "else the API proxy)? pushed = views >= 1.5x the channel's usual ceiling")
    tl.add_argument("--threshold", type=float, default=70.0, help="stayed %% that splits the push check (default 70)")
    tl.add_argument("--rewards", action="store_true",
                    help="no pull: each uploaded film's reward map read against its retention curve (slope 3 s "
                         "before and after every payoff; H1-H3). The curve comes from a pull with --retention")
    tl.add_argument("--studio-stayed", nargs=2, metavar=("VIDEO_ID", "PCT"),
                    help="no pull: store the 'Stayed to watch' %% YouTube Studio shows for a video")
    tl.set_defaults(fn=cmd_telemetry)
    rp = sub.add_parser("report", help="closed-loop Supremacy Score report, next arm and compilation readiness")
    rp.add_argument("--channel")
    rp.set_defaults(fn=cmd_report)
    na = sub.add_parser("next-arm", help="recommend next length arm (SHORT 28-36s vs STANDARD 40-46s)")
    na.add_argument("--channel", required=True)
    na.set_defaults(fn=cmd_next_arm)
    pl = sub.add_parser("plan", help="recommend next pillar, length arm, and anti-clone brief (2-step harness input)")
    pl.add_argument("--channel", default="mode_b")
    pl.set_defaults(fn=cmd_plan)
    cp = sub.add_parser("compile-plan", help="plan weekly 4-6m long-form compilation from top settled Shorts")
    cp.add_argument("--channel", required=True)
    cp.add_argument("--min-sec", type=float, default=240.0)
    cp.add_argument("--max-sec", type=float, default=360.0)
    cp.set_defaults(fn=cmd_compile_plan)
    sc = sub.add_parser("scout", help="read-only statistical outlier topic & format scout (metadata only)")
    sc.add_argument("--channel", default="mode_b")
    sc.add_argument("--limit", type=int, default=15)
    sc.add_argument("--max-channels", type=int, default=10)
    sc.add_argument("--handles", help="comma-separated @handles overriding studio/scout_channels.yaml")
    sc.add_argument("--format-only", action="store_true", help="only uncover high-format-fit uncovered leads")
    sc.add_argument("--offline", action="store_true", help="read latest cached scout run from ledger without API calls")
    sc.set_defaults(fn=cmd_scout)
    dg = sub.add_parser("diagnose", help="zero-quota viewer behavioral diagnosis from ledger snapshots & drops")
    dg.add_argument("--channel", default="mode_b")
    dg.add_argument("--limit", type=int, default=10)
    dg.set_defaults(fn=cmd_diagnose)
    va = sub.add_parser("voice-audit", help="objective WPM, silence, and 2-5kHz presence audit of a voiceover WAV")
    va.add_argument("--wav", required=True)
    va.add_argument("--text", help="transcript file to count spoken words")
    va.add_argument("--words", type=int, help="word count override when no transcript file is passed")
    va.add_argument("--wpm-min", type=float, default=155.0)
    va.add_argument("--wpm-max", type=float, default=190.0)
    va.set_defaults(fn=cmd_voice_audit)
    rs = sub.add_parser("resume", help="clear a channel halt (operator decision only)")
    rs.add_argument("--channel", required=True)
    rs.set_defaults(fn=cmd_resume)
    du = sub.add_parser("due", help="may this channel upload a new Short now? (min_gap_hours; read-only)")
    du.add_argument("--channel", required=True)
    du.set_defaults(fn=cmd_due)
    up = sub.add_parser("uploads", help="list recent uploads")
    up.set_defaults(fn=cmd_uploads)
    se = sub.add_parser("series", help="monthly values of a BLS series as the gate sees them (read-only)")
    se.add_argument("--id", required=True)
    se.add_argument("--since", help="first month to list, YYYY-MM")
    se.set_defaults(fn=cmd_series)
    tp = sub.add_parser("topics", help="topics already rendered/uploaded on a channel")
    tp.add_argument("--channel", required=True)
    tp.set_defaults(fn=cmd_topics)
    r = sub.add_parser("render", help="render one Short from a script.json (no upload)")
    r.add_argument("--channel", required=True)
    r.add_argument("--script", required=True)
    r.add_argument("--allow-existing-topic", action="store_true",
                   help="re-render a topic already uploaded or pending on this channel")
    r.add_argument("--allow-repeat-cast", action="store_true", help="skip recent-upload diversity/anti-clone checks")
    r.add_argument("--no-idea-gate", action="store_true", help="operator only: render a script without an idea block")
    r.add_argument("--test", action="store_true",
                    help="test render: rules that are only a guess about the feed (length, ending, pacing) become advice; truth and fit still refuse; the receipt lists what was bypassed")
    r.add_argument("--generated", action="store_true",
                   help="every shot is a picture generated through Muapi (labelled ARTIST'S IMPRESSION); the NASA archive is searched only when one cannot be made")
    r.set_defaults(fn=cmd_render)
    rk = sub.add_parser("recheck", help="run the evidence gate on an existing render and record the proof")
    rk.add_argument("--render", required=True)
    rk.set_defaults(fn=cmd_recheck)
    ck = sub.add_parser("check", help="all checks that need no voice, plus the expanded text (not a render)")
    ck.add_argument("--channel", required=True)
    ck.add_argument("--script", required=True)
    ck.add_argument("--voice", action="store_true",
                    help="also make the voice with the channel's engine and run the render's voice audit on it "
                         "(cached: the render reuses this take; ElevenLabs bills it once)")
    ck.add_argument("--allow-repeat-cast", action="store_true", help="skip recent-upload diversity/anti-clone checks")
    ck.add_argument("--no-idea-gate", action="store_true", help="operator only: check a script without an idea block")
    ck.add_argument("--test", action="store_true",
                    help="test render: rules that are only a guess about the feed (length, ending, pacing) become advice; truth and fit still refuse; the receipt lists what was bypassed")
    ck.set_defaults(fn=cmd_check)
    ide = sub.add_parser("ideas", help="free lenses, psychology levers with sources, and what to avoid (read-only)")
    ide.add_argument("--channel", required=True)
    ide.set_defaults(fn=cmd_ideas)
    rd = sub.add_parser("radar", help="scan primary observatory & preprint discovery feeds and resolve primary URLs")
    rd.add_argument("--channel", default="mode_b")
    rd.add_argument("--limit", type=int, default=12)
    rd.add_argument("--no-resolve", action="store_true", help="skip resolving Tier-2 scout links to primary URLs")
    rd.set_defaults(fn=cmd_radar)
    sk = sub.add_parser("sky-hound", help="ask the SDSS archive for strange real objects -> unconfirmed topic cards")
    sk.set_defaults(fn=cmd_sky_hound)
    bo = sub.add_parser("board", help="local page: the hound, topic cards, renders, hooks and pictures; choose and approve")
    bo.add_argument("--channel", default="mode_b")
    bo.add_argument("--port", type=int, default=8765)
    bo.add_argument("--max-articles", type=int, default=20, help="articles the hound reads per run")
    bo.set_defaults(fn=cmd_board)
    wr = sub.add_parser("write", help="automated 70s 3-Model Council tournament -> verified script.json")
    wr.add_argument("--channel", default="mode_b")
    wr.add_argument("--topic", help="optional topic query override (defaults to uncovered pillar/radar lead)")
    wr.add_argument("--use-radar", action="store_true", help="seed fresh discoveries from live Discovery Radar feeds")
    wr.add_argument("--out", help="optional output script.json path")
    wr.add_argument("--provider", choices=("council", "claude", "codex"), default="council")
    wr.add_argument("--no-provider-fallback", action="store_true", help="do not fall back to claude CLI if council quota is 0%")
    wr.add_argument("--allow-repeat-cast", action="store_true")
    wr.set_defaults(fn=cmd_write)
    aa = sub.add_parser("council-auth", help="check council CLI account & model-pool quotas, or --switch account on quota exhaustion")
    aa.add_argument("--switch", action="store_true", help="log out current council CLI account and sign in to a different account")
    aa.add_argument("--no-browser", action="store_true", help="print OAuth URL and paste auth code in terminal")
    aa.set_defaults(fn=cmd_council_auth)
    au = sub.add_parser("auto", help="full autonomous daily pipeline: sweep -> due -> council write -> render -> publish")
    au.add_argument("--channel", default="mode_b")
    au.add_argument("--provider", choices=("council", "claude", "codex"), default="council")
    au.add_argument("--topic", help="optional topic override")
    au.add_argument("--use-radar", action="store_true", help="seed fresh discoveries from live Discovery Radar feeds")
    au.add_argument("--render-only", action="store_true", help="stop after verified MP4 + hook_xray.html without uploading")
    au.add_argument("--dry-run", action="store_true", help="check halts, council quota routing, and publish slot only")
    au.add_argument("--force", action="store_true", help="bypass min_gap_hours / daily_cap cadence gate")
    au.add_argument("--allow-repeat-cast", action="store_true")
    au.add_argument("--writer", choices=("contest", "room"), default="contest",
                    help="contest: five-pair contest that waits for the operator on the board (default); room: the old 3-draft writer")
    au.set_defaults(fn=cmd_auto)
    co = sub.add_parser("contest", help="five-pair script contest that waits for the operator; or --list, or --act on one")
    co.add_argument("--channel", default="mode_b")
    co.add_argument("--card", help="hound card id (default: the chosen card, else the best in the reserve)")
    co.add_argument("--topic", help="a topic instead of a card")
    co.add_argument("--idea", help="what the operator wants in the script")
    co.add_argument("--list", action="store_true")
    co.add_argument("--act", choices=("accept", "edit", "send_back", "reject"))
    co.add_argument("--id", help="contest id for --act")
    co.add_argument("--letter")
    co.add_argument("--beat", type=int)
    co.add_argument("--text")
    co.add_argument("--note")
    co.set_defaults(fn=cmd_contest)
    so = sub.add_parser("source", help="fetch an allowlisted page and print its prose sentences (copy quotes here)")
    so.add_argument("--channel", required=True)
    so.add_argument("--url", required=True)
    so.add_argument("--grep", help="only blocks containing this text")
    so.set_defaults(fn=cmd_source)
    ap = sub.add_parser("audio-pack", help="verify (or --build) the studio's own synthesized music beds and effects")
    ap.add_argument("--build", action="store_true", help="synthesize the pack and register its SHA-256 hashes")
    ap.set_defaults(fn=cmd_audio_pack)
    co = sub.add_parser("compile", help="assemble settled Shorts into a 1920x1080 16:9 compilation + chapters.txt")
    co.add_argument("--channel", required=True)
    co.add_argument("--out", required=True)
    co.add_argument("--renders", help="comma-separated QC_PASSED render_ids overriding automatic plan")
    co.add_argument("--min-sec", type=float, default=240.0)
    co.add_argument("--max-sec", type=float, default=660.0)
    co.set_defaults(fn=cmd_compile)
    gc = sub.add_parser("gc", help="prune old QC_FAILED/orphan render folders (dry-run unless --apply)")
    gc.add_argument("--days", type=int, default=14)
    gc.add_argument("--apply", action="store_true")
    gc.set_defaults(fn=cmd_gc)
    s = sub.add_parser("status", help="channels, pins and halts")
    s.set_defaults(fn=cmd_status)
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return a.fn(a)
