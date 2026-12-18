# Ladder v2: real galaxy map and the way home, implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Sloan Great Wall moment draws real SDSS galaxies with YOU ARE HERE at the wedge's tip. The Short ends by
going home: it returns to YOU ARE HERE on a spoken word and descends to Planck, so the loop closes.

**Architecture:**
- A shipped map file (`studio/ladder_maps/sdss_equatorial.json`) carries the points, the wall window from Gott et al.
  2005, H0 and the credit.
- A structure rung opts in with `map: "<name>"`. It is then placed where the data puts it, not side by side, and the
  `map` op draws the real points nearest-first.
- The script's `ladder` gains `home_on` (a spoken word). The timeline then plans a pan to YOU ARE HERE and a descent to
  the first view, in place of the 0.5 s snap.

**Tech Stack:** Python 3 (studio, numpy), hyperframes `scene.js`, unittest (`.venv/Scripts/python.exe -X utf8 -m unittest`).

**Spec:** `docs/superpowers/specs/2026-12-18-ladder-real-map-and-return-design.md`

## Global Constraints

- **The map's source** is SDSS DR17 SpecObj, `class='GALAXY'`, `zWarning=0`, −2° < dec < 2°, 0.001 < z < 0.15. The
  operator downloaded it (75 614 rows). It is read as untrusted data with `python -I`.
- **Distance** d = c·z / H0, with H0 = 71 km/s/Mpc (Gott et al. 2005 §II: "H0 ≡ a,t/a = 71 km/sec Mpc").
- **The wall window** (Gott et al. 2005): "stretches from 8.7h to 13.7h" and "at a distance of 215 – 370 Mpc". That is
  RA 130.5°–205.5°, d 215–370 Mpc.
- **The tag** on screen is `SDSS DATA: EACH DOT A REAL GALAXY`. The description credits SDSS and Gott et al. 2005
  (ApJ 624:463).
- **Old ladders do not change.** A ladder without `home_on` and without `map` gives an identical timeline and scene.
  `test_old_ladders_identical` and `test_old_scene_positions_unchanged` must stay green.
- **Gates stay binding:** QC flash ≤ 3/s, `studio check` ok, `DESCRIPTION_TOO_LONG` ≤ 4900 bytes.
- **No commits** (operator rule). The ledger records files per task.

## Review Focus

1. **The descent through 57 decades of zoom** must not flash. A bright Sun or star swept through in a few frames is a
   flash; render QC is the test (Task 4).
2. **A `map` name that is not shipped** is refused by `check`, never silently illustrated. Test in Task 1.
3. **A `home_on` word the voice never says**, or one said before the last rung arrives, is refused like a rung's `on`.
   Test in Task 3.
4. **A cloud (Laniakea) with a map** shows only points within its own radius, never the wall. Test in Task 2.
5. **The meta size.** The map ships ≤ 20 000 points, so `hf.meta` stays small enough for the browser. Test in Task 1.

---

### Task 1: The shipped map and its loader

**Files:**
- Create: `scripts/reduce_sdss_slice.py`
- Create: `studio/ladder_maps/sdss_equatorial.json`
- Modify: `studio/ladder.py`, `studio/script.py`
- Test: `tests/test_studio_ladder_v2.py`

**Interfaces:**
- Produces: `ladder.load_map(name: str) -> dict | None`. It returns
  `{"points": [(theta_rad, d_mpc, wall: 0|1)], "tag": str, "credit": str, "wall_center": (theta_rad, d_mpc)}`, sorted
  by d, with the RA turned so the wall window's centroid lies at theta = 0.
- Produces: `Rung.map: str | None` (structures only). `resolve` and `problems` refuse an unknown name with
  `LADDER_MAP_UNKNOWN:<id>:<name>`.

- [ ] **Step 1: Write the failing tests.** Put them in `class RealMap`:
  - `test_shipped_map_loads_sorted_and_turned`: the points are sorted by d and there are ≤ 20 000 of them. The wall
    points are ≥ 1 000, and every one has 215 ≤ d ≤ 370 and |theta| within the turned window. The centroid theta is
    ≈ 0 (abs < 0.02).
  - `test_unknown_map_is_refused`: a structure rung with `map: "nope"` gives a problem starting with
    `LADDER_MAP_UNKNOWN`.
  - `test_map_only_on_a_structure`: `map` on a body raises the script validator.
- [ ] **Step 2: Run** `.venv/Scripts/python.exe -X utf8 -m unittest tests.test_studio_ladder_v2.RealMap`. Expected: FAIL
  or ERROR, because `load_map` is missing.
- [ ] **Step 3: Write `scripts/reduce_sdss_slice.py CSV OUT`.**
  - It skips the `#Table1` line and keeps the RA 115°–255° side, the half the wall is in.
  - It computes d with H0 = 71 and flags the wall window.
  - It keeps every wall point and strides the rest down to 20 000 in total.
  - It writes JSON with `source`, `query`, `h0`, `window`, `tag`, `credit`, and `points` as `[ra_deg (3 dp), d_mpc (1 dp), wall]`.
  - Run it once on the operator's CSV, with `-I`.
- [ ] **Step 4: Add `load_map` and the field.** `load_map` lives in `studio/ladder.py` and is cached. `Rung.map` goes
  in `studio/script.py`, validated as structure only. `resolve` checks the name.
- [ ] **Step 5: Run** the Step 2 command, then `tests.test_studio_ladder_v2`. Expected: OK.

### Task 2: A mapped structure stands where the data puts it, and draws the data

