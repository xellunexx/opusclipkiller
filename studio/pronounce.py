"""Domain pronunciation lexicon & word-timestamp remapper (adapted from ersinkoc/AI-Video-Factory, MIT).

Lets TTS engines (ElevenLabs / Kokoro / Qwen3) read astronomy & physics notation naturally
("Sgr A*" -> "Sagittarius A star", "TON 618" -> "Ton six eighteen") while keeping the exact
written symbols in forced-aligned captions with proportionally interpolated timestamps.
"""

from __future__ import annotations

import re
from typing import Any

SCIENCE_LEXICON: dict[str, str] = {
    "Sgr A*": "Sagittarius A star",
    "Sagittarius A*": "Sagittarius A star",
    "M87*": "M eighty-seven star",
    "TON 618": "Ton six eighteen",
    "JWST": "James Webb Space Telescope",
    "Betelgeuse": "Beetle-juice",
    "UY Scuti": "U Y Scuti",
    "km/s": "kilometers per second",
    "m/s": "meters per second",
    "km/h": "kilometers per hour",
    "GRB": "G R B",
    "AU": "astronomical units",
    "MeV": "mega electron volts",
    "GeV": "giga electron volts",
    "TeV": "tera electron volts",
    "eV": "electron volts",
}

_PUNCT_LEAD = re.compile(r'^["\'“‘(\[]*')
_PUNCT_TAIL = re.compile(r'[.,;:!?…"\'”’)\]]*$')


def _build_pattern(keys: list[str]) -> re.Pattern[str] | None:
    if not keys:
        return None
    ordered = sorted(keys, key=len, reverse=True)
    parts = [rf"(?<![A-Za-z0-9]){re.escape(k)}(?![A-Za-z0-9])" for k in ordered]
    return re.compile("|".join(parts), re.I)


def say_plan(text: str, extra: dict[str, str] | None = None) -> dict[str, Any]:
    """Build a written->spoken pronunciation plan preserving exact group alignment."""
    merged: dict[str, str] = dict(SCIENCE_LEXICON)
    if extra:
        merged.update(extra)
    lookup = {k.lower(): v for k, v in merged.items() if k.strip()}
    pat = _build_pattern(list(merged.keys()))
    if not text.strip() or pat is None:
        toks = [t for t in text.split() if t]
        return {"written": text, "spoken": text, "groups": [{"written": t, "spoken": t} for t in toks]}

    groups: list[dict[str, str]] = []
    spoken_chunks: list[str] = []
    pos = 0
    for m in pat.finditer(text):
        pre = text[pos:m.start()]
        for tok in pre.split():
            groups.append({"written": tok, "spoken": tok})
            spoken_chunks.append(tok)
        raw_match = m.group(0)
        rep = lookup.get(raw_match.lower(), raw_match)
        # Re-attach directly adjacent trailing punctuation if followed without whitespace
        after_end = m.end()
        tail = ""
        tail_m = re.match(r"^[.,;:!?…\"'”’)\]]+", text[after_end:])
        if tail_m and (after_end + tail_m.end() == len(text) or text[after_end + tail_m.end()].isspace()):
            tail = tail_m.group(0)
            after_end += len(tail)
        groups.append({"written": raw_match + tail, "spoken": rep + tail})
        spoken_chunks.append(rep + tail)
        pos = after_end
    for tok in text[pos:].split():
        groups.append({"written": tok, "spoken": tok})
        spoken_chunks.append(tok)
    return {"written": text, "spoken": " ".join(spoken_chunks), "groups": groups}


