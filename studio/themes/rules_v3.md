# Numbers rules for every script (evidence gate v3, schema studio.script.v2)

Read this before writing any script for either channel. The CLI refuses a script that breaks these rules and
prints each problem with a `| fix:` hint. `studio check` runs every rule without making a voice: run it until it
prints `"ok": true`, then render.

## The one idea
You never type a number, a date, a unit or a "from/to" next to a value. The CLI writes them for you:

- `{d:<visual id>.<field>}`: a phrase the CLI writes from the BLS series that visual draws (original channel only).
  `Eggs {d:jump.move}.` is spoken as "Eggs rose from $1.20 in June 2019 to $6.23 a dozen in March 2025."
- `{q:<fact id>|<clause>}`: a clause copied from that fact's quote; the CLI inserts the page's own characters.
  `Parker Solar Probe entered the corona {q:first|in 2021}.`

Everything outside a placeholder is your own words ("free text"). Free text may hold letters and
`. , ; : ! ? ' " - ( ) – — …` only: no digits, no `$ % / & +`, no other symbols.

## {d:...} fields (original channel)
| field | example output (eggs, 2019-06 to 2025-03) | where |
|---|---|---|
| from | $1.20 a dozen in June 2019 | narration, description, title, hook, card |
| to | $6.23 a dozen in March 2025 | narration, description, title, hook, card |
| move | rose from $1.20 in June 2019 to $6.23 a dozen in March 2025 | narration, description, title, hook, card |
| change | up $5.03 from June 2019 to March 2025 | narration, description, title, hook, card |
| pct | up 419% from June 2019 to March 2025 | narration, description, title, hook, card |
| times | 5.2 times as much in March 2025 as in June 2019 (rises of 1.1x or more only) | narration, description, title, hook, card |
| from_value / to_value | $1.20 / $6.23 | title, hook, card, label only |
| range | $1.20 to $6.23 | title, hook, card, label only |
| change_short / pct_short | up $5.03 / up 419% | title, hook, card, label only |

- The id is the `id` of a `counter`, `line` or `compare` visual in the same script. A `label` may only use its own
  visual's short fields (`"Eggs, {d:now.pct_short}"`).
- The phrase already says the direction ("rose", "fell", "up", "down"), the unit and the months. Do not add any.
- Every sentence with a `{d:...}` must name the product with one of its table nouns (see the channel brief), and
  no other product's noun may be in the same clause.

## {q:...} clauses
- A fact is `{"id": "ers_apr", "quote": "...", "source_url": "https://..."}`. The quote is 1-3 WHOLE sentences of
  one paragraph, copied exactly as `studio source --channel <ch> --url <url> --grep <word>` prints them.
- The clause inside `{q:id|...}` is copied exactly from that quote and is a whole clause: it starts at the quote's
  start or after `, ; : ( —` and ends at `, ; : ) —` or the sentence end. So "up to", "about", "down from" travel
  with the number. Wrong: `{q:corona|3.5 million °F}`. Right: `{q:corona|the corona reaches up to 3.5 million °F}`.
- A hook or card may show a shorter excerpt of a clause that is SPOKEN in the same beat (the hook belongs to beat
  1). The excerpt starts at a whole word, ends where the clause ends, and keeps the word before the number ("up to",
  "about") and both ends of a range.
- Labels, marks and tags take no placeholder at all.

## Words you may not write yourself (quote the page clause instead, or reword)
- Number words: two, three, ... ninety, hundred, thousand, million, billion, half, double, twice, triple, second,
  third, tenfold, and the like. "one" only in "one of", "no one", "one another", "the one", "this one", "that one".
  "both", "the other", "several", "many" are fine.
- Quantity phrases: "a/an/one/single" + dozen, dollar, buck, cent, percent, point, year, month, week, day, hour,
  mile, pound, gallon, degree, and the like ("a dozen states", "a dollar more").
- Month names (January ... December; "May" and "March" with a capital).
- Next to a value, in the same clause: time words (today, now, currently, recently, ago, still, this year, last
  month), negation (not, never, no, without, n't), and before a value: from, to, by, between, about, around, over,
  under, nearly, almost, roughly, than, up to, close to. Right after a value: per, each, more, less, higher, lower,
  cheaper, than, ago, a, an, or a unit.
- Misspelt or made-up words ("fourty", "twentyfive"): every free word must be in the voice's dictionary or on a page
  you cite. A name with digits (H5N1) passes only when a cited quote contains it exactly.
- No `[text](...)` pronunciation markup.

## Lengths (after expansion)
title 10-100 characters; hook at most 40 characters and two lines on screen; card 1-8 words and at most 60
characters; label at most 28 characters; mark text at most 24 characters. Sentences: at most 15 of your own words;
a quoted clause may be longer. 5-10 beats (mode_b 70 s mode: 8-14, sentences at most 14 words).

Narration length is measured in SECONDS, not words: numbers are spoken as several words ("$1.20" is "one dollar
twenty", "June 2019" is "June twenty nineteen"), so a script full of values runs long. `studio check` prints
`narration_seconds_estimate` (from what the voice will actually say; error up to 8%) and refuses an estimate
whose error band leaves the channel's band (it prints the band; mode_b makes 70 s Shorts). The render measures the
real voice and stops before drawing anything if it is outside the band.

## Golden examples (both pass `studio check`)
- `studio_data/test_scripts/v2/eggs-price.json` (original): counter, line, compare and card beats; hook
  `Eggs {d:jump.range}. Why?`; card `Wholesale {q:ers_apr|$8.20 in February}, then {q:ers_apr|$3.74 per dozen}`.
- `studio_data/test_scripts/v2/sun-corona.json` (mode_b): quote clauses only.

| you wrote | refused as | write instead |
|---|---|---|
| `Egg prices fell from {d:jump.from} to {d:jump.to}.` | PRE_WORD | `Egg prices {d:jump.move}.` |
| `By April, eggs hit {d:jump.to}.` | FREE_DATE | `Eggs hit {d:jump.to}.` |
| `Today eggs cost {d:now.to}.` | TIME_WORD_NEAR_VALUE | `Eggs cost {d:now.to}.` |
| `Eggs got {d:jump.times} cheaper.` | POST_WORD | `Eggs cost {d:jump.times}.` |
| `Milk {d:jump.move}.` | SERIES_NOUN_MISSING / _OTHER | the visual's own product noun |
| `Scientists have two main suspects.` | FREE_NUMBER_WORD | `One of them is ... The other is ...` |
| `The core is about {q:corona|3.5 million °F}.` | SPAN_START_NOT_CLAUSE | `{q:corona|The corona reaches up to 3.5 million °F}.` |
| hook `{q:corona|3.5 million °F}. Why?` | EXCERPT_DROPS_MODIFIER | `{q:corona|up to 3.5 million °F}. Why?` |
