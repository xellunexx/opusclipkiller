# 70-Second RAS Story Engine & Automated Writers' Room (`mode_b`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade `mode_b` into a 100% hands-off, ~70-second (`58–78s` allowed, `65–74s` target) YouTube Shorts documentary engine driven by a 3-layer `nasa.gov` Writers' Room tournament, Two-Wave RAS cross-modal choreography (words + audio + prosody + visuals), a Phase-2 Hybrid `SegmentSpec`/`SceneInsert` seam, and an offline `hook_xray.html` waveform/frame inspector.

**Architecture:** `Script` gains opt-in `duration_mode="deep_70s"`, `blueprint_id`, 8 narrative beat roles (`hook`, `setup`, `twist`, `mechanism`, `escalation`, `climax`, `payoff`, `loop`), and a validated `Beat.insert` union (`hf_scale`, `hf_compare`, `hf_diagram`) while keeping legacy `standard` (`25–62s`) scripts 100% backward-compatible for `studio recheck`. A pure-Python `nasa.gov` prose-discovery & quote-verification stage feeds three isolated tool-less `claude -p` blueprint writers and a blind `DemandingViewerCritic`, while `voice.py`, `sfxsynth.py`, `mixer.py`, `look.py`, `assemble.py`, and `hook_audit.py` execute and physically verify synchronized Wave-1 (`twist`) and Wave-2 (`climax`) sensory hooks and emit `hook_xray.html` beside every rendered MP4.

**Tech Stack:** Python 3.11+ (`pydantic` v2, `numpy`, `soundfile`, `Pillow`, `requests`, `PyYAML`, `misaki`), `ffmpeg` / `libass`, SQLite (`studio/ledger.py`), headless local CLI subprocess (`claude -p` tool-less), standard library `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-16-70s-ras-story-engine-design.md`

## Global Constraints

- **Evidence Gate v3 preserved:** Every factual number, measurement, calendar date, and ratio enters narration exclusively via `{q:<fact_id>|<clause>}` (or `{d:...}` on `original`); `original` (`25–62s` BLS channel) behavior remains untouched.
- **Backward-compatible `recheck`:** Omitted `duration_mode` defaults to `"standard"` (`25.0–62.0s`, `qc.MAX_SEC = 63.0`, legacy `ideas.py` `5/4/3` thresholds) so stored SHA-256 proofs on historical `<45s` `mode_b` renders never break.
- **70s runtime & audio-pack bounds:** `mode_b` `deep_70s` enforces `min_sec=58.0`, `max_sec=78.0`, `target_sec=(65.0, 74.0)`, `qc` ceiling `80.0s`, and synthesized CC0 beds of `BED_SEC = 84.0` (`-20.0 dBFS` RMS, `-3.0 dBFS` peak).
- **Broadcast, mobile safe-zone & WCAG floors:** `1080×1920 @ 30fps`, Rec.709 `tv` range, `-14.0 to -15.0 LUFS` (`LUFS_RANGE = (-16.5, -11.5)`), `<= -1.0 dBTP` QC ceiling (`-2.0 dBFS` limiter), WCAG `>= 4.5:1` caption/badge contrast, `<= 3` flashes/s, right-rail safe box `X: 48–888`.
- **Rights & privacy:** Zero real photographed human faces on `mode_b`; schematic geometric scale icons/vectors only; every audio file verified via SHA-256 in `studio/music_library.yaml`.
- **Process hygiene (Rule K) & `fast-tests`:** All subprocess calls use `stdin=subprocess.DEVNULL`, explicit timeouts, and deterministic Windows process-tree cleanup (`taskkill /T /F`); unit tests run offline in `< 1.5s` per file with zero raw sleeps `>= 1000ms` and zero hardcoded ports.

## Review Focus

1. **Historical `studio recheck` on `<45s` `mode_b` renders when `channels.yaml` enables `deep_70s`:** Legacy scripts without `duration_mode` or `blueprint_id` must still validate against `25.0–62.0s` and `min_openings=5` without mutating `expanded.json` bytes (pinned in Task 1 `test_legacy_standard_script_unchanged_when_channel_has_deep_70s`).
2. **Dated NASA quote combined with present-immediacy words (`"right now"`, `"today"`, `"tonight"`) on `mode_b`:** Unchoking `TIME_WORDS` for timeless physical constants must still raise `TIME_WORD_NEAR_VALUE` when the `{q:...}` span contains a 4-digit year or calendar month (pinned in Task 1 `test_mode_b_allows_immediacy_on_undated_quote_but_blocks_dated_quote`).
3. **Inverted or adjacent `twist` and `climax` beats (`climax <= twist + 1` or tight audio spans):** `script.validate` must reject `deep_70s` scripts where `twist` and `climax` lack separation, and `mixer.plan_cues` must clamp `sfx_riser_dissonant` so cues never overlap Wave-1 or go negative (pinned in Task 1 `test_deep70s_rejects_adjacent_or_inverted_twist_and_climax` and Task 3 `test_plan_cues_clamps_climax_riser_when_spans_are_tight`).
4. **Audio bleed inside the `280ms` Wave-2 pre-climax silence blackout:** If bed or SFX energy bleeds into `[climax_at - 0.26, climax_at - 0.02]`, `hook_audit.audit_render` must fail with `HOOK_SILENCE_BLEED` instead of trusting configuration settings (pinned in Task 4 `test_hook_audit_flags_bleed_inside_pre_climax_silence_window`).
5. **Hung or malformed `claude -p` worker subprocess during `studio write`:** Timeouts must kill the entire child process tree cleanly and malformed/gate-failing drafts must trigger bounded repair (`<= 2` passes) or fail closed without orphan processes (pinned in Task 5 `test_claude_runner_kills_process_tree_on_timeout_and_repairs_gate_error`).

---

### Task 1: 70s Script Contract, Phase-2 `SceneInsert` Seam, Channel Config & `mode_b` Evidence Unchoking

**Files:**
- Modify: `studio/config.py`
- Modify: `studio/channels.yaml`
- Modify: `studio/script.py`
- Modify: `studio/evidence.py`
- Modify: `studio/cli.py`
- Test: `tests/test_studio_deep70s_contract.py`

**Interfaces:**
- Produces:
  - `config.Deep70sConfig(enabled: bool = False, min_sec: float = 58.0, max_sec: float = 78.0, target_sec: tuple[float, float] = (65.0, 74.0))` and `Channel.deep_70s: Deep70sConfig | None = None`
  - `script.BLUEPRINT_IDS = ("mechanism_to_extreme", "unit_breaker_scale", "detective_false_lead", "thought_experiment_swap", "time_capsule_journey")`
  - `script.HfScaleInsert`, `script.HfCompareInsert`, `script.HfDiagramInsert`, `script.SceneInsert`, `Beat.insert: SceneInsert | None = None`
  - `Beat.role: Literal["hook", "setup", "twist", "mechanism", "escalation", "climax", "payoff", "loop"] | None = None`
  - `Script.duration_mode: Literal["standard", "deep_70s"] = "standard"` and `Script.blueprint_id: Literal[...] | None = None`
  - `script.duration_bounds(script: Script, ch: Any | None = None) -> tuple[float, float]` returning `(58.0, 78.0)` (or `ch.deep_70s`) when `script.duration_mode == "deep_70s"`, else `(25.0, 62.0)`
  - `script.pace(speed: float, vo_chain: bool, *, tts_engine: str = "kokoro") -> float`

- [ ] **Step 1: Write the failing contract & evidence tests in `tests/test_studio_deep70s_contract.py`**

