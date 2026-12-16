# Studio board and the hound: design (phase 1)

Status: approved 2026-12-16 with four amendments (see "Operator amendments"), "шипвай". Phase 2, the automated script contest with live
participation, gets its own design after this one ships.

## Intent

The operator wants to **see and take part** in how a Short is made, instead of waiting for a finished file:

- which topic was found, where it came from and why;
- what the hooks are, where and when they sit, and why;
- which pictures were picked and why;
- the render itself, with sound.

They want to choose, reject and add ideas at each step, in one practical HTML page in the style of the ponytail
board (`~/.config/ponytail/band/board.html`: one dark page with cards).

Topics come from a **hound**, not from other people's videos. The hound is a content writer, journalist, detective
and opportunist who reads the observatories and the science press and sniffs out what could go viral.

The creative end has **no blockers** (operator, 2026-12-16; `studio/gate.py`). The hound and the board show taste
findings as advice and never hide a topic because a rule guessed it.

## Operator amendments (2026-12-16, binding)

1. **No footage is no reason to drop a card.** The NASA footage count is information on the card, never a filter or
   a score penalty.
2. **No card is ever lost.**
   - A card the operator has not chosen stays in the reserve, to be used when there is no fresher topic. There is no
     "latest 60" cap.
   - Rejected cards are kept too, in their own list. They can be brought back, but nothing automatic picks them.
3. **The hound is combinatorial, associative and curious.** It may take something from here and something from
   there and bend it toward a kind of video: a format, a series or a twist.
   - After the single-article cards, each run makes one combining pass over the run's cards plus the reserve.
   - That pass writes `combo` cards. Every source fact in a combo is verified separately.
   - A card may also suggest a format idea, such as a ladder, a flight path, a listen moment or a comparison.
4. **Length is not the hound's concern.** A card may propose a series (`parts`: 1, 2 or more), with what each part
   covers. The 70 s window belongs to the script stage, not to the hound.

## Goals

1. **The hound.** It reads the 24 sources the radar already polls. For every story worth a Short, it writes a card
   with the angle, the reason it would spread, the first line, a familiar-scale comparison, the verbatim fact and
   its primary source, the risks, the available footage, and a 1-10 score with the reason.
2. **The board.** `studio board` opens one local page. It shows:
   - the hound live: running or idle, the article it is reading, what it dropped and why;
   - the topic cards;
   - every render: video with sound, a hook timeline, the pictures with their reasons, QC, the gate result split
     into refusals and advice, and the script.
3. **Taking part.** On a card: choose, reject, or "my idea" (free text). Once a card is chosen, the hound digs
   deeper on it. On a render: approve the upload, or reject it with a note. Every decision is stored with a time and
   a note.
4. **Reasons everywhere.** Every number on the page shows where it comes from: the rule, the measurement, the
   source.

## Non-goals (phase 1)

- The automated expert contest, editing a script live, and swapping a picture: phase 2.
- Watching or scoring other channels' videos. The YouTube outlier scout (`studio scout`) is not part of the board.
- Hosting the page anywhere but this computer.

## Anti-goals (it has failed, even if it works)

- **The hound guesses by counting words.** That is the same illness removed from the gate today. The first
  measured run proved it: a word sieve for "is this about space" dropped 68 headlines, many of them real space
  stories ("radio galaxies" does not contain "galaxy"). The hound's own editor pass decides instead.
- **A topic disappears because it looks like an old video.** It is shown with a note "close to video X" instead.
  Today's `scan_radar(exclude_covered=True)` drops such topics. The hound calls it with `exclude_covered=False`, and
  the similarity becomes advice on the card.
- **A card carries a fact that is not verbatim on a primary page.** Journalism sites are for inspiration only; the
  fact comes from the primary source and code checks it.
- **The page is pretty but slow or confusing.** One page, five tabs. It refreshes itself.

## Constraints

- **No new dependencies.** The server is Python stdlib `http.server` (ThreadingHTTPServer); the page is plain
  HTML, CSS and JS in one file.
- **Local only.** It binds `127.0.0.1`. Every POST carries a random token, printed in the start-up URL, so another
  site open in the browser cannot press the buttons.
- **Process hygiene (Rule K).** `studio board` runs only while the operator keeps it open and stops on Ctrl+C. A
  hound run is a thread inside that process and stops with it. Nothing is left running.
