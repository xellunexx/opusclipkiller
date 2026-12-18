# Scale Ladder v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans
> to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** extend the mode_b zoom-out ladder so that one ~60 s Short can run from the Planck length to the largest known
structures. Every size stays a sourced quote, and nothing an old ladder does changes.

**Architecture:**
- `studio/ladder.py` decides everything: figures, steps, scene, timeline and cues. `studio/hf.py` plus
  `studio/hf/film/scene.js` draw it.
- Every v2 behaviour is keyed to a per-rung feature. `v2_features()` names the features a ladder uses.
- The CPU painter refuses any ladder that uses one. Shared tables are only appended to.

**Tech Stack:** Python 3 / pydantic (`studio/script.py`), numpy, hyperframes (JS canvas), pytest.

**Spec:** `docs/superpowers/specs/2026-12-17-scale-ladder-v2-design.md` (approved 2026-12-17). Findings behind the
opening: `studio_data/research/clinic-2026-12-17/09-opening-findings.md`.

## Global Constraints

- **Truth gate:**
  - Each rung's `figure` is a verbatim piece of its fact's `quote`. The fact is fetched by `studio source`.
  - Number words reach the screen only through figures.
- **Rights:** a NASA picture goes through `rights.assess_nasa_record`. Silhouettes are channel-drawn or CC0, never
  CC BY-SA or of unknown licence.
- **Painter:** it must keep working on old ladders. It refuses v2 ladders with `LADDER_PAINTER_V2:<feature>`. It
  never draws one wrongly.
- **Steps 1–8 never change:** `LADDER_RISER_SEC`, `LADDER_SCALE` and the sound ids for steps 1–8 stay byte-identical.
  The voyager timeline, cue list and sound files are identical before and after.
- **MAX_HOLD_SEC stays 9.** It is never raised to make a story pass.
- **Ethics, round 8:**
  - The computed ratio is always shown, against the previous object.
  - The word stage (CANNOT FIT / MAKES NO SENSE / NOT ENOUGH ZEROES) is a smaller tag beside it, never instead of it.
  - No object is chosen or skipped to inflate a ratio.
  - Voice lines never say "everyone thinks".
- **Description:** if it exceeds `MAX_DESC_BYTES` (4900), it is refused with `DESCRIPTION_TOO_LONG`. It is never
  truncated.
- **Process:**
  - Never commit unless the operator asks. Each task ends with a CHANGELOG.md line instead of a commit.
  - Never stage the pulsar or carrington scripts, or `studio_data/contests/`.
  - ElevenLabs is not used. The test render is kokoro.
  - Downloading a silhouette set needs the operator's yes: a stop.
- **Tests:** `.venv/Scripts/python.exe -X utf8 -m pytest`. New tests go in `tests/test_studio_ladder_v2.py` unless
  stated otherwise.

## Review Focus

1. **Old ladders:** the voyager script must give an identical timeline JSON and cue list. Owner: Task 5.
2. **Quote typography:** a quote with Unicode `×`, `−` (U+2212) or a superscript exponent must parse the same as its
   ASCII form. Owner: Task 1.
3. **Shown-only figures:** if the `on` word is also spoken earlier (for example "sun" in the hook), the zoom must land
   on its first occurrence *after* the previous rung's arrival. Owner: Task 3.
4. **Edge cases of the ratio:** a ratio exactly at 1e3, 1e6, 1e12 or 1e18 falls into the higher stage. A rung smaller
   than the one before it is a `LADDER_ORDER` problem, never a chip. Owner: Task 4.
5. **A description over 4900 bytes after grouping** is refused, not cut. Owner: Task 9.

---

### Task 1: Figures in scientific notation and physical units

**Files:**
- Modify: `studio/ladder.py`: `FIGURE_RE`, `parse_figure`, `unit_key`, new `UNIT_KM`, and the
  `LADDER_UNIT_UNDEFINED` branch of `resolve`.
- Test: `tests/test_studio_ladder_v2.py`.

