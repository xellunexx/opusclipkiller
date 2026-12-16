# 70-Second RAS Story Engine & Automated Writers' Room (`mode_b`) — Design Specification

**Date:** 2026-12-16  
**Repo:** `<user-home>\creator-tools`  
**Phase Plan:** Phase 1 implements **Approach 2** (70s 3-Act RAS Story Engine + Automated Writers' Room + Two-Wave Audio/Visual Choreography) with a clean segment-renderer seam prepared for **Phase 2 / Approach 3** (Hybrid Real NASA Footage + Procedural HyperFrames WebGL Inserts inside a single Short).

---

## 1. Intent and the Why

`creator-tools` already solves factual provenance (`evidence.py`), channel safety (`publish.py`), forced caption alignment (`assemble.py`), and retention-to-word telemetry (`telemetry.py`). Yet in a **100% hands-off automated pipeline** (zero human scriptwriting), generated `mode_b` Shorts currently fail a demanding science viewer in two ways:

1. **They end before delivering real substance (`36–44s` truncation):** Most generated scripts unpack one surface Wikipedia-level fact and stop right where a curious adult asks *"Wait — how big does that get, or what does it actually do to Earth / us?"* Even the channel's retention champion (`l8LWu_8ww0w`, *Solar Flares Hide a Giant Snap*, `99.25%` APV) stops at 42s right after defining magnetic reconnection, before any cosmic or planetary escalation.
2. **Structural and linguistic monotony:** A single scheduled LLM pass picks one NASA page, fakes 4 throwaway opening lines around the 1 script it already intends to write, and spends its token budget dodging 40 closed-list regex rules (`evidence.py` banning ordinary words like `now`, `before`, `first`, `day`; `script.py` banning `>14`-word Beat 1 openings—which today would even reject `l8LWu_8ww0w`!). Every Short ends up sounding like the same stiff 6-beat encyclopedia template.

**The Experiment:** Push `mode_b` Shorts into the **`65–75s` (~70s target) window** (fully valid under YouTube's 3-minute Shorts ceiling, and 100% immune to YouTube's `>60s` music-claim worldwide block because `studio` synthesizes its own CC0 audio pack), and prove whether a **fully automated multi-agent Writers' Room + Reticular Activating System (RAS) cross-modal sequence** can consistently generate diverse, deeply informative mini-documentaries that hold, teach, and convert a skeptical adult viewer—without human editing.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals (Phase 1 — Approach 2, Architected for Approach 3)
1. **70-Second Runtime Band (`62–78s` allowed, `66–74s` target, ~`180–215` spoken words):** Unlock `62–78s` across `script.py`, `craft.py`, `qc.py`, `mixer.py`, and `sfxsynth.py` (extending synthesized CC0 music beds past `84s` so no bed hits a `64s` fade/loop seam).
2. **Mandatory 3-Layer Depth ("Real Useful Information + Magnitude"):** Every automated topic must assemble verified `nasa.gov` quotes across three distinct layers before drafting starts:
   - **Layer A — Hook Anomaly / Magnitude Shock:** An immediate, concrete stake or physical paradox.
   - **Layer B — Internal Physical Mechanism:** How and why the phenomenon actually works (cause-and-effect dominoes, never a flat list of diameters).
   - **Layer C — Act-3 Escalation / Consequence:** What happens when pushed to its cosmic extreme, compared across orders of magnitude, or aimed at Earth / human scale.
3. **True Structural Diversity via 5 Distinct 70s Story Blueprints + Automated Writers' Room (`studio write --channel mode_b`):** Replace single-pass script drafting with a headless Python-orchestrated tournament (`Fact Miner` → `3 Isolated Blueprint Writers` → `Demanding-Viewer Critic` → `Gate Verifier`), rotating across 5 distinct multi-act narrative architectures (not just varying sentence 1).
4. **Sequential RAS (Reticular Activating System) Cross-Modal Choreography:** Coordinate **Words** (personal relevance, urgency, bounded curiosity, physical threat/stakes, kinetic power verbs), **Sounds** (two-wave abrupt silence blackouts, `2–5 kHz` sharp transients, unresolved dissonant pre-climax harmonic tension, per-role vocal inflection shifts), and **Visuals** (warm high-contrast focal accents, dorsal-stream looming acceleration, directional HUD callouts, visual-rhythm pattern interrupts) in strict psychological order so contrast never habituates.
5. **Zero-Throwaway Seam for Phase 2 (Approach 3 Hybrid Visuals):** Refactor `assemble.py` beat rendering behind a per-segment visual dispatcher (`SegmentSpec`) so Phase 2 can mix real NASA telescope footage (`Act 1–2`) with procedural `HyperFrames` WebGL scale/mechanism scenes (`Act 3`) inside a single 70s MP4 without changing `writer.py`, `script.py` roles, or `mixer.py`.

### Non-Goals (Deferred to Phase 2 / Out of Scope)
- **Phase 2 (Approach 3) Mixed-Renderer Implementation:** Actually stitching cut NASA footage beats and `HyperFrames` WebGL beats inside the *same* MP4 is deferred to Phase 2; Phase 1 builds the `SegmentSpec` seam and runs full 70s renders in each existing picture mode (`footage`, `hyperframes` ladder, `flight`).
- **`original` (Economics/BLS) Channel Overhaul:** `original` keeps its existing `25–62s` caps and strict BLS date/time lexical rules untouched.
- **Paid Python LLM SDK Dependencies:** No new paid API keys are required in `.env`; `studio write` drives the already-installed local headless agent CLI (`claude -p`, with pluggable provider interface and strict subprocess tree cleanup).

### Anti-Goals (Failure Even If Tests Pass)
- **"Linter-ese" Robotic Prose:** Sentences like *"reaching your planet"* or *"Lunar Sphere"* written solely to appease closed word lists.
- **70 Seconds of Padded Fact Soup:** Stretching 1 thin fact to 70s with filler transitions, or listing 8 planet diameters without a causal turn or unit-breaking insight.
- **Sensory Habituation ("Everything Loud = Nothing Loud"):** Firing flashes, red text, sirens, and sub-drops on every beat destroys Von Restorff isolation (`P300`) and triggers viewer fatigue. High-intensity RAS interrupts are rationed to exact structural pivot points.
- **Breaking Factual or Rights Guarantees:** Weakening `{q:...}` numeric provenance, tripping NASA endorsement rules, or violating real-person face restrictions in `vision.py`.

---

## 3. Constraints & Reconciled Project Rules

1. **Evidence Gate v3 Numeric Integrity Preserved (`evidence.py`):**
   - Every factual number, measurement, calendar date, and quantitative ratio MUST still enter narration exclusively via `{q:<fact_id>|<clause>}` (or `{d:...}` on `original`).
   - **Targeted `mode_b` Prose Unchoking:** Today `evidence.py` blocks rhetorical urgency and discourse sequence words (`now`, `right now`, `today`, `tonight`, `before`, `soon`, `first`) globally because on `original` `"today eggs cost {d:...}"` misdates a 2024 BLS datapoint. On `mode_b` (which uses no BLS `series`), rhetorical immediacy and sequence words (`now`, `tonight`, `before`, `soon`, `first`, `next`, `instant`) are permitted in free prose **provided** they are not modifying a dated `{q:...}` event year/date inappropriately (numbers, digits, units, and calendar months remain 100% locked inside `{q:...}`).
2. **Re-Legalizing High-Magnitude Openings (`script.py`, `craft.py`):**
   - `l8LWu_8ww0w` (*"In just minutes, a flare on the Sun can release enough energy to power the whole world for 20,000 years. Why does it snap?"* — 24 words, `99.25%` APV) is currently rejected by `BEAT1_MAX_WORDS = 14` and `FIRST_SENTENCE_MAX_WORDS = 9`.
   - New rule: Beat 1 (`hook`) allows up to **`16` words** for pure free-prose hooks (`<= 10` words sentence 1), OR up to **`26` expanded words (`<= 5.2s`)** when Beat 1 embeds a front-loaded `{q:...}` magnitude shock followed by a sharp `<= 6`-word trigger question/turn.
3. **Reconciling RAS "Faces & Eye Gaze" with `mode_b` Rights/Privacy (`vision.py`, `mode_b.md`):**
   - `mode_b` strictly forbids *filmed or photographed real human faces* (protecting against NASA astronaut likeness/endorsement/privacy flags).
   - To harness biological-agent optic capture safely (*Aronoff 2006; Peelen & Downing 2007; Ariga & Watanabe 2009* — `EBA/pSTS` respond strongly to schematic geometric bodies, first-person hands/pointing, and directional gaze cues without photographic faces): scripts and visuals use **viewer POV framing, schematic geometric human/hand scale silhouettes, and directional HUD reticles/arrows**, reserving procedural stylized observer silhouettes and Ebbinghaus size-contrast swarms for `HyperFrames` scenes in Phase 2.
4. **Broadcast, Mobile UI & Photosensitivity Limits (`qc.py`, `assemble.py`, `look.py`):**
   - `1080×1920 @ 30fps`, Rec.709 `tv` range (`#121212+` OLED black floor), `-14.0 to -15.0 LUFS`, `<= -1.5 dBTP` True Peak, WCAG `<= 3 Hz` flash ceiling, and strict right-rail safe zone (`X: 48–888 px`, `MarginR = 192`).
5. **Process Hygiene (Rule K):**
   - Every headless CLI worker (`claude`, `ffmpeg`, `node`/HyperFrames, `tts.py`) spawned by `studio write` or `studio render` runs with `stdin=subprocess.DEVNULL`, explicit timeouts, and deterministic process-tree termination on completion or exception (`taskkill /T /F` on Windows timeout/abort) so zero orphan processes ever survive.

---

## 4. Approaches Considered

| Approach | Summary | Trade-offs | Decision |
|---|---|---|---|
| **1. Single-Agent 70s + Blueprints** | Bump length caps to 78s, add 5 story templates to `ideas.yaml`, let one LLM pass draft the script. | Cheapest runtime, **but** one LLM context still grabs 1 shallow NASA page, simulates fake competition, and pads 70s with water. | **Rejected** — fails the "demanding viewer" substance bar. |
| **2. Automated 3-Layer Writers' Room + Two-Wave 70s RAS Engine** *(with Phase-2 Hybrid Seam)* | Automated `Fact Miner` (3 mandatory depth layers) → `3 Isolated Blueprint Writers` → `Demanding-Viewer Critic` + Two-Wave 70s RAS audio/voice/visual choreography + `SegmentSpec` seam in `assemble.py`. | +2–4 min LLM time per daily automated run; solves both 70s scientific depth and genuine narrative diversity immediately while preparing Hybrid visuals cleanly. | **Selected for Phase 1** (operator order: *"направи 2 първо ... и адаптирай перфектното 3"*). |
| **3. Approach 2 + Hybrid NASA Footage & HyperFrames WebGL Inserts** | Same Writers' Room & 70s RAS Engine, plus per-beat mixing of real NASA telescope clips (`Act 1–2`) and procedural `HyperFrames` scale/diagram scenes (`Act 3`) in one MP4. | Combines the visceral truth of `l8LWu_8ww0w` with the scale awe of `RN2aEosdimg` and eliminates 70s NASA clip exhaustion; adds multi-renderer segment stitching complexity. | **Selected as Phase 2** — Phase 1 builds its exact `SegmentSpec` & `Beat.insert` contract now so nothing is refactored twice. |

---

## 5. Detailed Design (Phase 1 + Phase 2 Seam)

### 5.1 The 70-Second Two-Wave Arc & Extended Beat Roles (`script.py`, `craft.py`)

A 35s Short needs one turn. A **70s Short (`8–11` beats, `66–74s` target)** requires **two distinct pattern-breaking waves** so attention never flatlines between second 20 and second 60:

```
0.0s       4.5s         18–26s (WAVE 1)            45–56s (WAVE 2)           68–72s
|-- HOOK --|-- ORIENT --|-- TURN 1 + MECHANISM ----|-- ESCALATION + CLIMAX --|-- PAYOFF + LOOP -> 0.0s
  RAS Stop   2nd-Decis.   240ms gap + Breathing      Rising dissonance ->      Peak-End awe +
  + Stake    Escalation   Score (bed muted for       280ms total silence ->    open syntax into
                          effortless comprehension)  2-4kHz snap + Max Scale   Frame 0
```

- **Extended `Beat.role` enum & `Script` Mode Fields (`studio/script.py`):**
  - `Beat.role`: `Literal["hook", "setup", "twist", "mechanism", "escalation", "climax", "payoff", "loop"] | None = None`
  - `Script.duration_mode`: `Literal["standard", "deep_70s"] = "standard"`
  - `Script.blueprint_id`: `Literal["mechanism_to_extreme", "unit_breaker_scale", "detective_false_lead", "thought_experiment_swap", "time_capsule_journey"] | None = None`
  - **100% Cutover for New Automated `mode_b` Runs + Zero-Break Legacy Compatibility *(Builder Call)*:**
    - New automated `mode_b` runs (`studio write --channel mode_b` and `experiments.recommend_next_arm` for `mode_b`) cut over **100% to `DEEP_70S`** (`duration_mode="deep_70s"`), using historical `STANDARD` (`28–46s`) uploads in `ledger.sqlite3` as the before/after comparison baseline in `studio report` / `studio diagnose` (never burning 30% of new uploads on truncated 38s control Shorts).
    - When `duration_mode == "standard"` (the default when omitted in existing `script.json` files), `script.validate()`, `craft.check()`, `ideas.problems()`, and `qc.check()` apply the legacy `25.0–62.0s` (`OK_SEC=(25,63)`) and 6-beat rules unchanged—preserving SHA-256 proofs on historical renders during `studio recheck` and keeping all existing unit tests green.
    - When `duration_mode == "deep_70s"`, scripts require **`8–11` beats**, containing **both** a Wave-1 turn (`twist`) in the `18%–38%` runtime window **and** a Wave-2 peak (`climax`, preceded by `escalation` or `mechanism`) in the `58%–82%` runtime window.
- **Schema & Length Limits (`script.py`, `craft.py`, `qc.py`):**
  - `Script.beats`: `min_length=4, max_length=14` (was `12`).
  - `Script.facts`: `max_length=16` (was `12`).
  - Channel-configurable `deep_70s` duration band in `channels.yaml`:
    - `original`: keeps `min_sec: 25.0, max_sec: 62.0` (`duration_mode="standard"` only).
    - `mode_b`: keeps `standard` fallback `25.0–62.0s` for `recheck`, and defines `deep_70s: {min_sec: 58.0, max_sec: 78.0, target_sec: [65.0, 74.0]}` (with `qc.check` accepting up to `max_sec + 2.0 = 80.0s`, well inside YouTube's `180s` Shorts limit).
  - Phoneme duration calibration (`script.py`): calibrate `SEC_PER_PHONEME` / channel-aware `pace()` for ElevenLabs `Brian @ 1.05` (`~169 WPM`, already measured in `channels.yaml`) when `channel == "mode_b"` so `studio check` estimates 70s speech within `±6%` without altering `original`'s Kokoro `am_michael` estimate.

### 5.2 Five Distinct 70-Second Story Blueprints & `ideas.yaml` Lens Mapping (`studio/blueprints.yaml`, `studio/ideas.py`)

Instead of diversifying only the opening sentence (`ideas.py`), every automated run rotates across **5 full-story blueprints**. A blueprint used in the last `2` uploads rests automatically (`blueprint_window: 2`), and each blueprint maps explicitly onto compatible `ideas.yaml` lenses so `studio ideas` telemetry and lens-cooldown rules remain unified *(Builder Call)*:

1. **`mechanism_to_extreme` (*The Solar-Flare Upgrade*)** — *Allowed `ideas.yaml` lenses:* `wrong_belief`, `hidden_motion`, `other_sense`, `your_body`
   - *Shape:* Massive concrete energy/force shock (`0–5s`) → Break everyday Earth guess (`5–14s`) → Wave 1 (`twist` + `mechanism`, `15–40s`: physical tension/machinery inside) → Wave 2 (`escalation` + `climax`, `40–62s`: what happens when this hits Earth's shield or scales up to a magnetar/red-dwarf superflare) → Human perspective payoff + seamless loop (`62–70s`).
   - *Primary RAS Triggers:* Threat/Force + Kinetic Verbs + Sudden Silence into Mechanism + Climax Magnitude Spike.
2. **`unit_breaker_scale` (*The Zoom-Out Upgrade*)** — *Allowed `ideas.yaml` lenses:* `zoom_out`, `your_body`, `ranking`
   - *Shape:* Human body/room touchstone (`0–5s`) → Fast tangible rungs (`5–22s`) → Wave 1 (`twist`, `22–35s`: familiar planetary scale collapses) → Build across vast space (`35–48s`) → Wave 2 (`climax`, `48–62s`: **the unit of measurement itself fails**—kilometers/days break, forcing light-years/centuries) → Existential return to the single dot you stand on (`62–70s`).
   - *Primary RAS Triggers:* Personal Identifier (`you/your`) + Looming/Zoom Optical Flow + Rising Pitch Ladder + Awe.
3. **`detective_false_lead` (*Cosmic Cold Case*)** — *Allowed `ideas.yaml` lenses:* `detective`, `wrong_belief`, `other_sense`
   - *Shape:* Baffling real NASA anomaly/trace (`0–6s`) → Suspect #1: the obvious explanation any smart person would bet on (`6–20s`) → Wave 1 (`twist`, `20–28s`: hard NASA measurement proves Suspect #1 impossible) → Follow the hidden physical clue (`28–48s`) → Wave 2 (`climax`, `48–63s`: the real culprit revealed with its full cosmic magnitude) → Open frontier / why it still matters tonight (`63–70s`).
   - *Primary RAS Triggers:* Bounded Knowledge Gap + Prediction Error (double reversal) + Sharp `2–4 kHz` Clue Transient.
4. **`thought_experiment_swap` (*What-If Consequence Chain*)** — *Allowed `ideas.yaml` lenses:* `swap`, `forecast`, `clock`
   - *Shape:* Urgent direct command placing a real cosmic object at a familiar distance (`0–5s`, e.g. *"Replace the Moon tonight with..."*) → First instant sensory change in the sky (`5–18s`) → Wave 1 (`twist` + `mechanism`, `18–42s`: the hidden gravitational/radiation physics that kicks in next) → Wave 2 (`climax`, `42–62s`: the extreme planetary threshold / point of no return) → Relief snap back to why our real sky is safe (`62–70s`).
   - *Primary RAS Triggers:* Urgency/Immediacy (`tonight`, `right now`) + Loss Aversion / Physical Peril + High-Contrast Red/Coral Climax Accent.
5. **`time_capsule_journey` (*Follow One Carrier*)** — *Allowed `ideas.yaml` lenses:* `object_diary`, `message`, `clock`
   - *Shape:* Lock onto one concrete traveler leaving right now or long ago (`0–6s`: one photon in the Sun's core, one Voyager radio wave, one shockwave) → Stage 1 obstacle/trap (`6–22s`) → Wave 1 (`twist`, `22–38s`: counter-intuitive time/speed trap—e.g. trapped 100,000 years inside before escaping) → Stage 2 sprint across open space (`38–50s`) → Wave 2 (`climax`, `50–63s`: staggering distance/age when it finally hits your eye or dish today) → Next traveler leaving right now (`63–70s`).
   - *Primary RAS Triggers:* Open Task (Ovsiankina completion drive) + Urgency/Time Contrast + Intimate-to-Vast Vocal Shift.

**Tournament Contract in `ideas.problems()` (`studio/ideas.py`) *(Builder Call)*:**
- Both blueprint cooldown (`2` uploads) and `ideas.yaml` lens cooldown (`4` / `8` uploads via `resting_lenses()`) apply independently during Stage-2 blueprint+lens assignment.
- When `script.blueprint_id is not None` (a real 3-Writer Tournament output), `script.idea.openings` stores the **3 genuine competing Beat-1 openings from the 3 isolated tournament drafts** (never synthetic throwaway hooks), validated by `ideas.problems()` for `>= 3` openings across `>= 3` distinct non-resting lenses and `>= 3` distinct `opening_kind`s (`question`, `command`, `you`, `scene`, `statement`).
- When `script.blueprint_id is None` (legacy scripts and `tests/test_studio_ideas.py`), `ideas.problems()` keeps the existing `min_openings=5, min_lenses=4, min_opening_kinds=3` check unchanged.

### 5.3 Automated Writers' Room Pipeline (`studio/writer.py`, `studio write --channel mode_b`)

`studio write --channel mode_b [--topic <optional>] [--out <script.json>]` automates the entire pre-render creative loop with zero human touch:

1. **Stage 0 — Telemetry & Anti-Sameness Context (0 API quota):**
   - Reads `studio diagnose` (recent `Stayed to watch`, `10–20%` drop words, `50–80%` drop words) + `studio ideas` / resting blueprints + `studio scout --offline` (falling back to live `scout` or pillar seeds if cache is empty/exhausted).
2. **Stage 1 — Deterministic Python `nasa.gov` Discovery & 3-Layer `FactPack` Builder (`sources.py`, `writer.py`) *(Builder Call)*:**
   - **100% Python-owned HTTP discovery; zero-tool `claude -p` sandboxing:** All `claude -p` subprocess calls across every stage run strictly tool-less (`--tools ""` / pure prompt-to-JSON completion, `stdin=subprocess.DEVNULL`) so workers never hang on web permissions, never touch non-allowlisted domains, and mock deterministically in unit tests.
   - Python discovers `2–6` allowlisted `*.nasa.gov` prose article URLs for the chosen topic via a deterministic `sources.discover_nasa_pages(query, pillar)` chain: (a) public WordPress REST search endpoints on `science.nasa.gov/wp-json/wp/v2/search` & `www.nasa.gov/wp-json/wp/v2/search`, (b) `svs.gsfc.nasa.gov` HTML visualization pages, and (c) in-domain `*.nasa.gov` prose `<a href>` link crawling from `diversity.PILLARS` seed pages (explicitly skipping `images-api.nasa.gov` JSON records and client-rendered `images.nasa.gov` SPA URLs).
   - Python fetches every page via `sources.fetch_page(ledger, url, allowlist)`, extracts whole-sentence prose blocks (`1–3` sentences), and pre-verifies every candidate quote via `sources.find_quote()` **before** passing the verified quote bank to the tool-less Stage-1 `FactMiner` classifier.
   - **Hard Depth Gate:** `FactMiner` tags verified quotes across 3 mandatory layers (`Layer A: Hook Anomaly/Magnitude`, `Layer B: Physical Mechanism`, `Layer C: Act-3 Escalation/Scale`). If a topic lacks verified quotes for all 3 layers (or lacks `>= 14` distinct NASA footage assets when `format == "footage"`), Stage 1 discards it and advances to the next uncovered topic candidate automatically.
3. **Stage 2 — Parallel/Sequential 3-Blueprint Drafting (Isolated Tool-Less Contexts):**
   - Picks **3 non-resting Blueprints** from `blueprints.yaml`, pairs each with a distinct **non-resting `ideas.yaml` lens** and a distinct required **`opening_kind`** (`question`, `command`, `you`, `scene`, `statement`), and chooses the best-fitting visual mode (`hyperframes` ladder when `FactPack` has `>= 5` ordered spatial/distance figures, `flight` when spacecraft trajectory data exists, else `footage` with `>= 14` verified NASA clips).
   - Spawns **3 completely separate tool-less `claude -p` worker calls** (each sees *only* the verified `FactPack`, its *one* assigned Blueprint + Lens + Opening Kind, and the RAS/Kolenda narrative craft brief—never the other two drafts).
4. **Stage 3 — "Demanding Viewer" Critic & Selection:**
   - A separate headless Critic call scores all 3 drafts blind against 4 concrete criteria calibrated on `l8LWu_8ww0w` and `RN2aEosdimg`:
     1. **Substance & Causal Depth (35 pts):** Does the viewer learn *how* a real mechanism works AND a second escalating truth, or is it padded water?
     2. **0–5s & 45–55s Magnitude Peaks (25 pts):** Does Beat 1 drop an undeniable stake/paradox immediately, and does Wave 2 (`climax`) genuinely top Wave 1?
     3. **Human Ear & Zero Linter-ese (25 pts):** Read aloud, does every sentence sound like a sharp human storyteller (Sagan/Veritasium/Astrum clarity) with zero robotic filler?
     4. **RAS Trigger Sequencing (15 pts):** Are contrast, urgency, personal anchor, and silence-to-impact pivots placed cleanly without constant shouting?
   - Selects the winning draft (and applies surgical line edits if one sentence drags).
5. **Stage 4 — Deterministic Gate & Bounded Self-Repair (`<= 2` passes):**
   - Runs `studio check` (`evidence.py`, `craft.py`, `ideas.py`, `diversity.py`, `ladder.py`/`flight.py`).
   - If `studio check` returns specific mechanical errors (e.g. a quote boundary off by one punctuation mark or estimated duration `79.5s > 78.0s`), runs at most **2 targeted repair passes** instructed strictly to fix only the flagged span without flattening the story. Writes the verified `script.json` + `writer_receipt.json` (storing all 3 competing drafts and the critic's verdict for auditability).

### 5.4 Cross-Modal RAS Choreography Engine (Words + Sound + Picture)

#### A. Linguistic RAS & Mental-Simulation Continuity (`craft.py`, `writer.py`)
- Keep hard bans on measured retention-killing AI clichés (`"the easy guess is"`, `"enduring myth"`, `"let's dive in"`, `"wait until the end"`).
- Replace rigid "must hit word from 29-word list in Beat 1–2 AND Beat 5" failure traps with **RAS Dimension Checks** (`craft.py`) paired with **Mental-Simulation Narrative Rules** (`writer.py` Writer + Critic prompts):
  1. **Personal / Human-Scale Anchor:** Viewer-direct address (`you/your/our`) OR concrete everyday scale object (`breath`, `heartbeat`, `phone`, `room`, `city`, `ocean`, `hand`, `fingernail`, `lifetime`, etc. — expanded vocabulary) in Act 1 (`0–15s`) and Act 3 (`48–70s`).
  2. **Urgency, Ongoing Present Tense & Moving-Time Framing (*Matlock 2011; Fang & Maglio 2024; Xu 2023*):** Favor active present/imperfective simulation (*"is twisting right now"*) and approaching duration framing (*"in 8 minutes"*, *"for 20,000 years"*) over static completed-past phrasing; prefer **concrete multipliers (`11 times`) and exact Pique numbers (*Santos 1994*) over `>100%` percentages** (*Off-by-100% Bias, Fisher & Mormann 2022*), always rendered as **digits** on screen (*Romero et al. 2024*).
  3. **Given-New Mental Image Chaining & End-Weight (*Ehrlich & Johnson-Laird 1982*):** Writer and Critic prompts enforce `A -> B. B -> C.` continuity across mechanism beats (opening sentence $N+1$ from the concrete physical object that closed sentence $N$, and landing sentence endings on concrete nouns/verbs rather than prepositions or qualifiers) with **domain-coherent sensory verb clusters** (*Spreading Activation, Collins & Loftus 1975*, e.g. `stretched -> twisted -> snaps`).
  4. **Causal Domino Spine (`But / Therefore / So / Because`):** At least 2 causal mechanism connectors across Act 2 (`15–45s`) and zero `"and then / also / furthermore"` list joints.
  5. **Sentence-Length Rhythm Contrast vs. Sensory-Specific Satiety (*Rolls 1981; Yao & Scheepers 2015*):** Instead of chopping every sentence into monotonous 6-word staccato fragments, `craft.py` allows flowing `13–18` word causal sentences punctuated by crisp `3–6` word impact punches at `hook`, `twist`, and `climax` (applying punctuation breath-chunk checks only to free prose and exempting verbatim `{q:...}` NASA clauses).

#### B. Auditory RAS — Two-Wave Sound & Dynamic Vocal Inflection (`sfxsynth.py`, `mixer.py`, `voice.py`)
1. **84-Second Synthesized CC0 Beds + New RAS Stems (`sfxsynth.py`):**
   - Extend synthesized music bed duration (`BED_SEC = 84.0`) and add `cosmic_dissonant_horizon` (subtle unresolved fifth/minor-second tension drift) so 70s Shorts never cross a bed fade seam.
   - Add two new deterministic arithmetic CC0 SFX tracks registered via `studio audio-pack --build`:
     - `sfx_ras_transient`: crisp `2.4–3.8 kHz` ear-canal-resonant telemetry/crystal snap (`40 ms` attack/decay, `Shaw 1974` pinna band) for instant involuntary orienting (`N100/P3a`).
     - `sfx_riser_dissonant`: `2.2s` upward harmonic looming swell (`Neuhoff 1998`) with slight microtonal beating that cuts off abruptly into the Wave-2 silence blackout.
2. **Two-Wave Silence & Cue Sheet (`mixer.py`):**
   - **Frame `0.00s`:** `sfx_sub_drop` (`150–300 Hz` harmonics) + speech onset `<= 20 ms`.
   - **Wave 1 (`twist`, `~18–26s`):** `1.8s` tension riser → **`240 ms` vocal gap + `220 ms` smooth-ramped bed mute** → `sfx_glitch_snap` (`0 to +30 ms` ITU-R sync) → transitions into **Mayer Coherence Breathing Window** (music bed ducked extra `-8 dB` / muted cleanly across dense `mechanism` math beats so complex physics lands in working memory with zero background interference).
   - **Wave 2 (`climax`, `~46–56s`):** Heartbeat build under `escalation` → `2.2s` `sfx_riser_dissonant` → **`280 ms` total silence blackout** (`TWIST2_GAP_SEC = 0.28`, `TWIST2_DROPOUT_PRE_SEC = 0.27`) → `sfx_sub_drop` (+1 dB stronger than Wave 1) + `sfx_ras_transient` (`2–4 kHz` snap) on the peak magnitude figure.
   - **Number Pops (`MAX_POPS = 10`):** Subtle ticks on `{q:...}` stat badges, suppressed within `0.35s` of Wave 1 / Wave 2 impacts to avoid clutter.
3. **Anti-Habituation Vocal Prosody (`voice.py`):**
   - Instead of flat `stability=0.40` across all 10 beats, `make_voice_beats` applies role-aware prosody offsets around the channel baseline:
     - `hook`: `speed * 1.03`, `stability - 0.06` (urgent, expressive pitch excursion)
     - `setup` / `mechanism`: `speed * 0.99`, `stability + 0.08` (calm, crystal-clear master-teacher authority)
     - `twist` / `climax`: `speed * 0.95`, `stability - 0.08` (high-contrast vocal gravitas after the silence blackout, followed by `340 ms` `POST_ANCHOR_GAP_SEC` consolidation pause)
     - `escalation` / `loop`: `speed * 1.02`, `stability - 0.04` (forward momentum, unresolved `L-H%` tail trimmed tight for seamless `0.00s` re-entry).

#### C. Optic RAS — Motion-Onset Looming, Saturation=Size Ramp, Goal-Gradient HUD & Footage Anti-Repeat (`look.py`, `assemble.py`, `footage.py`)
1. **Motion-Onset Contrast & Dorsal-Stream Looming (`look.py`, *Abrams & Christ 2003; Franconeri & Simons 2005*):**
   - Constant uniform camera drift habituates quickly. Standard beats alternate gentle motion (`1.00 <-> 1.07`), whereas `twist` and `climax` shots execute a **`0.35s` near-stillness hold followed by sudden quadratic looming acceleration (`1.00 -> 1.18` toward viewer)** paired with a 4-frame Rec.709-safe flash *only* on `0.00s`, `twist`, and `climax` (3 flashes total across 70s, well below WCAG `3 Hz` limit, preserving Von Restorff isolation).
2. **Saturation = Physical Size & Immediacy + Opponent-Color Directional HUD (`look.py`, `assemble.py`, *Hagtvedt & Brasel 2017; Stillman 2020 fMRI; Kivetz 2006*):**
   - High color saturation makes objects register in visual cortex as **physically larger, closer, and happening NOW**, while dark backgrounds convey physical density/weight and extend viewing duration. Act-2 `mechanism` shots run slightly cooler/calmer (`saturation=1.02`), ramping up on Wave-2 `escalation`/`climax` (`saturation=1.18`, Rec.709-clamped) so the climax image physically pops forward.
   - Standard captions remain 1-line centered (`76 px`, `#FFFFFF` base + `#FFD700` Gold active word, `X: 48–888`).
   - On **Wave 2 (`climax`)**, the stat badge & active figure shift exclusively to **High-Alert Coral-Orange `#FF5A1F`** paired with a **Directional Vector HUD Callout** (asymmetric reticle + leading vector arrow/schematic scale silhouette inside `X: 48–888`).
   - For `deep_70s` Shorts, a minimalist **3-Stage Goal-Gradient HUD Bar** (*First-Step-Completed effect*: Stage 1 lit at `t=1.5s`, Stage 2 at Wave-1 `twist`, Stage 3 coral-lit at Wave-2 `climax`) sits cleanly in the top-left safe margin to drive 70-second completion without cluttering captions.
3. **70-Second NASA Footage Anti-Repeat & Pre-Flight Sufficiency (`footage.py`):**
   - Cap any single NASA `asset_key` to at most **`2` shots per 70s Short** (never back-to-back) and allow slightly longer `2.8–3.2s` calm mechanism shots during Act 2 (`MAX_STILL_SEC = 3.5`) contrasted against `1.6–2.0s` energetic cuts during `hook` and `escalation` (pattern-interrupt pacing).

---

### 5.5 Exact Adapter Seam for Phase 2 (Approach 3 — Hybrid NASA Footage + HyperFrames Inserts)

To make Phase 2 (Approach 3) plug in cleanly with **zero schema or validator refactoring** *(Builder Call)*:

1. **Exact `SceneInsert` Discriminated Union & Multi-Beat Span Contract (`studio/script.py`, `studio/evidence.py`):**
   - `Beat.footage` **remains required** (`footage is not None, visual is None`) on all `mode_b` beats—even when `Beat.insert` is set—serving as the Phase-1 footage source and Phase-2 poster/fallback asset.
   - `Beat.insert: Annotated[HfScaleInsert | HfCompareInsert | HfDiagramInsert, Field(discriminator="kind")] | None = None`:
     - **Shared span field:** `insert_id: str = Field(pattern=ID_PATTERN)` on every insert variant. Contiguous beats carrying the same `insert_id` merge into **one unbroken `SegmentSpec(kind="hf_insert", start_frame, end_frame)`** so an Act-3 `escalation` + `climax` zoom or diagram plays continuously across beat boundaries without resetting.
     - **`HfScaleInsert(kind="hf_scale")`:** `insert_id: str`, `rungs: list[Rung] = Field(min_length=2, max_length=8)`, `ebbinghaus_swarm: bool = False` (reserving the Ebbinghaus surrounding-reference-spheres contrast framing for Phase-2 scale reveals; every `rung.figure` validated verbatim against `Fact[rung.fact].quote` and spoken inside the insert's beat span).
     - **`HfCompareInsert(kind="hf_compare")`:** `insert_id: str`, `compare: Compare` (`compare.figure` expanded/checked by `evidence.expand()` + `scale.py` against the insert's beat span).
     - **`HfDiagramInsert(kind="hf_diagram")`:** `insert_id: str`, `diagram: Literal["magnetic_snap", "gravity_well", "light_delay", "shield_impact"]`, `fact: str = Field(pattern=ID_PATTERN)`, `figures: list[str] = Field(min_length=1, max_length=3)` (each verified verbatim inside `Fact[fact].quote` and spoken in the insert's beat span — zero freehand numbers), `labels: list[str] = Field(min_length=1, max_length=4)` (`PLAIN_WORDS_RE`, `2–24` chars, zero digits).
2. **Per-Segment Renderer Protocol (`studio/assemble.py`):**
   - Refactor `assemble.py`'s beat-rendering loop so contiguous beats resolve to `SegmentSpec(start_frame, end_frame, kind="footage" | "hf_insert", insert_id=..., payload=...)` producing normalized `1080×1920 @ 30fps, yuv420p, bt709, SAR 1:1` video segments before global ASS caption/HUD overlay and final mux.
   - **How Phase 2 (Approach 3) snaps in next:** When Act 1–2 (`0–46s`) uses real NASA SDO/Goddard telescope clips (`kind="footage"`) and Act 3 (`46–66s`, `escalation` + `climax`) shares `insert_id="act3_scale"` (`kind="hf_scale"` or `"hf_diagram"`), `assemble.py` dispatches that single `SegmentSpec(kind="hf_insert")` span to `hf.render_span()` for those exact aligned word timestamps, bridges the cut with the Wave-2 `280 ms` silence + 4-frame flash, and returns back to NASA footage on Beat `loop` (`66–70s`) so Beat `loop` matches Frame `0` seamlessly!

---

### 5.6 Coordinated Hook Verification & Human-Observable X-Ray Inspector (`studio/hook_audit.py`, `qc.py`, `hook_xray.html`)

Per `youtube-short-components-evidence-brief.md`, no isolated word, frequency, cut rate, or color is a universal law on its own: triggers only work when **subordinated to comprehension and coordinated across channels**, and must be audited both **physically before upload** and **empirically against YouTube retention curves after upload**—while making every invisible trigger 100% transparent to the human operator watching `final.mp4`:

1. **Cross-Modal Exclusion & Complementarity Rule (`mixer.py`, `look.py`, `craft.py`):**
   - **Comprehension Windows (`setup`, `mechanism`):** Speech intelligibility always wins. Music bed ducks `-8 dB` (`speech-to-bed SNR >= +16 dB`), high-frequency SFX are suppressed, camera cuts slow to `2.8–3.2s`, and saturation stays calm (`1.02`) so working memory absorbs the physics effortlessly.
   - **Pivot Windows (`0.00s` `hook`, ~`22s` `twist`, ~`50s` `climax`):** Word turn, pre-turn silence blackout (`240 ms` / `280 ms`), transient + sub-drop (`0..+30 ms`), stillness-to-looming onset (`0.35s` hold → `1.18x`), and visual isolation (`#FF5A1F` coral HUD on Wave 2) fire **together on the exact aligned word timestamp**, preventing conflicting or scattered noise.
2. **Deterministic Waveform & Frame Hook Verification (`qc.py` + `hook_audit.py`):**
   - Instead of trusting prompt instructions, `hook_audit.verify_render()` inspects the actual rendered `mix.wav`, `captions.ass`, and `final.mp4` metadata to produce measured `PASS/FAIL` proofs for every hook:
     - **Silence Blackout Proof:** Measures `mix.wav` RMS in the `220 ms` / `260 ms` pre-turn window before `twist` and `climax` and verifies at least a **`-15 dB` drop** relative to the preceding `1.5s` window (catching any music or reverb bleed).
     - **Speech Intelligibility Proof:** Verifies speech-to-bed SNR `>= +16 dB` across `mechanism` beats.
     - **Audio-Visual Sync Proof:** Confirms Wave-1 and Wave-2 SFX cues, flash frames, and badge reveals land within **`<= 40 ms` (`~1.2` frames)** of their aligned word onset in `words_aligned.json`.
     - **Legibility & Safety Proof:** Verifies WCAG 2.2 luminance contrast ratio (`>= 4.5:1`) for caption/badge palettes, safe-zone bounds (`X: 48–888`), and flash rate (`<= 3 Hz`).
     - **Narrative Chain Proof:** Records the `Given -> New` sentence-link tokens, sentence-length rhythm variance, 3-layer NASA fact citations, and the `DemandingViewerCritic` blind scorecard (`>= 80/100` required).
3. **Zero-Server Visual X-Ray Player (`studio_data/renders/<render_id>/hook_xray.html` + `hook_audit.json`):**
   - Every `studio render` writes a standalone offline `hook_xray.html` file next to `final.mp4` (opens directly via `file:///`, zero local server or background process).
   - Plays `final.mp4` on the left while a live synchronized (`ontimeupdate`) **X-Ray Timeline & Audit Card** on the right lights up each hook at the exact millisecond it fires—explaining in plain human language **WHAT** just fired (Word + Audio + Visual), **WHY** (the psychological mechanism), and its **MEASURED PROOF** (`dBFS`, `ms` sync, contrast ratio, Critic score).
   - Post-publish, `studio diagnose` joins `hook_audit.json` timestamps against YouTube's retention curve so every coordinated hook wave is tested empirically on real viewers.

---

## 6. Operational Fixes Bundled Into This Pipeline Upgrade

To ensure autonomous daily runs (`studio write` -> `studio render` -> `studio publish`) measure this 70s experiment accurately:
1. **`publish.py` Schedule De-Collision:** `next_peak_publish_at()` queries `MAX(published_at)` across active `PRIVATE_SOAKING` rows for the channel and schedules at least `24h` after the latest pending slot (preventing two `--force` uploads from colliding on the same `20:00:00Z` timestamp).
2. **`experiments` Telemetry Tagging:** `publish.py` records `blueprint_id`, `idea.lens`, `idea.levers`, `picture_format` (`footage` / `ladder` / `flight` / `hybrid`), and `duration_arm` (`DEEP_70S` vs `STANDARD`) in `experiments.meta_json` so `studio report` and `studio diagnose` evaluate 70s blueprints directly on `Stayed to watch`, `50%` hold, `APV`, and `Engaged views`.

---

## 7. What Is Left to the Builder

- Exact prompt templates for the 4 headless `studio write` stages (`FactMiner`, `BlueprintWriter`, `DemandingViewerCritic`, `GateRepairer`) and CLI flags (`--provider claude|codex`, `--keep-drafts`).
- Exact harmonic ratios and envelope curves in `sfxsynth.py` for `cosmic_dissonant_horizon`, `sfx_ras_transient`, and `sfx_riser_dissonant` (subject to existing `-20 dBFS` bed RMS, true-peak, and SHA-256 `audio-pack` tests).
- Exact ASS vector drawing coordinates for the Wave-2 Directional HUD bracket/arrow inside the `X: 48–888, Y: 288–1350` safe box.
- Unit & integration test fixtures mocking headless writer subprocess output (`fast-tests` compliant: sub-second unit tests, zero network calls, zero raw sleeps).
