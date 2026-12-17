"""Viral Craft & Retention Score: 0-100 for how well a Short is built to be watched to the end and again.

It does not judge whether the facts are true (the evidence gate does that) or whether the rights are clean (the
rights gate). It measures the craft the 2026-12-13 Sun render lacked: a hook that opens a question, a turn in the
middle, no dead air, a picture that changes, sound under the voice, a bright first frame, an ending that loops.

Two halves of 50 points:
  script half  (script_score)  from the expanded script alone; `studio check` prints it before any voice is made
  media half   (media_score)   from measurements of the finished render; `studio render` adds it

Every line of the score says what was measured and, when points were lost, what to change. A channel sets
craft_min_score to refuse a script or a render under a floor; without it the score is a report.
"""

from __future__ import annotations

import re
import statistics
from typing import Any

from . import script as script_mod

TARGET_SEC = (28.0, 60.0)      # aligns with 46-63s Space Top-50 winners + 28-44s ladders/Shorts
OK_SEC = (25.0, 63.0)
DEEP70S_TARGET_SEC = (65.0, 74.0)
DEEP70S_OK_SEC = (58.0, 78.0)
REHOOK_MAX_GAP_SEC = 7.0
DEAD_AIR_SEC = 0.25
MAX_STILL_SEC = 3.2
LOOP_MAX_WORDS = 8
FIRST_SENTENCE_MAX_WORDS = 9

# a sentence that starts with one of these turns the story (the "BUT" of but/therefore)
TURN_OPENERS = ("but", "except", "yet", "instead", "actually", "only", "until", "then", "wrong", "not quite",
                "turns out", "it turns out", "the catch", "here's the catch", "the problem")
# joints of a causal spine; "and then" / "also" are the list-of-facts joints the doctrine bans
CAUSE_JOINTS = ("but", "so", "because", "therefore", "until", "which means", "that means", "that's why",
                "that is why", "which is why", "except", "instead", "yet", "then")
LIST_JOINTS = ("and then", "also,", "in addition", "additionally", "another fact", "furthermore", "moreover")
# words that open a question in the viewer's head without asking one
OPEN_LOOP = ("until", "but", "why", "how", "never", "nobody", "no one", "secret", "hidden", "wrong", "impossible",
             "shouldn't", "should not", "can't", "cannot", "isn't", "is not", "doesn't", "does not", "except",
             "snaps", "breaks", "vanishes", "before", "almost", "what happens", "watch", "wait")
REHOOK_OPENERS = ("watch", "look", "wait", "now", "here's", "here is", "and that", "that's", "that is", "so",
                  "then", "because") + TURN_OPENERS
ROLES = ("hook", "setup", "twist", "mechanism", "escalation", "climax", "payoff", "loop")
REVEAL_BRIDGES = ("plot twist", "the result?", "the truth?", "here's why")
SINCERITY_MARKERS = ("real talk", "not gonna lie", "ngl", "let me be honest", "to be honest", "believe it or not")
_NO_NO_JUST_RE = re.compile(r"\bno\s+\w+[.!]\s+no\s+\w+[.!]\s+just\s+", re.I)
_SELF_RESOLVE_RE = re.compile(r"\b(because|so that|which means)\b", re.I)
_STOP_CONTENT = frozenset({"these", "those", "there", "their", "about", "which", "where", "while", "could", "would", "should"})

# Measured 4-7.5s swipe drop-zone killers (ledger video_retention_drops) + high-frequency AI narration tells
# + vague curiosity-gap / greeting fillers that backfire on Shorts (youtube-shorts-retention-research.md)
AI_CLICHES = (
    # operator 2026-12-16: "no one ever cares, because no one can do anything about it"; the stakes are what it teaches
    "why should you care",
    "why should we care",
    "why does this matter to you",
    "why does it matter to you",
    "the easy guess is",
    "it's a common myth",
    "its a common myth",
    "enduring myth",
    "did you know",
    "believe it or not",
    "here's why",
    "heres why",
    "in this video",
    "let's dive in",
    "lets dive in",
    "what if i told you",
    "buckle up",
    "think about it",
    "that should be impossible",
    "the truth is",
    "here's the crazy part",
    "wait until the end",
    "wait for the end",
    "you won't believe",
    "you wont believe",
    "this changes everything",
    "mind blown",
    "will blow your mind",
    "stay tuned",
    "let me explain",
    "before we begin",
    "hey guys",
    "welcome back",
    "in today's video",
    "in todays video",
)
SCALE_CONTRAST_CUES = (
    "times", "million", "billion", "trillion", "thousand", "bigger", "smaller", "wider",
    "heavier", "faster", "swallows", "vanishes", "fits", "shrinks", "side by side", "vs", "versus",
)
MAX_CLAUSE_WORDS = 10  # Cowan 4+-1 working-memory chunking cap between comma/dash/sentence pauses
SELF_REFERENCE_WORDS = (
    "you", "your", "you're", "you'd", "yourself", "human", "humans", "our",
    "earth", "body", "eye", "eyes", "hand", "hands",
)
HUMAN_ANCHOR_WORDS = (
    "hand", "palm", "thumb", "finger", "fingernail", "fingernails", "hair", "grain", "sand",
    "sugar", "cube", "coin", "pin", "marble", "football", "city", "mountain", "heartbeat",
    "blink", "breath", "footstep", "room", "table", "skin", "spoon", "teaspoon", "penny",
    "bus", "car", "jet", "stadium", "house", "classroom", "apple", "ocean", "sky", "phone",
    "lifetime", "eyelash", "campfire",
)
SENSORY_ACTION_VERBS = (
    "snap", "snaps", "snapped", "swallow", "swallows", "swallowed", "crush",
    "crushes", "crushed", "tear", "tears", "vanish", "vanishes", "shrink", "shrinks",
    "spin", "spins", "plunge", "plunges", "burn", "burns", "pull", "pulls",
    "stretch", "stretches", "freeze", "freezes", "twist", "twists", "blast",
    "blasts", "drop", "drops", "glow", "glows", "explode", "explodes", "zoom",
    "zooms", "fit", "fits", "squeeze", "squeezes", "boil", "boils", "bend", "bends",
)
_STOPWORDS = frozenset({
    "the", "and", "that", "this", "with", "from", "your", "you", "are", "was", "were", "have",
    "has", "had", "for", "not", "but", "into", "until", "what", "when", "where", "why", "how",
    "can", "will", "just", "than", "then", "they", "them", "their", "our", "its", "one", "two",
    "out", "all", "more", "most", "very", "much", "here", "there", "about", "does", "did",
})