**Interfaces:**
- Produces:
  - `UNIT_KM: dict[str, float]`, keyed by `unit_key()` output;
  - `parse_figure(text) -> Figure | None`. `Figure.value` is the full value; `Figure.number` is the quoted
    mantissa-and-exponent text, kept as quoted for display.
  - The existing `Figure` fields are unchanged.

- [ ] **Step 1: write the failing tests.**

```python
@pytest.mark.parametrize("text,value", [
    ("1.6 × 10^-35 meters", 1.6e-35), ("1.6 x 10-35 m", 1.6e-35), ("1.6 × 10⁻³⁵ meters", 1.6e-35),
    ("1.6 × 10−35 m", 1.6e-35), ("0.84 femtometers", 0.84)])   # value is the number; km comes from UNIT_KM
def test_parse_scientific(text, value): ...
@pytest.mark.parametrize("text,km", [("5 millimeters", 5e-6), ("3 meters", 3e-3), ("2 inches", 5.08e-5),
    ("1 mile", 1.609344), ("1 AU", 149_597_870.7), ("1 light-year", 9.4607304725808e12),
    ("1 parsec", 3.0856775814913673e13), ("100 nanometers", 1e-10), ("40 micrometers", 4e-8)])
def test_unit_table_to_km(text, km): assert math.isclose(UNIT_KM[unit_key(parse_figure(text).unit)] * parse_figure(text).value, km, rel_tol=1e-9)
def test_table_unit_needs_no_ruler(): ...   # a rung "1 light-year" with no ruler above it: no LADDER_UNIT_UNDEFINED
def test_mass_still_cannot_size(): ...      # "36 billion solar masses" -> LADDER_DIMENSION_MISMATCH (unchanged)
```

- [ ] **Step 2:** run `pytest tests/test_studio_ladder_v2.py -k "scientific or unit_table or ruler or mass" -v`.
  Expected: FAIL (`UNIT_KM` is not defined).
- [ ] **Step 3: implement.**
  - Write the exponent rule as its own regex alternative ahead of the existing one. Normalise `×`/`x`, `−`/`-` and
    superscripts before matching.
  - `UNIT_KM`:
    - km 1;
    - m 1e-3; cm 1e-5; mm 1e-6; µm/micrometer/micrometre/micron 1e-9; nm/nanometer/nanometre 1e-12;
    - fm/femtometer/femtometre 1e-18. This is a plan addition: proton sizes are quoted in femtometres, and the entry
      is a definition, like the rest of the table.
    - inch 2.54e-5; foot/feet 3.048e-4; yard 9.144e-4; mile 1.609344;
    - AU / astronomical unit 149,597,870.7 (IAU 2012);
    - light-year 9.4607304725808e12;
    - parsec 3.0856775814913673e13.
  - Spelling variants go through `unit_key`.
  - A unit found in `UNIT_KM` resolves without a ruler. A `ruler` with `defines` still wins when present.
- [ ] **Step 4:** the same command, then `pytest tests/test_studio_ladder.py -q`. Expected: all PASS.
- [ ] **Step 5:** add a CHANGELOG line. No commit.

### Task 2: Rung and Ladder model

**Files:**
- Modify: `studio/script.py`: `Rung`, `Ladder`, and `Script.facts`.
- Test: `tests/test_studio_ladder_v2.py`.

**Interfaces:**
- Produces:
  - `Rung.kind` gains `"structure"`.
  - `Rung.draw` gains `"grid"` and the silhouette names `SILHOUETTES = ("ant", "dog", "baby", "adult", "elephant",
    "truck", "whale", "ship")`, exported from `studio/script.py`.
  - `Ladder.rungs` max_length is 20. `Script.facts` max_length is 24.
  - New field `Ladder.opening: Literal["dive"] | None = None`.
    - With `"dive"`, rung 1 must have `draw="grid"` and an `on` word.
    - The camera pushes in from frame 0 through a drawn atom (ILLUSTRATION: no size, no figure, not a rung). It lands
      on rung 1 at its `on` word.
    - This field is a plan decision for the round-8 opening; the JSON shape was left to the builder.
  - New field `Rung.inset: str | None`: a NASA id, structure and galaxy rungs only, shown during the rung's story.

