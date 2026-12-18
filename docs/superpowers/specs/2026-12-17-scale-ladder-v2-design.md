# Scale ladder v2: from the Planck length to the largest known structures (design)

Date: 2026-12-17. Status: draft for the operator. Approach A was chosen in conversation.

## Intent and why

The operator wants a mode_b Short about **the scale of things**:
- It starts at "the smallest length known to man", the Planck length, shown as a grid.
- It climbs in **one continuous plane** through familiar objects (ant, dog, baby, woman, elephant, truck, whale, ship,
  asteroid, Moon, Earth, Jupiter, Sun, and so on) to the largest known objects in the universe.
- At every step, the previous object stays visible as the yardstick.
- A **multiplier** grows next to each new object (×2, ×100, ×12 million…). When the numbers stop meaning anything,
  it turns into words: **CANNOT FIT → MAKES NO SENSE → NOT ENOUGH ZEROES**.
- No object appears twice.

At the top end, the voice tells the **discovery stories** of the largest objects:
- when they were found;
- how: light bent by gravity, the motion of stars, shadows in quasar light;
- how they formed;
- what we still do not know.

**Length:** about 60 s (the operator chose 60 over 44 so that three stories fit).

**Why:**
- The operator's standing rule is "every Short needs a familiar scale comparison" (memory: variety-and-cosmic-scale).
  A reusable scale format serves every later Short, not just this one.
- The reference transcripts the operator supplied (`C:\Users\ochak\OneDrive\applications\Работен плот\xx\scripts.txt`)
  are 2.5–25 million-view scale Shorts. All of them are built on "you picture it like this; in reality…".

## What the viewer sees (about 60 s, deep_70s format)

```
0–3 s    Planck grid. Voice: one line that frames it truthfully (the smallest length physics can talk about).
3–25 s   The climb: ~11 objects, ~2 s each. The voice names each object (one word or a short phrase); the size
         and the multiplier are on screen. Each jump has its build-up and hit (existing ladder sound).
25–55 s  The giants: ~3 objects, ~10 s each. The camera holds and creeps; the voice tells the story from quoted
         facts (when, how found, how formed, what is unknown). The multiplier words peak here.
55–60 s  NOT ENOUGH ZEROES, then a snap back to the first rung (the existing loop seam).
```

**Candidate giants.** These are from memory and are **unverified**: the evidence hound finds the sources and the
scientific auditor checks them before any script is written.
- **Cosmic Horseshoe black hole (2025).** Found through gravitational lensing plus the speed of stars.
- **Alcyoneus (2022).** A giant radio galaxy seen by LOFAR.
- **Giant Arc (2021).** Seen as absorption in the light of quasars, and too large for the standard model.
- **Hercules–Corona Borealis Great Wall (2013).** Found from clustered gamma-ray bursts. It is disputed, and the script
  must say so.

**Prior evidence on the channel** (`studio_data/research/clinic-2026-12-17/07-retention-four-curves.md`):
- The familiar-object zoom-out ladder "Zoom Out Until Earth Disappears" holds 97% absolute retention at the end, with
  replays. It is the best of four curves.
- The black-hole ladder falls to 26%. So it is the familiar-object zoom-out that is closest to this Short, not the
  ladder format as such.
- All four curves lose most at the hook → beat 2 seam, around 3.5–5.5 s.

## Goals

1. The ladder can carry **up to 20 rungs and 16 jumps**, and starts as small as the Planck length.
2. **A size can be shown without being spoken**, as long as it is a verbatim piece of its fact's quote. The truth rule
   is unchanged; only the "must be spoken" fit rule is lifted.
3. **The multiplier is computed by the pipeline** from the quoted sizes. Its word stages are fixed thresholds; no
   writer types a ratio.
4. **Earthly objects are drawn as silhouettes**, tagged ILLUSTRATION on screen, and named in the description.
5. **The giants get story time**: the camera holds on a rung while the voice speaks several quoted sentences, without
   the hold check refusing it.
6. **A new clinic agent, `video-specialist`**, advises on pacing, transitions, on-screen text and rendered frames.
7. **Every existing ladder script still validates and renders as before.**

## Non-goals

- Writing the script itself. That happens after the build, through the clinic: hound, auditor, writers, ethics.
- Photos of earthly objects. Silhouettes only.
- AI-generated object pictures.
- New music. The ladder sound pack is extended, not replaced.
- Uploading anything.

