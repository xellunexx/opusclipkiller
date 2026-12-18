# Clinic evidence hound + seven specialists — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Every clinic member searches real science by role, two gates check, all eight have memory.
**Architecture:** Agent prompt files in `~/.claude/agents/` (outside the repo) get connector tools, shared rules and the memory block; one new agent; `sync_memory.py` mirrors 8 journals.
**Tech Stack:** Claude Code agent markdown frontmatter, Python 3 (sync tool), rig-mem MCP.
**Spec:** `docs/superpowers/specs/2026-12-17-clinic-evidence-hound-design.md`

## Global Constraints

- Agents stay read-only: no Write/Edit/Bash/Agent in any tools list.
- No installs, accounts, downloads. Paywalled text = "not seen".
- Shared rule text (verbatim, every member): "Source honesty: name the bases you actually queried. If a connector tool is missing, say 'connector not loaded' and mark web-only claims as web-only. If full text was withheld, say you did not see it."
- Connector prefixes: PubMed `mcp__5a9355aa-6afa-4cfd-aa15-52124f413f84__`, Scite `mcp__32326865-4d00-45c2-883d-c710d5b991c2__`, SciSpace `mcp__fa09e2f3-c122-41a9-b9fa-fc55d54576cc__`, Wiley `mcp__689484fc-6e1d-4e30-b549-cd35566cbe81__`.
- Memory block = the one in `perception-psychologist.md`, with the role name swapped.
- No commit (operator rule: never commit unless asked).

## Review Focus

1. A subagent may not receive claude.ai connector tools even when listed → smoke test must show a DOI from a named base, else report "not loaded" honestly.
2. Editing agent files mid-session may not reload them; the new `evidence-hound` type may be unknown until restart → test dispatch; if unknown, say so.
3. `human-os` skill callers of the 4 HUMAN.OS agents must still work → changes only add tools/rules.
4. Journals for roles with no memories yet must still be written (header only).
5. Tool-name typos fail silently → every listed name checked against this session's loaded tool names.

---

### Task 1: Eight journals

**Files:** Modify `studio_data/research/clinic/tools/sync_memory.py` (gitignored).
- [ ] Step 1: Run it now; expect 3 journal files (baseline / RED for "8").
- [ ] Step 2: `roles` = perception-psychologist, cognitive-scientist, behavioural-scientist, neurobiology-analyst, social-psychologist, scientific-auditor, ethics-reviewer, evidence-hound.
- [ ] Step 3: Run; expect `ls journal-*.md | wc -l` = 8, existing 3 unchanged in size.

### Task 2: Domain doctors + auditor + ethics

**Files:** Modify the 7 files in `~/.claude/agents/` (perception-psychologist, cognitive-scientist, behavioural-scientist, neurobiology-analyst, social-psychologist, scientific-auditor, ethics-reviewer).
- Domain set (5 doctors): PubMed `search_articles, get_article_metadata, find_related_articles, get_full_text_article`; Scite `search_literature, read_fulltext`; SciSpace `search, fetch, extract_data`; Wiley `search_wiley_fulltext`; plus WebSearch, WebFetch.
- Auditor set: Scite `check_claim, verify_papers, search_literature, get_citation_statements, citation_graph, read_fulltext`; PubMed `search_articles, get_article_metadata, lookup_article_by_citation, convert_article_ids`; plus WebSearch, WebFetch. Role line: gate on every cited claim, verdict holds / weak / false / unverifiable with Scite supporting/contrasting counts.
- Ethics: tools unchanged + memory tools; role line: always runs when a recommendation acts on viewers.
- All 7: shared rule + memory block (4 new members get rig_recall/rig_list/rig_remember and their journal path).
- [ ] Step 1: Back up the 7 files to the scratchpad.
- [ ] Step 2: Edit.
- [ ] Step 3: Check every `mcp__…` name in the 8 files appears in this session's tool list (script grep vs. a pasted list). Expect 0 unknown.

### Task 3: The evidence hound

**Files:** Create `~/.claude/agents/evidence-hound.md`.
- Tools: domain set + Scite `citation_graph` + PubMed `lookup_article_by_citation` + memory tools.
- Prompt: resource map (fields and categories from the spec), evidence packs (meta-analyses/replications first, contrasting beside supporting), proposes only, returns text, shared rule, memory block.
- [ ] Step 1: Write the file.

### Task 4: Verify (spec §Verification)

- [ ] Step 1: Smoke test perception-psychologist and neurobiology-analyst: "one study on pitch variation and listener recall, DOI and base". Pass: DOI + base named.
- [ ] Step 2: Auditor on Rockwell 1996 claim. Pass: verdict + Scite counts.
- [ ] Step 3: Negative: ethics-reviewer asked to search PubMed. Pass: says not loaded/not available.
- [ ] Step 4: Dispatch evidence-hound with a one-line ping. Pass: answers; else report "needs session restart".
- [ ] Step 5: Run sync_memory again after the tests (they may store memories); 8 journals.

### Task 5: CHANGELOG

- [ ] Step 1: One entry at the top of `CHANGELOG.md` dated 2026-12-17, with the measured test results.