def _scale_cues(text: str) -> list[str]:
    low = text.lower()
    return [c for c in SCALE_CONTRAST_CUES if re.search(rf"(?<![a-z0-9]){re.escape(c)}(?![a-z0-9])", low)]


def _content_tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{3,}", text.lower()) if t not in _STOPWORDS}


def _max_clause_words(beats: list[str]) -> int:
    """Longest uninterrupted clause between punctuation pauses (, ; : . ! ? … — –)."""
    longest = 0
    for b in beats:
        for clause in re.split(r"[,;:.!?…—–]+", b):
            wc = script_mod.word_count(clause)
            if wc > longest:
                longest = wc
    return longest


def _word_hits(text: str, vocab: tuple[str, ...]) -> list[str]:
    """Return sorted unique whole-word vocabulary matches (preserving apostrophes like you're)."""
    words = set(re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower()))
    return sorted(w for w in vocab if w in words)


def detect_cliches(beats: list[str]) -> list[dict[str, Any]]:
    """Return every matched AI cliché / retention-killer phrase with its 1-based beat index."""
    hits: list[dict[str, Any]] = []
    for idx, text in enumerate(beats, 1):
        low = re.sub(r"[\s]+", " ", text.lower()).strip()
        for phrase in AI_CLICHES:
            if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", low):
                hits.append({"beat": idx, "phrase": phrase})
    return hits


def detect_ai_tells(beats: list[str]) -> dict[str, Any]:
    """Density-aware AI cadence & anti-humanizer tells (from instagram-skills/scrub-rules.md, MIT)."""
    reveal_hits: list[dict[str, Any]] = []
    sincerity_hits: list[dict[str, Any]] = []
    no_no_just: list[int] = []
    staccato_beats: list[int] = []
    for idx, b in enumerate(beats, 1):
        low = re.sub(r"\s+", " ", b.lower()).strip()
        for phrase in REVEAL_BRIDGES:
            if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", low):
                reveal_hits.append({"beat": idx, "phrase": phrase})
        for phrase in SINCERITY_MARKERS:
            if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", low):
                sincerity_hits.append({"beat": idx, "phrase": phrase})
        if _NO_NO_JUST_RE.search(low):
            no_no_just.append(idx)
        sents = [s for s in re.split(r"(?<=[.!?…])\s+", b.strip()) if s.strip()]
        if idx > 1 and len(sents) >= 3 and all(script_mod.word_count(s) <= 4 for s in sents):
            staccato_beats.append(idx)
    return {
        "reveal_bridges": reveal_hits,
        "sincerity_markers": sincerity_hits,
        "no_no_just": no_no_just,
        "staccato_beats": staccato_beats,
    }


def given_new_chain(beats: list[str]) -> dict[str, Any]:
    """Measure Kolenda / Ehrlich & Johnson-Laird (1982) Given->New mental-simulation chaining across beats/sentences
    plus sentence-length rhythm contrast (Rolls 1981 / Yao & Scheepers 2015 anti-habituation)."""
    def _stems(text: str) -> set[str]:
        raw = _content_tokens(text)
        out = set(raw)
        for tok in raw:
            if len(tok) >= 5:
                out.add(tok[:5])
        return out

    linked = 0
    bridges: list[dict[str, Any]] = []
    total_pairs = max(0, len(beats) - 1)
    for i in range(total_pairs):
        prev_sents = _sentences(beats[i])
        next_sents = _sentences(beats[i + 1])
        tail = prev_sents[-1] if prev_sents else beats[i]
        head = next_sents[0] if next_sents else beats[i + 1]
        overlap = sorted(_stems(tail) & _stems(head))
        if overlap:
            linked += 1
            bridges.append({"from_beat": i + 1, "to_beat": i + 2, "shared": overlap[:3]})

    all_sents = [s for b in beats for s in _sentences(b)]
    wcs = [script_mod.word_count(s) for s in all_sents if script_mod.word_count(s) > 0]
    word_std = round(float(statistics.pstdev(wcs)), 2) if len(wcs) >= 2 else 0.0
    return {
        "linked_pairs": linked,
        "total_pairs": total_pairs,
        "ratio": round(linked / total_pairs, 3) if total_pairs else 1.0,
        "bridges": bridges,
        "sentence_word_std": word_std,
    }


