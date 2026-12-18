"""The live script contest (docs/superpowers/specs/2026-12-16-script-contest-live-design.md).

Five expert pairs each write a draft and attack it into a final. Every final goes through the gate: truth and fit
refuse, taste is advice. Valid finals are scored blind by the other pairs' members, and the lead scores them without
seeing any ballot. Code does the tally. The contest then waits for the operator: nothing renders before acceptance.
"""
from __future__ import annotations

import json
import random
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean
from typing import Any, Callable

from . import ask_studio, ending, blueprints, diversity, factcheck, hound_store, sources, writer
from .config import DATA, TOOLS, channel
from .ledger import Ledger, utc_now

PAIRS = ("script", "language", "visual", "audio", "platform")
PERSONAS = {
    "script": ("a script craftsman who builds a clean arc with one question, a false lead and a payoff",
               "a hostile story editor who cuts any beat that repeats, delays or overclaims"),
    "language": ("a psycholinguist who writes for the ear: short clauses, concrete nouns, one name per thing",
                 "a hostile listener who flags every line that is hard to follow aloud or misheard by a voice"),
    "visual": ("a picture editor who writes beats real NASA footage can show",
               "a hostile picture editor who flags beats no real footage can show and keywords that pull wrong pictures"),
    "audio": ("a sound designer who writes room for pauses, one peak and an ending that lands",
              "a hostile mixer who flags rushed lines, constant emphasis and endings that trail off"),
    "platform": ("a Shorts strategist who makes the first 3 seconds and the 7-15 s window earn the next swipe",
                 "a hostile platform analyst who flags generic hooks, bait and an empty 7-15 s window"),
}
MEMBERS = [(f"{p}-{side}", p) for p in PAIRS for side in ("S", "H")]
CRITERIA = ("hook", "window", "arc", "ear", "sense", "honesty", "picture", "ending")
NOTES = TOOLS / "docs" / "research" / "contest-brief-notes.md"
SCHEMA = """CREATE TABLE IF NOT EXISTS contests (
  contest_id TEXT PRIMARY KEY, ts TEXT NOT NULL, card_id TEXT NOT NULL DEFAULT '', topic TEXT NOT NULL,
  status TEXT NOT NULL, winner TEXT NOT NULL DEFAULT '', script_path TEXT NOT NULL DEFAULT '',
  render_id TEXT NOT NULL DEFAULT '', payload_json TEXT NOT NULL DEFAULT '{}')"""
_lock = threading.Lock()


class ContestError(RuntimeError):
    pass


class ContestStopped(BaseException):
    """The operator pressed Stop. A BaseException so the `except Exception` that turns one failed model call into
    one dropped pair or ballot lets it through: the whole contest ends (operator, 2026-12-17)."""


def request_stop(ledger: Ledger, cid: str) -> bool:
    """Ask a running contest to stop: the model call in flight finishes, no new one starts. False if not running."""
    if load(ledger, cid)["status"] != "running":
        return False
    _save(ledger, cid, payload={"stop_requested": True})
    _ev(ledger, cid, "stop_requested")
    return True


def _stop_requested(ledger: Ledger, cid: str) -> bool:
    return bool(load(ledger, cid).get("stop_requested"))


class _Stoppable:
    """The contest's runner, checking for a stop request before every model call."""

    def __init__(self, runner, ledger: Ledger, cid: str):
        self._runner, self._ledger, self._cid = runner, ledger, cid

    def complete_json(self, *a, **kw):
        if _stop_requested(self._ledger, self._cid):
            raise ContestStopped()
        return self._runner.complete_json(*a, **kw)

    def __getattr__(self, name):
        return getattr(self._runner, name)


def ensure(ledger: Ledger) -> None:
    hound_store.ensure(ledger)
    with ledger.connect() as con:
        con.execute(SCHEMA)


def _save(ledger: Ledger, cid: str, **cols: Any) -> None:
    """Update columns, and merge `payload` keys into payload_json, under one lock."""
    payload = cols.pop("payload", None)
    with _lock, ledger.connect(immediate=True) as con:
        if payload is not None:
            old = json.loads(con.execute("SELECT payload_json FROM contests WHERE contest_id=?", (cid,)).fetchone()[0])
            old.update(payload)
            cols["payload_json"] = json.dumps(old, ensure_ascii=False, default=str)
        if cols:
            con.execute(f"UPDATE contests SET {', '.join(k + '=?' for k in cols)} WHERE contest_id=?", (*cols.values(), cid))


def _pair_state(ledger: Ledger, cid: str, pair: str, **fields: Any) -> None:
    with _lock, ledger.connect(immediate=True) as con:
        p = json.loads(con.execute("SELECT payload_json FROM contests WHERE contest_id=?", (cid,)).fetchone()[0])
        p.setdefault("pairs", {}).setdefault(pair, {}).update(fields)
        con.execute("UPDATE contests SET payload_json=? WHERE contest_id=?", (json.dumps(p, ensure_ascii=False, default=str), cid))