- [ ] **Step 1: write the failing tests.**
  - `test_twenty_rungs_ok`: 20 rungs pass; 21 fail.
  - `test_facts_24`: 24 facts pass; 25 fail.
  - `test_structure_kind_and_grid_draw_validate`.
  - `test_dive_needs_grid_first`: `opening="dive"` with rung 1 `draw="plain"` raises, and the message contains
    `"dive"`.
  - `test_inset_only_on_structure_or_galaxy`.
- [ ] **Step 2:** run them. Expected: FAIL.
- [ ] **Step 3:** implement with pydantic `Literal` and `model_validator`, following the existing validators.
- [ ] **Step 4:** the new tests plus `pytest tests/test_studio_ladder.py tests/test_studio_hf.py -q`. Expected: PASS.
- [ ] **Step 5:** add a CHANGELOG line.

### Task 3: Shown-only figures, and the facts they use

**Files:**
- Modify: `studio/ladder.py: resolve` (the spoken-figure branch, `i_num`/`i_on`).
- Modify: `studio/evidence.py` (the `used` set at :746).
- Test: `tests/test_studio_ladder_v2.py`.

**Interfaces:**
- Produces: `Step.shown_only: bool`. When it is true, the arrival time is the `on` word. The figure appears on screen
  then.

- [ ] **Step 1: write the failing tests.**
  - `test_shown_only_with_on_passes`: the figure is absent from the narration, `on="ant"` is spoken, and there is no
    `LADDER_FIGURE_NOT_SPOKEN`.
  - `test_shown_only_without_on_fails`: `LADDER_FIGURE_NOT_SPOKEN`.
  - `test_unspoken_figure_not_in_quote_fails`: `LADDER_FIGURE_NOT_IN_QUOTE`, the existing code.
  - `test_on_word_first_after_previous` (Review Focus 3): "sun" is in the hook and again after rung 3. Rung 4,
    `on="sun"`, arrives at the second occurrence.
  - `test_on_order_enforced`: an `on` word spoken only before the previous rung gives `..._NOT_SPOKEN_IN_ORDER`.
  - `test_shown_only_fact_counts_as_used`: `evidence` reports no `FACT_UNUSED` for that fact.
- [ ] **Step 2:** run them. Expected: FAIL.
- [ ] **Step 3: implement.**
  - The token search for `on` starts after the previous step's arrival index.
  - The rung's fact id joins `used` when its rung resolves.
- [ ] **Step 4:** the new tests, `tests/test_studio_ladder.py` and `tests/test_studio_evidence_v3.py`. Expected: PASS.
- [ ] **Step 5:** add a CHANGELOG line.

### Task 4: The multiplier chip

**Files:**
- Modify: `studio/ladder.py`: new `multiplier_label`, `Step.ratio`, `Timeline.mults`, and `build_timeline`.
- Test: `tests/test_studio_ladder_v2.py`.

**Interfaces:**
- Produces:
  - `multiplier_label(ratio: float) -> tuple[str, str]`: (ratio text, reaction tag; `""` below 1e6).
  - `Timeline.mults: list[dict]`, one per v2 jump: `{"id", "t", "ratio": str, "tag": str, "stage": int}`. The stage is
    0 for no tag, then 1, 2 or 3.
  - In a v2 ladder, `tl.chips` and `tl.levels` stay empty (operator Q2: the chip replaces the magnitude row).
  - `levels` gets one entry per stage change, so `plan_cues` plays a note on each new word stage.
  - There is no chip into the rung after a `dive` grid card (operator O1(a)).

- [ ] **Step 1: write the failing tests.**