def prose_checks(beats: list[str]) -> dict[str, Any]:
    """Detect consecutive identical sentence-opener words and windowed word echoes (creative-writing-skills)."""
    sents = [s.strip() for b in beats for s in re.split(r"(?<=[.!?…])\s+", b.strip()) if s.strip()]
    openers = [re.sub(r"^[^a-z]+", "", s.lower()).split()[0] if re.sub(r"^[^a-z]+", "", s.lower()).split() else "" for s in sents]
    max_run, cur_run, run_word = 0, 0, ""
    prev = ""
    for op in openers:
        if op and op == prev:
            cur_run += 1
        else:
            cur_run = 1 if op else 0
        if cur_run > max_run:
            max_run, run_word = cur_run, op
        prev = op
    tokens = [w for w in re.findall(r"[a-z]{5,}", " ".join(beats).lower()) if w not in _STOP_CONTENT]
    echoes: list[str] = []
    win = 35
    for i in range(len(tokens)):
        seg = tokens[i:i + win]
        for w in set(seg):
            if seg.count(w) >= 3 and w not in echoes:
                echoes.append(w)
    return {
        "max_opener_streak": max_run,
        "opener_streak_word": run_word if max_run >= 3 else "",
        "repeated_content_words": sorted(echoes),
    }


def hook_audit(script, *, pace: float = 1.0) -> dict[str, Any]:
    """Audit the 0-4s thumb-stop hook, 10-20% (4-7.5s) Second Decision, audiovisual agreement, and payoff."""
    beats = [b.text.strip() for b in script.beats]
    est = [script_mod.estimate_seconds(b) * pace for b in beats]
    total_sec = sum(est)
    b1 = beats[0] if beats else ""
    b2 = beats[1] if len(beats) > 1 else ""
    first = _sentences(b1)[0] if _sentences(b1) else b1
    b1_sec = round(est[0], 2) if est else 0.0
    b2_sec = round(est[1], 2) if len(est) > 1 else 0.0

    w0_pct = round(b1_sec / total_sec * 100.0, 1) if total_sec > 0 else 0.0
    w1_pct = round((b1_sec + b2_sec) / total_sec * 100.0, 1) if total_sec > 0 else 0.0
    second_decision_overlap = bool(beats and len(beats) > 1 and w1_pct >= 10.0 and w0_pct <= 25.0)

    cliches = detect_cliches(beats)
    b2_cliches = [c["phrase"] for c in cliches if c["beat"] == 2]
    b1_tokens = _content_tokens(b1)
    b2_tokens = _content_tokens(b2)
    b1_b2_union = b1_tokens | b2_tokens
    b1_b2_jaccard = (len(b1_tokens & b2_tokens) / len(b1_b2_union)) if b1_b2_union else 0.0

    b2_has_escalation = bool(
        re.search(r"\d", b2)
        or "?" in b2
        or bool(_scale_cues(b2))
        or _starts_with(b2, TURN_OPENERS)
    )
    b1_cues = set(_scale_cues(b1))
    b2_new_scale_cue = any(c not in b1_cues for c in _scale_cues(b2))
    beat2_repeats_hook = bool(
        b1 and b2 and b1_b2_jaccard >= 0.55
        and not (re.search(r"\d", b2) or "?" in b2 or _starts_with(b2, TURN_OPENERS) or b2_new_scale_cue)
    )
    b2_drop_risk = "high" if (b2_cliches or beat2_repeats_hook) else ("low" if b2_has_escalation else "medium")

    title_str = str(getattr(script, "title", "") or "")
    hook_str = str(getattr(script, "hook_text", "") or "")
    header_tokens = _content_tokens(f"{title_str} {hook_str}")
    shared = sorted(header_tokens & b1_tokens)
    hook_agree = True if not header_tokens or not b1_tokens else bool(shared)
    norm_hook = " ".join(re.findall(r"[a-z0-9']+", hook_str.lower()))
    norm_b1 = " ".join(re.findall(r"[a-z0-9']+", b1.lower()))
    hook_text_is_twin = bool(norm_hook and len(norm_hook.split()) >= 3 and norm_hook in norm_b1)

    payoff_beat = next(
        (b.text.strip() for b in reversed(script.beats) if getattr(b, "role", None) == "payoff"),
        beats[-2] if len(beats) >= 2 else (beats[-1] if beats else ""),
    )
    payoff_fulfilled = bool(
        script_mod.word_count(payoff_beat) >= 6
        and (
            re.search(r"\d", payoff_beat)
            or bool(_has(payoff_beat, CAUSE_JOINTS))
            or bool(_scale_cues(payoff_beat))
        )
    )

    behavioral_fixes: list[str] = []
    if not hook_agree:
        behavioral_fixes.append(
            "0-1s audiovisual agreement: align hook_text/title with Beat 1's opening noun so visual banner and voice agree"
        )
    if beat2_repeats_hook:
        behavioral_fixes.append(
            "10-20% Second Decision (Beat 2): Beat 2 paraphrases Beat 1 instead of escalating; add a concrete number, contrast, or turn"
        )
    if not payoff_fulfilled and beats:
        behavioral_fixes.append(
            "earned-loop payoff: strengthen the payoff beat with concrete evidence/impact before transitioning into the closing loop"
        )

    all_text = " ".join(beats)
    scale_cues = _scale_cues(all_text)
    is_deep70s = getattr(script, "duration_mode", "standard") == "deep_70s"
    clause_cap = 17 if is_deep70s else MAX_CLAUSE_WORDS

    max_clause = _max_clause_words(beats)
    clause_ok = max_clause <= clause_cap
    self_early = _word_hits(" ".join([b1, b2]), SELF_REFERENCE_WORDS)
    self_payoff = _word_hits(payoff_beat, SELF_REFERENCE_WORDS)
    self_hits = sorted(set(self_early) | set(self_payoff))
    anchor_hits = _word_hits(" ".join(beats), HUMAN_ANCHOR_WORDS)
    motor_hits = _word_hits(" ".join(beats[:3]), SENSORY_ACTION_VERBS)
    chain_info = given_new_chain(beats)
    teacher_score = (
        int(clause_ok)
        + int(bool(self_early) and (bool(self_payoff) or bool(_word_hits(beats[-1], SELF_REFERENCE_WORDS))))
        + int(bool(anchor_hits))
        + int(bool(motor_hits))
    )
    if not clause_ok and beats:
        behavioral_fixes.append(
            f"clause chunking: longest clause is {max_clause} words (>{clause_cap}); break with a comma or dash for breath & working-memory chunking"
        )
    if (not self_early or not self_payoff) and beats:
        behavioral_fixes.append(
            "self-recognition (mPFC): anchor BOTH Beats 1-2 and Payoff to 'you'/'your'/'our'/'Earth' so the viewer sees themselves inside the scale"
        )
    if not anchor_hits and beats:
        behavioral_fixes.append(
            "human-scale touchstone: ground cosmic scale in a familiar object (palm, grain of sand, sugar cube, heartbeat, city) for 6-week recall"
        )
    b1_self_resolves = bool(b1 and _SELF_RESOLVE_RE.search(b1))
    if b1_self_resolves:
        behavioral_fixes.append(
            "0-4s Beat-1 self-resolution: Beat 1 answers its own curiosity loop with 'because'/'so that'; save the mechanism for Beats 2+"
        )
    ai_tells = detect_ai_tells(beats)
    if ai_tells["no_no_just"] or ai_tells["reveal_bridges"] or ai_tells["staccato_beats"]:
        behavioral_fixes.append(
            "cadence hygiene: avoid 'No X. No Y. Just Z.', forced 'Plot twist/Here's the thing' bridges, or 3+ consecutive choppy <=4w fragments"
        )
    prose = prose_checks(beats)
    if prose["max_opener_streak"] >= 3:
        behavioral_fixes.append(
            f"opener variety: {prose['max_opener_streak']} consecutive sentences start with {prose['opener_streak_word']!r}"
        )

    return {
        "hook_first_sentence_words": script_mod.word_count(first),
        "beat1_sec": b1_sec,
        "beat1_self_resolves": b1_self_resolves,
        "beat2_sec": b2_sec,
        "beat2_window_sec": [b1_sec, round(b1_sec + b2_sec, 2)],
        "second_decision_window_pct": [w0_pct, w1_pct],
        "second_decision_overlap": second_decision_overlap,
        "beat2_drop_risk": b2_drop_risk,
        "beat2_escalation": b2_has_escalation and not b2_cliches and not beat2_repeats_hook,
        "beat2_repeats_hook": beat2_repeats_hook,
        "hook_agreement": {"agree": hook_agree, "shared_tokens": shared, "hook_text_is_twin": hook_text_is_twin},
        "payoff_fulfilled": payoff_fulfilled,
        "scale_contrast_cues": scale_cues[:8],
        "sensory_pedagogy": {
            "max_clause_words": max_clause,
            "clause_chunking_ok": clause_ok,
            "self_reference_hits": self_hits[:8],
            "human_anchor_hits": anchor_hits[:8],
            "motor_verb_hits": motor_hits[:8],
            "master_teacher_score": teacher_score,
            "of": 4,
        },
        "cliches": cliches,
        "ai_tells": ai_tells,
        "prose_checks": prose,
        "given_new_chain": chain_info,
        "behavioral_fixes": behavioral_fixes,
    }


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text.strip()) if s.strip()]