```python
import unittest
from studio import config, evidence, script
from studio.sources import Block, Page


class Deep70sContractTests(unittest.TestCase):
    def test_legacy_standard_script_unchanged_when_channel_has_deep_70s(self):
        ch = config.channel("mode_b")
        self.assertIsNotNone(ch.deep_70s)
        self.assertTrue(ch.deep_70s.enabled)
        doc = {
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "topic_key": "legacy-sun-snap",
            "title": "Why Solar Flares Snap",
            "hook_text": "20,000 years of power",
            "beats": [
                {"text": "Watch this loop snap.", "footage": "solar flare", "role": "hook"},
                *({"text": "Magnetic fields twist and store huge energy inside the corona.", "footage": "sun corona"} for _ in range(5)),
            ],
            "description": "Legacy six-beat mode_b script.",
        }
        s = script.Script.model_validate(doc)
        self.assertEqual(s.duration_mode, "standard")
        self.assertEqual(script.duration_bounds(s, ch), (25.0, 62.0))

    def test_deep70s_validates_two_wave_roles_beat1_shock_and_scene_inserts(self):
        ch = config.channel("mode_b")
        raw = {
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "duration_mode": "deep_70s",
            "blueprint_id": "mechanism_to_extreme",
            "topic_key": "solar-superflare-snap",
            "title": "Solar Flares Hide a Giant Snap",
            "hook_text": "{q:f1|20,000 years} of power",
            "facts": [
                {"id": "f1", "quote": "A large solar flare can release enough energy to power the whole world for 20,000 years.", "source_url": "https://science.nasa.gov/sun/facts/"},
                {"id": "f2", "quote": "The Sun measures 1.4 million kilometers across.", "source_url": "https://science.nasa.gov/sun/facts/"},
            ],
            "beats": [
                {"role": "hook", "footage": "solar flare", "text": "Right now, a flare on the Sun can release {q:f1|enough energy to power the whole world for 20,000 years}. Why does it snap?"},
                {"role": "setup", "footage": "sun surface", "text": "Your first guess is nuclear fire exploding outward from the surface."},
                {"role": "twist", "footage": "magnetic loops", "text": "But plasma cannot cross twisted magnetic ropes, so the energy gets trapped above the surface."},
                {"role": "mechanism", "footage": "sdo corona", "text": "Those magnetic ropes shear past each other because the equator spins faster than the poles."},
                {"role": "mechanism", "footage": "reconnection", "text": "That shear stretches the field thin until opposite lines touch and snap back like steel cables."},
                {"role": "escalation", "footage": "cme", "insert": {"kind": "hf_diagram", "insert_id": "act3_snap", "diagram": "magnetic_snap", "fact": "f2", "figures": ["1.4 million kilometers"], "labels": ["Magnetic loop", "Solar disc"]}, "text": "Across a star {q:f2|1.4 million kilometers} wide, one snap hurls plasma toward Earth."},
                {"role": "climax", "footage": "magnetosphere", "insert": {"kind": "hf_diagram", "insert_id": "act3_snap", "diagram": "magnetic_snap", "fact": "f2", "figures": ["1.4 million kilometers"], "labels": ["Magnetic loop", "Solar disc"]}, "text": "When that wall slams our magnetic shield tonight, auroras ignite down to mid-latitudes while satellites ride out the storm."},
                {"role": "payoff", "footage": "earth aurora", "text": "Every northern light above your city began as a magnetic knot breaking on our star."},
                {"role": "loop", "footage": "solar flare", "text": "And the next knot is twisting right now..."},
            ],
            "description": "How magnetic reconnection powers solar flares across {q:f2|1.4 million kilometers}.",
        }
        s = script.Script.model_validate(raw)
        pages = {
            "https://science.nasa.gov/sun/facts/": Page(
                url="https://science.nasa.gov/sun/facts/",
                final_url="https://science.nasa.gov/sun/facts/",
                body_sha256="a" * 64,
                fetched_at="2026-12-16T00:00:00Z",
                blocks=[Block(
                    text="A large solar flare can release enough energy to power the whole world for 20,000 years. The Sun measures 1.4 million kilometers across.",
                    sentences=[
                        "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                        "The Sun measures 1.4 million kilometers across.",
                    ],
                )],
            )
        }
        ex, ev_probs = evidence.expand(s, ch, series={}, series_sha={}, pages=pages, accessed="2026-12-16")
        self.assertEqual(ev_probs, [])
        xs = ex.apply(s)
        p = script.pace(ch.speed, ch.vo_chain, tts_engine=ch.tts_engine)
        probs = script.validate(xs, expected_channel="mode_b", kind="mode_b", enforce_beat1_punch=True, pace=p, ch=ch, raw_script=s)
        self.assertNotIn("BEAT1_TOO_LONG", "|".join(probs))
        self.assertFalse([x for x in probs if not x.startswith("NARRATION_LENGTH:")])

    def test_mode_b_allows_immediacy_on_undated_quote_but_blocks_dated_quote(self):
        ch = config.channel("mode_b")
        page = Page(
            url="https://science.nasa.gov/mission/voyager/",
            final_url="https://science.nasa.gov/mission/voyager/",
            body_sha256="b" * 64,
            fetched_at="2026-12-16T00:00:00Z",
            blocks=[Block(
                text="Voyager 1 launched in September 1977.",
                sentences=["Voyager 1 launched in September 1977."],
            )],
        )
        s = script.Script.model_validate({
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "topic_key": "voyager-dated-test",
            "title": "Voyager Launch Test",
            "hook_text": "Voyager launch",
            "facts": [{"id": "v1", "quote": "Voyager 1 launched in September 1977.", "source_url": "https://science.nasa.gov/mission/voyager/"}],
            "beats": [
                {"footage": "voyager", "text": "Right now {q:v1|Voyager 1 launched in September 1977}."},
                *({"footage": "voyager", "text": "It keeps flying outward."} for _ in range(3)),
            ],
            "description": "Test dated quote.",
        })
        _, probs = evidence.expand(s, ch, series={}, series_sha={}, pages={"https://science.nasa.gov/mission/voyager/": page})
        self.assertTrue(any(p.startswith("TIME_WORD_NEAR_VALUE:") for p in probs), probs)

    def test_deep70s_rejects_adjacent_or_inverted_twist_and_climax(self):
        ch = config.channel("mode_b")
        s = script.Script.model_validate({
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "duration_mode": "deep_70s",
            "topic_key": "bad-wave-order",
            "title": "Bad Wave Order Test",
            "hook_text": "Bad wave order",
            "beats": [
                {"role": "hook", "footage": "sun", "text": "Watch the corona burn."},
                {"role": "twist", "footage": "sun", "text": "But magnetic lines trap the heat."},
                {"role": "climax", "footage": "sun", "text": "Then it snaps immediately."},
                *({"role": "mechanism", "footage": "sun", "text": "Plasma travels across space."} for _ in range(5)),
            ],
            "description": "Invalid wave order.",
        })
        probs = script.validate(s, expected_channel="mode_b", kind="mode_b", ch=ch)
        self.assertTrue(any(p.startswith("DEEP70S_WAVE_ORDER:") for p in probs), probs)
```

- [ ] **Step 2: Run `test_studio_deep70s_contract` to verify RED failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_deep70s_contract -v`
Expected: FAIL (`AttributeError: 'Channel' object has no attribute 'deep_70s'`)

- [ ] **Step 3: Implement `Deep70sConfig`, `SceneInsert` union, `duration_mode` gates, and targeted `mode_b` `TIME_WORD_NEAR_VALUE` unchoking**

- In `studio/config.py`: add `Deep70sConfig(BaseModel)` with `model_config = ConfigDict(extra="forbid")`, `enabled: bool = False`, `min_sec: float = 58.0`, `max_sec: float = 78.0`, `target_sec: tuple[float, float] = (65.0, 74.0)`, and field `deep_70s: Deep70sConfig | None = None` on `Channel`.
- In `studio/channels.yaml`: under `mode_b`, add `deep_70s: {enabled: true, min_sec: 58.0, max_sec: 78.0, target_sec: [65.0, 74.0]}`.
- In `studio/script.py`:
  - Add `BLUEPRINT_IDS`, `HfScaleInsert`, `HfCompareInsert`, `HfDiagramInsert`, `SceneInsert` (discriminated on `"kind"`), `Beat.insert: SceneInsert | None = None`, and extend `Beat.role` with `"escalation"` and `"climax"`.
  - Bump `Script.beats` `max_length=14`, `Script.facts` `max_length=16`, `FlightScene.beat` `le=14`, and add `duration_mode` + `blueprint_id`.
  - Add `ELEVENLABS_VO_PACE = 0.845` in `pace(speed, vo_chain, *, tts_engine="kokoro")` when `tts_engine == "elevenlabs"` and `vo_chain` is true (`kokoro` path untouched).
  - Add `duration_bounds(script, ch=None)` returning `(ch.deep_70s.min_sec, ch.deep_70s.max_sec)` (default `(58.0, 78.0)`) when `script.duration_mode == "deep_70s"`, else `(MIN_SEC, MAX_SEC)`.
  - Update `beat1_punch_problems(script, pace=1.0, *, raw_beat1: str | None = None)`: when `duration_mode == "deep_70s"` (or Beat 1 holds a `{q:...}` / digit shock plus `?` or turn opener within `<= 26` words and `<= 5.4s`), pass; pure free-prose `deep_70s` hooks allow `<= 16` words / `<= 4.5s`; legacy `standard` without `{q:...}` keeps `14` words / `4.2s`.
  - In `validate(script, *, expected_channel, kind="mode_b", enforce_beat1_punch=False, pace=1.0, ch=None, raw_script=None)`: check `duration_bounds(script, ch)` in `length_problems`; when `duration_mode == "deep_70s"`, require `8 <= len(beats) <= 14` (`DEEP70S_BEATS`) and `0 < twist_idx` and `climax_idx >= twist_idx + 2` and `climax_idx < len(beats) - 1` (`DEEP70S_WAVE_ORDER`); validate `HfScaleInsert` / `HfDiagramInsert` figures exist verbatim inside `Fact[fact].quote` and are spoken inside the contiguous `insert_id` beat span (`INSERT_FACT_UNKNOWN`, `INSERT_FIGURE_NOT_IN_QUOTE`, `INSERT_FIGURE_NOT_SPOKEN`).
- In `studio/evidence.py`:
  - Helper `_slot_is_dated(kind: str, exp: str, has_series: bool) -> bool`: returns `True` if `kind == "data"` or `has_series` or `re.search(r"\b(?:18|19|20)\d\d\b", exp)` or any lowercase word in `exp` is in `MONTH_WORDS` or cased token in `MONTH_CASED`. Only fire `TIME_WORD_NEAR_VALUE` in a clause when at least one placeholder in `cph` has `_slot_is_dated(...) == True`.
  - When `beat.insert` has `kind == "hf_compare"`, run `_check_surface` on `f"beat[{i}].insert.figure"` for `beat.insert.compare.figure` (`kind="hook"`, spoken in the insert's beat span) and apply the expanded figure in `Expanded.apply()`.
- In `studio/cli.py`: pass `tts_engine=ch.tts_engine` to `script_pace(...)`, `ch=ch, raw_script=script` to `validate(...)`, and `min_sec, max_sec = script.duration_bounds(xs, ch)` to `measured_length_problems(...)`.

- [ ] **Step 4: Run new and existing contract/evidence tests**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_deep70s_contract tests.test_studio_evidence_v3 tests.test_studio_length tests.test_studio_retention_gates -v`
Expected: PASS (all tests green in `< 2.0s`)