```python
@pytest.mark.parametrize("r,text,tag", [
    (2, "×2", ""), (40.4, "×40", ""), (999, "×1,000", ""),        # 2 sig figs; 999 rounds up but stays the <1e3 stage
    (1e3, "×1 THOUSAND", ""), (4.2e5, "×420 THOUSAND", ""),
    (1e6, "×1 MILLION", "CANNOT FIT"), (3.3e9, "×3.3 BILLION", "CANNOT FIT"),
    (1e12, "×12 ZEROES", "MAKES NO SENSE"), (5e17, "×17 ZEROES", "MAKES NO SENSE"),
    (1e18, "×18 ZEROES", "NOT ENOUGH ZEROES"), (2e20, "×20 ZEROES", "NOT ENOUGH ZEROES")])
def test_multiplier_label(r, text, tag): assert multiplier_label(r) == (text, tag)
def test_smaller_next_rung_is_order_problem(): ...   # Review Focus 4: LADDER_ORDER, no chip
def test_v2_ladder_has_mults_not_chips(): ...
def test_no_chip_after_dive_card(): ...
```

  - Stage boundaries are inclusive at the lower edge.
  - At or above 1e12 the ratio text is `×{floor(log10 r)} ZEROES`.
  - The case "×1,000" for 999 is rounded at 2 significant figures but keeps the stage of the unrounded value. That is
    honest, because the ratio is still under a thousand.
- [ ] **Step 2:** run. Expected: FAIL.
- [ ] **Step 3:** implement as pinned by the tests.
- [ ] **Step 4:** the new tests plus `tests/test_studio_ladder.py`. Expected: PASS.
- [ ] **Step 5:** add a CHANGELOG line.

### Task 5: 16 jumps, order rules, the sound pack, and the regression guard

**Files:**
- Modify: `studio/sfxsynth.py` (`LADDER_STEPS`, `LADDER_RISER_SEC`, `LADDER_SCALE`).
- Modify: `studio/ladder.py` (`LADDER_TOO_LONG`, `LADDER_ORDER`, and the riser start in `plan_cues`).
- Test: `tests/test_studio_ladder_v2.py`.

**Interfaces:**
- Produces:
  - `LADDER_STEPS = 16`.
  - `LADDER_RISER_SEC` gets 8 more entries appended: `(1.1, 1.1, 1.2, 1.3, 1.6, 2.2, 2.6, 3.2)`. The quick climb is
    short and the giants run to 3.2.
  - `LADDER_SCALE` continues the pentatonic one more octave.
  - A riser of jump k starts at `end - min(LADDER_RISER_SEC[k], end - prev_arrival - 0.1)` (D3).

- [ ] **Step 1: capture the voyager baseline before any edit.** Save `build_timeline(...).to_json()` and
  `plan_cues(...)` for `studio_data/scripts/mode_b/*voyager*.json` into
  `tests/fixtures/ladder_v2/voyager_baseline.json`. Use the same caption words as `tests/test_studio_ladder.py` uses.
  If none exist, take them from the cached kokoro take; this is the only fixture written from the current code.
- [ ] **Step 2: write the failing tests.**
  - `test_voyager_identical`: timeline JSON and cues equal the baseline.
  - `test_16_jumps_ok_17_fail`.
  - `test_structure_after_galaxy_ok`.
  - `test_body_after_galaxy_fails`.
  - `test_last_rung_galaxy_or_structure`.
  - `test_mass_on_structure_fails`.
  - `test_steps_1_8_tables_unchanged`: the first 8 entries equal the literal old tuples.
  - `test_riser_fits_gap` (D3).
  - `test_sound_pack_16_peaks`: each generated riser and note peaks at -3 dBFS or below, with no sample at |x| >= 1.0.
    Generate into `tmp_path`.
- [ ] **Step 3:** run. Expected: FAIL. `test_voyager_identical` and the table test PASS before the edit and must still
  pass after it.
- [ ] **Step 4:** implement.
- [ ] **Step 5:** the new tests plus `tests/test_studio_ladder.py`. Expected: PASS. Add a CHANGELOG line.

### Task 6: Geometry down to the Planck length, silhouettes and drawing (D4, C5)

**Stop before Step 1:** the evidence hound proposes a CC0 silhouette set and the scientific auditor checks its licence
(O2). Downloading it needs the operator's yes. Without a yes, the channel draws the 8 paths itself (simple SVG
outlines, `LICENSE.md` saying "drawn by this channel").