def _starts_with(sentence: str, openers: tuple[str, ...]) -> bool:
    low = re.sub(r"^[^a-z]+", "", sentence.lower())
    return any(low == o or low.startswith(o + " ") or low.startswith(o + ",") for o in openers)


def _has(text: str, phrases: tuple[str, ...]) -> list[str]:
    low = " " + re.sub(r"[^a-z' ]+", " ", text.lower()) + " "
    return [p for p in phrases if f" {p.strip(',')} " in low]


def twist_index(script) -> int | None:
    """0-based index of the twist beat: the beat marked role "twist", else the first middle beat (never the first or
    the last) that opens with a turn ("But ...", "Except ...")."""
    beats = script.beats
    for i, b in enumerate(beats):
        if getattr(b, "role", None) == "twist" and 0 < i:
            return i
    for i in range(1, len(beats) - 1):
        if _starts_with(beats[i].text, TURN_OPENERS):
            return i
    return None


def climax_index(script) -> int | None:
    """0-based index of Wave-2 climax beat (explicit role=='climax' after twist, never first or final beat)."""
    beats = getattr(script, "beats", None) or []
    tw = twist_index(script)
    for i, b in enumerate(beats):
        if getattr(b, "role", None) == "climax" and 0 < i < len(beats) - 1:
            if tw is None or i > tw:
                return i
    return None


