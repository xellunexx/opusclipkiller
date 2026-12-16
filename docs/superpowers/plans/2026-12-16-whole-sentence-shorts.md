# Whole-sentence Shorts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** pictures change only between sentences, caption lines break at phrases, mode_b scripts are 70 s of whole
sentences, and the first word is not louder than the rest.

**Architecture:** shot planning moves from equal time slices to sentence ends found on the aligned words; QC takes
each shot's own hold limit from the plan. Caption grouping gains phrase breaks and a weak-word rule. Script checks and
the writer's instructions change together. The voice gets a lead-in and an opening level match after it is made.

**Tech Stack:** Python 3.12, unittest (`.venv/Scripts/python.exe -m unittest`), numpy + soundfile for audio, ffmpeg.

**Spec:** `docs/superpowers/specs/2026-12-16-whole-sentence-shorts-design.md` (approved 2026-12-16).

## Global Constraints

- No hardcoded script lines, render ids or phrases except the cliché list (a general list, as today).
- min shot 1.5 s; role max shots unchanged: standard 2.4 s, 70 s mode calm 3.0 s, fast 2.0 s.
- Sentence end = `assemble.SENTENCE_END` on the aligned word (`[.!?]` plus closing quotes/brackets).
- Phrase end for captions: the word ends with `,` `;` `:` or a dash (`—`, `–`, `-`).
- Lead-in 0.15 s before the first speech (was 0.02 s pre-roll).
- Every change lands in `CHANGELOG.md`; the full suite passes before done (baseline 511 OK).
- The voice cache keys on the voice code's sha256, so task 5 makes new voices by itself (intended).

## Review Focus

1. A beat that is one long sentence (planet beat 4: 7.3 s spoken) -> one shot with a camera move, QC passes; the
   next shot still must not look the same (VISUAL_HOLD on the run).
2. A beat whose aligned words are missing or empty -> falls back to equal slices, no crash.
3. A sentence that ends less than 1.5 s before the beat ends -> the tail joins the shot before, no sliver shot.
4. A weak word inside a number group ("1.4 times the Sun's mass" grouped by `g`) -> the group stays whole.
5. A narration whose first second is silent or whose body is shorter than 1.5 s -> level match changes nothing.

---

### Task 1: Cuts only at sentence ends (A)

**Files:** Modify `studio/assemble.py`, `studio/cli.py`, `studio/qc.py`. Test: `tests/test_studio_sentence_cuts.py`
(new); update intent in `tests/test_studio_shorts_v2.py`, `tests/test_studio_viral_picture.py`,
`tests/test_studio_mode_b_picture.py` where they pin equal slices.

**Interfaces:**
- Produces `assemble.MIN_SHOT_SEC = 1.5`
- Produces `assemble.role_max_shot(role: str | None, *, deep_70s: bool) -> float` (2.4 / calm 3.0 / fast 2.0, the
  values `sub_shots_for_role` uses today)
- Produces `assemble.sentence_shots(span: tuple[float, float], words: list[dict], max_shot: float,
  min_shot: float = MIN_SHOT_SEC) -> list[float]` (shot durations, frame-aligned like `sub_shots`; `words` = one beat's
  aligned words with times relative to the beat start, as `beat_words()` returns them)
- Changes `sub_shots_for_role(span, role, *, deep_70s=False, words=None)`: with words -> `sentence_shots`, without ->
  today's `sub_shots`
- Picks gain `"max_hold": max(role_max_shot(role), dur)`; `qc.mode_b_checks` reads it per shot

- [ ] **Step 1: failing tests** in `tests/test_studio_sentence_cuts.py`:
  - `test_cuts_fall_in_the_pause_after_a_sentence`: two sentences ending at 2.0 s and 4.1 s in a 4.3 s beat, next
    sentence starting 2.2 s -> durations sum to 4.3 and the single cut lies in (2.0, 2.2).
  - `test_long_sentence_is_one_shot`: one 7.3 s sentence, max 2.4 -> `[7.3]` (within a frame).
  - `test_short_sentences_are_grouped`: sentences of 0.9, 1.0, 2.0 s -> no shot under 1.5 s, none over 2.4 s when a
    grouping allows.
  - `test_tail_under_min_joins_previous`: last sentence 1.0 s -> not its own shot.
  - `test_no_words_falls_back_to_equal_slices`: `words=[]` -> equals `sub_shots(span, max_shot)`.
  - `test_qc_uses_each_shots_own_limit`: `mode_b_checks` on two fake segments 7.3 s (max_hold 7.3) and 2.0 s ->
    no `SHOT_TOO_LONG`; same 7.3 s with max_hold 2.4 -> `SHOT_TOO_LONG`. (Patch `media.duration` and the look
    features like the existing qc tests do.)
  - `test_hold_run_limit`: two same-look shots 7.3 s + 2.0 s -> `VISUAL_HOLD` (run 9.3 s > 7.3 s).
