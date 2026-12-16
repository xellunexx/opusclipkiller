# Studio board and the hound: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A hound that turns the 25 radar feeds into topic cards with reasons, and a local page (`studio board`) where
the operator sees the hound, the cards and every render, and chooses, rejects and adds ideas.

**Architecture:**
- `studio/hound.py` holds the hound's steps: poll, sieve, read, sniff, verify, combine and dig. It writes cards and
  events to three new ledger tables through `studio/hound_store.py`.
- `studio/board.py` is a stdlib ThreadingHTTPServer on 127.0.0.1. It serves `studio/board/index.html` and a small
  JSON API, and runs the hound in a thread.
- `write` and `auto` take their topic from the chosen card, then the reserve.

**Tech Stack:** Python 3.12 stdlib, sqlite (the existing Ledger), requests (already a dependency), plain HTML, CSS and JS.

**Spec:** `docs/superpowers/specs/2026-12-16-studio-board-and-hound-design.md` (with the operator's amendments).

## Global Constraints

- No new dependencies. Bind `127.0.0.1` only. Every POST must carry the start-up token.
- No card is ever deleted. Rejected cards are never picked automatically. Footage is never a filter (amendments 1
  and 2).
- Facts on cards are verbatim from a primary allowlisted page, checked by code (`sources.find_quote`).
- Model calls go through the writer's runner interface, `complete_json(prompt, system=, timeout_sec=)`. They are
  never retried in a loop.
- Rule K: the board and its hound thread stop on Ctrl+C, and nothing is left running.

## Review Focus

1. **A feed or article that times out or returns HTML junk.** The run goes on, with a "skipped" event (Task 2 test).
2. **Model JSON with missing or extra keys, or a fact id not in the list.** The card is not made and an event is
   recorded (Task 2 test).
3. **A media request with `..`, an absolute path or a non-allowlisted file.** 404 (Task 4 test).
4. **A double click on "Run the hound".** The second click returns `busy` (Task 4 test).
5. **A chosen card that was already used.** `next_topic` skips `used` and `rejected` (Task 3 test).

---

### Task 1: Store (`studio/hound_store.py`)

**Files:** Create `studio/hound_store.py`, `tests/test_studio_hound_store.py`

**Interfaces (produces):**
- `ensure(ledger) -> None` creates `board_events`, `hound_cards` and `operator_decisions` (columns as in the spec;
  `hound_cards` has a `score REAL` column).
- `event(ledger, source: str, kind: str, ref: str = "", **payload) -> None`
- `recent_events(ledger, limit=30) -> list[dict]`
- `add_card(ledger, card: dict) -> str` returns the `card_id` (`hc-<12 hex>`); its status is `reserve`.
- `cards(ledger) -> dict[str, list[dict]]` with keys `chosen`, `reserve`, `used` and `rejected`, each sorted by score,
  highest first.
- `set_status(ledger, card_id, status, note="") -> None` also writes an `operator_decisions` row.
- `decide(ledger, target_kind, target_id, action, note="") -> None`
- `next_topic(ledger) -> dict | None` returns the chosen card, else the best reserve card, else None.

- [ ] Test: a card added is in `reserve`; `set_status(..., "rejected")` moves it to `rejected`, and the row stays;
  `next_topic` returns a chosen card before a higher-scoring reserve card; it skips `used` and `rejected`; every
  `set_status` writes a decision row.
- [ ] Run (fails), implement, run (passes).

### Task 2: The hound (`studio/hound.py`)

**Files:**
- Create `studio/hound.py`, `tests/test_studio_hound.py`
- Modify `studio/radar.py`: `parse_feed_xml(..., keep_all: bool = False)`. With `keep_all` it keeps items scored 0.

**Interfaces (produces):**
- `sieve(title: str, summary: str) -> str | None` returns the drop reason (`"admin news"`, `"not about space"`) or
  None.
- `run(ledger, runner, *, ch, http_get=None, max_articles=20, footage_count_fn=None, log=print) -> dict` returns
  `{read, dropped, carded, combos, errors}`. It covers every step of the spec: poll all `RADAR_FEEDS` with
  `keep_all`, sieve, read and resolve the primary, sniff, verify and enrich, then one combining pass.
- `dig(ledger, runner, card_id, *, ch) -> dict` builds a fact pack for the card's topic (`min_footage_assets=0`),
  asks for 3 more angles, and stores them in the card payload.
- `operator_idea(ledger, runner, text, *, ch) -> str` adds an `operator` card, then runs the read, sniff and verify
  steps on the allowlisted pages found for the text.

**Card payload keys:**
- `angle`, `pull` (a list of `ideas.yaml` lever names), `pull_evidence`, `first_line`, `scale`;
- `fact {quote, url, verified}`, `risks`, `format_idea`, `parts [{n, covers}]`;
- `score`, `score_why`, `footage_count`, `advice []`, `sources [{title, url, feed}]`.

The sniff prompt lists the primary page's sentences as `S1..Sn`, and the model answers `fact_sid`. Code maps the
sid to the sentence and checks it with `find_quote`.

- [ ] Tests, with a fake `http_get` and a fake runner:
  - an admin item and a non-space item are dropped, each with an event that holds its reason;
  - a card is made, with `fact.verified` true;
  - a fact sid that does not exist gives an error event and no card;
  - bad JSON gives an error event, and the run continues;
  - a feed timeout gives a skipped event;
  - `footage_count_fn` returning 0 still makes the card (amendment 1);
  - an archive-similar title gets an advice note, not a drop;
  - the combining pass makes a `combo` card that cites 2 card ids, and each of its facts is verified.
- [ ] Run (fails), implement, run (passes).

### Task 3: write/auto take the hound's topic

**Files:** Modify `studio/cli.py` (`cmd_write`, `cmd_auto`), `tests/test_studio_hound_store.py`

- [ ] Test: with a chosen card and no `--topic`, the topic resolver returns the card's `topic`. After a successful
  write, the card becomes `used`.
- [ ] Implement `_hound_topic(ledger, explicit: str | None) -> tuple[str | None, str | None]`, which returns (topic,
  card_id). Use it in both commands. The card is marked `used` only when the write returns ok.

### Task 4: Board server (`studio/board.py`) and CLI

**Files:** Create `studio/board.py`, `tests/test_studio_board.py`; modify `studio/cli.py` (the `board` subcommand,
`--port`, default 8765).

**Interfaces:**
- `make_server(port, *, ledger, runner_factory, token) -> ThreadingHTTPServer`
- the routes are in the spec table, plus `POST /api/idea` and `POST /api/card/<id>/dig`.
- `render_detail(render_id) -> dict` reads from the render folder:
  - `script.json`, `hook_audit.json` and `shots.json`;
  - the ledger row: QC, and the gate problems and advice;
  - the craft lines and the mix cues (`receipt.audio_inputs`).

- [ ] Tests, on a real server at port 0 with a temporary ledger:
  - `/api/state` has the keys `hound`, `events`, `cards` and `renders`;
  - a POST without the token gives 403;
  - `/media/<id>/../x` and a non-allowlisted file give 404;
  - a range request on an mp4 gives 206;
  - a second `hound/run` while one is running returns `busy`;
  - a card POST `choose` sets the status.
- [ ] Run (fails), implement, run (passes).

### Task 5: The page (`studio/board/index.html`)

One file. Dark, after the ponytail board. It has the five tabs from the spec and polls `/api/state` every 2 s.
- The **Topics** tab shows `chosen`, `reserve` and a collapsed `rejected` list, with a Restore button.
- The **Hooks** tab shows a 0-to-end timeline. It draws beats by role, the wave times, the mix cues with their
  `why`, and the re-hook points. Clicking a marker shows its rule, the measured value and the craft line.

- [ ] Verify in the in-app browser: start `studio board`, open each tab on the pulsar render, play the video,
  choose and reject a card, and read the console for errors. Then stop the server.

### Task 6: Measured run, CHANGELOG, suite, commit

- [ ] One live hound run. Record what it read, dropped, carded and combined, the model calls and the time.
- [ ] Look at the cards on the board.
- [ ] CHANGELOG entry with the numbers.
- [ ] Full suite: `.venv/Scripts/python.exe -m unittest discover -s tests`.
- [ ] Commit.