**Files:**
- Create: `studio/hf/film/silhouettes/<name>.svg` (8 files) and `studio/hf/film/silhouettes/LICENSE.md`.
- Modify:
  - `studio/ladder.py`: `build_scene`, `Painter.state`, new `v2_features`, and the refusal in `render`;
  - `studio/hf.py`: passes the silhouettes, `mults` and the dive into the scene data;
  - `studio/hf/film/scene.js`: draws the silhouettes, the grid, the atom drawing, structures and the chip.
- Test: `tests/test_studio_ladder_v2.py` and `tests/test_studio_hf.py`.

**Interfaces:**
- Produces:
  - `v2_features(steps: list[Step], ladder) -> list[str]`. Its names are `structure`, `silhouette`, `grid`,
    `shown_only`, `dive`, `inset` and `jumps>8`.
  - `ladder.render()` raises `LadderError("LADDER_PAINTER_V2:<first feature>")` when the list is non-empty.
  - `Painter.state(t)` stays the only frame logic that hyperframes uses, so it must handle v2. The refusal lives only
    in the CPU `render` path.
  - `Scene.x` and `views` are expressed relative to the current rung (frame width in units of the rung shown). Only
    the neighbouring rungs ±1 are placed.

- [ ] **Step 1: write the failing tests.**
  - `test_painter_refuses_v2`.
  - `test_planck_to_proton_geometry_finite`: every `state(t)` value over the Planck → proton → ant steps is finite,
    and the shown rung's on-screen size is in [0.05, 0.9] of the frame width.
  - `test_old_scene_positions_unchanged`: the voyager `Scene.x`/`views` match the baseline within 1e-9 relative.
  - `test_hf_scene_data_has_mults_and_silhouettes`.
  - `test_silhouette_contrast`: each tint against the background is ≥ 3:1 by `wcag_contrast_ratio`.
- [ ] **Step 2:** run. Expected: FAIL.
- [ ] **Step 3:** implement.
  - Tags in `scene.js`: every silhouette, the grid, the atom and every structure carry the existing ILLUSTRATION tag.
  - The chip shows the ratio large and the reaction tag smaller beside it, below the rung's quoted figure in size.
- [ ] **Step 4:** run the tests plus `tests/test_studio_ladder.py` and `tests/test_studio_hf.py`. Expected: PASS.
- [ ] **Step 5:** add a CHANGELOG line.

### Task 7: Story time on the giants (C6.3)

**Files:**
- Modify: `studio/ladder.py`: `build_timeline` (a story hold between an arrival and the next zoom), the inset in
  `Painter.state`, and `qc.ladder_checks` (unchanged limit).
- Test: `tests/test_studio_ladder_v2.py`.

- [ ] **Step 1: write the failing tests.**
  - `test_story_hold_allowed`: 10 s of quoted beats after a structure arrival builds a timeline with no problem.
  - `test_inset_fetched_through_rights`: a mock `rights.assess_nasa_record` rejection gives the existing rights
    problem code.
  - `test_max_hold_unchanged`: `MAX_HOLD_SEC == 9`.
- [ ] **Step 2:** run. Expected: FAIL.
- [ ] **Step 3:** implement. Whether creep alone passes LADDER_HOLD over 10 s is **measured** in Task 11's render. If
  it does not pass, the inset or a slow orbit of the structure supplies the change. The limit stays.
- [ ] **Step 4:** run. Expected: PASS. Add a CHANGELOG line.

### Task 8: deep_70s with a ladder (C7)

**Files:**
- Modify: whatever check refuses the combination (find it with `grep -n "ladder" studio/script.py studio/cli.py
  studio/render*.py`).
- Test: `tests/test_studio_ladder_v2.py`.

- [ ] **Step 1: write the failing test.** `test_deep70s_ladder_validates`: a deep_70s script with roles, twist and
  climax plus a 12-rung ladder has `validate(...) == []`, apart from the length estimate.
- [ ] **Step 2:** run. Expected: FAIL, or PASS if nothing refuses the combination. A PASS is a finding: record it in
  the ledger.
- [ ] **Step 3:** make the minimal change. Any deep_70s rule that truly conflicts with a ladder is **reported to the
  operator**, not bypassed.
