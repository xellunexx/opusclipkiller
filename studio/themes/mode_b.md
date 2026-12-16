# Channel brief: mode_b (NEW channel), "What You're Actually Seeing"

Source of the theme: theme research of 2026-12-03 (two judges; see creator-tools CHANGELOG).
**Read `studio/themes/rules_v3.md` first: it says how every number, date and source is written (evidence gate v3,
2026-12-04). This channel has no charts, so every number is a `{q:<fact id>|<clause>}` copied from a NASA page.**

## The promise
Each Short takes one real thing in space that should not behave the way it does, makes the viewer need the answer
in the first second, and pays it off with real physics before the loop restarts. Adults who are curious about
science; US/UK/CA/AU English.

## What a Short is NOT (viral craft v2, 2026-12-13)
The Sun render of 2026-12-13 read like an encyclopedia entry: a banner that stated a fact ("The Sun spins at
different speeds"), full NASA sentences one after another, an ending that closed the thought ("That is why.").
Nothing made a viewer ask a question, so nothing made them stay. A Short is a mystery with a number in it, not a
summary with pictures.

## Idea first (2026-12-15): `studio ideas --channel mode_b`
The earlier Shorts were well made and started from a textbook question. One topic was picked and nothing competed
with it. Now the idea is decided before the script, and `studio check` and `studio render` refuse a script without it.
1. Run `studio ideas`. It lists the free lenses (kinds of story), the levers (why people stop, stay, share, each with
   its source), what is resting because it was just used, and how each lens has done on this channel.
2. Take one fact from a NASA page and write at least five first sentences for it through at least four lenses. Make
   them really different: if two could open the same video, one of them is not an idea.
3. Choose one. Kill it if the viewer or something they know is not in it, if it needs sound to make sense, if nobody
   would repeat it to a friend, or if the page does not prove it.
4. Pick two or three levers, never all of them: when everything is loud, nothing stands out. They are findings from
   headlines, articles and labs, not from Shorts, so treat each as a bet.
5. The lens shapes the whole Short. A countdown, a letter and a ranking must not sound alike. The beats below are
   the skeleton, not the voice: never reuse the sentences, rhythm or turn of an earlier script or of the example here.
```json
"idea": {
  "lens": "message", "levers": ["self_relevance", "human_scale"],
  "viewer": "who stops for this, and why them",
  "promise": "what the first second promises", "payoff": "what keeps that promise",
  "openings": [{"lens": "message", "text": "..."}, {"lens": "detective", "text": "..."}],
  "chosen": 0
}
```
`chosen` is the index of the opening that beat 1 speaks. The block is never spoken or shown. Write ordinary words for
numbers in it; numbers in the beats still come only from `{q:...}`.
While lenses are being compared, keep voice, length and publishing hour as they are.

## Format: 70 s Shorts, 8-14 beats, 58-78 s (`"duration_mode": "deep_70s"`; `studio check` prints `narration_seconds_estimate` and refuses a standard script on this channel)
Mark each beat with `"role"` (never spoken, never shown; `"twist"` and `"climax"` are the two peaks the render acts on).
Whole sentences, always (operator 2026-12-16): every sentence is a complete sentence of at most 14 words of your own
(a quoted `{q:...}` clause may run longer); each one picks up from how the one before it finished; a question is
answered by the very next sentence, never by a new subject.

1. `hook` - the paradox. One sentence of at most 9 words that cannot be right, then at most one more short line.
   No greeting, no place, no background, no number that needs explaining. `hook_text` = 3-6 words that open the same
   question, at most 40 characters; the Short must pay it off.
2. `setup` - the intuition bridge. Honor why any sensible person assumes Earth-like solidity ("You'd think a star spins like
   a solid ball."), **then escalate immediately** with a concrete contrast, question, or `{q:...}` number — never use banned AI clichés or raw unquoted number words like `"one"` / `"eleven"`.
3. `twist` - the turn, where the first hard number lands as a `{q:...}` clause. Start with "But" only when the line
   truly contradicts the one before. The render holds a breath before this beat, ends a riser on it, flashes and
   punches in, so write it as the moment the story turns. It belongs between 20% and 60% of the length.
4. `mechanism` - why, as cause and effect in plain words. One picture the viewer can see in their head (a rubber
   band wound tighter). "So" or "because" only when the line truly follows. Never "and then", never "also".
5. `escalation` and `climax` - the second wave: a bigger consequence that tops the twist.
6. `payoff` - what this teaches us: what the thing lets us understand or measure (for a hidden planet, reading the
   wave is how we learn how gravity works), with the biggest number. Never "why should you care".
7. `loop` - the echo. One complete sentence of at most 8 words (the CLI refuses more than 10) that repeats a key
   word of beat 1, so the restart feels like a rhyme: no number, no sign-off, never a fragment or a trailing "..."
   (`studio check` refuses `LOOP_FRAGMENT`).

## Retention & Behavioral Rules (v4, 2026-12-15)
- **Diagnose & Scout first:** run `studio diagnose --channel mode_b` (0 quota, reads live behavioral bottlenecks and `10–20%` drop words) then `studio ideas --channel mode_b`. `studio scout --channel mode_b` shows what other channels' viewers chose: use it for subjects, never for wording, and ignore its titles that are not about space.
- **0–1 s Audiovisual Agreement ("Sisters, Not Twins"):** `title` (`<52` chars, TAM-first anchor noun), `hook_text`, Frame 0, and Beat 1 must name/show the **same** concrete subject with zero greetings, intelligible with sound off on a phone — without `hook_text` blindly parroting Beat 1 verbatim (`hook_text_is_twin == false`). Target `>=70%` Stayed-to-Watch (`>=80%` viral tier) and watch the **5–10 s hold** (`heyDominik` / `TubeBuddy`).
- **Beat 2 = 10–20% "Second Decision" Bridge (4–7.5 s danger zone, `humanizer` required):** live channel curves lost 10–14% per second on AI stock transitions (`"The easy guess is..."`, `"That should be impossible."`), and experiments show vague curiosity bait (`"wait until the end"`, `"you won't believe"`, `"this changes everything"`) backfires. Beat 2 must NEVER repeat/paraphrase Beat 1 — it must immediately advance with a number, contrast, question, or turn opener.
- **Earned-Loop, Double Payoff & Length (70 s mode, the channel's 58–78 s band):** fulfill the opening promise cleanly in the payoff beat and let the visual outcome / Double Payoff land (`1.0–1.5 s` settle) rather than choking off the final syllable to game APV. the band comes from `channels.yaml` (`deep_70s`); vary lengths and rotate formats across `HyperFrames` ladders (`ladder_window: 0`) to avoid template/stock-voice AI demonetization triggers (prefer private Voice Design / custom voice IDs when auditing alternatives to stock `Brian`/`Liam`).
- **1-Variable Experiment Discipline:** test one creative change at a time (`hook` family, voice engine, or scale format) across fixed observation windows (`24h / 7d`, waiting 1–2 days for retention data to settle); never confuse raw play-starts (`Views` post-Mar-31-2025) with `Engaged views`, and verify retention spikes aren't confusion rewinds.
## Sensory & Master-Teacher Pedagogy (v5, 2026-12-15)
Write like the master teacher every parent wants teaching their kids (Carl Sagan / Feynman / Kurzgesagt warmth and awe — zero condescension, zero AI hype):
- **Self-Recognition (`mPFC`):** place `"you"`, `"your"`, or `"our"` in Beats 1–2 and Beat 5 so viewers physically locate themselves inside cosmic scale.
- **Human-Scale Touchstone + Progressive Scaling:** anchor every abstract magnitude in a tangible everyday object (`grain of sand`, `palm`, `sugar cube`, `heartbeat`, `room`) and step smoothly across rungs (`1 -> 11 -> 1.3M`).
- **Motor & Sensory Verbs:** drive Beats 1–3 with concrete kinetic verbs (`swallows`, `crushes`, `snaps`, `twists`, `vanishes`, `stretches`) instead of static `is` / `has`.
- **Comma & Breath Chunking (`Cowan 4±1`):** keep every uninterrupted clause `<= 10` words (`studio check` flags run-on clauses in `hook_audit.sensory_pedagogy`); Beat 3 (`twist`) hits right after the pipeline's `240 ms` vocal pause + `220 ms` music-bed dropout.
- **Right-Rail UI & 1-Line Captions:** keep `hook_text` crisp (no filler wrapping into the right 180px rail); the pipeline enforces 1-line captions (`76px`, `MarginR=192`) and rotated CC0 cosmic beds (`seed=topic_key`).

- Join beats with BUT and THEREFORE. If two beats could swap places, one of them is a list item: cut it.
- A re-hook every 5-7 s: a question, a turn, a "watch", or a number. `studio check` measures the longest stretch
  without one.
- At most 15 of your own words per sentence (a quoted clause may be longer); at most 5 quoted numbers.
- Numbers are surgical, but the gate decides how short: a `{q:...}` in narration is a WHOLE clause of the quote
  (rules_v3). Pick facts whose clauses are short, and put your own words around them. A long quoted sentence in the
  middle of a beat is where the encyclopedia voice comes back: quote the one clause that carries the number.
- Every quoted number also appears as a stat badge on screen, timed to the word. Two numbers in one sentence read
  as a comparison ("25 Earth days" above "36 Earth days"), so put contrasts in one clause when the page does.
- Keep the outcome out of `title` and `hook_text`. They promise; beats 3-5 deliver.
- `title`: the first 3 words name the subject and the surprise, with the same promise as `hook_text`.
- `beats[0].footage` = the brightest, most moving, most recognisable shot of the set. The first frame is scored on
  brightness, contrast and motion, and a dark opening clip is passed over when a brighter one exists.
- Truth first: a hook may dramatise, never invent. "The Sun twists until it snaps" is what the page describes;
  "the Sun is ripping itself apart" is not.

## The viral-craft score
`studio check` prints `craft` (0-100): hook, first line, twist, re-hooks, causal spine, loop, length. `studio
render` adds the measured half: dead air, picture rhythm, first frame, loudness, music and effects, captions,
camera moves. Each lost point comes with what to change. This channel refuses a script or a render under 70
(`craft_min_score` in `studio/channels.yaml`).

## Hard rules (the CLI refuses violations, but write it right the first time)
- Every number, date and measured claim comes from a NASA page on an allowed domain (`source_domains` in
  `studio/channels.yaml`; today nasa.gov and its subdomains, such as science.nasa.gov and svs.gsfc.nasa.gov), as a
  `{q:...}` clause of a fact. Find and copy quotes with `studio source --channel mode_b --url <url> --grep <word>`.
  If you cannot quote it, cut it.
- Free words must be plain dictionary words or words on a page you cite ("nanoflares" passes because the cited
  NASA page uses it). A name with digits (Kepler-22b) passes only when a cited quote contains it exactly.
- Never imply NASA endorses the channel. Banned phrases include "official NASA", "NASA confirms",
  "according to NASA", "NASA-approved". Say "NASA's Parker Solar Probe found...".
- Never call a visualization or animation "real footage". Only say "real" for camera footage.
- No health, money or legal advice. No disasters or deaths as the hook. Not made for kids.
- One topic once per channel: check `studio topics --channel mode_b` first and pick something new.
- English only. Plain words a 14-year-old understands, but written for adults.
- Known voice quirks (measured): Kokoro reads "°F" as "degrees F" and "mph" as "M P H". Prefer a clause that spells
  the unit out ("10,000 degrees Fahrenheit") when the page has one.

## Footage queries (`beats[].footage`)
- The query searches the NASA Image and Video Library. Use 2-4 plain words that NASA titles use:
  "solar flare", "sun corona", "aurora from space", "saturn rings", "earth at night", "moon surface",
  "hurricane from space", "rocket launch", "international space station earth".
- Prefer Goddard (SDO, SVS visualizations), Kennedy, Johnson and Marshall material. JPL, ESA, Hubble/Webb
  (ESA/STScI) and university material are refused by the rights gate, so do not build a Short that needs
  only Mars rover or Webb pictures.
- Avoid topics that need real people on screen. The frame gate refuses any real (filmed or photographed) person,
  even small, in silhouette, from behind, or with a masked or goggled face; logos; and on-screen text. Drawn,
  cartoon or animated people, and hands or arms alone, are allowed.
- Pick each beat's query for what that beat SAYS (2026-12-04 review). Every shot is judged against the sentence
  spoken over it; spacecraft, satellites, instruments and other hardware are refused unless the sentence is about
  them. A shot is at most 2.4 s, so a 6 s beat needs 3 different cleared shots from one query: prefer queries with
  many results ("supernova", "neutron star", "massive star", "pulsar", "solar flare"). When no shot fits the
  sentence, the render uses a safe shot that still shows the query's subject and marks it NO MATCH on the contact
  sheet; a shot of something else (an exoplanet volcano among "massive star" results) is refused, so write a query
  whose results show the beat's subject. When nothing among a query's results passes, the shot is borrowed from the
  other beats' queries (nearest beat first) and the sheet says "from: <query>". The NASA library has no pictures of
  atoms ("atom" finds the ATom air-sampling flights), so do not build a beat that needs one.

## Scale picture (`compare`, optional, mode_b only)
When the hook compares a small thing with a big one, ask the pipeline to draw it: a balance with the small thing
on one pan and the big thing on the other, and one figure above them. It is shown over the first 2 seconds and over
the closing sentence.
```json
"compare": {"small": "cube", "small_label": "sugar cube", "big": "mountain", "big_label": "mountain",
            "figure": "{q:cube|1 billion tons}"}
```
- `small`: cube or sphere; `big`: mountain or city.
- The labels must be words spoken in beat 1. The figure is a `{q:<fact id>|<excerpt>}` of a clause of that fact
  spoken in beat 1, under the same excerpt rule as `hook_text` (`studio check` refuses anything else).

## Zoom-out ladder (`ladder`, optional, mode_b only)
For a Short about SCALE: instead of cutting between clips, the pipeline draws one continuous zoom-out from a small
thing to a huge one. Every jump to the next size gets a sound build-up that ends on a hit exactly when the camera
arrives, each hit louder than the last, and a row of magnitude chips (THOUSAND, MILLION, ...) lights up one by one.
No footage is picked for a ladder Short (each beat still carries a `footage` query: the schema asks for it).
```json
"ladder": {"rungs": [
 {"id": "earth", "kind": "body", "label": "Earth", "fact": "earth", "figure": "12,756 kilometers",
  "note": "Earth, edge to edge", "picture": "GSFC_20171208_Archive_e001788"},
 {"id": "jupiter", "kind": "body", "label": "Jupiter", "fact": "jup", "figure": "11 times", "of": "earth",
  "on": "Jupiter", "note": "Jupiter is this much wider", "draw": "banded", "tint": "tan"},
 {"id": "pour", "kind": "fill", "label": "Earths", "fact": "fill", "figure": "1.3 million Earths", "of": "earth",
  "note": "to fill the Sun"},
 {"id": "au", "kind": "orbit", "label": "Earth", "fact": "au", "figure": "150 million kilometers",
  "note": "from Earth to the Sun"},
 {"id": "lightyear", "kind": "ruler", "label": "A light-year", "fact": "ly", "figure": "9.5 trillion kilometers",
  "note": "a light-year", "defines": "light-year"},
 {"id": "proxima", "kind": "star", "label": "Proxima Centauri", "fact": "prox", "figure": "4.24 light-years",
  "note": "to the nearest star"},
 {"id": "galaxy", "kind": "galaxy", "label": "Milky Way", "fact": "mw", "figure": "100,000 light-years",
  "note": "across our galaxy"}]}
```
- 4 to 12 rungs, in the order the voice says them, with at least 3 and at most 8 jumps in size between them.
- You never type a size. `figure` is a number with its unit, copied letter for letter from the quote of `fact`, and
  the voice must say it through a `{q:...}` clause of that fact. The pipeline reads the size from the figure.
- `kind`: `body` (a sphere of that diameter; the first rung must be one), `fill` (how many of the body `of` fit in
  the body before it: a running count), `orbit` (a circle of that radius around the last body), `ruler` (a length;
  with `defines` it becomes the unit of the rungs after it, as with light-years), `star` (a point that far away),
  `galaxy` (a disc that wide; only as the last rung).
- A figure in kilometers stands on its own. A figure like "11 times" needs `of` (the body it multiplies). A figure in
  any other unit needs an earlier `ruler` that `defines` that unit.
- `on`: the spoken word the camera lands on, when that is not the number itself ("Jupiter", "Sun?").
- `label` and `note` are plain words: no digits and no number words (every number on screen comes from a fact).
- `picture`: a NASA Image Library id of a photo showing the WHOLE disc on a dark sky. It passes the same rights check
  as footage, and a picture with no clear round edge is refused. Without `picture` the body is drawn (`draw`: banded
  or plain; `tint`: tan, blue, red, grey, gold) and tagged ILLUSTRATION on screen; the description names it.
- Every rung must be bigger than the one before, and a ladder cannot be combined with `compare`.
- A script never says how the ladder is drawn. The channel setting `ladder_renderer` (`studio/channels.yaml`) does:
  `hyperframes` (mode_b since 2026-12-15: lit spheres, glows, star streaks) or `painter`. Both draw the same
  positions, numbers and timings. `hyperframes` needs Node and, once per checkout,
  `npm ci --ignore-scripts --prefix studio/hf`; if it cannot render, the render stops with the reason.

## Flight path (`flight`, optional, mode_b only)
For a story about a spacecraft far away, its route or its radio signal: studio.flight draws it, no clip is searched and
none is needed (each beat still carries a `footage` query: the schema asks for it). The route and the planets' places
are NASA/JPL Horizons positions; planet sizes, the bubble and the signal scenes are illustration and not to scale, so
never call them real footage or to scale.
```json
"flight": {"craft": "voyager-1", "scenes": [
  {"kind": "silence", "beat": 1},
  {"kind": "route", "beat": 2},
  {"kind": "signal", "beat": 2, "on": "Yet"},
  {"kind": "bubble", "beat": 3},
  {"kind": "relay", "beat": 3, "on": "waits", "labels": ["The command", "The answer"]},
  {"kind": "history", "beat": 4, "fact": "old", "years": ["1981", "2023"]},
  {"kind": "return", "beat": 5},
  {"kind": "silence", "beat": 6}]}
```
- A scene starts with its beat, or on the spoken word `on` of that beat, and lasts until the next one (1.2 s or more).
- `silence` strong signal runs out, a thin hum stays (as the last scene it runs back into the first frame) · `route`
  past Jupiter and Saturn · `signal` the hum reaches Earth · `bubble` out of the Sun's bubble · `relay` a light goes out
  and comes back · `history` years marked on the route · `return` a command lands and the strong signal comes back.
- `years` are pieces of the fact's quote and must be spoken in that scene. Labels are plain words: no digits, no number
  words.
- Do not put `bubble`, `relay` and `history` views of one kind next to each other twice: QC refuses a picture that looks
  the same for over 9 s. Cannot be combined with `ladder` or `compare`.
- A new craft: add it to `scripts/fetch_flight_data.py`, run that, then add it to `studio/flight.py` (CROSSED, NAMES)
  and `script.Flight.craft`.

## script.json (schema studio.script.v2)
```json
{
  "schema_version": "studio.script.v2",
  "channel": "mode_b",
  "topic_key": "kebab-case-unique-key",
  "title": "Why Is the Sun's Atmosphere Hotter Than Its Surface?",
  "hook_text": "Sun sky hotter than surface?",
  "beats": [
    {"role": "hook", "text": "The Sun's thin upper sky burns hotter than its surface.", "footage": "sun corona"},
    {"role": "twist", "text": "But the bright surface sits coolest, {q:photo|with temperatures reaching about 10,000 degrees Fahrenheit}.", "footage": "sun surface solar dynamics observatory"}
  ],
  "facts": [
    {"id": "photo", "quote": "It's about 250 miles thick, with temperatures reaching about 10,000 degrees Fahrenheit (5,500 degrees Celsius).", "source_url": "https://science.nasa.gov/sun/facts/"},
    {"id": "first", "quote": "On a mission to “touch the Sun,” NASA's Parker Solar Probe became the first spacecraft to fly through the corona — the Sun’s upper atmosphere — in 2021.", "source_url": "https://science.nasa.gov/mission/parker-solar-probe/"}
  ],
  "description": "2-3 plain sentences; numbers only as {q:...} clauses (sources and credits are added automatically)",
  "tags": ["space", "sun"]
}
```
The full golden script is `studio_data/test_scripts/v2/sun-corona.json` (6 beats, 6 facts). Fact ids are
lower-case, start with a letter, at most 24 characters, unique in the script. Tags are plain words only.
