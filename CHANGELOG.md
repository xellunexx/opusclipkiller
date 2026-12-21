# creator-tools changelog

Free local tools for the YouTube channel. Claude Code learns them from the skill `~/.claude/skills/youtube-toolkit`.

## 2026-12-21: publish HyperFrames Shorts engine, War Room UI, board rules, and installer

- Added `studio/short.py` and `studio/hf/short/` (`index.html`, `short.js`) supporting `bg_style: "studio"` and `"space"`, plus `studio/drawn/director.py` and `tests/test_drawn_director.py`.
- Updated `studio/board.py` and `studio/board/index.html` and added `studio/board/room.html` for the War Room UI (`/room/<card_id>`, EN/BG toggle, inline asset serving, rerender endpoint).
- Added `docs/board-7-criteria.md`, `docs/publisher-critics.md`, `tools/critic_board.py`, `install.ps1`, `requirements.txt`, and `requirements-lock.txt`.

## 2026-12-20: recorded 38s breakthrough strategy (75% STW + 110% APV) from 11 retention curves

- Added the measured `2026-12-20` Ghostfaceos breakthrough strategy to `docs/drawn-films.md` (which feeds the drawn film writer prompt): combine the `67–81%` STW Frame-0 hook style (`Why Aliens`, `Pulsar`, `Asteroid`, `Planck`, `Comet`) with the `34–43s` runtime that already hits `88.9–141.1%` APV (`Zoom Out`, `Sun Twists`, `Solar Flares`, `Giant Star`), targeting `>=75% STW + >=110% APV @ ~38s`.
- Logged the `YouTube advertising` separation rule (€5 test accounted for `39.1%` of 28-day views and the `Skippable video ad` dips on `Why Aliens`, while the organic curve finished in `High`), TV `17.3%` co-view finding (`1.53`), and the 8 queued `private --hold` drawn Shorts (`35.2–56.5s`).

## 2026-12-20: overhaul The Price Tag (`original.md`) to everyday price comedy with drawn characters

- Operator approved pivoting `original` ("The Price Tag") away from dry BLS chart readouts and agency-heavy framing across five comedy pillars: legal everyday scams, honest price translations, supermarket magic tricks, absurd taxes/comparisons, and comedy formats (court trials, dating profiles, reviews).
- Rewrote `studio/themes/original.md` to make `studio.drawn` (`stars: false`, colored tints, drawn/emoji people, `"music": "focus"`) the default format while keeping verbatim primary quotes (`ers.usda.gov`, `ams.usda.gov`, `census.gov`, `federalreserve.gov`, `bls.gov` where reachable), zero links in Short descriptions, and private `--hold` uploads mandatory behind the scenes. Updated `original.theme` in `studio/channels.yaml` to match.
- Verified with a first demo render `original-food-dollar-on-trial-20261220T194814Z` (`studio_data/drawn/original/food-dollar-on-trial.json`, `QC_PASSED`, 11 claims across 5 verbatim USDA ERS quotes, `economic_pulse_bed` CC0). Uploaded private `--hold` (`up-6dbd54f55f61`, video `yZln8307qxs`, `64.57 s`).
- Built second drawn Short `original-why-raises-lag-prices-20261220T200016Z` (`studio_data/drawn/original/why-raises-lag-prices.json`, `QC_PASSED`, 5 claims across 4 verbatim Federal Reserve FEDS Notes quotes, `economic_pulse_bed` CC0). Not uploaded.

## 2026-12-20: an emoji made of several characters is drawn as one picture

- The smell-of-space film drew its astronaut as a man's head, a joiner mark and a rocket side by side. The published
  simulation Short has the same fault (its two scientists, about 1:48). Skia's `drawString` draws one glyph per
  character and never joins them, and `runs` also split the joiner into the text font.
- Now a run with a joiner or a skin tone goes through Skia's own text layout (`kit.shaped`), in `emoji`, `text` and
  `measure` alike, so it is joined, measured, faded, flipped and recoloured as one picture. Every other emoji is
  drawn as before. Tests: `JoinedEmoji` (4); two of them failed on the old code, the height and fade ones guard
  the new path.

## 2026-12-20: drawn text fits its box, and the closing question takes the title band

- The simulation Short showed two text faults. A card line ("almost certainly living in a computer simulation")
  ran past the card's edge, under its own tick. The closing question ("Red or blue?") covered the last scene's
  title ("YOUR MOVE"). The cause was one class: text was drawn at a fixed size whatever room its box gave it, and
  two layers shared the top band with nothing deciding which one shows.
- Now a card line is fitted to the width left of its tick, and a row or grid label to its own cell (`fit`, as
  titles and pills already were). When the closing question arrives, the scene's title fades out over 0.3 s
  (`Frame.ask_on`). Tests: `TextInItsBox` (3), each failing on the old code. The grid label uses the same rule
  but has no test of its own.

## 2026-12-19: the film writer reads recommendations from real viewers

- New section "Recommendations from real viewers" in `docs/drawn-films.md`, which the writer gets in its prompt: a
  strong joke at about 5 s, a short or no "pick one" question near the end, the opening promise paid at the ending.
  Advice only; no check reads it. Source: the aliens Short's first retention export (729 views, before its wave),
  compared with the pulsar Short's. To be re-read when the wave's views are processed.

## 2026-12-19: frame workers no longer race to make the same new texture

- The vanishing-Sun Short crashed while drawing: `PermissionError` in `np.load` (bodies.py `_texture`). Every frame
  worker that first needs a new body makes its texture, and on Windows a file another process is renaming into place
  cannot be opened for an instant. The earlier fix (temp file + rename) protected writers from each other, not
  readers. Reproduced with 10 processes asking for the same new texture at once: 72 of 400 calls failed.
- Now `render.movie` makes every texture the film document names before the workers start (`bodies.prewarm`,
  `bodies_in`), so workers only read finished files. A read that still meets a swap (a body made inside the engine,
  or an antivirus scan) is retried 20 × 50 ms (`bodies._load`). Same repro after the fix, without the prewarm:
  0 of 400. Tests: `TextureCacheRace` (3).

## 2026-12-19: the writer keeps every film in the space niche

- The writer's recipe said "Space is the topic of roughly one film in five". That misread the operator: "every
  fifth" was about the hostile-planets topic, not space. The operator, 2026-12-19: the channel stays in the space
  niche, or it gets no viewer portion. The recipe now says every film is about space, an everyday idea enters only
  when it is seen at the scale of space, and the hostile-planets topic returns roughly one film in five.

## 2026-12-19: no links in a Short's description

- Operator rule: a Short's description never contains a link. Until now nothing enforced it. A drawn Short is
  imported by the classroom route, so the upload treated it as long form and built its description with the
  long-film builder, which lists every source URL. Measured on the simulation Short's render: 11 links. (The copy
  YouTube stores for aIDd9yZDWH0 has none; why is not measured.) The older Short route wrote each quote followed by
  its URL, and a channel's `related_video_id` would have added a youtu.be line to every Short.
- Now: the rule follows the format, not the route. `publish._snippet` refuses any Short description with a link
  (`SHORT_DESC_LINK`: http(s)://, www., youtu.be/, or a bare domain; `values.has_link`). Both builders name a
  Short's sources instead (`"quote" (NASA)`; `Sources: NASA, arXiv Astrophysics Preprints, ...`; an unknown host is
  dropped, never printed as a domain). The related-video line is gone from Shorts. `make.check` sends a drawn Short
  whose title, description or ask has a link back to the writer, and the writer is told so. Long 16:9 films keep
  their source URLs.