**Files:**
- Modify: `studio/ladder.py` (`_build_scene_v2`, the `Painter.__init__` maps, the structure branch of `_v2_shapes`),
  `studio/hf.py` (meta), `studio/hf/film/scene.js` (`map` op)
- Test: `tests/test_studio_ladder_v2.py`

**Interfaces:**
- Consumes: `load_map`.
- Produces: the `map` op gains `"pts": "<map name>"`, `"n": int` (points drawn, nearest first), `"ppm": px per Mpc` and
  `"c"` = YOU ARE HERE on screen. `hf.meta` carries `maps[<name>] = [[x_mpc, y_mpc, wall]]`, rotated, for scene.js.
  Unmapped structures keep today's op unchanged.

- [ ] **Step 1: Write the failing tests.** Put them in `class MappedWall`. They use the real script with `map` set on
  `laniakea` and `sloan`, as `real_painter(maps=True)`.
  - `test_wall_stands_at_its_data_distance`: `sc.x[sloan] - sc.x[anchor]` is within 2 % of the map's
    `wall_center` d, in km.
  - `test_cloud_is_centred_on_us`: `sc.x[laniakea] == sc.x[anchor]`.
  - `test_cloud_never_draws_beyond_its_radius`: on every Laniakea map op, the n-th point's d ≤ its km/2 in Mpc.
  - `test_wall_tag_is_the_data_tag`: when the wall's map shows, the tag text equals the map's tag and no
    "ILLUSTRATION" text is drawn for that rung. No arc line with rgb [150, 200, 255] is drawn.
  - `test_unmapped_structures_unchanged`: the existing `GalaxyMap` tests stay green.
- [ ] **Step 2: Run** `tests.test_studio_ladder_v2.MappedWall`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `_build_scene_v2`: a mapped wall gets x = anchor x + the wall_center d. A mapped cloud gets x = anchor x. Its view
    frames from the anchor to its right edge with the same `SPAN_PX` rule as `put`, and `last` updates as `put` does.
  - The structure branch: when the rung has a map, n = the count of points with d ≤ the reveal radius. The radius is
    `shown` × (cloud: km/2; wall: the last point's d). There is no arc, and the tag comes from the map.
  - `scene.js`: when `o.pts` is set, draw `M.maps[o.pts][0..o.n]` at `c + (x, y)·ppm`.
- [ ] **Step 4: Run** `node --check studio/hf/film/scene.js`, then `tests.test_studio_ladder_v2 tests.test_studio_hf`.
  Expected: OK.

### Task 3: Going home

**Files:**
- Modify: `studio/script.py` (`Ladder.home_on`), `studio/ladder.py` (`build_timeline`, `Painter.__init__` plan, cues)
- Test: `tests/test_studio_ladder_v2.py`

**Interfaces:**
- Produces: `Timeline.home: list[float] | None`, holding `[pan_start, pan_end]` to the YOU ARE HERE view.
  - `tl.back` then becomes the descent `[pan_end, end - 0.07]` with kind `"in"`.
  - `tl.here_at` = the home word's time.
  - The sfx keep today's cues: the heartbeat at `here_at`, and the whoosh at the descent start.

- [ ] **Step 1: Write the failing tests.** Put them in `class GoingHome`. They use the real word-clock fixture with
  `home_on` set on a word of the payoff.
  - `test_home_word_pans_to_you_are_here`: the camera at `tl.home[1]` is centred within 5 % of its width on the anchor.
  - `test_descent_lands_on_the_first_frame`: `camera(tl.end - 0.07)` equals `first_view` (rel 1e-6).
  - `test_home_word_must_be_spoken_after_the_top`: a word not in the narration, or one before `top_at`, gives
    `LADDER_HOME_WORD`.
  - `test_no_home_keeps_the_snap`: the old scripts' `tl.back` are unchanged (covered by the existing pinned tests).
- [ ] **Step 2: Run** `tests.test_studio_ladder_v2.GoingHome`. Expected: FAIL.
- [ ] **Step 3: Implement** in `build_timeline`, matching the word with the same token match used for rung `on`.
  - The pan takes `max(0.8, …)` s from the home word.
  - The descent runs to `end - 0.07`.
  - `Painter.plan` appends the pan ("io") and then the descent ("in").
- [ ] **Step 4: Run** the full ladder, hf, publish and evidence suites (the 213-test set from 2026-12-18). Expected: OK.

### Task 4: The real script, render, QC

**Files:**
- Modify: `studio_data/scripts/mode_b/2026-12-18-planck-length-to-sloan-great-wall.json`, `CHANGELOG.md`
- Test: `studio check`, `studio render`, QC JSON

- [ ] **Step 1: Edit the script.**
  - Add `map: "sdss_equatorial"` on laniakea and sloan.
  - The payoff carries no numbers: "And somewhere on that map, at its very tip, is us. Down through our galaxy, one
    star, one world, its atoms, and under them, the floor."
  - Set `home_on` to "us.".
  - The description gains the SDSS and Gott credit. If it goes over 4900 bytes, shorten the description text, never a
    source.
- [ ] **Step 2: Run** `studio check --voice`. Expected: ok true (advice allowed).
- [ ] **Step 3: Render, then look.**
  - Expected QC: passed, flash ≤ 3/s, hold ≤ 9 s.
  - Look at a strip of frames over the wall and the descent. If the descent flashes, dim the sky during it. That is a
    general rule in the Painter, with a test.
- [ ] **Step 4: Close out.** Write the CHANGELOG entry, run the full suite once, then the whole-branch review by a fresh
  reviewer.
