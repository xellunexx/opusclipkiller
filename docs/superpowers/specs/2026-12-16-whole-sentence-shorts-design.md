# Whole-sentence Shorts: cuts, captions, writing rules, opening (design, 2026-12-16)

Status: APPROVED by the operator 2026-12-16, including the 0.15 s lead-in (D).

## Why

Operator review of `mode_b-ill-planet-felt-not-seen-20261216T164138Z` (8 points). Measured causes, all in code or in
the writer's instructions, none random:

| # | Heard / seen | Cause (file) |
|---|---|---|
| 3 | picture changes mid-sentence | `assemble.sub_shots` slices a beat into equal pieces of time; never looks at words |
| 3 | caption lines "NEEDS LIGHT, A" / "DOT DIMMING A" / "STAR" | `assemble.caption_lines` fills 3 words, breaks only at a full stop; commas and weak line-final words ignored |
| 4, 5 | a question not answered by the next line; "But"/"So" that do not fit | `themes/mode_b.md:53,56` demands those openers by role; no check that a question is answered |
| 6 | "Why should you care?" | `mode_b.md:58` ("why a person on Earth should care"), `writer.py:581` |
| 7 | video ends on a fragment | `mode_b.md:59-61` ("unfinished on purpose"), `writer.py:576`; `craft.py:531` scores an open ending higher |
| 8 | 34 s, not 70 s | `mode_b.md:44` ("six beats, 28-38 s"); 70 s mode (`deep_70s`) is only set by the writers room |
| 1 | sharp, shouting start | first ~0.6 s of voice is +2.7 dB over the body on average (40 renders measured), and speech starts on frame 1 (`voice.py:52`, PRE_ROLL 0.02 s). Pitch is NOT higher (≈120 Hz like the body) |
| 2 | unseen planets look like black holes | my spike prompt ("black silhouette ... bending the starlight") is the black-hole recipe; illustrations are not in the studio pipeline yet (spike only), and no picture is checked against its line |

## Goals

- A viewer never hears a sentence split by a picture change or sees one split by a caption line.
- Every sentence is complete, including the last; each sentence picks up from the one before; a question is answered
  by the next line.
- mode_b Shorts are about 70 s.
- The first word is not louder or sharper than the rest.

Non-goals: new picture sources, the illustration integration (own design later), re-voicing or re-cutting old renders.

Anti-goals: a fix that names this script's lines; slower Shorts that lose the viewer (long still pictures).

## The changes

### A. Cuts only at sentence ends (`studio/assemble.py`, `studio/cli.py`, `studio/qc.py`)

- New `sentence_shots(span, beat_words, beat_text, max_shot, min_shot)` replaces `sub_shots` for footage shots:
  the candidate cut times are the ends of sentences (the same SENTENCE_END test `shot_lines` already uses, on the
  aligned words). Consecutive short sentences are grouped so a shot is at least `min_shot` (1.5 s) and, where the
  sentences allow, at most `max_shot` (2.4 s; 70 s mode keeps its calm/fast values). A cut falls in the pause after
  the sentence's last word, never inside it.
- A sentence longer than `max_shot` is one shot: one picture, held, with the camera move `look.plan_moves` already
  gives every shot (push-in / pull-out), so the picture is never still.
- QC: `SHOT_TOO_LONG` and `VISUAL_HOLD` take each shot's own limit from the plan: `max(max_shot, that sentence's
  spoken length + 0.3 s)` instead of one global 2.4 s. A shot that holds longer than its sentence still fails.
- Writer rule (C below) keeps sentences short (target <= 14 words, about 4.5 s), so long holds stay rare.

### B. Captions break at phrases (`studio/assemble.py: caption_lines`)

- A caption line also ends after a comma, semicolon, colon or dash (a phrase end), like it already does after a
  full stop.
- A line never ends on a small joining word (a, an, the, of, to, in, on, at, for, by, with, from, and, or, but,
  as, is, that, its, their, your): when a line is full and its last word is one of those, that word starts the next
  line instead. Number groups stay whole (unchanged).

### C. Writing rules (`studio/themes/mode_b.md`, `studio/writer.py` prompts, `studio/script.py`, `studio/craft.py`)

- Format: mode_b targets the channel's 70 s band (`channels.yaml` deep_70s 58-78 s, target 65-74 s).
  `studio check` refuses a mode_b script that is not in 70 s mode while the channel has it on (`DURATION_MODE`),
  with a fix line.
- Every sentence complete. `studio check` refuses a last beat that does not end with `.`, `!` or `?`
  (`LOOP_FRAGMENT`). `craft.py` stops scoring an open/unfinished ending higher; the loop is kept by echo instead:
  the last sentence closes the thought and repeats a key word of line 1 (the existing "thematic payoff" test).
- Chain: each sentence picks up from how the previous one ended. Role openers ("twist starts with But", "mechanism
  with So") become "use But/So only when the line really contrasts / follows"; the mechanical opener requirement is
  removed.
- Question answered: when a sentence ends with `?`, the next sentence must answer it. Writer and critic prompts get
  this rule; the writers-room critic scores it (an LLM judgement - not a mechanical gate, stated as such).
- Stakes line: payoff explains what this teaches us (gravity, matter, how we measure the universe), never "why
  should you care". "why should you care" / "why does this matter to you" join the cliché list `craft.detect_cliches`
  already checks.
- Sentence length target <= 14 words (feeds A).

### D. The opening (`studio/voice.py`, `studio/mixer.py`)

- Level-match the first sentence: after the voice is made, if the first 0.6 s is louder than the body's median
  short-term level, lower it to match (a gain ramp, no clipping); a 40 ms fade-in on the first word.
- Lead-in: speech starts after `LEAD_IN_SEC` instead of 0.02 s. Proposed 0.15 s (the picture and hook text are on
  screen from frame 1). OPERATOR CALL: the 0.05 s rule came from "shorts v2" (voice and hook land together).
- Pitch: not changed (measured equal). Lowering it with ffmpeg rubberband is possible later if a listening test
  still calls it sharp.

### E. Pictures (spike only, until the illustration design)

- Prompt rule for generated pictures: an unseen object is shown by its effect (a star wobbling, light bending around
  nothing) and never as a black disc with a bright ring. Applies to my spike prompts now; becomes part of the
  illustration design.

## What it touches (consequence sweep)

- Tests that pin current behaviour and must change with intent: `test_studio_shorts_v2.py` (equal shots, voice on
  frame 1), `test_studio_gates.py` / `test_studio_retention_gates.py` (loop scoring, openers),
  `test_studio_viral_picture.py` / `test_studio_mode_b_picture.py` (shot plan), `test_studio_render_kept.py`,
  `test_studio_alignment_tts.py`. New tests for each change.
- Old scripts: the 16 untracked mode_b scripts are 6-beat standard and end on fragments; they will be refused until
  rewritten (intended).
- Retention risk: the deliberately unfinished loop may be part of why Shorts are rewatched (the Solar flares Short
  starts near 160% retention). The echo ending keeps a loop; measure rewatch on the first Shorts after the change.

## Approaches considered

1. Cuts only at sentence ends, long sentences held with camera motion, QC limit per sentence. CHOSEN (operator: "never
   change render mid sentence").
2. Cuts at any pause (commas included): more cuts, but still mid-sentence. Rejected by the operator's rule.
3. Keep equal slices, force short sentences only: does not stop a cut inside a sentence. Rejected.

## Left to the builder

- Exact `min_shot`, the joining-word list, the level-match window; each pinned by a test and measured on one render.