- [ ] **Step 2:** run `.venv/Scripts/python.exe -m unittest tests.test_studio_sentence_cuts -v` -> fails (no
  `sentence_shots`).
- [ ] **Step 3:** implement. Cut candidates: the midpoint of the pause between a sentence's last word end and the next
  word's start. Greedy from the current start: take the latest candidate within `max_shot` that is at least
  `min_shot` away; if none is within `max_shot`, take the first at least `min_shot` away (a long-sentence hold);
  drop a cut that leaves a tail under `min_shot`. QC: `SHOT_TOO_LONG` compares each segment with its pick's
  `max_hold` (default `max_shot`); a `VISUAL_HOLD` run is limited by the largest `max_hold` inside it.
  `cli.cmd_render` passes `words=bwords[i]` and records `max_hold`.
- [ ] **Step 4:** the new tests pass; then `.venv/Scripts/python.exe -m unittest tests.test_studio_shorts_v2
  tests.test_studio_viral_picture tests.test_studio_mode_b_picture tests.test_studio_render_kept -v`, updating only
  assertions that pinned equal slices (each change named in the CHANGELOG).

### Task 2: Captions break at phrases (B)

**Files:** Modify `studio/assemble.py` (`caption_lines`). Test: `tests/test_studio_caption_phrases.py` (new).

**Interfaces:** Produces `assemble.WEAK_LINE_END: frozenset[str]` = a, an, the, of, to, in, on, at, for, by, with,
from, and, or, but, as, is, that, its, their, your. `caption_lines` signature unchanged; the two rules apply to every
caller.

- [ ] **Step 1: failing tests:**
  - `test_planet_sentence_lines`: words of "You'd think a planet hunt needs light, a dot dimming a star." (0.15 s
    apart, max_words 3) -> `["You'd think", "a planet hunt", "needs light,", "a dot dimming", "a star."]`.
  - `test_comma_ends_a_line`: "light, a dot" never shares a line across the comma.
  - `test_number_group_stays_whole`: a `g` group containing "of" is never split.
  - `test_kinetic_single_line_char_limit_still_holds`: `single_line=True` never exceeds `CAPTION_KINETIC_MAX_CHARS`.
- [ ] **Step 2:** run them -> fail.
- [ ] **Step 3:** in the greedy loop: a line also closes after a phrase end; a weak word that would be the last slot
  of a full line starts the next line instead. A post-pass moves a weak line-final word to the next line when that
  line has room (words and characters).
- [ ] **Step 4:** new tests pass; `tests.test_studio_retention_gates tests.test_studio_shorts_v2` pass or their caption
  expectations are updated with intent.

### Task 3: Script checks and craft score (C, mechanical)

**Files:** Modify `studio/script.py` (`validate`), `studio/craft.py` (ending score, `AI_CLICHES`). Test:
`tests/test_studio_whole_sentences.py` (new); update `tests/test_studio_gates.py` /
`tests/test_studio_retention_gates.py` where they reward an open ending.

**Interfaces:** new problem codes `LOOP_FRAGMENT` and `DURATION_MODE` (with `| fix:` text).

- [ ] **Step 1: failing tests:**
  - `test_fragment_ending_refused`: mode_b script whose last beat is "So out there, beyond every telescope," ->
    a `LOOP_FRAGMENT` problem; ending "...gravity and matter at their limits." -> none.
  - `test_standard_mode_refused_when_channel_is_70s`: mode_b, channel `deep_70s.enabled=True`, script
    `duration_mode="standard"` -> `DURATION_MODE`; with `ch=None` or enabled False -> none.
  - `test_closed_echo_ending_scores_full`: last sentence closes and repeats a key word of beat 1 -> 9/9 "ending";
    an open "so ..." fragment no longer earns the 3 loop points.
  - `test_care_line_is_a_cliche`: `detect_cliches(["Why should you care?"])` finds it (also "why should we care",
    "why does this matter to you").