def load(ledger: Ledger, contest_id: str) -> dict:
    ensure(ledger)
    with ledger.connect() as con:
        r = con.execute("SELECT * FROM contests WHERE contest_id=?", (contest_id,)).fetchone()
    if not r:
        raise ContestError(f"no contest {contest_id}")
    p = json.loads(r["payload_json"])
    return {**p, **{k: r[k] for k in ("contest_id", "ts", "card_id", "topic", "status", "winner", "script_path", "render_id")},
            "pairs": p.get("pairs", {}), "letters": p.get("letters", {}), "tally": p.get("tally", {}), "note": p.get("note", "")}


def contests(ledger: Ledger, limit: int = 30) -> list[dict]:
    ensure(ledger)
    with ledger.connect() as con:
        rows = con.execute("SELECT contest_id, ts, card_id, topic, status, winner, render_id FROM contests "
                           "ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def _write(folder: Path, name: str, data: Any) -> None:
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2, default=str)
    (folder / name).write_text(text, encoding="utf-8")


def _ev(ledger: Ledger, cid: str, kind: str, **payload: Any) -> None:
    hound_store.event(ledger, "contest", kind, cid, **payload)


# ---------------------------------------------------------------- brief and facts

def _card_pages(ledger: Ledger, card: dict, domains: dict) -> list[sources.Page]:
    urls: list[str] = []
    dug = (card.get("dig") or {}).get("angles") or []  # hound.dig stores {"angles": [...], "pages": [...]}
    for f in [card.get("fact") or {}, *(card.get("facts") or []), *[a.get("fact") or {} for a in dug]]:  # facts: combo cards
        if f.get("verified") and f.get("url") and f["url"] not in urls:
            urls.append(f["url"])
    pages = []
    for u in urls:
        try:
            pages.append(sources.fetch_page(ledger, u, allowed_domains=domains))
        except Exception:
            continue
    return pages


def _fact_pack(ledger: Ledger, runner, topic: str, card: dict | None, ch, ch_name: str) -> writer.FactPack:
    low = topic.lower()
    pillar = next((p for p in diversity.PILLARS if any(str(k).lower() in low for k in p.get("keywords", ()))), diversity.PILLARS[-1])
    pages = _card_pages(ledger, card, ch.source_domains) if card else []
    if card and not pages:
        # measured 2026-12-17: 3 of 3 contests that searched by the card's name wrote about another subject
        raise ContestError("NO_CARD_SOURCE: the card has no verified source page; dig it or reject it "
                           "(a search by its name finds other subjects)")
    errors = []
    for override in [pages] if card else [None]:
        try:
            return writer.build_fact_pack(topic, pillar=pillar, ch=ch, ledger=ledger, runner=runner, ch_name=ch_name,
                                          pages_override=override, allow_repeat_cast=True)
        except writer.WriterError as exc:
            errors.append(str(exc))
    raise ContestError("NOT_ENOUGH_FACTS:" + " | ".join(errors))


def _card_notes(ledger: Ledger, card_id: str) -> list[str]:
    return [d["note"] for d in reversed(hound_store.decisions(ledger, 1000))
            if d["target_id"] == card_id and d["action"] == "note" and d["note"].strip()]


def build_brief(pack: writer.FactPack, card: dict | None, notes: list[str], operator_ideas: str) -> str:
    lines = ["# Contest brief", "", f"Topic: {pack.topic_key} ({pack.topic_query})", ""]
    if card:
        lines += ["## The hound's card"]
        for key in ("angle", "first_line", "scale", "pull", "pull_evidence", "series"):
            if card.get(key):
                lines.append(f"- {key}: {card[key]}")
        lines.append("")
    wants = [n for n in notes] + [i.strip() for i in operator_ideas.splitlines() if i.strip()]
    if wants:
        lines += ["## Wishes: the operator wants this, honour every line", *[f"- {w}" for w in wants], ""]
    lines += ["## Verified facts (the only facts you may use)", writer._facts_chips_block(pack.facts), "",
              "## Refusals and advice",
              "Only truth and fit refuse a script: a figure or date not inside a verified chip, a quote not on its page,",
              "a broken sentence, the wrong length or a schema error. Everything else is advice for the judges.", ""]
    if NOTES.is_file():
        lines.append(NOTES.read_text(encoding="utf-8"))
    return "\n".join(lines)


# ---------------------------------------------------------------- the pairs

def _strip_stage(prompt: str) -> str:
    return prompt.split("\n", 1)[1] if prompt.startswith("STAGE:") else prompt


def _draft_from(res: Any) -> dict:
    final = res.get("final") if isinstance(res, dict) and isinstance(res.get("final"), dict) else res
    if not isinstance(final, dict) or not [b for b in final.get("beats") or [] if isinstance(b, dict)]:
        raise ContestError("DRAFT_MALFORMED:no beats")
    return final


