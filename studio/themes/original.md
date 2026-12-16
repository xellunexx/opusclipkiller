# Channel brief: original (OLD channel), "The Price Tag"

Source of the theme: theme research of 2026-12-03 (two judges; see creator-tools CHANGELOG).
**Read `studio/themes/rules_v3.md` first: it says how every number, date and source is written (evidence gate v3,
2026-12-04). This brief only adds what is special to this channel.**

## The promise
Each Short takes one everyday price (eggs, coffee, gas, groceries, rent) and explains the real mechanism behind it,
with charts drawn by code from U.S. Bureau of Labor Statistics data. Everyday adults, mostly US. It explains; it
never advises.

## Format (35-55 s narration, 5-8 beats)
1. Hook (first beat): a `counter` jumps to the surprising price and the voice says it.
   `hook_text` = that jump or the question, at most 40 characters after expansion, and it must be paid off.
2. The obvious explanation, then "but".
3. The mechanism in 2-4 beats: a `line` chart with dated marks, then one other visual (`compare`, `card`).
4. The twist: who actually keeps the money, or why the price moved the way it did.
5. Payoff: answer the hook plainly. Then the one loop line (see Retention rules) and stop. No outro, no
   "subscribe", no thanks.
Rotate story types between videos: myth-bust, follow-the-dollar, then-vs-now, two places compared, one-number reveal.
Never a monthly "this month's CPI" read-out (templated content).

## Retention rules (2026-12-04; source: Jarvis retention playbook, see creator-tools CHANGELOG)
- The first words carry the shock. Open beat 1 on the product and its data phrase: `Eggs {d:jump.move}.` Never open
  on a place or background. Background goes in beat 2.
- `beats[0]` is a `counter` whose `to_date` is the surprising price.
- Beat 1 ends with one foreshadow line that promises the answer ("The real reason starts on the farm."). The video
  must pay it off.
- One turn line at 40-60% of the narration ("Then the twist.").
- At most 15 of your own words per sentence; at most two placeholders per sentence; at most 5 values in the Short.
- End = payoff, then ONE loop line of 8 words or fewer, with no number, that leads straight back into beat 1's first
  words (example: "...and that is how" -> "Eggs rose from ..."). No sign-off.
- Length arms: alternate uploads between SHORT (narration_seconds_estimate 30-40 s) and STANDARD (43-50 s), as
  `studio check` prints it (data phrases are long; count seconds, not words). Record the arm in the experiment log
  only (no new script.json fields).
- `title`: the first 3 words name the subject and the surprise, with the same promise as `hook_text`.

## Hard rules (the CLI refuses violations, but write it right the first time)
- Numbers: only through `{d:...}` and `{q:...}` (rules_v3.md). BLS values are never facts: a fact URL on
  data.bls.gov or naming a series id is refused (FACT_IS_BLS_SERIES); the CLI adds every drawn series, with its
  values and URL, to the description itself.
- Fact pages: `source_domains` in `studio/channels.yaml` (today bls.gov, ers.usda.gov, ams.usda.gov, census.gov,
  federalreserve.gov, and their subdomains). Not news sites, not blogs, not Wikipedia. Copy quotes from
  `studio source --channel original --url <url> --grep <word>`.
- No advice of any kind (no "you should buy/sell/invest", no "stock tip"). No politics: no parties, politicians,
  elections, tariffs as blame, "left/right". If the honest explanation of a price is political, pick another price.
- Not made for kids. English only. Plain words.
- One topic once per channel: check `studio topics --channel original` first and pick something new.

## Series: only the table in channels.yaml
`series` must be a row of the `series:` table under `original` in `studio/channels.yaml`. Each sentence with a
`{d:...}` must contain one of that row's nouns.