- [ ] **Step 2:** run -> fail.
- [ ] **Step 3:** implement: `LOOP_FRAGMENT` when the last beat's text (quotes stripped) does not end in `.`, `!` or
  `?` (mode_b, always, not only under `enforce_beat1_punch`); `DURATION_MODE` when `ch.deep_70s.enabled` and the
  script is not `deep_70s`. Craft ending: points for "closes" plus the existing thematic-payoff echo; `open_end` earns
  nothing.
- [ ] **Step 4:** new tests pass; gate tests updated with intent.

### Task 4: Writer instructions (C, text)

**Files:** Modify `studio/themes/mode_b.md` (Format section and role lines 44-61), `studio/writer.py`
(`_writer_prompt` loop/payoff lines, `_critic_prompt` scoring), `studio/themes/rules_v3.md` (length line points at the
channel band). Test: `tests/test_studio_writer_rules.py` (new).

- [ ] **Step 1: failing test** `test_prompts_carry_whole_sentence_rules`: `_writer_prompt(...)` contains "complete
  sentence", "answer", "14 words" and no longer contains "open momentum"; `_critic_prompt(...)` contains the
  question-answered item; `mode_b.md` no longer contains "unfinished on purpose" or "should care".
- [ ] **Step 2:** run -> fail.
- [ ] **Step 3:** rewrite: format = 70 s mode (8-14 beats, the channel's 58-78 s band); twist/mechanism use But/So
  only when the line truly contrasts/follows; payoff = what this teaches us; last line = a complete sentence that
  echoes a key word of beat 1; every sentence picks up from the one before; a question is answered by the next
  sentence; sentences <= 14 words.
- [ ] **Step 4:** test passes.

### Task 5: The opening (D)

**Files:** Modify `studio/voice.py`. Test: `tests/test_studio_voice_opening.py` (new); update
`tests/test_studio_shorts_v2.py` (speech-on-frame-1 assertion -> 0.15 s lead-in).

**Interfaces:**
- Produces `voice.LEAD_IN_SEC = 0.15`; `trim_leading_silence` leaves exactly that much silence before speech.
- Produces `voice.level_opening(wav: Path, *, window: float = 0.6, ramp: float = 0.3, fade: float = 0.04) -> float`
  (dB applied, <= 0; in place). Called by `make_voice` and `make_voice_beats` after the join, before measuring.

- [ ] **Step 1: failing tests:**
  - `test_loud_opening_is_matched`: synthetic tone, first 0.6 s of speech +6 dB over the body -> after
    `level_opening`, median 50 ms RMS of that window within 0.5 dB of the body's; returns about -6.
  - `test_quiet_opening_is_never_boosted`: first 0.6 s -3 dB -> unchanged, returns 0.0.
  - `test_short_or_silent_is_unchanged`: body shorter than 1.5 s, or all silence -> unchanged.
  - `test_lead_in`: after `trim_leading_silence`, the first sample over `SPEECH_THRESHOLD` is at 0.15 s ± 10 ms.
  - `test_no_clipping`: peak after `level_opening` <= peak before.
- [ ] **Step 2:** run -> fail.
- [ ] **Step 3:** implement: levels are medians of 50 ms RMS over voiced frames (peak over `SILENCE_THRESHOLD`);
  window starts at the first speech; gain ramps back to 1.0 over `ramp`; a `fade` fade-in on the first word.
- [ ] **Step 4:** tests pass; `tests.test_studio_voice_cache tests.test_studio_viral_audio
  tests.test_studio_alignment_tts tests.test_studio_shorts_v2` pass.

### Task 6: Close-out

- [ ] `CHANGELOG.md` entry: illness per point, each fix, tests, measured results.
- [ ] Full suite: `.venv/Scripts/python.exe -m unittest discover -s tests` -> OK.
- [ ] Measured run: the pulsar footage-first Short (70 s, whole sentences) rendered through the changed pipeline;
  report the cut times against sentence ends, caption lines, the opening level (first 0.6 s vs body) and QC.

Spec E (picture prompts) has no repo code: it applies to the spike prompts and joins the illustration design later.