def _line(name: str, got: float, of: int, measured: str, fix: str = "") -> dict[str, Any]:
    got = max(0.0, min(float(of), round(float(got), 1)))
    return {"check": name, "points": got, "of": of, "measured": measured, **({"fix": fix} if fix and got < of else {})}


def script_score(script, *, pace: float = 1.0) -> dict[str, Any]:
    """The script half (0-50). `script` is the EXPANDED script (what is spoken and shown); `pace` scales the length
    estimate to the channel's voice (script.pace)."""
    beats = [b.text.strip() for b in script.beats]
    est = [script_mod.estimate_seconds(b) * pace for b in beats]
    total = sum(est)  # the beat timeline (re-hooks, twist position) in the per-beat estimate's own units
    spoken = script_mod.total_estimated_seconds(script, pace)  # the length, with the pauses the voice keeps
    lines: list[dict[str, Any]] = []

    # 1. hook: the banner and the first line open a question
    hook_words = script_mod.word_count(script.hook_text)
    loops = _has(script.hook_text + " " + beats[0], OPEN_LOOP)
    question = "?" in script.hook_text or "?" in beats[0]
    pts = (4 if 3 <= hook_words <= 6 else 2 if hook_words <= 8 else 0) + (6 if (loops or question) else 0)
    lines.append(_line("hook opens a question", pts, 10,
                       f"banner {hook_words} words; open-loop words in banner + line 1: {loops[:4] or 'none'}"
                       f"{'; asks a question' if question else ''}",
                       "make the banner 3-6 words and put an open loop in it or in line 1 (a claim that cannot "
                       "be right, an 'until', a 'but', a question)"))

    # 2. beat 1 lands before the first swipe decision
    is_deep70s = getattr(script, "duration_mode", "standard") == "deep_70s"
    first = _sentences(beats[0])[0] if _sentences(beats[0]) else beats[0]
    fw = script_mod.word_count(first)
    if is_deep70s and (re.search(r"\d", beats[0]) or "?" in beats[0]):
        pts = (4 if fw <= 24 else 2 if fw <= 26 else 0) + (3 if est[0] <= 6.2 else 2 if est[0] <= 6.8 else 0)
    elif is_deep70s:
        pts = (4 if fw <= 14 else 2 if fw <= 16 else 0) + (3 if est[0] <= 4.2 else 2 if est[0] <= 4.8 else 0)
    else:
        pts = (4 if fw <= FIRST_SENTENCE_MAX_WORDS else 2 if fw <= 12 else 0) + (3 if est[0] <= 3.6 else 2 if est[0] <= 4.2 else 0)
    lines.append(_line("first line is short", pts, 7, f"first sentence {fw} words, beat 1 about {est[0]:.1f}s",
                       f"first sentence <= {24 if is_deep70s else FIRST_SENTENCE_MAX_WORDS} words and crisp hook onset"))

    # 3. a turn in the middle (Two-Wave twist + climax on deep_70s)
    tw = twist_index(script)
    cx = climax_index(script)
    if tw is None:
        lines.append(_line("twist in the middle", 0, 8, "no middle beat opens with a turn (But / Except / Yet ...)",
                           "start one middle beat with the turn, or mark it with \"role\": \"twist\""))
    elif is_deep70s:
        at1 = sum(est[:tw]) / total if total else 0.0
        at2 = (sum(est[:cx]) / total) if (cx is not None and total) else 0.0
        w1_ok = 0.14 <= at1 <= 0.44
        w2_ok = cx is not None and 0.52 <= at2 <= 0.88
        pts = 4 + (2 if w1_ok else 0) + (2 if w2_ok else 0)
        lines.append(_line("twist in the middle", pts, 8,
                           f"wave-1 twist beat {tw + 1} at {at1:.0%}; wave-2 climax beat {(cx + 1) if cx is not None else 'none'} at {at2:.0%}",
                           "place wave-1 twist in 15-42% and wave-2 climax in 55-85% of the Short"))
    else:
        at = sum(est[:tw]) / total if total else 0.0
        pts = 5 + (3 if 0.2 <= at <= 0.6 else 1)
        lines.append(_line("twist in the middle", pts, 8, f"beat {tw + 1} turns the story at {at:.0%} of the length",
                           "put the twist between 20% and 60% of the Short"))

    # 4. micro re-hooks: never more than 7 s (10.5 s on deep_70s comprehension arcs) without a turn, question, causal pivot, or number
    marks, t = [0.0], 0.0
    for b, e in zip(beats, est):
        sents = _sentences(b)
        weights = [max(1, len(s)) for s in sents]
        for s, w in zip(sents, weights):
            is_mark = (
                "?" in s
                or _starts_with(s, REHOOK_OPENERS)
                or bool(re.search(r"\d", s))
                or (is_deep70s and bool(_has(s, ("because", "until", "instead", "which means", "so that"))))
            )
            if t > 0 and is_mark:
                marks.append(t)
            t += e * w / sum(weights)
    marks.append(total)
    gap = max(b - a for a, b in zip(marks, marks[1:]))
    rehook_cap = 10.5 if is_deep70s else REHOOK_MAX_GAP_SEC
    pts = 7 if gap <= rehook_cap else 5 if gap <= rehook_cap + 2.5 else 3 if gap <= rehook_cap + 5.5 else 0
    lines.append(_line("re-hook every few seconds", pts, 7, f"longest stretch without a re-hook {gap:.1f}s "
                       f"({len(marks) - 2} re-hooks)",
                       f"no stretch over {rehook_cap:.1f} s without a question, a turn, a causal pivot or a number"))

    # 5. causal spine: beats joined by but / so / because, not by "and then"
    body = " ".join(beats)
    joints = sorted(set(_has(body, CAUSE_JOINTS)))
    lists = _has(body, LIST_JOINTS)
    pts = (5 if len(joints) >= 3 else 3 if len(joints) == 2 else 1 if joints else 0) - 2 * len(lists)
    lines.append(_line("but / therefore spine", pts, 5, f"causal joints {joints or 'none'}; list joints {lists or 'none'}",
                       "join the beats with but / so / because; drop 'and then' and 'also'"))

    # 6. the ending loops into the first line
    last_sents = _sentences(beats[-1])
    ending = last_sents[-1] if last_sents else beats[-1]
    ew = script_mod.word_count(ending)
    signoff = [p for p in script_mod.SIGNOFF_PHRASES if p in beats[-1].lower()]
    open_end = bool(re.search(r"(…|\.\.\.|—|-)$", ending.strip().lower())) or _starts_with(ending, (
        "because", "and that's why", "and that is why", "so", "and", "until", "then"))
    if ending.strip().rstrip(".!?…").lower() in ("that's why", "that is why", "which is why"):
        open_end = False
    thematic_payoff = (
        ew <= LOOP_MAX_WORDS
        and not signoff
        and bool(_content_tokens(ending) & _content_tokens(beats[0]))
    )
    # whole-sentence Shorts (operator 2026-12-16): the loop is an echo of line 1 in a closed sentence, never a fragment
    closes = script_mod.ends_closed(beats[-1])
    # loop-ending experiment (2026-12-17): a loop Short's open clause that leads into line 1 is its echo
    from .ending import seam as _seam

    loops_in = getattr(script, "ending_arm", None) == "loop" and _seam(beats) is not None
    pts = (4 if ew <= LOOP_MAX_WORDS else 2 if ew <= 10 else 0) + (0 if signoff else 2) + (
        3 if ((closes and thematic_payoff) or loops_in) else 0)
    lines.append(_line("ending loops", pts, 9, f"last sentence {ew} words"
                       f"{'; closes and echoes line 1' if closes and thematic_payoff else ''}"
                       f"{'; ends mid-sentence' if not closes else ''}"
                       f"{'; hands over to line 1' if open_end and closes else ''}"
                       f"{'; sign-off ' + str(signoff) if signoff else ''}",
                       f"end on a complete sentence of <= {LOOP_MAX_WORDS} words that repeats a key word of line 1, "
                       "with no sign-off"))

    # 7. length
    t_band = DEEP70S_TARGET_SEC if is_deep70s else TARGET_SEC
    ok_band = DEEP70S_OK_SEC if is_deep70s else OK_SEC
    pts = 4 if t_band[0] <= spoken <= t_band[1] else 2 if ok_band[0] <= spoken <= ok_band[1] else 0
    lines.append(_line("length", pts, 4, f"about {spoken:.1f}s", f"aim for {t_band[0]:.0f}-{t_band[1]:.0f} s"))

    raw_score = sum(x["points"] for x in lines)
    core_names = {"hook opens a question", "first line is short", "twist in the middle"}
    ratios = [(x["check"], (x["points"] / x["of"]) if x["of"] else 1.0) for x in lines if x["check"] in core_names]
    weakest_name, weakest_ratio = min(ratios, key=lambda kv: kv[1]) if ratios else ("", 1.0)
    cliches = detect_cliches(beats)
    cliche_penalty = min(30.0, 8.0 * len(cliches))
    audit = hook_audit(script, pace=pace)
    return {
        "score": round(max(0.0, raw_score - cliche_penalty), 1),
        "raw_score": round(raw_score, 1),
        "of": 50,
        "lines": lines,
        "weakest_pillar": weakest_name,
        "weakest_ratio": round(weakest_ratio, 3),
        "cliches": cliches,
        "cliche_penalty": round(cliche_penalty, 1),
        "hook_audit": audit,
        "twist_beat": None if tw is None else tw + 1,
        "climax_beat": None if cx is None else cx + 1,
        "seconds_estimate": round(spoken, 1),
    }