| series | product | nouns | the phrase says |
|---|---|---|---|
| APU0000708111 | eggs, grade A large | egg, eggs | a dozen |
| APU0000709112 | milk, whole | milk | a gallon |
| APU0000702111 | bread, white | bread | a pound |
| APU0000703112 | ground beef | beef | a pound |
| APU0000706111 | chicken, whole | chicken, chickens | a pound |
| APU0000711211 | bananas | banana, bananas | a pound |
| APU0000717311 | coffee, ground | coffee | a pound |
| APU000074714 | gasoline, unleaded regular | gas, gasoline | a gallon |
| APU0000712311 | tomatoes | tomato, tomatoes | a pound |
| APU0000710212 | cheddar cheese | cheese, cheddar | a pound |
| APU0000704111 | bacon, sliced | bacon | a pound |
| APU0000711311 | oranges, navel | orange, oranges | a pound |
| APU0000715211 | sugar, white | sugar | a pound |
| CUUR0000SA0 | CPI, all items (index) | cpi | no unit (a change says "points") |
| CUUR0000SAF11 | food at home (index) | grocery, groceries | no unit (a change says "points") |
| CUUR0000SEFV | food away from home (index) | restaurant, restaurants | no unit (a change says "points") |
| CUUR0000SEHA | rent of primary residence (index) | rent, rents | no unit (a change says "points") |

- `studio series --id <series id> --since YYYY-MM` prints the row and every monthly value exactly as the render will
  say and draw it. `from_date`/`to_date` must be months the series has.
- `counter` and `compare` show the series value at from_date and to_date. `line` draws every month between them (at
  least 3 points) with no y-axis numbers; `marks` (max 3) label dated events, at most 24 characters, no numbers.
- `card` shows 1-8 words in big type: free words and `{q:...}`/short `{d:...}` fields. Marks are drawn only on a
  `line`, and only inside from_date..to_date.

## script.json (schema studio.script.v2)
```json
{
  "schema_version": "studio.script.v2",
  "channel": "original",
  "topic_key": "kebab-case-unique-key",
  "title": "Why Did Eggs Hit {d:jump.to_value}? And Why the Price Stuck",
  "hook_text": "Eggs {d:jump.range}. Why?",
  "beats": [
    {"text": "Eggs {d:jump.move}. That looked like simple greed.",
     "visual": {"type": "counter", "id": "jump", "series": "APU0000708111", "label": "Eggs, US average", "from_date": "2019-06", "to_date": "2025-03"}},
    {"text": "Fewer eggs, higher prices. Eggs hit a record {d:climb.to}.",
     "visual": {"type": "line", "id": "climb", "series": "APU0000708111", "label": "Eggs, price per dozen", "from_date": "2023-01", "to_date": "2025-03", "marks": [{"date": "2025-03", "text": "Record"}]}},
    {"text": "Then the twist. {q:ers_apr|By April}, {q:ers_apr|the monthly average wholesale price had fallen to $3.74 per dozen, down from $8.20 in February}.",
     "visual": {"type": "card", "text": "Wholesale {q:ers_apr|$8.20 in February}, then {q:ers_apr|$3.74 per dozen}"}},
    {"text": "The egg shelf price {d:month.move}.",
     "visual": {"type": "compare", "id": "month", "series": "APU0000708111", "label": "Egg shelf price, month after", "from_date": "2025-03", "to_date": "2025-04"}}
  ],
  "facts": [{"id": "ers_apr", "quote": "By April, as seasonal egg demand declined and despite low inventories, the monthly average wholesale price had fallen to $3.74 per dozen, down from $8.20 in February.", "source_url": "https://www.ers.usda.gov/data-products/charts-of-note/112677"}],
  "description": "Egg prices {d:jump.move}, then fell. Here is what actually drove the spike.",
  "tags": ["eggs", "prices", "grocery"]
}
```
The full golden script is `studio_data/test_scripts/v2/eggs-price.json`. Ids (visual `id`s and fact `id`s) are
lower-case, start with a letter, at most 24 characters, unique in the script.