- **Publishing.** The upload is the existing `publish_render` (private, scheduled). It runs only on the operator's
  click.
- **Media.** The page serves files only from `studio_data/renders/<render_id>/`, and only names on an allowlist
  (`*.mp4`, `vo.wav`, `mix_master.wav`, `contact_sheet.jpg`, `*.json`).
- **Corpus write-fence.** The board writes only its own new tables, listed below.

## Approaches considered

1. **A local Python server plus one page that polls JSON every 2 s. CHOSEN.** Live state, and buttons that write
   decisions. No dependencies, and the same process model as the rest of `studio`.
2. **A static page regenerated after each step,** like the ponytail board. Simpler, but there are no buttons and
   nothing is live; it fails "participate, don't wait".
3. **A claude.ai artifact.** Nice to share, but it cannot read local files or the ledger, or play local renders
   without uploading them. Rejected.

## Design

### The hound (`studio/hound.py`)

A run has five steps. Each step writes events to `board_events`, so the page can show it live.

1. **Poll.** The 24 `RADAR_FEEDS` (14 primary, 10 science press) are parsed as today, with no archive exclusion.
2. **Triage (ruling 2026-12-16, after the first measured run).** One model call reads every new headline like an
   editor. It drops only what is not a space story a viewer could care about, each with a reason, and orders the rest
   by what to read first. A failed triage drops nothing. Stories past the per-run cap get a "later" event and are read
   on the next run.
3. **Read.** The hound fetches the article text (read-only GET, the same timeout as the radar) and resolves its
   primary URLs (the existing `resolve_scouts`). The primary page goes through `sources.fetch_page`, so its
   sentences are snapshot and checkable.
4. **Sniff.** One model call per article, through the writer's runner (`council`, or `claude -p` as a fallback).
   The persona is a science journalist, detective and opportunist who must justify every claim from the text. It
   returns a card:
   - `angle`: the story the way a viewer would say it;
   - `pull`: which levers pull. The names come from the closed list in `ideas.yaml`, each with its research
     source: curiosity_gap, self_relevance, prediction_error, threat, open_task, human_scale, isolation, awe,
     share_value, strong_end. Plus `pull_evidence`, the sentence of the article that proves it;
   - `first_line`;
   - `scale`: a familiar comparison, with no new number;
   - `fact`: a sentence id from the primary page's extracted sentences, chosen from a list the hound is given;
   - `risks`: hype, unconfirmed preprint;
   - `format_idea`: optional, such as a ladder, a flight path, a listen moment or a comparison;
   - `parts`: 1 or more, with a line on what each part covers (amendment 4);
   - `score` 1-10 and `score_why`.