def media_score(m: dict[str, Any]) -> dict[str, Any]:
    """The media half (0-50) from measurements of a finished render. Keys of `m` (cli._craft_measurements):
    dead_air: [{"at", "sec"}] pauses of the voice over DEAD_AIR_SEC; tail_silence: seconds after the last word;
    shots: [(start, end)]; punches: [seconds]; frame0: {"luma", "contrast", "saturation"} of the opening picture;
    lufs, true_peak_db; bed: {"present", "duck_db", "in_pauses_db"}; cues: [{"id", "t"}]; twist_at: seconds or None;
    captions: {"kinetic", "badges", "numbers", "max_line_words"}; motion: {"moving_shots", "shots", "flashes"}."""
    lines: list[dict[str, Any]] = []

    gaps, tail = m.get("dead_air") or [], float(m.get("tail_silence") or 0.0)
    pts = 10 - 2.5 * len(gaps) - (3 if tail > 1.6 else 0)
    lines.append(_line("no dead air", pts, 10, f"{len(gaps)} pause(s) over {DEAD_AIR_SEC:.2f}s"
                       f"{' (longest ' + format(max(g['sec'] for g in gaps), '.2f') + 's)' if gaps else ''}, "
                       f"{tail:.2f}s of silence after the last word",
                       "turn on vo_chain (voice.tighten_dead_air) or rewrite the line that pauses"))

    shots = m.get("shots") or []
    events = sorted({round(s, 3) for s, _ in shots} | {round(t, 3) for t in m.get("punches") or []}
                    | ({round(shots[-1][1], 3)} if shots else set()))
    still = max((b - a for a, b in zip(events, events[1:])), default=0.0)
    mean = sum(e - s for s, e in shots) / len(shots) if shots else 0.0
    pts = (5 if 0 < still <= MAX_STILL_SEC else 0) + (3 if 1.3 <= mean <= 2.5 else 2 if 0 < mean <= 2.9 else 0)
    lines.append(_line("picture changes", pts, 8, f"{len(shots)} shots, mean {mean:.2f}s, longest stretch without "
                       f"a cut or punch-in {still:.2f}s",
                       f"no stretch over {MAX_STILL_SEC} s without a cut or a punch-in; mean shot 1.5-2.5 s"))

    f0 = m.get("frame0") or {}
    luma, contrast, sat = float(f0.get("luma") or 0), float(f0.get("contrast") or 0), float(f0.get("saturation") or 0)
    pts = (4 if luma >= 70 else 2 if luma >= 50 else 0) + (2 if contrast >= 45 else 1 if contrast >= 30 else 0) \
        + (2 if sat >= 0.25 else 1 if sat >= 0.12 else 0)
    lines.append(_line("first frame stops the thumb", pts, 8,
                       f"opening picture luma {luma:.0f}/255, contrast {contrast:.0f}, saturation {sat:.2f}",
                       "open on a brighter, more colourful shot (beat 1's footage query decides it)"))

    lufs, peak = m.get("lufs"), m.get("true_peak_db")
    pts = (3 if lufs is not None and -16.0 <= lufs <= -12.0 else 0) + (3 if peak is not None and peak <= -1.0 else 0)
    lines.append(_line("loudness", pts, 6, f"{lufs} LUFS, true peak {peak} dBTP", "-16..-12 LUFS and <= -1.0 dBTP"))

    bed, cues, twist_at = m.get("bed") or {}, m.get("cues") or [], m.get("twist_at")
    duck = bed.get("duck_db")
    on_hook = any(c["t"] <= 0.1 for c in cues)
    on_twist = twist_at is not None and any(abs(c["t"] - twist_at) <= 0.1 for c in cues)
    pts = (4 if bed.get("present") else 0) + (2 if duck is not None and 3.0 <= duck <= 10.0 else 0) \
        + (2 if len(cues) >= 3 else 1 if cues else 0) + (1 if on_hook else 0) + (1 if on_twist else 0)
    lines.append(_line("music bed and effects", pts, 10,
                       f"bed {'on' if bed.get('present') else 'off'}"
                       f"{'' if duck is None else f', ducks {duck} dB under the voice'}, {len(cues)} effect cue(s)"
                       f"{', hit on frame 0' if on_hook else ''}{', hit on the twist' if on_twist else ''}",
                       "set the channel's music_mood and sfx_enabled; mark the twist beat"))

    cap = m.get("captions") or {}
    numbers, badges = int(cap.get("numbers") or 0), int(cap.get("badges") or 0)
    uncluttered = bool(cap.get("uncluttered"))
    pts = (2 if cap.get("kinetic") else 0) + (1 if (badges >= 1 or numbers == 0 or uncluttered) else 0) \
        + (1 if 0 < int(cap.get("max_line_words") or 0) <= 3 else 0)
    lines.append(_line("captions move", pts, 4, f"kinetic {'on' if cap.get('kinetic') else 'off'}, "
                       f"{'clean uncluttered mode' if uncluttered else f'{badges} stat badge(s) for {numbers} quoted number(s)'}",
                       "turn on kinetic_captions"))

    mo = m.get("motion") or {}
    moving, n_shots, flashes = int(mo.get("moving_shots") or 0), int(mo.get("shots") or 0), int(mo.get("flashes") or 0)
    pts = (2 if n_shots and moving == n_shots else 1 if moving else 0) + (1 if m.get("punches") else 0) \
        + (1 if flashes else 0)
    lines.append(_line("camera moves", pts, 4, f"{moving}/{n_shots} shots move, {len(m.get('punches') or [])} "
                       f"punch-in(s), {flashes} flash(es)", "turn on visual_motion"))

    return {"score": round(sum(x["points"] for x in lines), 1), "of": 50, "lines": lines}