## Anti-goals (a failure even if it "works")

- **A number on screen with no verbatim source quote.** That is the illness treated all day today.
- **A drawn object implied to be a photo.**
- **A computed multiplier shown as if it were a measured fact.** It must be visibly derived (see C3).
- **Disputed giants stated as settled.**
- **A gate made to pass by hardcoding this video's objects or numbers.** Every change is a general mechanism.

## Constraints

- **Truth gate (unchanged):**
  - Each rung's `figure` is a verbatim piece of its fact's `quote`.
  - The fact is fetched from its `source_url` by `studio source`.
  - Number words never reach the screen except through figures.
- **Rights:** a NASA picture goes through `rights.assess_nasa_record`. Silhouettes must be drawn by the channel or come
  from a CC0 set, because the channel is monetised: no CC BY-SA, no unknown licence.
- **Renderer:** mode_b draws ladders with hyperframes (`ladder_renderer: hyperframes`; `studio/hf.py`,
  `studio/hf/film/scene.js`). The painter (`studio/ladder.py: Painter`) must keep working, or must refuse a v2 ladder
  clearly. It must never draw one wrongly.
- **Voice:** kokoro `am_michael` by default. An ElevenLabs take only on the operator's word, once.
- **Length:** deep_70s, 58–72.2 s. Ladders have only ever been standard length (the voyager script has no
  `duration_mode`), so deep_70s plus a ladder is new ground.
- **Never commit unless the operator asks.** Every change goes into CHANGELOG.md in the same session.
- **Taste is advice; only truth and fit may block.** The video specialist never blocks.

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | Extend the existing zoom-out ladder (`studio/ladder.py`, `studio/script.py: Rung/Ladder`, hyperframes scene, sound pack, QC) | Keeps the truth gate, rights, sound, QC and publish wording; reusable for every later scale Short. Most work. | **Chosen by the operator** |
| B | A one-off clip assembled by hand outside the studio | Fastest, but bypasses the truth and rights gates: numbers on screen without sources | Rejected (anti-goal) |
| C | AI-generated object pictures instead of silhouettes | Prettier, but invents details on "true size" objects, and costs credits per picture | Rejected |

## Design (what changes, by part)

### C1. Figures: very small and very large numbers, in any physical unit (`studio/ladder.py`)

Today, `FIGURE_RE` accepts `<number>[ thousand|million|billion|trillion] <unit>`. Only kilometres are a size; every
other unit needs a `ruler` rung that `defines` it (`LADDER_UNIT_UNDEFINED`).

**Changes:**
1. **Accept scientific notation as it appears in source quotes:** `1.6 × 10^-35 meters`, `1.6 x 10-35 m`, and
   superscript digits (`10⁻³⁵`). `parse_figure` returns the value. `Figure.number` keeps the quoted text for display.
2. **A fixed table of physical length units converted to km.** The conversions are definitions, not per-video values:
   - metric: m, cm, mm, µm/micrometre, nm, km;
   - imperial: inch, foot/feet, yard, mile;
   - astronomical: AU (IAU 2012: 149,597,870.7 km), light-year (IAU: 9.4607304725808e12 km), parsec.
   - Spelling variants go through `unit_key`.
   - A unit in this table no longer needs a defining ruler. A `ruler` rung stays allowed, as a narrative choice.
