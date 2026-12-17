# Loop-ending experiment (mode_b 70 s Shorts): design

Status: approved by the operator, 2026-12-17 ("одобрявам"). Operator, 2026-12-17: "направи опита, но го обмисли много внимателно;
трябва да е МОЩНА кука; как започва и как свършва трябва да е перфектно логично изречение, провокиращо от край до
край." Approach chosen by the operator: "Да, редуване" (alternate between consecutive Shorts).

## Why

Three older Shorts of about the same length (37-43 s), measured through the YouTube Analytics API:

| Short | Ending | Average view as % of length |
|---|---|---|
| Zoom Out Until Earth Disappears | "...a single dot. Because..." -> "This is everything you have ever known." | 156% |
| The Sun Twists Its Own Magnetic Field | "...the winding starts over. Because right now..." -> "The Sun is tying its magnetic field in knots." | 149% |
| Solar Flares Hide a Giant Snap | "...that snap is what you are seeing." (whole sentence) | 99% |

Zoom Out's retention curve starts at 221%: viewers let it loop, they do not come back later (1.03 views per viewer).
The evidence is weak:
- only 3 Shorts;
- Zoom Out had 35% TV and tablet views against 20% for the pulsar, and TVs loop Shorts on their own;
- stayed-to-watch did not rise with the loop;
- we now make 70 s Shorts, not 40 s.

The operator's rule LOOP_FRAGMENT ("never end mid-sentence") came from an ending that hung in the air and led nowhere:
"So out there, beyond every telescope,". The writers were then told "end unfinished on purpose" with nothing tying the
end to the start. A loop ending is only good when the end and the start make one sentence.

## Goal

- Alternate the next Shorts between two endings, all else equal:
  - **LOOP:** the last line is cut off on purpose, and the last line plus line 1 read as one perfectly logical,
    provocative sentence;
  - **CLOSED:** today's ending, a complete short sentence that echoes a key word of line 1.
- After at least 3 published Shorts of each kind, each at least 72 h old, show the operator a side-by-side table.

## Non-goals

- No automatic switch of the channel to the winning ending. The operator decides from the table.
- No change to length, voice, footage, contest pairs or vote.
- No duplicate uploads of one script with two endings.

## Anti-goals (a failure even if it works technically)

- A loop ending that hangs like "beyond every telescope,": a fragment that does not join line 1.
- A line 1 that only makes sense after the loop. Most viewers never hear the end, so line 1 must hit on its own.
- A joined sentence that is false, such as cause and effect that is not real.
- A taste rule that blocks. "Provocative" is judged by the vote and the operator, never by the gate.

## What "perfect" means, as checks

For a LOOP script, with `seam` = the last clause of the last beat + " " + the first sentence of beat 1 (first letter in
lower case unless it is "I" or a proper noun):

| # | Check | Who | Blocks? |
|---|---|---|---|
| 1 | The last beat ends with "..." or "…", and its last clause is at most 8 words | code | yes (fit) |
| 2 | Beat 1 alone is a complete, strong sentence (a fresh viewer never heard the end) | seam judge | yes (fit) |
| 3 | `seam` is one grammatical sentence | seam judge | yes (fit) |
| 4 | `seam` is logical: the clause really leads into line 1 (cause, condition, contrast), not just two lines side by side | seam judge | yes (fit) |
| 5 | `seam` is true | the existing fact check reads `seam` as one more line | yes (truth) |
| 6 | Provocative from end to end (0-10, with one sentence why) | seam judge | no: shown to the vote and the operator |
| 7 | After the voice is cut, the audio ends at most 0.25 s before the video ends (no dead tail at the seam) | render QC, measured | yes (fit) |
| 8 | The last frame flows into the first (`qc.loop_seam_check`, already measured) | render QC | no: shown on the board |

The seam judge is one Claude call through the same runner as the fact check (`factcheck.checker_for`). It returns JSON
`{standalone, grammatical, logical, provocative, why, fix}`. A refusal names which check failed and gives the judge's
fix, like every other gate refusal. If the call fails, the script is not refused; the board shows "шевът не е проверен",
as with the fact check today.

For a CLOSED script nothing changes: LOOP_FRAGMENT still refuses a fragment.

## Writing prompts

- The shared writer prompt (`writer._writer_prompt`, used by both the contest and `studio write`) gets the arm.
  - CLOSED keeps today's final-beat line.
  - LOOP replaces it with:
    - the seam rule, with Zoom Out as the worked example;
    - checks 1-4 in plain words;
    - "write line 1 first so it hits alone; then write the last line as the clause that leads into it".
- The contest's attack and vote prompts get one line for LOOP: read the seam aloud as one sentence and attack it if it
  is not logical, not true or not provocative.
- The repair step gets the seam judge's refusal like any other gate line.

## Alternation