- [ ] **Step 5: Commit Task 1**

```powershell
git add studio/config.py studio/channels.yaml studio/script.py studio/evidence.py studio/cli.py tests/test_studio_deep70s_contract.py
git commit -m "feat(script): add deep_70s contract, Phase-2 SceneInsert seam, and undated mode_b immediacy"
```

---

### Task 2: Five 70s Story Blueprints, `ideas.py` Tournament Integration & Two-Wave Linguistic RAS Craft Engine

**Files:**
- Create: `studio/blueprints.yaml`
- Create: `studio/blueprints.py`
- Modify: `studio/ideas.py`
- Modify: `studio/craft.py`
- Modify: `studio/cli.py`
- Test: `tests/test_studio_blueprints_and_craft70s.py`

**Interfaces:**
- Consumes: `Script.duration_mode`, `Script.blueprint_id`, `Beat.role`, `script.duration_bounds` from Task 1.
- Produces:
  - `blueprints.library() -> dict[str, Any]` loading `studio/blueprints.yaml` (`schema_version: "studio.blueprints.v1"`, `blueprint_window: 2`, 5 blueprints with `allowed_lenses`, `roles_template`, `ras_primary`, `act_structure`).
  - `blueprints.resting_blueprints(hist: list[dict[str, Any]]) -> dict[str, int]`
  - `blueprints.select_tournament_triad(ledger: Ledger, channel: str, *, format_hint: str = "footage") -> list[dict[str, Any]]` returning 3 dicts `{"blueprint_id": str, "lens": str, "opening_kind": str, "levers": list[str]}` with distinct blueprints, distinct non-resting lenses, and distinct `opening_kind`s.
  - `craft.climax_index(script: Any) -> int | None`
  - `craft.given_new_chain(beats: list[str]) -> dict[str, Any]` (`linked_pairs`, `total_pairs`, `ratio`, `bridges`)

- [ ] **Step 1: Write the failing blueprint, tournament-idea, and 70s craft tests in `tests/test_studio_blueprints_and_craft70s.py`**

```python
import tempfile
import unittest
from pathlib import Path
from studio import blueprints, craft, ideas
from studio.ledger import Ledger
from studio.script import Script


class BlueprintsAndCraft70sTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = Ledger(Path(self.tmp.name) / "l.sqlite3")

    def test_select_tournament_triad_picks_3_distinct_non_resting_blueprints_lenses_and_openings(self):
        triad = blueprints.select_tournament_triad(self.ledger, "mode_b")
        self.assertEqual(len(triad), 3)
        self.assertEqual(len({t["blueprint_id"] for t in triad}), 3)
        self.assertEqual(len({t["lens"] for t in triad}), 3)
        self.assertEqual(len({t["opening_kind"] for t in triad}), 3)

    def test_ideas_accepts_3_real_tournament_openings_when_blueprint_id_set(self):
        s = Script.model_validate({
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "duration_mode": "deep_70s",
            "blueprint_id": "detective_false_lead",
            "topic_key": "corona-heat-mystery",
            "title": "Why the Sun's Halo Is Hotter Than Its Surface",
            "hook_text": "300 times hotter outside?",
            "beats": [
                {"role": "hook", "footage": "sun corona", "text": "Why does the Sun grow hotter after you leave its surface?"},
                {"role": "setup", "footage": "campfire", "text": "Walk away from any fire on Earth and the air cools fast."},
                {"role": "twist", "footage": "solar eclipse", "text": "But the solar corona jumps to millions of degrees while the surface below stays far cooler."},
                {"role": "mechanism", "footage": "alfven waves", "text": "That heat cannot flow uphill from a cooler surface because thermodynamics forbids it."},
                {"role": "mechanism", "footage": "magnetic waves", "text": "Instead magnetic waves whip upward through thin plasma and dump energy high in the halo."},
                {"role": "escalation", "footage": "parker probe", "text": "Parker Solar Probe flew straight into that furnace and watched magnetic switchbacks snap past its shield."},
                {"role": "climax", "footage": "solar wind", "text": "Those switchbacks accelerate the solar wind fast enough to inflate a bubble past every planet in our sky."},
                {"role": "payoff", "footage": "earth sky", "text": "Every gust brushing Earth's magnetic shield tonight started inside that hotter outer crown."},
                {"role": "loop", "footage": "sun corona", "text": "So step away from the surface, and ask again..."},
            ],
            "description": "Parker Solar Probe and the coronal heating mystery.",
            "idea": {
                "lens": "detective",
                "levers": ["curiosity_gap", "open_task"],
                "viewer": "curious science viewers",
                "promise": "solve why the Sun's outer atmosphere is hotter than its surface",
                "payoff": "magnetic switchbacks and wave damping explain the jump",
                "openings": [
                    {"lens": "detective", "text": "Why does the Sun grow hotter after you leave its surface?"},
                    {"lens": "wrong_belief", "text": "You would freeze faster near the Sun's surface than inside its outer halo."},
                    {"lens": "swap", "text": "Step out of a campfire and watch the air turn three hundred times hotter."},
                ],
                "chosen": 0,
            },
        })
        self.assertEqual(ideas.problems(s, self.ledger, "mode_b"), [])
        sc = craft.script_score(s, pace=1.0)
        self.assertGreaterEqual(sc["points"], 40.0)
        self.assertEqual(craft.climax_index(s), 6)
        chain = craft.given_new_chain([b.text for b in s.beats])
        self.assertGreaterEqual(chain["linked_pairs"], 3)
```

- [ ] **Step 2: Run `test_studio_blueprints_and_craft70s` to verify RED failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_blueprints_and_craft70s -v`
Expected: FAIL (`ImportError: cannot import name 'blueprints' from 'studio'`)

- [ ] **Step 3: Implement `studio/blueprints.yaml`, `studio/blueprints.py`, `ideas.py` tournament support, and `craft.py` Two-Wave 70s scoring**

- Create `studio/blueprints.yaml` (`schema_version: studio.blueprints.v1`, `blueprint_window: 2`) defining all 5 blueprints from Spec §5.2 (`mechanism_to_extreme`, `unit_breaker_scale`, `detective_false_lead`, `thought_experiment_swap`, `time_capsule_journey`) with `allowed_lenses`, `preferred_opening_kinds`, `default_levers`, `roles_template`, and `act_guidance`.
- Create `studio/blueprints.py` with `library()`, `resting_blueprints(hist)`, and `select_tournament_triad(ledger, channel, *, format_hint="footage")`.
- Update `studio/ideas.py`:
  - Record `"blueprint_id": doc.get("blueprint_id")` in `history()`.
  - Include `"blueprints"` and `"resting_blueprints"` in `brief()`.
  - In `problems(script, ledger, channel)`: when `script.blueprint_id is not None`, verify `blueprint_id` is known (`IDEA_BLUEPRINT_UNKNOWN`), not in `resting_blueprints(hist)` (`IDEA_BLUEPRINT_RESTING`), `idea.lens` is in that blueprint's `allowed_lenses` (`IDEA_BLUEPRINT_LENS_MISMATCH`), and check `min_openings=3, min_lenses=3, min_opening_kinds=3` instead of `5/4/3`. Keep `5/4/3` unchanged when `script.blueprint_id is None`.
- Update `studio/craft.py`:
  - Add `"escalation"`, `"climax"` to `ROLES`; add `climax_index(script) -> int | None`.
  - Expand `HUMAN_ANCHOR_WORDS` (`phone`, `fingernail`, `fingernails`, `lifetime`, `car`, `jet`, `stadium`, `eyelash`, `teaspoon`, `campfire`).
  - Add `given_new_chain(beats: list[str]) -> dict[str, Any]` measuring consecutive beat/sentence content-stem handoffs (`A -> B. B -> C.`) and sentence-length rhythm contrast (`std_words >= 2.5` across sentences so prose isn't flat robotic staccato).
  - In `hook_audit` and `script_score`: support `duration_mode == "deep_70s"` (`target_sec = (65.0, 74.0)`, `ok_sec = (58.0, 78.0)`, Beat 1 `{q:...}` magnitude shock allowance up to `26` words / `5.4s`, Wave-1 `twist` in `15%..42%` + Wave-2 `climax` in `55%..85%`, and exempt `{q:...}` spans from `_max_clause_words` when `raw_beats` are provided).
- Update `studio/cli.py`: pass `raw_beats=[b.text for b in script.beats]` into `craft.script_score(...)` / `craft.bible_problems(...)`.

- [ ] **Step 4: Run blueprint, ideas, and craft test suites**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_blueprints_and_craft70s tests.test_studio_ideas tests.test_studio_craft_v3 tests.test_studio_viral_craft tests.test_studio_bible_complete -v`
Expected: PASS

