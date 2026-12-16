# Script contest: expert pairs, blind cross-scoring, operator pass

The operator's method (Xel, 2026-12-16) for getting the best script of a Short. It was first run on the Carrington CME
Short. That run started from the rendered script, which the expert panel judged weak, and ended with a fixed winner,
"What in space kills your power?". The fixed winner passes every text, quote and length rule of the gate; one topic rule
still blocks it (see "Gate result after the operator pass").

## The idea in one paragraph

Experts write competing scripts in pairs: one supporting member and one hostile member. Then each script is scored blind
by every other pair, and never by its own. The orchestrator scores all five on the same rubric and reports both numbers.
The operator gets the winner, and their own correction is the last pass before the gate. Every stage removes one known
bias: the writer's blind spots, self-praise, one judge's taste, and the panel's shared blind spot.

**The gate checks truth and fit, never taste** (operator, 2026-12-16). `studio check` refuses only on evidence, sources,
policy, schema, length, screen fit and flashes, plus the operator's two format rules (end on a whole sentence, 70 s).
Repeat subjects, the idea block, style tells and craft scores come back as `advice` for the panel and the operator
(`studio/gate.py`).

## Roles

| Role | Count | Job |
|---|---|---|
| Orchestrator (the main session) | 1 | Writes the brief, anonymizes, tallies, scores, fixes, runs the gate |
| Expert pairs | 5 (10 agents) | One pair per subject of the research docs |
| Operator | 1 | Final taste and truth pass, and approval before render |

The Carrington run used five pairs, one per subject of the two research docs (`youtube-shorts-retention-research.md`,
`viral-shorts-sensory-trigger-bible.md`):

- script craft;
- psycholinguistics (ear clarity);
- visual and captions;
- audio and voice;
- Shorts platform and analytics.

Each pair is 1 **supporting** expert (builds on strengths) and 1 **hostile** expert (attacks every weak point).

## Stages

**0. Review (optional, when a render exists).**
Send the script, the measured render facts (length, words per minute, loudness, cuts that fall mid-sentence, the ASR
transcript) and the research docs to every pair. Merge their findings into one synthesis: what they agree on, where they
disagree, flaws in how the pipeline measures, errors in the docs, and fixes ranked by value.

**1. Draft (the supporting member of each pair).**
Each supporting member writes the pair's best script on the topic. The brief carries:

- what is useful in the research docs;
- every sensory hook the panel knows;
- the synthesis from stage 0;
- **the gate rules and the check command** (see Lessons).

**2. Attack and revise (the hostile member of each pair).**
The hostile member attacks the draft and writes `<pair>-final.json`. It fetches the source page of every quote it keeps,
and it cuts or sources every claim it cannot back.

**3. Check.**
The orchestrator runs every final through `studio check` and records the result. A gate failure is reported, not hidden.
Scores are about script quality, and the gate result sits next to them.

**4. Blind cross-scoring (both members of every pair).**
- Scripts get letters A–E. The map from letter to pair stays private to the orchestrator.
- Each pair's ballot holds the other 4 scripts and **never its own**.
- Rubric: hook, the 7–15 s window, arc, ear clarity, sensory hooks and scale, honesty, picture fit, and ending, each
  1–10. Then an OVERALL score from 1 to 10, the strongest point, the biggest flaw, and a ranking. At most 350 words. The
  scorers edit no files.
- Pair score = mean of its 2 members. Script score = mean of its 4 pair scores.

**5. Orchestrator score.**
The orchestrator scores all 5 with the same rubric before it reads the ballots. It reports the peer mean, its own score,
and the mean of all 5 judges, and it says when its own pick differs from the winner.

**6. Operator pass.**
Hand the winner to the operator with its known flaws. The operator's correction is applied, then the gate loop runs:

```
studio check → fix one problem class → studio check
```

Repeat until the check passes, or until it shows a rule problem instead of a text problem. A rule problem goes back to
the pipeline owner. It is never dodged by rewording the script to fool the rule.