LOOP_READ = ("THIS IS A LOOP SHORT: read the last line and the first sentence of Beat 1 aloud as one sentence; attack "
             "it if it is not grammatical, not logical, not true or not provocative.\n\n")


def _check(draft: dict, slot: dict, pack, ch, ch_name: str, ledger: Ledger, runner=None, *, head: str = "",
           claims_block: bool = True, ending_arm: str | None = None) -> dict:
    """The gate, then the fact check. A false claim refuses a pair's script (claims_block); on the operator's own
    versions it is a warning only (operator, 2026-12-16)."""
    draft = writer.snap_draft_quotes(draft, {f.id: f.quote for f in pack.facts})
    draft.setdefault("blueprint_id", slot["blueprint_id"])
    draft.setdefault("lens", slot["lens"])
    try:
        doc = writer._assemble_script_doc(draft, [draft], 0, pack, ch_name, slot_levers=slot["levers"])
        if ending_arm in ending.ARMS:
            doc["ending_arm"] = ending_arm
        _s, blocking, advice, est, score = writer.check_candidate(doc, ch_name=ch_name, ch=ch, ledger=ledger,
                                                                  pages=pack.pages, allow_repeat_cast=True)
    except Exception as exc:  # a malformed draft is a refusal for this pair, not a crash of the contest
        return {"doc": None, "blocking": [f"DRAFT_MALFORMED:{str(exc)[:300]}"], "advice": [], "est_sec": None}
    fc = _fact_check(runner, ending.doc_with_seam(doc), pack, head)
    sj = _seam_check(runner, doc, pack, head)
    judged = fc["problems"] + sj["problems"]
    return {"doc": doc, "blocking": blocking + (judged if claims_block else []), "advice": advice,
            "warnings": [] if claims_block else judged, "est_sec": est,
            "fact_check": {k: fc[k] for k in ("ran", "claims", "dropped", "cleared", "error")}, "seam": sj,
            "craft": _craft_record(score)}


def _craft_record(score: Any) -> dict | None:
    """The retention methods as measured on this draft (craft.combine's result), kept line by line so the board can
    show how each method was applied. It used to keep `score["total"]`, a key combine never had, so it was always
    None (found 2026-12-18)."""
    if not isinstance(score, dict):
        return None
    half = score.get("script") or {}
    return {"score": score.get("score"), "of": score.get("of"), "verdict": score.get("verdict"),
            "lines": half.get("lines") or [], "cliches": score.get("cliches") or [],
            "fixes": (score.get("fixes") or [])[:12], "hook_audit": score.get("hook_audit") or {}}


def _seam_check(runner, doc: dict, pack, head: str = "") -> dict:
    """The loop seam judge (studio/ending.py) for a loop script; nothing for any other."""
    beats = [str(b.get("text", "")) for b in doc.get("beats") or [] if isinstance(b, dict)]
    if doc.get("ending_arm") != "loop":
        return {"ran": False, "seam": None, "problems": [], "provocative": None, "strong": None, "why": "", "fix": "",
                "error": ""}
    checker = factcheck.checker_for(runner)
    if checker is None:
        return {"ran": False, "seam": ending.seam(beats), "problems": [], "provocative": None, "strong": None,
                "why": "", "fix": "", "error": "no model to judge the seam with"}
    return ending.judge_seam(checker, beats, factcheck.pack_facts(pack), head=head)


def _fact_check(runner, doc: dict, pack, head: str = "") -> dict:
    checker = factcheck.checker_for(runner)
    if checker is None:
        return {"ran": False, "problems": [], "claims": [], "dropped": 0, "cleared": 0,
                "error": "no model to check facts with"}
    return factcheck.check(checker, doc, factcheck.pack_facts(pack), head=head)


