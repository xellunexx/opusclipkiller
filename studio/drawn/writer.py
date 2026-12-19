"""An idea to a drawn film document: the model writes it (with web search, to find and quote real pages), the check
reads it, and what fails goes back with the problems listed."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Callable

from .make import check

ROOT = Path(__file__).resolve().parents[2]
MAX_ROUNDS = 3

RECIPE = """THE RECIPE (the operator's, for every video):
1. A cool, original story. Any idea will do, everyday ones included, shown at the scale of the cosmos.
2. Facts stay facts. Every number and claim of fact is true and quoted from a real page. Every picture is drawn.
3. Humour. Build tension and pay it off with a reward. Provoke the viewer to take part (pick, guess, comment).
4. No length limit: as long as the story earns, no longer.
5-6. No limit on how many films there are, or on what may be drawn, shown, mentioned or provoked.
7. Nothing is refused for an arbitrary parameter.
8. The narrator is a male voice. Write for the ear: short sentences, one idea each.
9. The benchmark film (below) is the bar. Each step raises interest, gives more than the viewer expected, and makes
   them impatient for the next reward. It states facts exactly.
The channel is a space channel: every film is about space. An everyday idea enters only when it is seen at the scale
of space. The benchmark's topic (hostile planets) comes back roughly one film in five; it is a model of craft, not
of topic."""

RULES = """WRITE ONE FILM DOCUMENT. Reply with the JSON object only.
- `narration`: the spoken beats in order. One beat is one or two sentences, one scene's worth.
- Every cue (scene `at`, item `at`/`until`, card line `at`, title `until`, `thumb_at`) is a phrase copied exactly
  from the narration: two to four consecutive spoken words, unique enough to be found after the previous cue.
- Facts: use web search to find each fact on one of these sites: {domains}. Copy the sentence that states it into
  `quote`, exactly as it is on the page, and give the page's https URL in `url`. Your web reader may summarise
  pages: copy only words you saw verbatim, keep each quote to one short sentence, prefer plain fact pages.
- Every number, in digits or in words ("1200", "three times", "twelve hundred"), in the narration or in any
  picture, needs a claim with `says` exactly as it is written there: {{"says": "8.5", "fact": id}} where that
  fact's quote states the same number, or {{"says": "3", "exempt": reason}} for a count of things on screen that is
  not a fact. Write a quoted number in digits, as the quote writes it ("1200", not "twelve hundred"); the check
  reads a number spelled in several words as several numbers. A number shown as a lower bound ("at least 1200",
  "over 100,000", "more than 4") needs {{"says": "1200", "fact": id, "over": true}}, and its quote must state that
  number as a lower bound or a bigger one. Shown both ways, it needs both claims.
- A joke or a what-if is fine when it is plainly a joke. The description says which parts are a what-if.
- Pictures: every gag is a picture that appears or moves on the word that lands it. Use the kinds in the vocabulary.
  Leave room: at most about five items on screen at once. Big things in the middle, captions sit at y≈1500 in 9:16.
- `surfaces.title` is 10-100 characters, with an emoji, and promises the payoff without giving it away.
- `surfaces.ask` and `film.ask.text`: one question viewers want to answer in the comments.
- No links anywhere in a Short's `surfaces`: no URL, no www., no domain. Name sources in words ("from NASA
  and MIT News").
- `rewards`: the film's reward map, written before it is drawn (the vocabulary's "Reward map"). Exactly one `open`
  (the big question, in the first seconds), answered by a `pay` near the end; one or two `tease`s the film
  promises to answer later and pays at unpredictable points; `quick` payoffs between them every 3-10 s, never two
  equal gaps in a row, sizes rising toward the end; a `twist`; at most one `deny`. Every gap opened closes inside
  this film: no "part 2" cliffhanger, no answer held back for another video."""


def runner_with_web(model: str | None = "claude-opus-5-5"):
    """`claude -p` allowed to search and read the web (the writer has to find real pages to quote), nothing else."""
    from ..writer import ClaudeCliRunner
    exe = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")
    cmd = [exe, "-p", "--safe-mode", "--no-session-persistence", "--tools", "WebSearch,WebFetch",
           "--allowedTools", "WebSearch,WebFetch", "--output-format", "text"]
    if model:
        cmd += ["--model", model]
    return ClaudeCliRunner(cmd=cmd)


def system_prompt(domains: dict[str, str]) -> str:
    vocab = (ROOT / "docs" / "drawn-films.md").read_text(encoding="utf-8")
    bench = (ROOT / "studio" / "drawn" / "examples" / "hostile_worlds.json").read_text(encoding="utf-8")
    return "\n\n".join([
        "You write short films for a YouTube channel. Every picture is drawn by code from your JSON.", RECIPE,
        RULES.format(domains=", ".join(sorted(domains))), "THE VOCABULARY:\n" + vocab,
        "THE BENCHMARK FILM DOCUMENT (it passes the check):\n" + bench])


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9.]+", s.lower()) if len(w) > 2 or w.isdigit()}


def page_hints(problems: list[str], doc: dict, fetch: Callable | None, k: int = 3) -> list[str]:
    """The writer reads pages through a summarising web tool, so its quotes drift from the page's words. Each quote not
    found gets the page's own closest sentences, read by the same fetcher the check uses, to copy from."""
    if fetch is None:
        return problems
    facts = {f.get("id"): f for f in doc.get("facts") or [] if isinstance(f, dict)}
    out = []
    for p in problems:
        out.append(p)
        m = re.match(r"QUOTE_NOT_ON_PAGE:([^:]+):", p)
        f = facts.get(m.group(1)) if m else None
        if not f:
            continue
        try:
            sents = [s for b in fetch(f["url"]).blocks for s in b.sentences]
        except Exception as e:  # the check already says the page could not be read
            out.append(f"  (page not readable: {type(e).__name__})")
            continue
        want = _words(str(f.get("quote") or ""))
        best = sorted(sents, key=lambda s: -len(want & _words(s)) / (1 + len(_words(s) | want)))[:k]
        out += [f"  the page's closest sentence: {s!r}" for s in best if want & _words(s)]
    return out


