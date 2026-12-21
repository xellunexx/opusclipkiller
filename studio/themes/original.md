# Channel brief: original (OLD channel), "The Price Tag"

Full overhaul on 2026-12-20 (operator approved): **no more dry spreadsheet-channel vibe, no more worshipping a government agency on camera.** Primary sources and verbatim quotes stay strict *behind the scenes* so every number we say is true. On screen, the channel is sharp, funny, fast-paced everyday price comedy with drawn people and code-drawn visual gags (`studio.drawn`).

## The promise
Each Short takes one everyday rip-off, pricing trick, absurd receipt, or money habit we all complain about, puts it on trial with drawn characters and deadpan comedy, and shows who actually walked away with your cash. Adults who hate feeling quietly overcharged; plain English, zero lectures, zero financial advice.

## Voice & tone
- **Dry, funny, deadpan** (`am_michael` @ `1.1`). The narrator sounds like a calm detective or courtroom announcer reading out something completely ridiculous.
- **Facts are the punchline, never the brand.** Never write an episode about "this month's CPI" or praise an agency. Use official data invisibly as evidence inside a joke, courtroom exhibit, or honest translation.
- **No advice, no politics.** No "you should buy/sell/invest", no partisan blame. Target pricing tricks, middlemen, fine print, and human habits.
- **Zero links in Short descriptions.** Name sources in plain words (`Sources: USDA Economic Research Service`). URLs stay in the receipt only.

## The 5 approved content pillars (rotate between videos)
1. **Legal everyday scams** — airport water, movie popcorn, hotel "resort fees" with no resort, convenience fees on a ticket you downloaded yourself.
2. **Honest price translations** — fine print translated into human speech, "free shipping" baked into the item price, drip pricing (the smiling price vs. checkout price), surprise checkout screens.
3. **Supermarket magic tricks** — why milk lives in the back, eye-level pricing, `$9.99` psychology, shrinkflation (same box, quieter diet).
4. **Absurd taxes & comparisons** — "wedding tax" (same cake, new word, bigger bill), "pink tax", weird price gaps that expose how labels move prices.
5. **Comedy formats for money** — Court Trial of a Receipt / Forgotten Subscription, Dating Profile of a Credit Card, TripAdvisor Review of Your Friday Night Budget, Horror Trailer for Grocery Shopping.

## Visual style: drawn films with people (`studio.drawn`)
- Prefer **drawn films** (`studio drawn --channel original --doc <film.json>`) over plain chart slideshows.
- Use `stars: false` and distinct scene background tints (courtroom navy, receipt slate, grocery teal, warm farm amber, fiery restaurant crimson, verdict emerald) so the channel looks unmistakably like **The Price Tag**, not outer space.
- **People are allowed and encouraged** as drawn/emoji characters (`🧑‍⚖️`, `👨‍🌾`, `🧑‍🍳`, `🧑‍💼`, `🧍`, `🤷`, `🕵️`, `😡`, `🤑`, `😭`, `🚔`), layered with props, `flip`, `color`, `card` receipts, `counter` ticks, `meter` bars, `row` lineups, `grid` choices, `swarm` coins/bills, `shock` rings, and bold `stamp` verdicts (`NOT GUILTY`, `GUILTY!`, `CAUGHT`).
- Full schema and drawing vocabulary: `docs/drawn-films.md`.
- Music bed: `"focus"` (`economic_pulse_bed`, CC0) unless a specific comedy beat calls for another allowlisted track in `studio/music_library.yaml`.

## Retention & story craft
- **0–3 s hook:** Drop straight into the absurdity with a concrete visual gag and the core question (e.g., "You hand over a dollar for food. The guy who grew it gets six point eight cents. Who stole the rest?"). No greetings, no background preamble.
- **Strong joke by ~5 s:** Never burn seconds 5–9 on setup. Land a laugh, visual gag, or absurd contrast immediately.
- **Escalate with characters & numbers:** Bring suspects/tricks out one by one (`BUT` / `THEREFORE` progression, never a flat list). Pair every key figure with a drawn prop (`counter`, `meter`, `card` line, `stamp`).
- **Reward map (`rewards`):** Every drawn film includes a `rewards` map with exactly one `open` question in the first 4 s, closed by a `pay` near the end, plus `quick` gags and a `twist`. Zero "part 2" cliffhangers.
- **Ending:** Deliver the twist and payoff first, then one crisp, short viewer prompt (`ask`) or clean comedic button—never a long ramble or "subscribe".
- **Pacing:** Write for the ear (short, punchy sentences, one joke or idea per line). Length is whatever the comedy earns; keep Shorts tight and fast (roughly 35–60 s).

## Evidence & hard rules (invisible plumbing, still mandatory)
Every number, date, percentage, or measured claim—spoken OR shown on screen—must pass `studio check` / `make.check`:
- Copy quotes verbatim using `studio source --channel original --url <url> --grep <word>` from domains in `studio/channels.yaml` (`bls.gov`, `ers.usda.gov`, `ams.usda.gov`, `census.gov`, `federalreserve.gov`).
  - Note: some `bls.gov` article pages block automated HTTP fetches (`403`); prefer reachable `ers.usda.gov`, `ams.usda.gov`, `census.gov`, and `federalreserve.gov` pages when pulling verbatim `{q}` / `facts` quotes.
- In `studio.drawn` documents, every digit or number word in narration or visuals needs an entry in `claims` pointing to a `fact` whose verbatim `quote` contains that number, **or** an explicit `exempt` reason for non-factual on-screen counts/labels (e.g., `#1`, joke coin prop). Every exemption is logged in the render's receipt.
- A joke or personification (e.g., "putting a receipt on trial") is fine when plainly comedic. Never invent fake prices, percentages, or statistics to land a joke.
- **Zero links in Short descriptions:** no URL, no `www.`, no domain name. Name the source in plain words.
- **Always upload private first:** `studio publish --channel original --render <id> --hold`.
- One topic once per channel: check `studio topics --channel original` before writing.
- Not made for kids. English only.

## Running a drawn Short
1. Check `studio topics --channel original`.
2. Pull verbatim quotes via `studio source --channel original --url <url> --grep <word>`.
3. Author a `film.json` following `docs/drawn-films.md` (with `stars: false`, `"music": "focus"`, `rewards`, `facts`, `claims`, and zero links in `surfaces`).
4. Build & QC:
   ```powershell
   .venv\Scripts\python.exe -m studio drawn --channel original --doc path\to\film.json
   ```
5. Hold upload (only when operator approves):
   ```powershell
   .venv\Scripts\python.exe -m studio publish --channel original --render <render_id> --hold
   ```

## Legacy mode (optional)
The older BLS chart-only format (`studio.script.v2`, `studio/themes/rules_v3.md`, `series:` table in `studio/channels.yaml`) still works if you ever want a pure chart Short, e.g. `studio series --id APU0000708111 --since 2023-01`. It is no longer the channel's default identity.