def _run_pair(ledger, runner, cid, folder, pair, slot, idx, pack, brief, ch, ch_name, arm=None) -> dict | None:
    sup, hostile = PERSONAS[pair]
    base = _strip_stage(writer._writer_prompt(pack, slot, idx, [], budget=writer.word_budget_for(ch, ch_name, slot["roles_template"], pack),
                                                     hook_chars=writer.hook_chars_for(ch), ending_arm=arm))
    head = f"PAIR:{pair}\n"
    try:
        _pair_state(ledger, cid, pair, state="drafting")
        draft = _draft_from(runner.complete_json(
            f"STAGE:CONTEST_DRAFT\n{head}MEMBER:{pair}-S\nYou are {sup}. Write one script for the contest below.\n\n"
            f"{brief}\n\nTHE TASK AND ITS RULES:\n{base}", system="You write one script as JSON.", timeout_sec=300))
        _write(folder, f"{pair}-draft.json", draft)
        _ev(ledger, cid, "draft", pair=pair, title=draft.get("title", ""))
        _pair_state(ledger, cid, pair, state="attacking")
        res = runner.complete_json(
            f"STAGE:CONTEST_ATTACK\n{head}MEMBER:{pair}-H\nYou are {hostile}. Attack this draft line by line, then "
            "write the final: the draft with every fix you can make, same JSON shape.\n\n" + (LOOP_READ if arm == "loop" else "") +
            f"THE DRAFT:\n{json.dumps(draft, ensure_ascii=False)}\n\n{brief}\n\nTHE RULES THE FINAL MUST KEEP:\n{base}\n\n"
            'Return JSON {"attacks": ["..."], "final": {...the script JSON...}}',
            system="You attack a script and return JSON.", timeout_sec=300)
        final = _draft_from(res)
        attacks = [str(a) for a in (res.get("attacks") or [])] if isinstance(res, dict) else []
    except Exception as exc:
        _pair_state(ledger, cid, pair, state="out", reason=f"MODEL_FAILED:{str(exc)[:200]}")
        _ev(ledger, cid, "out", pair=pair, reason=str(exc)[:200])
        return None
    _write(folder, f"{pair}-final.json", final)
    _ev(ledger, cid, "attack", pair=pair, attacks=attacks[:8])
    chk = _check(final, slot, pack, ch, ch_name, ledger, runner, head=head, ending_arm=arm)
    repaired = False
    if chk["blocking"]:
        _pair_state(ledger, cid, pair, state="repairing", attacks=attacks, problems=chk["blocking"])
        _ev(ledger, cid, "check", pair=pair, blocking=chk["blocking"], advice=chk["advice"])
        try:
            final = _draft_from(runner.complete_json(
                f"STAGE:CONTEST_REPAIR\n{head}MEMBER:{pair}-H\nThe automatic check refuses your final for these "
                f"reasons. Fix only these and keep the rest:\n- " + "\n- ".join(chk["blocking"]) +
                f"\n\nYOUR FINAL:\n{json.dumps(final, ensure_ascii=False)}\n\nTHE RULES:\n{base}\n\n"
                'Return JSON {"final": {...the script JSON...}}', system="You repair a script and return JSON.", timeout_sec=300))
            repaired = True
            _write(folder, f"{pair}-final.json", final)
            chk = _check(final, slot, pack, ch, ch_name, ledger, runner, head=head, ending_arm=arm)
        except Exception as exc:
            chk["blocking"] = chk["blocking"] + [f"REPAIR_FAILED:{str(exc)[:200]}"]
    _write(folder, f"{pair}-check.json", {**chk, "repaired": repaired, "attacks": attacks, "slot": slot})
    _write(folder, f"{pair}-current.json", {**chk, "slot": slot, "version": 0})
    if chk["blocking"]:
        reason = "; ".join(chk["blocking"])[:600]
        _pair_state(ledger, cid, pair, state="out", reason=reason, attacks=attacks, advice=chk["advice"],
                    title=chk["doc"].get("title", ""))
        _ev(ledger, cid, "out", pair=pair, reason=reason)
        return chk  # refused, but written: it competes only when no script passed (run_contest)
    _pair_state(ledger, cid, pair, state="valid", attacks=attacks, advice=chk["advice"], repaired=repaired,
                est_sec=chk["est_sec"], title=chk["doc"].get("title", ""))
    _ev(ledger, cid, "check", pair=pair, blocking=[], advice=chk["advice"])
    return chk


# ---------------------------------------------------------------- scoring

def spoken(doc: dict) -> str:
    beats = "\n".join(f"  ({i + 1}) [{b.get('role')}] {writer._strip_q_markup(b.get('text'))}" for i, b in enumerate(doc["beats"]))
    return f"Title: {writer._strip_q_markup(doc.get('title'))}\nHook text: {writer._strip_q_markup(doc.get('hook_text'))}\n{beats}"


RUBRIC = ("Score each script 1-10 on: hook (first 3 s), window (the 7-15 s window), arc, ear (read aloud), sense "
          "(scale a viewer feels), honesty (proportionate, correct physics), picture (beats real footage can show), "
          "ending; then one overall score, a sentence on its best point and one on its biggest flaw. Judge the "
          "script, not its rules: every number in it is quoted from its source by law.")


def _score_prompt(stage: str, voter: str | None, persona: str, entries: list[tuple[str, dict]], arm: str | None = None) -> str:
    blocks = "\n\n".join(f"=== SCRIPT {L} ===\n{spoken(c['doc'])}\nADVICE: {'; '.join(c['advice']) or 'none'}" for L, c in entries)
    who = f"VOTER:{voter}\n" if voter else ""
    keys = ", ".join(f'"{k}": 7' for k in CRITERIA)
    loop = ("These are LOOP Shorts: score 'ending' by reading the last line and line 1 aloud as one sentence.\n\n"
            if arm == "loop" else "")
    return (f"STAGE:{stage}\n{who}You are {persona}, judging Shorts scripts blind. {RUBRIC}\n\n{loop}{blocks}\n\n"
            f'Return JSON {{"scores": [{{"letter": "A", {keys}, "overall": 7, "strongest": "...", "flaw": "..."}}]}}')


