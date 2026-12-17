# Loop-ending experiment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The next mode_b Shorts alternate between a LOOP ending (the last clause + line 1 read as one true,
logical sentence) and today's CLOSED ending, and `studio report` compares the two over each video's first 7 days.

**Architecture:** One new module `studio/ending.py` holds the arm chooser, the seam builder, the slot filter and the
seam judge (one Claude call through `factcheck.checker_for`). The gate (`script.py`), the prompts
(`writer.py`, `contest.py`), render QC (`qc.py`), the board and telemetry each read the script's `ending_arm`.
With `ending_experiment` off, every path behaves exactly as today.

**Tech Stack:** Python 3, pydantic, unittest, YouTube Analytics API v2 (existing read-only scope), the board's
vanilla JS page.

**Spec:** `docs/superpowers/specs/2026-12-17-loop-ending-experiment-design.md`

## Global Constraints

- Truth and fit block; taste never blocks. "Provocative" and "strong" are advice only.
- Every LLM check fails open: on an error the script is not refused and the board shows "шевът не е проверен".
- `ending_experiment` missing or `enabled: false` → every script is CLOSED, prompts and gates unchanged (byte-equal
  prompt for CLOSED).
- Codes: `LOOP_TAIL`, `LOOP_SEAM_STANDALONE`, `LOOP_SEAM_GRAMMAR`, `LOOP_SEAM_LOGIC`, `LOOP_SEAM_UNSUPPORTED`,
  `LOOP_DEAD_TAIL`. Format like every gate line: `CODE:detail | fix: ...`.
- Board copy, exact: arm select "край: автоматично / превъртане / цяло изречение"; "шевът не е проверен";
  experiment line "опит с края: {n_loop} превъртане / {n_closed} цяло изречение готови".
- Each task adds its CHANGELOG.md entry and is committed with only its own files staged. Never stage
  `studio_data/scripts/mode_b/2026-12-16-pulsar-city-heavier-than-sun.json`,
  `studio_data/scripts/mode_b/2026-12-16-carrington-...json` or `studio_data/contests/`.
- Tests: `.venv/Scripts/python.exe -m unittest <module> -v`; full suite at the end:
  `.venv/Scripts/python.exe -m unittest discover -s tests` (last known: 652 OK + the copy-button test).

**Ruling (plan vs spec):** the spec adds an `ending_arm` column to `experiments`. The row already has `meta_json`;
the arm goes there (`meta_json.ending_arm`), so no migration. Cost if wrong: one JSON lookup per row in the report.

## Review Focus

1. Experiment off, or a channel with no `ending_experiment` key → the CLOSED prompt is byte-equal to today's and
   `LOOP_FRAGMENT` still refuses "…" (Task 1 and 2 tests).
2. A CLOSED script that ends in "…" is refused by `LOOP_FRAGMENT` even while the experiment is on (Task 2).
3. The judge returns non-JSON, a missing key, or times out → no refusal, `ran: False`, board shows "шевът не е
   проверен" (Task 3).
4. Beat 1 starts with `{q:f_hook|...}` markup → the seam uses the stripped, spoken text (Task 1).
5. Contests from before this change have no `ending_arm` in their payload → the board and the chooser treat them as
   "no arm" and do not crash (Task 1 and 6).

---

### Task 1: Config, the `ending_arm` field, the chooser, the seam and the slot filter

**Files:**
- Create: `studio/ending.py`, `tests/test_studio_ending.py`
- Modify: `studio/config.py` (new `EndingExperimentConfig`, `Channel.ending_experiment`), `studio/channels.yaml`
  (mode_b: `ending_experiment: {enabled: true, since: 2026-12-17}`), `studio/script.py` (`Script.ending_arm`)

**Interfaces:**
- Produces:
  - `config.EndingExperimentConfig(enabled: bool = False, since: date)`; `Channel.ending_experiment:
    EndingExperimentConfig | None = None`
  - `Script.ending_arm: Literal["loop", "closed"] | None = None` (next to `duration_mode`, `script.py:344`)
  - `ending.ARMS = ("loop", "closed")`
  - `ending.choose_arm(ch, scripts_dir: Path, *, override: str | None = None) -> str | None` → `None` when the
    experiment is off; `override` in `ARMS` wins
  - `ending.seam(beats: list[str]) -> str | None` → `None` unless the last beat ends in "..." or "…"
  - `ending.fit_slot(slot: dict, arm: str | None) -> dict` → for `"loop"`, `opening_kind` "question"/"command"
    becomes "statement"; anything else is returned unchanged (same object)

