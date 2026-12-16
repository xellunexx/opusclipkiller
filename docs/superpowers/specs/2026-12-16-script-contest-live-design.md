# Live script contest: design (board phase 2)

Status: proposed 2026-12-16, waiting for the operator's approval.

## Intent

Every new Short's script comes out of the contest the operator ran by hand on 2026-12-16
(`docs/script-contest-procedure.md`), automated. The operator watches it on the board and takes part.

- Five expert pairs write and attack.
- Every script is scored blind.
- Nothing goes to render until the operator accepts a script (operator, 2026-12-16: "Да чака мен").

The creative end has no blockers: only truth and fit refuse (`studio/gate.py`). Taste is advice for the jury and
the operator.

## Goals

1. **Automate the procedure,** one Short at a time, from a chosen hound card (or a topic).
   - Brief.
   - Five pairs: draft, attack, check, one repair.
   - Blind ballots.
   - A lead score.
   - A tally.
   - Wait for the operator.
2. **Show it live on the board** in a new tab, "Конкурс":
   - each pair's state;
   - each draft beside its final, with the attack notes;
   - the check result (refusals apart from advice);
   - every ballot with its reasons;
   - the tally.
3. **Let the operator take part:**
   - ideas into the brief before the start;
   - after scoring: accept a script, edit a line (re-checked at once), send a script back with a note for one more
     repair, or reject them all.
4. **After acceptance:**
   - the board renders the accepted script, and upload stays the Renders tab's button;
   - `studio auto` renders and publishes as it does today.

## Non-goals

- Swapping a picture before render (needs a footage preview; proposed separately).
- Re-scoring after an operator edit: the operator's edit is the operator's call.
- Running two contests at once.

## Anti-goals