def verdict(total: float) -> str:
    return "viral-ready" if total >= 85 else "strong" if total >= 70 else "average" if total >= 50 else "bleak"


def combine(script_half: dict[str, Any], media_half: dict[str, Any] | None) -> dict[str, Any]:
    """The whole score. Without a media half (studio check) the script half is doubled so the floor reads the same."""
    if media_half is None:
        total = round(2 * script_half["score"], 1)
        halves = {"script": script_half}
    else:
        total = round(script_half["score"] + media_half["score"], 1)
        halves = {"script": script_half, "media": media_half}
    fixes = [f"{x['check']}: {x['fix']}" for h in halves.values() for x in h["lines"] if x.get("fix")]
    cliches = script_half.get("cliches") or []
    for c in reversed(cliches):
        fixes.insert(0, f"remove AI cliché in beat {c['beat']} ({c['phrase']!r}): replace with a concrete visual contrast or escalation (run humanizer skill)")
    audit = script_half.get("hook_audit") or {}
    for bfix in reversed(audit.get("behavioral_fixes") or []):
        if bfix not in fixes:
            fixes.insert(0, bfix)
    if audit.get("beat2_drop_risk") == "medium":
        fixes.append("beat 2 (4-7.5s window): escalate stakes with a concrete scale contrast, number, or turn instead of passive setup")
    v_str = verdict(total)
    if v_str == "viral-ready" and float(script_half.get("weakest_ratio", 1.0)) < 0.4:
        v_str = "strong"
    return {
        "score": total,
        "of": 100,
        "verdict": v_str,
        **halves,
        "cliches": cliches,
        "hook_audit": audit,
        "fixes": fixes,
    }


