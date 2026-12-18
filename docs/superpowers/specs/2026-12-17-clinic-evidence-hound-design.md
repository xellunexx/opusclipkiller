# Clinic: the evidence hound and all seven specialists (design)

Status: awaiting operator approval. Operator chose variant C ("each by role") on 2026-12-17.

## Why

Human behaviour, perception and motor response are hard subjects. The clinic covered them neither as fully nor as
responsibly as it could:

- The three doctors search only the open web. Popular articles and replicated studies weigh the same to them.
- Nobody checks whether a cited study exists, was retracted, or was later contradicted.
- Four specialists already exist and sit unused: neurobiology, social psychology, the scientific auditor and the
  ethics reviewer. The operator ruled this unacceptable.

The operator connected four scientific connectors in this session: PubMed, Scite, SciSpace and Wiley Scholar Gateway.
A smoke test on 2026-12-17 got answers from all four.

## Goals

1. A second hound, the **evidence hound**. It finds publicly available, scientifically backed resources and offers
   them to the specialists: databases, connectors, apps, skills and datasets. The first hound finds topics; this one
   finds evidence.
2. All seven specialists work in the clinic, each in a defined role. All seven have memory, like today's three.
3. Search and checking are separate jobs. No specialist approves its own citation.

## Non-goals

- No installs, accounts or downloads by any agent. The hound proposes resources; the operator decides.
- No change to the studio pipeline, the gate or the board.
- No paid tiers. Paywalled text is reported as "not seen", never guessed.

## Anti-goals (failure even if it "works")

- A specialist silently falls back to web search when a connector is missing, then reports as if it had used it.
- A rule ("science says") blocks creative choices. Taste stays advice: memory "creative choices not gated".
- More agents per round only add cost, and verdicts do not get better.

## Roles

| Who | Job | Sources |
|---|---|---|
| evidence-hound (new) | Builds and refreshes a resource map. Assembles evidence packs per question. | 4 connectors + web |
| perception-psychologist | Seeing, hearing, attention to a stimulus | 4 connectors + web |
| cognitive-scientist | Load, memory, language, decisions | 4 connectors + web |
| behavioural-scientist | Habits, incentives, context, learning | 4 connectors + web |
| neurobiology-analyst | Sensory and motor physiology: hearing, eye movements, the thumb's scroll | 4 connectors + web |
| social-psychologist | Sharing, norms, identity, comments | 4 connectors + web |
| scientific-auditor | Gate: every cited claim. Is the paper real? Retracted? Contradicted? Does the claim fit the paper? | Scite check/verify + PubMed |
| ethics-reviewer | Gate: anything that aims to move a viewer. PASS / REVISE / STOP | none (reads only) |

### How a round runs

1. My brief names the question. It picks which of the five domain specialists join, and gives one line for each one
   left out.
2. The domain specialists work in parallel. Every claim carries a DOI or URL plus the base it came from.
3. The **auditor always runs** on what goes to the operator. It gives a verdict per claim: holds / weak / false /
   unverifiable, with the Scite supporting and contrasting counts.
4. The **ethics reviewer always runs** when a recommendation acts on viewers.
5. I report to the operator.

**My call:** domain specialists join by relevance, not all five every time; the two gates always run. Why: forcing all
five onto a narrow question costs tokens and adds noise, not truth. The one-line "left out because" keeps the choice
visible. The operator can overrule this and require all seven every round.

## The evidence hound

The evidence hound is a read-only agent (`~/.claude/agents/evidence-hound.md`) with the same memory block as the
doctors.

**First job:** the resource map.
- For each resource it records: what it is, who runs it, its evidence base (peer review, replication, or none),
  free/paid, licence, which specialist would use it and for what, and how to connect or install it.
- Categories:
  - literature databases;
  - replication and retraction trackers;
  - open datasets (eye-tracking, speech, attention);
  - analysis apps (for example, acoustic analysis for the "nobody can hear" problem);
  - experiment tools;
  - MCP connectors and skills.
- The auditor reviews the map before the specialists get it.
- I write it to `studio_data/research/clinic/resources/RESOURCE-MAP.md`. The hound returns text; it writes nothing.

**Later jobs:** an evidence pack per question. It contains the strongest studies first (meta-analyses and replications
over single studies) and the contrasting evidence next to the supporting.

## Shared rules for all eight (added to each agent file)

- **Source honesty:** name the bases actually queried. If a connector tool is missing, say "connector not loaded" and
  mark web-only claims as such. Never pretend.
- **Paywalled text:** if the text was withheld (Scite `contentDenied`), say the full text was not seen.
- **Memory:** the existing memory block (journal file plus rig-mem project "clinic"), with the role name as tag.

## Changes

| Where | What |
|---|---|
| `~/.claude/agents/` | New `evidence-hound.md`. Add the connector tools and the shared rules to the five domain agents and the auditor. Add memory tools and a journal to the four new members. |
| `studio_data/research/clinic/tools/sync_memory.py` | Extend `roles` from 3 to 8, so every member gets a journal. |
| `CHANGELOG.md` | One entry. |

The agent files are global (outside the repo) and are also used by the `human-os` skill. The changes only add tools
and rules; existing callers keep working.

## Risk: connector tool names

The connector tools carry an id prefix, for example `mcp__5a9355aa-…__search_articles`. The agent files must list
these exact names. Unknown: whether the id survives a reconnect. If it changes, the agents lose the tools. The
source-honesty rule makes that loud instead of silent, and the fix is to update the names.

## Verification (before "done")

1. Run sync_memory and check that it writes 8 journals.
2. Smoke test each changed agent with one tiny question that needs a connector. Pass: it names the base it used and
   gives a DOI.
3. Auditor test on a known claim: Rockwell 1996, "pitch and rate variety increases recall". Pass: a verdict with Scite
   counts.
4. Negative test: one agent asked to use a tool it lacks must say "not loaded".

## First real run (only on the operator's go)

1. The hound's resource map.
2. A retro-audit: the auditor checks the citations in the clinic's 44 stored rulings.

## Left to the builder

The wording of the prompts, the exact Scite and PubMed tool subset per role, and the layout of the resource map.