def _parse_scores(res: Any, shown: set[str]) -> tuple[dict[str, dict], list[str]]:
    good, bad = {}, []
    for s in (res.get("scores") if isinstance(res, dict) else None) or []:
        L = str((s or {}).get("letter", "")).strip().upper()
        try:
            overall = float(s.get("overall"))
        except (TypeError, ValueError, AttributeError):
            bad.append(f"{L or '?'}: no overall score"); continue
        if L not in shown or L in good:
            bad.append(f"{L or '?'}: not a script on this ballot"); continue
        if not 1 <= overall <= 10:
            bad.append(f"{L}: overall {overall} outside 1-10"); continue
        good[L] = {**{k: s.get(k) for k in (*CRITERIA, "strongest", "flaw")}, "overall": overall}
    missing = shown - set(good)
    bad += [f"{L}: missing" for L in sorted(missing)]
    return good, bad


def tally(ballots: list[dict], lead: dict[str, float] | None = None) -> dict:
    """Pair score = mean of its members; script score = mean of the pairs that scored it (the procedure's tally).
    all_mean adds the lead as one more judge. Winner: highest peer mean, a tie goes to the lead."""
    lead = lead or {}
    letters = sorted({L for b in ballots for L in b["scores"]} | set(lead))
    out = {}
    for L in letters:
        by_pair: dict[str, list[float]] = {}
        voters = []
        for b in ballots:
            if L in b["scores"]:
                by_pair.setdefault(b["pair"], []).append(float(b["scores"][L]))
                voters.append(b["voter"])
        pair_means = {p: mean(v) for p, v in by_pair.items()}
        peer = mean(pair_means.values()) if pair_means else None
        judges = list(pair_means.values()) + ([float(lead[L])] if L in lead else [])
        out[L] = {"peer_mean": peer, "lead": lead.get(L), "all_mean": mean(judges) if judges else None,
                  "by_pair": pair_means, "voters": voters}
    ranked = sorted(letters, key=lambda L: (-(out[L]["peer_mean"] or 0), -(out[L]["lead"] or 0), L))
    return {"scripts": out, "winner": ranked[0] if ranked else "", "ranked": ranked}


# ---------------------------------------------------------------- the run

def start(ledger: Ledger, *, card_id: str | None, topic: str | None, ending_arm: str | None = None,
          ending_override: bool = False) -> str:
    """Create the contest row (status running) so the board can show it at once. `ending_arm` (loop-ending
    experiment): the caller chose it with ending.choose_arm; None writes today's closed ending."""
    ensure(ledger)
    card = hound_store.get_card(ledger, card_id) if card_id else None
    if card_id and not card:
        raise ContestError(f"no card {card_id}")
    topic = topic or (card or {}).get("topic") or ""
    if not topic:
        raise ContestError("a contest needs a card or a topic")
    cid = f"ct-{utc_now()[:19].replace(':', '').replace('-', '')}-{uuid.uuid4().hex[:6]}"
    with ledger.connect() as con:
        con.execute("INSERT INTO contests(contest_id, ts, card_id, topic, status, payload_json) VALUES (?,?,?,?,?,?)",
                    (cid, utc_now(), card_id or "", topic, "running", json.dumps({"pairs": {p: {"state": "waiting"} for p in PAIRS},
                                "ending_arm": ending_arm if ending_arm in ending.ARMS else None,
                                "ending_override": bool(ending_override)})))
    _ev(ledger, cid, "start", topic=topic, card_id=card_id or "")
    return cid