- [ ] **Step 1: Write the failing tests** in `tests/test_studio_ending.py`:
  - `test_choose_arm_is_none_when_the_experiment_is_off`: `ch.ending_experiment=None` → `None`; `enabled=False` → `None`.
  - `test_choose_arm_takes_the_arm_with_fewer_scripts_since_the_start`: tmp scripts dir with
    `2026-12-18-a.json {"ending_arm":"loop"}`, `2026-12-19-b.json {"ending_arm":"loop"}`,
    `2026-12-20-c.json {"ending_arm":"closed"}`, `2026-12-10-old.json {"ending_arm":"closed"}` (before `since`
    2026-12-17) → `"closed"`.
  - `test_choose_arm_on_a_tie_takes_the_opposite_of_the_latest`: one loop (12-18), one closed (12-19) → `"loop"`.
  - `test_choose_arm_starts_with_loop`: empty dir → `"loop"`; files with no `ending_arm` are ignored.
  - `test_override_wins`: `override="closed"` with an empty dir → `"closed"`; `override="bogus"` → ignored.
  - `test_seam_joins_the_last_clause_and_line_one`: beats `["This is everything you have ever known. Now zoom out.",
    "...", "And somewhere inside it, a single dot. Because…"]` → `"Because this is everything you have ever known."`
  - `test_seam_strips_quote_markup_and_keeps_I`: beat 1 `"{q:f1|I saw it} first."` style markup (use the real
    `writer._strip_q_markup`) → stripped text; a first word "I" stays capital.
  - `test_seam_is_none_for_a_closed_ending`: last beat ends with "." → `None`.
  - `test_fit_slot_turns_question_and_command_into_statement_for_loop` and leaves `you`/`scene`/`statement` and any
    slot under `"closed"` or `None` unchanged.
  - `test_channels_yaml_turns_the_experiment_on_for_mode_b`: `load_channels()["mode_b"].ending_experiment.enabled`.

- [ ] **Step 2: Run** `.venv/Scripts/python.exe -m unittest tests.test_studio_ending -v` → FAIL (no module).

- [ ] **Step 3: Implement.** `choose_arm` counts JSON files in `scripts_dir` whose name starts with a
  `YYYY-MM-DD` date ≥ `since` and whose `ending_arm` is in `ARMS`; fewer wins; tie → opposite of the latest by
  (date prefix, mtime); none → `"loop"`. Seam: last clause = text after the last `.`, `!` or `?` of the last beat
  with the trailing dots removed; line 1 = first sentence of beat 1 after `_strip_q_markup`; its first letter is
  lower-cased unless the word is "I" or appears capitalized mid-sentence elsewhere in the beats; join with a space.

- [ ] **Step 4: Run** the same command → PASS. Then `tests.test_studio_board tests.test_studio_contest` → still OK.

- [ ] **Step 5: CHANGELOG entry + commit** (`studio/ending.py studio/config.py studio/channels.yaml studio/script.py
  tests/test_studio_ending.py CHANGELOG.md`), message `feat(studio): ending arm chooser and loop seam`.

### Task 2: The gate: `LOOP_TAIL` for LOOP, `LOOP_FRAGMENT` for everything else

**Files:** Modify `studio/script.py` (around `fragment_problems` call, line 733); Test `tests/test_studio_ending.py`

**Interfaces:**
- Consumes: `Script.ending_arm`, `ending.seam`
- Produces: `script.loop_tail_problems(script: Script) -> list[str]`