def restore_words(spoken_words: list[dict[str, Any]], plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Map aligned spoken-word timestamps back onto the original written tokens."""
    groups = plan.get("groups") or []
    written_tokens = [wt for g in groups for wt in str(g.get("written", "")).split() if wt]
    if not written_tokens or not spoken_words:
        return []

    expected_spoken = sum(len(str(g.get("spoken", "")).split()) for g in groups)
    if expected_spoken == len(spoken_words):
        out: list[dict[str, Any]] = []
        cursor = 0
        for g in groups:
            w_toks = str(g["written"]).split()
            s_toks = str(g["spoken"]).split()
            n_s = max(1, len(s_toks))
            slice_words = spoken_words[cursor:cursor + n_s]
            cursor += n_s
            t0 = float(slice_words[0]["start"])
            t1 = max(t0 + 0.02, float(slice_words[-1]["end"]))
            weights = [max(1, len(re.sub(r"[^A-Za-z0-9]", "", wt)) or 1) for wt in w_toks]
            tot_w = float(sum(weights))
            cur = t0
            for idx, (wt, weight) in enumerate(zip(w_toks, weights)):
                nxt = t1 if idx == len(w_toks) - 1 else round(cur + (t1 - t0) * (weight / tot_w), 3)
                out.append({"word": wt, "start": round(cur, 3), "end": round(max(cur + 0.02, nxt), 3)})
                cur = nxt
        return out

    # Token-aligned fallback via SequenceMatcher so split hyphens/decimals (e.g. "Beetle"+"-juice", "10"+",000")
    # preserve real aligned timestamps on surrounding words instead of smearing the whole beat linearly.
    from difflib import SequenceMatcher

    def _norm(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", s.lower())

    flat_spoken: list[tuple[int, str]] = []
    for gi, g in enumerate(groups):
        for st_tok in str(g.get("spoken", "")).split():
            flat_spoken.append((gi, st_tok))
    src_norms = [_norm(t) for _, t in flat_spoken]
    asr_norms = [_norm(str(w.get("word", ""))) for w in spoken_words]
    sm = SequenceMatcher(None, src_norms, asr_norms, autojunk=False)
    group_times: dict[int, list[tuple[float, float]]] = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                gi = flat_spoken[i1 + k][0]
                ws = float(spoken_words[j1 + k]["start"])
                we = max(ws + 0.02, float(spoken_words[j1 + k]["end"]))
                group_times.setdefault(gi, []).append((ws, we))
        elif tag == "replace" and j1 < j2 and i1 < i2:
            span_s = float(spoken_words[j1]["start"])
            span_e = max(span_s + 0.02, float(spoken_words[j2 - 1]["end"]))
            span_groups = [flat_spoken[idx][0] for idx in range(i1, i2)]
            uniq_g = list(dict.fromkeys(span_groups))
            step = (span_e - span_s) / max(1, len(uniq_g))
            for ui, gi in enumerate(uniq_g):
                gs = span_s + ui * step
                ge = span_s + (ui + 1) * step if ui < len(uniq_g) - 1 else span_e
                group_times.setdefault(gi, []).append((gs, ge))

    out = []
    tot_t0 = float(spoken_words[0]["start"])
    tot_t1 = max(tot_t0 + 0.02 * len(written_tokens), float(spoken_words[-1]["end"]))
    cursor_t = tot_t0
    for gi, g in enumerate(groups):
        w_toks = [wt for wt in str(g.get("written", "")).split() if wt]
        if not w_toks:
            continue
        spans_g = group_times.get(gi)
        if spans_g:
            t0 = max(cursor_t, spans_g[0][0])
            t1 = max(t0 + 0.02 * len(w_toks), spans_g[-1][1])
        else:
            # Interpolate between cursor_t and next known group start
            nxt_t = tot_t1
            for nxt_gi in range(gi + 1, len(groups)):
                if nxt_gi in group_times:
                    nxt_t = group_times[nxt_gi][0][0]
                    break
            rem_g = max(1, sum(1 for k in range(gi, len(groups)) if k not in group_times and k <= (nxt_gi if any(k2 in group_times for k2 in range(gi + 1, len(groups))) else len(groups))))
            t0 = cursor_t
            t1 = max(t0 + 0.02 * len(w_toks), cursor_t + max(0.0, nxt_t - cursor_t) / rem_g)
        weights = [max(1, len(_norm(wt)) or 1) for wt in w_toks]
        tot_w = float(sum(weights))
        cur = t0
        for idx, (wt, weight) in enumerate(zip(w_toks, weights)):
            nxt = t1 if idx == len(w_toks) - 1 else round(cur + (t1 - t0) * (weight / tot_w), 3)
            out.append({"word": wt, "start": round(cur, 3), "end": round(max(cur + 0.02, nxt), 3)})
            cur = nxt
        cursor_t = out[-1]["end"]
    return out