def run_contest(ledger: Ledger, runner, *, ch_name: str = "mode_b", card_id: str | None = None, topic: str | None = None,
                operator_ideas: str = "", status: Callable[[str], None] | None = None, pack: writer.FactPack | None = None,
                out_root: Path | None = None, contest_id: str | None = None, workers: int = 5,
                ending_arm: str | None = None) -> str:
    cid = contest_id or start(ledger, card_id=card_id, topic=topic, ending_arm=ending_arm)
    c = load(ledger, cid)
    arm = c.get("ending_arm")
    card = hound_store.get_card(ledger, c["card_id"]) if c["card_id"] else None
    folder = Path(out_root or DATA / "contests") / cid
    folder.mkdir(parents=True, exist_ok=True)
    _save(ledger, cid, payload={"folder": str(folder), "ideas": operator_ideas})
    say = status or (lambda s: None)
    ch = channel(ch_name)
    runner = _Stoppable(runner, ledger, cid)

    def stop_point() -> None:
        if _stop_requested(ledger, cid):
            raise ContestStopped()

    try:
        if pack is None:
            say("facts")
            pack = _fact_pack(ledger, runner, c["topic"], card, ch, ch_name)
        brief = build_brief(pack, card, (_card_notes(ledger, c["card_id"]) if card else [])
                            + ask_studio.writer_notes(ledger, ch_name), operator_ideas)
        _write(folder, "brief.md", brief)
        _write(folder, "pack.json", {"topic_key": pack.topic_key, "topic_query": pack.topic_query, "pillar_id": pack.pillar_id,
                                     "visual_mode": pack.visual_mode, "footage_query": pack.footage_query,
                                     "facts": [{"id": f.id, "layer": f.layer, "quote": f.quote, "source_url": f.source_url,
                                                "clauses": list(f.clauses)} for f in pack.facts]})
        _ev(ledger, cid, "brief", facts=len(pack.facts), topic_key=pack.topic_key)
        triad = blueprints.select_tournament_triad(ledger, ch_name, format_hint=pack.visual_mode, count=len(PAIRS))
        slots = [ending.fit_slot(triad[i % len(triad)], arm) for i in range(len(PAIRS))]
        say("pairs")
        with ThreadPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(lambda i: _run_pair(ledger, runner, cid, folder, PAIRS[i], slots[i], i, pack, brief, ch, ch_name, arm),
                                  range(len(PAIRS))))
        stop_point()
        written = {PAIRS[i]: r for i, r in enumerate(results) if r}
        valid = {p: r for p, r in written.items() if not r["blocking"]}
        # operator 2026-12-18: when no script passed, the refused ones are scored and the three best wait for a choice
        rescue = not valid
        valid = valid or written
        if not valid:
            note = f"no script was written ({len(PAIRS)} of {len(PAIRS)} pairs failed)"
            _save(ledger, cid, status="awaiting_operator", payload={"note": note})
            _ev(ledger, cid, "awaiting", note=note)
            return cid
        order = random.sample(sorted(valid), len(valid))
        letters = {chr(65 + i): p for i, p in enumerate(order)}
        _write(folder, "letters.json", letters)
        entries = {L: valid[p] for L, p in letters.items()}
        say("ballots")

        def vote(member: tuple[str, str]) -> dict | None:
            voter, pair = member
            shown = [(L, entries[L]) for L in sorted(entries) if letters[L] != pair]
            if not shown:
                return None
            persona = PERSONAS[pair][0 if voter.endswith("-S") else 1]
            try:
                res = runner.complete_json(_score_prompt("CONTEST_BALLOT", voter, persona, shown, arm),
                                           system="You score scripts and return JSON.", timeout_sec=300)
            except Exception as exc:
                _ev(ledger, cid, "ballot_problem", voter=voter, problems=[f"MODEL_FAILED:{str(exc)[:200]}"])
                return None
            good, bad = _parse_scores(res, {L for L, _ in shown})
            _write(folder, f"ballot-{voter}.json", {"voter": voter, "pair": pair, "scores": good, "problems": bad})
            if bad:
                _ev(ledger, cid, "ballot_problem", voter=voter, problems=bad)
            if not good:
                return None
            _ev(ledger, cid, "ballot", voter=voter, scores={L: s["overall"] for L, s in good.items()})
            return {"voter": voter, "pair": pair, "scores": {L: s["overall"] for L, s in good.items()}, "detail": good}

        with ThreadPoolExecutor(max_workers=workers) as ex:
            ballots = [b for b in ex.map(vote, MEMBERS) if b]
        stop_point()
        say("lead")
        lead: dict[str, float] = {}
        try:
            res = runner.complete_json(_score_prompt("CONTEST_LEAD", None, "the lead judge of a Shorts channel",
                                                     sorted(entries.items()), arm),
                                       system="You score scripts and return JSON.", timeout_sec=300)
            good, bad = _parse_scores(res, set(entries))
            _write(folder, "lead.json", {"scores": good, "problems": bad})
            lead = {L: s["overall"] for L, s in good.items()}
        except Exception as exc:
            _write(folder, "lead.json", {"scores": {}, "problems": [f"MODEL_FAILED:{str(exc)[:200]}"]})
        stop_point()
        result = tally(ballots, lead)
        _write(folder, "tally.json", result)
        _save(ledger, cid, status="awaiting_operator", winner=result["winner"],
              payload={"letters": letters, "tally": result, "note": "", "rescue": rescue,
                       "top": result["ranked"][:3] if rescue else []})
        _ev(ledger, cid, "tally", winner=result["winner"],
            peer={L: round(s["peer_mean"] or 0, 2) for L, s in result["scripts"].items()})
        _ev(ledger, cid, "awaiting", winner=result["winner"])
    except ContestStopped:
        _save(ledger, cid, status="stopped", payload={"note": "stopped by the operator"})
        _ev(ledger, cid, "stopped")
    except Exception as exc:
        _save(ledger, cid, status="failed", payload={"note": str(exc)[:600]})
        _ev(ledger, cid, "failed", error=str(exc)[:600])
    return cid