def write(idea: str, *, runner, domains: dict[str, str], fetch: Callable | None,
          log: Callable[[str], None] = print, rounds: int = MAX_ROUNDS, base: dict | None = None) -> dict:
    """Returns {"ok", "doc", "rounds": [{"problems": [...]}, ...]}. When no round passes, `doc` is the round with the
    fewest problems (a repair can make a document worse: 1 problem, then 5, on the first real run). With `base`, the
    writer starts from that document and changes only what the idea asks (a shorter cut of the same film)."""
    system = system_prompt(domains)
    prompt = f"THE IDEA:\n{idea.strip()}"
    if base:
        prompt += ("\n\nSTART FROM THIS DOCUMENT. Keep its lines, facts, quotes, claims and drawings word for word "
                   "wherever the idea allows; change only what the idea asks, and drop what no longer fits rather "
                   "than rewrite it. Give it its own topic_key:\n" + json.dumps(base, ensure_ascii=False))
    history: list[dict] = []
    doc: dict = {}
    best: tuple[int, dict] | None = None
    for n in range(1, rounds + 1):
        log(f"writer: round {n}/{rounds}")
        doc = runner.complete_json(prompt, system=system, timeout_sec=1200.0)
        doc.setdefault("idea", idea.strip())
        problems = check(doc, fetch, require_rewards=True)
        history.append({"problems": problems})
        if not problems:
            return {"ok": True, "doc": doc, "rounds": history}
        if best is None or len(problems) < best[0]:
            best = (len(problems), doc)
        log(f"writer: {len(problems)} problems: {problems[:3]}")
        prompt = (f"THE IDEA:\n{idea.strip()}\n\nYOUR LAST DOCUMENT:\n{json.dumps(doc, ensure_ascii=False)}\n\n"
                  "THE CHECK FOUND THESE PROBLEMS. Fix every one and reply with the whole corrected document. A quote "
                  "must be copied character for character from a sentence the check read on the page (listed under "
                  "it); choose another page or fact if none states it:\n- " + "\n- ".join(page_hints(problems, doc, fetch)))
    keep = min(range(len(history)), key=lambda i: len(history[i]["problems"]))
    return {"ok": False, "doc": best[1] if best else doc, "rounds": history, "problems": history[keep]["problems"]}