3. `_LINEAR_DIM_RE` / `_NON_LINEAR_DIM_RE` (`LADDER_DIMENSION_MISMATCH`) still apply. A mass ("36 billion solar
   masses") can never size a rung. A giant needs a quoted *length or width*.

### C2. Shown, not necessarily spoken (`studio/ladder.py: resolve/problems`, `studio/script.py: Rung`)

Today, `LADDER_FIGURE_NOT_SPOKEN` / `_NOT_SPOKEN_IN_ORDER` require every figure in the narration, and the zoom lands on
the spoken number (`i_num`, `i_on`).

**Change:** a rung's figure may be **shown only**.
- The rung must then have `on`: a spoken word, normally the object's name ("ant", "whale").
- The zoom arrives on that word, and the figure appears on screen at that moment.
- If the figure is also spoken, today's behaviour holds.
- Spoken order is still enforced: each rung's `on` word comes after the rung above it.
- **The truth requirement is unchanged:** the figure must be in the quote, and the fact must be fetched.
- The description lists every figure with its quote and URL, as it already does for facts.

### C3. The multiplier chip (`studio/ladder.py: Step/Timeline`, `scene.js`)

- Each body/structure rung after the first gets a chip computed by the pipeline: `×` (its size ÷ the previous rung's
  size).
- **Display rule** (shortcut: fixed thresholds; tune them only on the operator's word):
  - below 1,000: `×N`, rounded to 2 significant figures (`×2`, `×40`);
  - 1,000 to under a million: `×N THOUSAND`;
  - from 1e6: **CANNOT FIT**;
  - from 1e12: **MAKES NO SENSE**;
  - from 1e18: **NOT ENOUGH ZEROES**.
- The chip is a derived figure. It is never a quote, and it is shown smaller than the rung's own quoted figure.
- **Ethics revision (round 8, e3cf6e4b25a9faad; pending the operator's yes):**
  - The computed ratio is **always** shown, labelled as against the previous object, for example "×1 MILLION" or "20
    ZEROES".
  - The words (CANNOT FIT, MAKES NO SENSE, NOT ENOUGH ZEROES) become a smaller reaction tag beside the ratio; they never
    replace it.
  - The reason: "CANNOT FIT" alone is literally false, since the smaller object does fit.
  - No object may be chosen or skipped to push a ratio into a bigger word.
- **Open question (O1):** the Planck length to the next rung is about 1e20 (to a proton), so the very first jump would
  already say NOT ENOUGH ZEROES. That breaks the build-up of the escalation.

### C4. More rungs and more jumps (`studio/script.py: Ladder`, `studio/sfxsynth.py`)

- `Ladder.rungs` max_length goes from 12 to 20.
- `LADDER_STEPS` goes from 8 to 16. `LADDER_RISER_SEC` and `LADDER_SCALE` are extended to 16 entries:
  - **riser lengths:** the climb's quick jumps keep the short risers of about 1.1 s; the giants' risers grow to the
    current 3.2 s maximum;
  - **pitch:** the pentatonic continues for another octave.
- The synthesis is already parametric in `step`, so no new sound design is needed. Check the generated pack: peak
  -3 dB and no clipping.
- `LADDER_TOO_LONG` follows the new constant.

### C5. Silhouettes for earthly objects (`studio/script.py: Rung.draw`, `scene.js`, `studio/ladder.py: drawn_sprite`)

- **New `draw` values:**
  - one per silhouette in a small library (ant, dog, baby, adult, elephant, truck, whale, ship, and so on);
  - plus `grid` for the Planck rung.
- **Storage:** each silhouette is an SVG path, in a new folder `studio/hf/film/silhouettes/`. A `LICENSE.md` there
  says each path is drawn by the channel or CC0, with its source. The evidence hound may propose a CC0 set; nothing is
  installed without the operator.
- **On screen:** every silhouette rung is tagged ILLUSTRATION, as drawn bodies are today. Publish already lists drawn
  objects (`publish.py`, "Illustrations drawn by this channel").
- **Painter:** it either draws the same silhouettes or refuses: `LADDER_PAINTER_NO_SILHOUETTE`. The builder decides
  which; see "Left to the builder".

### C6. Giants and story time (`studio/script.py: Rung.kind`, `studio/ladder.py`, `qc.ladder_checks`)

1. **A new rung kind, `structure`.** It is a length drawn as a thin arc or wall, `figure` long, for the Giant Arc or the
   Great Wall. A radio galaxy can be a `galaxy` sized by its quoted length.
2. **Order rules:** today a galaxy must be the last rung (`LADDER_ORDER`). The new rule is that `structure` rungs may
   follow a galaxy, and the last rung is a galaxy or a structure.
3. **Story time:**
   - Between one rung's arrival and the next zoom, the voice may speak any number of quoted sentences (beats with
     `{q:…}` as usual).
   - The camera keeps its `CREEP`.
   - A rung may carry an optional `picture` (NASA library id, through the rights gate), shown as an inset during its
     story.
   - `MAX_HOLD_SEC` (9 s) stays: the measured picture must keep changing.
   - **The builder must measure** whether creep alone passes a 10 s story. If not, the inset or a slow orbit of the
     structure provides the change.
   - **Never raise the limit** to make a story pass.

### C7. deep_70s with a ladder

- Make `studio check` / `studio render` accept a deep_70s script with a ladder.
- The deep_70s rules (roles, idea gate, ending arm, length 58–72.2 s) apply unchanged.
- The loop ending's snap back to rung 1 (`RETURN_SEC`) is the seam.
- Any rule that turns out to conflict is reported to the operator, not silently bypassed.

### C8. The video specialist (`~/.claude/agents/video-specialist.md`, `studio_data/research/clinic/tools/sync_memory.py`)

**Agent file:**
- **Same shape as the other clinic agents:**
  - frontmatter with a description;
  - tools: Read/Grep/Glob, WebSearch/WebFetch, the DOMAIN connector set and the rig memory tools;
  - a "Sources (clinic)" paragraph;
  - the source-honesty rule;
  - the memory block with journal path `studio_data/research/clinic/journal-video-specialist.md`.
- **Role:** editing rhythm, shot and transition pacing, motion and attention, on-screen text legibility (size, time on
  screen, contrast), visual hierarchy, and the single-plane continuity of a ladder.
- **What it judges:** rendered frames and contact sheets, which Read can view, and the timeline JSON.
- **Rules:**
  - advice only; it never blocks;
  - every claim is tagged [literature: DOI] or [house heuristic];
  - it is read-only.

**Memory:** `sync_memory.py` `roles` gains `"video-specialist"`.

**First job:** review the contact sheet and timeline of this Short's first render.

## Verification (the builder runs these and shows the output)

- **Tests**, in the existing ladder test files plus new ones:
  - scientific notation and every unit in the table, parsed and converted;
  - a shown-only figure with an `on` word passes, and without one it fails;
  - an unspoken figure that is not in the quote fails;
  - the multiplier thresholds (just under and over 1e3, 1e6, 1e12, 1e18);
  - 20 rungs / 16 jumps pass, and 21 / 17 fail;
  - a structure after a galaxy passes, and a body after a galaxy fails;
  - a mass figure on a structure fails;
  - every old ladder test still passes.
- **Sound:** the sound pack is generated with 16 risers; peak measured at -3 dB or below for each.
- **Render:** a throwaway test ladder with placeholder facts that exist on real fetched pages: Planck grid,
  5 silhouettes, Earth, Sun, galaxy, structure, deep_70s. Render it locally:
  - `qc.ladder_checks` passes, including LADDER_HOLD across a 10 s story;
  - the contact sheet shows the silhouettes, ILLUSTRATION tags and multiplier words.
- **Regression:** re-check an old ladder script (voyager). It must validate exactly as before.
- **Full test suite** once at closeout.
- **The video specialist** reviews the test render's contact sheet: its first run, and the smoke test of the agent.

## Calls made after the builder check (designer's calls; the operator may overrule)

- **D1. Facts and description length.**
  - `Script.facts` max goes from 16 to 24 (`studio/script.py`).
  - The description's Sources block becomes one line per **source URL**, listing the quoted figures from that page,
    instead of one line per fact. Many rungs share a page, so this keeps it under `MAX_DESC_BYTES` (4900). This is
    measured on the test render's description.
  - Shown-only rungs count as using their fact, so they do not trip `FACT_UNUSED` (`evidence.py`).
  - If a real script still exceeds the limit, it is refused with `DESCRIPTION_TOO_LONG` as today. It is never
    truncated silently.
- **D2. No version flag.**
  - Every new behaviour is keyed to a per-rung feature: a `structure` kind, a silhouette or `grid` draw, a shown-only
    figure, or more than 8 jumps.
  - Shared tables are only appended to: `LADDER_RISER_SEC`, `LADDER_SCALE` and the sound ids for steps 1–8 stay
    byte-identical.
  - Goal 7 is proved by regression: the voyager script's timeline, cue list and sound files are identical before and
    after.
  - The painter refuses a ladder that uses any v2 feature, with `LADDER_PAINTER_V2:<feature>`, unless the builder
    makes it draw that feature.
- **D3. Riser length is chosen by the time available, not only by jump number.**
  - Each jump uses `min(LADDER_RISER_SEC[jump], time from the previous arrival to this arrival - 0.1 s)`.
  - Pitch still steps by jump number.
  - Old ladders that already had room get the same riser. The regression in D2 checks this.
- **D4. Geometry down to the Planck length.**
  - Doubles on one km axis cannot place a 1e-38 km object near a Sun-sized origin.
  - Both renderers lay out each view relative to its current rung: the camera frame is in units of the rung shown, and
    only neighbouring rungs are drawn.
  - This is the builder's to design. It is tested by rendering the Planck → proton → … steps.

## Left to the builder (their call; say which in the ledger)

- The exact JSON shape of the new fields: `draw` names, the `structure` geometry parameters, and the field for a
  story inset.
- Whether the painter draws silhouettes or refuses v2 ladders with a clear problem line.
- Rounding and typography of the chip, within the C3 rule.
- How silhouettes are tinted against the dark background, if contrast is fine (WCAG check already exists:
  `wcag_contrast_ratio`).

## Operator's answers (2026-12-17)

- **Q1, the climb's voice:** short own-words lines of 2–5 words per object, with no numbers. The sizes are on screen
  only.
- **Q2, the multiplier:** in v2 ladders the multiplier chip **replaces** the magnitude row. A sound cue plays at each new
  word stage. Old ladders keep the row.
- **O1, the Planck rung:** option (a). The Planck length is a separate opening card, and the climb and its chips start
  at the next rung.
- **O2, silhouettes:** a CC0 set found by the evidence hound, with the licence checked by the auditor.

## Operator's principles for the opening (2026-12-17; they govern the first 12 s of the script)

The operator's reading of the four curves:
- The 3.5–5.5 s drop is where the average attention span runs out.
- Those who swipe there would have swiped at anything other than what they wanted right now.
- The second cause is our hooks.

The operator's principles:
1. **No fast scene changes in the first 9–12 s.** Build on the first scene instead, and put every known craft trick into
   it.
2. **"Scene" means the whole build of tension, interest and a promise of reward**, not only the picture.
3. **No throwing numbers and promises at the viewer.** Mine the reference transcripts (`scripts.txt`) for the pattern,
   with the clinic.
4. **Find the right sequence of hooks**, ordered across the first 12 s as a sensory flow: picture, sound, voice,
   background, colour.
   - No abrupt saturation, and no loud promises or phrases.
   - Let the viewer reach the obvious conclusion, then turn it at once with "scientists thought so too" (an example).
   - Lead the viewer step by step, so they cannot wait for the next piece. **The script is a puzzle; it is a
     strategy.**
5. The clinic's findings on these points come back to the operator before the script.

**Conflict resolved by clinic round 8** (`studio_data/research/clinic-2026-12-17/09-opening-findings.md`; gated by the
auditor and ethics). The first 12 s are **one continuous camera move**: no cut, and a small change event every 2–3 s.

The timings below are house heuristics; the voice lines are drafts that the truth gate still has to pass.

| Time | What happens |
|---|---|
| 0–3 s | Frame 1 already moving (push-in), low saturation, music bed already sounding. The voice sets up the obvious belief in "you'd think" form, never "everyone thinks" (an ethics STOP). |
| 3.5–5.5 s | **The turn, on the old drop point.** The atom was thought uncuttable for centuries. Sources: SEP "atomos … 'uncuttable'"; AIP c. 1897 "most people thought that the atom was indivisible". Then "atoms split". A soft synced tick, no hit. |
| 5.5–10 s | The dive continues through the atom drawing (ILLUSTRATION, not a rung) to the Planck grid. The Planck figure is shown, not spoken. Its line is "where our two best theories stop agreeing" (Physics World 2003). Never "the smallest thing" and never a proven floor. |
| ~9–12 s | The camera reverses. A new question opens the climb ("how far up does it go?"). The first object arrives at ~11–12 s. |
| after 12 s | The climb **speeds up**: ~3 s per object, falling to ~1.5 s. That means ~8–10 objects; the operator decides which ones are cut. |

- **"Subconsciously" is dropped as a goal:** ethics ruled it out, and nothing in the literature supports it. Every gap
  opened is answered truly inside the video.
- **Before writing,** ask 5 people "what is the smallest thing?". If they do not say "atom", the turn has nothing to turn.
- **A trap to avoid:** "every planet fits between Earth and the Moon" (from the reference transcripts) is **false** on
  NASA's equatorial diameters (387,941 km against a 376,284 km gap). Use NASA's own line instead: "30 Earth-sized
  planets could fit in between Earth and the Moon."