def floor_problems(craft: dict[str, Any], floor: int | None) -> list[str]:
    if floor is None:
        return []
    probs: list[str] = []
    if craft["score"] < floor:
        probs.append(f"CRAFT_SCORE_LOW:{craft['score']:.0f} of 100, the channel's floor is {floor} | fix: "
                     + "; ".join(craft["fixes"][:3]))
    if craft.get("script") and craft["script"]["score"] < 36.0:
        probs.append(f"CRAFT_SCRIPT_LOW:{craft['script']['score']:.1f}/50 < 36")
    if craft.get("media") and craft["media"]["score"] < 24.0:
        probs.append(f"CRAFT_MEDIA_LOW:{craft['media']['score']:.1f}/50 < 24")
    return probs


_QUOTE_SLOT_RE = re.compile(r"\{[A-Za-z0-9_]+:[^}|]+\|[^}]+\}")


def bible_problems(
    script_half: dict[str, Any],
    *,
    raw_beats: list[str] | None = None,
    duration_mode: str = "standard",
) -> list[str]:
    """Hard enforcement of non-negotiable Sensory Bible invariants when enforce_bible_rules=True."""
    out: list[str] = []
    audit = script_half.get("hook_audit") or {}
    if audit.get("beat1_self_resolves"):
        out.append("BIBLE_BEAT1_SELF_RESOLVES: Beat 1 answers its own open loop with because/so that/which means")
    tells = audit.get("ai_tells") or {}
    if tells.get("no_no_just") or tells.get("reveal_bridges") or tells.get("sincerity_markers") or tells.get("staccato_beats"):
        out.append(f"BIBLE_AI_TELLS:{tells}")
    prose = audit.get("prose_checks") or {}
    if int(prose.get("max_opener_streak") or 0) >= 3:
        out.append(
            f"BIBLE_OPENER_STREAK:{prose['max_opener_streak']} consecutive sentences start with {prose.get('opener_streak_word')!r}"
        )
    max_allowed = 17 if duration_mode == "deep_70s" else 12
    if raw_beats:
        authored = [_QUOTE_SLOT_RE.sub("value", b) for b in raw_beats]
        longest = _max_clause_words(authored)
    else:
        longest = int((audit.get("sensory_pedagogy") or {}).get("max_clause_words") or 0)
    if longest > max_allowed:
        out.append(f"BIBLE_CLAUSE_TOO_LONG:authored clause has {longest} words (>{max_allowed}); add a comma or dash")
    return out


def voice_gaps(
    wav,
    *,
    min_gap: float = DEAD_AIR_SEC,
    allow_windows: list[tuple[float, float]] | None = None,
) -> tuple[list[dict[str, float]], float]:
    """(pauses of the voice longer than `min_gap`, seconds of silence after its last word), measured on the voice
    file the Short was built on. `allow_windows`: intentional planned cognitive-pause windows [(t0, t1), ...]."""
    import soundfile as sf

    from . import voice

    data, rate = sf.read(str(wav), always_2d=True)
    mono = data.mean(axis=1)
    gaps, tail = [], 0.0
    for a, b in voice.silent_runs(mono, rate):
        t0, t1 = a / rate, b / rate
        if allow_windows and any(w0 <= t0 <= w1 and t1 <= w1 for w0, w1 in allow_windows):
            continue
        if b >= len(mono):
            tail = t1 - t0
        elif a > 0 and (t1 - t0) > min_gap:
            gaps.append({"at": round(t0, 2), "sec": round(t1 - t0, 2)})
    return gaps, round(tail, 2)


def frame_stats(jpeg, rows: tuple[int, int] | None = None) -> dict[str, float]:
    """Mean luma (0-255), contrast (std of luma) and mean saturation (0-1) of a frame, or of its `rows`."""
    import numpy as np
    from PIL import Image

    img = Image.open(str(jpeg)).convert("RGB")
    arr = np.asarray(img, dtype=np.float64)
    if rows is not None:
        arr = arr[rows[0]:rows[1]]
    luma = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
    mx, mn = arr.max(axis=2), arr.min(axis=2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-9), 0.0)
    return {"luma": round(float(luma.mean()), 1), "contrast": round(float(luma.std()), 1),
            "saturation": round(float(sat.mean()), 3)}