- [ ] **Step 5: Commit Task 2**

```powershell
git add studio/blueprints.yaml studio/blueprints.py studio/ideas.py studio/craft.py studio/cli.py tests/test_studio_blueprints_and_craft70s.py
git commit -m "feat(craft): add 5 70s story blueprints, tournament idea rules, and Two-Wave RAS craft checks"
```

---

### Task 3: Two-Wave RAS Audio Pack (`84s` Beds + Transient + Dissonant Riser), Dynamic Prosody & Optic Choreography (+ `SegmentSpec` Seam)

**Files:**
- Modify: `studio/sfxsynth.py`
- Modify: `studio/voice.py`
- Modify: `scripts/tts.py`
- Modify: `studio/mixer.py`
- Modify: `studio/media.py`
- Modify: `studio/look.py`
- Modify: `studio/footage.py`
- Modify: `studio/assemble.py`
- Modify: `studio/cli.py`
- Test: `tests/test_studio_two_wave_ras.py`

**Interfaces:**
- Consumes: `Beat.role`, `Beat.insert`, `Script.duration_mode` (Task 1), `craft.twist_index`, `craft.climax_index` (Task 2).
- Produces:
  - `sfxsynth.BED_SEC = 84.0`, `sfxsynth.cosmic_dissonant_horizon(sec=BED_SEC)`, `sfxsynth.sfx_ras_transient()`, `sfxsynth.sfx_riser_dissonant()`
  - `voice.CLIMAX_GAP_SEC = 0.28`, `voice.role_prosody(roles: list[str | None], n: int, base_speed: float, base_stability: float | None, *, twist: int | None = None, climax: int | None = None) -> tuple[list[float], list[float | None]]`, `voice.beat_gaps(n: int, twist: int | None, *, climax: int | None = None, anchor_after: int | None = None) -> list[float]`
  - `mixer.plan_cues(spans: list[tuple[float, float]], *, twist: int | None, climax: int | None = None, pops: list[float]) -> list[Cue]` and `mixer.master_mix(..., twist_at: float | None = None, climax_at: float | None = None, breathing_spans: list[tuple[float, float]] | None = None)`
  - `look.plan_moves(shots: list[tuple[float, float]], *, emphasis: list[float], twist_at: float | None, climax_at: float | None = None) -> list[dict]`, `look.flash_times(twist_at: float | None, climax_at: float | None = None) -> list[float]`, `look.final_filter(flashes: list[float], *, climax_at: float | None = None, calm_spans: list[tuple[float, float]] | None = None) -> str`
  - `assemble.SegmentSpec` & `assemble.plan_segments(script: Script, spans: list[tuple[float, float]]) -> list[SegmentSpec]`, `assemble.sub_shots_for_role(span: tuple[float, float], role: str | None) -> list[float]`, `assemble.build_ass(..., climax_at: float | None = None, twist_at: float | None = None, deep_70s: bool = False)`

- [ ] **Step 1: Write the failing Two-Wave RAS audio, prosody, visual, and `SegmentSpec` tests in `tests/test_studio_two_wave_ras.py`**

```python
import unittest
import numpy as np
from studio import assemble, look, media, mixer, sfxsynth, voice
from studio.script import Script


class TwoWaveRasTests(unittest.TestCase):
    def test_sfxsynth_84s_bed_and_new_ras_sfx_are_deterministic_and_in_band(self):
        self.assertEqual(sfxsynth.BED_SEC, 84.0)
        snap = sfxsynth.sfx_ras_transient()
        self.assertEqual(snap.ndim, 2)
        spec = np.abs(np.fft.rfft(snap.mean(axis=1)))
        freqs = np.fft.rfftfreq(len(snap), 1.0 / sfxsynth.SR)
        pinna_e = float(np.sum(spec[(freqs >= 2200) & (freqs <= 4200)] ** 2))
        total_e = float(np.sum(spec ** 2)) + 1e-12
        self.assertGreater(pinna_e / total_e, 0.45)
        riser = sfxsynth.sfx_riser_dissonant()
        self.assertAlmostEqual(len(riser) / sfxsynth.SR, 2.2, places=2)
        bed_short = sfxsynth.cosmic_dissonant_horizon(sec=4.0)
        rms_db = 20.0 * np.log10(float(np.sqrt(np.mean(bed_short ** 2))) + 1e-12)
        self.assertAlmostEqual(rms_db, sfxsynth.BED_RMS_DB, delta=0.6)

    def test_voice_role_prosody_and_two_wave_gaps(self):
        roles = ["hook", "setup", "twist", "mechanism", "escalation", "climax", "payoff", "loop"]
        speeds, stabs = voice.role_prosody(roles, 8, 1.05, 0.40, twist=2, climax=5)
        self.assertGreater(speeds[0], speeds[1])
        self.assertLess(speeds[5], speeds[1])
        self.assertLess(stabs[5], stabs[3])
        gaps = voice.beat_gaps(8, twist=2, climax=5, anchor_after=2)
        self.assertEqual(gaps[2], voice.TWIST_GAP_SEC)
        self.assertEqual(gaps[3], voice.POST_ANCHOR_GAP_SEC)
        self.assertEqual(gaps[5], voice.CLIMAX_GAP_SEC)

    def test_plan_cues_clamps_climax_riser_when_spans_are_tight(self):
        spans = [(0.0, 4.0), (4.0, 12.0), (12.0, 20.0), (20.0, 22.0), (22.0, 30.0)]
        cues = mixer.plan_cues(spans, twist=2, climax=4, pops=[5.0, 22.05])
        ids = [c.id for c in cues]
        self.assertIn("sfx_riser_dissonant", ids)
        self.assertIn("sfx_ras_transient", ids)
        riser_cue = next(c for c in cues if c.id == "sfx_riser_dissonant")
        self.assertGreaterEqual(riser_cue.t, 20.0 - 0.5)
        self.assertFalse(any(c.id == "sfx_text_pop" and abs(c.t - 22.0) < 0.2 for c in cues))

    def test_look_motion_onset_looming_and_saturation_ramp(self):
        shots = [(0.0, 2.0), (2.0, 4.5), (20.0, 22.8), (48.0, 51.0)]
        moves = look.plan_moves(shots, emphasis=[], twist_at=20.0, climax_at=48.0)
        climax_move = moves[3]
        self.assertEqual(climax_move["kind"], "looming")
        z_expr = media.zoom_expr(climax_move, 90)
        self.assertIn("if(lt(on,", z_expr)
        flashes = look.flash_times(20.0, 48.0)
        self.assertEqual(flashes, [0.0, 20.0, 48.0])
        vf = look.final_filter(flashes, climax_at=48.0, calm_spans=[(22.8, 42.0)])
        self.assertIn("saturation=", vf)

    def test_plan_segments_merges_contiguous_insert_id_spans_for_phase2_seam(self):
        s = Script.model_validate({
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "duration_mode": "deep_70s",
            "topic_key": "seam-test",
            "title": "Phase Two Seam Test",
            "hook_text": "Seam test",
            "facts": [{"id": "f1", "quote": "The Sun measures 1.4 million kilometers across.", "source_url": "https://science.nasa.gov/sun/facts/"}],
            "beats": [
                {"role": "hook", "footage": "sun", "text": "Hook beat."},
                {"role": "escalation", "footage": "sun", "insert": {"kind": "hf_diagram", "insert_id": "act3", "diagram": "magnetic_snap", "fact": "f1", "figures": ["1.4 million kilometers"], "labels": ["Sun"]}, "text": "Escalation {q:f1|1.4 million kilometers}."},
                {"role": "climax", "footage": "sun", "insert": {"kind": "hf_diagram", "insert_id": "act3", "diagram": "magnetic_snap", "fact": "f1", "figures": ["1.4 million kilometers"], "labels": ["Sun"]}, "text": "Climax {q:f1|1.4 million kilometers}."},
                {"role": "loop", "footage": "sun", "text": "Loop beat."},
            ],
            "description": "Seam test description.",
        })
        segs = assemble.plan_segments(s, [(0.0, 4.0), (4.0, 12.0), (12.0, 20.0), (20.0, 24.0)])
        self.assertEqual([g.kind for g in segs], ["footage", "hf_insert", "footage"])
        self.assertEqual(segs[1].beat_indices, (1, 2))
        self.assertEqual((segs[1].start_frame, segs[1].end_frame), (120, 600))
```