5. **Verify and enrich.** Code, not the model, does three things (none of them ever drops a card, amendment 1):
   - checks that `fact` is verbatim on the primary page (`sources.find_quote`);
   - counts NASA footage (the writer's `_default_footage_count`);
   - adds the archive similarity as an advice note.

   A card whose fact fails verification is shown flagged "no verified fact yet", not hidden.

**Combining pass (amendment 3).** After the per-article cards, the hound makes one more model call over the run's
cards plus the reserve. It is asked for up to 3 combinations ("A's fact + B's surprise → a story about X"). Each
combo cites the card ids it uses and their facts, and code checks each fact as in step 5.

**Topic order for `write`/`auto`:** the chosen card first, then the best-scoring card in the reserve, then today's
behaviour. Rejected cards are never picked automatically.

**Focus on a chosen card.** The hound builds the writer's fact pack for that topic (`writer.build_fact_pack`) and
writes three alternative angles. The card's `status` becomes `chosen`. `studio write` and `studio auto` use the
chosen card's topic when no `--topic` is given. Without a chosen card they behave as today.

**"My idea".** Free text from the operator becomes a card of kind `operator`, and the hound runs steps 3-5 on it,
searching the allowlisted sources for the topic (the writer's existing page discovery).

### The board (`studio/board.py`, `studio/board/index.html`)

`studio board [--port 8765]` prints `http://127.0.0.1:8765/?t=<token>` and serves:

| Endpoint | Returns or does |
|---|---|
| `GET /` | the page |
| `GET /api/state` | the hound's status and its last 30 events, the cards, the renders list, recent decisions |
| `GET /api/render/<id>` | that render's script, hook audit, craft lines, shots, QC, gate refusals and advice, mix cues |
| `GET /media/<id>/<file>` | an allowlisted render file (supports HTTP range, so video seeks) |
| `POST /api/hound/run` | starts a hound run, if none is running |
| `POST /api/card/<id>` | `{action: choose\|reject\|note, note}` |
| `POST /api/idea` | `{text}`: a new operator card |
| `POST /api/render/<id>` | `{action: approve_upload\|reject, note}`. Approve calls `publish_render`. |

The page has five tabs:

```
[Hound] [Topics] [Renders] [Hooks] [Pictures]
```

- **Hound:** running or idle, the article being read now, the counts (read, dropped, carded), and the event feed.
  The dropped items can be opened, each with its reason.
- **Topics:** cards sorted by score. Each card shows the angle, the pull and its proof sentence, the first line,
  the scale, the fact with its source link and verified mark, the risks, the footage count, the score and its
  reason, and any advice notes. Buttons: Choose, Reject, Note. A "My idea" box sits at the top.
- **Renders:** a list, then one render with the video player (sound on), QC, the gate result (refusals and advice
  in separate colours), and Approve upload / Reject with a note.
- **Hooks:** a 0-70 s timeline of the chosen render. Each marker is clickable:
  - the beats, coloured by role (hook, twist, climax…);
  - the wave times;
  - the sound cues and why each was placed (`mix` inputs: "hook", "twist", "listen");
  - the re-hook points.

  A marker shows the rule that placed it, the measured value and where the rule comes from (the craft check line,
  the theme brief or research doc section), for example "twist at 18% of the Short, rule 15-42%, craft check
  'twist in the middle'". The craft score lines are listed under the timeline with their reasons.
- **Pictures:** per shot, the frame thumbnail from the contact sheet, the time, the spoken line, the search query,
  the asset and its source, and what the vision model saw (`describe`) with its fit verdict.

The page refreshes `/api/state` every 2 s. A render's details load when it is opened.

### Storage (new ledger tables, created on first use)

- `board_events(id, ts, source, kind, ref, payload_json)`: what the hound or the pipeline did. Appended only.
- `hound_cards(card_id, ts, kind, status, topic, angle, score, payload_json)`.
  - `kind` is `hound`, `combo` or `operator`.
  - `status` is `reserve`, `chosen`, `used` or `rejected`.
  - Rows are never deleted (amendment 2).
- `operator_decisions(id, ts, target_kind, target_id, action, note)`: every click, kept as the record.

### Error handling

- **A feed or article fetch fails.** An event "skipped: <reason>"; the run goes on.
- **A model call fails or returns bad JSON.** The card is not made, an event records the error, and the run goes
  on. Calls are never retried in a loop.
- **A run is already going.** `POST /api/hound/run` returns `busy`.
- **Upload refused** (`publish.Refused`, for example the 24 h gap). The page shows the refusal text. There is no
  force button in phase 1.

## Testing

- **Hound:**
  - triage drops only what the model drops, each with its reason; a failed triage keeps everything; what does not
    fit the cap is read on the next run;
  - archive similarity becomes advice, never a drop;
  - a model card whose fact is not verbatim is flagged, not kept as verified;
  - a fake runner and fake feeds give the expected cards and events.
- **Board:**
  - `/api/state` shape;
  - a POST without the token is refused;
  - a media path outside the allowlist, or with `..`, is refused;
  - a range request returns 206;
  - choosing a card sets `status` and writes a decision row.
- **`write` and `auto`:** with a chosen card and no `--topic`, they use the card's topic.
- **Measured run:** one real hound run on the live feeds. Record how many items were read, dropped and carded, and
  the time and model calls it took; then open the board on the pulsar render and check every tab by eye.

## Left to the builder

- The exact persona prompt and the card's JSON schema, pinned by a test with a fake runner.
- The cap on articles per run (proposed 20). Pick it, test it, and report the measured run. There is no cap on cards
  kept.
- The page's look: dark, after the ponytail board, readable on a laptop screen.

## Phase 2 (separate design, after this ships)

The automated script contest (`docs/script-contest-procedure.md`), streamed into the board:

- the five pairs and their state, the ballots and scores;
- the operator's ideas inserted into the brief;
- line edits, accepting or rejecting the winner;
- swapping a picture before render.