## Why it works

- **A hostile member and a supporting member in the same pair.** The supporting member keeps what is strong, and the
  hostile member removes what is false or weak. A pair of only supporters ships errors; a pair of only critics ships
  nothing.
- **Pairs are split by subject.** Each subject the research docs cover gets an owner, so no part of the craft goes
  unjudged. In the Carrington run, different pairs caught different classes of flaw:
  - hook wording that did not match across voice, text box and title;
  - quote seams that trip the ear;
  - stock footage that does not exist;
  - a closing call to action that misleads.
- **Blind ballots, and no pair scores its own script.** This removes self-praise. The letters remove loyalty to a pair.
- **Four independent pair scores per script.** One judge's taste averages out. In the Carrington run single judges differed
  by up to 3 points on one script (D: 5 to 8), and pair means differed by up to 1.5. The means still separated A (8.06)
  from D (6.31).
- **The orchestrator's score sits beside the peer mean, not in place of it.** This is transparent. In the Carrington run
  the orchestrator preferred C, and A still won on the combined score.
- **The operator goes last.** Ten experts missed that the script called the solar wind a breeze of gas. The operator
  caught it: it is charged particles. The operator also added the joke that raises the stakes early. A human pass finds
  what the whole panel shares as a blind spot.
- **The gate goes last of all.** Taste is decided before truth and length are checked, so the gate cannot pick the
  winner. It only decides whether the winner can be rendered.

## Lessons from the first run (do this differently next time)

1. **Put the gate rules in the stage 1 brief, with the check command.** All 5 finals failed the gate, with 19 to 28
   problems each, because the brief left these out:
   - quotes must start and end on clause edges;
   - no numbers outside placeholders;
   - the hook text is at most 40 characters;
   - allowed source domains;
   - the blueprint's allowed lenses.
2. **Do not ask for a free-text `visual` key.** `beat.visual` is an object in the schema. Keep picture notes in a side
   file, or strip them before the check (`checkone.py` did this).
3. **The gate bans spoken number comparisons** ("New York to London in under two seconds"). The panel's
   familiar-scale rule wants them. Write the comparison without a number when it is still true. "Before I finish this
   sentence" works because 1.86 s is less than the sentence. Otherwise put the number on a badge.
4. **Have the hostile members fetch every quote.** 6 of the 10 scorers checked the quotes against live pages. Some
   quotes failed QUOTE_NOT_ON_PAGE in the gate even though the agents found them on the page. Find out whether the
   extractor or the quote is wrong before blaming either.
5. **Expect the real voice to run longer.** In the 70 s mode, Kokoro runs about 24% longer than the word-count estimate.
   The gate's length window allows for this, so trust the gate's figure over a word count.

## Cost (measured on the Carrington run)

- Stage 4 alone: 10 agents, about 2.08 million subagent tokens (188k–236k each), about 1 to 1.5 minutes each, run in
  parallel.
- Stages 0–2: not totalled.

## Result of the first run

| Script | Pair | Peer mean | Orchestrator | All 5 judges |
|---|---|---|---|---|
| A | visual and captions | 8.06 | 8 | **8.05** |
| C | audio and voice | 7.81 | 8.5 | 7.95 |
| B | script craft | 7.00 | 7 | 7.00 |
| E | language | 6.69 | 6.5 | 6.65 |
| D | platform | 6.31 | 6 | 6.25 |

## Gate result after the operator pass

The operator pass fixed:

- the solar wind is now described as charged particles;
- the joke "the lights going out will be the least of our problems" raises the stakes early and is answered at the
  climax;
- the script ends on the peak;
- the Puerto Rico hurricane footage, the misheard "wrung rope", and the overstated "your city included" are removed.

Gate result: the 19 problems went down to 1, ARCHIVE_SUBJECT_ALREADY_COVERED. That rule also blocks the original
script, which was already rendered, so it is a rule problem and was sent to the pipeline owner.