- [ ] **Step 1: Failing tests:**
  - `test_loop_script_ending_in_ellipsis_passes_the_tail_check`: last beat "…a single dot. Because…",
    `ending_arm="loop"` → `loop_tail_problems == []`.
  - `test_loop_script_with_a_closed_ending_is_refused`: `ending_arm="loop"`, last beat ends "." →
    `["LOOP_TAIL:..."]` starting with `"LOOP_TAIL:"`.
  - `test_loop_tail_longer_than_8_words_is_refused`: clause "Because nobody in the whole wide world ever really
    knew…" (9 words) → one `LOOP_TAIL` line naming 9 words.
  - `test_closed_or_no_arm_still_refuses_a_fragment`: through the gate entry that calls `fragment_problems`
    (`new_short=True`), `ending_arm` `"closed"` and `None` → `LOOP_FRAGMENT` present; `"loop"` → absent and
    `LOOP_TAIL` checked instead.

- [ ] **Step 2: Run** `-m unittest tests.test_studio_ending -v` → the 4 new tests FAIL.
- [ ] **Step 3: Implement** `loop_tail_problems` (8 = the spec's limit, a module constant `LOOP_TAIL_MAX_WORDS = 8`);
  at line 733 branch on `getattr(script, "ending_arm", None) == "loop"`. Leave `loop_seam_problems` (taste) as is.
- [ ] **Step 4: Run** `tests.test_studio_ending tests.test_studio_whole_sentences tests.test_studio_writer_rules` → OK.
- [ ] **Step 5: CHANGELOG + commit** `feat(studio): a LOOP script ends on a short open clause`.

### Task 3: The seam judge (checks 2-6) and the fact check on the seam

**Files:** Modify `studio/ending.py`; Test `tests/test_studio_ending.py`

**Interfaces:**
- Consumes: `factcheck.check`, `factcheck.checker_for` (runner with `complete_json(prompt, system=, timeout_sec=)`)
- Produces:
  - `ending.judge_seam(runner, beats: list[str], facts: list[tuple[str, str]], *, head: str = "") -> dict` →
    `{"ran": bool, "seam": str | None, "problems": [str], "provocative": int | None, "strong": bool | None,
    "why": str, "fix": str, "error": str}`
  - `ending.doc_with_seam(doc: dict) -> dict`: a copy of `doc` with one extra beat whose text is the seam (so
    `factcheck.check` reads it as one more line); `doc` unchanged when there is no seam.

- [ ] **Step 1: Failing tests** (fake runner returning fixed JSON, as in `tests/test_studio_factcheck.py`):
  - `test_judge_passes_a_good_seam`: `{standalone:true, grammatical:true, logical:true, link_real:true,
    provocative:8, strong:true, why:"...", fix:""}` → `problems == []`, `provocative == 8`, `ran True`.
  - `test_each_failed_check_names_its_code`: each of `standalone/grammatical/logical/link_real` false →
    `LOOP_SEAM_STANDALONE` / `_GRAMMAR` / `_LOGIC` / `_UNSUPPORTED`, each line carrying the judge's `fix`.
  - `test_weak_line_one_or_low_provocation_never_blocks`: `strong:false, provocative:1` → `problems == []`.
  - `test_the_judge_fails_open`: runner raises / returns `{"x":1}` → `ran False`, `problems == []`, `error` set.
  - `test_no_seam_no_call`: CLOSED beats → `ran False`, runner never called.
  - `test_doc_with_seam_adds_one_beat`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** The prompt gives the facts, line 1 alone, the last clause, and the seam; asks for the
  JSON above; `link_real` = "the link between the clause and line 1 is supported by the facts or by established
  physics, not invented". Use `checker_for(runner)`; `None` checker → fail open with error "no model".
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: CHANGELOG + commit** `feat(studio): Claude judges the loop seam`.

### Task 4: Prompts and wiring (contest and writers room)

**Files:** Modify `studio/writer.py` (`_writer_prompt` line 571, the final-beat line 608, `run_writers_room`
slot choice line 983 and its fact-check calls 1123/1158), `studio/contest.py` (`start` line 318, `run_contest`
slots line 357, `_check` line 171, ATTACK prompt line 213, vote prompt line 264, accept line 474, operator
edit/send-back paths ~487); Test `tests/test_studio_ending.py`, `tests/test_studio_contest.py`

**Interfaces:**
- Consumes: Tasks 1-3.
- Produces: `_writer_prompt(..., ending_arm: str | None = None)`; `contest.start(ledger, *, card_id, topic,
  ending_arm: str | None = None)` stores `payload.ending_arm` (and `payload.ending_override: bool`);
  `contest.load(...)["ending_arm"]`; check results gain `"seam": {...judge_seam result}`.

- [ ] **Step 1: Failing tests:**
  - `test_closed_prompt_is_unchanged`: `_writer_prompt(..., ending_arm=None)` == `ending_arm="closed"` == the
    prompt before this task (capture it in the test from a fixed pack/slot).
  - `test_loop_prompt_swaps_the_final_beat_rule`: contains "Because…" and the Zoom Out example, does not contain
    "MUST be ONE complete sentence of <= 8 words".
  - `test_contest_start_records_the_arm`: experiment on, empty scripts dir → payload `ending_arm == "loop"`;
    `ending_arm="closed"` passed → stored with `ending_override True`.
  - `test_loop_contest_slots_never_open_with_a_question`.
  - `test_pair_check_blocks_on_seam_problems_and_operator_edit_only_warns`: fake judge with `logical:false` →
    pair `_check(..., claims_block=True)` has `LOOP_SEAM_LOGIC` in `blocking`; `claims_block=False` → in `warnings`.
  - `test_accepted_script_carries_the_arm`: accept → script JSON has `"ending_arm": "loop"`.
- [ ] **Step 2: Run** `tests.test_studio_ending tests.test_studio_contest` → new tests FAIL.
- [ ] **Step 3: Implement.** The arm is chosen once in `contest.start` (and once per `run_writers_room`) with
  `choose_arm(ch, <channel scripts dir>)`, set on every draft doc (`doc["ending_arm"]`) before `check_candidate`, so
  Task 2's gate applies. For LOOP: `fit_slot` on each slot; ATTACK and vote prompts get one line ("read the last
  line and line 1 aloud as one sentence; attack it if it is not logical, not true or not provocative"); `_check`
  calls `judge_seam` and runs `_fact_check` on `doc_with_seam(doc)`; seam problems join `blocking` or `warnings`
  exactly like `CLAIM_FALSE`. The repair step needs nothing new: it already receives the blocking lines.
- [ ] **Step 4: Run** `tests.test_studio_ending tests.test_studio_contest tests.test_studio_writer
  tests.test_studio_board` → OK.
- [ ] **Step 5: CHANGELOG + commit** `feat(studio): contests and the writers room write the ending arm they are given`.

### Task 5: Render QC: no dead tail at the seam (check 7)

**Files:** Modify `studio/qc.py` (`mode_b_checks`, line 217), `studio/cli.py` (call site line 904, pass the arm);
Test `tests/test_studio_ending.py`

**Interfaces:**
- Produces: `qc.dead_tail_problems(voice_end_sec: float, video_sec: float, *, arm: str | None) -> list[str]`;
  `mode_b_checks(..., ending_arm: str | None = None)`.

- [ ] **Step 1: Failing tests:** gap 0.40 s with `arm="loop"` → one line starting `LOOP_DEAD_TAIL:` naming 0.40;
  gap 0.20 → `[]`; gap 0.40 with `arm` `"closed"` or `None` → `[]`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** (limit `LOOP_DEAD_TAIL_MAX_SEC = 0.25`). `voice_end_sec` = duration of the narration
  track the render mixes (the voice file in `work`), `video_sec = media.duration(final)`. The problem is blocking
  QC like `TRUE_PEAK`. Check 8 (`loop_seam_check`) stays advice, as today.
- [ ] **Step 4: Run** `tests.test_studio_ending tests.test_studio_whole_sentences` → OK.
- [ ] **Step 5: CHANGELOG + commit** `feat(studio): a loop Short may not end in silence`.

### Task 6: Board

**Files:** Modify `studio/board.py` (`start_contest` line 90, route line 349, state), `studio/board/index.html`
(contest start ~line 150, contest view, header); Test `tests/test_studio_board.py`

**Interfaces:**
- Consumes: `contest.start(..., ending_arm=)`, `contest.load(...)["ending_arm"]`, check result `"seam"`.
- Produces: `Board.start_contest(card_id: str, idea: str, ending: str = "") -> dict`; state key
  `"ending_experiment": {"on": bool, "loop": int, "closed": int}` (counts from `choose_arm`'s file count, exposed
  as `ending.counts(ch, scripts_dir) -> dict[str, int]` in `studio/ending.py`).

- [ ] **Step 1: Failing tests:** `test_contest_start_passes_the_chosen_ending` (`ending="loop"` reaches
  `contest.start` as `ending_arm="loop"`; `""` → `None`; `"bogus"` → 400 with a reason);
  `test_state_carries_the_experiment_counts`; `test_page_has_the_arm_select_and_the_seam_copy` (the exact strings
  from Global Constraints appear in `index.html`).
- [ ] **Step 2: Run** `tests.test_studio_board` → FAIL.
- [ ] **Step 3: Implement.** Select next to "Пусни конкурс"; a LOOP contest shows its arm, each script's seam
  sentence, provocative score + why, "шевът не е проверен" when `seam.ran` is false; a LOOP contest that ended
  with no letters says "Отхвърли го и при следващия старт избери „цяло изречение“". Header line from state.
- [ ] **Step 4: Run** `tests.test_studio_board` → OK; restart the board (operator-approved process, same port and
  token) and check in the browser pane: the select exists, the header line reads the real counts.
- [ ] **Step 5: CHANGELOG + commit** `feat(studio): the board shows and sets the ending arm`.

### Task 7: Measurement and report

**Files:** Modify `studio/publish.py` (line 481, `meta_json.ending_arm` from the script), `studio/telemetry.py`
(new per-video first-week pull inside `pull_channel_telemetry`), `studio/ledger.py` (merge into `meta_json`),
`studio/experiments.py` (`channel_report`); Test `tests/test_studio_ending.py`

**Interfaces:**
- Produces:
  - `Ledger.merge_experiment_meta(video_id: str, patch: dict) -> None`
  - `telemetry.first_week(yta, video_id: str, published: date) -> dict` →
    `{"avp_all", "avp_mobile" (None + "mobile_note" if the API refuses), "stayed_pct",
    "feed_views_by_day": [d1, d2, d3], "subs_per_1k", "complete": bool}`; queries the 7 days from `published`
    with `dimensions="day,insightTrafficSourceType"` and `dimensions="deviceType"` filtered `video==<id>`.
  - `experiments.ending_report(ledger, channel) -> dict` → per arm `{"n", "median": {...}, "values": {...}}` plus
    `"note"`; `channel_report` adds it as `"ending_experiment"`.

- [ ] **Step 1: Failing tests:** publish stores `ending_arm`; `merge_experiment_meta` keeps existing keys;
  `first_week` against a fake `yta` (fixed responses, one that raises for `deviceType`) returns the dict with
  `avp_mobile None` and a note; videos younger than 7 days get `complete False` and are left out of the report;
  `ending_report` with 3 + 3 fixture rows gives medians and the note "3 per arm shows only a large difference".
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Pull `first_week` only for experiment rows (`meta_json.ending_arm` set) and only once
  each is ≥ 7 days old and not yet `complete` (quota). Store under `meta_json.first_week`.
- [ ] **Step 4: Run** `tests.test_studio_ending tests.test_studio_telemetry tests.test_studio_publish` (whichever
  exist) → OK.
- [ ] **Step 5: CHANGELOG + commit** `feat(studio): first-week numbers per ending arm in studio report`.

### Task 8: Live check and close-out

- [ ] Full suite: `.venv/Scripts/python.exe -m unittest discover -s tests > .superpowers/sdd/loop-ending/full.log 2>&1`;
  expect `OK`, count ≥ 653 + the new tests.
- [ ] One live LOOP contest on a reserve card through the board (it waits for the operator like every contest).
  Measure: how many of 5 scripts pass, every seam sentence, judge calls ran/failed, minutes. Put the numbers in the
  CHANGELOG entry. Do not accept it.
- [ ] Final whole-branch review (fresh reviewer), one fix pass, then report with the PROCESSES line.