- The arm is chosen when a contest (or `studio write`) starts, stored on the contest and in the accepted script as
  `"ending_arm": "loop" | "closed"`.
- Rule:
  - count the arms of scripts accepted for mode_b since this experiment started (accepted, rendered or published);
  - take the arm with fewer;
  - on a tie, take the arm opposite to the last accepted one;
  - the first one is LOOP.
- A rejected contest does not count, so the next contest gets the same arm.
- The operator can override the arm when starting a contest on the board (a small select: "край: автоматично /
  превъртане / цяло изречение"). The override is recorded.

## Measurement

- `publish.py` already records an experiment row per upload. It adds `ending_arm` (a new nullable column, additive
  migration, like `length_arm`).
- `studio telemetry` already pulls average view %, stayed-to-watch, subscribers and traffic source per video. For each
  experiment video it adds:
  - average view % **on mobile phones only** (Analytics `deviceType==MOBILE`), so TVs looping by themselves do not
    decide the result; if the API refuses that metric with that dimension, the table says so and shows all devices;
  - Shorts-feed views per day for the first 3 days.
- `studio report` (existing command) prints the table per arm:
  - number of Shorts;
  - median and each value of: average view % (mobile), average view % (all), stayed-to-watch %, Shorts-feed views on
    days 1-3, subscribers per 1,000 views.
- Only Shorts at least 72 h old count. With 3 per arm the table can show only a large difference; it says that in one
  line and draws no conclusion for the operator.

## Board

- Contest start: the arm select (above).
- Contest scripts and renders show the arm. A LOOP script also shows:
  - its seam sentence;
  - the judge's provocative score and reason;
  - "шевът не е проверен" if the judge failed.

## Approaches considered

- **A. Alternate between consecutive Shorts (chosen by the operator).** All else equal, at least 3 + 3 Shorts. Slow,
  but it is the only one of the three that measures anything.
- **B. Both endings inside one contest; the operator picks.** Not an experiment: only one is published. Two near-equal
  uploads would risk YouTube's repeated-content rule.
- **C. Switch everything to LOOP now.** No comparison, on 3 Shorts of evidence with two confounds.

## Constraints

- Truth and fit block; taste never blocks (operator, 2026-12-16).
- Every change in CHANGELOG.md, test first, full suite before commit.
- No YouTube scraping; analytics only through the official API with the existing read-only scope.
- Corpus write-fence: nothing here writes the corpus tables.

## Left to the builder

- The exact wording of the LOOP prompt lines and the judge prompt, within the checks above.
- How `seam` splits "the last clause" (the text after the last . ! or ? in the last beat).
- Tests: seam building; check 1; judge JSON parsing and fail-open; LOOP_FRAGMENT only on CLOSED; arm alternation
  (fewer first, tie, rejected contests do not count, override recorded); audio tail measurement on a fixture; report
  table on fixture rows.

## Calls made after the builder check (Claude's calls; the operator can overturn any)

1. **A made-up "because".** The seam judge also answers `link_real`: is the link between the last clause and line 1
   supported by the pack's facts or by established physics? `false` refuses the script (`LOOP_SEAM_UNSUPPORTED`). This
   is a truth check, so it blocks. The fact check alone would let a link pass that no fact contradicts.
2. **Opening kinds.** A LOOP script uses only openings that a clause can lead into: `statement`, `scene` or `you`.
   `question` and `command` stay with CLOSED. The pairs, lenses and vote do not change; only the opening kind a pair
   is handed changes, and only in LOOP contests.
3. **A LOOP contest that ends with no valid scripts.** Nothing new: the operator rejects it, and on the next start picks
   "цяло изречение" in the arm select on the board. The arm stays LOOP by default, so the experiment is not skipped
   silently. The board says so on a LOOP contest that ended with no letters.
4. **Check 2 blocks only on "complete, and makes sense to someone who never heard the end".** "Strong" is advice, shown
   next to the provocative score.
5. **The operator's own edits.** Seam-judge findings are warnings there, like the fact check today. The code checks
   (check 1, LOOP_FRAGMENT) still block.
6. **Time window.** Each experiment video is measured over its first 7 days from publish, with per-video, per-day
   queries (views by traffic source and day, average view % by device). The report counts only videos at least 7 days
   old. Lifetime numbers would compare videos of different ages.
7. **Start and end.** `channels.yaml` gets `ending_experiment: {enabled: true, since: 2026-12-17}`.
   - Only scripts accepted on or after `since` count; nothing is backfilled.
   - Alternation keeps going after 3 + 3 until the operator sets `enabled: false`.
   - With it off, every script is CLOSED, as before.
   - The result is shown by `studio report` and in one line on the board ("опит с края: 3 превъртане / 2 цяло
     изречение готови").

## Open for the operator

None blocking.