# ---------------------------------------------------------------- the operator

ACTIONS = ("accept", "accept_all", "edit", "send_back", "reject")


def _load_pack(ledger: Ledger, folder: Path, domains: dict) -> writer.FactPack:
    d = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
    facts = [writer.FactQuote(f["id"], f["layer"], f["quote"], f["source_url"], tuple(f.get("clauses") or ())) for f in d["facts"]]
    pages = {}
    for url in {f.source_url for f in facts}:
        pages[url] = sources.fetch_page(ledger, url, allowed_domains=domains)  # reuses the stored snapshot
    return writer.FactPack(d["topic_key"], d["topic_query"], d["pillar_id"], d["visual_mode"], d["footage_query"], facts, pages)


def _save_version(folder: Path, pair: str, cur: dict, chk: dict) -> dict:
    new = {**chk, "slot": cur["slot"], "version": int(cur.get("version", 0)) + 1}
    _write(folder, f"{pair}-v{new['version']}.json", new)
    _write(folder, f"{pair}-current.json", new)
    return new


PLAIN = (("CLAIM", "има твърдение, което източникът не потвърждава"), ("FREE_", "има число или име без източник"),
         ("NARRATION_LENGTH", "излиза по-дълъг или по-къс от целта"), ("HOOK_TOO_TALL", "куката не се събира на екрана"),
         ("ASK_TOO_TALL", "въпросът към зрителя не се събира на екрана"),
         ("LOOP_", "краят не се връща гладко към началото"), ("TIME_WORD", "думата за време стои до грешно число"),
         ("MODEL_FAILED", "моделът не отговори"), ("REPAIR_FAILED", "поправката не се получи"))


def plain(problem: str) -> str:
    """A refusal as the operator reads it: one Bulgarian line, no code (operator 2026-12-18)."""
    code = str(problem).split(":", 1)[0]
    return next((text for prefix, text in PLAIN if code.startswith(prefix)), "има нужда от поправка")


def _repair(ledger, runner, c: dict, pair: str, cur: dict, pack, ch, ch_name: str, instruction: str, *,
            claims_block: bool) -> dict:
    """One repair call on a pair's current script, then the check again (not re-scored)."""
    base = _strip_stage(writer._writer_prompt(pack, cur["slot"], PAIRS.index(pair), [], budget=writer.word_budget_for(
        ch, ch_name, cur["slot"]["roles_template"], pack), hook_chars=writer.hook_chars_for(ch),
        ending_arm=c.get("ending_arm")))
    try:
        final = _draft_from(runner.complete_json(
            f"STAGE:CONTEST_REPAIR\nPAIR:{pair}\nMEMBER:{pair}-H\n{instruction}\n\nYOUR SCRIPT:\n"
            f"{json.dumps(cur['doc'], ensure_ascii=False)}\n\nTHE RULES:\n{base}\n\n"
            'Return JSON {"final": {...the script JSON...}}', system="You repair a script and return JSON.", timeout_sec=300))
    except Exception as exc:
        raise ContestError(f"Поправката не се получи: моделът не отговори ({str(exc)[:120]})") from exc
    return _check(final, cur["slot"], pack, ch, ch_name, ledger, runner, head=f"PAIR:{pair}\n",
                  claims_block=claims_block, ending_arm=c.get("ending_arm"))


