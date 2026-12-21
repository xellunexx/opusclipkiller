# Absolute Publisher Critics — Shared Board & 2-Gate Standard

**Rule (operator Xel, 2026-12-21):** Before rendering or shipping any script, run it through the **4-Model Shared Critic Board** (`tools/critic_board.py`) across **Claude Opus 5.5**, **Claude Sonnet 5.5**, **Gemini Neon (High)**, and **Gemini Helium (High)** (one critic per model, **zero blind averaging**).

## Why the Old `1–10` Solo Rubric Failed (Measured 2026-12-21)
- Solo Claude critics compressed **81 evaluations** into `5.4–6.4` (caution ceiling + prose polish bias + additive deductions).
- Real hit **`Hostile Planets (75s)`** (`211` words, **`11.3K` views · `81.1%` STW**) scored only **`5.8 / 5.8 / 5.0`** (`5.53` mean) because text-only critics penalized length and "familiar" concrete danger tropes.
- Meanwhile **`Simulation v1`** (`369` words, abstract essay tone) scored **`6.2 / 6.4 / 3.8`** — Claude missed the `"what kind of ai fart did i just watch?"` register while Gemini caught it immediately.
- Across all **33 `mode_b` uploads** (`ALL_MODE_B_SCRIPTS.md`), winners follow **two proven structures**:
  1. **Tight loop (`111–124` words ≈ `37–43s`):** `zoom-out` (`141.7%` APV), `sun-twists` (`139.3%` APV), `solar-flare` (`99.2%` APV).
  2. **Escalating concrete visual danger (`171–211` words):** `asteroid` (`1,382` views, `24` likes), `comet` (`990` views, `28` likes), `Hostile Planets` (`11.3K`, `81.1%` STW).

## The New 2-Gate + Pairwise Benchmark Standard
1. **Gate A — Facts, Logic & Anti-Slop (plain text):**
   - **Opus / Sonnet** hunt factual errors, broken joke logic, and working-memory stumbles.
   - **Gemini** flags abstract prose, missing visual anchors, and `"AI fart"` phrasing (hard cap if triggered).
2. **Gate B — Retention & Pairwise Comparison (`[VO | VISUAL]` + real benchmarks):**
   - Every script is compared **pairwise (`WIN / TIE / LOSE`)** against the channel's real anchors:
     - **Anchor LOW (Slop):** `Simulation v1` (`"what kind of ai fart did i just watch?"`)
     - **Anchor MID-HIGH (Hook/Reach):** `Hostile Planets (75s)` (`11.3K` views · `81.1%` STW)
     - **Anchor HIGH (Loop/Retention):** `Zoom Out (43s)` (`141.7%` APV)
   - Separate predictions for **Views/Hook (STW)**, **Retention (APV)**, and **Engagement (comments/shares)**.

## Passing Bar, Anti-Inflation & ONE_IDEA_GATE (operator Xel, 2026-12-21)
- **Minimum passing score: `>= 7.5`.**
- **Strict ban on grade inflation:** NEVER soften prompts, lower standards, re-roll critics until a friendly one appears, or nudge a score upward to artificially cross `7.5`. If a script honestly falls below `7.5`, rewrite the script or kill it — never tune the judge.
- **`ONE_IDEA_GATE` (Curse-of-Knowledge Hard Cap):** Before scoring, every critic MUST list every distinct theorem, named theorist, experiment, or unexplained jargon term required at **1x audio with no rewind**, and restate the Short in **one sentence as a distracted 13-year-old**. If count `> 2` per Short (or `> 1` per 20–30s), **auto-cap score at `<= 4.0` (`FAIL: COMPREHENSION_CLIFF`)** — no clever line or other score may override it.

## Shared Board Protocol (Multi-Round Consensus)
1. **Round 1 — Blind Independent Pass:** All models post independently (no peeking = zero groupthink).
2. **Round 2 — Shared Board Debate:** Every model reads the **full Round 1 board**, challenges peers' blind spots (e.g., literary bias vs real Shorts rhythm), concedes real errors, updates its verdict, and proposes exact line rewrites.
3. **Round 3 — Consensus Lock (triggered if verdict differs or spread `> 1.0`):** One final tight round producing:
   - **Final Verdict:** `GREENLIGHT` | `REWRITE` | `KILL`
   - **Consensus Targets:** exact edits ranked by **STW**, **APV**, and **Engagement**
   - **Minority Dissent:** preserved verbatim if any model still disagrees (never averaged away).

## CLI Usage
```powershell
C:\Python312\python.exe -X utf8 C:\Users\ochak\creator-tools\tools\critic_board.py <script.json-or-txt>
```
Saves the full board transcript (`round1.md`, `round2.md`, `consensus.md`, `board.json`) to `studio_data/critic_boards/<slug>-<ts>/`.

## Model Auth Note
- `claude` CLI runs via your `claude.ai` login when `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, and `ANTHROPIC_BASE_URL` are unset inside the child process (`critic_board.py` handles this automatically).
- `codex` (`gpt-6-luna`) is currently usage-limited until Jan 13, 2027 (automatically skipped when unavailable).