- **A script fails because a quote is not on the page.** Experts get only pre-verified facts (the fact pack plus
  the card's verified facts) and cannot add facts.
- **Taste refuses a script.** Only `gate.split` blocking problems disqualify. Taste goes to the ballots as advice.
- **`studio auto` blocks for hours** waiting. It never waits in-process. It records the state and exits; the next run
  or the board click continues.
- **A model picks the winner by itself.** The winner is the arithmetic of the ballots. The operator decides.

## Constraints

- **Models.** The same runner path as the writer and the hound: council, or `claude -p`. No retry loops.
- **Calls per contest:**
  - 5 drafts;
  - 5 attacks;
  - up to 5 repairs;
  - 10 ballots;
  - 1 lead.

  That is 21–26 calls. Time is not measured yet.
- **Brief size.** The two research docs are 8,689 words together, too long to send 21 times.
  - Both are copied into `docs/research/`, the bible with the review's error table (REVIEW-SYNTHESIS §4) attached.
  - A condensed `docs/research/contest-brief-notes.md` (about 1,200 words) is what experts receive. It holds the
    retention research's findings, the bible's ideas without the wrong claims, and the "Lessons" of the procedure
    doc.
- **Rule K.** Contest work runs in a board thread or in the `studio auto` process and stops with it.

## Approaches considered

1. **A new `studio/contest.py` that reuses the writer's parts. CHOSEN.**
   - Parts reused: `build_fact_pack`, the draft JSON shape, `snap_draft_quotes`, `_assemble_script_doc` and
     `_validate_candidate_doc`.
   - Contest rounds run as plain calls; the stages write `board_events`.
   - The writer's stages 2-4 stay as `studio write` for comparison.
2. **Subagent sessions,** as the manual run did. Measured cost was 2.08M tokens for scoring alone, the runs cannot
   be driven from `studio auto`, and they cannot stream to the board. Rejected.
3. **Replacing the writer's 3-draft council in place.** That entangles two procedures, and the old path is lost for
   comparison. Rejected.

## Design

### Flow (`studio/contest.py`)

`run_contest(ledger, runner, *, card_id=None, topic=None, operator_notes="", status=None) -> contest_id`

0. **Facts.**
   - `writer.build_fact_pack(topic)`, plus the card's verified facts and its dig facts.
   - A fact pack under 4 facts stops the contest with `NOT_ENOUGH_FACTS`, shown on the board. That is truth, not
     taste.
1. **Brief.** Written to `brief.md` from:
   - the card: angle, first line, scale, pull and its proof;
   - the operator's notes on the card;
   - the operator's contest ideas, marked "the operator wants this";
   - the fact chips;
   - the gate rules in plain words (as in the manual BRIEF);
   - `contest-brief-notes.md`;
   - the output shape.
2. **Pairs.** Script craft, psycholinguistics, visual/captions, audio/voice, platform/analytics. In parallel, each
   pair does the following.
   - **Draft:** the supporting member writes a draft.
   - **Attack:** the hostile member returns `{attacks: [...], final: <draft>}`.
   - **Check:** the final is assembled and checked (`_validate_candidate_doc`).
     - Blocking problems give one repair call to the hostile member with the problems listed.
     - Still blocking: the pair is out ("disqualified: <problems>"), shown on the board.
3. **Ballots.**
   - Valid finals get letters (shuffled, map kept private until the tally).
   - Each of the 10 members scores every valid script but its own pair's in one call, with the spoken text
     (markup stripped) and the check's advice. The rubric is the manual ballot's 8 criteria plus an overall score
     and one sentence each for the strongest point and the biggest flaw.
4. **Lead.** One call scores all valid scripts, without seeing any ballot.
5. **Tally (code).**
   - pair score = mean of its 2 members;
   - script score = mean of the pairs that scored it;
   - shown: peer mean, lead score, and the mean of all judges;
   - winner = highest peer mean, with a tie going to the lead.
6. **Status `awaiting_operator`.**

### Operator actions (board, and `studio contest --act` for the terminal)

| Action | Effect |
|---|---|
| idea (before start) | appended to the brief's "the operator wants this" |
| accept `<letter>` | the script file is written to `studio_data/scripts/<ch>/<date>-<topic_key>.json`; the card becomes `used`; status `accepted`; the board starts the render |
| edit `<letter>` beat `<n>` text | the line is replaced and re-checked at once; the edit is kept as a version; refusals show, advice shows |
| send back `<letter>` + note | one more repair call with the note; re-checked; not re-scored |
| reject all + note | status `rejected`; the card goes back to the reserve |

Every action is an `operator_decisions` row.

### `studio auto`

- If a contest is `running` or `awaiting_operator`: it outputs `skipped: awaiting_operator` and exits.
- If a contest is `accepted` with no render: it renders it, then publishes as today (private, scheduled).
- Otherwise it starts a contest on `hound_store.next_topic`, which ends at `awaiting_operator`, and exits.

### Storage

- Ledger table `contests(contest_id, ts, card_id, topic, status, winner, script_path, render_id, payload_json)`.
- Folder `studio_data/contests/<contest_id>/` holds:
  - `brief.md`;
  - `<pair>-draft.json` and `<pair>-final.json`;
  - `<pair>.check.json`;
  - `ballot-<member>.json`;
  - `lead.json`;
  - `tally.json`;
  - `letters.json`;
  - the edits.

### Board tab "Конкурс"

- **Before the start:** the chosen card, an "Идея за сценария" box, and a "Пусни конкурс" button (also on each card).
- **While running:** five pair rows showing draft, attack, check and repair with live states, plus the event feed.
- **After scoring:**
  - the tally table;
  - per script: its spoken text, the attack notes, the check (refusals and advice) and the ballot lines;
  - buttons: Приемам, Поправи реплика (inline), Върни с бележка, Отхвърлям всички.
- **Past contests:** a list, read-only.

### Errors

- **A failed call** (draft or attack) puts that pair out with the reason; the contest goes on with the rest.
- **Fewer than 2 valid finals:** no scoring. Status `awaiting_operator` with "not enough valid scripts". The
  operator can send one back or reject.
- **A failed ballot:** that voter is missing from the tally, and the event says so.

## Testing

- With a fake runner:
  - the full flow writes every artifact and ends at `awaiting_operator`;
  - a pair whose final keeps a blocking problem after repair is out and not scored;
  - taste problems reach the ballots as advice;
  - no pair scores its own script;
  - the lead prompt contains no ballot;
  - the tally arithmetic matches the manual Carrington `tally.csv` (A 8.05 from those ballots);
  - a failed draft drops one pair only.
- Operator actions:
  - accept writes a script that `studio check` passes;
  - an edit is re-checked;
  - send back makes exactly one repair call;
  - reject returns the card to the reserve.
- `auto` skips while awaiting, and renders after accepted.
- Board: the contest endpoints need the token; the tab shows a contest from fixture files.
- **Measured run:** one live contest on a chosen card.
  - Record the time, the calls and the per-pair outcomes.
  - The operator looks at it on the board before anything renders.

## Left to the builder

- The exact persona prompts per pair, and the condensed brief notes. Both go into the repo for the operator to read.
- How the edit box looks.
