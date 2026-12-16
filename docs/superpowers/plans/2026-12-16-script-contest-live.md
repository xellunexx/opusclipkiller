# Live script contest: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Automate the five-pair script contest for every new Short, stream it to the board, and wait for the
operator's acceptance before any render.

**Architecture:**
- `studio/contest.py` runs the contest. It reuses the writer's fact pack, draft shape, quote snapping, assembly and
  gate check.
- State lives in a `contests` ledger table plus a folder per contest. Stage events go to `board_events`
  (source `contest`).
- The board gets a Конкурс tab and endpoints; `studio auto` and a new `studio contest` command drive it.

**Tech Stack:** Python 3.12 stdlib and the existing studio modules. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-16-script-contest-live-design.md` (approved).

## Global Constraints

- Only `gate.split` blocking problems disqualify; taste goes to the ballots as advice.
- Experts use only fact-pack facts. No model call is retried in a loop.
- Calls per contest: at most 5 drafts, 5 attacks, 5 repairs, 10 ballots and 1 lead.
- `studio auto` never waits in-process.
- No pair scores its own script; the lead never sees a ballot.

## Review Focus

1. **A model returns a draft with no beats, or not a dict.** That pair is out with a reason; the run goes on
   (Task 2 test).
2. **All five pairs are out.** Status `awaiting_operator`, "not enough valid scripts", no ballots (Task 2 test).
3. **The operator edits a line into a refused one** (a free number). The edit is kept, the refusal is shown, and
   accept is refused while a refusal stands (Task 3 test).
4. **Accept on a contest that is not awaiting.** 409 (Task 4 test).
5. **A ballot with a missing letter, or a score outside 1-10.** That voter's bad scores are ignored and the event
   says so (Task 2 test).

---

### Task 1: Writer hooks and research notes

**Files:**
- Modify `studio/writer.py`: add `check_candidate(doc, *, ch_name, ch, ledger, pages, allow_repeat_cast=False)`
  returning `(script|None, blocking, advice, est_sec, score)`. `_validate_candidate_doc` calls it and keeps its return.
- Modify `studio/blueprints.py`: `select_tournament_triad(..., count: int = 3)`.
- Create `docs/research/` with:
  - `youtube-shorts-retention-research.md` (copy);
  - `viral-shorts-sensory-trigger-bible.md` (copy, plus the REVIEW-SYNTHESIS §4 error table appended);
  - `contest-brief-notes.md` (condensed, about 1,200 words).
- Tests: existing writer and blueprint suites stay green; a new test that `check_candidate` returns taste problems
  as advice.

### Task 2: Contest engine (`studio/contest.py`)

**Interfaces (produces):**
- `PAIRS = ("script", "language", "visual", "audio", "platform")`, each with a supporting and a hostile persona.
- `run_contest(ledger, runner, *, ch_name="mode_b", card_id=None, topic=None, operator_ideas="", status=None,
  pack=None, out_root=DATA/"contests") -> str` returns the contest_id.
- `tally(ballots: list[dict], letters: dict[str,str], pair_of_voter) -> dict` returns
  `{"scripts": {letter: {"peer_mean", "lead", "all_mean", "by_pair": {...}}}, "winner": letter}`.
- `load(ledger, contest_id) -> dict` (state, the files' contents for the board).
- Contest status values: `running`, `awaiting_operator`, `accepted`, `rejected`, `rendered`.

**Tests (fake runner and a fake FactPack):**
- the full flow ends at `awaiting_operator`, with brief, drafts, finals, checks, ballots, lead and tally on disk;
- a final that stays refused after one repair is out and not given a letter;
- taste advice is in the ballot prompt;
- no voter sees its own pair's script;
- the lead prompt holds no ballot text;
- the tally reproduces the manual Carrington `tally.csv` means;
- a failed draft drops only that pair;
- all pairs out gives no ballots;
- bad ballot scores are ignored with an event.

### Task 3: Operator actions

**Interfaces:**
- `act(ledger, runner, contest_id, action, *, letter=None, beat=None, text="", note="", ch_name="mode_b") -> dict`.
- Actions:
  - `idea` (only while running or before);
  - `edit` (re-check; versions kept);
  - `send_back` (one repair with the note; re-check);
  - `accept` (refused while the script has a blocking problem; writes
    `studio_data/scripts/<ch>/<date>-<topic_key>.json`, card `used`);
  - `reject` (card back to `reserve`).
- Every action writes an `operator_decisions` row.

**Tests:**
- accept writes a file `studio check` passes;
- accept is refused on a refused edit;
- send back makes exactly one call;
- reject restores the card.

### Task 4: CLI, auto and board

- **`studio contest --card ID | --topic T [--idea TEXT]`:** runs headless and prints the contest_id and the tally.
- **`studio contest --act accept --id C --letter A`:** the actions from the terminal.
- **`cmd_auto`:**
  - skips while a contest is running or awaiting;
  - renders and publishes an accepted contest without a render;
  - otherwise starts a contest on `next_topic` and exits.
- **Board:**
  - jobs `contest` and `contest_act` (the hound slot; one model job at a time);
  - `GET /api/contests`, `GET /api/contest/<id>`;
  - `POST /api/contest/start {card_id, idea}`, `POST /api/contest/<id> {action,...}`;
  - accept starts the render job `render` (upload slot) that runs `cmd_render` for the written script.
- **Tests:**
  - auto skips while awaiting;
  - the board contest endpoints need the token;
  - start returns busy while the hound runs.

### Task 5: Board tab Конкурс

The tab, as in the spec. Verify in the in-app browser on the contest from the measured run.

### Task 6: Measured live contest, CHANGELOG, suite, commit

- [ ] Run one contest on a chosen hound card through the board.
- [ ] Record the time, the calls, the pairs out and the tally.
- [ ] Do not accept: the operator decides.
- [ ] Write the CHANGELOG entry.
- [ ] Run the full suite.
- [ ] Commit.
