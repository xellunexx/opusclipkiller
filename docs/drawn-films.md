# Drawn films

Every picture in a drawn film is drawn in code by `studio.drawn`. There is no footage, photograph or generated image.
A writer describes the film as a JSON document. The engine draws it, timed to the narrator's words, so a new film
needs no new code.

## The pipeline

`studio drawn --channel mode_b --idea "…"` runs four steps:

1. The writer (`studio/drawn/writer.py`) turns the idea into a film document.
2. The check (`make.check`) runs before any voice is made. Every cue must be a phrase of the narration, and every
   number, spoken or drawn, must be proven by an exact quote on an allowlisted page. Anything else goes back to the
   writer with the problems listed, at most three times.
3. The voice (Kokoro `am_michael`, the channel's voice) speaks the beats, and the words are force-aligned to the text.
4. The engine draws every frame. The voice and a licensed music bed are mixed at −14 LUFS. The film is imported as a
   render: 9:16 QC, evidence receipt, thumbnail and captions. The board's upload button takes it from there.

`studio drawn --doc film.json` builds a document written by hand.

## The document

```json
{
 "topic_key": "lowercase-with-dashes",
 "idea": "the idea it came from",
 "narration": ["Each beat is one or two spoken sentences.", "..."],
 "facts": [{"id": "f1", "url": "https://…", "quote": "an exact sentence copied from that page"}],
 "claims": [{"says": "8.5", "fact": "f1"}, {"says": "1", "exempt": "a count of things on screen, not a fact"}],
 "surfaces": {"title": "10-100 characters", "description": "…", "tags": ["…"], "ask": "the closing question"},
 "thumb_at": "a spoken phrase whose frame makes the thumbnail",
 "film": {"format": "short_9x16", "ask": {"text": "…", "sec": 4}, "scenes": [ … ]}
}
```

A Short's `surfaces` carry no links: no URL, no www. address, no domain. Name the sources in words; the
upload lists them by name, and the URLs stay in the receipt. A long 16:9 film lists its source URLs.

Each number (digits such as 8.5, 1,300 or 40%) said in the narration or shown in a picture needs a claim. A claim
either points at the fact whose quote contains that same number, or is exempt with a reason. Every exemption is
written into the receipt. A number shown as a lower bound ("at least 1200", "over 100,000") needs a claim with
`"over": true`. Its quote must state that number as a lower bound, or a bigger number.

## Scenes and items

A scene starts on a spoken phrase (`"at": "Neptune is dark"`) or at a second. Its `tint` (RGB 0-1) colours the
starfield, which can be turned off with `"stars": false`. `transition` is `slide` (the default, the next scene
pushes this one off), `fade` or `cut`. An optional `title` has `text`, `sub`, `rank` and `until`.

An item appears on its `at` phrase (or when its scene starts) plus `delay` seconds. It leaves on its `until` phrase,
or with its scene. It sits at `x`, `y` in pixels (a 9:16 frame is 1080 × 1920), or at its kind's usual place. It
enters by `pop`, `fade`, `fly_left`, `fly_right`, `fly_up`, `drop`, `slam`, `grow` or `none`. Its `motion` is
`bob`, `spin`, `shake`, `wobble`, `orbit`, `across`, `fall`, `pulse`, `drift`, `rise` or `none`. `dur` sets how fast
it moves, `size` how big it is, `rot` its angle and `color` its colour.

| kind | what it draws | its own fields |
|---|---|---|
| `body` | a sphere: planet, moon, star, ball, eye, fruit, Earth. Name a preset or invent one | `body`, `spin`, `tilt` |
| `emoji` | any emoji, in colour | `ch` |
| `text` | a line of text | `text`, `style` (`title`, `plain`, `pill`, `stamp`, `big`), `bg` |
| `card` | a white card with a title and lines that tick on as they are spoken | `title`, `lines` [{`text`, `at`, `mark`}] |
| `row` | things arriving one after another in a row, each labelled | `cells` [{`ch` or `body`, `label`}], `step` |
| `grid` | a grid of choices ("pick one") | `cells`, `cols`, `step` |
| `swarm` | many small things circling a point (`ch` an emoji, or `microbe`) | `ch`, `n`, `radius` |
| `particles` | wind streaks, rain, sideways glints, snow, sparks, bubbles | `particles`, `n`, `radius` |
| `shock` | rings bursting from a point, with an emoji in the centre | `ch` |
| `line` | a stroke from (x, y) to (x2, y2): a cross-out, a pointer, a path | `x2`, `y2`, `width` |
| `meter` | a thermometer whose level slides | `level_from`, `level_to`, `text` |
| `counter` | a number counting up and landing with a pop (needs a claim) | `frm`, `to`, `decimals`, `prefix`, `suffix` |
| `ring` | a countdown ring that fills until its `until` phrase, then locks | `ch` |
| `darken` | dims everything under it, so the next item reads as a reveal | `amount` |
| `glow` | a large soft light: a nearby star, a fire, a warning | `size`, `color` |
| `source` | the quiet chip naming where a fact comes from: `NASA: “…”` | `text` |

Body presets: `earth`, `moon`, `mars`, `jupiter`, `sun`, `neptune`, `uranus`, `venus`, `glass`, `lava`, `hulk`.
An invented body is `{"base": "gas"|"rock"|"ocean"|"ice"|"lava"|"star", "colors": [[r,g,b], …], "seed": 7,
"clouds": 0.4, "spot": true, "atmos": [r,g,b]}`. It can be a ball, an eye or a fruit as well as a world.

Captions are drawn for every spoken word, three at a time, with the spoken word in yellow. The closing `ask` banner
shows for its last `sec` seconds.

`studio/drawn/examples/hostile_worlds.json` is the benchmark film ("Why Aliens Should Fear Earth 🦠") written as a
document. Use it as a model of craft, not of topic.

## Reward map

`rewards` lists the film's payoffs, written before it is drawn. Each event is
`{"kind", "at": "a spoken phrase", "size": 1-3}`. The kinds:

- `open` is the film's big question, asked in its first 4 seconds. There is exactly one, with an `id`.
- `tease` is a smaller question the film promises to answer later. It has an `id`.
- `pay` answers an `open` or a `tease` and names it in `closes`.
- `quick` is a payoff that needs no setup: a joke, or a fact that lands at once.
- `twist` turns the story against what it built.
- `deny` withholds an expected payoff and hands it to the viewer ("the comments will").

The check refuses a map whose gaps are not all closed inside the same film, and a `pay` that comes before the
question it answers. There are no "part 2" cliffhangers. After the voice is made, every event gets its second. The
rhythm of the benchmark gives advice, never a refusal: ask the big question by 4 s, answer it in the last 15%, keep
payoffs 3-10 s apart, and never put two equal gaps in a row. The map and its seconds are saved with the render as
`rewards.json`. After a pull with `--retention`, `studio telemetry --rewards` and the board's Statistics tab read
the retention curve 3 s before and 3 s after each event. One film shows a direction, not proof.

## Recommendations from real viewers

Advice, never a refusal. Recorded at the operator's word on 2026-12-19, from the benchmark film's first retention
export (729 views, taken before its big wave). One film, so a direction, not proof.

- Land one of the strongest jokes or pictures at about 5 s. Viewers leave fastest at 5-9 s (119% to 85%), and the
  pulsar Short lost them in the same seconds with other words, so do not spend those seconds on setup.
- Keep a "pick one" question near the end to one short line, or leave it out. The benchmark's took 57-61 s and was
  its second dip (37% to 33%).
- Keep the opening promise's answer for the ending. The viewers who reached the benchmark's payoff (61-76 s) nearly
  all stayed.

### Breakthrough Strategy (2026-12-20 — measured across 11 live retention curves & 26.2K views)

Target formula: **`>= 75%` Stayed to watch + `>= 110%` APV at `35–43 s` (anchor: `38 s`)** — combining the channel's two
previously separate superpowers into ONE Short:

- **Short length drives retention (`34–43 s` winners):** `Zoom Out Until Earth Disappears` (43 s, `141.1%` APV, 57.0% STW),
  `The Sun Twists Its Own Magnetic Field` (37 s, `139.2%` APV, 51.1% STW), `Solar Flares Hide a Giant Snap` (43 s,
  `99.2%` APV, 59.4% STW), `A Giant Star Ate Its Partner` (34 s, `88.9%` APV, 59.7% STW).
- **Strong Frame-0 hooks drive stop rate (`62–79 s` hook winners):** `Why Aliens Should Fear Earth` (79 s, `81.1%` STW
  overall, organic curve rising into `High` at the end; only the €5 `Skippable video ad` dipped to `Low`),
  `pulsar city heavier than sun` (71 s, `70.6%` STW, `64.4%` APV), `The Asteroid That Was in the Wrong Place` (62 s,
  `70.0%` STW, `70.7%` APV), `Planck Length` (72 s, `68.3%` STW), `Comet From Another Star` (65 s, `67.1%` STW).
- **Endings are already solved:** 10 of 11 measured retention curves climb into `High` at the payoff (only `Earth Vanish`
  dips slightly at the tail). Do not over-edit endings — put the creative energy into **Frame 0 + first spoken line**
  and **keeping total runtime at `34–43 s`**.
- **Keep organic tests clean:** paid `YouTube advertising` (`39.1%` of the 28-day export from a €5 test) creates deep
  `Skippable video ad` dips and lags subscriber attribution between `Content` (`+14`) and `Overview` (`+100` / `134` total).
  Evaluate new `35–48 s` Shorts strictly on organic `Shorts feed` traffic.
- **Audience & devices:** `Male 25–34` overall (`35–44` on `Why Aliens`); `Mobile 65.8%`, `TV 17.3%` (`1.53` co-view rate),
  `Tablet 12.0%` — keep visuals big, high-contrast, and legible from a couch as well as a phone.
- **Baseline queue ready on `mode_b` (`private --hold`, 2026-12-20):** `mars-robot-economy` (`35.2s`, `4EXKJ-Ca-qE`),
  `sunny-forever-time-machine` (`36.4s`, `wBqBMYQI2dQ`), `space-court-trial-for-earth` (`37.1s`, `bdCckg6YB8w`),
  `space-airline-safety-briefing` (`38.6s`, `4HtbJrzs64k`), `space-tripadvisor-reviews` (`40.7s`, `dE8-YhE1SK0`),
  `space-dating-profiles` (`42.5s`, `UU03wzaupH0`), `space-worst-jobs-in-cosmos` (`47.9s`, `x1abcOOqmp4`),
  `apartment-hunting-other-planets` (`56.5s`, `2IezH1qGgcs`).