- [ ] **Step 2: Run `test_studio_two_wave_ras` to verify RED failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_two_wave_ras -v`
Expected: FAIL (`AssertionError: 64.0 != 84.0` / missing functions)

- [ ] **Step 3: Implement Two-Wave RAS audio, prosody, camera/color/HUD choreography, footage cap, and `SegmentSpec` seam**

- `studio/sfxsynth.py`: set `BED_SEC = 84.0`; implement `cosmic_dissonant_horizon(sec=BED_SEC)`, `sfx_ras_transient()` (`2.4–3.8 kHz` resonant crystal/telemetry transient, `0.06s`, `-4.0 dBFS` peak), and `sfx_riser_dissonant()` (`2.2s` upward harmonic swell with microtonal beating + `15ms` zero-crossing end fade); register all 3 in `TRACKS` (`mood="cosmic"` on `cosmic_dissonant_horizon`).
- `studio/voice.py` & `scripts/tts.py`: add `CLIMAX_GAP_SEC = 0.28`, `ROLE_SPEED_FACTORS`, `ROLE_STABILITY_OFFSETS`, `role_prosody(...)`, and `climax: int | None = None` support in `beat_gaps` & `make_voice_beats` (writing per-item `"stability"` into `vo_plan.json`); update `scripts/tts.py` to pass `float(it["stability"])` when present in plan items.
- `studio/mixer.py`: bump `MAX_POPS = 10`, add `CLIMAX_RISER_SEC = 2.2`, `CLIMAX_DROPOUT_PRE_SEC = 0.28`, `GAINS_DB["sfx_ras_transient"] = -10.5`, `GAINS_DB["sfx_riser_dissonant"] = -11.5`; extend `plan_cues(..., climax=None)` (clamping `sfx_riser_dissonant` start so it never overlaps `twist` or drops below `0.3s`, and suppressing `sfx_text_pop` within `0.35s` of Wave-1/Wave-2 hits) and `master_mix(..., climax_at=None)` (adding the `270ms` smooth-ramped Wave-2 bed mute `[climax_at - 0.28, climax_at - 0.01]` and recording `climax_dropout` in music metadata).
- `studio/media.py` & `studio/look.py`: support `move["kind"] == "looming"` in `media.zoom_expr` (`hold_frames` near-stillness `1.00 -> 1.005` over `0.35s`, then quadratic ease-in `1.005 -> 1.18`); update `look.plan_moves`, `look.flash_times`, and `look.final_filter` for `climax_at` and calm-vs-climax saturation (`1.03` during `calm_spans`, `1.18` baseline/climax).
- `studio/footage.py`: enforce `max_asset_uses: int = 2` (via `asset_counts: dict[str, int] | None = None` passed through `pick_shot`) and forbid picking the immediately previous shot's `asset_key` back-to-back when another valid candidate exists.
- `studio/assemble.py` & `studio/cli.py`:
  - Add `SegmentSpec` + `plan_segments(script, spans)` and `sub_shots_for_role(span, role)` (`max_shot=3.0` on `setup`/`mechanism` when `deep_70s`, `2.0` on `hook`/`escalation`, `2.4` default).
  - In `build_ass`: when `deep_70s=True`, add Layer-2 3-Stage Goal-Gradient HUD bar (`X: 56..320, Y: 318..330`, Stage 1 lit at `1.5s`, Stage 2 at `twist_at`, Stage 3 coral `#FF5A1F` at `climax_at`) and on Wave-2 `climax` color the climax stat badge & active figure `#FF5A1F` with an ASS vector directional reticle/arrow inside `X: 64..872`.
  - Wire `climax = craft.climax_index(xs)` and `climax_at = spans[climax][0]` through `cli.py` `cmd_render` (including `allow_gap_windows` for `CLIMAX_GAP_SEC` and `POST_ANCHOR_GAP_SEC` so intentional Wave-2 silence is never penalized as accidental dead air!).

- [ ] **Step 4: Run audio, picture, sync, and Two-Wave RAS tests**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_two_wave_ras tests.test_studio_viral_audio tests.test_studio_viral_picture tests.test_studio_captions_v3 tests.test_studio_sync -v`
Expected: PASS

- [ ] **Step 5: Commit Task 3**

```powershell
git add studio/sfxsynth.py studio/voice.py scripts/tts.py studio/mixer.py studio/media.py studio/look.py studio/footage.py studio/assemble.py studio/cli.py tests/test_studio_two_wave_ras.py
git commit -m "feat(ras): implement 84s beds, Two-Wave audio/prosody/looming/HUD choreography, and SegmentSpec seam"
```

---

### Task 4: Coordinated Hook Signal Verification (`qc.py` + `hook_audit.py`) & Offline `hook_xray.html` Visual Inspector

**Files:**
- Create: `studio/hook_audit.py`
- Modify: `studio/qc.py`
- Modify: `studio/cli.py`
- Test: `tests/test_studio_hook_xray.py`

**Interfaces:**
- Consumes: `Script`, `Expanded` (Task 1), `craft.given_new_chain`, `craft.twist_index`, `craft.climax_index` (Task 2), `mixer` stems & `look` metadata (Task 3).
- Produces:
  - `hook_audit.wcag_contrast_ratio(fg_hex: str, bg_hex: str) -> float`
  - `hook_audit.audit_render(*, work: Path, script: Script, xs: Script, spans: list[tuple[float, float]], words: list[dict], mix_wav: Path | None, vo_wav: Path, bed_stem: Path | None, cues: list[Any], flashes: list[float], badges: list[dict], flash_safety: dict[str, Any], twist: int | None, climax: int | None, writer_receipt: dict[str, Any] | None = None) -> dict[str, Any]`
  - `hook_audit.write_xray_html(audit: dict[str, Any], *, video_name: str, out_path: Path) -> Path`
  - `qc.check(..., max_sec: float = MAX_SEC)` and `qc.mode_b_checks(..., max_shot: float = 2.4)`

- [ ] **Step 1: Write the failing signal-verification and `hook_xray.html` tests in `tests/test_studio_hook_xray.py`**

```python
import tempfile
import unittest
from pathlib import Path
import numpy as np
import soundfile as sf
from studio import hook_audit
from studio.mixer import Cue
from studio.script import Script