def _accept_one(ledger, runner, c: dict, letter: str, ch, ch_name: str, scripts_dir: Path | None) -> Path:
    """One script of the contest written to the scripts folder. A refused one is repaired first (operator 2026-12-18);
    still refused, a ContestError in plain words."""
    folder, pair = Path(c["folder"]), c["letters"][letter]
    cur = json.loads((folder / f"{pair}-current.json").read_text(encoding="utf-8"))
    if cur["blocking"]:
        chk = _repair(ledger, runner, c, pair, cur, _load_pack(ledger, folder, ch.source_domains), ch, ch_name,
                      "The automatic check refuses your script for these reasons. Fix only these and keep the "
                      "rest:\n- " + "\n- ".join(cur["blocking"]), claims_block=True)
        cur = _save_version(folder, pair, cur, chk)
        _pair_state(ledger, c["contest_id"], pair, blocking=cur["blocking"], advice=cur["advice"], version=cur["version"])
        if cur["blocking"]:
            raise ContestError("Не успях да го поправя: " + "; ".join(dict.fromkeys(map(plain, cur["blocking"])))
                               + ". Избери друг.")
    doc = cur["doc"]
    target_dir = Path(scripts_dir or DATA / "scripts") / ch_name
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{utc_now()[:10]}-{doc['topic_key']}.json"
    n = 2
    while path.exists():
        path, n = target_dir / f"{utc_now()[:10]}-{doc['topic_key']}-{n}.json", n + 1
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def act(ledger: Ledger, runner, contest_id: str, action: str, *, letter: str | None = None, beat: int | None = None,
        text: str = "", note: str = "", ch_name: str = "mode_b", scripts_dir: Path | None = None) -> dict:
    """The operator's decision on a contest that waits for them. Every action is an operator_decisions row."""
    if action not in ACTIONS:
        raise ContestError(f"unknown action {action!r}")
    c = load(ledger, contest_id)
    if c["status"] != "awaiting_operator":
        raise ContestError(f"contest is {c['status']}, not waiting for the operator")
    folder, ch = Path(c["folder"]), channel(ch_name)
    out: dict[str, Any] = {"contest_id": contest_id, "action": action}
    if action == "reject":
        _save(ledger, contest_id, status="rejected")
        if c["card_id"]:
            hound_store.set_status(ledger, c["card_id"], "reserve", note="contest rejected")
    elif action == "accept_all":  # operator 2026-12-19: the three best all go on; each one that cannot be repaired is named
        sc = c["tally"].get("scripts") or {}  # contests from before "ranked" was kept: rank by the peer mean again
        order = c.get("top") or c["tally"].get("ranked") or sorted(c["letters"], key=lambda L: (-((sc.get(L) or {}).get("peer_mean") or 0), L))
        order = [L for L in order if L in c["letters"]][:3]
        accepted, failed = [], {}
        for L in order:
            try:
                accepted.append((L, str(_accept_one(ledger, runner, c, L, ch, ch_name, scripts_dir))))
            except ContestError as exc:
                failed[L] = str(exc)
        if not accepted:
            raise ContestError("Нито един не се поправи: " + " ".join(f"{L}: {m}" for L, m in failed.items()))
        _save(ledger, contest_id, status="accepted", winner=accepted[0][0], script_path=accepted[0][1],
              payload={"scripts_accepted": [p for _, p in accepted], "failed_to_accept": failed})
        if c["card_id"]:
            hound_store.set_status(ledger, c["card_id"], "used", note=f"contest {contest_id} scripts {''.join(L for L, _ in accepted)}")
        out.update(accepted=accepted, failed=failed)
    else:
        pair = c["letters"].get(str(letter or "").upper())
        if not pair:
            raise ContestError(f"no script {letter!r} in this contest")
        letter = str(letter).upper()
        cur = json.loads((folder / f"{pair}-current.json").read_text(encoding="utf-8"))
        if action == "accept":
            path = _accept_one(ledger, runner, c, letter, ch, ch_name, scripts_dir)
            _save(ledger, contest_id, status="accepted", winner=letter, script_path=str(path))
            if c["card_id"]:
                hound_store.set_status(ledger, c["card_id"], "used", note=f"contest {contest_id} script {letter}")
            out.update(letter=letter, script_path=str(path))
        else:
            pack = _load_pack(ledger, folder, ch.source_domains)
            if action == "edit":
                doc = json.loads(json.dumps(cur["doc"]))
                if not beat or not 1 <= int(beat) <= len(doc["beats"]) or not text.strip():
                    raise ContestError("an edit needs a beat number in the script and its new text")
                doc["beats"][int(beat) - 1]["text"] = text.strip()
                _s, blocking, advice, est, _score = writer.check_candidate(doc, ch_name=ch_name, ch=ch, ledger=ledger,
                                                                           pages=pack.pages, allow_repeat_cast=True)
                fc = _fact_check(runner, ending.doc_with_seam(doc), pack, f"PAIR:{pair}\n")
                sj = _seam_check(runner, doc, pack, f"PAIR:{pair}\n")
                chk = {"doc": doc, "blocking": blocking, "advice": advice, "warnings": fc["problems"] + sj["problems"],
                       "est_sec": est, "fact_check": {k: fc[k] for k in ("ran", "claims", "dropped", "cleared", "error")},
                       "seam": sj}
            else:  # send_back: one repair call with the operator's note, re-checked, not re-scored
                chk = _repair(ledger, runner, c, pair, cur, pack, ch, ch_name, "The operator sends your script back with "
                              f"this note. Follow it and keep everything else:\n{note}", claims_block=False)
            new = _save_version(folder, pair, cur, chk)
            _pair_state(ledger, contest_id, pair, blocking=new["blocking"], advice=new["advice"], version=new["version"],
                        title=(new["doc"] or {}).get("title", ""))
            out.update(letter=letter, blocking=new["blocking"], advice=new["advice"], warnings=new.get("warnings", []),
                       version=new["version"])
    detail = " ".join(x for x in (letter or "", f"beat {beat}" if beat else "", text or note) if x)
    hound_store.decide(ledger, "contest", contest_id, action, detail)
    _ev(ledger, contest_id, action, **{k: v for k, v in out.items() if k != "contest_id"})
    return out