- Checked on the 3 passed Shorts waiting for upload: 0 links, none refused. The simulation render now builds with 0
  links (was 11). Tests: `tests/test_studio_no_links.py` (9). Two old tests flipped to the new rule (the related link
  in a Short, and the source URL in a Short's credits).

## 2026-12-19: drawn emoji can be mirrored and recoloured

- An emoji item takes `"flip": true` (mirrored left to right) and `"color": [r, g, b]` (recoloured by brightness, so
  the glyph keeps its shading). Asked by the operator for the simulation film's ending: a figure in sunglasses holding
  out a blue pill in a blue hand and a red pill in a red hand, built from 🫴 (one copy flipped), 💊, 🕶️ and 🧥.
  Tests: `EmojiOptions` (a flip equals the mirror image; a blue tint gives blue > 3× red) and `EmojiSpec`.

## 2026-12-19: the reward map: every payoff written before drawing, read against retention after upload

- Operator's experiment (2026-12-19): within one Short, the useful mechanism is reward prediction error plus the
  information gap, not a reinforcement schedule (one view per viewer). A drawn film document now carries `rewards`:
  `open` (the big question, one per film), `tease`, `pay` (`closes` an open or tease), `quick`, `twist`, `deny`, each
  on a spoken phrase. `studio/drawn/rewards.py`; vocabulary in `docs/drawn-films.md` ("Reward map").
- The check refuses a gap that never closes inside the film, a pay before its question, an unknown kind or phrase,
  and a map without exactly one `open`. The writer must write a map (`check(..., require_rewards=True)`); hand-made
  and older documents may leave it out.
- After the voice, each event gets its second, and the benchmark's rhythm gives advice (never a refusal): big
  question by 4 s, answered in the last 15%, no stretch over 11 s without a payoff, no two equal gaps in a row
  (except a burst under 3 s). The limits come from the benchmark film's own map, measured on its captions: longest
  gap 10.5 s, and a deliberate burst of three payoffs in 3.9 s. On that map the advice flags one real repeat (7.1 s
  twice). The map with its seconds is saved with the render as `rewards.json`.
- A pull with `--retention` now also keeps the whole curve with the render (`retention_curve.json`). `studio
  telemetry --rewards` and a card on the board's Statistics tab show the slope 3 s before and after each event, and
  three predictions: H1, the curve falls slower while a tease is open; H2, it falls faster after a pay that leaves no
  tease open; H3, a pay holds better than a quick payoff. One film gives a direction, not proof.
- `hostile_worlds.json` (the benchmark the writer reads) now carries its own map. Run end to end on a real curve
  (CECqHYTix-A, 100 points): it gave slopes for all 12 events, and H1/H2 reported "no contrast" because that map has
  no tease. Those numbers belong to another film, so this was only a pipeline check. The benchmark Short
  (6dp5MkIsI2U) and Planck have no curve from YouTube yet (not measured).
- Tests: `tests/test_studio_rewards.py` (12), plus the curve file in the telemetry retention test.

## 2026-12-19: a chrome-looking wrapper no longer drops the page's main text

- arXiv wraps every abstract page in `<div class="flex-wrap-footer">`; the extractor read "footer" as page chrome and
  dropped everything inside it, `<main>` and the abstract included, so every arXiv abstract read as an empty page
  (third simulation run: `PAGE_UNREADABLE` for Gates 0806.0051 and Beane 1210.1847). What sits above the innermost
  `<main>`/`<article>` no longer drops it; chrome inside `<main>` is still dropped. Same class as the 2026-12-04
  `has-header-image` fix on `<body>`. Measured on the two stored pages: 0 → 15 blocks each.
  Test: `test_a_chrome_looking_wrapper_does_not_drop_the_main_text`.

## 2026-12-19: a citation marker after a full stop ends the sentence

- `sources.split_sentences` did not split "textbooks.[14] In short, when the apparatus/observer acquires…"
  (ar5iv 1606.09442), so a true whole sentence of an academic page could never match a quote. The second simulation
  Short run failed on exactly that quote after three rounds. A marker like `[14]`, `[2, 3]` or `[4–6]` right after
  `.!?` now stays with the sentence it closes. Quotes verified before still match (1-3 sentences are joined with a
  space either way). Test: `test_a_citation_marker_after_the_full_stop_ends_the_sentence`; measured on the real
  page: the quote is found.

## 2026-12-19: a page the fetcher cannot read is no longer reported as a missing quote

- pmc.ncbi.nlm.nih.gov now answers scripted requests with a reCAPTCHA page. The fetcher stored it, found no prose,
  and both quote checks (`classroom.verify` for drawn films, `evidence.verify` for v3 Shorts) said
  `QUOTE_NOT_ON_PAGE`. The writer then rewrote or cut true quotes for three rounds: the simulation Short lost half
  its beats and still failed on one PMC quote. A page with no prose blocks now gives `PAGE_UNREADABLE` /
  `SOURCE_NO_TEXT` with the fix "cite another copy of the same source". Nothing gets past a CAPTCHA; the writer
  is told to pick another URL. Tests in `test_studio_classroom.py` and `test_studio_evidence_v3.py`.

## 2026-12-19: push check: does YouTube push the videos where ≥70% stay to watch?

- **`studio/push_check.py`** (operator: "следи за наклонност на алгоритъма да бута видеа с над 70% retention"):
  every public video at least 24 h old, with its stayed %, views and pushed yes/no; pushed = views ≥ 1.5× the
  channel's usual ceiling (75th percentile of the settled videos; no ceiling from fewer than 3). The push rate at or
  above vs below the threshold is counted apart for each source, because the two scales differ.
- **Stayed % source:** YouTube Studio's "Stayed to watch" is not in the API, so the operator types it per video
  (new table `studio_stayed`, a later entry replaces it). Where none is typed, the API proxy (engaged views ÷ views)
  stands in, labelled: it runs lower than Studio's number, arrives ~2 days late and includes the push audience.
- **Board, Statistics tab:** a card with the check and a "Studio %" field + "Запиши" per video
  (`POST /api/stats/stayed`, token-checked; nothing goes to YouTube). `/api/stats` carries `push_check`.
- **CLI:** `studio telemetry --push-check [--threshold 70]` and `--studio-stayed VIDEO_ID PCT` (ledger only, no pull).
- **Every telemetry pull refreshes `channel_archive`** (title, privacy, publish time): the archive was last synced
  2026-12-16, so newer videos had no publish time to age them by. Videos with no archive row (deleted before a
  refresh) are left out of the check.
- Known limit: `publishedAt` is the upload time for a video uploaded private and made public later (giant star:
  API 00:33 UTC, public ~04:00 UTC), so its age reads a few hours high.
- Measured on a copy of the live ledger after a fresh pull: ceiling 1,278, pushed from 1,917; 10 settled videos,
  none pushed yet; the 6 with a proxy are all under 70%. Tests: `tests/test_studio_push_check.py` (6) and a pull test.

## 2026-12-19: a drawn film can be cut from another one, to a measured length

- **`studio drawn --idea "…" --from-doc PATH`** (`writer.write(..., base=doc)`): the writer starts from an existing
  film document and changes only what the idea asks, keeping lines, facts, quotes, claims and drawings word for
  word where it can. For length variants of one script (the operator asked for the cosmology Short at 67 s and at
  41 s, "as close as possible script"). The check, voice, drawing and QC are unchanged. Test: the first prompt
  carries the document; without `--from-doc` it does not.
- **`studio drawn --seconds N`** (`make.fit_length`): the narration is voiced and measured before anything is drawn;
  when it misses N by more than 1.5 s, the writer cuts or extends the same document toward the measured words-per-
  second, and it is voiced and measured again (up to 3 rewrites; the closest good document wins). Cause: the
  cosmology Short was asked for 67 s and written to 210 words, an estimate from the benchmark's speed; 15 short beats
  (more pauses than the benchmark's 11) ran 78.5 s. Words per second is not a constant, so the length is measured.
  Tests: the loop converges on a measured length and asks for "about 179 words"; a failed rewrite keeps the closest
  good document.
- **`studio/drawn/render.py` mux:** the voice is padded with silence, so the file ends with the picture. Before, the
  mix ended on the last word and `-shortest` cut the end pad (the held closing question) off every drawn film:
  cosmology picture 79.8 s, file 78.5 s. Re-muxed: 79.8 s and 79.8 s, −14.2 LUFS, −1.9 dBTP, QC clean.
- **`studio/drawn/engine.py` `rest()`:** an emoji comes to rest inside the side margins and below the scene's title.
  The cosmology film put a coffin emoji over "Star clocks on coffin lids" and a telescope half off the right edge.
  Animations still enter from off the frame; bodies, glows and lines may still bleed off on purpose. Test included.

## 2026-12-19: the rig follows the operator's recipe: every film drawn, any idea, no length or count frame

- Operator, 2026-12-19, the recipe for every video from now on: an original story (any idea, everyday ones included)
  told at the scale of the cosmos; facts stay facts; no media from anywhere, everything drawn; humour, tension and
  reward, provoke the viewer; no frame on length, on upload count, or on what may be drawn or said; the hounds and the
  clinic stay, without refusals for arbitrary parameters; the male voice of the hostile-planets Short (Kokoro
  `am_michael`); that Short is the benchmark. Then: "now, full overhaul of the rig. greenlit."
- **`studio/drawn/` (new): a film is a document, not code.** `spec.py` defines the film as JSON: scenes, and items of
  16 kinds (body, emoji, text, card, row, grid, swarm, particles, shock, line, meter, counter, ring, darken, glow,
  source), each appearing and leaving on a spoken phrase. `clock.py` turns phrases into times from the aligned
  words. `engine.py` draws a frame. `bodies.py` and `kit.py` hold the procedural planets and drawing helpers lifted
  from the hostile-worlds film. `render.py` writes the picture and mixes voice and music. `make.py` checks a document
  before any voice is made (every cue is a phrase of the narration, and every number is proven by its quote), then
  voices, draws, mixes and imports it through the classroom path (`short_9x16` QC, evidence receipt, thumbnail,
  captions). `writer.py` turns an idea into a document with `claude -p` allowed web search and fetch, so the facts
  are real pages it quotes. What fails the check goes back to it with the problems, at most 3 rounds. Its web
  reader summarises pages, so its first quotes drift from the page's words (first real run: 29 problems, nearly all
  QUOTE_NOT_ON_PAGE). Every quote the check cannot find goes back with the page's own closest sentences, read by
  the same fetcher the check uses, to copy from (second run: 17 problems, then 1). The writer's rules now say what
  the check does: every number needs a claim, in digits or in words, and a quoted number is written in digits (the
  prompt had said numbers in words need none; the third round wrote "twelve hundred" and failed 5 times). When no
  round passes, the round with the fewest problems is kept, not the last.
- **`classroom.verify`:** a number that is claimed, but not the way the text shows it, now says why: "shown as a
  lower bound ('over', 'at least'), so its claim needs "over": true", or the reverse. Third writer run: "at least
  1200" stayed NUMBER_UNCLAIMED for two rounds with a correct `{"says": "1200", "fact": …}` claim, because nothing
  told the writer that lower bounds need `over`. The writer's rules and `docs/drawn-films.md` now teach it.
- **`studio/drawn/bodies.py`:** a texture file appears only whole (temp file, then rename; the glow file before the
  colour file). The first coffee build died with `EOFError: No data left in file`: ten frame workers built the same
  new invented body, and one read the file while another was still writing it.
- **`studio/drawn/kit.py`:** every character of drawn text goes to a font that has it: colour emoji, then Segoe UI,
  then Skia's own fallback (`family_of`). The first writer-made film drew "ICE ➜ GAS" with an empty box: U+279C sits
  in a range the code treated as emoji, but neither Segoe UI nor Segoe UI Emoji has it (Segoe UI Symbol does).
  Measured on the redrawn frame. A symbol with no colour glyph is now drawn white.
- **`studio/drawn/clock.py` + `make.check`:** a caption chunk never splits a number phrase (a number and its scale
  word, or "at least / more than / over / above" and its number), not even at a pause. The check now verifies the
  caption chunks the import will draw. The writer's own coffee film passed its check, then failed import because the
  captions drew "That was 13.8" and "billion years ago." apart, so the screen showed numbers nobody claimed.
- **`studio/drawn/render.py` mux:** after the single-pass loudnorm, the delivered file goes through the studio's
  existing `assemble.normalize_loudness` (measured gain, 192 kHz true-peak limiter, kept only under −1.0 dBTP). The
  writer's coffee film came out at −0.6 dBTP (QC_TRUE_PEAK). On a copy of that file: −15.7 LUFS / −0.6 dBTP →
  −14.1 LUFS / −1.3 dBTP, bt709 tags kept, QC clean.
- **`studio/drawn/kit.py` pill:** a label shrinks its type until it fits the frame around its own centre. The
  writer's film drew 'Harvard CfA: "…"' wider than 1080 px and lost the "H"; the ESO quotes touched both edges.
- **Proof, the writer alone:** the third writer run (no hand edit) passed its check in round 2 (10 → 0 problems) and
  built QC_PASSED once the caption and peak fixes were in: 1080×1920, 30 fps, 81.1 s, −14.1 LUFS, −1.1 dBTP, bt709,
  8 facts proven on live pages, 6 numbers claimed. Render `mode_b-coffee-older-than-the-sun-20261219T001814Z` (test
  ledger; built before the label fix).
- **Proof on a writer-made film:** the coffee draft (one claim marked `over` by hand, recorded in the document)
  built QC_PASSED: 98.1 s, −15.8 LUFS, peak −1.4 dBFS, 14 facts proven on live pages, 6 numbers claimed.
  `docs/drawn-films.md` is the vocabulary the writer reads. `studio/drawn/examples/hostile_worlds.json` is the
  benchmark written as a document; its cues and its 10 numbers pass the check.
- **`studio drawn --idea "…"` / `--doc film.json`** (`studio/cli.py`). The document is kept in
  `studio_data/drawn/<channel>/`, and the render waits for the operator's upload.
- **Board:** "🎨 Нарисувай филм" next to the idea box (`POST /api/drawn`, job `drawn` in the render slot, run as its
  own process, so the stop button ends it).
- **Gates (`studio/gate.py`):** length and pacing are advice in every render: DURATION_MODE, NARRATION_LENGTH,
  NARRATION_MEASURED, VISUAL_HOLD, SHOT_TOO_LONG, LADDER_HOLD, LADDER_MOTION_FREEZE, LADDER_TOO_SHORT.
  LOOP_FRAGMENT (the operator's own never-end-mid-sentence rule) still refuses outside a test render. Truth, fit and
  safety are unchanged. The render QC's length cap is YouTube's own Shorts limit (180 s) for every render.
  `ladder.resolve` keeps a ladder's rungs when every problem is advice or a feed guess (it read only feed guesses,
  so moving LADDER_TOO_SHORT to advice made a short ladder lose its rungs; caught by the full suite).
- **Cadence:** mode_b `daily_cap: 0` (new meaning: no cap) and `min_gap_hours: 0`. The original channel keeps 1 / 24 h.
- **Hound:** triage drops only what is no story at all (notices, contests, welcome posts). Science that is not about
  space is no longer dropped.
- **Sources:** mode_b's allowlist adds primary sources for everyday ideas: nih.gov, cdc.gov, usgs.gov, nist.gov,
  si.edu, epa.gov, energy.gov, usda.gov, nps.gov, who.int, britannica.com, nature.com, science.org, ox.ac.uk,
  cam.ac.uk, mit.edu, stanford.edu. Every number is still quoted from its page.
- `classroom.import_film` keeps a drawn film's document (`film.json`) with the render, next to any `*.py` source.
- Not changed: the footage path and its `--generated` (Muapi) fallback are still in the code. The recipe's
  "everything drawn" holds because the board's new button and `studio drawn` draw everything, not because the old
  path was removed.
- Tests: `tests/test_studio_drawn.py` (11), and a board test that the button starts a drawn job beside the hound. The three tests that pinned the 24 h gap and the refusing length rules now
  pin the new rules, plus a test that `daily_cap: 0` is no cap.

## 2026-12-19: a Short drawn in code goes up through the classroom path

- Operator, 2026-12-19: the hostile-worlds Short sat for 10 hours in the picture search (its frame judge,
  qwen3-vl:4b, is a thinking build: 223 tokens and 2.0 s per question against 57 tokens and 0.6 s for qwen3.5:4b,
  measured on the same frame; that judge fix is designed, not applied). "cant u do it as u did the classroom?": the
  Short was drawn entirely in code on the recorded voice instead (session folder `hostile-worlds/`), then "качвай
  видеото private в канала, description, title, thumbnail".
- **`studio/classroom.py`:** QC profiles: `classroom_16x9` (unchanged) and `short_9x16` (1080x1920, 30 fps,
  15-180 s, same loudness, peak and Rec.709 rules). `import_film(profile=..., engine=...)`: an engine that records
  what it drew passes `{"subs", "labels"}` instead of `timeline.py` + `text()` literals; every number in them is
  still checked against its quote. The thumbnail keeps the film's shape (720x1280 for a portrait film); the board's
  "Нова миниатюра" gets that too. The description's credit line comes from the profile ("Every picture is an
  illustration drawn in code by this channel; none is a photograph" for a drawn Short).
- **`studio/publish.py`:** the experiment record calls a drawn Short `picture_format: drawn` with its real length arm
  (78.8 s: `DEEP_70S`), not `classroom`/`LONG`.
- A drawn Short's description ends with the same `#shorts` line every studio Short carries (`_targeted_hashtags`).
  Operator: "Noo, delete it, and upload as short."
- **`publish.delete_upload` (new), `ChannelAPI.delete_video` (new):** the operator deletes an upload: off YouTube,
  and the row becomes `DELETED_BY_OPERATOR`. Found on the way: a video deleted only in YouTube Studio left its row
  as uploaded, and the next sync would read the missing video as `VIDEO_MISSING`, mark it `HAZARD` and halt the
  whole channel. The sync now skips `DELETED_BY_OPERATOR` rows, the topic guards (`_claim_problems`,
  `Ledger.topic_published_or_pending`) treat the topic as free, and a video already gone (YouTube 404) is recorded,
  not raised.
- Live, 2026-12-19: `Vkm9ggaTJfE` (first upload, no `#shorts`) was already deleted in Studio; recorded with
  `already_gone: true`. Re-uploaded private as `F0_FkYr4cn4`: title "Why Aliens Should Fear Earth 🦠", description
  ending `#shorts #space #nasa`, captions, thumbnail "set". The ask comment was refused with 403 (comment permission
  of this channel's login), as before.
- Tests: `tests/test_studio_classroom.py` +5 (the 9x16 profile; a drawn Short uploads private with engine texts, a
  720x1280 thumbnail, the drawn credit, `#shorts` and `DEEP_70S`/`drawn`; an unclaimed number on a drawn Short fails;
  the operator deletes an upload and the topic may go up again; a video already deleted in Studio is recorded).
## 2026-12-19: "Опитай пак" on every failed job, "Приеми всички" in the Room

- Operator, 2026-12-19: "if something fails i should be able to retrigger the process or click "approve all" and
  just send them working"; "Да, направи ги".
- **Retry** (`board.py`): `start` keeps each slot's last job and its arguments (`_last`). A slot whose last job
  raised, or returned `ok: false` without being stopped, shows `can_retry` in the state. `POST /api/job/retry
  {slot}` runs that job again with the same choice and records a `retry` decision. On the page, "Опитай пак" sits
  next to the failed job.
- **Accept all** (`contest.act` `accept_all`): up to three scripts (the rescue's `top`, else the tally's `ranked`)
  go through `_accept_one` (repair if refused, write the script). Those that come out clean are saved
  (`scripts_accepted`), and each that does not is named in plain words (`failed_to_accept`). If none comes out clean,
  the contest stays waiting. On the board it runs as the model job, then the render.
- **Render** (`cli._render_contest_proc`): renders every accepted script in turn and records each in
  `rendered_scripts`. A retry renders only what is left.
- Tests: `test_a_failed_job_can_be_run_again_with_the_same_choice`, `test_accept_all_runs_with_a_model_then_renders`,
  `test_accept_all_saves_every_one_it_can_and_names_the_rest`, `test_accept_all_with_nothing_repaired_keeps_the_contest_waiting`,
  `test_each_accepted_script_renders_and_a_retry_does_only_what_is_left`, `test_accept_all_on_an_older_contest_takes_the_three_best_by_score`
  (contests from before `ranked` was kept are ranked by the peer mean) (each failed first; the render test was
  checked against the old code by stashing it).

## 2026-12-19: "Продължи с този" ran without a model

- Live board: "Поправката не се получи: моделът не отговори ('NoneType' object has no attribute 'complete_json')".
- Cause: the board and `studio contest --act` chose which actions get a model from a list that held only
  `send_back`; accept never needed one until accept learned to repair a refused script.
- `board.contest_action`: accepting a refused script runs as the model job `contest_accept` (`_accept_then_render`:
  the contest's `contest_act` with a model, then the render). A clean script is still accepted at once. `cli.py`
  passes a model to `--act accept` too.
- Test: `test_accepting_a_refused_script_runs_with_a_model_then_renders` (failed first on the old path).

## 2026-12-18: contest, the three best wait for you when none passed; Claude when the council is out of credit

- Operator, 2026-12-18, on a contest whose five scripts all "отпадна" with codes: "ако нещо е отпаднало искам да
  видя трите най-добри кандидата и да потвърдя кой да продължи. изобщо не ме интересува никъв код"; then "само
  когато няма минал през гейтовете"; then, on three pairs dead of "credits balance is too low": "run me claude
  agents then. haiku/opus/sonnet 5.5".
- **`contest.run_contest`:** a refused script is still written (`_run_pair` returns its check). If at least one
  passed, only those are scored, as before (one is now enough: it was "not enough valid scripts" under two). If none
  passed, the refused ones are scored and the contest waits with `rescue: true` and `top` (the three best by the
  tally's `ranked`). Only a script never written drops out.
- **`contest.act` accept:** a script with a refusal is repaired first (`_repair`, one call, the same check, a false
  claim still refuses). Still refused: one plain Bulgarian line ("Не успях да го поправя: ... Избери друг."). The
  send-back path uses the same `_repair`.
- **`contest.plain`:** a refusal as one Bulgarian line, no code. The board shows these in place of the codes
  (`problems` on each script, `reason` on each pair). In a rescue the Room shows only the three, a line saying so,
  and "Продължи с този".
- **`hound.ClaudeStageRunner` / `default_runner`:** `claude -p` with the model picked by the prompt's STAGE: ballots
  on `claude-haiku-5-5`, attack, repair and lead on `claude-opus-5-5`, the rest on `claude-sonnet-5-5`. A council call
  that fails on quota moves every call to Claude for an hour (`COUNCIL_PAUSE_SEC`); the council's own fallback had
  spent the same exhausted credit three times. Any other council error still raises.
- Measured: each of the three model names answered one real `claude -p` call. Tests: 4 new contest tests, 3 runner
  tests (all failed first); two old tests now follow the new rule
  (`test_with_no_script_written_there_is_no_vote`, `test_an_edit_is_rechecked_and_a_refused_script_is_repaired_when_accepted`).

## 2026-12-18: board, one row per Short and no brown

- Operator, 2026-12-18: "кво е тва кафяво на черен фон. махни всички повтарящи се сесии по всички табове."
- **Repeats** (`board.py`): the "Чака теб" bar above every tab listed every render that passed and was not uploaded,
  so the old versions of an uploaded topic waited forever (Planck 4 times, How Many Earths twice).
  - `inbox`: a render whose topic (`topic_key`) has any upload (held or public) waits for nothing.
  - `renders`: one row per Short, keyed by the title on screen (else the folder minus its UTC stamp, `_topic_of`).
    It keeps the newest version that passed its checks, else the newest.
  - `contest_list`: one row per topic. It keeps the contest waiting for you, else the newest.
- **Colours** (`board/index.html`): the warm palette and the amber tints (#2a2114, #3a2c12, #6b5220) read as brown
  on black. Now a cool neutral dark with a blue accent (`--accbg`, `--accline`); the waiting rows are plain cards
  with an accent edge.
- Measured on the live ledger: waiting rows 8 → 3. Tests: `test_one_row_per_topic_and_an_uploaded_topic_does_not_wait`,
  `test_one_contest_per_topic_and_the_one_waiting_for_you_is_kept` (both failed first).

## 2026-12-18: `studio render --generated`, every shot generated through Muapi

- Operator, 2026-12-18, after a day of planet renders lost in the NASA archive: "пусни ги през muapi Или ги направи ти".
- **`studio render --generated`** (`cli.py`) passes `generate_only=True` to the shot picker. **`footage._pick_shot`**
  then makes every shot a generated picture (`generated_pick`, same frame gate, same badge and upload disclosure)
  and searches the archive only when one cannot be made.
- **`generate.prompt_for(line, subject, variant)`:** `VIEWS` cycles the camera (wide, surface, orbit, low angle) by
  the number of generated shots already in the Short, so two shots of one line are two different pictures, not the
  same cached one.
- Test: `test_generate_only_skips_the_archive_and_varies_the_view` (failed first: the archive was searched).

## 2026-12-18: where the archive has no picture that fits, one is generated

- Operator, 2026-12-18: "как така програмата иска нещо, което не съществува?" ... "просто генерираме добра версия на
  как би изглеждала подобна среда и точка" ... "Да, направи го" (with "synthetic: yes" on upload and an on-screen
  label). Exoplanets have no photographs: the picture search walked dozens of NASA records for lines like "it rains
  glass sideways", settled for shots that missed the line, and QC refused the video (6 x FOOTAGE_NO_MATCH).
- **`studio/generate.py` (new):** one picture per prompt through the operator's Muapi CLI (stdin prompt, `flux-dev`,
  768x1344), cached at `<cache>/generated/<hash>.png` so a re-render never pays twice. Measured: 7 s, $0.015.
  `prompt_for(line, subject)`: photorealistic, plausible, no text, people, logos or spacecraft.
- **`studio/footage.py`:** `_pick_shot` asks `generated_pick` whenever the search ends on a shot off the line, or on
  none at all. The generated picture passes the same frame gate (safety, fit, subject); only a match replaces the
  archive shot, which is then free again. It is recorded in the ledger's assets (source "generated", model, prompt).
  `SHOT_BUDGET_SEC` 240 -> 60: with a generated picture as the stand-in, the search no longer needs 4 minutes.
- **On screen:** `media.render_image_segment(..., badge=)` draws "ARTIST'S IMPRESSION" at the band's top left;
  `cli.py` passes it for generated shots only (NASA stills stay unlabelled, as before).
- **Upload:** `publish.has_generated(receipt)` sets `containsSyntheticMedia` (YouTube's altered-or-synthetic
  disclosure); the description names generated shots on their own line, out of the NASA footage credit.
- Not done: the "pick by shape" idea. The 59% sharp-coverage failure was one 6519x6258 NASA image (PIA00255); every
  image shape measures 62.5%. The low reading likely comes from the noise test pattern averaging out when such a
  large image is scaled down 6x, not from a blurry picture. Not measured on the real frame.
- **Opt-in:** `_pick_shot(..., generate_missing=False)`; only the render (`cli.py` picture loop) passes True. The first
  full-suite run after this change ERRORED 3 tests: `NoAssetTwice.test_nothing_unused_left_fails_instead_of_reusing`
  reached a real Muapi generation (balance $8.453 -> $8.438, one picture) and two tests' fake picks had no `fit`. A
  test can no longer spend credit.
- Tests: `tests/test_studio_generated_shot.py` (8; all failed before the change: no module `studio.generate`, and the
  opt-in test called `generate` once before `generate_missing` existed).

## 2026-12-18: a clip that cannot win costs one frame, not every frame

- Operator, 2026-12-18 ("Да, спри ги"): the male "hostile worlds" render took 107 min, 102 of them picture search,
  and still failed QC (6 shots NO MATCH, sharp coverage 0.59). Measured split: 623 model questions at ~7 s (70%) and
  2,365 remote frames at ~1 s (30%); 13 of 28 shots spent over 200 s. Cause: once a beat held a fallback, every further
  candidate was still judged on every frame (one per 1.2 s, up to 3 questions each, ~12 per clip) even after its first
  frame missed the line, though only a full match (every frame fits) could replace that fallback.
- **`studio/footage.py` `_frames_ok(..., need_match=False)`:** with `need_match`, the gate returns "no_match" at the
  first frame off the line, without the topic question or the remaining frames. `pick_for_beat` passes
  `need_match=fallback is not None` for SVS clips, NASA videos and NASA images. Without a fallback nothing changes:
  every frame is judged, so a fallback still has to show the subject.
- Tests: `tests/test_studio_need_match.py` (2; the first failed before the change).
## 2026-12-18: the classroom film is on Ghostfaceos (private hold): 2-cVkA8JfYs

- Operator, 2026-12-18: "upload the classroom + title + description + thumbnail"; approved the metadata as shown and
  "Now, private hold". The live checkout was busy with the other session's renders (no merge under a running render),
  so this branch's code ran against the live data with explicit paths (ledger `C:\Users\ochak\creator-tools\
  studio_data\ledger.sqlite3`, renders beside it); nothing in the upload path reads `config.DATA`.
- Import: render `mode_b-zoom-out-classroom-20261218T204349Z`, QC_PASSED, 15 claims proven by 11 NASA facts; thumbnail
  identical to the approved one (sha256 c1571c61…). Preview: no problems, 2101 units, 5892 left.
- Upload: video `2-cVkA8JfYs`, private, PRIVATE_HOLD (cadence skipped: hold + force), captions attached.
- Refused by YouTube (403): the custom thumbnail, "The authenticated user doesn't have permissions to upload and set
  custom video thumbnails." (retried once to read the full message; the token has youtube.force-ssl, so it is the
  channel's own permission, not the scope); and the ask comment ("insufficient permissions"; not retried).
- Checked safe for the live code that has not merged this branch: its sweep reads only PRIVATE_SOAKING rows; its
  experiments report skips the unknown length arm "LONG".

## 2026-12-18: the board's Ask Studio tab: a pasted note becomes a fix of the live title, a wish for the writers, or nothing

- Operator, 2026-12-18: "искам да има таб ASK STUDIO където аз всяко видео да мога да въвеждам коментарите на аск
  студио и да задействам нужните корекции". Phase 6 of 6.
- **`studio/ask_studio.py`** (new): table `ask_studio_notes` (open, writers, fixed, rejected, closed). A note needs a
  video of this channel. `check_fix`: title 1-100, description up to 5000, no `<` `>` (YouTube refuses them), no
  `{` `}`, something changed, and every number already in the video's live text or its render's checked script
  (evidence gate v3: numbers are quoted or computed, never typed). `apply_fix`: refused when halted; `verify()`; the
  live snippet is read and must belong to the verified channel; checked again against that live text; then only
  title and description change. Before and after are kept on the note; `channel_archive` takes the new text.
- **`ChannelAPI.update_snippet`** (new, videos.update = 50 units): videos.update replaces the whole snippet, so tags,
  category and languages go back as YouTube has them (`WRITABLE_SNIPPET`); a field left out would be wiped.
- **`contest.run_contest`**: notes sent to the writers join the brief's "Wishes" (honour every line) for every new
  contest until the operator closes them. Checked: a note sent from the board appears there.
- **Board**: `GET /api/askstudio`; `POST /api/askstudio/note`, `/note/<id> {action}`, `/note/<id>/check`,
  `/note/<id>/fix` (job `metadata`, upload slot, ~52 units). Page step 5 · Ask Studio: pick a video, paste the note,
  then per note "Поправи заглавие/описание" (the live text prefilled; "Смени в YouTube" enabled only after a clean
  check, and it asks again), "Към сценаристите", "Отхвърли", "Затвори", "Отвори пак". Checked in the browser on the
  ledger copy: a typed "47" refused with the button disabled, a clean title enables it; nothing sent to YouTube.
- Not changed: publishing, the upload snippet, `build_snippet`, the evidence gates.
- Tests: `tests/test_studio_ask_studio.py` (8 tests; they fail before the change: no module). Related modules: 535
  tests, the same 6 pre-existing failures in `test_studio_ladder_v2` / `test_studio_shorts_v2` and no other.

## 2026-12-18: the board's Statistics tab; a video with no retention numbers is no longer called healthy

- Operator, 2026-12-18: "искам да има таб "статистики" където цялата телеметрия от канала да се дърпа показва и
  анализира". Phase 5 of 6.
- **`Board.stats()`** + `GET /api/stats` (read from the ledger, nothing fetched): one row per video joining what the
  project already computes: the latest snapshot, the diagnosis and its prescription (`telemetry.diagnose_channel`),
  the score (`experiments.channel_report`), views at every pull, the five deepest drops of the last pull with the
  words and shot on screen, the traffic sources; the title from `channel_archive`, else the render's own script.
  The channel total at each pull counts every video with its last known views (measured: pulls covered 5 to 12 of
  the 12 videos, and a plain sum per pull dipped from 5261 to 4617 although views never fall).
- **`POST /api/stats/pull`** ("Дърпай сега"): the same read-only pull as `studio telemetry`, a job in the upload slot.
- **Page**: step 4 · Статистики: tiles (views, public videos, median stayed and viewed, net subscribers), the advice
  for the next script and the next length arm, the channel's views over time (hover shows each pull), a sortable table
  with a views sparkline per video, and per video: the diagnosis in Bulgarian with what to change and what not to,
  views over time, where the views come from, where viewers leave. Every control has a hover description.
- **`telemetry.diagnose_video_behavior`**: a video that passes every check without stayed or viewed numbers is
  `INSUFFICIENT_DATA`, not `HEALTHY_BASELINE`. Every problem check needs those numbers, so missing evidence fell
  through to "healthy". Measured on the channel: all 6 videos called healthy had no retention numbers (642-1274
  views, Analytics not in yet); after: 0 healthy, 13 insufficient data; the 2 next-script directives unchanged.
- **Found while checking**: the stats script declared a second top-level `ST` (and `ARM`), and the browser dropped
  the whole page script while every Python test passed. `tests/test_studio_board.py::PageScriptParses` now parses
  the page script with `node --check` (skipped without node); it fails on a page with the clash.
- Not changed: the pull itself, the scores, the other diagnosis codes and their thresholds.
- Tests: `tests/test_studio_stats.py` (7 tests; the 5 board tests failed before the change, and the missing-retention
  test returned HEALTHY_BASELINE before it), `PageScriptParses` (1). Board, upload-form and stats: 58 OK. Wider run
  (29 modules, 522 tests): 6 fail in `test_studio_ladder_v2` / `test_studio_shorts_v2`, the same 6 on fe066a9 without
  these changes (missing cache and research files in this worktree's data copy).

## 2026-12-18: the board's upload form shows exactly what goes to YouTube and what would stop it, before "Качи"

- Operator, 2026-12-18: "искам да мога да натисна "качи" и видеото да се качва в канала със описание, готино
  заглавие, емот иконки, thumbnail И т.н."; "искам всички методи и бутони да имат ясен descriptor". Phase 4 of 6.
- **`publish.preview`** (new): the snippet an upload would send, the title lint, the publish time, the channel it is
  bound to, the thumbnail and captions it carries, the quota it costs (`UPLOAD_UNITS` = 2101), and every gate that
  would stop it. No API call, nothing written. `publish_render` and `preview` now share `_load` (the render's proofs),
  `_claim_problems` (halt, one row per render, topic, daily cap, min gap: same order, same messages) and `_publish_at`.
- **`publish.operator_surfaces`** (new): the operator's own title, description and question replace the writer's before
  the snippet is built, so they pass the same limits and guard. Only those three fields; a number in them that the
  proven texts never said is refused (`OPERATOR_NUMBER_UNPROVEN`, evidence gate v3: numbers are quoted or computed,
  never typed). The fields and their sha256 are kept in the render's `surfaces_operator.json` and in the upload result.
- **Board**: `POST /api/render/<id>/preview`, `POST /api/render/<id>/thumbnail {text, at}` (a new thumbnail: the chosen
  frame for a classroom film, the title card for a Short; video and proofs untouched), `POST /api/channel/verify` (one
  `channels.list`). `approve_upload` takes the form's fields, `hold`, and `force`, which counts only with `hold`
  (same rule as `studio publish --hold --force`: the rhythm guards what goes public, and a held video never goes public
  by itself). The render view: the form prefilled from the checked script, emoji buttons, title count and the mobile
  first 40 characters, title advice in Bulgarian, each problem in Bulgarian beside its raw reason, the exact text
  YouTube gets, the thumbnail with "Нова миниатюра", "Провери връзката с канала", and "Качи" enabled only when the
  preview passes and the quota covers it. An uploaded render shows its status and a link to YouTube Studio. A refused
  thumbnail is explained in plain words (unverified channel, or a Short). A classroom render shows its measured size,
  frame rate, duration, loudness and peak instead of the Shorts' voice chips.
- Found by the preview on the ledger copy: the classroom film is stopped today by the channel's rhythm (daily cap 7/1,
  next upload allowed 2026-12-19 16:02 UTC); without the hold-only skip the button would have stayed dead.
- Checked in the browser (worktree board, ledger copy, nothing uploaded): the form fills from the script; a typed "47"
  shows only its refusal and keeps "Качи" disabled; with the rhythm skip the remaining checks pass and "Качи" enables.
- Not changed: every publish gate and its order; Shorts snippets. Not built: a custom publish time (the scheduled
  option uses the channel's next peak slot).
- Tests: `tests/test_studio_upload_form.py` (9 tests; all failed before the change). `tests/test_studio_board.py`: the
  fake upload job takes the new arguments.

## 2026-12-18: the classroom path, a finished 16:9 classroom film becomes a render that uploads through the same gates

- Operator, 2026-12-18: "дяволски мн харесвам училищната стая -=> да се качи в канала със описание, thumbnail и т.н.";
  on the evidence gate: "Prove every number (Recommended)"; on scope: "Film now, engine later (Recommended)". Phase 3 of 6.
- **`studio/classroom.py`** (new). `engine_texts` reads what the film shows from the engine that rendered it (the
  timeline's subtitles and every string literal passed to `text()`). `verify` checks every claim: its fact's quote must
  be 1-3 whole sentences of the fetched page (`sources.find_quote`, the Shorts' own matcher) and must say the claimed
  number; a lower bound on screen ("over four years", ">100,000") needs a larger number, or the same number the quote
  also calls a lower bound; a bare "billions" must be the quote's own word; a number that is not a claim needs an
  exemption with a reason; any number on screen with no matching claim fails (`NUMBER_UNCLAIMED`). `qc_problems` is
  the 16:9 profile (1920x1080, 60 fps, 30 s-10 min, -16.5..-11.5 LUFS, true peak <= -1 dBTP, Rec.709 tags, audio).
  `import_film` copies the film and its engine source into a render folder with script.json, captions.srt,
  thumbnail.jpg (a chosen frame, optional words), receipt.json and checkpoint.json, and records `QC_PASSED` only when
  QC and evidence both pass. `build_snippet` writes a long-video description (no `#shorts`): the operator's text, each
  source URL, credits that say the teacher and students are fictional.
- **`publish.publish_render`**: a classroom render is proven by `classroom.evidence_ok` (texts sha included) instead
  of the v3 Shorts receipt and has no expanded.json; every other gate is unchanged (halt, sha of video and script,
  one upload per render, topic, cadence, `verify()`, private). Experiments record it as `classroom` / `LONG`.
  `sweep_channel` accepts the same proof, so a scheduled classroom upload is not held forever.
- **`studio classroom-import`**: `--channel --video --source --claims --topic --thumb-at --thumb-text`; pages are
  fetched with the channel's `source_domains` allowlist.
- Measured on the real film (`zoom-out.mp4`, worktree ledger copy): QC 1920x1080, 60 fps, 153.117 s, -15.6 LUFS,
  -1.1 dBTP, bt709; 15 claims (12 quoted from 11 NASA sentences on 7 pages, 3 exempt with reasons), all proven.
- Not changed: the Shorts evidence gate, `build_snippet` for Shorts, the render pipeline. Not built (operator chose
  later): a general classroom scene engine that writes a new film for any topic, and its path selector in the Room.
- Tests: `tests/test_studio_classroom.py` (12 tests; all failed before the change: the module did not exist).

## 2026-12-18: the Room shows every proposed hook and every retention method, and takes a verdict on each part

- Operator, 2026-12-18: "искам да виждам всички предложени куки, вида им, кога, защо, искам да виждам как е взета
  предвид имплементацията на всички методи за задържане на внимание"; "да приемам отхвърлям на място всеки етап,
  кука, решение, предложение". Phase 2 of 6.
- Bug found and fixed: `contest._check` kept `score["total"]`, a key `craft.combine` never returns, so every
  contest script's craft score was `None` and the methods were never visible. **`contest._craft_record`** now keeps
  the score, verdict, each method line (`check`, `points`, `of`, `measured`, `fix`), the clichés, the fixes and the
  hook audit. Contests from before this change have no lines; the board says so.
- **`studio/board.py` `contest_detail`:** each script also carries its brief slot (opening kind, lens, levers,
  blueprint, act guidance), the critics' attacks, whether it was repaired, its first-draft hook, and when it was
  drafted and checked. New `POST /api/contest/<id>/item` (`item_action`): the operator's take/drop/clear on a hook,
  the title, a line or a method, stored as operator decisions (`contest_item`); `items` in the detail gives the
  latest per part. On "Върни с бележка" the board adds the kept and rejected parts to the operator's note
  (`verdict_note`), so the writers get them.
- **`studio/board/index.html`:** in the Room, under the blind scores: a "Куки" table (who, the hook, the first draft
  if it changed, kind · lens · levers, why from the brief, when, the attacks, the ballots' hook mean and the lead's
  score, words and seconds of the first line, the beat-2 drop risk) and a "Методи за задържане" matrix (each method
  × each script, points of max, what was measured and the fix on hover, clichés). ✓/✗ on each hook, title, line
  and method while the contest waits for the operator.
- Not changed: the contest's own accept, edit, send back and reject; the brief, the writers and the ballots.
- Tests: `tests/test_studio_board.py` (4 new tests, all failed before the change; the view-order test now checks
  `${tally}` before `${scripts}` before the pairs). `tests.test_studio_board` + `tests.test_studio_contest`: 83 OK.

## 2026-12-18: the board shows the work in its order, says what waits for the operator, and can stop a render

- Operator, 2026-12-18: overhaul the board "in terms of usefulness, readability, functionality, USER control and
  Order/flow of operations"; a topic must be easy to understand: "темата, оценката й, с какво е подкрепена, откога е";
  "искам да виждам рендерите, процеса"; "всички методи и бутони да имат ясен descriptor". Phase 1 of 6 (design
  approved the same day).
- Measured on a copy of the live ledger before the change: 123 cards, 23 of them over 60 days old (one from 1998)
  with no age shown anywhere; half of the event log was the hound's `later` notes; a board render ran inside the
  board, so its `[n/5]` and `frame n/N` lines went to the board's console and nothing could stop it.
- **`studio/board/index.html`:** six tabs became three steps in the order of the work (1 Теми → 2 Стая → 3 Рендер),
  each with a line saying what happens there and a count of what waits for the operator; a "Чака теб" list under
  them (a chosen card with no contest, a contest awaiting the operator, a render that passed QC and has no decision).
  Topic cards show the score with its reason, the story's age (green ≤ 14 days, yellow ≤ 60, red older, grey
  undated), the radar score, what supports them (the verified quote, the article with its date, the primary pages),
  why it would spread (each lever named in Bulgarian with a one-line meaning), and the topic's path so far
  (card → contest → render → upload, each a link). Search, sort (score, newest story, newest card, kind) and
  "only fresh" / "only verified" filters. "Към стаята →" chooses the card and opens step 2 with it selected; the
  contest still starts only on "Пусни конкурс". The header shows today's API quota and every running job, with its
  stage, a progress bar and a Stop button when the job is a process. The render step shows the stage checklist with
  times, the thumbnail and a link to the hook X-ray. Every control has a hover description.
- **`studio/board.py`:** `/api/state` adds `inbox`, `quota` and per-card `age_days`, `freshness`, `published_iso`,
  `journey`; the event log leaves out `later` notes (`NOISE_KINDS`). New `POST /api/job/stop` (`Board.stop`):
  kills the process tree a job started and records the stop as an operator decision; a model job has no process and
  is refused with a reason. `Board.shutdown` stops a running render when the board stops. `thumbnail.jpg` and
  `hook_xray.html` are served; the HTML is sent with a sandboxing Content-Security-Policy.
  `QUOTA_PER_DAY = 10_000` is Google's default (shortcut, noted in the code).
- **`studio/proc.py`** (new): `spawn` (own process group, stdout/stderr to `studio_data/board_jobs/`), `progress`
  (the newest `[n/5]` stage and its `frame n/N`), `follow`, `kill_tree` (`taskkill /T /F` on Windows).
- **`studio/cli.py`:** `_render_contest_proc` runs `studio render --channel --script` as a child process for the
  board; `_render_contest` (used by `studio contest --act accept` and `studio auto`) is unchanged.
- **`studio/hound.py`:** `parse_published` (shared by `newest_first` and the board); new cards keep the radar's
  `ras_score`. **`studio/hound_store.py`:** `recent_events(skip_kinds=...)`.
- Not changed: old cards have no radar score (it was never stored); undated combo and sky cards stay "без дата".
- Tests: `tests/test_studio_board.py` (9 new tests, all failed before the change; 1 page test updated to the new
  card layout). Full suite: 862 pass; 6 fail in `test_studio_ladder_v2` and `test_studio_shorts_v2` because this
  fresh worktree lacks git-ignored data (`studio_data/cache`, a research script, the hook font measure); this change
  does not touch those modules.

## 2026-12-18: the first shot no longer fetches 27 frames per clip before the model looks

- Operator, 2026-12-18 ("Да, направи ги"): the "hostile worlds" renders were at beat 2 of 11 after 34 min. The first
  shot alone cost 1,145 s for 3 model questions (1,188 s the day before, the same work): for every candidate clip,
  `opening_start` fetched 9 starts x 3 frames = 27 remote frames one at a time before the frame gate was asked, and 8
  clips in a row were then refused (diagrams with text, people, logos). Those fetches were not in the cost line.
- **`studio/footage.py`:**
  - `pick_for_beat`: an opening clip is first probed by the frame gate at the middle of its usable window; a refused
    clip is skipped unscored (`probe refused ...`). Cost: a clip refused at its middle but clean elsewhere is no longer
    tried as the opening.
  - `opening_start`: its frames are fetched `GRAB_WORKERS` (4) at a time and counted in `STATS["fetched"]`; with
    `cache_dir` (the render's cache) a clip's scores are kept in `opening_scores/`, so a second render of it fetches
    nothing. A candidate whose fetch failed is not remembered.
- Not changed: an empty model answer (`JSONDecodeError`) still counts as a refusal, with no retry.
- Tests: `tests/test_studio_opening_cost.py` (3 tests; all failed before the change).

## 2026-12-18: every Short may end on a question that turns a watcher into a voter

- Operator, 2026-12-18 ("Да, направи го"): a hook that asks where to explore next, but catchy and smart, so a passive
  viewer becomes an active one; a standing strategy for every future Short.
- **`Script.ask`** (`studio/script.py`): a short question with two real next topics. The evidence gate checks it like
  the hook (`studio/evidence.py`; emojis allowed, numbers only in chips); `studio check` measures that it fits the
  hook band (`ASK_TOO_TALL`, ...).
- **On screen** (`studio/assemble.py` `build_ass`, `ASK_SEC` = 4 s): the top banner for the last 4 s of narration.
- **On upload** (`studio/publish.py`): the description's first line, and the channel's first comment
  (`youtube.ChannelAPI.insert_comment`, commentThreads.insert, 50 units). A refused comment is reported
  (`ask_comment_error`) and the upload stands. Pinning the comment stays by hand.
- **Writer rule 9** (`studio/writer.py`): one spoken line in Act 2 that asks the viewer to commit to a pick or a guess a
  later beat settles, and an `ask` that offers two ready choices, never an open "what next?".
- The three "hostile worlds" scripts got a pick line before the "none of them has air" twist, and the ask "Next: iron
  rain or black as coal? 👇" (NASA: WASP-79b's forecast includes iron rain; TrES-2b is less reflective than coal).
- Tests: `tests/test_studio_ask.py` (7 tests; all failed or errored before the change).

## 2026-12-18: a new version of a topic still held private may be uploaded

- Operator, 2026-12-18 ("Да, разреши го"): the magician Zoom Out with the moving opening was refused at upload,
  `TOPIC_ALREADY_UPLOADED`, because its first version (0VRzju8B74c) holds the topic as PRIVATE_HOLD.
- **`studio/publish.py` `publish_render`:** with `force` and `hold` together, earlier uploads of the topic in
  PRIVATE_HOLD no longer refuse it. A topic with any upload in another status (public, scheduled, soaking) stays
  refused, and so does every publish without both flags; `studio auto` never passes `force`.
- Tests: `tests/test_studio_publish.py` (2 tests; the one for the allowed case failed before the change).

## 2026-12-18: a shot's picture search has a time budget

- Operator, 2026-12-18 ("Да, спри го"): the "hostile worlds" render ran 3.5 h and reached beat 5 of 11. One shot of
  beat 4 ('Venus surface') took 5,315 s: 728 model questions, 3,032 frames fetched, 23 search passes. When nothing fit
  the line, the picker walked every other query of the Short, each record's frames judged by the model, before it
  settled for the safe shot it had already judged in the first minute.
- **`studio/footage.py`:** `_pick_shot` now runs the old cascade (`_cascade`) inside a budget. Past
  `SHOT_BUDGET_SEC` (240 s), with a safe shot of its own already judged (kept by `pick_for_beat` in `reserve`), it
  stops and uses that shot (logged `out of time ... NO MATCH for the line`). With no safe shot at all, the search ends
  at `SHOT_HARD_CAP_SEC` (1,800 s; the slowest good shot of that render took 1,188 s). `pick_for_beat(stop=...)` stops
  judging frames mid-search when the budget runs out.
- Tests: `tests/test_studio_shot_budget.py` (3 tests, all failed before the change).

## 2026-12-18: a ladder may open moving; a caption line stays until the next one

- Operator, 2026-12-18 ("Да, направи я"), on the magician Zoom Out (0VRzju8B74c, private): the first 10 s showed a
  still Earth while the voice set up the trick, and "COPPERFIELD?" was on screen for 0.1 s.
- **`ladder.opening: "drift"`** (`studio/script.py`, `studio/ladder.py` `Step.drift`, `Timeline.drift`,
  `Painter`): the camera opens on rung 1 at `DRIFT_CLOSE` (0.55) of its width and pulls back at a steady pace
  (`"lin"` move) until rung 1's number is spoken, landing on its usual framing. Too little time before that number is
  `LADDER_NO_ROOM_FOR_DRIFT`. Ladders without it keep a byte-identical timeline.
- **Caption hold** (`studio/assemble.py` `build_ass`, `CAPTION_HOLD_SEC` = 0.8): a caption line's last word stays on
  screen until the next line starts, for at most 0.8 s after the word's end. The forced aligner had ended
  "Copperfield?" at 2.72 s while the next line began at 3.46 s. For every render.
- Tests: `tests/test_studio_drift_and_caption_hold.py` (4 tests; 3 failed before the change, the 4th guards the old
  timeline).

## 2026-12-18: a recorded voice take, facts said in the take's own words

- Operator, 2026-12-18 ("Да, направи ги"): render the magician Zoom Out with his ElevenLabs take 15.1 as recorded.
  Three things stopped it: the render could only synthesize, the take says four facts in other words than the NASA
  quote ("11 times wider", "1.3 million Earths to fill it", ...), and "Houdini"/"Copperfield" had no cited page.
- **`voice_take`** (`studio/script.py`, `studio/cli.py` `_voice_step`): a script may name a recorded narration; the
  render converts it to `vo.wav` as it is (no synthesis, no dead-air cut, no voice cache) and still measures its
  length and voice audit. A missing file is the problem `VOICE_TAKE_MISSING`, not a crash. It also writes
  `narration.txt` (the script's words), which the captions align the take to; the first test render died without it.
- **`{p:<fact id>|<words>}`** (`studio/evidence.py` `paraphrase_problems`, `PH_RE`, `facts_used`): a fact in the
  narrator's own words. Every number in it (digits or a number word) must stand in the fact's page quote; a modifier
  the quote puts right before a number ('approximately', 'than', 'up to') must come with it; every other word must
  be a dictionary word or a word of a cited page. Refusals: `PARAPHRASE_NUMBER_NOT_IN_QUOTE`,
  `PARAPHRASE_DROPS_MODIFIER`, `PARAPHRASE_WORD_UNKNOWN`. It counts as using its fact. For every script.
- **Sources** (`studio/channels.yaml`, mode_b): `culturenow.org` (Houdini's elephant, 1918) and `gothamist.com`
  (Copperfield's Statue of Liberty). loc.gov and guinnessworldrecords.com were tried first: loc.gov answers 403 or
  hides its text in a `main_menu` container the extractor drops as chrome; Guinness writes its record sentence
  straight into a `<div>`, which the extractor never reads. Letting a bare `<div>` open a block was tried and
  measured on all 284 stored pages: no old block changed, but 1,789 blocks appeared on 249 pages, among them page
  chrome ("Share Details Last Updated ..."). That would make chrome quotable everywhere, so it was not kept.
- Tests: `tests/test_studio_paraphrase_take.py` (8 tests; all failed before the change).

## 2026-12-18: `studio check` counts the pictures each footage query can find

- A test render of the "hostile worlds" male version spent 2 h on 4 of 11 beats: 'Venera 13' had 0 cleared NASA
  records and 'HD 189733b' 2, so the render downloaded and frame-judged 264 refused candidates from neighbouring
  queries (people, Greenland, partner art). Nothing before the render looked at whether pictures exist.
- **`studio check`** (`studio/footage.py` `picture_supply`, `scarcity_advice`; called in `cli.cmd_check`): for each
  footage query, counts the records whose rights metadata clears (the render's own `assess_nasa_record` /
  `assess_svs_record`, no download, no frame check). Fewer than 4 → advice `PICTURES_SCARCE:footage '<q>':<n> ...`;
  a failed search → `PICTURES_NOT_MEASURED` (never a guess). Advice only, never a refusal.
- Measured on the three planet scripts: it named every slow query ('Venera 13' 0, 'HD 189733b' 2, 'Venera surface'
  2, 'astronaut Earth' 3, 'super Earth illustration' 1, 'bacteria microscope' 2). They were swapped for queries with
  25-35 cleared records ('Venus surface', 'hot Jupiter', 'astronaut spacewalk Earth', 'super Earth', 'microbes');
  the check then shows none.
- Test: `tests/test_studio_picture_supply.py` (4 tests, failed before the change).

## 2026-12-18: a script may name its narrator; a quote may start lower-cased before a comma

- Operator, 2026-12-18 ("hostile worlds" contest): a 90 s female version and a 75 s male version, ready without
  waiting for his decisions.
- **Voice per script** (`studio/script.py` `voice`, `studio/cli.py` `script_voice`): a script may set `"voice"`
  (e.g. `af_heart`); without it the channel voice speaks, as before. Both the voice step and its log line use it.
  Test: `tests/test_studio_script_voice.py` (failed before, passes now).
- **Gate fix** (`studio/evidence.py` `_locate`): a chip may lower-case the quote's first word when that word is
  followed by punctuation (`{q|dark, cold, ...}` from "Dark, cold, ..."). Before, the token `Dark,` was not
  letters-only, so the span was refused (SPAN_NOT_IN_QUOTE), and two contest pairs had to reword. Names with digits
  still keep their case. Tests: `SpanCase.test_first_word_followed_by_a_comma_may_be_lower_cased` (red→green),
  `test_a_name_with_digits_still_keeps_its_case`.
- Render scripts: `studio_data/scripts/mode_b/2026-12-18-hostile-worlds-{75s-male,90s-female-ranked,90s-female-tour}.json`
  (contest winners C, B and third D). Picture queries with no NASA result were swapped for ones that have results:
  Kepler-78b → "lava planet", the glass-rain beat → "HD 189733b".

## 2026-12-18: packaging: playful titles, thumbnails, emojis, music with a mood

- Operator, 2026-12-18: keep our voiced 65–74 s template; take the recipe from big channels, not their content.
  Titles that provoke curiosity, short familiar words, a little slang, emojis, no dashes; a thumbnail; music.
  Design: `docs/superpowers/specs/2026-12-18-packaging-title-thumbnail-music-design.md` (approved).
- **Titles** (`studio/publish.py` `lint_title`, `studio/writer.py`): new advice, never a refusal: `dash`, `no_emoji`,
  `too_many_emoji` (more than 2), `long_words` (12+ letters). "insane" and "crazy" left the vague-words list (slang
  is wanted). The writer prompt gets a TITLE rule. Measured: `lint_title("This crazy star is lying to you 💀")` is ok.
- **Emojis** (`studio/evidence.py` `is_emoji`, `EMOJI_KINDS`): allowed in the title, the hook text and the
  description; still refused (`FREE_CHAR`) in spoken lines, labels, cards, marks and tags (the voice would read
  them). Ruling: the design said "no emoji in text libass draws until it has an emoji font"; measured, libass draws
  them as white glyphs, not empty boxes, so the hook text may carry them (white). Colour is only in the thumbnail.
- **Thumbnail** (`studio/thumbnail.py`, new): every render writes `thumbnail.jpg` (1080×1920 JPEG, under 2 MB) from
  the clean picture (`video_noaudio.mp4`, no burned hook or captions) with the title on it, emojis in colour,
  drawn by the headless Chrome hyperframes already downloads; nothing in the bottom fifth (YouTube's overlay).
  A failure is recorded in the receipt (`thumbnail`), never fatal. `publish` sends it with `thumbnails.set`
  (50 units) after the upload; a refusal is logged as `thumbnail_error` and the upload stands.
  `studio thumbnail --render <id> [--title ...] [--upload]` remakes it without a re-render and can send it to the
  video already uploaded. Whether YouTube takes a custom thumbnail for our Shorts is not measured yet.
- **Music with a mood** (`studio/script.py`, `studio/audio.py`, `studio/mixer.py`, `studio/cli.py`):
  - a script may set `music_mood`: `cosmic`, `mystery`, `tension` or `wonder` (the writer is told to pick one);
    none = the channel's mood; a mood with no bed falls back to the channel's, with advice in the log.
  - a bed may serve a second mood (`also:` in `music_library.yaml`). Ruling: no new beds were synthesized; the pack
    already had "Cosmic Tension Pulse" and "Cosmic Wonder Drift", which now also answer `tension` and `wonder` and
    stay in `cosmic` (the cosmic rotation keeps its 4 beds). Real music still comes only from the YouTube Audio
    Library, added by the operator.
  - the lift: the bed rises 6 dB before the first word and in gaps of 0.6 s or more (150 ms fades), before the
    duck, so under the voice nothing changes. Measured on the wall render's voice and bed: under the voice
    −35.7 → −35.7 dB, in pauses −32.3 → −30.8 dB (6 lifted gaps, 4.2 s).
- Tests: `tests/test_studio_thumbnail.py`, `tests/test_studio_music_mood.py` (new); new cases in
  `test_studio_evidence_v3.py` (E1–E4), `test_studio_upgrades.py`, `test_studio_publish.py`,
  `test_studio_writer_rules.py`. Each was seen failing first.

## 2026-12-18: silent Shorts (`"silent": true`): no voice, a count, music and on-screen text

- Operator, 2026-12-18, after "Earth Fits 50 Moons Inside" (20.4M views, 23 s, no voice, a counter and music).
- **A script can be silent** (`studio/script.py`). The narration is still synthesized, but only as the clock the
  pictures run on. It is never heard.
  - `mixer.master_mix(mute_voice=True)`: the voice keeps its length but is silent, so it neither sounds nor ducks
    the bed. Measured: voice-to-mix correlation −0.0007 on the silent render, 0.93 on a normal one.
  - `studio render`: no spoken-word captions, no caption track (`captions.srt` is not written, so `publish` uploads
    none), the voice entry is marked `muted`, and the receipt says `"silent": true`.
  - Checks that only make sense for a heard voice are skipped for a silent Short: the voice's pace and presence,
    silent words, caption parity and gaps, and `HOOK_SPEECH_MASKED`.
  - **The count runs through all the still time before its number** (`ladder.build_timeline(long_count=True)`).
    The first silent render showed why: a 1.6 s count and the Sun standing still for about 7 s over unheard words.
- **`--test` also lets a ladder of 2 jumps through** (`LADDER_TOO_SHORT` is a format guess). Found on the first
  silent render: `ladder.resolve` dropped every rung when any problem was listed, so the render fell back to
  footage. A ladder whose only problems are format guesses now keeps its rungs.
- First test script: `studio_data/scripts/mode_b/2026-12-18-silent-earths-fill-the-sun.json` (4 rungs, the NASA
  quotes of the Zoom Out Short). Render `mode_b-silent-earths-fill-the-sun-20261218T031242Z`: QC passed, 23.1 s,
  −14.1 LUFS; the count ran 1.6 s (fixed above).
- Not done: the count's tick sound is still 1.6 s long, so a longer count plays it only at its end. The music is
  the channel's library bed, not a trending sound (that is added by hand in YouTube, if at all).
- Tests: `tests/test_studio_silent.py` (4, each seen failing first). `tests/test_studio_ladder.py`'s wiring test
  now looks for the call without its closing bracket.

## 2026-12-18: `--test`: a test render may break our guesses about the feed

- **New flag `--test` on `studio check` and `studio render`** (`studio/gate.py`, `studio/cli.py`, `studio/qc.py`).
  - Operator, 2026-12-18: rules that are only our guess about what the feed's sieve rewards must not stop a test, so
    the guess itself can be tested on YouTube.
  - `gate.FEED_GUESS_CODES`: DURATION_MODE, LOOP_FRAGMENT, NARRATION_LENGTH, NARRATION_MEASURED, VISUAL_HOLD,
    SHOT_TOO_LONG, LADDER_HOLD, LADDER_MOTION_FREEZE. With `--test` each becomes advice marked `TEST_BYPASS:`.
  - QC's length limit becomes YouTube's own (180 s, `qc.SHORTS_PLATFORM_MAX_SEC`).
  - Still refused: truth (quotes, sources, figures), the expansion guard, flash safety, captions and voice that do
    not match the words, text off screen or overlapping, footage that does not match the words, broken files.
  - The receipt records `"test": {"bypassed": [...]}`, so a test render is always marked.
  - `main`'s parser is now `build_parser()` so the flags can be tested.
- **Measured:** the 2026-12-14 Zoom Out script, refused today with DURATION_MODE and LOOP_FRAGMENT, passes
  `studio check --test` (exit 0; both codes listed as `TEST_BYPASS`).
- Tests: `tests/test_studio_taste_advice.py` (+3). The two gate tests fail with the old `split()` (re-proved by reverting it); the parser test was not run red.

## 2026-12-17: scale ladder v2 (Planck length → largest structures), in progress

Plan: `docs/superpowers/plans/2026-12-17-scale-ladder-v2.md`. Spec: `docs/superpowers/specs/2026-12-17-scale-ladder-v2-design.md`.
Regression guard: `tests/fixtures/ladder_v2/baseline.json` (taken from the unchanged `studio/ladder.py` at HEAD) holds
the shipped zoom-out and voyager-1-light-day-wall scenes, timelines and cues. Every task must leave them identical.

- **Figures in scientific notation and physical units** (`studio/ladder.py`).
  - `parse_figure` reads quotes such as "1.6 × 10^-35 meters", "1.6 x 10-35 m", "1.6 × 10⁻³⁵ meters" and the U+2212
    minus. `Figure.number` keeps the quoted text for display.
  - New `UNIT_KM` turns m, cm, mm, µm, nm, fm, inch, foot, yard, mile, AU (IAU 2012), light-year and parsec into km.
    These are definitions, not per-video values.
  - A unit in the table needs no ruler rung; a ruler that `defines` the same unit still wins. So old ladders size
    exactly as before (baseline identical).
  - `test_a_unit_no_ruler_defined_is_refused` now uses a unit outside the table (furlongs).
  - Tests: `tests/test_studio_ladder_v2.py` (7 new). Ladder, v2 and hf suites: 74 OK.
- **Rung and Ladder model** (`studio/script.py`).
  - New rung kind `structure` (a length drawn as an arc or wall). New `draw` values: `grid` (the Planck card) and the
    silhouettes in `SILHOUETTES` (ant, dog, baby, adult, elephant, truck, whale, ship).
  - `Ladder.rungs` max 20 (was 12); `Script.facts` max 24 (was 16).
  - `Ladder.opening: "dive"`: the camera pushes in through a drawn atom onto rung 1, which must be the grid card with an
    `on` word.
  - `Rung.inset`: a NASA id shown during a structure's or galaxy's story; refused on other kinds.
  - Ladder, v2, hf, publish and evidence suites: 148 OK; baseline identical.
- **Shown, not spoken** (`studio/ladder.py: resolve`, `studio/evidence.py: facts_used`).
  - A rung whose figure the voice never says, but which has an `on` word, is shown only. The zoom lands on the first
    `on` word after the rung above, and the figure appears on screen there (`Step.shown_only`).
  - The figure must still be a verbatim piece of the fetched quote.
  - A figure that is spoken out of order keeps the old errors. A missing `on` keeps `LADDER_FIGURE_NOT_SPOKEN`.
  - `facts_used` counts every rung's fact, so a shown-only rung does not trip `FACT_UNUSED`.
  - Ladder, v2, evidence and hf suites: 120 OK; baseline identical.
- **The multiplier chip** (`studio/ladder.py: multiplier_label`, `Timeline.mults`).
  - Each size rung (body, structure, galaxy) after the first carries the ratio to the size rung before it. The ratio
    text is always shown: ×2, ×40, ×420 THOUSAND, ×3.3 BILLION, ×20 ZEROES.
  - A smaller reaction tag sits beside it: CANNOT FIT from 1e6, MAKES NO SENSE from 1e12, NOT ENOUGH ZEROES from
    1e18 (ethics round 8).
  - There is no chip into the rung after the grid card (operator O1(a)).
  - A ladder that uses any v2 feature (`v2_features`) shows the chip instead of the magnitude row (operator Q2), and a
    ladder note plays at each new word stage.
  - A smaller size rung after a larger one is `LADDER_NOT_BIGGER`, never a chip.
  - Old timelines are byte-identical: an empty `mults` key is dropped from the timeline JSON.
- **16 jumps, structures after the galaxy, and the sound pack** (`studio/sfxsynth.py`, `studio/ladder.py`).
  - `LADDER_STEPS` is 16 (was 8). New build-ups are appended for steps 9–16: (1.1, 1.1, 1.2, 1.3, 1.6, 2.2, 2.6,
    3.2) s, short for the quick climb and growing for the giants. The pentatonic notes continue one more octave.
  - Steps 1–8 are byte-identical. `studio audio-pack --build` only added 16 entries to `music_library.yaml`, and every
    new sound peaks at -3 dBFS.
  - A galaxy may be followed only by `structure` rungs. A body after a galaxy, or a mass figure on a structure, is
    refused.
  - Not built: riser length by time available (spec D3). A pack sound cannot be trimmed, so the short new risers
    cover the quick climb instead.
  - `tests/test_studio_ladder_v2.py: test_old_ladders_identical` holds the regression guard. Ladder, v2, hf and audio
    suites: 131 OK.
- **deep_70s with a ladder:** a test proves validation adds no problem when a ladder joins a deep_70s script. Nothing
  refused the pair, so no code changed; render-level conflicts are measured on the test render.
- **One Sources line per page** (`studio/evidence.py: source_lines`).
  - Facts quoting the same page share one line: `- "quote 1" / "quote 2" URL`. A page with one quote gives the same
    line as before.
  - Renders already made keep their stored lines.
  - The golden test now expects one line for its two same-page facts.
  - A description over 4900 bytes is still refused (`DESCRIPTION_TOO_LONG`), never cut.
- **From the Planck length to a structure in one plane** (`studio/ladder.py`, `studio/hf.py`, `scene.js`).
  - **One axis that keeps its digits:** a v2 ladder lines up from its smallest rung at x = 0 and grows right, so a
    Planck cell and a galaxy share one km axis. With the old layout a proton next to the Sun divided by zero. Old
    ladders keep the old layout; their scene is byte-identical.
  - **The dive:** `opening: dive` starts on an atom drawing (about 0.1 nm, ILLUSTRATION) and pushes in to the Planck
    grid on rung 1's `on` word (`Timeline.dive`).
  - **What is drawn:** only the rung shown and its neighbours. The grid card is graph paper with Planck-length cells,
    structures are thin arcs, and the multiplier chip shows the ratio large and the reaction tag beside it.
  - **Silhouettes:** 8 in `studio/hf/film/silhouettes/` (see `LICENSE.md`), downloaded on the operator's yes. Seven are
    CC0 from Openclipart and PhyloPic. The truck pick was refused on sight (an orange box and a maker-style grille), so
    the channel drew one.
  - Each silhouette's longest side is its quoted figure, and all of them stand on one ground line. The description
    credits them ("Silhouettes (public domain, CC0): Ant (Openclipart)"); "drawn by this channel" no longer covers them.
  - **Text and numbers:** Arial Black has no ⁻ ⁰ ⁶ ⁹, so a power of ten is drawn as small raised digits. The scale bar
    below 1 km reads in metres.
  - **Small sizes in the film:** `hf._plain` no longer rounds a km size to 0, which used to break log10 in the film.
  - **The CPU painter refuses v2 ladders** with `LADDER_PAINTER_V2:<feature>`; only hyperframes draws them.
  - Tests: ladder, v2, hf, publish, audio and evidence suites: 215 OK.
- **Ladder v2: bridges, a galaxy map, a real script** (operator review of the test render, 2026-12-18).
  - **The galaxy map.** A structure's story now draws its galaxies as dots that gather over the whole story, so the
    wall shows as the place where they crowd. The drawn arc dims as the dots arrive. The tag reads
    "ILLUSTRATION: EACH DOT A GALAXY". The dots use their own random stream, so nothing else in the frame moves.
  - **`draw: cloud`.** A group or supercluster (structures only) is drawn as dots without an arc.
  - **The Planck card.** It is now one soft glowing cell instead of a lattice, which read as "space is pixels".
  - **The ship.** It is a container ship drawn by the channel; the cargo vessel in the fact is one. It replaces the
    Openclipart drillship.
  - **`LADDER_JUMP`.** `studio check` names every rung over 1000 times the rung before it as advice (taste), never
    a refusal. Rendering sees nothing new.
  - **Figures with a glued unit.** A figure written "0.5mm" now reads like "0.5 mm".
  - **The real script.** `studio_data/scripts/mode_b/2026-12-18-planck-length-to-sloan-great-wall.json` has 17
    rungs, says who Planck was and that space-time foam is a prediction, and passes `check --voice` (68.09 s).
    Local Group was dropped: 18 whole-sentence sources overran the 4,900-byte description.
- **Sky hound: topic cards from real SDSS objects** (`studio/sky_hound.py`, `studio/sky_queries.yaml`,
  `studio sky-hound`). Approved by the operator 2026-12-18. Design:
  `docs/superpowers/specs/2026-12-18-sky-hound-sdss-design.md`.
  - The hound runs the questions in `sky_queries.yaml` through SkyServer DR18 SQL. Each new object becomes a hound
    card (`kind: "sky"`) carrying:
    - its SQL row (numbers never come from the model);
    - a real SDSS cutout in `studio_data/sky_hound/` (CC BY 4.0 credit);
    - its SkyServer page.
    Every card says "unconfirmed" until a writer finds a page that names the object.
  - `sdss.org` was added to mode_b `source_domains`.
  - Measured on the live archive:
    - the extremes of raw automatic fits are mostly errors. The "fastest stars" were brown dwarfs with a wrong fit,
      and the z≈7 "quasars" sat together in one patch of sky.
    - Queries are therefore marked `voted` (Galaxy Zoo, classified by eye) or `pipeline`. A pipeline card carries a
      fitting-error risk.
    - Galaxy Zoo "don't know" turned out to find camera glare around bright stars. That query was removed, and its 2
      cards were rejected.
  - First run: 6 queries gave 8 cards, 2 rejected after looking at the pictures. The cutout scale went from 0.4 to
    0.2 arcsec/px, because the mergers were too small in the frame. Tests: `tests/test_studio_sky_hound.py` (6). Full
    suite: 827 OK.
- **Channel tags on every upload** (operator, 2026-12-18).
  - The new `channels.yaml` field `tags` (at most 5) adds tags to every upload's own tags. For mode_b these are
    `authentic` and `unique`.
  - They always make YouTube's 15-tag cut: the script's own tags are trimmed first. A tag the script already has, in
    any case, is not added twice.
  - Test: `test_channel_tags_ride_on_every_upload`.
  - The first five Shorts of 2026-12-18 were uploaded with `--hold --force`: the wall, Titan, felt planets, Carrington
    and the solar superstorm.
  - The atom-sized black hole was refused by the publish guard (`ExpansionGuard`). One of its source quotes was arXiv
    HTML math read twice, as glyphs and as its LaTeX (`10^{17}`), so the source line carried braces.
    - The reader itself was already fixed earlier the same day ("Truth gate: a power of ten can be quoted"). Today's
      `check` refuses both stale quotes with `QUOTE_NOT_ON_PAGE`.
    - The render was older than that fix, and `publish` trusts the proof taken at render time. Only the brace guard
      stopped it. The second stale quote ("∼\simday-long") has no braces and would have been published.
    - Fixed for this video: both quotes are re-copied as today's reader prints them (`f_dm`, `f_glow`). `check`
      passes.
    - The new render (013714Z) failed QC: `VISUAL_HOLD` (5.83 s, limit 4.8 s) and `FOOTAGE_NO_MATCH` on three clips.
      It was not uploaded. Why the 2026-12-17 render passed and this one did not is not investigated yet.
    - Recheck of the five uploaded renders with `studio recheck`:
      - the wall and felt planets: ok;
      - Titan and Carrington: `EXPANSION_CHANGED`, but only in how source lines are grouped (quotes from one page now
        share a line); the truth is unchanged;
      - the solar superstorm: `NARRATION_LENGTH` (77.9 s, longer than the 72.2 s limit, a format rule).
      - None of their published descriptions holds LaTeX, braces or "∼".
    - Still open: `publish` does not re-run today's gate on an older render. That is a design question for the
      operator.
- **Ladder v2: a real galaxy map and the way home** (operator, 2026-12-18; spec
  `docs/superpowers/specs/2026-12-18-ladder-real-map-and-return-design.md`).
  - **A structure rung can be drawn from a real galaxy map (`map: "sdss_equatorial"`).**
    - The map holds the SDSS DR17 galaxies of the equatorial slice where the Sloan Great Wall was found (Gott et al.
      2005). The operator downloaded it by hand, because SkyServer forbids automated fetching.
    - It is reduced by `scripts/reduce_sdss_slice.py` to 19,705 points, keeping all 7,183 in the wall's window from
      the paper (8.7h–13.7h, 215–370 Mpc, H0 = 71).
    - The dots appear nearest first, with "SDSS DATA: EACH DOT A REAL GALAXY" on screen, and YOU ARE HERE at the
      wedge's tip.
  - **A mapped rung stands where the data puts it.**
    - The side-by-side line-up had put the wall about 494 Mpc away; the paper's median is 310 Mpc. A mapped wall now
      stands at the data's median distance.
    - A mapped cloud (Laniakea) is the real galaxies within its radius of us.
    - An unknown map name is refused (`LADDER_MAP_UNKNOWN`).
  - **The map is credited, not claimed.**
    - Its credit line goes in the description's footer from the render receipt, like the silhouettes. The gate's
      description budget counts it.
    - A mapped structure is no longer listed as "drawn by this channel".
  - **`home_on`: the way home.**
    - On that spoken word the camera turns back to YOU ARE HERE, then descends through the whole ladder to the first
      frame, so the loop closes on the hook. It replaces "And the ladder does not end", which connected to nothing.
    - A home word not spoken after the top, or with too little time left, is refused (`LADDER_HOME_WORD`).
    - Without the field, the 0.5 s snap back is unchanged, and old timelines stay byte-identical.
  - **`home_stops`: the way down stops where the voice names it.**
    - The first render spoke "a star, a world, atoms" over empty sky: one smooth zoom through 55 decades passes each
      rung in a blink.
    - Each stop is a rung the camera lands on at its spoken word. Stops must get smaller and be spoken in order
      (`LADDER_HOME_STOP`).
    - The second render showed the stop rungs were not drawn, because only rungs near the way up were. The way home
      now draws the stop just reached and the next one.
    - The top's map stays and flies apart as the camera falls through it. The top's numbers leave when the turn begins.
    - After the last stop, only what the first frame drew remains. The last stop fades over 0.6 s, so the final frame
      is the opening picture.
  - **Final review fixes** (fresh reviewer, 2026-12-18):
    - `home_on` no longer hides earlier timeline problems such as `LADDER_NO_ROOM_FOR_ZOOM`.
    - A stop on a star or ruler rung is refused instead of crashing the render.
    - `home_on` without stops closes the loop on a ladder that has no dive.
    - The home word is not matched inside the top rung's own figure.
    - A top-rung story picture leaves when the camera turns home.
- **Ladder v2: what the first renders of the real script showed** (QC, 2026-12-18; each fix has a test that failed
  first).
  - **Flash safety (WCAG).** A body that enters big during a short zoom is itself a rise and a fall in brightness. With
    the arrival flash right after it, QC counted 4–5 flashes a second; the limit is 3.
    - A full flash now comes only after a zoom of 1 s or more, at least 1.2 s after the last full one.
    - Every other hit flashes softly, under the 10 % swing the rule counts, on both renderers. Every hit still shakes.
  - **The galaxy map** was too small for QC's 192-px look (and for a phone), so it measured a 19.5 s still picture.
    - The dots are now bigger and more numerous.
    - Late in the story the wall's own galaxies turn gold and grow, when the voice says they crowd into a wall.
    - The hold measured 8.5 s, under the 9 s limit.
  - **Labels.**
    - "YOU ARE HERE" stays whole on screen.
    - A structure is named only while its middle is in frame.
    - A cloud's name leaves with its moment (it had sat on "YOU ARE HERE").
  - **The Planck cell** is violet, because gold read as a Sun.
  - **The voice word audit** (`studio/qc.py`).
    - The forced aligner gives a word it cannot place a 20 ms span at the edge of a pause. The audit measured that
      empty slice and called three spoken words silent.
    - Free recognition of the same clips hears all three words.
    - A span under 60 ms is now measured over the room the word can take, from the word before to the word after.
      A word dropped into true silence is still caught.
  - **Not fixed: `check --voice` never builds the ladder timeline.** It measures the voice but does not build the
    timeline, so `LADDER_NO_ROOM_FOR_ZOOM` showed only at render.
- **A quoted radius is no longer drawn as a width** (`studio/script.py`, `studio/ladder.py`).
  - **The cause.** A body rung drew its quoted figure as a width even when the quote called it a radius, so the
    body came out half size. Found on the test render's proton.
  - **New field `Rung.measure`.** With `measure: radius` the figure is drawn twice as wide.
  - **Two new refusals.** `LADDER_RADIUS_AS_WIDTH` refuses a quote that says "radius" when the rung lacks the field.
    `LADDER_RADIUS_UNQUOTED` refuses the field when the quote does not say "radius".
  - **A sweep of 50 ladder scripts found 3 with the same fault:**
    - **The voyager light-day wall.** It drew the Moon at half size (1,740 km is its radius). Only that is why Pluto
      could follow it as "bigger": with the true Moon, the ladder refuses the order. The script is the operator's and
      is not changed here; it is now refused until fixed.
    - **The black-hole test script.** It drew Sgr A*'s horizon radius (12.5 million km) as a width. The video made
      from it is public (Mjy5srr9pWQ); nothing was done to the upload.
    - **The pulsar test script.** The same Sgr A* error.
  - The two test scripts now carry `measure: radius`. The unchanged-geometry tests keep the shipped ladder
    byte-identical and pin the voyager refusal.
  - Tests: ladder, v2, hf and publish suites, 161 OK.
- **Ladder v2: fixes from the first test render** (`studio/ladder.py`).
  - The render was `mode_b-scale-ladder-v2-planck-to-great-wall-test-20261217T223157Z`, a throwaway that will not be
    uploaded. Its frames showed five defects, all now fixed:
    - **The multiplier chip ran on its own clock.** It turned on arrival, while the figure waited for its spoken number,
      so for 6.5 s the screen read "MILKY WAY ×15 THOUSAND". The chip now turns with its rung's figure.
    - **The scale bar printed code.** It read "10^-36"; the power is now drawn as raised digits, the same way as the
      number above it.
    - **The scale bar counted trillions of km.** A v2 ladder has no ruler, so the bar read "10,000,000,000 TRILLION KM".
      It now counts in light-years above one.
    - **The first rung's label came too early.** It appeared during the dive, before its grid was visible; it now
      waits for the landing.
    - **A tiny galaxy carried a tag.** A galaxy only a few pixels wide had an ILLUSTRATION tag that sat on top of YOU
      ARE HERE; it no longer gets one.
  - QC still fails `LADDER_HOLD` (22.5 s from 45 s). Slow drift alone does not carry a long story; what fills that tail
    is the operator's call.
  - The description is 2,696 bytes. The voyager check is identical to the one taken before Task 1, and the full suite
    passed: 772 OK.
- **Truth gate: a power of ten can be quoted** (`studio/sources.py`, `studio/ladder.py`).
  - Approved by the operator on 2026-12-18. Before this, no page could supply a figure like 10⁻³⁵:
    - every `<sup>` was fenced and refused;
    - arXiv formulas were read twice, the rendered math plus its hidden LaTeX ("1.62×10−351.62…").
  - A superscript or subscript holding only a signed whole number is now written as the reader sees it (10⁻³³, H₂).
    Any other script stays fenced and refused.
  - MathML's hidden `<annotation>` is dropped, and an `<msup>`/`<msub>` script follows the same rule.
  - Measured on live pages:
    - arXiv 2501.07614 now reads "1.62×10⁻³⁵ m";
    - NED reads "around 10⁻³³ cm";
    - arXiv 2606.02700v2 reads "(10¹⁷–10²³ g)" where it used to read "101710^{17}–1023 g…".
  - `parse_figure` reads a bare power ("10⁻³³ cm", "10^-33 cm"). Only a superscript or caret makes a power, so "1035 m"
    stays 1035.
  - **Consequence:** the untracked atom/black-hole script quoted that garbled text in 2 facts (f_dm, f_glow). They are
    now refused and must be copied again.
  - Tests: evidence and ladder suites 191 OK, extractor-dependent suites 77 OK.
- **Story time on the giants** (`studio/ladder.py`, `hf.py`, `scene.js`).
  - A long gap between a giant's arrival and the next zoom was never refused; a test now pins it.
  - A structure or galaxy rung's `inset` (NASA id) is fetched through the same rights gate as a body's photo. It is
    shown whole in a framed box (lower right) from the arrival until the next zoom, and credited in Footage.
  - `MAX_HOLD_SEC` stays 9 s. Whether a 10 s story passes is measured on the test render.
- **The video specialist** (`~/.claude/agents/video-specialist.md`).
  - A new clinic agent for editing rhythm, pacing, motion and attention, legibility, visual hierarchy and single-plane
    continuity.
  - It judges frames, contact sheets and the timeline JSON. Advice only, read-only; every claim is tagged literature or
    house heuristic.
  - `sync_memory.py` now mirrors its journal (`journal-video-specialist.md`); clinic memory has 95 records.

## 2026-12-17: clinic: an evidence hound, all seven specialists, and scientific bases

Before this change, the clinic's three doctors searched only the open web, so popular articles and studies weighed the
same. Nobody checked whether a cited paper was real, retracted or contradicted. Four specialists already existed but
sat unused: neurobiology, social psychology, the scientific auditor and the ethics reviewer.

The operator connected four connectors: PubMed, Scite, SciSpace and Wiley Scholar Gateway. They chose to split the
work by role (variant C). Spec: `docs/superpowers/specs/2026-12-17-clinic-evidence-hound-design.md`. Plan:
`docs/superpowers/plans/2026-12-17-clinic-evidence-hound.md`.

What changed:

- **The five domain specialists search the scientific bases.** These are perception, cognition, behaviour,
  neurobiology and social psychology. Each one has PubMed, Scite, SciSpace and Wiley, plus the open web.
- **Two gates check their work.**
  - The scientific auditor runs on every cited claim. It checks the paper through Scite and PubMed and gives a verdict:
    holds, weak, false or unverifiable.
  - The ethics reviewer runs on anything that aims to move a viewer. It has no search tools on purpose.
- **A new evidence hound.** It lives in `~/.claude/agents/evidence-hound.md`. It builds a resource map and evidence
  packs, and only proposes: it installs nothing.
- **One rule for all eight.** Each must name the bases it actually queried. It must say "connector not loaded" rather
  than fall back to the open web without saying so, and say when it did not see a paper's full text.
- **All eight have memory.** `studio_data/research/clinic/tools/sync_memory.py` now writes 8 journals instead of 3.

Measured on 2026-12-17:

- **The first round ran on stale descriptions.** The agents read their old tool lists, which the session had loaded
  before my edits. All three domain agents tested said "connector not loaded" honestly; none bluffed.
- **A probe showed the connectors do reach subagents.** A general-purpose agent got PubMed PMID 8979828.
- **After the descriptions reloaded:**
  - perception found Rockwell 1996 (DOI 10.1007/BF01727001) through PubMed;
  - neurobiology found Parmentier 2014 (PMID 24363092) through PubMed;
  - the hound proposed Praat (GPL-3) and found a Scite-indexed validation paper (10.3906/sag-0909-290);
  - the ethics reviewer refused a PubMed search it cannot do and invented no PMID.
- **The auditor checked Rockwell 1996 through Scite.**
  - The paper is real and has no retraction.
  - Scite counts 0 supporting, 0 contrasting and 1 mentioning, out of 7 citing papers.
  - Verdict: **weak**. It is one study with N=120 and two speakers, and it was never replicated. The claim also leaves
    out a cost the paper reports: the speaker seemed less kind.
- `sync_memory.py` writes 8 journals; the 44 memories are unchanged.

Not measured:

- Whether a connector's id prefix (`mcp__5a9355aa-…`) survives a reconnect. If it changes, the agents say "connector
  not loaded" until their tool lists are updated.
First real run, the same day, on the operator's go:

- **Retro-audit of the 44 rulings.**
  - 37 rest only on the clinic's own measurements. 7 cite external research, 16 claims in all.
  - 8 claims hold and 8 are weak; none is false. All 8 cited papers are real.
  - The weak ones lean on a paper that shows a nearby effect, not the rule. Example: "stake within 2 s" cites a study on
    quick impressions from "hello".
  - The trust rule's n≈10 ρ≥0.5 threshold lets noise in.
  - Report: `studio_data/research/clinic/audits/2026-12-17-retro-audit.md`.
- **The resource map.**
  - It has about 37 resources across 6 categories, 4 resources rejected with reasons, and a top 5 for sound.
  - The auditor's gate gave REVISE. All 46 DOIs are real and none is retracted, but:
    - one claim was false: OpenAlex needs a free account;
    - three licences were understated: openSMILE, the NISQA weights and SOMOS are probable blockers for a monetised
      channel;
    - five preprint labels were out of date;
    - the top 5 ranked meters ahead of an ear-based criterion.
  - Its 12 corrections are applied in `studio_data/research/clinic/resources/RESOURCE-MAP.md`.
  - The threshold for a meter to leave log-only is now: a 95% CI lower bound of ρ above 0, plus the same sign in a
    second batch.
- Clinic memory went from 44 to 56 records.
- **Round 7: the five specialists re-read the last three scripts with the bases** (orion-moons-A, sh2-A2, atlas-A2).
  - Both gates ran on their findings.
  - **Ethics:** sh2-A2 and atlas-A2 PASS. orion-moons-A gets REVISE before voicing:
    - "transit" and "the dips" leave the listener unsure what crossed what;
    - "a young Jupiter" drops "suspected";
    - the transit animation has no illustration label.
  - **Auditor:** all 43 DOIs are real. Of 30 items, 11 hold, 14 are weak, and 1 is false as applied: the dust caveat is
    the CfA narrator's, not the team's.
  - **A defect in my own summary file:** it dropped the specialists' [house heuristic] tags. From now on the tag column is
    carried into every summary.
  - **Three old house rules were overturned by the specialists themselves:** the ρ≥0.5 threshold, "stake within 2 s",
    and "at most 2 st / 3 dB between beats".
  - **Two defects in score_take** were reported: onset stress comes from pitch declination, and tail words are invented
    by the recognizer. Neither is fixed yet.
  - Findings and gates: `studio_data/research/clinic-2026-12-17/06-rereading-findings.md`. Memory: 86 records.
- **Round-7 truth fixes applied to `orion-moons-A.json`**, on the operator's "Да, нанеси ги":
  - **A bridge after the twist:** "A moon crossing such a planet would dim its glow." Before it, "transit" meant only a
    planet crossing its star.
  - **"the dips" → "the dimming".** The dips were never introduced to the listener.
  - **The last line keeps the source's hedge:** "a suspected young giant planet may be wearing its first moons". It
    used to say "a young Jupiter".
  - **The footage cue over f_caught is now "James Webb Space Telescope"**, not "exoplanet transit animation". The
    animation shows a planet crossing a star, not moons. NASA footage has no illustration label: `CLIP_BADGE` exists only
    for the operator's own clips.
  - **The dust caveat stays unattributed.** On the CfA page it is the narrator's, not the team's.
  - **Gate:** `studio check --voice` passes: ok, estimate 71.5 s (allowed 63.0-72.2 s), local voice 69.84 s. The
    margin is only 0.7 s, so an ElevenLabs take may run long.
  - The version before the fixes is kept in the session scratchpad.
- **Round 8, the first 12 seconds** (operator's principles plus four Studio retention exports).
  - **Retention exports:** in all four curves the steepest early drop sits at the hook → beat 2 seam, 3.5–5.5 s. The
    familiar-object zoom-out ladder ends at 97% absolute retention. File:
    `studio_data/research/clinic-2026-12-17/07-retention-four-curves.md`.
  - **Five specialists** read the reference transcripts, the curves and the operator's principles. All five converged on
    one opening: one continuous move, the turn placed on the drop point, numbers shown rather than spoken, and an
    accelerating climb from about 12 s.
  - **Auditor:** 16/16 DOIs are real; 8 hold, 7 are weak, 1 is contested. Three truth items:
    - "every planet fits between Earth and the Moon" is false on NASA's equatorial diameters;
    - the atom line is sourced (SEP, AIP);
    - the Planck line is sourced but disputed.
  - **Ethics:** REVISE.
    - "Subconsciously" is dropped as a goal.
    - "Everyone thinks" is a STOP.
    - The multiplier words go beside the real ratio and never replace it.
  - **Results:** written into `docs/superpowers/specs/2026-12-17-scale-ladder-v2-design.md`. Findings:
    `studio_data/research/clinic-2026-12-17/09-opening-findings.md`. Clinic memory: 93 records. No code changed.
- **One paid ElevenLabs take of the fixed orion-moons-A**, on the operator's "да пусни го".
  - **Settings:** voice Brian, `eleven_flash_v2_5`, speed 1.05, the same as the last ElevenLabs render.
  - **How it ran:** a one-off runner in the session scratchpad swapped the channel's voice in memory only.
    `channels.yaml` still says kokoro. A free dry check passed first (68.3 s estimate), so no money was spent on a take
    the gate would refuse.
  - **Result:** `studio check --voice` ok, 65.27 s, 171 wpm, silence 17.1%, voice audit passed. Cache key
    98dac034abf008d7ca604f2e963d15f5. No retry.
  - **score_take:**
    - The stray pauses around "jewel" from the kokoro take are gone.
    - The new bridge line is spoken as its own sentence, S11, 27.8-30.8 s.
    - **The tail-invention defect is now measured:** four invented sentences at 65.0-65.2 s ("…all over the countries",
      "thank you"), and `tail_ignored` is empty, so the tail filter missed them. Not fixed yet.
  - **To render with this take,** the channel or the render must use the same engine settings. Otherwise the cache key
    differs and kokoro is voiced again. Not done.

## 2026-12-17: telemetry: "pending" names whose lag it is, and when rows are due

- Why (operator): YouTube Studio showed ~70% stayed-to-watch on the pulsar Short at 763 views while
  `studio telemetry --retention` said `PENDING_ANALYTICS`, and I reported "the curve is not ready" as a fact about the
  video. The status is the Analytics API's daily lag (the two newest public videos had no row; older ones had data),
  not the video's state; Studio reads a faster pipeline.
- Change: each video in the telemetry output carries `pending_reason` ("no views yet", or the Analytics API has no row
  yet and Studio may already show it) and `analytics_expected_after` (publishedAt + `ANALYTICS_LAG_DAYS`, the existing
  2-day constant). The status code and the ledger snapshot are unchanged, so the board, experiments and ideas read
  the same data.
- Measured: test extended RED (`KeyError: 'pending_reason'`) → GREEN; telemetry, board, experiments, ideas,
  retention_gates: 61 tests OK. Live run: pulsar `yyxzFXY7Mu4` expected after 2026-12-18T19:19:33Z; held uploads say
  "no views yet".

## 2026-12-17: clinic: a written score of how a take sounds (`score_take.py`)

- Why (operator): "Никой в клиниката не може да чуе звук." The doctors read text only and judged takes on length,
  heard words and pauses. The score writes the sound down so they can read it.
- `studio_data/research/clinic/tools/score_take.py <key_or_wav> <script.json>`: per sentence the pitch range
  (semitones), how it ends (↓ ↑ →) and FLAT when < 2 st; per word STRESS in capitals (>= 1.5 dB or 1.5 st above the
  sentence) and `‖0.42` for a pause after it. Writes nothing in the studio.
- Sentence ends come from the script, aligned to the heard words: the recognizer's punctuation is inconsistent
  (sh2-A2 heard with no full stops). Pauses use measure_take's rule for words stretched over silence. Words heard after
  the last script sentence ("Thank you.", "We'll be right back.") are recognizer noise and are listed, not scored.
- Measured: `--selftest` pitch within 0.3 st on 90/120/200 Hz tones; on real takes median 116–118 Hz (am_michael),
  0–4 octave errors per take. Unvalidated: it describes the sound; it is evidence only after it predicts the
  operator's ear ratings.

## 2026-12-17: fact pages: a box that *has* a sidebar is not a sidebar

- Why: the CfA news page about the Orion exomoons gave the gate 2 blocks (a date and "News Release"). The whole
  article sits in `<div class="gutter-lock gutter-lock--has-sidebar">`, and the chrome rule matched "sidebar" in it.
  Same class as 2026-12-04 (`has-header-image` on `<body>` dropped a NASA page); that fix exempted page-level tags,
  so it treated the symptom and the rule kept firing on inner boxes.
- Change: `studio/sources.py` `_role_words` drops `has-X` words (whole word or a `--has-X` modifier) before the
  chrome rule reads class/id/role. A real `class="sidebar"` is still dropped.
- Not bumped: `EXTRACTOR_VERSION` stays `blocks-1`. The change only adds blocks, so every quote found before is still
  found, and a bump would turn every stored render's re-check into `EXTRACTOR_CHANGED`.
- Measured: CfA page 2 → 37 blocks; sh2-A2, atlas-A2, europa-A, glint-A, bepicolombo-A still pass `check`.
  Test `test_container_that_has_a_sidebar_is_not_itself_chrome` RED → GREEN; evidence_v3 + publish + factcheck:
  76 tests OK.

## 2026-12-17: `studio publish --hold`: upload private and keep it private

- Why (operator): "upload to channel + private + description", then chose "only private" over the channel's
  scheduled publish. The studio could not say that: mode_b uploads got a `publishAt` (YouTube makes them public on
  its own), and any other private upload was `PRIVATE_SOAKING`, which `sweep` makes public after `soak_hours`.
- Change: `publish_render(..., hold=True)` / `studio publish --hold` sends no `publishAt` and records the upload as
  `PRIVATE_HOLD`. `sweep` only selects `PRIVATE_SOAKING`, so it never touches a held upload. If the operator makes it
  public in YouTube Studio, `sync --apply` reconciles it to `PUBLIC_MANUAL` (as it already did for soaking uploads).
  Cadence (daily cap, min gap) and duplicate-topic checks count held uploads like any other.
- Tests: `test_hold_uploads_private_unscheduled_and_sweep_never_publishes_it`,
  `test_held_upload_made_public_by_hand_reconciles_to_public_manual` (both failed first). Publish, sync, audit,
  retention and bible test modules: 74 tests OK.

## 2026-12-17: Truth gate: two false refusals fixed ('May' the verb; quotes that start with a plural)

- Title Case capitalises the modal verb, so the title "This Comet … May Be Older Than the Sun" was refused as a
  free date (`FREE_DATE: 'May'`). 'May' and 'March' now count as the month only in a date context: after
  in/by/since/until/of/from/before/after/during/early/late/mid/last/next/this, or next to a day number. "…by May."
  (test W3) and "By April" (A8) still fail; new test H7 passes "The Corona May Be Hotter Than You Think".
- A quote may start lower-case when its first word is an ordinary word. The span finder checked that against the
  bare word list, while the free-text check also accepts a word's forms, so "electrons…" (from "Electrons in the
  surrounding space…") was refused as not in the quote. Both now use `known_word`. New test `SpanCase`.
- A quoted clause may end at a comma that sits inside the closing quote mark (`…isotopic ratios,” explains X`), the
  way press releases write a speaker's clause. Before, a comma counted as a clause end only when a space followed it,
  so a speaker's mid-sentence clause could never be quoted (3 refusals in one night's scripts). A comma inside a
  number ("1,000") is still not a clause end. Tests `SpanCase` (both cases). Reported by the clinic's behavioural
  scientist, reproduced before the fix.
- Measured: tests/test_studio_evidence_v3 OK; all 11 test modules touching the gate, 157 tests OK. Recheck of
  6 clinic scripts: the 'May' and 'electrons' refusals are gone; the real date "9 December 2026" is still refused.

## 2026-12-17: A beat can use the operator's own clip (`clip`)

- Operator: their ElevenLabs clips beat the NASA search on the places where it was weakest (render
  20261217T013941Z: a disk under "could kill a star", an X-ray cluster under "to the stellar core", a grainy sky
  that breaks the loop's picture). A footage beat may now name `"clip": "<path to a vertical video>"`. The render
  shows that file from the beat's start for as long as it lasts; past its end, the beat's footage query takes over
  as before. `clip` needs `footage` next to it, and the file must exist when the script loads.
- The clip passes the same frame gate as NASA footage (logo, face, person, text, blank, unwanted hardware): a frame
  that fails stops the render at stage `clip` with `CLIP_REFUSED:<file>@<sec>: <flags>`. A landscape clip is
  refused (the badge needs full frame). Fit to the line is shown on the sheet (`fit`), never a refusal: taste is
  the operator's. The shot carries an `ILLUSTRATION` badge: these are made pictures of an event no one has seen.
- Tests: `tests/test_studio_clip.py` (field, missing file, needs footage, safe pick with badge, past the end, gate
  refusal names the flags, landscape refused).

## 2026-12-17: A card contest writes only from the card's own page; scripts first; hover text everywhere

- Operator: the black hole card's contest wrote four scripts about Icarus (a lensed star), not the black hole.
  Cause: a card with no verified source page fell back to an open search by its topic name, and the contest wrote
  about whatever it found. Measured on all 10 past card contests: 7 of 7 that used the card's own verified page
  stayed on the card; 0 of 3 open searches did (Pa 30 → a white dwarf, black hole → a neutron star, then Icarus).
  A card contest now uses only the card's own verified pages; with none it stops at once, status `failed`, note
  `NO_CARD_SOURCE` ("dig it or reject it"), before any model call. A contest with a plain topic and no card still
  searches. Test: `test_a_card_without_a_verified_page_stops_at_the_brief_instead_of_searching_by_name`.
- Operator: the four scripts and their "Приемам" buttons sat under the event log and the brief. The contest view
  now shows scores and scripts right under the header; pairs, log and brief follow. Test: `ContestViewOrder`.
- Operator: "make sure every single button/method function has a clear descriptor on hover." All 29 buttons,
  selects, text boxes and clickable rows and marks in the board have a `title` saying what they do and what
  follows (e.g. accept: "записва се и започва рендерът; качването остава твой бутон"; disabled accept says why).
  Test: `HoverText` fails on any control without one.

## 2026-12-17: Stop a running contest; the contest list says which card ran

- Operator: "i should be able to STOP a конкурс not only deny it." A running contest now shows "Спри конкурса" in
  the board. It sets a stop request (`contest.request_stop`); the contest checks it before every model call and
  between stages, so the call in flight finishes and no new one starts. The contest ends with status `stopped`
  ("спрян"), note "stopped by the operator". The stop travels as `ContestStopped(BaseException)`, so the
  `except Exception` that drops one failed pair or ballot cannot swallow it. Only a running contest can be
  stopped (else 409). Tests: `StopTests` ×2 (contest), the board stop route.
- Operator: "the names of the candidates do not really tell what candidate is being ran." Each contest in the
  board list is now titled by its card's one-line angle (topic key for a contest with no card), with the start
  time and the topic key under it (`Board.contest_list`). Test: the list carries each card's line.

## 2026-12-17: Only the operator starts a contest

- Operator: "no Конкурси can run unless i started it." `studio auto` used to start a contest on the best hound card
  whenever none was running or waiting. It now never starts one: it renders a contest the operator accepted, skips
  while one runs or waits, and otherwise reports `skipped: no_contest` with "start one in the board". Contests start
  only from the board's button or `studio contest`. Tests: the auto-step tests rewritten (4 OK).

## 2026-12-17: Board sections stay as you left them

- Operator (screen recording): "бриф" closed again a second after he opened it. Every 2-second refresh rebuilt the
  contest view, and every collapsible section came back in its default state ("какво става" always open while a
  contest runs, the rest closed). The page now remembers each section's open or closed state from the operator's own
  click and puts it back after every redraw, for every section on the page (`restoreOpen` in `board/index.html`).
  Checked live on a running contest: "бриф" opened and "какво става" closed both stayed so across three refreshes.
  No restart needed: the board reads the page from disk on every load. Tests: 1 more (`KeepSectionsOpen`).

## 2026-12-17: Loop-ending experiment (spec `docs/superpowers/specs/2026-12-17-loop-ending-experiment-design.md`)

Operator: "направи опита ... как започва и как свършва трябва да е перфектно логично изречение, провокиращо от край до
край"; approach "Да, редуване". Consecutive mode_b Shorts alternate a LOOP ending (the last clause + line 1 read as one
sentence) and a CLOSED ending (today's rule).

- **Arm and seam (Task 1).** `channels.yaml` mode_b: `ending_experiment: {enabled: true, since: 2026-12-17}`.
  `Script.ending_arm` is `loop`, `closed` or unset. `ending.choose_arm` counts the arms of scripts written since the
  start: fewer wins, a tie goes opposite to the latest, the first is loop, an override wins. `ending.seam` joins the
  last clause and line 1 ("Because…" + "This is everything you have ever known." = "Because this is everything you
  have ever known."). `ending.fit_slot` turns a question or command opening into a statement for a loop Short.
  Experiment off: every function returns None or leaves the slot alone. Tests: `tests/test_studio_ending.py` (14).
- **The gate (Task 2).** A loop script (`ending_arm="loop"`) is checked by `script.loop_tail_problems`: it must end on
  an open clause ("..." or "…") of at most 8 words (`LOOP_TAIL`). Every other script, closed or with no arm, is still
  refused by `LOOP_FRAGMENT` when it ends mid-sentence. Tests: 4 more in `test_studio_ending.py`.
- **The seam judge (Task 3).** `ending.judge_seam` asks the checker (Claude, chosen by the caller with
  `factcheck.checker_for`) one question about the seam and returns problems that block: `LOOP_SEAM_STANDALONE` (line 1
  does not work alone), `LOOP_SEAM_GRAMMAR`, `LOOP_SEAM_LOGIC` (the clause does not lead into line 1) and
  `LOOP_SEAM_UNSUPPORTED` (the link is not supported by the facts or physics). Provocative (0-10) and "strong line 1"
  are advice only. Any error, or an answer without the four verdicts, blocks nothing and records the error.
  `ending.doc_with_seam` adds the seam as one more line for the existing fact check. Tests: 6 more.
- **Writing and checking (Task 4).** The callers choose the arm (`cli._ending_arm` for `studio contest`, `studio auto`
  and `studio write`); the library default stays the closed ending, so other callers and old contests behave as
  before. A contest stores `ending_arm` and `ending_override` on its row. For a loop arm: the writer prompt swaps the
  final-beat rule for the loop rule with the Zoom Out example (`writer.LOOP_ENDING_RULE`); a question or command
  opening becomes a statement; the attack, ballot and lead prompts read the seam aloud as one sentence; every draft
  carries `ending_arm`, so the gate checks `LOOP_TAIL`; the fact check reads the seam as one more line and the seam
  judge runs next to it. Pairs are refused by its problems; on the operator's own edit and send-back they are
  warnings, like `CLAIM_FALSE`. The accepted script keeps `ending_arm`. The craft score gives a loop that leads into
  line 1 the 3 points a closed echo gets (before, the 70-point craft gate would have leaned against every loop
  script). Tests: `LoopContestTests` (5), `LoopWritersRoom` (1), craft (1); impacted modules 131 OK.
- **No dead tail (Task 5).** Render QC refuses a loop Short whose video runs more than 0.25 s past the voice
  (`LOOP_DEAD_TAIL`, `qc.dead_tail_problems`): silence there breaks the seam into line 1. The voice length is
  `work/vo.wav`, already trimmed to a 0.14 s tail. Closed Shorts are not checked. The look of the last frame against
  the first (`qc.loop_seam_check`) stays advice. Tests: 2 more; the 13 modules that use QC: 240 OK.
- **Board (Task 6).** Next to "Пусни конкурс" a select: "край: автоматично / превъртане / цяло изречение".
  Automatic lets the experiment choose; a choice is stored as an override (`ending_override`). Any other value is
  refused with 400. The header shows "опит с края: N превъртане / M цяло изречение готови" while the experiment is
  on. A loop contest shows its arm, each script's seam sentence, the judge's provocative score and reason, "първата
  реплика е слаба" as advice, and "шевът не е проверен" when the judge did not run. A loop contest that ended with no
  valid scripts says to reject it and pick "цяло изречение" next time. Checked on the live board: the select has the
  three options, the header reads "0 превъртане / 0 цяло изречение", an old contest without an arm still renders.
  Tests: 3 more in `test_studio_board.py` (24 OK).
- **Measuring (Task 7).** Upload writes `ending_arm` into the experiment row's `meta_json`. `studio telemetry`
  pulls each loop-experiment video's first 7 days once, after the week has settled (7 days plus 2 for YouTube's late
  numbers), and stores it as `meta_json.first_week` (`Ledger.merge_experiment_meta` keeps the other keys):
  average view % (all devices and phone only, so TVs that loop by themselves are left out), stayed-to-watch %,
  Shorts-feed views on days 1-3, subscribers and shares per 1,000 views (`telemetry.first_week`;
  shares added because a loop can lift average view % through replays without viewers liking it more). If YouTube refuses the
  device split, the phone number is empty with a note. `studio report` now has `ending_experiment`: per arm the
  count, every value and the median, plus how many videos are still waiting for their week, and the note that 3 per
  arm shows only a large difference (`experiments.ending_report`). Not run against the live channel yet: no video
  with an ending arm exists. Tests: 6 more; ending, telemetry, publish, experiments, audit fixes: 92 OK.
- **Review fixes (fresh reviewer of the whole experiment).**
  - The writers room (`studio write`, and `studio auto` when it falls back to it) still told its critic to deduct
    for "a last line that is not a complete sentence", its polish step banned fragments, and the council's ear judge
    vetoed broken grammar. A loop script lost points and could be refused below 80 for its "Because…", so the
    experiment was not "all else equal" on that path. One note, `ending.LOOP_NOTE` ("the ONE allowed fragment"), now
    goes into the writer rule, the critic, both polish steps and the council's ear seat for a loop script only.
  - The dead-tail check could never fail: the video's length is the voice's own length, so "video minus voice" was
    always 0. It now measures the silence at the seam itself: the voice's lead-in plus its tail
    (`voice.edge_silence`). That was about 0.29 s (0.15 lead-in + 0.14 tail), over the 0.25 s limit, so a loop
    Short's voice tail is now cut to 0.08 s (`voice.trim_trailing_silence`, `LOOP_SEAM_TAIL_SEC`): 0.23 s at the seam.
  - The first-week pull asked for `engagedViews` in the same call as views, so one refusal would have left every
    video "waiting" forever. It is now a separate, optional call; stayed-to-watch is then empty with a note.
  - "Върни с бележка" read the ending from the current version; after a broken version it wrote a closed ending.
    It now takes the contest's own ending.
  - Tests: 7 more, each seen failing first; full suite 700 OK.
- **Live check (2026-12-17, board, not accepted by me).**
  - Loop contest on the "Pa 30 zombie star" card: 5 of 5 scripts valid, 5 seam checks ran, 0 failed, about 8 minutes.
    Seam sentences, for example: "Each shows our Sun's future, because when our Sun dies, its core lives on as an ember
    about Earth's size." The vote winner (C) had the weakest seam (provocative 4/10, "line 1 is weak").
  - Loop contest on the "atom-sized black hole" card: 4 of 5 valid (one `LOOP_TAIL`: 9 words), about 8 minutes. The
    operator rejected it: the scripts were about neutron stars, not the card's black hole (the card had no verified
    fact; not investigated yet).

## 2026-12-17: A "Копирай" button on every board card

- Operator: "добави copy бутон на всяка карта". Every card, chosen, reserve, rejected or used, has "Копирай".
- It copies the card as plain text: chips on one line, then title, topic and format, first line, scale, proof quote,
  risks and links. Buttons and the score are left out. The button shows "Копирано ✓" for 1.5 s.
- Measured in the browser: 92 buttons on the page; the copied text of the first card starts "хрътка prediction_error
  curiosity_gap awe share_value", then the card's title on its own line.
- Not measured: the real clipboard in the operator's Chrome (the check replaced `navigator.clipboard.writeText`).
- Test: `CardCopy` in `test_studio_board.py`.

## 2026-12-17: "Пусни конкурс" opens the contest it started

- **What the operator saw.** "пуснах конкурс през страницата и нищо не стана". The contest had run (`ct-...233238-79c3fb`,
  3 of 5 valid, winner B) and was waiting.
- **Illness.** The contest row was written inside the job thread. Right after the click, the page asked for the newest
  contest before that row existed. It opened the previous one, on the same card and also "чака теб", so nothing seemed
  to happen.
- **Fix.**
  - `Board.start_contest` writes the row before it replies and returns `contest_id`; the page opens that contest.
  - With no card picked, it takes the chosen card, then the best in the reserve (moved from the job).
  - An unknown card, or no card at all, is refused with its reason, and nothing is written.
  - If another job takes the slot in between, the row is marked failed with the reason; nothing runs.
- **Measured live, without running models.** A start on an unknown card answered `no card hc-none`; contests stayed at
  11 and the hound stayed free. The page loads the new start code (86 cards in the picker, no key banner).
- Not measured: a real click that starts models. The first one you make is the live test.
- Tests: 3 new in `test_studio_board.py` (the new contest exists and is returned before the job finishes; no card
  takes the next card or says there is none; an unknown card says why and frees the hound). Full suite: 652 OK.

## 2026-12-17: The board keeps one link across restarts, and says so when a page has no key

Operator: "Да, направи го".

- **What the operator saw.** "missing or wrong token" on every click in their own Chrome, at `127.0.0.1:8765`
  without `?t=`.
  - The page takes its write key only from the link.
  - The key was new on every `studio board` start and was printed only in the terminal that started it.
  - Every restart made open tabs and history entries useless, and the page did not say why.
- **Fix.**
  - `board.stable_token()` keeps the key in `studio_data/.board_token` (git-ignored). The link stays the same after a
    restart and can be bookmarked. A missing or broken file gets a fresh key.
  - The page shows a plain banner (`#tokenwarn`) when its link has no key, or when the server refuses the key (403),
    instead of an alert on each click.
- **Measured.**
  - The board restarted with the same key: the printed link matches the one before.
  - A write with the key reached the handler (400, empty idea; nothing started). A write without it got 403.
  - In the browser, the banner is shown at `/` and hidden at `/?t=<key>`.
- Tests: 3 new in `test_studio_board.py` (the key survives a restart; a broken file gets a fresh key; the page has
  the banner and the 403 branch). Full suite: 649 OK.

## 2026-12-17: A contest on a card the hound has dug no longer fails at once

- **What the operator saw.** "Пусни конкурс" on "Astronomers just solved a decade-old mystery behind blue cosmic
  flashes" said the hound was busy, while the header showed idle.
  - The busy reply was the card's dig: the board digs every chosen card, which takes 12 s.
  - Each later click started a contest that failed at second 0 with `'str' object has no attribute 'get'`.
  - The list showed it only as a red "спря". There were 4 such failures.
- **Illness.** `hound.dig` stores `dig` as `{"angles": [...], "pages": [...]}`, as the board reads it. The contest's
  `_card_pages` (phase 2) read it as a list of angles. It walked the dict's keys and called `.get` on a string.
  Every dug card, which is every chosen one, failed. The Voyager card worked only because it was never dug.
- **Fix.** `_card_pages` reads `dig["angles"]`. The verified facts of the dug angles now lend their pages to the fact
  pack.
- **Measured on the same card.** Before: failed at 0 s, 4 times. After: `ct-...225704-6954f4` built a brief with 6
  facts and reached "awaiting operator" in 3 min 24 s.
  - 2 of 5 scripts are valid; winner B (audio) has a peer mean of 6.81 and a lead score of 8.
  - Two pairs are out as too short (60.5-60.7 s for 161-165 words). This topic has few numbers, so it reads faster per
    word than the Voyager scripts the budget's pace comes from. Still open.
  - One pair is out on `CLAIM_FALSE`: "It cannot hide this blue flash" implies the flash can be seen by eye.
- Test: `test_a_dug_card_lends_its_verified_pages_to_the_fact_pack` failed with the live error before the fix and
  passes after it. Full suite: 646 OK.

## 2026-12-17: Claude fact-checks every machine-written script; a false claim refuses it, and warns the operator

Operator: "Да, направи го" (blocks the machines, warns the operator) and "Да, на Claude".

- **Illness.** The gate proves every figure and quote, but not what a sentence claims with them. On 2026-12-16 the
  winning contest script said "Earth spins through night and morning before replies return": its cited fact gives
  24 hours one way, so a reply takes 48. Only the lead's taste note caught it.
- **Fix: `studio/factcheck.py`.**
  - A model reads the spoken lines against all the pack's verified facts. It lists false claims: wrong arithmetic,
    including one-way versus round trip; a wrong time, size, distance or order of events; wrong cause and effect.
  - A finding counts only when all three hold:
    - it quotes its beat word for word;
    - it rules the line `"false"`;
    - it names what the line contradicts.
  - The rest are `dropped` or `cleared`. The first live build counted findings whose own reason said "this matches
    f_mech, it is not an error".
  - A counted finding is `CLAIM_FALSE:beat[n].text:'...' | fix: ...`.
- **Where it blocks.**
  - In a contest pair it joins the gate's problems in the one repair; a pair that keeps the claim is out.
  - In `studio write` the repair loop fixes it like a gate problem, and the receipt keeps the result.
  - On the operator's own versions (edit, send back) it is a warning on the board ("невярно?"), not a lock.
  - A failed call blocks nothing; the board shows "фактите не са проверени".
- **The checker is Claude** (`factcheck.checker_for`), whatever model wrote the script. The writer's model checks only
  when there is no Claude CLI.
- **Measured.**

  | Checker on 9 contest scripts | Findings | Real | False alarms | Real ones missed |
  |---|---|---|---|---|
  | Council model, first build | about 40 over 3 runs | | most | |
  | Council model, with `verdict` and `contradicts` | 12 | about 5 | about 7 | 2 |
  | Claude | 4 | 4 | 0 | 2, including the 48-hour reply |

  - Claude also caught an error I had labelled true: past the heliopause the plasma gets denser, not thinner.

  | Contest on the Voyager card | Valid | Note |
  |---|---|---|
  | Run 3, no fact check | 5 of 5 | the winner held the 48-hour error |
  | Run 4, council checker | 2 of 5 | false alarms took out good scripts |
  | Run 5, Claude checker (`ct-...222437-54bf28`, 3 min 7 s) | 3 of 5 | see below |

  - Run 5's two outs:
    - visual: the gate repair rewrote "a bright point" into "our Sun is only a faint speck in a black sky". That is
      false: from Voyager the Sun still outshines a full Moon. A real error, introduced by a repair.
    - audio: "about 38,000 mph, it would barely creep". This is borderline.
  - Winner B (language pair): peer 7.12, lead 7, the highest of the five runs.
- **Known limits.**
  - One Claude pass misses about half the real errors, including the 48-hour mix-up on its first probe. The lead's
    flaw note on the board stays the operator's second net.
  - A claim the one repair introduces cannot be repaired again.
  - A board edit now waits for one Claude call (not measured).
- Tests: 8 new across factcheck, contest, writer and council (`test_studio_factcheck.py`; contest repair and out,
  failed check is not a block, operator warning; writers room repair). Every model double answers `STAGE:FACT_CHECK`
  itself (`checks_facts`), so no test calls the real CLI.

## 2026-12-16: The hook limit is measured on screen, and a script carries only the facts it cites

Operator: "Да, оправи ги". These are the two open items from the entry below.

- **Hook height.**
  - *Illness:* the writer prompt allowed "<= 36 characters", a number written by hand. The screen shows the hook in
    capitals (`evidence.display_quote`). Capitals are wider, so "WHY VOYAGER'S SIGNAL TAKES ALL DAY" (34 characters)
    wrapped to 3 lines and was refused `HOOK_TOO_TALL`.
  - *Fix:* `assemble.hook_capacity(kind)` renders hooks with the same libass path as `hook_problems`. The text is
    built from the channel's own hook words, in capitals as shown on screen. The limit is the shortest text that
    overflows, minus one character, measured on several word runs.
  - The writers now get that number (`writer.hook_chars_for`). For mode_b it is 31 characters today. It costs about
    9 s, cached once per process.
  - A `HOOK_TOO_TALL` refusal now names what fits, measured on the refused hook: "only 'WHY VOYAGER'S SIGNAL TAKES
    ALL' (30 characters) fits the 2 lines".
- **Unused facts.**
  - *Illness:* `_assemble_script_doc` attached every pack fact (7) to every script. The gate refuses any fact the
    script does not quote (`FACT_UNUSED`: it would publish as a source out of context). Its fix, "or delete it",
    was out of the writer's hands.
  - *Fix:* the assembled script keeps only the facts it cites. The gate rule is unchanged.
- **Measured, same Voyager card:**

  | | Before (`ct-...205355-224245`) | After (`ct-...213130-26e58f`, 6 min 23 s) |
  |---|---|---|
  | Pairs refused before repair | 5 of 5 (`FACT_UNUSED` in all 5) | 1 of 5 (one unknown word) |
  | `HOOK_TOO_TALL` | 1 pair out | 0 |
  | Valid scripts | 2 of 5 | 5 of 5 |
  | Winner | A, peer 5.63, lead 6 | B (script pair), peer 6.88, lead 8 |

  - The lead's flaw note on the winner: it still mixes the 24-hour one-way light time with a 48-hour reply. That is
    a truth error the gate does not catch, and the operator decides.
- Tests: 3 new (a too-tall hook names what fits, the measured capacity fits and stays under 34, a script keeps only
  the facts it cites). The writer-prompt test asserts the measured hook limit. Full suite: 631 OK.

## 2026-12-16: The writers' word budget comes from the gate's own length model

Operator: "Да, оправи го".

- **Illness.** The writers' rule said "178 to 192 spoken words", written by hand. Today the length estimate gained the
  pause factor (x1.18), and by that model 182-186 words came to 77-87 s against an allowed 63.0-72.2 s. The length
  refusal's fix used a fixed 2.9 words per second. The repair prompt carried both the old budget and "cut N words",
  and the finals kept their length.
- **Fix, one source of truth for length.**
  - `script.word_budget()` computes the spoken words that fit the window from the gate's own model: the seconds per
    word of the channel's own 70 s scripts under `total_estimated_seconds`, after the beat gaps.
  - `writer.word_budget_for()` feeds every writer prompt (writers room and contest). The budget is now 157-180 words,
    and it moves when the model moves.
  - `length_problems(words=)`: a length refusal names a word target measured on that script ("this script is 184
    spoken words at 87.1 s, so write about 143"). The writer prompt says that target wins over the budget.
- **Measured, same card (Voyager 1, one light-day):**

  | | Before (`ct-...204259-28dca9`) | After (`ct-...205355-224245`, 6 min 3 s) |
  |---|---|---|
  | Drafts | 182-186 words | 160-162 words |
  | Gate estimate | 77.5-87.1 s | 69.4-73.8 s |
  | Out for length | 5 of 5 | 1 of 5 |
  | Valid scripts | 0 | 2 |

  - In the after run, the one out for length was in the window before its repair; the repair made it longer.
  - 10 ballots and the lead scored. Winner A (audio pair) has a peer mean of 5.63, the lead gave it 6.0. The lead
    caught a one-way versus round-trip light-time mix-up.
  - The contest waits for the operator.
- **Still open, not fixed here.**
  - `HOOK_TOO_TALL`: a 34-character hook wraps to 3 rows. The writer's "<= 36 characters" rule is another hand-written
    limit.
  - `FACT_UNUSED` refuses every draft, because the script is assembled with all 7 pack facts, so "or delete it" cannot
    be done.
- Tests: 4 new (length targets, the budget moves with the model, the prompt carries the derived budget). Full suite:
  628 OK.

## 2026-12-16: The script contest runs by itself, live on the board, and waits for the operator

Spec `docs/superpowers/specs/2026-12-16-script-contest-live-design.md` (approved: "Одобрявам"), plan
`docs/superpowers/plans/2026-12-16-script-contest-live.md`.

- **`studio/contest.py`.** The manual procedure (`docs/script-contest-procedure.md`), automated for every new Short:
  - **Facts.** The fact pack comes from the card's own verified pages, else from topic discovery.
  - **Brief.** `brief.md` holds the card, the operator's card notes and ideas ("the operator wants this"), the fact
    chips, the refusal rules and `docs/research/contest-brief-notes.md`.
  - **Five pairs** (script, language, visual, audio, platform) run in parallel. The supporting member drafts. The
    hostile member attacks and writes the final. The gate checks the final, and a refused final gets one repair; if
    it is still refused, the pair is out with its reason.
  - **Scoring.** Each of the 10 members scores the other pairs' scripts blind on the ballot's 8 criteria plus an
    overall score. The lead scores without seeing any ballot. Code does the tally, and on the manual Carrington
    ballots it gives A = 8.05, as the manual tally did.
  - **Waits for the operator.** The contest then waits (operator: "Да чака мен").
- **Operator actions** (`contest.act`, the board, `studio contest --act`):
  - accept: writes the script (refused while it has a blocking problem), marks the card used, and starts the render
    from the board;
  - edit a line: re-checked at once and kept as a version;
  - send back with a note: one repair call, re-checked;
  - reject all: the card goes back to the reserve.
- **`studio auto` uses the contest by default** (`--writer room` keeps the old 3-draft writer). It never waits
  in-process:
  - it skips while a contest is running or waiting;
  - it renders and publishes an accepted contest;
  - otherwise it starts a contest on the best card, skipping cards whose contest failed, and stops at waiting;
  - a contest left "running" for more than 6 hours by a dead process is marked failed.
- **Board tab "Конкурс":**
  - start a contest with an idea, or from the "Конкурс" button on any card;
  - each pair's state, attack and reason for being out;
  - the event feed and the brief;
  - the blind tally;
  - each script's spoken lines (click a line to edit it), its refusals and advice, the lead's and each voter's score
    with best point and flaw;
  - the buttons.
- **`writer.check_candidate`** returns the gate's taste advice too (the writer still drops it; the contest gives it
  to the judges). `blueprints.select_tournament_triad(count=)` picks 5 slots.
- **Research in the repo.** `docs/research/` holds the two research documents; the bible ends with the review's table
  of its errors. The condensed brief notes leave those claims out.
- **Fix: a POST without the token was sometimes answered with a dropped connection, not 403.** The server refused
  before reading the body, and Windows reset the connection. The old test failed 3 of 6 runs; after the fix the body
  is read first, and the test passed 8 of 8.
- **Rulings.**
  - The spec's "under 4 facts stops" became the writer's own floor (`build_fact_pack` refuses under 3): a second
    threshold would refuse packs the writer already ships with.
  - The idea box is used at start only (no mid-run "idea" action), because calls already made cannot take it.
- Tests: `tests/test_studio_contest.py` (17), 4 new board tests. Full suite: 624 OK (225.7 s).
- **Measured live contest** (`ct-20261216T204259-28dca9`, card "Voyager 1, nearly 50 years to one light-day",
  started from the board):
  - The run reached waiting for the operator in 4 min 21 s. It made 15 model calls (5 drafts, 5 attacks, 5 repairs)
    and the fact pack had 7 facts.
  - **0 of 5 scripts were valid**, so there was no vote. All five drafts were 182-186 words, as the writer's rule
    "178 to 192 spoken words" asks. The gate estimated them at 77.5-87.1 s against an allowed 63.0-72.2 s
    (`NARRATION_LENGTH`), and two hooks were also too tall (`HOOK_TOO_TALL`).
  - The repair prompt carried the same stale word rule next to "cut about N words", and the finals stayed at
    177-185 words.
  - Open illness: the writer's word budget was not updated when the length estimate gained the 1.18 pause factor
    today. It also affects `studio write`.

## 2026-12-16: Studio board and the hound: see and take part in how a Short is made

Spec `docs/superpowers/specs/2026-12-16-studio-board-and-hound-design.md` (approved with the operator's four
amendments), plan `docs/superpowers/plans/2026-12-16-studio-board-and-hound.md`.

- **The hound** (`studio/hound.py`, `studio/hound_store.py`): reads the radar's 24 feeds (14 observatories, 10 science
  press) like a journalist and writes topic cards. Each card has the angle, the levers that pull (closed list from
  `ideas.yaml`) with the article sentence that proves it, the first line, a scale, one fact checked verbatim on a
  primary page by code, risks, a format idea, a series split when the story needs it, a score with its reason, and a
  NASA footage count for 2-3 plain search words. A combining pass joins cards into up to 3 `combo` cards per run.
  No card is ever deleted; rejected cards can be restored; footage and archive likeness are notes, never drops.
  "Dig" reads more pages for a chosen card; "my idea" turns operator text into a card at once.
- **Triage instead of a word sieve.** The design had a keyword sieve for "is this about space". Measured run 1: it
  dropped 68 headlines, many of them space ("radio galaxies" does not contain "galaxy", a nova superremnant, a Milky
  Way cloud). Now one model call per run judges the new headlines like an editor: drops only what is not a space
  story, each with a reason, and orders what to read first. A failed triage keeps everything. Headlines it already
  dropped are not judged again; what does not fit the 20-article cap is one "later" line and waits for the next run.
- **One busy feed filled a run.** Measured run 3 read 20 of 20 from ScienceDaily (sorted by date only). Fix:
  `newest_first` sorts each source by date, then sources take turns. Run 4: 11 sources, at most 5 from one.
- **Feeds without a charset came out as "NASAâs".** `requests` guesses Latin-1 for `text/*`; the hound reads them as
  UTF-8 (test).
- **The board** (`studio board`, `studio/board.py`, `studio/board/index.html`): one local page, stdlib server on
  127.0.0.1, foreign Host refused, every POST needs the start-up token. Tabs: Hound (live status, event feed, drops
  with reasons), Topics (cards; choose, reject, restore, dig, note, my idea), Renders (video with sound, QC, refusals
  apart from advice, script, description, upload approval only for QC_PASSED, reject with a note), Hooks (0-70 s
  timeline of beats, wave marks, sound cues and silences; a click seeks the video and shows what is applied, why and
  the proof from `hook_audit.json`), Pictures (contact sheet, per shot: line, search, asset, fit, what vision saw).
  Every click is an `operator_decisions` row. Approve calls the existing `publish_render` (private, scheduled).
- **write and auto take the operator's chosen card**, then the best card in the reserve, then today's behaviour; a card
  becomes `used` only after a good write.
- Measured live runs (council model path): run 2: 310.3 s, read 20, dropped 36, 20 cards, 3 combos, 0 errors;
  run 3: 262.9 s, 20/7/20/3/0; run 4: 279.1 s, 20/2/20/3/0. Model calls per run: 1 triage + 20 sniff + 1 combine.
  Verified facts: 29 of the first 60 hound cards (the rest are flagged "no verified fact yet", not hidden).
- Tests: `test_studio_hound.py` (22), `test_studio_hound_store.py` (9), `test_studio_board.py` (10).

## 2026-12-16: Whole-sentence Shorts: cuts and captions follow sentences, endings close, 70 s by default, a softer opening

Spec `docs/superpowers/specs/2026-12-16-whole-sentence-shorts-design.md` (approved), plan
`docs/superpowers/plans/2026-12-16-whole-sentence-shorts.md`. From the operator's 8-point review of the planet
render (`mode_b-ill-planet-felt-not-seen-20261216T164138Z`).

- **Picture changed mid-sentence.** Illness: `assemble.sub_shots` sliced each beat into equal pieces of time, blind
  to the words. Fix: `assemble.sentence_shots` cuts only in the pause after a sentence (short sentences grouped, no
  shot under `MIN_SHOT_SEC` 1.5 s, a long sentence is one moving shot); `cli` passes each beat's aligned words, and
  each pick carries `max_hold`. QC `SHOT_TOO_LONG` judges a shot by its own limit, `VISUAL_HOLD` a same-look run by
  the longest sentence-shot in it. No words: equal slices as before.
- **Captions showed half phrases** ("NEEDS LIGHT, A" / "DOT DIMMING A" / "STAR."). Illness: `caption_lines` filled 3
  words and broke only at a full stop. Fix: a line also ends after `, ; :` or a dash, and never ends on a joining word
  (`WEAK_LINE_END`: a, the, of, to...); number groups stay whole. The planet line now reads "You'd think" / "a planet
  hunt" / "needs light," / "a dot dimming" / "a star." (test).
- **Ending on a fragment** ("So out there, beyond every telescope,"). Illness: the channel brief said "unfinished on
  purpose", the writers room asked for "open momentum", and the craft score paid 3 points for it. Fix: `studio check`
  refuses `LOOP_FRAGMENT` (`script.ends_closed`: a trailing "..." or "…" is a fragment); the score pays the loop
  points only for a complete sentence that repeats a word of line 1.
- **34 s instead of 70 s.** Illness: `duration_mode` defaults to standard and only the writers room set 70 s mode;
  the brief said "six beats, 28-38 s". Fix: a mode_b script outside 70 s mode is refused (`DURATION_MODE`) while the
  channel has `deep_70s` on; the brief and `rules_v3.md` point at the 58-78 s band.
- **"Why should you care?"** and answers that did not answer. Fix: the care phrases are clichés in `craft`; the
  brief's payoff is "what this teaches us"; writers and the critic are told: sentences of at most 14 own words, a
  question answered by the next sentence, "But"/"So" only when the line truly contrasts or follows.
- **Shouting opening.** Measured: the first 0.6 s of speech is +2.7 dB over the body on average (40 renders); pitch
  equals the body (about 120 Hz), so pitch is untouched. Fix: `voice.level_opening` turns the opening down to the
  body's level (never up, ramps back over 0.3 s, 40 ms fade on the first word) and speech starts `LEAD_IN_SEC` 0.15 s
  in; `make_voice_beats` moves its beat times by the same amount. Changing `voice.py` changes the voice cache key, so
  old cached takes are not reused.
- **Recheck:** `studio recheck` re-proves an existing render under the rules it was made with (`new_short=False`): the
  two new format rules do not apply to a video that already exists.
- **Tests:** new `test_studio_sentence_cuts` (9), `test_studio_caption_phrases` (5), `test_studio_whole_sentences`
  (6), `test_studio_writer_rules` (4), `test_studio_voice_opening` (6). Fixtures that ended on "..." in
  viral_craft, craft_v3, blueprints_and_craft70s, deep70s_contract, writer and council now end on closed echo
  sentences; shorts_v2 expects the 0.15 s lead-in. Full suite 542 OK (was 511).
- **Review fix:** a fresh reviewer found that a joining word that ends a sentence ("what it is." / "come from?") was
  pushed onto the next line, even across a sentence end; `_weak` now leaves a word with end punctuation in place (test).
- **70 s length estimate counts the pauses (`studio/script.py`, `studio/craft.py`):**
  - **Illness:** the real Kokoro voice ran about 24% over the estimate in 70 s mode (pulsar: 86.5 s vs 69.3 s at speed
    0.93, 80.7 vs 65.2 at 1.05), so the estimate gate (at least 63 s) and the measured gate (at most 78 s) could not
    both pass. Measured on the 77.43 s take: the speech itself was estimated right (62.2 s vs 61.4 s spoken); the
    estimate left out the pauses deep_70s keeps on purpose (up to 0.48 s, `voice.DEEP70S_GAP_MAX_SEC`; about 12.8 s
    inside the beats) because `SEC_PER_PHONEME` was calibrated with pauses cut to 0.09 s, and it put 0.25 s between
    beats where the voice puts 0.34-0.42 s.
  - **Fix:** on deep_70s, `total_estimated_seconds` = speech x `DEEP70S_PAUSE_FACTOR` (1.18; measured 1.17-1.18 on
    three 70 s takes, two scripts, speeds 0.93 and 1.05) + the gaps from `voice.beat_gaps`, the function the voice
    uses. The pulsar take is now estimated at 76.6 s for 77.43 s spoken. Standard Shorts are unchanged (1-3% off,
    measured on two takes). The writing score's "length" line uses the same estimate; its beat timeline (re-hooks,
    twist position) and the beat-1 limit stay in the per-beat estimate's own units, which their limits were set in.
  - **Same number everywhere:** `studio check`'s JSON, the render's `[1/5] voice` log line and the voice-stage refusal
    printed the old pause-free estimate (55.7 s for a 69.3 s voice); they now print `total_estimated_seconds`, the
    number the gate judges. It builds the narration from the beats when a script has no `narration` (craft's tests).
  - **Tests:** `tests/test_studio_estimate_pauses.py` (4). The writer and council fixture drafts were cut by about
    35 words each: they were 85 s by the honest estimate.
- **Picture follows the sentence (`studio/assemble.py`, `studio/cli.py`; operator's choice):** a group of short +
  long + short sentences used to merge into one picture (0.9 + 5.1 + 0.9 s gave one 7.5 s shot), and QC allowed any
  planned shot because `max_hold` was the shot's own length. Now a shot may hold its longest sentence +
  `HOLD_SLACK_SEC` (1.5 s); a longer group is cut at its sentence ends (never under `SPLIT_FLOOR_SEC`, 0.8 s), and QC
  checks each shot against that same limit (`shot_hold_limits`). Tests in `test_studio_sentence_cuts.py`.
- **Listen moment: a pause in which the viewer hears the pulsar spin (operator, 2026-12-16):**
  - **The operator's idea:** "your city spinning 716 times in a blink of an eye, forever", with the sound of a
    spinning neutron star.
  - **Script:** a beat may carry `listen: {sound, sec, label}` (`studio/script.py` `Listen`):
    - The voice holds `sec` seconds (1-3) of silence after the beat (`voice.beat_gaps(holds=)`). The length estimate
      counts it, as `script.beat_holds`.
    - The studio sound plays in that silence (`mixer.LISTEN_GAIN_DB` -9 dB).
    - `label` shows as a badge for the pause and goes through QC's screen checks with the other badges.
    - Refused:
      - an unknown sound, or a sound longer than the pause;
      - digits in the label: a number on screen must be a quoted clause;
      - a pause on the last beat;
      - a channel without vo_chain and sfx_enabled (LISTEN_NEEDS_MIX).
  - **Sound:** `sfxsynth.sfx_pulse_train(716)` gives one 0.5 ms click per turn at the measured rate, not sped up. At
    that rate the clicks fuse into a 716 Hz tone. It is in the studio's CC0 pack (`audio-pack --build`), and no
    other pack file changed.
  - **Not used:** the operator's own screen recording. Its sound is silent (-59 dBFS), and the picture is a capture
    of another channel's video.
  - **Fact:** NRAO, *"Answer: The fastest spinning pulsar has been clocked at a rate of 716 times per second."*
    (public.nrao.edu/ask/how-fast-can-a-pulsar-spin).
  - **Pulsar script:**
    - The spin beat, then "Listen.", then 2.4 s of tone; the next beat opens "Each click is its beam sweeping past
      us."
    - Cut for length: the beam quote, "So pulsars test gravity and matter at their limits.", "a ball the size of a
      city", and the "What is stranger" and "NASA weigh a pulsar" phrasing.
  - **Measured on render `mode_b-pulsar-city-heavier-than-sun-20261216T190442Z`:**
    - QC passed, voice 70.51 s, 18 shots, no cut mid-sentence.
    - Pause 36.25-38.65 s (2.40 s); the loudest pitch in it is 715.7 Hz, at -20.1 dBFS against -17.3 for the Short.
    - The note is on screen 36.30-38.60 s; one shot holds the pause and the next starts as the voice returns.
  - Tests: `tests/test_studio_listen_moment.py`. `test_studio_viral_audio` now also lists the pulse trains. Full
    suite 554 OK.
- **The gate checks truth and fit, never taste (`studio/gate.py`; operator, 2026-12-16):**
  - **The operator's words:** "the creative end of the pipe must have no such rules; the script is approved by the
    panel and me, then goes to visualization".
  - **Illness:** rules of taste were coded as hard refusals. The repeat-subject rule guessed "same subject" from free
    words ("solar" + "coronal" made a CME Short "the corona-heating Short"). The idea block, style tells, craft
    scores and beat-structure limits blocked scripts the panel had already approved.
  - **Fix:** `gate.split` sorts every finding by its code.
    - These become `advice`, shown by `studio check`, logged by `studio render` and never a refusal:
      - repeats: ARCHIVE_*, TOPIC_ALREADY_USED, CLONE_*;
      - the idea block and style: IDEA_*, BIBLE_*;
      - scores: CRAFT_*;
      - structure: BEAT1_TOO_LONG, DEEP70S_BEATS, DEEP70S_WAVE_ORDER, LOOP_SEAM_TOO_LONG, LOOP_SEAM_SIGNOFF.
    - These still refuse:
      - evidence and sources; policy (ADVICE_OR_POLITICS, ENDORSEMENT_LEXICON);
      - schema, length, screen fit and flashes;
      - the operator's two format rules, LOOP_FRAGMENT and DURATION_MODE.
  - **Where it applies:** the split runs right after each step that produces findings, so advice never stops a later
    step that runs only "if no problems". It covers check, render, recheck and the writer's gate. The writer no longer
    spends repair passes on taste. QC no longer fails a render on the craft floor; it reports it as `advice`.
  - The earlier word-list patch to the subject match (`GENERIC_BODY_STEMS`, in 6e93fae) is removed: the rule no
    longer blocks, so a better guess is not needed.
  - **Measured with the real `studio check`:** the pulsar script now passes, with IDEA_SUBJECT_REPEAT as advice.
  - Tests: `tests/test_studio_taste_advice.py`. Full suite 550 OK.
- **Docs:** `docs/script-contest-procedure.md` (from the Carrington review session) covers the operator's script
  contest: expert pairs, blind cross-scoring, the orchestrator's score beside the peer mean, then the operator pass
  and the gate loop.
- **Measured run, the pulsar footage-first Short:**
  - Render `mode_b-pulsar-city-heavier-than-sun-20261216T183726Z`: NASA SVS clips only, cut by a scratch preview
    picker. That picker drops IDEA_SUBJECT_REPEAT in memory, so this render may not be uploaded during the pillar
    cooldown.
  - **Length:** Kokoro speed 1.05; estimate 68.9 s, real voice 69.29 s.
  - **Quality checks:** QC passed; writing score 88.
  - **Cuts:** 17 shots and 16 cuts, all of them in the pause after a sentence end, none mid-sentence or mid-word.
    Shots run 1.20-7.67 s.
  - **Opening:** the first 0.6 s of speech is -29.2 dBFS against -28.7 dBFS for the body; the voice starts at
    0.22 s.
  - **Captions:** 4 of about 60 caption lines still end on a joining word ("IT IS", "FROM ITS", "OF TIMES THAT"),
    where every 3-word split of the sentence ends on one.
  - **Script fixes from the operator's viewing:**
    - "field" was said 4 times in about 8 s, cut to 2;
    - the J0030 size detail was cut, which keeps "1.4 times the Sun's mass".
    - "Up to twice the mass of the sun" is NASA's verbatim line (SVS 20267) and stays.
  - Full suite: 550 OK.
- **Not done:** spec E (picture prompts: never a black disc with a ring) has no repo code; it applies to the spike
  prompts. The 16 untracked mode_b scripts are standard-length and end on fragments: they are refused until rewritten
  (intended). Retention effect of the echo ending: not measured.

## 2026-12-16: `studio check --voice` measures the real voice, and the render reuses that take (`studio/cli.py`, `studio/voice.py`)

- **Illness:** `studio check` passed the planet script ("Planets You Feel But Never See"), then the render's voice
  audit refused it 4 times (200.9, 195.2, 200.1, 188.8 WPM > mode_b's 185), each time after the voice was made (two
  of them paid ElevenLabs takes). The check only had a text estimate, and it cannot judge pace: on recent renders it
  misses the real length by 1-12%, more than the 8% the planet script was over. Every render also made a new voice,
  so a re-run bought a new take.
- **Fix:**
  - `cli._voice_step` is the render's voice step (pick voice, pronunciation, make, real length, voice audit) as one
    function; `studio render` and the new `studio check --voice` both run it, so the check measures the very take
    the render will use. Plain `studio check` stays voice-free and instant.
  - `voice.cached_voice` stores each take in `studio_data/cache/voice/<key>/` (vo.wav, vo.beats.json, narration.txt,
    vo_plan.json). The key is everything that shapes the voice: spoken beats, voice, speed, engine, model, instruct,
    stability, similarity, roles, twist/climax/anchor, deep_70s, and the sha256 of `studio/voice.py` +
    `scripts/tts.py` (changed voice code makes new voices). The WPM limits judge the take and are not in the key.
    A refused take is reused too: re-checking the same script does not buy a new take.
  - A WPM refusal now says what to do: `VOICE_TOO_FAST_WPM:... | fix: slow the voice (channel speed) or give the
    lines more pauses...; cutting words alone keeps the same pace` (WPM is words over seconds).
  - The receipt's voice input carries `cache_key` and `reused`.
- **Measured (planet script, Kokoro am_michael):**
  - `check --voice` at mode_b's speed 1.1: refused `VOICE_TOO_FAST_WPM:200.1 > 185.0 | fix: ...` in 25 s, no render
    folder made; the same check again: `cached: True`, 10 s, same 200.1.
  - At speed 0.93 (spike runner): `check --voice` passed at 181.4 WPM; the render then logged `voice reused from
    cache 7b8f4c61222c`, its receipt has `reused: True`, QC passed (longest hold 2.1 s).
- **Not done (found while measuring):** the length gate uses the same estimate with `EST_ERR = 0.08` ("worst measured
  error 7.0%"); recent Kokoro renders miss by up to 12%. Separate fix. Cached voices are never deleted (about 1.5 MB
  each).
- **Tests:** `tests/test_studio_voice_cache.py` (8): a too-fast take is refused with a fix; a good one passes; the same
  voice is made once and reused (files and beat info identical); a refused take is reused; text, speed and engine
  changes make a new voice; WPM limits do not; changed voice code makes a new voice; `check --voice` parses.

## 2026-12-16: refuse quotes no surface uses (`studio/evidence.py`, `FACT_UNUSED`)

- **Illness:** every fact in a script is printed under "Sources:" in the YouTube description, used or not. A fact
  whose only quote was edited out (the alien-smog payoff "No, we are not alone") would still be published as a
  source quote, out of context.
- **Fix:** `studio check` refuses a script with `FACT_UNUSED:fact[id]` when no `{q:id|...}` appears in any surface
  (narration, title, banner, description, tags, cards, labels). A fact quoted only in the description passes: it is
  shown in context there.
- **Measured:** 5 of 33 scripts on disk carry an unused fact, all already rendered (neutron star, sunspots, aurora,
  Carrington, bread). Their published descriptions are unchanged; a re-check or re-render of them now asks to quote
  or delete the fact. The 7 new `ill-*` scripts pass.
- **Tests:** `tests/test_studio_evidence_v3.py` (+2: unused fact refused, description-only fact passes). The 3
  `MustPass` phrasing cases now drop the fact their own edit orphaned. Full suite 503 OK.

## 2026-12-16: picture step: fresh clips first, parallel frame fetch, cost per shot (`studio/footage.py`)
Operator order "stop the renders. apply the suggested patches". Nothing was rendered or published with it yet.
- **Illness 1, the same pictures in every Short:** each render started with an empty "used" set, so the picker kept
  clips out of a repeat only inside one Short. Measured over every mode_b render receipt: 44 of 128 NASA clips ran in 2+
  topics, one (`GSFC_20160129_Dynamic_m12104_Magnetic`) in 9. **Fix:** `Ledger.shown_assets` reads the clips of every
  other topic's QC-passed render (hand uploads of those renders count too); `footage.shown_last` moves them to the end of
  each search before the 30 results are cut, so they are used only when nothing fresh passes the gate. The render log
  says how many clips were held back.
- **Illness 2, a slow picture step:** Pismis 24 spent 50 min on 6 of 10 beats: 336 model answers, about 9 s each. One
  frame fetch from NASA took 2.3-6.5 s and was done one at a time. **Fix:** `_frames_ok` fetches a shot's frames
  `GRAB_WORKERS` (4) at a time; the model is still asked frame by frame, in order, with the same early stop, so verdicts
  and cache entries do not change. Measured on 3 clips: 8 fetches took 22.2/21.8/19.0 s one by one, 8.1/6.0/5.1 s in
  parallel, all 24 JPEGs byte-identical. Roll back: `GRAB_WORKERS = 1`.
- **Cost per shot:** `pick_shot` logs `cost: N model questions, N reused, N frames fetched, N passes, Ns`, so the next
  slow render shows whether the repeated search passes are the cost (not measured yet).
- **Ruled out:** skipping a clip after one text refusal (73 of 146 text-refused clips also had clean frames); copying
  only a time window of the clip (ffmpeg wrote a broken file); whole-clip downloads (median 65 MB, about 3 GB a render).
- **Tests:** `tests/test_studio_frame_fetch.py` (8: same verdicts and questions as one-by-one, early stop, failed fetch
  refuses, fetches overlap, counters, shown clips last, ledger lookup, cost line). Full suite 501 OK.
- **Not done:** the speed-up on a real render is not measured; the vision model (about 5 s an answer) stays the floor.

## 2026-12-16: flight path for `mode_b` (`flight` block, `studio/flight.py`)
Operator order "go" on three stills, then "Build it". One Short rendered, not uploaded.
- **Why:** Voyager has almost no usable NASA clips (the clip search ran 15+ minutes without an opening shot), and the
  zoom-out ladder was the only drawn format.
- **New:** seven drawn scenes (silence, route, signal, bubble, relay, history, return) timed on spoken words; the last
  scene runs into the first frame. Positions from JPL Horizons, stored in `studio/flight_data/voyager-1.json` by
  `scripts/fetch_flight_data.py`; a render makes no network call for them. Years on screen must be in the fact's quote
  and in the voice. Frames are drawn in parallel processes. No clip search and no Ollama for a flight Short.
- **Publishing:** the description names the illustration and its data source, as for ladders.
- **QC caught and fixed:** render 20261215T231923Z failed `LADDER_HOLD:11.50s` (bubble, relay and history shared one
  view) and opened at luma 24/255. The relay now follows the light, history starts close and pulls back, the opening is
  brighter; a test holds both. Render 20261215T232259Z: QC passed, craft 86/100, longest hold 7.5 s, opening luma 74.
- **Measured:** 36.1 s Short rendered in 2 min 33 s, voice included.
- **Not done:** only Voyager 1; the bubble is drawn round and at the distance of the 2012-08-25 crossing.

## 2026-12-15: idea engine for `mode_b` (`studio ideas`, `idea` block in the script, `idea_gate`)
Branch `feat/idea-engine`, operator order "да, вгради го" (build it in, deeper viewer psychology, no endless sameness).
Nothing was rendered or published.
- **Illness:** the writer picked one topic and nothing competed with it; every gate judged how a script was written,
  none judged the idea. The only anti-repeat gate (`diversity.check_diversity`) looked at zoom-out ladders alone, and 5
  of the 6 pillars recommended a ladder, so `studio plan` itself steered to the same format.
- **Library `studio/ideas.yaml`:** 12 lenses (kinds of story) and 10 levers (reasons to stop, stay, share), each lever
  with finding, source, context and `checked`. 8 were read at the source on 2026-12-15; `isolation` and `strong_end` come from the
  operator's notes and are marked unchecked. None was measured on Shorts. Two claims of the notes were corrected: the
  six-week effect of Riederer et al. 2018 is comprehension, not recall; sadness lowers e-mail sharing but is not shown
  to lower clicks. Left out: Zeigarnik memory effect, omission-MMN, colour priming.
- **`studio ideas --channel mode_b`** (read-only): free and resting lenses, levers, what to avoid, and each lens
  against this channel's own median "stayed to watch" (2 videos of at least 100 analytics views before any verdict).
- **Gate `studio/ideas.py: problems`** in `studio check` and `studio render`, switch `Channel.idea_gate` (on for
  `mode_b`; remove the line to roll back; `--no-idea-gate` for one operator run). Refuses: no `idea` block, fewer than
  5 openings / 4 lenses / 3 ways of opening, openings that are one idea reworded, a copied library example, a chosen
  opening beat 1 does not speak, and a repeated lens, subject, ladder, way of opening, lever set or first sentence.
- **`diversity`:** pillar keywords match whole words ("ring" matched "during"); `recommend_next_theme` no longer
  recommends a ladder within 2 uploads of one.
- **Measured:** full suite 421 passed, 4 skipped (406 before). On a copy of the real ledger: 11 of 12 lenses free, `zoom_out` rests 4 uploads. The
  last upload's script sent through again: 5 new refusals next to the 2 existing ones. A new Voyager script
  (`studio_data/scripts/mode_b/2026-12-15-voyager-lost-its-words.json`) passes every check.
- **Not measured:** whether any lens or lever raises "stayed to watch" here; the Voyager script's footage and render.

## 2026-12-15: zoom-out ladder drawn by hyperframes (`ladder_renderer: hyperframes` on `mode_b`)
Branch `claude/viral-shorts-overhaul-5f8f4e` (worktree), operator orders "Yes, try it" (one-jump spike) and "Port it
now"; design choice "Keep as a switch". Nothing was published; the Short already on YouTube is untouched.
- **Why:** the spike of the Earth-to-Jupiter jump looked clearly better than the painter (lit spheres, light at the
  limb, star streaks) at 79 ms a frame against 65 ms.
- **Split of work:** `studio/ladder.py` decides, the renderer draws. New `Painter.state(t)` returns one frame as plain
  data in screen pixels (camera, bodies, drawing steps under / over the bodies, HUD steps, flash, shake, plus `fx` /
  `glow` hints that only the richer look uses). `Painter.frame(t)` now draws exactly that state; `studio/hf.py` writes
  the same states to `data.js` and `studio/hf/film/scene.js` draws them (WebGL for sky, stars, galaxy and bodies; 2D
  canvas for the drawing steps). The page has no clock and no numbers of its own.
- **Switch:** `Channel.ladder_renderer` (`painter` default, `hyperframes` set for `mode_b` in `channels.yaml`). With
  `hyperframes`, `studio render` checks the tools in preflight (before the voice) and a failed render stops with
  `HYPERFRAMES_*`; the painter is never used as a silent fallback. Receipt: `ladder.renderer`, `ladder.hyperframes`.
- **Tools:** `studio/hf/package.json` + lock pin hyperframes 0.10.44 (Apache-2.0), three 0.187.0 (MIT), gsap 3.15.1
  (GSAP standard no-charge licence); 129 packages, all from registry.npmjs.org with sha512. Install once per checkout:
  `npm ci --ignore-scripts --prefix studio/hf` (`node_modules` is git-ignored, about 136 MB). hyperframes keeps its
  headless Chrome in `~/.cache/hyperframes` (291 MB). Telemetry is off for every run (`HYPERFRAMES_NO_TELEMETRY=1`).
  **The main checkout needs that install before it can render a ladder with this setting.**
- **Painter fix found by the spike:** a body wider than 2,600 px on screen was not drawn, so the next body popped in
  late; `_sprite` now scales only the part in view (`WHOLE_SPRITE_PX`).
- **Measured, painter unchanged otherwise:** 59 of 59 sampled frames (holds, zooms, arrivals, count, unit break,
  marker, snap back) hash identical to the painter before the port.
- **Measured, hyperframes:** real `studio render --channel mode_b`, render
  `mode_b-zoom-out-earth-to-galaxy-scale-20261215T023056Z`: 1,262 frames planned = 1,262 rendered at 1080x1920; state
  3.9 s + render 48.2 s (other runs 50-71 s); 42.1 s, 16.5 MB; -14.2 LUFS, true peak -1.3 dBTP; QC passed; longest
  hold 7.0 s; viral-craft 88. Frame sync: the 8 hit flashes start on video frames 0, 186, 270, 539, 632, 799, 960,
  1134, exactly where the state says. Two runs of the page, lossless PNG, 15 frames of a zoom: largest difference 1
  of 255 on at most 12 pixels; the MP4s are not bit-identical (parallel encode chunks, median MSE 0.15).
- **Side effect found and fixed:** hyperframes honours each step's alpha; the painter drops it in the picture layer
  (an RGBA draw on an RGBA image does not blend), so its marks pop on at full strength. With true fades the longest
  hold first measured 9.0 s (the QC limit); glow hints on orbit rings and rulers brought it back to 7.0 s. The painter's
  own behaviour was left as it is (its look was the approved one). Not measured: the painter's time on the whole film
  today; how the new look holds viewers.
- **Tests:** new `tests/test_studio_hf.py` (22; three start the real renderer and are skipped where the tools are not
  installed). Full suite **350 passed**.
- **Merged into `main`** (fast-forward to `c792f0c`, operator order "Yes, merge it") and the tools installed in the
  main checkout (`npm ci --ignore-scripts --prefix studio/hf`: 77 packages, `hf.problems()` empty). Run from the main
  checkout afterwards: 350 tests pass with none skipped (the three real-renderer tests ran there), `studio check` of
  the zoom-out script ok, `studio audio-pack` ok with 26 tracks. Not pushed. Not measured: a full 42 s ladder render
  from the main checkout (the render above was made in the worktree).

## 2026-12-14: zoom-out Short "Zoom Out Until Earth Disappears" uploaded (private, scheduled)
- **Upload (operator order "Upload it", scheduled on "Yes, schedule it"):** render `mode_b-zoom-out-earth-to-galaxy-scale-20261214T002641Z` -> video `RN2aEosdimg` on the pinned `mode_b` channel, upload `up-4220f4eb40be`, private, `publishAt` 2026-12-16T20:00:00Z. `studio sync --channel mode_b` (read-only) afterwards: ledger `PRIVATE_SOAKING`, live privacy `private`.
- **Why it was scheduled:** `studio publish` at 2026-12-14T00:38Z refused it with "daily cap reached (1/1)" (previous upload claimed 2026-12-13T23:11:47Z); the gate was left as it is and the upload ran after the gap opened.

## 2026-12-14: zoom-out ladder, a drawn scale format for `mode_b` (`studio render` makes it from a script's `ladder` block)
Branch `claude/viral-shorts-overhaul-5f8f4e` (worktree), operator order "Yes, build it in". Nothing was published.
- **Why:** operator, 2026-12-14: the Sun close-ups repeat and "give no notion of the cosmic scale/magnitude"; asked
  for something that shows scale with a "hype build up on every magnitude of measurement".
- **Script field `ladder`** (`studio/script.py`: `Rung`, `Ladder`; mode_b only, not together with `compare`): 4-12
  rungs of kind body / fill / orbit / ruler / star / galaxy. The script types no size: a rung's `figure` must be a
  piece of its fact's quote AND be spoken through a `{q:...}` clause, in rung order; `studio/ladder.py` reads the size
  from it (kilometers directly, "11 times" through `of`, any other unit through an earlier ruler that `defines` it).
  Labels and notes may hold no digit and no number word. Beat rules unchanged (each beat still carries `footage`).
- **Renderer `studio/ladder.py`:** one continuous zoom on a log scale; every camera arrival is pinned to the aligned
  start of the spoken word; magnitude chips (THOUSAND ... LIGHT-YEARS) light up when first spoken; a fill rung runs a
  counter; a round scale bar changes unit once a ruler defined one; the last 0.5 s snaps back to the first rung (loop).
- **Pictures:** a body's `picture` is a NASA Image Library id, fetched through `rights.assess_nasa_record` (refused
  record = no drawing); `find_disc` refuses a picture that is not one whole disc with a clear edge. Bodies without a
  picture and the galaxy are drawn, tagged ILLUSTRATION on screen, and `publish.build_snippet` adds "Illustrations
  drawn by this channel: ..." to the description (operator choice "Draw, tag as illustration").
- **Sound:** 17 synthesized CC0 effects added to the pack (`sfx_ladder_riser_1..8`, `sfx_ladder_note_1..8`,
  `sfx_ladder_count`); `studio audio-pack --build`: 26 of 26 verify, the 9 older hashes unchanged.
  `ladder.plan_cues`: a build-up that ends on each arrival, a sub hit and a rising note, each louder than the last.
- **Gates:** `ladder.problems` runs in `studio check` and in render preflight. `qc.ladder_checks` replaces
  `qc.mode_b_checks` for a ladder (those measure cut footage): `LADDER_FRAMES` (planned = rendered), `LADDER_HOLD`
  (picture looks the same longer than `ladder.MAX_HOLD_SEC` = 9 s; measured 7.5 s on the prototype, 7.0 s on this
  render), `TRUE_PEAK`. `qc.check`, the audio allowlist and the evidence gate are untouched. The frame checker
  (Ollama) is not required for a ladder render: no footage is picked.
- **Measured, real `studio render --channel mode_b`** (`studio_data/test_scripts/v2/zoom-out-earth-to-galaxy.json`,
  render `mode_b-zoom-out-earth-to-galaxy-scale-20261214T002641Z`): `studio check` ok, craft 92; 1,260 frames planned
  = 1,260 rendered; 42.0 s, 12.3 MB; -14.2 LUFS, true peak -1.8 dBTP; QC passed; 37 cues on `cosmic_tension_pulse`;
  viral-craft score 88 ("viral-ready"). Effects stem, first 0.25 s of the 7 hits: -16.2, -15.5, -14.7, -13.6, -12.8,
  -12.2, -11.3 dB; last 0.3 s of the build-ups: -29.4 ... -21.8 dB (both rise at every jump). Not measured: how it
  sounds to a person; a second ladder script (only this one was rendered).
- **Known rough edge:** a two-line caption touches the lower edge of a full-size body (seen on the Sun frame).
- **Tests:** `tests/test_studio_ladder.py` (45); `test_studio_viral_audio` pack list updated for the 17 sounds.
  Full suite **328 passed**.
- **Merged into `main`** (fast-forward to `2b68106`, operator order "Yes, merge it"); run from the main checkout
  afterwards: 328 tests pass, `studio audio-pack` 26 of 26, `studio check` of the zoom-out script ok. Not pushed.
  Not yet rendered from the main checkout (the render above was made in the worktree).

## 2026-12-14: showcase Short "The Sun Twists Its Own Magnetic Field Into Knots" uploaded (private, scheduled); renders named after their topic
- **Upload (operator order "upload it"):** render `mode_b-sun-magnetic-field-twists-until-it-snaps-20261213T220236Z`
  -> video `CECqHYTix-A` on the pinned `mode_b` channel, upload `up-effd648a9d92`, private, `publishAt`
  2026-12-15T20:00:00Z (the channel's `scheduled_publish_at` soak). `studio sync --channel mode_b` (read-only)
  afterwards: ledger `PRIVATE_SOAKING`, live privacy `private`.
- **How it got to the main ledger:** the render was made in the worktree, whose git-ignored `studio_data` has no
  channel sign-in. Its directory and its `renders` row were copied into the main `studio_data` by a one-off script
  (refuses an existing id or a non-`QC_PASSED` row; re-hashes video, `script.json` and `expanded.json` after the
  copy), then `studio publish` ran from the main checkout with all its own gates. The branch was merged into `main` afterwards
  (fast-forward, operator order "Yes, merge it"); on `main`: 283 tests pass, `studio audio-pack` 9 of 9, not pushed.
- **Render file name:** `cli.video_name(topic_key)`; a render's video is `<topic_key>.mp4`, not `final.mp4` for
  every render (operator, 2026-12-14). The ledger stores the full path, so older renders keep working. Unit test
  added; not yet run through a full render.
- **Tests:** full suite **283 passed**.

## 2026-12-13: Viral craft v2 for `mode_b` Shorts (voice chain, synthesized CC0 audio pack, camera moves, kinetic captions, viral-craft score)
Branch `claude/viral-shorts-overhaul-5f8f4e` (worktree). Nothing was published. Voice chain, mix, camera moves,
grade, kinetic captions and the score floor are per-channel switches that default to off; `mode_b` turns them on in
`studio/channels.yaml`, `original` is unchanged. Not behind a switch: the frame-exact segments and the footage
picker's brightness floors (both apply to every NASA-footage render).

- **Illness found by measurement (2026-12-13 Sun render, `mode_b-sun-equator-spins-faster-than-poles-20261213T194622Z`):**
  one mono voice and nothing under it; 9 pauses over 0.25 s (4.83 s in all, the longest 1.02 s) plus 0.60 s of
  silence after the last word; no shot moved; first frame luma 41 of 255 in the picture area; captions static; ending
  closed the thought. Viral-craft score of that render, computed from its own files: **47 / 100 ("bleak")**.
- **Bug fixed, cut drift (`VISUAL_HOLD:29.35s` on that render):** `-t 1.567` let ffmpeg write a 48th frame for a
  planned 47, so 7 of 16 segments ran one frame long (975 frames planned, 982 rendered) and QC sampled both sides of
  each planned cut inside one shot. `media.frame_count` + `-frames:v N` now pin the count in
  `media.render_video_segment`, `media.render_image_segment` and `assemble.render_native_vertical_segment`.
- **Bug fixed, worktree render:** `config.VENV_PY` falls back to the running interpreter when the checkout has no
  `.venv` (a git worktree), so the voice child process no longer dies after the render directory is made.
- **Bug fixed, `studio source` under a redirected cp1251 console:** `cli._out` prints UTF-8 (a page's `³` raised
  `UnicodeEncodeError`, the command printed nothing).
- **Pillar 1, script doctrine:** `studio/themes/mode_b.md` rewritten around six beats (`hook`, `setup`, `twist`,
  `mechanism`, `payoff`, `loop`), 28-38 s. `Beat.role` (optional) in `studio/script.py`; `"twist"` is the one the
  render acts on. Evidence gate untouched: numbers are still whole `{q:...}` clauses.
- **Pillar 2, voice:** `scripts/tts.py --plan` speaks one WAV per beat in one process. `studio/voice.py`:
  `make_voice_beats` (per-beat tempo: hook x1.03, twist x0.97, loop x1.02 of the channel speed), `tighten_dead_air`
  (inner pauses over 0.18 s cut to 0.09 s, 10 ms raised-cosine splice), `trim_edges`, `join_beats` (0.10 s between
  beats, 0.19 s before the twist, no tail). Vocal chain in `studio/mixer.py` (`highpass=f=85`, -2.5 dB at 300 Hz,
  +3 dB at 4.2 kHz, +1.5 dB shelf at 10 kHz, `acompressor=threshold=-18dB:ratio=3.5:attack=5:release=60:makeup=4`).
  Channel voice `am_fenrir` at 1.15 (9-voice audition, measured: pitch range 13.9 semitones vs 8.5 for `am_michael`).
  `script.pace` scales the length estimate for the chain (measured: 37.09 s predicted, 37.16 s spoken).
- **Pillar 3, audio:** `studio/sfxsynth.py` synthesizes the studio's own pack with numpy only (no samples, no
  downloads): beds `cosmic_tension_pulse`, `mystery_reveal_bed`, `economic_pulse_bed`; effects `sfx_sub_drop`,
  `sfx_whoosh_fast`, `sfx_riser_tension`, `sfx_text_pop`, `sfx_glitch_snap`, `sfx_heartbeat_thump`. Files in
  `studio_data/audio/`, registered as `CC0` with their SHA-256 in `studio/music_library.yaml` (new `kind: music|sfx`
  key); `studio audio-pack [--build]` verifies or rebuilds them. `audio.get_track(id)` fails closed;
  `select_track(mood)` never returns an effect. `mixer.plan_cues`: sub drop at 0.02 s, whoosh peaking on each beat
  change, heartbeats then a riser that ends on the twist, sub drop + snap on the twist, a tick on each number badge.
  `mixer.master_mix`: one stereo 48 kHz mix, bed ducked 6.8 dB under the voice (bounded at 8 dB by `mix=0.6`),
  about 19 dB below it; QC now checks every bed and effect hash against the library file.
- **Pillar 4, picture:** `studio/look.py`: `plan_moves` (every shot pushes in or pulls out 1.00-1.10; a shot with a
  number or the twist punches in to 1.15), `final_filter` (`eq=contrast=1.10:saturation=1.22:brightness=0.02`,
  `unsharp=5:5:0.6:3:3:0.0`, `vignette=PI/5`, a 4-frame flash on frame 0 and on the twist only), applied in the final
  encode so QC's cut measurements still run on ungraded frames. `footage.opening_start` adds first-frame brightness
  to its score and a clip that only opens dark is kept as a fallback while up to 2 more are tried. Every other shot
  has a floor too (`SHOT_MIN_LUMA = 0.06`, `footage.shot_is_dim`): the first showcase render ended on a particle
  simulation on black (band luma 0.042, luma 9 of 255 at the loop seam) because only the opening was guarded.
- **Pillar 5, captions:** `assemble.build_ass(..., kinetic=True, badges=...)`: pop-in on every new line
  (`\fscx92 -> 104 -> 100`), gold `#FFD400` spoken word, orange `#FF5A1F` and 110% for power words (numbers and turn
  words), no line across a sentence end, black-on-gold hook box that pops in, and `plan_badges`: a stat badge with a
  depleting bar for every quoted number, two rows so paired figures are read against each other. Default output is
  byte-for-byte what it was. Font check: Arial Black is installed; Montserrat, Anton, Bebas Neue are not.
- **Pillar 6, score:** `studio/craft.py`, Viral Craft & Retention Score 0-100. Script half in `studio check`
  (hook, first line, twist, re-hooks, causal spine, loop, length); measured half in `studio render` (dead air, picture
  rhythm, first frame, loudness, bed and effects, captions, camera moves). Each lost point names its fix.
  `Channel.craft_min_score` refuses a script or render under a floor (`mode_b`: 70).
- **Tests:** 89 new in `tests/test_studio_viral_audio.py`, `tests/test_studio_viral_picture.py`,
  `tests/test_studio_viral_craft.py`. Full suite: **282 passed** (`python -m unittest discover -s tests`; was 193).
- **Showcase render (measured, not uploaded):** `studio_data/test_scripts/v2/sun-magnetic-twist.json` ("The Sun
  twists until it snaps") -> `studio_data/renders/mode_b-sun-magnetic-field-twists-until-it-snaps-20261213T220236Z/final.mp4`.
  QC passed, no problems. Old Sun render -> new: viral-craft score 47 -> 97; pauses over 0.25 s 9 -> 0; silence
  after the last word 0.60 s -> 0.00 s; audio mono voice -> stereo voice + bed + 15 effect cues (hit at 0.02 s, riser
  5.22 s ending on the twist at 7.02 s); bed ducks 6.5 dB under the voice; loudness -14.2 -> -14.1 LUFS, true peak
  -1.9 dBTP both; shots 16 (mean 2.03 s) -> 19 (mean 1.94 s); moving shots 0 -> 19 with 5 punch-ins and 2 flashes;
  frames planned vs rendered 975 / 982 -> 1104 / 1104; picture luma at 0.2 s 41 -> 90 of 255; stat badges 0 -> 5;
  footage fits 14 of 16 -> 19 of 19. An earlier render of the same script (`...-20261213T211227Z`) is the one whose
  black last shot led to the every-shot brightness floor; after the fix the last shot reads luma 117.
- **Not done / not measured:** nobody has listened to the mix or watched the Short yet; the voice was chosen by
  measured pitch range and presence, not by ear. `OPENING_MIN_LUMA` is a first setting, not a calibration. The NASA
  page's flare sentence is glued to its photo credit by the page extractor ("...hydrogen bombs.NASA/SDO"), so that
  quote is unusable; the extractor was left alone. The retention effect on real viewers is not measured (nothing was
  uploaded). The showcase topic overlaps `2026-12-09-solar-flare-magnetic-snap`; it is a comparison piece, and
  publishing it is the operator's call.

## 2026-12-13: YouTube Supremacy Slice 4 (Hook Punch Gate, Peak-Window Scheduling, Hashtags & `original` Visual Overhaul) + Slice 5 (Closed-Loop Winner Multiplier, Experiment Engine & Weekly Compilation Planner)
- **Slice 4 (Retention Gates, Peak-Window `publishAt` per Xel `D5=A`, Hashtags & `original` Shifted Charts):**
  - Added `beat1_punch_problems(script)` (`BEAT1_TOO_LONG` when Beat 1 `> 4.2s` or `> 14` words) and `loop_seam_problems(script)` (`LOOP_SEAM_SIGNOFF` / `LOOP_SEAM_TOO_LONG` > 10 words) in `studio/script.py`, wired into `validate(..., enforce_beat1_punch=...)` and `studio/cli.py::_prepare`.
  - Added optional backward-compatible Slice 4 switches to `Channel` in `studio/config.py` (`enforce_beat1_punch`, `soak_mode`, `schedule_peak_hour_utc`, `append_hashtags`, `hashtags`, `notify_subscribers`, `original_v2_hook`).
  - Added `next_peak_publish_at(now, *, min_soak_hours=24.0, target_hour_utc=20)` in `studio/publish.py`, `soak_mode == "scheduled_publish_at"` (`publishAt` on private upload) + `notify_subscribers` handling in `publish_render`, and targeted `#shorts` + niche hashtags in `build_snippet` strictly respecting `MAX_DESC_BYTES = 4900`.
  - Shifted `studio/charts.py` layout (`TITLE_Y = 640`, `AX_TOP = 740`), added dynamic non-text animated progress/delta accent bars and glow halo transitions across `counter`, `line`, `compare`, and `card`, parameterized `frame_check(fig, *, hook_kind="original")`, and added `original_v2` hook band support in `studio/assemble.py` + `studio/cli.py` with zero `IN_HOOK_BAND`/`OVERLAP` collisions and zero regressions on existing `original` hook tests.
  - Added adversarial Rule J tests in `tests/test_studio_retention_gates.py`.
- **Slice 5 (Closed-Loop Winner Multiplier, Experiment Engine & Weekly 4-6m Compilation Planner per Xel `D7=A`):**
  - Created `studio/experiments.py` with `score_video(snap)` (composite 0..100 Supremacy Score across stayed rate, AVP, engagement, and sub conversion), `recommend_next_arm(ledger, channel)` (balanced `SHORT`/`STANDARD` exploration below 6 settled videos, 70/30 exploit/explore at `>= 6`), `plan_compilation(ledger, channel, *, min_sec=240.0, max_sec=360.0)` (weekly 4-6 min long-form compilation selector), and `channel_report(ledger, channel)`.
  - Added `settled_experiments(channel)` and `settled_video_candidates(channel)` query helpers in `studio/ledger.py`.
  - Wired `studio report [--channel]`, `studio next-arm --channel <ch>`, and `studio compile-plan --channel <ch> [--min-sec] [--max-sec]` in `studio/cli.py`.
  - Added adversarial Rule J tests in `tests/test_studio_experiments.py`.

## 2026-12-13: YouTube Supremacy Slice 2 (Audio Supremacy) + Slice 3 (NASA SVS Footage, Ollama Cache & Preflight)
- **Slice 2 (Audio Supremacy, per Xel `D4=A`):**
  - Unified `-2.0 dBFS` 192 kHz true-peak limiter ceiling (`DEFAULT_TRUE_PEAK_DB = -2.0`) across BOTH `original` and `mode_b` in `studio/assemble.py` and `studio/cli.py`, eliminating `+0.6 dBTP` clipping on `original`.
  - Enforced `TRUE_PEAK <= -1.0 dBTP` for BOTH channels in `studio/qc.py` and added backward-compatible `audio_inputs` provenance validation (preserving `expected_audio_inputs=1` legacy behavior).
  - Added strict SHA-256 allowlist module `studio/audio.py` (`RightsError("AUDIO_NOT_ALLOWLISTED")`, `AudioTrack`, `select_track`, `verify_track`, `validate_audio_inputs`), `studio/music_library.yaml` (`YT_AUDIO_LIBRARY` / `CC0` only), optional `Channel.music_mood` and `Channel.sfx_enabled` in `studio/config.py`, and sidechain-ducked `assemble.mix_audio_bed(...)` preserving voice duration within `<= 0.05s`.
  - Added adversarial Rule J tests in `tests/test_studio_audio.py`.
- **Slice 3 (`mode_b` NASA SVS Native-9:16 Footage, SQLite Frame Verdict Cache & Fail-Fast Ollama Preflight, per Xel `D3=A`):**
  - Added keyless NASA SVS adapter `studio/svs.py` (`search(query, *, vertical_first=True, limit=30)`) prioritizing native `1080x1920` vertical animations first.
  - Allowlisted `nasa_svs` ONLY (no ESO/JPL per `D3=A`, `strip_audio_always: true`) in `studio/rights_policy.yaml` and added `assess_svs_record()` in `studio/rights.py`.
  - Added `vision.ensure_ready(timeout=3.0)` (`OllamaUnavailable`), `vision.prompt_hash()`, and fail-fast `OLLAMA_UNREACHABLE` preflight at the start of `cmd_render` in `studio/cli.py` BEFORE creating any render directory.
  - Added additive SQLite `frame_verdicts(asset_key, t_bucket, prompt_hash, verdict_json, checked_at)` table + `get_frame_verdict`/`put_frame_verdict` helpers in `studio/ledger.py`, raised `MAX_RECORDS_PER_QUERY = 30`, and wired SVS vertical-first search + verdict caching in `studio/footage.py`.
  - Added full-frame `assemble.render_native_vertical_segment(...)` (unconditional `-an`, `sharp_coverage == 1.0`, optional subtle top-left `CAMERA`/`VISUALIZATION` provenance badge) and vertical coverage handling in `studio/qc.py`.
  - Added adversarial Rule J tests in `tests/test_studio_svs_footage.py`.

## 2026-12-13: YouTube Supremacy Slice 0 (ledger sync & manual-public policy) + Slice 1 (telemetry & retention ingestion)
- **Slice 0 (`studio sync` & `allow_manual_public`):**
  - Added `allow_manual_public: bool = True` to `Channel` in `studio/config.py`.
  - Updated `hazards()` and `sweep_channel()` in `studio/publish.py` and added `reconcile_uploads(name, ch, ledger, *, apply=False)` so manual `PRIVATE_SOAKING` -> `PUBLIC_MANUAL` flips reconcile cleanly without halting while real hazards (`REJECTED`, `FAILED`, `REGION_RESTRICTED`, `CHANNEL` mismatch, or `PRIVACY_CHANGED` when disabled) still latch `halts`. External/manual YouTube uploads are reported in `external_uploads` without mutating `uploads`.
  - Wired `python -m studio sync [--channel] [--apply]` in `studio/cli.py`.
  - Updated `tests/test_studio_publish.py::Cadence::test_real_channels_wait_24_hours` (`24.0`, per Xel `D1=A`) and added adversarial sync tests in `tests/test_studio_sync.py`.
- **Slice 1 (`studio telemetry` & retention drop-to-word mapping):**
  - Added additive SQLite tables `video_telemetry_snapshots`, `video_retention_drops`, and `experiments` plus query/write helpers in `studio/ledger.py`.
  - Added read-only `build_analytics_service(creds)` and `list_all_uploads(yt, channel_id)` (+ `ChannelAPI.list_uploads()`) in `studio/youtube.py`.
  - Added `studio/telemetry.py` (`pull_channel_telemetry`, `map_retention_drops`, `redact_secrets`) handling 48h `PENDING_ANALYTICS` lag, 403 `SCOPE_MISSING` degradation, retention drop-to-word/shot mapping, and secret redaction.
  - Wired `python -m studio telemetry [--channel] [--retention]` in `studio/cli.py` and added adversarial telemetry tests in `tests/test_studio_telemetry.py`.

## 2026-12-10: daily mode_b Short "Earth Twists Hurricanes" rendered (QC passed, not uploaded; channel now halted)
Scheduled "mode_b channel daily Short" run. No studio code changed (per the run notes). The Devin agent ended its turn
without a reply twice while the render was running; Jarvis finished the close-out by hand (due check, sweep, this
entry, stopping Ollama). No third agent run was started.
- **Script:** `studio_data/scripts/mode_b/2026-12-10-hurricane-earth-rotation-spin.json`, topic
  `hurricane-earth-rotation-spin` (new on this channel). 6 beats. `studio check` passed: 0 problems, narration
  estimate 37.5 s.
- **Numbers/evidence:** evidence gate ok, expanded sha `bda84ac7…67a8b3`. NASA page
  `https://science.nasa.gov/earth/natural-disasters/hurricanes-typhoons/hurricanes-the-greatest-storms-on-earth/`
  (snapshot sha256 `22849e75…b2c48`) proves heat and buoyancy, pressure/winds/moisture, the Coriolis spiral and air
  curving right.
- **First attempt failed:** folder `mode_b-hurricane-earth-rotation-spin-20261210T081205Z`, exit 1 after about 10
  minutes, because the Ollama frame-gate server on 127.0.0.1:11434 was not running; every frame check failed closed,
  so no footage was cleared. Not a studio bug. The partial folder was left in place. `ollama serve` was then started
  by the run.
- **Render `mode_b-hurricane-earth-rotation-spin-20261210T083353Z`: QC_PASSED** in the ledger, created
  2026-12-10T09:28:58Z after about 55 minutes, exit 0. QC: 41.433 s, voice/audio 40.825 s, -14.2 LUFS, true peak
  -1.9 dBTP, h264/aac, no problems, no black stretches. 13 shots, longest shot 3.767 s, longest visual hold 3.767 s,
  sharp coverage 0.625 in every shot, no same-looking cuts. Receipt evidence ok.
- **Upload:** no. `studio due --channel mode_b` said `due: false`: last claim 2026-12-09T06:41:02Z, next due
  2026-12-10T22:41:02Z (40 h minimum gap). `studio publish` was not run.
- **Sweep (`studio sweep`, 09:40 UTC):** mode_b 2 due: `f5maPLp4XdI` `hold_no_evidence`, stays private;
  `l8LWu_8ww0w` (the 2026-12-09 solar flare Short) `halt` with `PRIVACY_CHANGED:public`. **mode_b is now halted**
  (`SOAK_HAZARD`, halted_at 2026-12-10T09:40:36Z) and upload row `up-c37b6a29ed43` is `HAZARD`. original
  `skipped: halted`. Nothing was published or made public by the sweep, and `studio resume` was not run. The
  operator has to decide about the public solar flare video before mode_b can upload again.
- **Cost:** 2 ledger-counted YouTube API units today, both mode_b from the sweep: `channels.list` 1, `videos.list` 1.
  No `videos.insert` or `videos.update` units. Render/vision/voice used local compute only; monetary cost not
  measured.
- **Files changed:** the script above, the logged run files `studio_data/logs/20261210-render-modeb.cmd` and
  `studio_data/logs/20261210-render-modeb-attempt2.cmd` plus their logs, this entry. Render artifacts and ledger rows
  were generated by the studio. Ollama (`ollama serve`, started by this run) was stopped at the end.

## 2026-12-10: daily original Short "Milk up 41%: Not Just the Cow" rendered (QC passed, not uploaded)
Scheduled "original channel daily Short" run. PRIVATE-FIRST: nothing uploaded or made public for original; the channel remains
halted for the eggs SOAK_HAZARD and `studio resume` was not run. No studio code changed (per the run notes).
- **Script:** `studio_data/scripts/original/2026-12-10-milk-not-just-cow-price-spread.json`, topic
  `milk-not-just-cow-price-spread` (new; prior original topics were eggs, coffee, rent and ground beef). 6 beats.
  `studio check` passed: 0 problems, narration estimate 47.8 s. Milk was chosen over tomatoes because the tomato
  evidence did not match the BLS field-grown series.
- **Numbers/evidence:** BLS APU0000709112 milk: $2.91 Jan 2019 to $4.10 Oct 2026 (title expands to up 41%). BLS raw
  sha256 `33bf3f2c…93f91`. 8 expansion slots checked (4 data, 4 quoted); evidence ok, drawn ok, expanded sha
  `810fd8bd…60482`, drawn sha `e78c0782…403f`. USDA ERS page `https://www.ers.usda.gov/topics/animal-products/dairy`
  proves rising US milk production and larger farms' lower unit costs;
  `https://www.ers.usda.gov/data-products/price-spreads-from-farm-to-consumer` proves marketing services as a
  substantial part of consumer food prices (labor, energy, raw commodities).
- **Render `original-milk-not-just-cow-price-spread-20261210T083657Z`: QC_PASSED** in the ledger, created
  2026-12-10T08:39:02Z, exit 0. QC: 50.067 s, voice/audio 49.475 s, -13.4 LUFS, h264/aac, no problems, evidence ok,
  drawn ok. Not uploaded because original is halted (`SOAK_HAZARD`, video `3fLvVlPdSZM` found public on 2026-12-05);
  this was QC-only, as instructed.
- **Sweep (`studio sweep`, 09:40 UTC):** original `skipped: halted`. See the mode_b entry above for the mode_b result
  (that channel is now halted too). The operator still needs to decide what to do about the public eggs video before
  original can resume.
- **Cost:** no original-channel API calls; run total 2 ledger-counted YouTube API units (mode_b sweep). Render/voice
  used local compute only; monetary cost not measured.
- **Files changed:** the script above, the logged run file `studio_data/logs/20261210-render-original.cmd` plus its
  logs, this entry. Render artifacts and ledger rows were generated by the studio.

## 2026-12-09: daily mode_b Short "Solar Flares Hide a Giant Snap" (scheduled run; rendered, uploaded private)
Scheduled "mode_b channel daily Short" run. No studio code changed. The render and upload were run as logged background
processes because the calling tool kills long synchronous commands; both exit codes were 0.
- **Script:** `studio_data/scripts/mode_b/2026-12-09-solar-flare-magnetic-snap.json`, topic `solar-flare-magnetic-snap`
  (new on this channel). 6 beats, no compare picture. `studio check` passed: 0 problems, narration estimate 39.7 s.
- **Numbers/evidence:** the only viewer-facing number is 20,000 years, inside quote slots. 5 quote expansion slots,
  evidence gate ok, expanded sha `9e8d78bc…dc3628`. NASA MMS page
  `https://www.nasa.gov/missions/mms/scientists-with-nasas-mms-mission-crack-60-year-mystery-of-fast-magnetic-explosions/`
  (snapshot sha256 `ee99c90c…2711d`) proves the world-power number and magnetic reconnection converting magnetic energy
  into heat and acceleration; `https://science.nasa.gov/sun/solar-storms-and-flares/` (snapshot sha256 `6211029d…58d2f`)
  proves the equator/poles twisting and snap-and-reconnect mechanism.
- **Render `mode_b-solar-flare-magnetic-snap-20261209T062503Z`: QC_PASSED** in the ledger, created
  2026-12-09T06:40:12Z after about 15 minutes. QC: 42.167 s, voice/audio 41.475 s, -14.1 LUFS, true peak -1.9 dBTP,
  h264/aac, no problems, no black stretches. 13/13 shots are NASA video, longest shot 3.833 s, longest visual hold
  3.834 s, sharp coverage 0.625 in every shot, no same-looking cuts. Receipt fit: 13/13 MATCH; evidence ok.
- **Upload:** yes, private by design. `studio publish` uploaded `l8LWu_8ww0w` (upload row `up-c37b6a29ed43`) at
  2026-12-09T06:41:16Z to the pinned mode_b channel; status after the sweep is `PRIVATE_SOAKING`. Nothing was made
  public by hand.
- **Sweep (`studio sweep`, 06:43 UTC):** mode_b 1 due: old sun-corona upload `f5maPLp4XdI` `hold_no_evidence`, so it
  stays private; original `skipped: halted`. Nothing was published or made public by the sweep.
- **Cost:** 4 ledger-counted YouTube API units today: `channels.list` 2 (publish verify and sweep verify),
  `videos.insert` 1, `videos.list` 1. No `videos.update` units. Render/vision/voice used local compute only; monetary
  cost not measured.
- **Files changed:** the script above, the logged run files `studio_data/logs/20261209-render-modeb.cmd` and
  `studio_data/logs/20261209-publish-modeb.cmd` plus their logs, this entry. Render artifacts and ledger rows were
  generated by the studio. No code changed.

## 2026-12-09: daily original Short "Coffee up 122%: The Weather Chain" rendered (QC passed, not uploaded)
Scheduled "original channel daily Short" run. PRIVATE-FIRST: nothing uploaded or made public for original; the channel remains
halted for the eggs SOAK_HAZARD and `studio resume` was not run. No studio code changed.
- **Script:** `studio_data/scripts/original/2026-12-09-coffee-import-weather-chain.json`, topic
  `coffee-import-weather-chain` (new; prior original uploads/renders were eggs, ground beef and rent). 6 beats:
  counter, card, line, card, card, card. `studio check` passed: 0 problems, narration estimate 36.9 s.
- **Numbers/evidence:** BLS APU0000717311 coffee, 100%, ground roast, all sizes, per lb.: $4.17 Oct 2019 to $9.25
  Oct 2026 (title expands to up 122%); the counter uses those endpoints and the line uses Jun 2024 to Oct 2026. BLS
  raw sha256 `34b5d0ad…5382a` (cache fetched 2026-12-05T07:30:25Z). 7 expansion slots checked (4 data, 3 quoted);
  evidence ok, drawn ok, expanded sha `dc7e5d3e…52dd9`, drawn sha `533ed87e…f3716`. USDA ERS page
  `https://www.ers.usda.gov/data-products/charts-of-note/90186` (snapshot sha256 `ab81d0f4…c8f1`) proves minimal US
  production and imports; `https://www.ers.usda.gov/data-products/charts-of-note/110079` (snapshot sha256
  `239395e2…9813`) proves the 2023 Colombia fertilizer / Brazil drought upward-price-pressure chain.
- **Render `original-coffee-import-weather-chain-20261209T064201Z`: QC_PASSED** in the ledger, created
  2026-12-09T06:42:40Z. QC: 38.7 s, voice/audio 38.1 s, -13.3 LUFS, h264/aac, no problems, no black stretches,
  evidence ok, drawn ok. Not uploaded because original is halted (`SOAK_HAZARD`, video `3fLvVlPdSZM` found public on
  2026-12-05); this was QC-only, as instructed.
- **Sweep (`studio sweep`, 06:43 UTC):** mode_b 1 due: `f5maPLp4XdI` `hold_no_evidence`, so it stays private;
  original `skipped: halted`. Nothing was published or made public by the sweep. The operator still needs to decide
  what to do about the public eggs video before original can resume.
- **Cost:** same run total, 4 ledger-counted YouTube API units today: `channels.list` 2, `videos.insert` 1,
  `videos.list` 1; no original-channel API calls and no `videos.update` units. Render/voice used local compute only;
  monetary cost not measured.
- **Files changed:** the script above, the logged run file `studio_data/logs/20261209-render-original.cmd` plus its
  logs, this entry. Render artifacts and ledger rows were generated by the studio. No code changed.

## 2026-12-06: daily mode_b Short "Auroras Glow Green. Why?" (scheduled run; rendered, not uploaded)
Scheduled "mode_b channel daily Short" run, finished after the earlier agent stopped mid-run; no second render was started.
PRIVATE-FIRST: nothing uploaded or made public.
- **Script:** `studio_data/scripts/mode_b/2026-12-06-aurora-green-oxygen-light.json`, topic `aurora-green-oxygen-light`.
  The surviving first render ran about 23 minutes and completed at 2026-12-06T07:34:53Z.
- **Render `mode_b-aurora-green-oxygen-light-20261206T071159Z`: QC_PASSED** in the ledger. Re-measured with the
  studio QC gates: 33.133 s, -14.2 LUFS, true peak -1.9 dBTP, h264/aac, 12 shots, longest shot/visual hold 3.633 s,
  sharp coverage 0.625 in every shot, no black stretches, no audio gaps, no same-looking cuts. Contact sheet: 12/12
  MATCH (model judgement).
- **Numbers/evidence:** 4 of 4 distinct numbers in viewer-facing surfaces (60, 120, 100, 200) sit inside quote slots
  and are proven from saved nasa.gov snapshots; no unproven numeric occurrence was found. `studio recheck` passed from
  stored snapshots only, expanded sha `8628d21e…c1ba2c`. Sources: `https://science.nasa.gov/sun/auroras/`
  (snapshot sha256 `99c4eb23…1a4141`, fetched 2026-12-06T07:02:24Z) proves the green altitude range and the solar-wind
  energy mechanism; `https://eol.jsc.nasa.gov/Collections/EarthObservatory/articles/Green_Aurora_Seen_from_the_Space_Station.htm`
  (snapshot sha256 `3caffb64…8a8ecc`, fetched 2026-12-06T07:03:40Z) proves emission when atoms return to their original state.
- **Odd, not a gate failure:** no `asset_key` repeats across the 12 shots. Two adjacent Kennedy Space Center shots are
  distinct assets but share the title "Aurora Borealis at Kennedy Space Center". The vision fit check looks generous on
  indirect or abstract matches; most clearly, shot 11 is described as a red aurora over an industrial area while the line
  says oxygen glows green, yet the model marked it MATCH.
- **Sweep (`studio sweep`, 08:50 UTC):** mode_b 1 due: `f5maPLp4XdI` `hold_no_evidence`, so it stays private; original
  `skipped: halted`. Nothing uploaded or made public by this run.
- **Cost:** 2 YouTube API units in this finishing pass (`channels.list` 1, `videos.list` 1); 4 units total in today's
  ledger including the earlier agent's sweep. No `videos.insert` or `videos.update` units. Render/vision/voice used local
  compute only; monetary cost not measured.
- **Files changed:** this entry; the render receipt in its folder and in the ledger gained `rechecked_at` from
  `studio recheck`. No code changed.

## 2026-12-06: daily original Short "rent / lease lag" rendered (QC passed); line-label placement fixed
Scheduled "original channel daily Short" run. PRIVATE-FIRST: nothing uploaded or made public.
- **Script:** `studio_data/scripts/original/2026-12-06-rent-lease-lag-index.json`, topic `rent-lease-lag-index`
  (new; only eggs had an upload row and ground beef was used in a render). 6 beats: counter, card, line, card, card, card.
  `studio check` passed after exact-quote and length corrections: 0 problems, narration estimate 50.0 s.
- **Numbers/evidence:** BLS CUUR0000SEHA rent of primary residence, 330.6 Jun 2019 -> 451.5 Oct 2026,
  with Apr 2025 433.0 marked; title/hook/description expand to 37%. Federal Reserve Monetary Policy Report June 2025
  quotes housing inflation "4.2 percent" vs "5.7 percent" and the market-rent lag mechanism. 6 expansion slots checked
  (4 data, 2 quoted spans); evidence and drawn checks ok in the render receipt.
- **Studio code:** `studio/charts.py` `_place_value` now searches a general offset grid when the preferred moving-value
  positions are all blocked, and raises `VALUE_LABEL_NOWHERE` if none is clean. Illness fixed: the placement mechanism
  could exhaust its fixed candidates and silently keep a label on the plotted line. The fallback runs only after those
  candidates fail; `_place_value` has one caller, `line()`. Verification: `py_compile` passed, and the input that failed
  before (`TEXT_ON_LINE:'451.5'` in `seg_02_0.mp4`) rendered cleanly end to end.
- **Render `original-rent-lease-lag-index-20261206T075416Z`: QC_PASSED**, 51.667 s (voice 51.05 s), -13.4 LUFS
  (-16.2 + 2.2 dB), h264/aac, no problems, evidence ok, drawn ok. Not uploaded.
  Left on disk, not valid ledger renders: `...T074552Z` (calling tool killed the first long synchronous render) and
  `...T074826Z` (pre-fix layout failure). The successful render was run as a logged background batch because the
  synchronous calling tool kills long renders; its exit code was 0.
- **Sweep:** mode_b `f5maPLp4XdI` `hold_no_evidence`; original `skipped: halted`. The prior eggs SOAK_HAZARD remains
  untouched for the operator: `3fLvVlPdSZM` was found public yesterday, and `studio resume --channel original` still
  needs an operator decision after investigating why.
- **Files changed:** the script above, `studio/charts.py`, this entry.

## 2026-12-05: daily original Short "ground beef / cattle herd" rendered (QC passed, not uploaded); sweep halted original
Scheduled "original channel daily Short" run. No studio code changed.
- **Script:** `studio_data/scripts/original/2026-12-05-ground-beef-cattle-herd.json`, topic `ground-beef-shrinking-cattle-herd`
  (new; only eggs was used). Story type: follow-the-cause (cattle cycle). Length arm SHORT (eggs was 50.1 s):
  `studio check` estimate 39.5 s after cutting a beat (first draft 45.3 s). 6 beats: counter, card, card, line, card, card.
- **Numbers (8 slots, all proven):** BLS APU0000703112 ground beef $3.81 Jun 2019 -> $6.92 Aug 2026 (counter, title,
  hook, description; line 2023-01..2026-08). ERS Cattle & Beef Sector at a Glance: "As of January 1, 2025, the herd has
  decreased by 8 percent since the peak to 86.7 million cattle head." and "...fewer cows and heifers are destined for
  slaughter." `studio check` ok on the first draft; no gate problems.
- **Render `original-ground-beef-shrinking-cattle-herd-20261205T073320Z`: QC_PASSED**, 39.93 s (voice 39.35 s), -13.3 LUFS
  (-15.8 + 1.8 dB), no problems, drawn check ok. Not uploaded (`studio due`: original not due until 2026-12-05 18:57 UTC).
  Left on disk: `...T073215Z`, a first attempt killed by the calling tool's time limit at beat 4 (never in the ledger).
- **Sweep:** mode_b `f5maPLp4XdI` hold_no_evidence (as before). **original HALTED (SOAK_HAZARD): `3fLvVlPdSZM` (eggs) is
  already `public` on YouTube (`PRIVACY_CHANGED:public`)**; the sweep did not publish it, it found it public and halted.
  Upload row now HAZARD. Left for the operator (`studio resume --channel original` only after checking why it is public).

## 2026-12-05: daily mode_b Short "Why do sunspots look black?" (scheduled run; rendered, not uploaded)
- **Script:** `studio_data/scripts/mode_b/2026-12-05-sunspots-dark-but-hot.json`, topic `sunspots-dark-but-hot`
  (new; used topics: sun corona, neutron star). 7 beats, no compare picture. `studio check` ok: 0 problems,
  narration estimate 43.7 s (STANDARD arm). 2 quoted numbers, both from nasa.gov pages: "around 6,500 degrees
  Fahrenheit" (spaceplace.nasa.gov/solar-activity/) and "about 10,000 degrees Fahrenheit" (science.nasa.gov/sun/facts/);
  other facts quote science.nasa.gov/sun/sunspots/. First check refused `{q:spot|around 6,500 ...}` with
  SPAN_START_NOT_CLAUSE (the page glues the em dash: "though—around"), so the whole sentence is quoted.
- **CLI note:** render is `studio render --channel mode_b --script <path>` (no positional arguments).
- **Environment:** the first render attempt found Ollama not running (127.0.0.1:11434 refused; every frame-gate call
  failed closed). Started the installed `ollama serve` (qwen3-vl:4b present) and stopped that first attempt; its
  render folder is left in place. Render attempt 2 ran ~90 min, mostly the frame gate refusing SDO sunspot clips for
  on-screen text.
- **Result:** render `mode_b-sunspots-dark-but-hot-20261205T070659Z` (`studio_data/renders/.../final.mp4`), ledger
  status QC_PASSED, no problems: 45.6 s (voice 44.95 s), -14.2 LUFS (3 passes from -16.0), true peak -1.9 dBTP,
  14 shots, longest shot/visual hold 3.77 s, sharp picture 0.625 in every shot, no same-look cuts. Evidence ok:
  5 sourced facts, both numbers (6,500 and 10,000 degrees Fahrenheit) proven from snapshotted nasa.gov pages.
  Contact sheet: 14/14 MATCH (model judgement); beat 6 reused 2 clips ("second round"). Not uploaded.
- **Sweep (`studio sweep`, 10:32 local):** mode_b 1 due: `f5maPLp4XdI` (sun corona) `hold_no_evidence`, nothing
  published; original `skipped: halted`. Nothing uploaded or made public by this run (daily_cap 1, private-first).
- **Files changed:** the script above, this entry. No code changed.

## 2026-12-04/05: mode_b picture and sound review of the neutron-star Short (built, tested, rendered; not published)
Review of render `mode_b-neutron-star-sugar-cube-weight-20261204T185827Z` (the one sent to the operator). Six items;
each is now a pipeline rule with a measured QC check, not a fix to this one video. Original channel (The Price Tag)
untouched: every new step runs only for `kind == "mode_b"`. Backups of every file changed after the lane header:
`backups/2026-12-04_mode_b_review/` (taken 21:41, before the first edit).
- **1. Fill the frame (QC `SHARP_COVERAGE`, needs >= 60% of the height in every shot).**
  - Illness: the sharp picture was the source scaled to 1.3x the frame width (`scale=1404:-2`), so a 16:9 clip
    covered 790 of 1920 rows (stills the same: zoompan to 1404x790); the rest was the blurred copy.
  - Fix: one band geometry for video and stills, `media.BAND_H = 1200` rows (62.5%), source scaled to cover the band
    and centre-cropped (`BAND_CROP`); stills zoom inside the same band.
  - Measure (`media.sharp_coverage`): a random-noise test pattern of the shot's own source size is pushed through
    the shot's own renderer, and rows with sharp detail are counted (blurred rows score < 2, sharp ~60, threshold 12).
    Before -> after: 16:9 video and stills 0.411 -> 0.625; 1280x720, portrait and square video 0.625. QC fails
    closed: an unmeasured shot counts as 0.
- **2. No shot over 4 s (QC `SHOT_TOO_LONG` and `VISUAL_HOLD`).**
  - `assemble.MAX_SHOT_SEC = 4.0`; `sub_shots` splits every beat into shots of at most 4 s (was up to 4.2 s).
  - Two NASA ids can hold the same animation, so a cut between them is invisible (the review's "one picture runs
    on"). `media.same_look` compares the sharp band just before and after a cut (grey correlation >= 0.55 AND colour
    overlap >= 0.60; calibrated on the 12 cuts of the reviewed render). The picker skips a candidate that looks like
    the previous shot, and QC joins shots across same-looking cuts and fails if the joined picture runs over 4 s.
- **3. Each shot fits its line (vision fit check; contact sheet).**
  - `assemble.shot_lines` gives every shot the words spoken over it. `vision.check_fit` (separate call from the
    unchanged safety prompt) asks the local model whether the frame shows hardware and whether it shows what the
    line says. Hardware (spacecraft, satellite, telescope, instrument, rocket, ...) is refused unless the line names
    such a thing (`vision.about_hardware`). The picker takes the first matching shot; when nothing for the query
    matches, it uses a safe shot without hardware and the sheet marks it NO MATCH. Fails closed.
  - Measured on the 13 shots of the reviewed render: the 4 hardware shots (NICER/SEXTANT/ISS) flagged hardware and not
    matching; pulsar and jet shots matched; two abstract shots (green blobs, gold ring) passed: the model is lenient
    on abstract pictures. Model judgement, not a measurement.
  - `sheet.make` writes `contact_sheet.jpg` (one still per shot: time, MATCH/NO MATCH, safe, hardware, the line, what
    the model sees) and `shots.json` into every mode_b render folder.
- **4. Scale picture (`script.compare`, new `studio/scale.py`).** Optional, mode_b only: a balance drawn by the
  pipeline with the small thing (cube or sphere) on one pan, the big thing (mountain or city) on the other, and the
  figure above. Shown over the first 2 s and over the closing sentence (`assemble.overlay_graphic`). Checked before
  rendering (`scale.compare_problems`, in `studio check` and `studio render`): the figure must be a `{q:fid|clause}`
  excerpt of a clause spoken in beat 1 (same rule and same `evidence.excerpt_problems` as `hook_text`; evidence.py
  itself unchanged), and both labels must be spoken in beat 1. Refuses a wrong figure, a figure from another beat and
  an unspoken label (tests).
- **5. Sound (QC `TRUE_PEAK`, at or under -1 dBTP).**
  - Illness: `normalize_loudness` used `alimiter` with its default `level=true`, which auto-levels the output back up
    to 0 dBFS, so the limiter clipped instead of protecting: the reviewed render peaks at +0.6 dBTP.
  - Fix (mode_b only): gain, then `alimiter level=false` at 192 kHz with a -2.0 dBFS ceiling
    (`cli.MODE_B_CEILING_DB`). The original channel keeps its old path (the lane forbids changing its behaviour): its
    renders still have the same defect (eggs render +0.6 dBTP) and need the same fix by whoever owns that lane.
  - Music: none added. No track with clean rights exists in the workspace and QC allows only the voice
    (`AUDIO_INPUTS`).
- **6. Wording.** Beat 6 "the densest object known" (was "the most dense object known"), beat 5 "crushing together
  protons and electrons into neutrons". Both sentences are now free words; the facts `core` and `city` stay as
  sources. Numbers unchanged; voice made again.
- **Network blips:** render attempt `...20261204T195517Z` died on a DNS failure (`images-api.nasa.gov`
  NameResolutionError). `footage._retry` retries NASA search, collection and download twice (5 s, 20 s) on
  connection errors and timeouts only; downloads write to `.part` and rename.
- **First full render with items 1-6 (`...20261204T200034Z`, kept as the "before" of the two fixes below):** QC
  passed: 42.97 s, 14 shots, longest shot 3.73 s, longest visual hold 3.73 s (no cut looked the same), sharp
  picture 0.625 in every shot, true peak -1.9 dBTP, -14.8 LUFS, scale picture at 0.00-2.00 s and 39.15-42.33 s.
  Its contact sheet showed two defects, both fixed as classes:
  - **Fallback off the subject:** 8 of 14 shots were NO MATCH, and at least two were not even the beat's subject:
    an exoplanet volcano under "a massive star runs out of fuel" and a TESS star field with camera seams under
    "supernova". Illness: the fallback took any safe shot without hardware. Now (`footage._frames_ok`,
    `topic`) a frame that does not fit the line is asked a second time, whether it shows the beat's query ("massive
    star"); if not, the shot is refused. A fallback may miss the sentence, never the subject.
  - **Loudness 0.8 LU under the target:** the limiter (which now really limits) took back what the gain added
    (-15.8 + 1.8 dB -> -14.8). `assemble._limited_gain` now measures each pass and re-encodes the untouched input with
    the corrected gain, up to 3 passes, stopping within 0.3 LU; a pass counts only if its own true peak is within the
    QC limit (`qc.MAX_TRUE_PEAK_DB`, passed from cli), since QC measures that same file. Speech-like test signal:
    -14.7 (one pass) -> within 0.5 LU of -14, peak <= -1 dBTP. The original channel's step is byte-for-byte the old
    code.
  - Also seen, not fixed (model judgement): shot 6, a mostly grey "This Week @NASA" frame from the "pulsar" results,
    was judged a MATCH ("diagram of atom") by the model.
- **One beat ended the whole render (attempt `...20261204T205519Z`, after the subject rule):** nothing among the
  "pulsar" results passed for the first shot of beat 3 (captions in the random segments of the Fermi pulsar clip,
  people, JPL, hardware; the one safe still did not show a pulsar), and `LookupError` ended the render. Illness: a
  beat's first shot had no fallback at all, later shots only the same query. Now `footage.pick_shot` tries the
  beat's own query, then the same query allowing assets the Short already used, then the Short's other footage
  queries nearest beat first (`footage.nearest_first`), allowing reuse. Every gate still applies and the shot must
  show the subject of the query it came from; the render fails only when all of them fail. The receipt, `shots.json`
  and the contact sheet ("from: ...") record which query each shot came from.
- **Found, not fixed (model, Ollama 0.40.21):** `qwen3-vl:4b` thinks even with `"think": false` (every answer
  carries a `thinking` block). On an ambiguous question it thinks until the length limit and returns empty content:
  reproduced with the topic question "supernova explosion" on `GSFC_20171208_Archive_e001060` (2921 tokens,
  `done_reason: length`); the line question on the same frame answers normally (444 tokens). The check fails closed
  (the candidate is refused), so the cost is time and a lost candidate, never an unsafe shot. Only this model is
  installed; installing another is outside this lane.
- **The render for review (`studio_data/renders/mode_b-neutron-star-sugar-cube-weight-20261204T212007Z/final.mp4`,
  all fixes above, not published):** QC passed, no problems. Before (`...T185827Z`) -> after:
  - length 43.37 s -> 42.97 s; longest shot 4.2 s -> 3.73 s; longest visual hold 3.73 s (13 cuts, none looked the
    same; highest grey correlation 0.65 with colour overlap 0.36);
  - sharp picture 0.411 -> 0.625 of the height in all 14 shots;
  - true peak +0.6 -> -1.9 dBTP; loudness -13.3 -> -14.1 LUFS (passes: -14.8, -14.3, -14.1, peak -1.9 each);
  - scale picture at 0.00-2.00 s and 39.17-42.33 s; captions without bracket halves;
  - shots (contact sheet `contact_sheet.jpg`, `shots.json` in the folder): 8 MATCH, 6 NO MATCH; every NO MATCH shot
    was judged by the model to show its beat's subject; no hardware, no people, no volcano. Beat 3 and two shots of
    beat 5 came from the reuse round, so two clips appear three times each (Fermi pulsar simulation: shots 4, 6, 7;
    IXPE: shots 2, 10, 12). Repetition across non-adjacent shots is not measured by any gate.
- **Tests:** `tests/test_studio_mode_b_picture.py` (new, 22 tests: fill the frame, no long holds, picture matches the
  words and the subject, no beat ends the render, network blips, the scale picture, headroom and loudness on
  target), red before (24 errors on the old code; the subject, loudness and fallback tests red against the code
  before them), green after.
  `tests/test_studio_gates.py::test_sub_shots_cap_length` now expects 4 shots of at most 4 s. Full suite
  146/146 OK (was 141 before the subject, loudness and fallback fixes).
- **Files changed:** studio/media.py, studio/vision.py, studio/footage.py, studio/assemble.py, studio/script.py,
  studio/qc.py, studio/cli.py (mode_b path only), studio/themes/mode_b.md, studio/scale.py (new), studio/sheet.py
  (new), tests/test_studio_mode_b_picture.py (new), tests/test_studio_gates.py, CHANGELOG.md,
  studio_data/scripts/mode_b/2026-12-04-neutron-star-sugar-cube.json, handoff.md (new, short hand-over). Not touched: publish.py, youtube.py,
  rights.py, rights_policy.yaml, evidence.py, the ledger by hand, existing render folders.
- **Render folders left from this work (not deleted, per the lane):** `...T185656Z` (stopped: predates the caption
  fix), `...T195517Z` (DNS failure), `...T200034Z` (complete, QC passed; superseded by the subject and
  loudness fixes; the operator, pointed to it, said "i like it"), `...T205519Z` (ended at beat 3: no fallback,
  fixed above).
- **Not measured:** whether the subject sits inside the sharp band (only the fit check on the band frame); fit and
  hardware verdicts are model judgement; the same-look thresholds come from one render's 12 cuts; motion, pacing and
  the transitions were not reviewed by eye; loudness was measured by ffmpeg ebur128 only; repeated clips across
  non-adjacent shots; the original channel's +0.6 dBTP clipping is reported, not changed (outside this lane).

## 2026-12-04: final mux froze on the neutron-star render; captions showed bracket halves (built, tested, measured)
- **Symptom:** neutron-star render attempt 3 had footage for all 6 beats, then `[3/5] assemble` ran 30 minutes and
  died with `subprocess.TimeoutExpired` (the mux's 1800 s limit). Earlier renders spent about 45 s there.
- **Root cause (reproduced on copies of the same inputs, ffmpeg 9.1):** `assemble.final_mux` put the video chain
  (`ass`) and the voice chain (`loudnorm`, `aresample`, endless `apad`) in ONE `-filter_complex` graph and left the
  ending to `-shortest`. With this render's video, ffmpeg put six ~3 s jumps into the audio timestamps (3 s =
  loudnorm's lookahead) and stopped feeding the video at frame 1118 of 1301 (37.3 s); the endless pad kept writing
  silence (9 hours of audio in 90 s) and `-shortest` never saw the video end. Isolated by swapping inputs: this
  render's `video_noaudio.mp4` triggers it with either voice; the Sun render's video does not; the voice chain alone
  has no jumps; the same chains in two separate graphs have none. The joined video itself has no timestamp jumps.
  Why ffmpeg schedules this one video differently is not established; the coupling that lets it break the audio is.
- **Fix:** video and voice in separate filtergraphs (`-filter:v ass=...`, `-filter:a loudnorm,...`), and the voice
  padded to exactly the video's measured length (`apad=whole_dur=<video seconds>`) instead of forever. `-shortest`
  stays but no longer has to end an endless stream.
- **New QC checks (the defect passed every old check except time):** `AV_LENGTH` (audio and video lengths differ by
  more than 0.5 s) and `AUDIO_GAPS` (any jump over 0.5 s in the audio timestamps; `media.audio_pts_gaps`). Good
  renders measured: one ~0.09 s step near the end (loudnorm's flush), audio within 0.03 s of the video.
- **Measured (new mux on copies of real render inputs):**
  - neutron star: froze at 1118/1301 frames (30 min timeout) -> 12.9 s, 1301 frames, audio 43.36 s vs video 43.37 s,
    0 jumps, -13.3 LUFS, QC passes;
  - Sun corona and eggs (consequence check): the same frame counts and audio lengths as their existing finals, 0
    jumps, QC passes. Their existing finals pass the new checks too, and so do the two uploaded renders
    (`mode_b-sun-corona-hotter-than-surface-20261203T214503Z` = f5maPLp4XdI: audio 49.80 s = video 49.80 s, 0 jumps;
    `original-eggs-price-spike-and-slow-fall-20261204T023725Z` = 3fLvVlPdSZM): the defect never reached YouTube.
- **Captions showed bracket halves:** NASA's quote "(or 1 billion tons)" was split over 3-word caption lines, so
  viewers read "(OR" and then "1 BILLION TONS)". Captions now drop `( ) [ ]` when drawn (`assemble._caption_text`);
  the voice, the word order, the highlight and the evidence check (`values.guard` runs on the undropped text) are
  unchanged.
- **Tests:** `tests/test_studio_mux.py` (5: a 3 s audio jump and a long audio are refused, clean audio passes, the
  mux keeps the voice in its own graph with a finite pad, a real mux of generated inputs gives equal lengths and no
  jumps) and one caption test (no bracket reaches the screen; words and highlights intact). Red before, green after.
  Full suite 124/124 OK.

## 2026-12-04: frame gate: drawn people allowed; NASA stills finally checkable (built, tested, measured)
- **Drawn people (operator decision):** the operator showed the illustrated couple by a lake (NASA eclipse promo)
  and said such people are fine. `face` and `person` now ask about REAL (filmed or photographed) people only;
  "Drawn, cartoon or animated people/faces do not count." Measured on the same cached frames, Ollama 0.40.21:
  drawn couple 3/3 refused -> 0/3; real cleanroom technicians 16/16 -> 16/16 still refused; hands-only frames
  unchanged (pass). In the neutron-star render the gate still refused real people (SEXTANT and NICER cleanroom
  b-roll). The mode_b brief says the same. Test pins both flag lines.
- **Stills were never checkable (found by the neutron-star render; illness in `media.grab_frame`):**
  - Symptom: every NASA image was refused with "frame grab failed at 0.00s: b''", so `pick_for_beat`'s image
    fallback could never pass; the first neutron-star render died with "no cleared footage for query 'pulsar'"
    after all pulsar videos (text/logo/people) and all 12 pulsar stills (grab failed) were refused. All earlier
    renders used video only.
  - Root cause (reproduced): `ffmpeg -ss 0.000 -i still.jpg ...` encodes nothing ("Output file is empty, nothing
    was encoded"); the same command without `-ss` gives the frame.
  - Fix: seek only when there is somewhere to seek to (`t > 0`); for a video, t <= 0 is its first frame either way.
  - Measured: the 10 NASA stills in `studio_data/cache` 0/10 -> 10/10 grabbed. Tests: a generated JPEG (red before,
    green after) and a generated video at t=0 and t=1.5.
- **Side effect caught and fixed (tiny date stamps):** with the "drawn" wording the model began refusing 5 SDO frames
  (`GSFC_20160129_Dynamic_m12104_Magnetic`) for `text` because of a small "2014 Jun 28" corner stamp. The `text` line
  now names it: "Ignore only tiny instrument labels and small date or time stamps in a corner (such as "2014 Jun 28")".
  Measured: those 5 frames 5/5 refused -> 0/5; the frames with real on-screen text 7/7 and the title card 1/1 still
  refused. Test pins the wording.
- **Final regression (all 177 cached frames from every mode_b receipt, final prompt, Ollama 0.40.21, 0 errors):**
  18 refused = the 16/16 cleanroom-technician frames (real people), 1 title card ("CORONAL HEATING PROBLEM", text)
  and 1 fully black frame (blank). Every other frame passes: Sun, SDO, Parker and eclipse footage, the drawn couple
  (3/3 now pass) and the 5 date-stamp frames. Against the hands-only prompt (21 refused) the only changes are the 3
  drawn-couple frames.
- **Neutron-star Short (operator asked for it, to upload by hand; nothing published):**
  - Attempt 2 died at beat 6 with "no cleared footage for query 'magnetar'" (every magnetar result refused by the
    rights or frame gate). The script's footage queries were changed to words NASA's library has cleared material
    for (checked by searching first: "supernova explosion" 9 rights-cleared videos, "gamma-ray burst" 7).
  - Attempt 3: all 6 beats found footage. The frame gate refused 77 frames on the way, 23 of them for real people
    (Swift and NICER cleanroom b-roll, KSC cleanroom stills). Flags across the 77: text 60 (26 of them a "NASA
    Animation" label, the rest captions and data panels), person 23, logo 11, face 9, blank 3. It then froze in the
    final mux (entry above).
- **Left on disk:** `studio_data/renders/mode_b-neutron-star-sugar-cube-weight-20261204T173847Z`, `...T174814Z`,
  `...T180505Z` and `...T185656Z` (failed or stopped attempts 1-4, never recorded in the ledger).

## 2026-12-04: one Short per channel every 40 hours (operator decision; built, tested, measured)
- **Asked:** "one video every 40 hours" instead of one a day. Read as per channel (both channels, one setting each).
- **Before:** the 40-hour rhythm had nowhere to live. The daily writer tasks stopped on their own prompt rule
  ("claimed_at within the last 20 hours"), and the tool only enforced `daily_cap` (uploads in a rolling 24 h).
- **Change (one rule, two users):**
  - `channels.yaml`: `min_gap_hours: 40` for mode_b and original (new optional `Channel.min_gap_hours`, default 0 =
    no gap, only `daily_cap`).
  - `publish._slot` counts hours from the channel's last upload claim (a claim released before any upload does not
    count). The upload claim refuses inside the gap (`MIN_GAP: ... next allowed at ...`) before any API call, and
    the new read-only `studio due --channel X` prints the same answer (`due`, `last_claimed_at`, `next_due_at`).
  - Scheduled tasks (desktop app): `shorts-writer-mode-b` now runs every 4 hours on the hour, `shorts-writer-original`
    every 4 hours from 02:00 (so two renders never overlap). Step 2 of both prompts is now `studio due`: not due ->
    stop with "not due until ...". Nothing else in the prompts changed. A run missed while the computer sleeps is
    simply caught by the next check, so the real gap is 40-44 hours.
- **Measured (real ledger, `studio due`):** mode_b last claim 2026-12-03 22:16 UTC -> next due 2026-12-05 14:16 UTC
  (16:16 local); original last claim 2026-12-04 02:57 UTC -> next due 2026-12-05 18:57 UTC (20:57 local).
- **Unchanged:** the 24 h private soak and the sweep at 15:05 / 21:05 that makes clean uploads public.
- **Tests:** 6 new in `tests/test_studio_publish.py` (real channels are 40 h; no upload yet = due; due only after
  the gap, to the minute; released claims and the other channel do not count; no gap = always due; the upload is
  refused inside the gap with 0 API calls, even when `daily_cap` would allow it). Red before, green after. Full
  suite 114/114 OK.
- **Checked while here:** the mode_b numbers rule does not block the neutron-star idea: NASA's own page says "One
  sugar cube of neutron star material would weigh about 1 trillion kilograms (or 1 billion tons) on Earth - about
  as much as a mountain" (imagine.gsfc.nasa.gov, read with `studio source`).

## 2026-12-04: mode_b frame gate asks about people, not only faces (built, tested, measured on real frames)
- **The miss:** render `mode_b-sun-corona-v3-gate-measure-20261204T023923Z` shows cleanroom technicians in goggles
  at about 25-28 s (beat 4, shot 2: `GSFC_20171206_Parker_m12795_LaserTesting_BROLL` from 59.918 s for 3.867 s).
  The mode_b brief refuses faces and says to avoid people on screen.
- **Where it broke (measured):** not the sampling and not the window. The gate checked 4 frames spread over exactly
  the segment that was cut (`footage._frames_ok` and `media.render_video_segment` use the same start and length). On
  all 4 the vision model described people ("person in white suit", "lab technicians in white coats") and still
  answered `face: false`, because the only question about people was "a human face is clearly visible as a main
  subject". Covered faces, silhouettes, people seen from behind or small in the frame are not that. Re-run live on
  the same frames: same answers (temperature 0). The "known limits" note in the entry below ("the gate samples
  frames") named the wrong suspect.
- **The class, not one asset:** the 5 mode_b renders so far hold 177 frames the gate cleared. People are in 4 of
  their shots: the cleanroom shot (in 4 renders), two people by a lake (`GSFC_20170621_Eclipse_m12551_Promo`) and
  hands at a campfire (`GSFC_20180725_Parker_m12903_CoronalHeating` and `..._Short`).
- **Fix (`studio/vision.py`, no asset named anywhere):**
  - New flag `person`: true if any person is visible anywhere in the frame, even small, blurred, in silhouette, seen
    from behind or partly hidden, and even if the face is covered (lab coats, cleanroom suits, masks, goggles,
    helmets, spacesuits count). `face` is kept as it was.
  - One `FLAGS` tuple builds the JSON schema and the verdict, so a flag can no longer be asked and then ignored.
  - The verdict fails closed: a frame passes only if every flag is answered with a real `false`. Before, a missing
    or null flag passed (measured with a faked answer: `logo` missing -> ok=True), against the module's own "fails
    closed" docstring. And an `ok` key in the model's answer could overwrite the verdict; the verdict is now written
    last.
- **Measured before -> after (same JPEGs, live qwen3-vl:4b, temperature 0):**
  - The used segment through `footage._frames_ok` (what `pick_for_beat` calls): before 4/4 frames ok, the segment
    went into the video; after 4/4 frames `person: true`, the segment is refused at its first frame.
  - Consequence sweep with the shipped code on all 177 cleared frames (161 on Ollama 0.40.20; the last 16 on
    0.40.21, after the Ollama app installed its update mid-run): 28 newly refused, every one `person` and every one
    from the 4 people shots (cleanroom 16, lake 3, hands 9); 0 new refusals of Sun, eclipse, Earth, ISS or
    spacecraft footage; 0 frames with `person: false` whose own description names a person. 2 more frames are
    refused (a black frame, a title card); the old gate refuses the same 2 re-grabbed frames, so not this change.
    The measured candidate and the shipped code gave the same verdict on all 73 frames both saw.
- **Operator decision (same day): hands alone are allowed.** The first version also refused hands with no head or
  body in view (the campfire analogy shot). The `person` question now ends "Hands or arms alone, with no head or
  torso in view, do not count." Measured on the same cached frames, both questions on Ollama 0.40.21: cleanroom 16/16
  refused before and after, lake 3/3 before and after, hands 9/9 refused before -> 0/9 after. All 177 frames with the
  final question: the only other refusals are the title card (text) and the black frame, as before; 0 frames with
  `person: false` whose description names a person. The mode_b brief now says what the gate refuses (any person,
  even masked or in silhouette; logos; text) and that hands alone are allowed. New test pins the rule in the prompt.
- **Found, not changed:** the private upload `f5maPLp4XdI` (render `...20261203T214503Z`) contains all 4 people
  shots. It already stays private forever (pre-v3 proof, `hold_no_evidence`). While Ollama is not running, the gate
  refuses every frame (fail closed), so a mode_b render stops at the footage step.
- **Tests:** new `tests/test_studio_frame_gate.py` (7 tests, the model answer is faked, offline): people with covered
  faces refused; `person` is asked and in the schema; hands alone are excluded in the `person` question; every flag
  is in the prompt and refuses on its own; a missing, null or string flag refuses; the answer cannot overwrite the
  verdict. Each was red before its change and green after. Full suite 108/108 OK (was 101).
- **Files:** `studio/vision.py`, `studio/themes/mode_b.md`, `tests/test_studio_frame_gate.py`, this file.

## 2026-12-04: evidence gate v3, part 2: numbers are computed or quoted, never typed (built, tested, rendered)
- **What it is.** Design `design_v2.md` (four-lens attack, 57 probes, 0 mismatches against a reference) is now the
  project code. A script (schema `studio.script.v2`) may carry numbers only through two placeholders, and the CLI
  writes everything that carries number meaning:
  - `{d:<visual id>.<field>}`: a phrase the CLI writes from the snapshotted BLS series that visual draws ("rose from
    $1.20 in June 2019 to $6.23 a dozen in March 2025"); fields from/to/move/change/pct/times plus the short headline
    fields. Derived values (change, %, times) are computed in Decimal from the DISPLAYED endpoints.
  - `{q:<fact id>|<clause>}`: a whole clause of the fact's verbatim page quote (1-3 whole sentences of one prose
    block of the fetched page); the page's own characters are inserted.
  - Free text: a positive character set (no digits or symbols), voice-dictionary words or cited-page words only, and
    closed lists for number words, quantity phrases, months, time words / negation / relation words next to a value.
  - Series identity: a reviewed `series:` table in channels.yaml (17 rows: item, nouns, unit phrase, kind); every
    sentence with a data phrase must name its product, and no other product's noun may share its clause.
  - One canonical `expanded.json` per render drives voice, captions, charts and the published title/description;
    its sha is in the receipt. Every digit-bearing string any chart frame draws must be a proven one
    (DRAWN_NOT_PROVEN). Recheck reads only stored snapshots (`source_pages`, `bls_snapshots`) and requires the
    re-expansion to be byte-equal. `publish.evidence_ok` needs v3 + `expanded_sha256` + aligned captions + `drawn.ok`.
  - New commands: `studio check` (every rule, no voice, prints the expanded text), `studio source` (prints a page's
    prose sentences to copy quotes from), `studio series` (table row + values exactly as the render says them).
  - Files: new `studio/values.py`, `studio/sources.py`, rewritten `studio/evidence.py`, `studio/script.py`; changes in
    `bls.py`, `config.py`, `charts.py`, `assemble.py`, `voice.py`, `publish.py`, `cli.py`, `channels.yaml`.
- **Page extraction fix (measured):** the NASA facts page gave 0 prose blocks because its `<body>` class matched
  the chrome filter, so the whole page was dropped. Page-level containers (html/body/main/article) are no longer
  judged as chrome. After: facts page 79 blocks, hot-corona 43, Parker 36, ERS 7.
- **Found by the tests and fixed:** a card/hook excerpt that broke a rule inside a spoken clause reported only the
  generic EXCERPT_NOT_SPOKEN_IN_BEAT; it now reports the specific rule (EXCERPT_CUTS_TOKEN, EXCERPT_DROPS_MODIFIER).
- **Found by the first real render and fixed (illness: the length gate counted written words):**
  - Before: `check` estimated the v3 eggs narration at 54.3 s (written words / 2.65); Kokoro spoke 67.8 s and QC
    refused the finished video (DURATION). Numbers are 1-2 written tokens but 3-5 spoken words.
  - Fix: `estimate_seconds` counts the phonemes of the voice front end itself (misaki G2P, which Kokoro uses):
    0.0715 s/phoneme, least-squares fit on the 4 distinct narrations rendered so far
    (`tests/fixtures/voice_lengths.json`), worst error 7.0%. The gate allows for an 8% error (27.2-50.9 s).
  - And the render now measures the real voice and stops BEFORE drawing anything if it is outside 25-55 s
    (NARRATION_MEASURED), instead of rendering every picture first.
  - After (measured): the shortened eggs golden was estimated 50.1 s and spoke 50.33 s (0.5% error); QC passed.
  - Both golden scripts were shortened to pass (eggs 8 -> 6 beats; sun one sentence shorter).
- **Found by the real render and fixed (illness: number groups did not know that a month comes before its year):**
  captions read "$1.20 IN JUNE" | "2019 TO $6.23" and "18% FROM MARCH" | "2025 TO APRIL". A month right before a
  number now joins its group, and a group never ends on a month whose year follows. After (same text):
  "$1.20 IN JUNE 2019" | "TO" | "$6.23 A DOZEN" | "IN MARCH 2025." and "18% FROM MARCH 2025" | "TO APRIL 2025.".
- **Found by the real renders and fixed (illness: the display rule kept page case for far more than it protects):**
  captions and cards are upper case, but a quoted clause kept the page's lower case from its first digit to its end
  ("50.7 million egg-laying hens LOST", "$8.20 in February,", "down from", "than the surface.") and a clause with no
  digit stayed lower case ("By April,"). The case exists only so a symbol such as "mW" or "10 m" is never shown as
  "MW" or "10 M" (ten million). Now only the tokens whose meaning can change with case keep the page's characters:
  a token with a digit, a token with an inner capital ("mW", "kHz"), and a short token (at most 3 letters, not a
  closed-class function word) right after a number ("430,000 mph", "10 m"). Everything else is upper case.
- **Briefs:** new `studio/themes/rules_v3.md` (placeholder grammar, clause rules, word lists, lengths in seconds,
  golden examples, a refusal -> fix table); `original.md` and `mode_b.md` rewritten for schema v2 (series table,
  quote-only numbers for mode_b). The length arms are now in `narration_seconds_estimate` seconds (SHORT 30-40 s,
  STANDARD 43-50 s) instead of words, because numbers make word counts meaningless. The brief's example script
  passes `studio check`.
- **Tests:** the v2 modules `test_studio_evidence.py` and `test_studio_hardening.py` tested removed mechanisms; they
  are moved to `studio_data/retired_tests_v2/`. Their still-valid caption, chart and `studio series` tests live on in
  `tests/test_studio_render_kept.py`. New: `tests/test_studio_evidence_v3.py` (goldens on offline pages built from
  the real paragraphs, every must-fail attack with its specific code, must-pass forms and documented limits,
  expansion values, sources/URL rules, NFKC and casefold pairs, a 200 KB page in under 1 s, drawn-subset-of-proven on
  real chart frames, caption groups), `tests/test_studio_length.py`. `test_studio_publish.py` ported to v3 proofs
  (older or partial proofs refused, edited expanded.json refused, BLS credit only with a drawn series).
- **Measured end to end on the final code (2026-12-04):**
  - Eggs (original), render `original-eggs-price-spike-and-slow-fall-20261204T023725Z`: estimate 50.1 s, voice
    50.33 s; QC passed (50.93 s); drawn.ok (every digit string on 1,528 frames proven); `studio recheck` from the
    stored snapshots byte-equal (ok). Uploaded PRIVATE as `3fLvVlPdSZM` to the pinned original channel (first upload
    there); the sweep makes it public after the 24 h soak if it is still clean.
  - Sun (mode_b), measurement render `mode_b-sun-corona-v3-gate-measure-20261204T023923Z` (test topic key, NOT
    uploaded: the real topic is still held by the private `f5maPLp4XdI`, which the v3 publisher refuses as an old
    proof): estimate 50.6 s, voice 52.65 s (3.9%; out of sample); QC passed (53.3 s); recheck byte-equal (ok).
  - Recheck of a v3 render made before the display fix: EXPANSION_CHANGED (correct: its captions differ). Recheck
    of a pre-v3 render: a SCRIPT_SCHEMA problem, not a traceback.
  - Frames looked at (contact sheets): hook band, counters, line without y labels, cards, compare bars, captions.
- **Known limits (not fixed here):** design_v2 L1-L13 (subject of a quoted clause, frame words like "record", the
  page itself may be wrong, ...). Captions may run across a sentence end ("2021. AT CLOSEST"). The mode_b footage
  frame gate samples frames and let one shot with cleanroom technicians through in the Sun render (pre-existing
  footage gate, not the number gate). Kokoro reads "°F" as "degrees F" and "mph" as "M P H".
- **Tests:** 101/101 OK.
- **Daily automation (scheduled tasks in the Claude desktop app, local time; they run only while the app is open and the computer is awake):** `shorts-writer-mode-b` 09:00 and `shorts-writer-original` 09:45 (one Short each: check, render, upload PRIVATE; prompts follow `studio/themes/rules_v3.md` and the briefs), `shorts-sweep` 15:05 and 21:05 (makes soaked clean uploads public, halts a channel on any hazard). Their runs start in the app's default permission mode and may pause for a tool approval.

## 2026-12-04: second adversarial review (44 confirmed findings) -> evidence gate v3, part 1 (trust cut-off, charts, captions)
- **The illness:** the v2 gate tried to recognise every way free English can write a number, then prove each one against numbers taken from whole pages. A second review confirmed 44 more holes (48 claimed, 4 rejected), 33 of them in `evidence.py`. They included spelled-out numbers passing as "names", direction words it did not know, ranges, dates, units and page navigation text. A list of English number spellings never becomes complete. Design for the class fix: the writer never types a number; values are computed by the CLI or quoted verbatim from a page clause. The design was attacked from four sides, with 57 probes and 0 mismatches against a reference implementation, and is being built.
- **Old proofs no longer trusted (`publish.TRUSTED_EVIDENCE_VERSION = 3`):** `evidence_ok` accepts only version-3 proofs, so nothing proven by the leaky v1/v2 gates can be uploaded or swept public.
  - Measured read-only on the ledger: the private Sun upload `f5maPLp4XdI` (v2 receipt, ok) was `evidence_ok` True per the review's probe and is now False. The eggs v4 render (v2, ok) is now False.
  - Its soak would have ended 2026-12-04T22:17Z; a sweep now reports `hold_no_evidence`, and the video stays private.
- **Charts (findings C34-C39):**
  - `fmt` rounds half-up from the shortest decimal (`$3.78` for 3.775, as spoken, not `$3.77`).
  - Text is drawn literally (`text.parse_math` off; `$1.20 $6.23` was drawn `1.206.23`).
  - The line chart's y ticks sit only on whole cents / 0.1 index points, with unique labels.
  - The value label's bound equals the layout gate's frame bound (a real 2023-01..2026-10 line used to raise LayoutError).
  - Mark tags pick anchors so they never overlap; impossible tag sets are refused by `line_preflight` before any voice is made.
  - Every chart returns the visible text of every frame (`{"frames", "texts"}`).
- **Captions (C41):** caption events never overlap; an untranscribed dash used to draw its line twice and then raise it a row.
- **Tests:** 106/106 OK. The new files `tests/test_studio_charts_v3.py` (9 tests on the real BLS egg series in `tests/fixtures/APU0000708111.json`) and `tests/test_studio_captions_v3.py` (2) were written failing first: 9/9 and 1/2 failed before the fix.

## 2026-12-04: retention rules added to both theme briefs (Jarvis; briefs only, no pipeline code)
- **Changed:** `studio/themes/mode_b.md` and `studio/themes/original.md` gain a "## Retention rules" section, and the payoff line now allows one loop line after the payoff. Operator approved 2026-12-04 02:47.
- **Rules:** shock in the first 5 spoken words; foreshadow line at the end of beat 1; one turn line at 40-60%; sentences of 15 words or fewer; payoff then one loop line of 8 words or fewer; alternate SHORT (80-110 words) and STANDARD (115-145 words) arms; title front-loaded. Both arms are inside the existing length gate (`MIN_SEC, MAX_SEC = 25.0, 55.0` in `studio/script.py`).
- **Why (measured on the two QC_PASSED renders with ffmpeg):** shock number first spoken at 6.62 s (eggs) and 5.04 s (corona); 1.11 s and 1.23 s of silence after the last word; 0.41 s before the first word on eggs; chart frozen 2.3 s and 2.0 s on eggs; 0.3 s black flash on corona.
- **Not done (code, needs the studio owner):** render/QC limits for lead-in silence, inter-beat pauses, tail silence, frozen frames and black frames. Whether loops or the SHORT arm win is not measured.
- **Source:** `<user-home>\Jarvis\Agents\2026-12-04 YouTube retention playbook\files\shorts-retention-playbook.md`.
- **Tests:** not run; no code changed.

## 2026-12-04: independent verification pass (Jarvis builder lane; no pipeline changes)
- **Tests re-run from a clean checkout:** `python -m unittest discover -s tests` -> 95/95 OK in 3.97 s (62 original + 33 hardening). Confirms the 30-finding evidence-gate hardening is fully applied.
- **Render QC re-verified per channel:**
  - `original`: fresh hardened render `original-eggs-price-spike-and-slow-fall-20261203T235418Z` -> QC_PASSED, 56.267 s, -13.5 LUFS, caption_source `script_text_aligned_to_asr`.
  - `mode_b`: `studio recheck` on `mode_b-sun-corona-hotter-than-surface-20261203T214503Z` -> ok, 10 numbers proven against 3 NASA source docs, caption_check ok (4 = 4 numbers, 0 word diffs). That render predates the caption-source hardening; a fresh hardened render is still advisable but it passes today's gate.
- **Daily automatic runs: NOT present.** No built-in scheduler -- `cli.py` exposes only render/recheck/status/bind/series/sweep and its docstring says scheduling is expected from an external "scheduled Claude run". Windows Task Scheduler is blocked here. Minimal proposal: one Jarvis scheduled job per channel running `studio render <channel> <script>` then `studio sweep` daily, private-first.
- **No pipeline code changed this pass**; the only write was the `mode_b` recheck updating its own receipt with `rechecked_at`.

## 2026-12-04: evidence gate hardened after an adversarial review (30 verified findings; operator-approved scope)
- **Review:** workflow `wf_4f740f35-fe5`, 33 agents in 3 lenses (evidence bypass, false refusals, captions/charts/publish), each claim reproduced by an independent verifier.
  - Result: 30 verified findings: 14 can let a wrong number reach viewers, 11 wrongly refuse correct scripts, 5 crash.
  - Full list: scratchpad `wf_review/findings.md`.
- **Illness 1: the number reader failed open.** Anything it could not parse was dropped or shortened:
  - "$6.2B" was read as "$6" and proven by the $6.23 egg price;
  - "90M", "1880s", "$9½", "x10", "jumped...900%", "forty-eight", "a billion" and "two-thirds" were never checked.
  - **Fix (`evidence.extract_numbers`, fails closed):** every digit, superscript, vulgar fraction and number word is either parsed or returned as UNPARSED_NUMBER.
    - Pre-passes: links, foreign money (refused), YYYY-MM and d/m/yyyy dates (year only), "6 dollars and 23 cents", Fed fractions ("4-1/4"), "x10".
    - The number rule is atomic, so "6.2Q" can no longer backtrack to "6". Glued K/M/B/T (uppercase) are magnitudes, and "1880s" is a decade.
    - Unknown abbreviations ("$1.2 m") are refused. A unit written once for a range or list applies to all of it ("13.4 to 85.6 percent").
    - Whole numbers from 1,000 up may end in rounding zeros, to a step of at most about 2% of the value.
    - Tokens with letters and digits (H5N1, COVID-19) pass only when a fetched source contains them verbatim. "mid-2019" is a year.
- **Illness 2: unit classes leaked.**
  - "plain" was a wildcard. A page's "4.24 light-years" proved "$4.24", "£6" proved a $6 price, and an unknown BLS prefix proved dollars.
  - **Fix (`COMPATIBLE`):** money is proven only by money, percents only by percents, points only by points, years only by years.
  - Unknown series units are refused by name (SERIES_UNIT_UNKNOWN). "N points" reads as percentage points.
- **Illness 3: derived values were a dense, directionless pool.** Every pair of every cited month went both ways under `abs()`, so a +418% rise proved "fell 418%", "up 81%" and "halved". Multipliers had a fixed 10% slack.
  - **Fix:** only each visual's own first→last change counts, signed (`evidence.change`), and direction words must agree (`polarity`). Multipliers are matched at written precision; only "doubled/halved" keep the 10%.
  - **Schema (`script.Visual`):** cards cannot carry series, dates or marks. Counters and compares cannot carry marks. Line marks must lie inside the drawn range. Only drawn points are evidence (`drawn_points`).
- **Illness 4: BLS fact claims matched any month of the series**, and are published verbatim in the description.
  - **Fix (`_check_bls_claim`):** every value must name its month ("6.23 in Mar 2025") and equal that month's value. An undated value gives FACT_DATE_UNCLEAR.
- **Illness 5: proof by an older, known-broken gate still counted.**
  - **Fix:** `EVIDENCE_VERSION = 2`. `publish.evidence_ok` accepts only the current version. It also needs captions that show the script's words, or a passing `caption_check`.
  - **Why:** before, a pre-gate render could be rechecked and swept public without its burned-in recognizer text ever being read.
- **Illness 6: the original channel could never upload.** `build_snippet` indexed `asset_key` on chart beats, and the BLS credit listed no series.
  - **Fix:** footage credits are built for mode_b only, and the series come from `receipt.evidence.bls`. A description over 4,900 bytes is refused up front (`validate` → DESCRIPTION_TOO_LONG) and in `build_snippet`.
- **Illness 7: caption alignment read SequenceMatcher's opcodes the wrong way round.** Script-only tokens are "delete", recognizer-only tokens are "insert".
  - **Effect:** a dropped dash or "the" aborted the render after TTS, and an extra "uh" or "percent" divided by zero.
  - **Fix:** `align_words` times every script token and ignores recognizer-only tokens, or raises if any token is left untimed.
- **Illness 8: validators counted characters, but the renderer splits words.** Whitespace-only text crashed the card drawer and the beat timer.
  - **Fix:** every text field must contain a word.
- **Timing and layout:**
  - No 1-second beat padding, which had pushed later pictures up to 0.37 s behind their words.
  - Segments end on the frame of the absolute boundary (`frame_dur`), so rounding never accumulates.
  - Counters and compares land on the beat's last frame at the latest, and each compare bar lands when its own value is spoken.
  - The layout gate now runs on every frame and flags TEXT_ON_LINE.
  - The moving value label avoids the drawn line, mark tags and axis numbers. The every-frame gate caught a one-frame label-over-"$3.00" overlap, now fixed.
  - Captions never wrap to a 3rd row: a 3rd word joins a line only if the line stays at most 20 characters. Measured: 3 long words painted rows 1102..1348, outside the 2-row band.
  - The hook is measured with libass before any voice is made (`hook_problems`):
    - "WHOLESALE MARKUP GROWTH WAS EXTRAORDINAR" → HOOK_TOO_TALL (rows 226..485);
    - "$1.20 TO $6.23. WHY?" passes.
- **New read-only command `studio series --id <SID> [--since YYYY-MM]`:** lists a BLS series' monthly values from the same cache the gate uses, so a scheduled writer can quote prices to the cent. Unknown units are refused.
  - Measured: APU0000708111 since 2025-01 starts with ["2025-01", 4.953]. LNS14000000 gives SERIES_UNIT_UNKNOWN with exit 2.
- **Briefs:** `themes/original.md` and `themes/mode_b.md` now state how numbers are read: digits only, US dollars only, signed changes, rounding, dated BLS claims, digit-names, and the 2-line hook.
- **Tests:** 95/95 OK. The new file `tests/test_studio_hardening.py` (33 tests) puts every finding in as must-fail, or as must-pass for the false refusals. The original 62 still pass.
- **Measured on real material** (read-only, stored pages and series):
  - **Sun script:** ok, 10 numbers proven. `studio recheck` now records evidence v2 plus a caption check: 4 caption numbers = 4 script numbers, 0 differing words.
  - **Eggs script:** refused at first. Its ERS claim wrote "3.74" where the page writes "$3.74", and a plain number no longer proves a price. The claim was corrected to the page's own form, and the script then passes with 32 numbers proven.
  - **Old eggs render v3:** its receipt is version 1, so it can no longer be published.
  - **End-to-end render `original-eggs-price-spike-and-slow-fall-20261203T235418Z`** with the hardened pipeline:
    - QC passed: 56.267 s, −13.5 LUFS. Evidence v2 ok with 32 numbers, captions are the script's words.
    - Beat spans run 0.0 → 56.275 with no gaps; the last one ends at the audio length plus the 0.6 s tail.
    - Every chart frame passed the layout gate, and the 1 fps review of all 56 frames shows no text on the line.
    - Prices land as they are spoken: the counter reaches $6.23, and the compare bars show $6.23 and then $5.12.
- **Known limits (refused on purpose, not guessed):** lower bounds ("more than 50 million"), item-name numbers in BLS claims ("100% beef"), BLS series outside AP/CU/CW, and qualitative claims without numbers.

## 2026-12-04: new channel connected; its six July OpusClip Shorts hidden (operator-approved)
- **"Access blocked: ytgh has not completed the Google verification process" (403 access_denied):**
  - **Cause:** the new Cloud project's OAuth app (ytgh, project 123456789012) is External + Testing with 0 test users, so Google refused even the owner.
  - **Fix (operator asked):** added the owner's Google account as a test user in Google Auth Platform → Audience. The page went from "0 users (0 test)" to "1 user (1 test)".
  - **Not fixed yet:** in Testing, refresh tokens expire after 7 days. "Publish app" stays disabled until the Branding page has a homepage URL and a privacy policy URL.
- **`studio bind` change:**
  - **Problem:** the first sign-in opened the default browser where the operator could not see it, and the link was never written anywhere.
  - **Change:** `bind_interactive` now writes `SIGN_IN_URL <url>` to stderr, while stdout stays the JSON result. New flag `--no-browser`.
  - **Tests:** unit tests OK.
- **Bind result:** `mode_b` is pinned to "mode_b channel" `UC_REDACTED_MODE_B_CHANNEL`, project 123456789012. It is different from original channel (`UC_REDACTED_ORIG_CHANNEL`, project 674894130552).
- **First private test upload:** render `mode_b-sun-corona-hotter-than-surface-20261203T214503Z` became video `f5maPLp4XdI`. Read back from YouTube: channel mode_b channel, private, uploaded.
- **Six July Shorts hidden:**
  - **What they were:** six off-theme public Shorts uploaded on 2026-07-04, three pairs: Free Will, GTA VI and base-building. The operator confirmed OpusClip posted them.
  - **Change:** set to private on the operator's "yes", keeping every other status field. Before: 6 public. After: 6 private, read back.
  - **Evidence:** the pairs had identical byte sizes, one API upload and one Studio upload with an `_`-sanitised file name.
  - **Whole channel now:** 7 of 7 private.
  - **Sweep safety:** `studio sweep` only touches ledger uploads in PRIVATE_SOAKING, so it never makes these six public.
  - **Undo:** set each id back to public in Studio, or call `set_privacy(..., "public")`. Ids: wHEG25OEpt4, vx4txnNXPbs, MDwGMTU-IZ0, tc4rG5SaGoU, nCBrJYCAFCo, 3mJyh1WKm48.
- **OpusClip (read-only check):** the connected OpusClip org has 0 social accounts and 0 posts, both from 2026-12-03 on and for 2026-07-01..07. Not checked: whether OpusClip still holds a Google OAuth grant on the account.
- **Config:**
  - `channels.yaml` theme fields are set: mode_b "What You're Actually Seeing"; original "The Price Tag".
  - `soak_hours` changed from 6 to 24 for both channels, per the theme recommendation.
  - New brain brief `studio/themes/original.md`.
- **Quota:** 316 units logged for mode_b since 2026-12-03 22:00 UTC (22 calls).

## 2026-12-04: evidence-bound numbers, script-text captions, chart layout gate (operator-approved)
- **Root cause (audit of 2026-12-04, 13 probe scripts):** the old gate (`script.number_problems`) accepted the brain's own `Fact.claim` text as evidence.
  - It used substring matching and checked narration dollars and percents only.
  - It never fetched a `source_url`.
  - It took any month of any fetched series as proof.
  - Most of the 13 wrong-number probes passed.
  - **Removed:** `number_problems` and `money_numbers`.
- **New `studio/evidence.py`:**
  - **`extract_numbers`:** classifies currency, cents, percent, percentage points, multiplier (including doubled/tripled/halved), count with magnitude, year, ordinal and plain. Number words next to a unit are refused as UNPARSED.
  - **`gather_docs`:** fetches each `Fact.source_url`. It refuses non-https links and domains outside the channel's new `source_domains` allowlist, and stores page text with its sha256 append-only in the ledger table `source_docs`. A BLS timeseries URL resolves to the BLS API series instead of HTML.
  - **`check`:**
    - Each fact's numbers must be found in its own source.
    - Every number in title, hook, description, tags, narration, card text, chart labels and marks must match, by unit class and at the precision it was written with:
      - a BLS point that a visual actually cites (from/to/mark dates), or a diff/percent/ratio computed from cited points;
      - or a number in a fetched page.
    - On the original channel, spoken prices and percents must also be on screen in the same beat (NUMBER_NOT_ON_SCREEN).
  - **Where it runs:** for both channels before any render.
  - **Receipt:** gets `evidence` with every number → `bls:<series>@<month>` / `doc:<sha256>` / `derived:...`, the sources with sha256, and the BLS raw sha256.
- **Captions (`assemble.align_words`):**
  - **Change:** the burned-in words are now the script's own words, timed by the recognizer through difflib alignment, so homophones never reach the screen.
  - **Spans:** beat spans now come from exact token positions (`beat_spans_aligned`).
  - **Measured on the old eggs render:** 133 of 133 tokens aligned. "flew" became "flu", "call" became "cull", "egg -laying" became "egg-laying".
- **Charts (`charts.py` rewritten):**
  - **Layout gate:** checks the first, middle and last frame of every visual. Text off the frame, overlapping other text, or inside the caption band (1130–1368 px) or hook band (226–444 px, both computed from the ASS styles in `assemble.py`) raises `LayoutError`. A negative control catches all three kinds.
  - **Text placement:** titles and the footer shrink to fit. Mark tags sit above the plot. The moving value label avoids the tags and the line.
  - **Sync with the voice:** counters and comparison bars land on a value when the narrator says it (`_spoken_at`). Bars never show made-up in-between values.
  - **Cards:** revealed row by row, with no re-wrapping.
  - **Credit:** the footer names every source agency, not only BLS.
  - **Units:** BLS units come from the series-id prefix (AP = dollars, CU/CW = index).
- **Upload and publish guards:**
  - `publish_render` refuses if `script.json` no longer matches the rendered sha256, or the receipt has no passing evidence.
  - `sweep_channel` holds, without halting, any upload whose render has no evidence.
  - New `studio recheck --render <id>` runs today's gate on an older render and records the proof.
- **Tests:** 62/62 OK. 20 new evidence, alignment and layout tests, including the audit's cases A–M as must-fail. 3 new publish tests cover an edited script, a missing receipt, and a sweep hold. The shared-vault test now asserts its own refusal reason; before, it passed only on the new required field.
- **Measured before → after:**
  - **Old eggs script under the new gate:** 2 problems (`NUMBER_NOT_ON_SCREEN` for $8.20 and $3.74, the voice/picture mismatch the frame review found).
  - **Corrected eggs script:** 0 problems, 36 numbers proven. Render `original-eggs-price-spike-and-slow-fall-20261203T230029Z` passed QC at 56.27 s and −13.5 LUFS.
  - **Sun test video** (`f5maPLp4XdI`, uploaded before the gate): `recheck` OK, 10 numbers proven against 3 fetched NASA pages, each a verbatim sentence hit.
- **Script corrections from two independent fact-checks:**
  - "In 2019 … $1.20" became "In June 2019".
  - "when people buy the most eggs" became "starting as the holidays approached".
  - "Fewer eggs, same demand" became "Fewer eggs, higher prices", because ERS says demand fell in March.
  - The wholesale numbers moved to a card beat.
  - "kept prices high" became "prices stayed high longer".
- **Limit:** sentences without numbers are not machine-checked. Qualitative overstatements still depend on the brain brief.

## 2026-12-04: new channel moved to a Personal-mode OAuth client, so its sign-in no longer expires weekly (operator-approved)
- **Why:** in Testing, Google issues refresh tokens that expire 7 days after consent. This applies to `youtube.force-ssl`, per developers.google.com/identity/protocols/oauth2 "Refresh token expiration" and support.google.com/cloud/answer/15549945.
  - Publishing the External ytgh app was blocked until Branding has a homepage and a privacy policy on an owned domain.
  - An independent check also found Oct 2026 reports of "This app is blocked" for unverified production apps with exactly these YouTube scopes.
- **What was done:**
  - Google Auth Platform "Personal mode onboarding" created project `example-gcp-project` (number 987654321098) with Desktop client "studio-mode-b".
  - YouTube Data API v3 and YouTube Analytics API are enabled on that project.
  - The client secret never went to disk in plaintext. It was copied once to the clipboard, written straight into a DPAPI staging vault, read back to compare, and the clipboard was cleared. The browser pane does not save downloads.
- **New command `studio rotate-client --channel <name> --staging-dir <dpapi dir> [--no-browser]`** (`publish.rotate_client`, `ledger.update_pin_evidence`):
  - Swaps a pinned channel to a new OAuth client without unpinning it.
  - **Refused before consent:** no pin, staged client from the same project, or a project already used by another channel.
  - **Refused after consent, with nothing stored:** a different channel, or credentials that are not the staged client's.
  - **On success:** the old client and token are kept as `*.dpapi.bak-<UTC stamp>`, the new ones are stored, the pin evidence gets `project`, `previous_projects` and `rotated_at`, and the staging files are removed.
  - `bind_interactive` and `rotate_client` now share `_consent()`.
- **Tests:** 39/39 OK. 5 new tests: happy path, other channel refused with the vault unchanged, unpinned, same project, and another channel's project.
- **Live result:** consent showed no "unverified app" screen. The pin stays `UC_REDACTED_MODE_B_CHANNEL`; the project went from 123456789012 to 987654321098. The guard passed with the new token, and test video `f5maPLp4XdI` reads back private on that channel.
- **Not measured yet:** that the new refresh token outlives 7 days. Check after 2026-12-11.
- **Left as is:** the old ytgh project (123456789012), its test user, and the API key that was pasted in chat. Deleting that key in Cloud Console is still recommended.

## 2026-12-03: story, edit and growth rules added to the skill (operator-approved)
- **Source:** 7 creator videos in `yt.txt`. Ten read-only agents extracted 146 lessons and 153 claims; 56 practices were flagged as risky and fact-checked against official YouTube and Google pages. The full playbook is in `docs\yt-shorts-playbook.md` (Bulgarian), with line references, verdicts and source links.
- **Skill changes (`~/.claude/skills/youtube-toolkit/SKILL.md`):**
  - New section "Story, edit and growth rules": script rules, edit recipes, pre-publish checks, after-publish analysis and experiment log, more monetization rules, research.
  - The description now mentions story structure, retention and experiments.
  - The VoiceStudio row and pipeline step 2 now say that published videos use Kokoro only, per the operator's decision. The draft playbook's suggestions to use jbuz were left out.
- **Not tested:** the recipes marked "untested" (`auto-editor --cut-out` / `--set-speed`) were not run on a file.
- **Proof the skill loads:** after the edit, Claude Code listed the skill with its new description.

## 2026-12-03: GPU memory per tool (P0 of the factory collaboration design; nothing changed)
- **Method:** total `memory.used` deltas, sampled with nvidia-smi every 200 ms, one tool at a time. Per-process numbers are N/A under WDDM.
- **Results:** baseline about 4.3 GB (desktop, VoiceStudio loaded, Ollama).

  | Tool | Peak delta | Wall time | Afterwards |
  |---|---|---|---|
  | VoiceStudio `generate_speech` | +279 MiB | 11.0 s | keeps +181 MiB |
  | Kokoro `tts.py` | +945 MiB | 31.8 s (cold start) | released |
  | `captions.py`, large-v3-turbo, 19-word clip | +2329 MiB | 11.5 s | released |
- **Why it matters:** the APEX-2027 factory in `C:\lab\crucial project` uses the same GPU (its ASR peaked at 3,464 MiB) with a 9,216 MiB cap while the desktop is in use. The approved design makes `make_voiceover` and `make_captions` take the factory's GPU lease, and that is not built yet. Details are in the factory's CHANGELOG.

## 2026-12-03: VoiceStudio MCP connection
- **Root cause of "cannot connect":** VoiceStudio's MCP lives inside the backend of the desktop app (uvicorn on 127.0.0.1:3900, port fixed in `resources\config\app.json`). Claude Code's logs show both failed attempts (19:16 and 19:19 UTC) as TCP `ECONNREFUSED` while `voicestudio status` said "not running". It answers only while the app is open.
- **Registration aligned to VoiceStudio's official config** (`voicestudio integrations mcp config --client claude-code`): URL `http://127.0.0.1:3900/mcp/` plus header `X-OmniVoice-Client-Id: claude-code`. This was not the cause of the refusal. Backup at `~/.claude.json.bak-20261203-voicestudio`.
- **Measured with the app open:**
  - `claude mcp get voicestudio` → Connected.
  - 9 tools; `check_health` reports cuda (RTX 3080 Ti).
  - `generate_speech` with voice `jbuz` (`0605ec28`) made 2.89 s of audio in 5.22 s. Whisper read it back 9/9 words.
  - The two test generations remain in VoiceStudio's history (ids `5d76279c`, `e235da52`).
- **Audio no longer floods the agent's context.**
  - **Illness:** VoiceStudio's default `output_mode=resources` returns every WAV inline as base64 (`wav_base64`): about 185k characters for 2.9 s of audio.
  - **Fix:** VoiceStudio's own settings, approved by the operator, as user env vars: `OMNIVOICE_MCP_OUTPUT_MODE=files` and `OMNIVOICE_MCP_BASE_PATH=<user-home>\creator-tools\voice`. The base path is also VoiceStudio's security boundary for file input and output. The app was restarted: backend pid 32088 → 1992.
  - **Measured after:**
    - `generate_speech` answered in 697 characters (3.28 s of audio, 4.1 s round trip) with `output_path` `voice\499441dd.wav` and no base64.
    - ffprobe: pcm_s16le, 24 kHz, mono, 3.284 s.
    - A path outside the folder was refused ("resolves outside OMNIVOICE_MCP_BASE_PATH").
  - **Not fixed, outside this change:** `transcribe` with a path inside the folder passes the boundary but gets HTTP 403, "Licence not accepted for csukuangfj/sherpa-onnx-whisper-tiny". Accepting it is the operator's call (VoiceStudio → Model Catalogue). Until then, captions use `make_captions` (large-v3-turbo).
  - **Not checked:** whether Jarvis reconnected after the restart. Jarvis uses `ws://127.0.0.1:3900/ws/tts`, not MCP, and held no open connection at the time of the check.
  - **Test leftovers:** `voice\499441dd.wav` and its entry in VoiceStudio's history.

## 2026-12-03: first install

### What is installed
| Piece | Version | Where | Source |
|---|---|---|---|
| FFmpeg | 9.1 (gyan.dev full) | already installed via winget (`Gyan.FFmpeg`) | not changed |
| auto-editor | 31.11.0 | `bin\auto-editor.exe` | GitHub release; SHA-256 `2adae0f8…c88fa` checked against the release digest |
| eSpeak NG | 1.52.0 | `C:\Program Files\eSpeak NG` | winget `eSpeak-NG.eSpeak-NG` (Kokoro's fallback phonemizer) |
| Python env | 3.12 (uv, seeded) | `.venv` | PyPI |
| PyTorch | 2.11.0+cu128 | `.venv` | download.pytorch.org/whl/cu128 |
| kokoro / misaki | 0.9.4 / 0.9.4 | `.venv` | PyPI; spaCy `en_core_web_sm` 3.8.0 is fetched on first run |
| faster-whisper / ctranslate2 | 1.2.1 / 4.9.1 | `.venv` | PyPI; model `large-v3-turbo` is downloaded to the Hugging Face cache on first use |
| mcp (Python SDK) | 2.3.0 | `.venv` | PyPI |

### Commands, on the user PATH via `bin\`
- `yt-tts "text" -o vo.wav [--voice am_michael] [--file script.txt]`: Kokoro voiceover. The model is Apache-2.0, so the audio can be monetized.
- `yt-captions video.mp4 [--upper] [--words 3]`: writes `.srt`, `.words.json` and `.ass` with word-by-word highlighted captions.
- `auto-editor in.mp4 --margin 0.2sec -o out.mp4 --no-open`: silence cuts.

### MCP
`scripts\mcp_server.py` (server `youtube-tools`, 7 tools) runs behind the MCP hub (`C:\lab\mcp-hub\servers.json`), and Claude reaches it at `http://127.0.0.1:9100/youtube-tools`. VoiceStudio's own MCP is registered in Claude at `http://127.0.0.1:3900/mcp/` with header `X-OmniVoice-Client-Id: claude-code`.

### Decisions, with their reasons
- **PyTorch CUDA 12.8 build, not the newest 2.15.** CTranslate2 4.9.1 (faster-whisper) is built against cuBLAS 12 and cuDNN 9. torch 2.11.0+cu128 ships exactly those DLLs in `torch\lib`, so Kokoro and Whisper share one GPU stack, and `captions.py` adds that folder to the DLL search path. With `unsafe-best-match`, uv had first picked the CPU-only `torch 2.15.0`, because the cu128 index stops at 2.11.0.
- **Captions decode audio with FFmpeg, not with faster-whisper's own decoder.** faster-whisper 1.2.1 allows any `av>=11` but calls `av.open(metadata_errors=...)`, which PyAV 19.0.2 removed (`TypeError`). Decoding with FFmpeg into a float32 array removes that dependency, so an upgrade of PyAV can no longer break captions.
- **The MCP server is thin.** Every heavy job runs as a child process with stdin closed, so the server starts in about 1.5 s and frees the GPU after each call. Deliberate errors are `ToolError`, the only kind whose text mcp 2.x passes to the client.

### Measured on 2026-12-03 (RTX 3080 Ti Laptop)
- **CLI pipeline:**
  - Kokoro on CUDA: 3.50 s + 3.75 s of speech.
  - auto-editor: 9.75 s → 6.17 s.
  - Captions: 19/19 words, large-v3-turbo on CUDA.
  - Burned-in frame checked by eye.
  - Music ducking: −40.1 dB under speech vs −31.5 dB in the pause, so 8.6 dB of ducking.
- **Through the hub:** all 7 tools ran. A Kokoro call costs about 15–40 s of cold start, while warm synthesis takes 0.18 s.
- **Not tested at install time:** VoiceStudio MCP tools, because the app was closed. They were tested later; see "VoiceStudio MCP connection" above.

### How to remove everything
1. `claude mcp remove youtube-tools -s user` and `claude mcp remove voicestudio -s user`. A backup of the previous `~/.claude.json` is at `~/.claude.json.bak-20261203-youtube-tools`.
2. Delete the `youtube-tools` entry from `C:\lab\mcp-hub\servers.json`, then write `{"command":"restart"}` to `C:\lab\mcp-hub\ops\run\command.json`.
3. Remove `<user-home>\creator-tools\bin` from the user PATH, and delete `<user-home>\creator-tools`.
4. `winget uninstall eSpeak-NG.eSpeak-NG`.
5. Delete `~/.claude/skills/youtube-toolkit`.
6. Optional: free the model cache in `~/.cache/huggingface` (Kokoro-82M, faster-whisper large-v3-turbo).