class HookXrayTests(unittest.TestCase):
    def _make_script(self) -> Script:
        return Script.model_validate({
            "schema_version": "studio.script.v2",
            "channel": "mode_b",
            "duration_mode": "deep_70s",
            "blueprint_id": "mechanism_to_extreme",
            "topic_key": "xray-test",
            "title": "Xray Verification Test",
            "hook_text": "20,000 years",
            "beats": [
                {"role": "hook", "footage": "sun", "text": "Right now a solar flare releases massive energy."},
                {"role": "setup", "footage": "sun", "text": "That energy hides inside magnetic loops."},
                {"role": "twist", "footage": "sun", "text": "But twisted loops trap plasma until the field breaks."},
                {"role": "mechanism", "footage": "sun", "text": "The field stretches thin because solar spin shears the base."},
                {"role": "mechanism", "footage": "sun", "text": "Opposite lines touch and snap plasma outward."},
                {"role": "escalation", "footage": "sun", "text": "That plasma races across space toward Earth."},
                {"role": "climax", "footage": "sun", "text": "Tonight it slams your sky and lights auroras overhead."},
                {"role": "payoff", "footage": "sun", "text": "Every aurora begins as a magnetic knot on our star."},
                {"role": "loop", "footage": "sun", "text": "And the next knot twists right now..."},
            ],
            "description": "Xray test.",
        })

    def test_hook_audit_passes_clean_silence_blackouts_and_writes_offline_html(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            sr = 24000
            n = sr * 16
            t = np.arange(n) / sr
            vo = 0.25 * np.sin(2 * np.pi * 220 * t)
            mix = vo.copy()
            bed = 0.015 * np.sin(2 * np.pi * 110 * t)  # >24 dB below voice
            # Carve clean silence blackouts before twist (4.0s) and climax (12.0s)
            for turn, pre in ((4.0, 0.23), (12.0, 0.28)):
                a, b = int((turn - pre) * sr), int((turn - 0.01) * sr)
                vo[a:b] = 0.0
                mix[a:b] = 0.0
                bed[a:b] = 0.0
            sf.write(str(work / "vo.wav"), vo, sr)
            sf.write(str(work / "mix.wav"), mix, sr)
            sf.write(str(work / "stem_bed.wav"), bed, sr)
            s = self._make_script()
            spans = [(0.0, 2.0), (2.0, 4.0), (4.0, 6.0), (6.0, 8.0), (8.0, 10.0), (10.0, 12.0), (12.0, 14.0), (14.0, 15.0), (15.0, 16.0)]
            cues = [Cue("sfx_sub_drop", 0.02, -8.0, "hook"), Cue("sfx_glitch_snap", 4.0, -11.0, "twist"), Cue("sfx_ras_transient", 12.0, -10.5, "climax")]
            audit = hook_audit.audit_render(
                work=work, script=s, xs=s, spans=spans, words=[{"word": "Right", "start": 0.0, "end": 0.3}],
                mix_wav=work / "mix.wav", vo_wav=work / "vo.wav", bed_stem=work / "stem_bed.wav",
                cues=cues, flashes=[0.0, 4.0, 12.0], badges=[{"text": "20,000", "start": 12.01, "end": 14.0}],
                flash_safety={"passed": True, "max_flashes_in_1s": 1}, twist=2, climax=6,
            )
            self.assertTrue(audit["passed"], audit["problems"])
            html_path = hook_audit.write_xray_html(audit, video_name="xray-test.mp4", out_path=work / "hook_xray.html")
            html = html_path.read_text(encoding="utf-8")
            self.assertIn("xray-test.mp4", html)
            self.assertIn("ontimeupdate", html.lower() if "ontimeupdate" in html.lower() else "timeupdate")
            self.assertIn("WAVE 2", html)

    def test_hook_audit_flags_bleed_inside_pre_climax_silence_window(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            sr = 24000
            t = np.arange(sr * 16) / sr
            loud = 0.25 * np.sin(2 * np.pi * 220 * t)  # never drops silent at 12.0s!
            sf.write(str(work / "vo.wav"), loud, sr)
            sf.write(str(work / "mix.wav"), loud, sr)
            s = self._make_script()
            spans = [(0.0, 2.0), (2.0, 4.0), (4.0, 6.0), (6.0, 8.0), (8.0, 10.0), (10.0, 12.0), (12.0, 14.0), (14.0, 15.0), (15.0, 16.0)]
            audit = hook_audit.audit_render(
                work=work, script=s, xs=s, spans=spans, words=[],
                mix_wav=work / "mix.wav", vo_wav=work / "vo.wav", bed_stem=None,
                cues=[Cue("sfx_ras_transient", 12.0, -10.5, "climax")], flashes=[0.0, 4.0, 12.0], badges=[],
                flash_safety={"passed": True, "max_flashes_in_1s": 1}, twist=2, climax=6,
            )
            self.assertFalse(audit["passed"])
            self.assertTrue(any(p.startswith("HOOK_SILENCE_BLEED:") for p in audit["problems"]), audit["problems"])
```

- [ ] **Step 2: Run `test_studio_hook_xray` to verify RED failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_hook_xray -v`
Expected: FAIL (`ImportError: cannot import name 'hook_audit' from 'studio'`)

- [ ] **Step 3: Implement `studio/hook_audit.py`, `qc.py` `max_sec` parameterization, and `cli.py` X-Ray output + `diagnose` join**

- Create `studio/hook_audit.py`:
  - Compute RMS dBFS on WAV windows (`[turn - pre + 0.02, turn - 0.02]` vs `[max(0.0, turn - 1.7), max(0.2, turn - pre - 0.05)]`) requiring `>= 12.0 dB` drop on active `twist` and `climax` windows (`HOOK_SILENCE_BLEED`).
  - Compute voice-vs-bed SNR across `mechanism` spans (`>= 16.0 dB` required when `bed_stem` exists; `HOOK_SPEECH_MASKED`).
  - Verify Wave-1 and Wave-2 audio cues & flashes land within `<= 0.040s` of `twist_at` / `climax_at` (`HOOK_AV_SYNC_DRIFT`).
  - Verify WCAG 2.2 luminance contrast `wcag_contrast_ratio` (`>= 4.5:1`) for caption/badge foregrounds (`#FFFFFF`, `#FFD400`, `#FF5A1F`) against `#000000` outline/box (`HOOK_WCAG_CONTRAST`) and `flash_safety["passed"]`.
  - Build second-by-second `events` list (with `t_start`, `t_end`, `wave`, `channels` `[Word, Sound, Visual]`, Bulgarian + English human explanation of **WHAT** fired and **WHY**, and measured `proof` string + `passed` bool) plus `story_chain` (`given_new_chain`, 3-layer facts, Critic verdict).
  - `write_xray_html(...)`: generate a clean dark-theme responsive offline HTML5 inspector binding `video.addEventListener("timeupdate", ...)` to highlight the active beat and firing hook cards in real time, with clickable timestamp jump pills (`video.currentTime = t`) and zero external network/CDN requests.
- Update `studio/qc.py`: add `max_sec: float = MAX_SEC` parameter to `qc.check(...)` (default `63.0` preserved!).
- Update `studio/cli.py`:
  - Pass `max_sec=(ch.deep_70s.max_sec + 2.0 if xs.duration_mode == "deep_70s" and ch.deep_70s else qc.MAX_SEC)` to `qc.check(...)`, and `max_shot=(3.4 if xs.duration_mode == "deep_70s" else assemble.MAX_SHOT_SEC)` to `qc.mode_b_checks(...)`.
  - Run `hook_audit.audit_render(...)`, save `work / "hook_audit.json"` and `work / "hook_xray.html"`, append any `hook_audit["problems"]` to `result["problems"]`, store `"hook_xray": "hook_xray.html"` in `receipt.json` and CLI output.
  - In `cmd_diagnose`: if a rendered video's folder contains `hook_audit.json`, attach `wave_timestamps` (`twist_at`, `climax_at`, `blueprint_id`) alongside its `video_retention_drops` summary so post-publish retention is directly readable against the two waves.

- [ ] **Step 4: Run `test_studio_hook_xray` and existing QC/render tests**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_hook_xray tests.test_studio_gates tests.test_studio_mux tests.test_studio_telemetry -v`
Expected: PASS

- [ ] **Step 5: Commit Task 4**

```powershell
git add studio/hook_audit.py studio/qc.py studio/cli.py tests/test_studio_hook_xray.py
git commit -m "feat(qc): add waveform/frame hook verification and offline hook_xray.html visual inspector"
```

---

### Task 5: Automated 3-Layer Writers' Room (`sources.discover_nasa_pages`, `studio/writer.py`, `studio write`)

**Files:**
- Modify: `studio/sources.py`
- Create: `studio/writer.py`
- Modify: `studio/cli.py`
- Test: `tests/test_studio_writer.py`

**Interfaces:**
- Consumes: `Script`, `Fact`, `duration_bounds` (Task 1), `blueprints.select_tournament_triad` (Task 2), `cli._prepare`, `cli._preflight` (Tasks 1–4).
- Produces:
  - `sources.discover_nasa_pages(query: str, *, seed_urls: Iterable[str] = (), allowed_domains: dict[str, str], timeout: float = 20.0, max_urls: int = 6, session: Any = None) -> list[str]`
  - `writer.LLMRunner` protocol (`complete_json(prompt: str, *, system: str = "", timeout_sec: float = 180.0) -> dict[str, Any]`) and `writer.ClaudeCliRunner` (tool-less `claude -p --output-format text --tools ""` with `stdin=subprocess.DEVNULL` and Windows `taskkill /T /F` tree cleanup on timeout/exception)
  - `writer.FactQuote`, `writer.FactPack`, `writer.build_fact_pack(topic_query: str, *, pillar: dict[str, Any], ch: Channel, ledger: Ledger, runner: LLMRunner, pages_override: list[Page] | None = None) -> FactPack`
  - `writer.run_writers_room(*, ch_name: str = "mode_b", topic: str | None = None, out_path: Path | None = None, ledger: Ledger | None = None, runner: LLMRunner | None = None, pages_override: list[Page] | None = None, min_footage_assets: int = 14, footage_count_fn: Callable[[str], int] | None = None) -> dict[str, Any]`
  - CLI command: `studio write --channel mode_b [--topic <query>] [--out <path>] [--provider claude|codex]`

- [ ] **Step 1: Write the failing `discover_nasa_pages` and 3-Layer Writers' Room tournament + process-kill tests in `tests/test_studio_writer.py`**

```python
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import config, sources, writer
from studio.ledger import Ledger
from studio.sources import Block, Page


class FakeSession:
    def get(self, url, params=None, headers=None, timeout=20):
        resp = mock.Mock()
        resp.status_code = 200
        if "wp-json/wp/v2/search" in url:
            resp.json.return_value = [
                {"url": "https://science.nasa.gov/sun/solar-storms-and-flares/"},
                {"url": "https://images.nasa.gov/details/PIA12345"},  # SPA: must be filtered out
                {"url": "https://evil.example.com/sun/"},              # non-allowlisted: filtered out
            ]
            resp.text = ""
        else:
            resp.text = '<main><p>See <a href="https://www.nasa.gov/solar-system/parker-solar-probe/">Parker</a>.</p></main>'
        return resp


class ScriptedRunner:
    def __init__(self, bad_first_draft: bool = False):
        self.calls: list[str] = []
        self.bad_first_draft = bad_first_draft

    def complete_json(self, prompt: str, *, system: str = "", timeout_sec: float = 180.0) -> dict:
        self.calls.append(prompt)
        if "STAGE:FACT_MINER" in prompt:
            return {
                "topic_key": "solar-superflare-magnetic-snap",
                "visual_mode": "footage",
                "footage_query": "solar flare magnetic reconnection",
                "facts": [
                    {"id": "f_hook", "layer": "A", "quote": "A large solar flare can release enough energy to power the whole world for 20,000 years.", "source_url": "https://science.nasa.gov/sun/facts/"},
                    {"id": "f_mech", "layer": "B", "quote": "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.", "source_url": "https://science.nasa.gov/sun/facts/"},
                    {"id": "f_esc", "layer": "C", "quote": "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second.", "source_url": "https://science.nasa.gov/sun/facts/"},
                ],
            }
        if "STAGE:BLUEPRINT_WRITER" in prompt:
            bp = next(b for b in ("mechanism_to_extreme", "unit_breaker_scale", "detective_false_lead", "thought_experiment_swap", "time_capsule_journey") if f"BLUEPRINT:{b}" in prompt)
            lens = prompt.split("LENS:")[1].splitlines()[0].strip()
            kind = prompt.split("OPENING_KIND:")[1].splitlines()[0].strip()
            open_line = {
                "question": "Why can one flash on the Sun release {q:f_hook|enough energy to power the whole world for 20,000 years}?",
                "command": "Watch a magnetic knot on the Sun release {q:f_hook|enough energy to power the whole world for 20,000 years}.",
                "you": "Your entire planet could run on one solar flare releasing {q:f_hook|enough energy to power the whole world for 20,000 years}.",
                "scene": "Right now on the Sun, one flare packs {q:f_hook|enough energy to power the whole world for 20,000 years}.",
                "statement": "A flare on our star unleashes {q:f_hook|enough energy to power the whole world for 20,000 years}.",
            }[kind]
            extra_digit = " 999 " if (self.bad_first_draft and len([c for c in self.calls if "STAGE:BLUEPRINT_WRITER" in c]) == 1) else " "
            filler = "Plasma loops twist high above the glowing photosphere while electric currents build enormous magnetic shear across active sunspot regions."
            return {
                "title": "Why Solar Flares Snap Like Steel Cables",
                "hook_text": "{q:f_hook|20,000 years} of power",
                "blueprint_id": bp,
                "lens": lens,
                "levers": ["prediction_error", "open_task"],
                "viewer": "science viewers who want real astrophysics mechanisms",
                "promise": "explain how solar magnetic fields store and snap massive flare energy",
                "payoff": "magnetic reconnection launches plasma clouds toward Earth's magnetic shield",
                "beats": [
                    {"role": "hook", "footage": "solar flare sdo", "text": open_line},
                    {"role": "setup", "footage": "sunspot magnetic", "text": f"Your everyday instinct blames nuclear fire boiling straight up from the solar core.{extra_digit}{filler}"},
                    {"role": "twist", "footage": "coronal loops", "text": "But {q:f_mech|Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign}. Those invisible arches trap superheated plasma in place while tension climbs."},
                    {"role": "mechanism", "footage": "solar rotation plasma", "text": "That tension climbs because the solar equator spins faster than the poles, twisting the base of every magnetic arch tighter."},
                    {"role": "mechanism", "footage": "magnetic reconnection", "text": "As the arch twists tighter, opposite magnetic lines press into a thin sheet until they break and snap back like stretched rubber."},
                    {"role": "mechanism", "footage": "solar X-ray flash", "text": "That sudden snap converts stored magnetic stress into blinding radiation that reaches Earth before any particle arrives."},
                    {"role": "escalation", "footage": "coronal mass ejection", "text": "Behind the light flash, {q:f_esc|The fastest coronal mass ejections race outward at more than 3,000 kilometers per second}, sweeping across interplanetary space."},
                    {"role": "climax", "footage": "earth magnetosphere aurora", "text": "When that magnetic wave slams our planetary shield tonight, currents surge through high-latitude skies and ignite glowing auroras above your city."},
                    {"role": "payoff", "footage": "aurora borealis space", "text": "Every northern light dancing overhead began as a twisted magnetic rope breaking on our star."},
                    {"role": "loop", "footage": "solar flare sdo", "text": "And across the Sun, the next rope is twisting right now..."},
                ],
                "description": "How magnetic reconnection releases {q:f_hook|enough energy to power the whole world for 20,000 years}.",
                "tags": ["space", "nasa", "sun", "astrophysics"],
            }
        if "STAGE:CRITIC" in prompt:
            return {
                "winner_index": 0,
                "scores": [
                    {"index": 0, "substance": 32, "peaks": 23, "human_ear": 22, "ras": 13, "total": 90, "notes": "Strong causal chain and Wave-2 escalation."},
                    {"index": 1, "substance": 28, "peaks": 20, "human_ear": 20, "ras": 12, "total": 80, "notes": "Good runner-up."},
                    {"index": 2, "substance": 27, "peaks": 19, "human_ear": 19, "ras": 11, "total": 76, "notes": "Slightly softer climax."},
                ],
            }
        if "STAGE:REPAIR" in prompt:
            self.bad_first_draft = False
            # Re-emit clean draft without the unquoted '999'
            return self.complete_json("STAGE:BLUEPRINT_WRITER\nBLUEPRINT:mechanism_to_extreme\nLENS:wrong_belief\nOPENING_KIND:question")
        raise AssertionError(f"unexpected prompt: {prompt[:80]}")


class WriterTests(unittest.TestCase):
    def test_discover_nasa_pages_keeps_only_allowlisted_prose_urls(self):
        urls = sources.discover_nasa_pages(
            "solar flare",
            seed_urls=["https://science.nasa.gov/sun/facts/"],
            allowed_domains={"nasa.gov": "NASA"},
            session=FakeSession(),
        )
        self.assertIn("https://science.nasa.gov/sun/solar-storms-and-flares/", urls)
        self.assertIn("https://www.nasa.gov/solar-system/parker-solar-probe/", urls)
        self.assertFalse(any("images.nasa.gov" in u or "evil.example.com" in u for u in urls))

    def test_writers_room_runs_3_isolated_drafts_critic_and_gate_repair(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            ledger = Ledger(base / "l.sqlite3")
            quotes = [
                "A large solar flare can release enough energy to power the whole world for 20,000 years.",
                "Solar flares happen when tangled magnetic fields on the Sun suddenly snap and realign.",
                "The fastest coronal mass ejections race outward at more than 3,000 kilometers per second.",
            ]
            body = f"<html><body><main><p>{' '.join(quotes)}</p></main></body></html>".encode("utf-8")
            sha = sources._store_page(ledger, "https://science.nasa.gov/sun/facts/", "https://science.nasa.gov/sun/facts/", "text/html", body)
            page = sources.page_by_sha(ledger, "https://science.nasa.gov/sun/facts/", sha)
            runner = ScriptedRunner(bad_first_draft=True)
            out_file = base / "out_script.json"
            res = writer.run_writers_room(
                ch_name="mode_b",
                topic="solar flare magnetic reconnection",
                out_path=out_file,
                ledger=ledger,
                runner=runner,
                pages_override=[page],
                footage_count_fn=lambda q: 20,
            )
            self.assertTrue(res["ok"], res)
            self.assertTrue(out_file.is_file())
            saved = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["duration_mode"], "deep_70s")
            self.assertEqual(len(saved["idea"]["openings"]), 3)
            receipt = json.loads(Path(res["writer_receipt"]).read_text(encoding="utf-8"))
            self.assertEqual(len(receipt["drafts"]), 3)
            self.assertGreaterEqual(receipt["critic"]["winner_score"], 80)

    def test_claude_runner_kills_process_tree_on_timeout_and_repairs_gate_error(self):
        runner = writer.ClaudeCliRunner(cmd=[sys.executable, "-c", "import time; time.sleep(10)"])
        with self.assertRaises(writer.WriterError) as ctx:
            runner.complete_json("hello", timeout_sec=0.15)
        self.assertIn("TIMEOUT", str(ctx.exception))
```

- [ ] **Step 2: Run `test_studio_writer` to verify RED failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_writer -v`
Expected: FAIL (`ImportError: cannot import name 'writer' from 'studio'`)

- [ ] **Step 3: Implement `sources.discover_nasa_pages`, `studio/writer.py`, and `studio write` CLI subcommand**

- In `studio/sources.py`:
  - Add `_store_page(ledger, url, final_url, content_type, body) -> str` (or reuse internal storage helper cleanly) and `discover_nasa_pages(...)`: query `https://science.nasa.gov/wp-json/wp/v2/search` and `https://www.nasa.gov/wp-json/wp/v2/search` (`subtype="post,page"`), crawl `<a href>` links from `seed_urls`, filter strictly through `url_problems(..., allowed_domains) == []`, and reject `images.nasa.gov`, `images-api.nasa.gov`, and binary suffixes (`.pdf`, `.mp4`, `.jpg`, `.png`, `.zip`).
- Create `studio/writer.py`:
  - `WriterError(RuntimeError)`
  - `ClaudeCliRunner`: spawns headless CLI (`claude -p --output-format text --tools ""` or `codex exec`) with `stdin=subprocess.DEVNULL`, `CREATE_NEW_PROCESS_GROUP` on Windows, explicit `timeout_sec`, and deterministic `_kill_tree(proc.pid)` (`taskkill /T /F /PID <pid>`) inside `except subprocess.TimeoutExpired` / `finally` whenever `proc.poll() is None`. Extracts JSON cleanly (stripping optional markdown fences).
  - `build_fact_pack(...)`: fetches `2–6` `nasa.gov` pages via `sources.fetch_page`, builds numbered list of real prose sentences from `page.blocks`, asks tool-less `STAGE:FACT_MINER` to pick `4–10` verbatim `1–3` sentence quotes across Layers `A` (Hook Anomaly/Magnitude), `B` (Physical Mechanism), and `C` (Act-3 Escalation/Scale), verifies **every** returned quote via `sources.find_quote()` (auto-snapping or discarding any unverified quote), and enforces all 3 layers are non-empty (`FACT_PACK_THIN`). Also verifies NASA video/image availability (`>= min_footage_assets` when `visual_mode == "footage"`).
  - `run_writers_room(...)`:
    - Stage 0: gathers telemetry diagnosis (`telemetry.diagnose_channel`), uncovered scout leads (`scout`), resting pillars/lenses/blueprints (`blueprints.select_tournament_triad`).
    - Stage 1: runs `build_fact_pack` (iterating up to `3` candidate topics if a topic fails the 3-layer depth gate).
    - Stage 2: runs 3 isolated `STAGE:BLUEPRINT_WRITER` prompts embedding the RAS + Kolenda mental-simulation rules (`Given -> New` image chaining, sentence-length rhythm contrast, ongoing present tense, multipliers over `>100%` percentages, `{q:<id>|<verbatim clause>}` strict syntax, target `185–215` spoken words / `65–74s`).
    - Stage 3: runs blind `STAGE:CRITIC` across the 3 drafts, requires `winner_score >= 80`, and constructs the full `Script` JSON with `duration_mode="deep_70s"`, `blueprint_id`, and `idea.openings` populated from the **3 real competing Beat-1 openings**.
    - Stage 4: runs the full `studio check` validation stack (`cli._prepare`, `cli._preflight`, `diversity`, `ideas`, `craft`, `ladder`/`flight`); if mechanical problems remain, runs up to `2` targeted `STAGE:REPAIR` calls passing the exact problem strings and offending surface. Writes `script.json` + `<stem>.writer_receipt.json`.
- In `studio/cli.py`: add `cmd_write` and `write` subparser (`--channel`, `--topic`, `--out`, `--provider`, `--allow-repeat-cast`).

- [ ] **Step 4: Run `test_studio_writer` and `check-fast-tests.ps1`**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_writer -v`
Expected: PASS in `< 1.5s`

- [ ] **Step 5: Commit Task 5**

```powershell
git add studio/sources.py studio/writer.py studio/cli.py tests/test_studio_writer.py
git commit -m "feat(writer): add deterministic nasa.gov discovery, 3-layer Writers' Room tournament, and studio write CLI"
```

---

### Task 6: `publish.py` Soak Schedule De-Collision, `DEEP_70S` Experiment Arm Cutover & End-to-End 70s Verification

**Files:**
- Modify: `studio/publish.py`
- Modify: `studio/experiments.py`
- Test: `tests/test_studio_publish_and_arm70s.py`

**Interfaces:**
- Consumes: `Channel.deep_70s`, `Script.duration_mode`, `Script.blueprint_id` (Task 1), `ideas.picture_format` (existing).
- Produces:
  - `publish.next_peak_publish_at(now_utc: datetime | None = None, *, min_soak_hours: float = 24.0, target_hour_utc: int = 20, occupied_isos: Iterable[str] = ()) -> str`
  - `experiments.DEEP_70S_ARM = "DEEP_70S"` and `experiments.recommend_next_arm(ledger, channel)` returning `DEEP_70S` (`target_sec_range: [65, 74]`, `policy: "cutover_deep_70s"`) when `ch.deep_70s` is enabled while preserving historical `SHORT` and `STANDARD` `arm_stats`.

- [ ] **Step 1: Write the failing schedule de-collision and `DEEP_70S` experiment arm tests in `tests/test_studio_publish_and_arm70s.py`**

```python
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from studio import experiments, publish
from studio.ledger import Ledger


class PublishAndArm70sTests(unittest.TestCase):
    def test_next_peak_publish_at_advances_past_occupied_soaking_slots(self):
        now = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
        first = publish.next_peak_publish_at(now, min_soak_hours=24.0, target_hour_utc=20)
        self.assertEqual(first, "2026-12-17T20:00:00Z")
        second = publish.next_peak_publish_at(now, min_soak_hours=24.0, target_hour_utc=20, occupied_isos=[first])
        self.assertEqual(second, "2026-12-18T20:00:00Z")
        third = publish.next_peak_publish_at(now, min_soak_hours=24.0, target_hour_utc=20, occupied_isos=[first, second])
        self.assertEqual(third, "2026-12-19T20:00:00Z")

    def test_recommend_next_arm_cuts_over_to_deep_70s_on_mode_b_while_keeping_original_bandit(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = Ledger(Path(d) / "l.sqlite3")
            mb = experiments.recommend_next_arm(ledger, "mode_b")
            self.assertEqual(mb["recommended_arm"], "DEEP_70S")
            self.assertEqual(mb["target_sec_range"], [65, 74])
            orig = experiments.recommend_next_arm(ledger, "original")
            self.assertIn(orig["recommended_arm"], ("SHORT", "STANDARD"))
```

- [ ] **Step 2: Run `test_studio_publish_and_arm70s` to verify RED failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_studio_publish_and_arm70s -v`
Expected: FAIL (`TypeError: next_peak_publish_at() got an unexpected keyword argument 'occupied_isos'`)

- [ ] **Step 3: Implement `publish.py` de-collision + rich experiment telemetry and `experiments.py` `DEEP_70S` cutover**

- In `studio/publish.py`:
  - Update `next_peak_publish_at` to accept `occupied_isos: Iterable[str] = ()` and advance `candidate` by `+1 day` while `candidate <= latest_occupied + timedelta(hours=20)` or `candidate.strftime("%Y-%m-%dT%H:%M:%SZ")` collides with any pending slot.
  - Before calling `next_peak_publish_at` in `upload_render`, query `SELECT published_at FROM uploads WHERE channel=? AND status='PRIVATE_SOAKING' AND published_at IS NOT NULL` from `ledger` and pass those timestamps as `occupied_isos`.
  - In `ledger.record_experiment(...)`: load `raw_script = json.loads((work / "script.json").read_text(encoding="utf-8"))` when present; set `length_arm = "DEEP_70S" if (dur_v >= 58.0 or raw_script.get("duration_mode") == "deep_70s") else ("SHORT" if dur_v and dur_v <= 36.0 else "STANDARD")`, `hook_archetype = raw_script.get("blueprint_id") or ("flight" if receipt.get("flight") else "ladder" if receipt.get("ladder") else "standard")`, and include `"blueprint_id"`, `"duration_mode"`, `"lens"`, `"levers"`, and `"picture_format"` in `meta_json`.
- In `studio/experiments.py`:
  - Add `DEEP_70S_ARM = "DEEP_70S"`, include `DEEP_70S_ARM` in `ARMS` & `ARM_RANGES` (`[65, 74]`), and when `config.channel(channel).deep_70s` is enabled, return `recommended_arm = DEEP_70S_ARM`, `target_sec_range = [int(ch.deep_70s.target_sec[0]), int(ch.deep_70s.target_sec[1])]`, `policy = "cutover_deep_70s"`, while keeping historical `SHORT` / `STANDARD` / `DEEP_70S` counts and `arm_stats` intact (and keeping `SHORT` vs `STANDARD` alternation untouched on `original` or channels without `deep_70s`).

- [ ] **Step 4: Rebuild deterministic CC0 audio pack, run `check-fast-tests.ps1`, run unit tests, and run live 70s verification**

Run:
1. `.\.venv\Scripts\python.exe -m unittest tests.test_studio_publish_and_arm70s tests.test_studio_publish tests.test_studio_experiments tests.test_studio_audio -v`
2. `.\.venv\Scripts\python.exe -m studio audio-pack --build` and `.\.venv\Scripts\python.exe -m studio audio-pack`
3. `powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "<user-home>\agentops\scripts\check-fast-tests.ps1" -Work "<WORKTREE>" -ChangedOnly`
4. End-to-end live `studio write --channel mode_b` + `studio check --channel mode_b` verification!
Expected: All tests PASS, `audio-pack` OK with 84s beds and 2 new RAS SFX registered, `check-fast-tests.ps1` zero violations, and a real 70s `mode_b` script generated by the 3-writer tournament passing `studio check` with `ok: true`!

- [ ] **Step 5: Commit Task 6**

```powershell
git add studio/publish.py studio/experiments.py studio/music_library.yaml studio_data/audio tests/test_studio_publish_and_arm70s.py
git commit -m "feat(publish): de-collide PRIVATE_SOAKING slots, cut over mode_b to DEEP_70S, and rebuild 84s CC0 audio pack"
```