- [ ] **Step 4:** run plus `tests/test_studio_publish_and_arm70s.py`. Expected: PASS. Add a CHANGELOG line.

### Task 9: The description: sources by URL, and the drawn objects (D1)

**Files:**
- Modify: `studio/publish.py` (the Sources block and the "Illustrations drawn by this channel" line at :298–300).
- Modify: `studio/ladder.py` (the receipt `drawn` list gains silhouettes, the grid, the atom and structures).
- Test: `tests/test_studio_publish.py`.

- [ ] **Step 1: write the failing tests.**
  - `test_sources_grouped_by_url`: three facts from one URL give one line listing their three figures.
  - `test_description_over_limit_refused` (Review Focus 5): `DESCRIPTION_TOO_LONG`, and the text is not truncated.
  - `test_drawn_list_names_silhouettes`.
- [ ] **Step 2:** run. Expected: FAIL.
- [ ] **Step 3:** implement. Grouping applies to every script. The old single-fact-per-URL output is unchanged
  byte-for-byte; add a test asserting that on an existing fixture.
- [ ] **Step 4:** run `tests/test_studio_publish.py`. Expected: PASS. Add a CHANGELOG line.

### Task 10: The video specialist agent (C8)

**Files:**
- Create: `~/.claude/agents/video-specialist.md`, copying the shape of `~/.claude/agents/perception-psychologist.md`.
- Modify: `studio_data/research/clinic/tools/sync_memory.py` (`roles` gains `"video-specialist"`).

- [ ] **Step 1:** write the agent file.
  - **Tools:** Read, Grep, Glob, WebSearch, WebFetch, the four domain connectors and the rig memory tools.
  - **Role:** editing rhythm, shot and transition pacing, motion and attention, legibility of on-screen text, visual
    hierarchy, and single-plane continuity.
  - **Inputs:** contact sheets and frames via Read, and the timeline JSON.
  - **Rules:** advice only, never blocks; every claim tagged [literature: DOI] or [house heuristic]; read-only.
  - **Memory:** the memory block, with journal `studio_data/research/clinic/journal-video-specialist.md`.
- [ ] **Step 2:** run `.venv/Scripts/python.exe -X utf8 studio_data/research/clinic/tools/sync_memory.py`. Expected:
  it prints a count, and `journal-video-specialist.md` exists.
- [ ] **Step 3:** add a CHANGELOG line. The smoke test is Task 11's review.

### Task 11: Test render, regression and closeout

- [ ] **Step 1: write the throwaway test script.** Put it in `studio_data/research/clinic-2026-12-17/scripts/`.
  - Contents: deep_70s; `opening="dive"`; a Planck grid card; 5 silhouettes; Earth, Sun, a galaxy and a structure.
  - Its facts are real pages fetched by `studio source`.
  - The opening follows the spec table: "you'd think…", the turn at 3.5–5.5 s, and the reversal at about 12 s.
- [ ] **Step 2:** run `studio check --channel mode_b --script <it> --voice` (kokoro). Expected: `ok: true`, and the
  length is 58–72.2 s.
- [ ] **Step 3:** render it locally.
  - Expected: `qc.ladder_checks` passes, including LADDER_HOLD across the 10 s story.
  - The contact sheet shows the silhouettes, the ILLUSTRATION tags and the ratio with its tag.
  - The description is at most 4900 bytes; measure and print it.
- [ ] **Step 4: regression.** `studio check` on the voyager script gives the same output as before Task 1. Save that
  output before Task 1 as `tests/fixtures/ladder_v2/voyager_check_before.json`.
- [ ] **Step 5: full suite, once.** `.venv/Scripts/python.exe -X utf8 -m pytest -q > <workspace>/full.log`. Expected:
  0 failed; name any failure.
- [ ] **Step 6:** the video-specialist agent reviews the contact sheet and timeline. This is its first run and its
  smoke test.
- [ ] **Step 7:** CHANGELOG entry and a NIGHT-PLAN log line. Kill every render process (PROCESSES line). Then report to
  the operator. No upload and no commit.
