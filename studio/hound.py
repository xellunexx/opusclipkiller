"""The hound: reads the radar's 24 sources like a science journalist and turns stories into topic cards.

Every card says why it would spread, proves it with a sentence of the article, and carries one fact that code
checks verbatim on a primary page. Nothing is dropped for taste, length or missing footage: those are notes on the
card. The only drops are the hound's own editor pass over the headlines, and each drop is recorded with its reason.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from . import hound_store, radar, sources
from .ledger import Ledger

LEVERS = ("curiosity_gap", "self_relevance", "prediction_error", "threat", "open_task", "human_scale",
          "isolation", "awe", "share_value", "strong_end")
MAX_SENTENCES = 80
ARTICLE_CHARS = 5000

SNIFF_SYSTEM = (
    "You are the hound of a faceless space Shorts channel: a science journalist, detective and opportunist rolled "
    "into one. You smell what would make a viewer stop scrolling and send it to a friend. You are curious and "
    "associative: you may bend a story toward a kind of video (a ladder, a flight path, a listen moment, a "
    "comparison, a series). Length is not your concern: propose a series if the story needs it. Never invent a "
    "fact: every claim you rely on must be in the article or the numbered sentences. Return strictly valid JSON only."
)
SNIFF_KEYS = ("topic", "angle", "pull", "pull_evidence", "first_line", "scale", "fact_sid", "risks", "score", "score_why")


class HoundError(RuntimeError):
    pass


TRIAGE_MAX = 200


def triage(runner, items: list[radar.RadarItem], *, read_first_max: int = 20) -> tuple[list[int], dict[int, str]]:
    """The hound's editor pass over the headlines: what to read first, and what is not a story at all (with why).
    Returns (0-based indexes to read first, {0-based index: drop reason}). Anything not dropped stays readable."""
    listing = "\n".join(f"I{i}: [{it.source_label}] {it.title} — {it.summary[:160]}" for i, it in enumerate(items, 1))
    raw = runner.complete_json(f"""TRIAGE. These are today's headlines from observatories and the science press:
{listing}

1. Drop only what is not a story about space, astronomy or physics of the cosmos that a viewer could care about:
   admin and conference notices, award or art contests, welcome posts, and science that is not about space.
   Give each drop a short reason. When in doubt, keep it.
2. Pick up to {read_first_max} to read first, the ones most likely to stop a scroll, best first.
Return JSON: {{"read_first": ["I-ids"], "drop": [{{"id": "I-id", "reason": "..."}}]}}""", system=SNIFF_SYSTEM)
    if not isinstance(raw, dict) or not isinstance(raw.get("drop"), list) or not isinstance(raw.get("read_first"), list):
        raise HoundError(f"triage answer has no read_first/drop lists: {str(raw)[:200]}")

    def idx(v) -> int | None:
        m = re.fullmatch(r"I(\d+)", str(v).strip().upper())
        return int(m.group(1)) - 1 if m and 1 <= int(m.group(1)) <= len(items) else None

    drops = {i: str(d.get("reason") or "not a story")[:200]
             for d in raw["drop"] if isinstance(d, dict) and (i := idx(d.get("id"))) is not None}
    first = [i for v in raw["read_first"] if (i := idx(v)) is not None and i not in drops]
    return list(dict.fromkeys(first)), drops


CLAUDE_MODELS = {"CONTEST_BALLOT": "claude-haiku-5-5", "CONTEST_ATTACK": "claude-opus-5-5",
                 "CONTEST_REPAIR": "claude-opus-5-5", "CONTEST_LEAD": "claude-opus-5-5"}
CLAUDE_DEFAULT = "claude-sonnet-5-5"
COUNCIL_PAUSE_SEC = 3600  # out of council credit: Claude for an hour, then the council is tried again


class ClaudeStageRunner:
    """`claude -p`, the model picked by the prompt's STAGE line (operator 2026-12-18: "haiku/opus/sonnet 5.5"):
    many short ballots on Haiku, the attack, repair and lead judge on Opus, the rest on Sonnet."""

    def __init__(self, make: Callable[[str], Any] | None = None):
        from .writer import ClaudeCliRunner
        self.make = make or (lambda model: ClaudeCliRunner(provider="claude", model=model))
        self.runners: dict[str, Any] = {}

    def complete_json(self, prompt: str, *, system: str = "", timeout_sec: float = 180.0) -> dict:
        stage = re.search(r"^STAGE:(\w+)", prompt, re.M)
        model = CLAUDE_MODELS.get(stage[1] if stage else "", CLAUDE_DEFAULT)
        if model not in self.runners:
            self.runners[model] = self.make(model)
        return self.runners[model].complete_json(prompt, system=system, timeout_sec=timeout_sec)


def default_runner():
    """The writer's model path: the council if it has quota, else Claude (`ClaudeStageRunner`). A council call that
    runs out of credit mid-run moves every call to Claude for COUNCIL_PAUSE_SEC (2026-12-18: three contest pairs died
    on "credits balance is too low" because the council's own fallback spends the same credit)."""
    from . import council as council_mod
    from .writer import WriterError

    try:
        orch = council_mod.CouncilOrchestrator()
        if not orch.plan.get("exhausted"):
            class _Council:
                claude_until = 0.0
                claude = None

                def complete_json(self, prompt: str, *, system: str = "", timeout_sec: float = 180.0) -> dict:
                    if time.time() >= self.claude_until:
                        m, eff = orch.plan["miner"]
                        try:
                            return orch.call_with_failover(prompt, system=system, model=m, effort=eff, timeout_sec=timeout_sec)
                        except WriterError as exc:
                            if "QUOTA_ERROR" not in str(exc):
                                raise
                            self.claude_until = time.time() + COUNCIL_PAUSE_SEC
                    self.claude = self.claude or ClaudeStageRunner()
                    return self.claude.complete_json(prompt, system=system, timeout_sec=timeout_sec)
            return _Council()
    except (WriterError, OSError, KeyError):
        pass
    if shutil.which("claude") or (Path.home() / ".local" / "bin" / "claude.exe").is_file():
        return ClaudeStageRunner()
    raise HoundError("no model available: the council is out of quota and `claude` is not installed")


def _numbered(page: sources.Page | None) -> list[str]:
    if page is None:
        return []
    out: list[str] = []
    for b in page.blocks:
        out.extend(s for s in b.sentences if 3 <= len(s.split()) <= 80)
    return out[:MAX_SENTENCES]


def _sniff_prompt(title: str, summary: str, article_text: str, sentences: list[str], primary_url: str) -> str:
    listed = "\n".join(f"S{i}: {s}" for i, s in enumerate(sentences, 1)) or "(no primary page could be read)"
    return f"""STORY: {title}
FEED SUMMARY: {summary}
ARTICLE TEXT (may be cut): {article_text[:ARTICLE_CHARS]}

NUMBERED SENTENCES FROM THE PRIMARY PAGE {primary_url or '(none)'}:
{listed}

LEVERS you may name (closed list): {", ".join(LEVERS)}

Return JSON with exactly these keys:
{{"topic": "2-6 word topic a writer can search NASA for",
 "angle": "the story the way a viewer would retell it, one sentence",
 "pull": ["lever names from the list that make it spread"],
 "pull_evidence": "the sentence of the article or a numbered sentence that proves the pull, copied",
 "first_line": "the first spoken line of the Short",
 "scale": "a familiar comparison, with no number that is not in the text",
 "fact_sid": "the S-number of the one sentence the Short rests on, or null if none fits",
 "risks": ["hype, unconfirmed, preprint, needs care ..."],
 "format_idea": "optional: ladder, flight path, listen moment, comparison, series ...",
 "footage_query": "2-3 plain words to search NASA's image and video library for pictures of it",
 "parts": [{{"n": 1, "covers": "what part 1 covers"}}],
 "score": 1-10,
 "score_why": "why this score, one sentence"}}"""


def _card_from_model(raw: Any, sentences: list[str]) -> dict:
    if not isinstance(raw, dict) or any(k not in raw for k in SNIFF_KEYS):
        missing = [k for k in SNIFF_KEYS if not isinstance(raw, dict) or k not in raw]
        raise HoundError(f"model card is missing {missing}")
    try:
        score = max(1.0, min(10.0, float(raw["score"])))
    except (TypeError, ValueError) as exc:
        raise HoundError(f"score is not a number: {raw['score']!r}") from exc
    parts = [p for p in (raw.get("parts") or []) if isinstance(p, dict) and p.get("covers")] or [{"n": 1, "covers": str(raw["angle"])}]
    sid = str(raw.get("fact_sid") or "").strip().upper()
    idx = int(sid[1:]) if re.fullmatch(r"S\d+", sid) else 0
    return {
        "topic": str(raw["topic"]).strip(), "angle": str(raw["angle"]).strip(),
        "pull": [p for p in (raw.get("pull") or []) if p in LEVERS], "pull_evidence": str(raw["pull_evidence"]),
        "first_line": str(raw["first_line"]), "scale": str(raw["scale"]),
        "risks": [str(r) for r in (raw.get("risks") or [])], "format_idea": str(raw.get("format_idea") or ""),
        "parts": parts, "score": score, "score_why": str(raw["score_why"]),
        "footage_query": str(raw.get("footage_query") or "").strip(),
        "_sentence": sentences[idx - 1] if 1 <= idx <= len(sentences) else None,
    }


def _verify(card: dict, page: sources.Page | None) -> dict:
    sentence = card.pop("_sentence")
    ok = bool(sentence and page and sources.find_quote(page.blocks, sentence))
    card["fact"] = {"quote": sentence or "", "url": page.final_url if page else "", "verified": ok}
    if not ok:
        card.setdefault("advice", []).append("no verified fact yet: the writer must find one on a primary page")
    return card


def _primary_page(item: radar.RadarItem, http_get, page_fetch, ledger, domains) -> tuple[sources.Page | None, str, list[str]]:
    """Returns (primary page or None, article text, primary urls tried)."""
    article_text = item.summary
    primaries = list(item.primary_urls)
    try:
        art = http_get(item.url)
        article_text = radar._clean_html_text(re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", art)) or item.summary
        if not primaries:
            primaries = radar.extract_primary_urls_from_html(art, domains)
    except Exception:
        pass
    for url in primaries[:3]:
        try:
            return page_fetch(ledger, url), article_text, primaries
        except Exception:
            continue
    return None, article_text, primaries


def _poll(feeds, http_get, ledger) -> list[radar.RadarItem]:
    per_source: list[list[radar.RadarItem]] = []
    for src in feeds:
        try:
            per_source.append(radar.parse_feed_xml(http_get(src.url), src, keep_all=True))
        except Exception as exc:
            hound_store.event(ledger, "hound", "skip", src.url, reason=f"{src.label}: {type(exc).__name__}: {exc}"[:300])
    return [it for s in per_source for it in s]


def parse_published(raw: Any):
    """A feed's date (RFC 822 or ISO) as an aware datetime, or None when it has none or it cannot be read."""
    from datetime import datetime, timezone
    from email.utils import parsedate_to_datetime

    raw = str(raw or "").strip()
    for parse in (parsedate_to_datetime, lambda x: datetime.fromisoformat(x.replace("Z", "+00:00"))):
        try:
            d = parse(raw)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError, IndexError):
            continue
    return None


def newest_first(items: list[radar.RadarItem]) -> list[radar.RadarItem]:
    """Each source's freshest story first (undated last, in feed order), then the sources take turns, so one busy
    feed cannot fill a run."""
    def ts(it: radar.RadarItem) -> float:
        d = parse_published(it.published)
        return d.timestamp() if d else float("-inf")

    groups: dict[str, list[radar.RadarItem]] = {}
    for it in items:
        groups.setdefault(it.source_id, []).append(it)
    ordered = [sorted(g, key=ts, reverse=True) for g in groups.values()]
    return [g[i] for i in range(max(map(len, ordered), default=0)) for g in ordered if i < len(g)]


def _seen_urls(ledger: Ledger) -> set[str]:
    return {s.get("url") for group in hound_store.cards(ledger).values() for c in group for s in (c.get("sources") or [])}


def run(ledger: Ledger, runner, *, feeds=radar.RADAR_FEEDS, domains: dict | None = None, http_get=None,
        page_fetch: Callable | None = None, footage_count_fn: Callable[[str], int] | None = None,
        cover_fn: Callable[[str, str], dict | None] | None = None, max_articles: int = 20, workers: int = 3,
        status: dict | None = None) -> dict:
    """One hound run: poll, triage, read, sniff, verify and enrich, then one combining pass. Returns the counts."""
    hound_store.ensure(ledger)
    domains = domains or radar.PRIMARY_OBSERVATORY_DOMAINS
    http_get = http_get or _http_get
    page_fetch = page_fetch or (lambda led, url: sources.fetch_page(led, url, allowed_domains=domains))
    footage_count_fn = footage_count_fn or _footage_count
    st = status if status is not None else {}
    counts = {"read": 0, "dropped": 0, "carded": 0, "combos": 0, "errors": 0}
    st.update(running=True, started=time.time(), now="polling the feeds", counts=counts)
    hound_store.event(ledger, "hound", "start", feeds=len(feeds), max_articles=max_articles)

    lock = threading.Lock()

    def bump(key: str) -> None:
        with lock:
            counts[key] += 1

    seen, titles, cands = _seen_urls(ledger) | hound_store.event_refs(ledger, "drop"), set(), []
    for item in _poll(feeds, http_get, ledger):
        key = re.sub(r"[^a-z0-9]+", " ", item.title.lower()).strip()
        if key and key not in titles and item.url not in seen:
            titles.add(key)
            cands.append(item)
    cands = newest_first(cands)
    st["now"] = f"reading {min(len(cands), TRIAGE_MAX)} of {len(cands)} new headlines like an editor"
    first, drops = [], {}
    try:
        if cands:
            first, drops = triage(runner, cands[:TRIAGE_MAX], read_first_max=max_articles)
    except Exception as exc:  # a failed triage drops nothing: every story stays readable
        bump("errors")
        hound_store.event(ledger, "hound", "error", "triage",
                          reason=f"triage failed, keeping every story: {type(exc).__name__}: {exc}"[:400])
    for i, reason in drops.items():
        bump("dropped")
        it = cands[i]
        hound_store.event(ledger, "hound", "drop", it.url, title=it.title, feed=it.source_label, reason=reason)
    order = first + [i for i in range(len(cands)) if i not in drops and i not in first]
    todo = [cands[i] for i in order[:max_articles]]
    if order[max_articles:]:  # one line, not one event each: they stay for the next run
        rest = [cands[i] for i in order[max_articles:]]
        hound_store.event(ledger, "hound", "later", "", count=len(rest), titles=[r.title for r in rest[:10]],
                          reason=f"{len(rest)} stories not read this run; they stay for the next one")

    def sniff_one(item: radar.RadarItem) -> dict | None:
        st["now"] = f"reading: {item.title}"
        hound_store.event(ledger, "hound", "read", item.url, title=item.title, feed=item.source_label)
        bump("read")
        page, article_text, primaries = _primary_page(item, http_get, page_fetch, ledger, domains)
        sentences = _numbered(page)
        try:
            raw = runner.complete_json(_sniff_prompt(item.title, item.summary, article_text, sentences,
                                                     page.final_url if page else ""), system=SNIFF_SYSTEM)
            card = _verify(_card_from_model(raw, sentences), page)
        except Exception as exc:
            bump("errors")
            hound_store.event(ledger, "hound", "error", item.url, title=item.title, reason=f"{type(exc).__name__}: {exc}"[:400])
            return None
        card.update(kind="hound", sources=[{"title": item.title, "url": item.url, "feed": item.source_label}],
                    primary_urls=primaries, published=item.published, ras_score=round(float(item.ras_score or 0), 1))
        card["footage_query"] = card["footage_query"] or item.footage_query or card["topic"]
        card["footage_count"] = _safe(footage_count_fn, card["footage_query"], default=None)  # information only
        cov = _safe(cover_fn, item.title, item.summary, default=None)
        if cov:
            card.setdefault("advice", []).append(f"close to video {cov.get('video_id') or ''}: {cov.get('title') or cov}")
        card.setdefault("advice", [])
        cid = hound_store.add_card(ledger, card)
        bump("carded")
        hound_store.event(ledger, "hound", "card", cid, title=item.title, angle=card["angle"], score=card["score"])
        return {**card, "card_id": cid}

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(sniff_one, todo))

    st["now"] = "combining what it found"
    try:
        counts["combos"] = combine(ledger, runner)
    except Exception as exc:
        counts["errors"] += 1
        hound_store.event(ledger, "hound", "error", "combine", reason=f"{type(exc).__name__}: {exc}"[:400])
    hound_store.event(ledger, "hound", "done", **counts, seconds=round(time.time() - st["started"], 1))
    st.update(running=False, now="idle")
    return counts


def combine(ledger: Ledger, runner, *, max_cards: int = 30) -> int:
    """The associative pass: up to 3 new cards that join facts of existing cards. Each fact keeps its own check."""
    pool = [c for c in hound_store.cards(ledger)["reserve"] if c["kind"] != "combo"][:max_cards]
    if len(pool) < 2:
        return 0
    by_id = {c["card_id"]: c for c in pool}
    listing = "\n".join(f"{c['card_id']}: {c['angle']} | fact: {c['fact']['quote']}" for c in pool)
    raw = runner.complete_json(f"""COMBINE. Here are the topic cards the hound has:
{listing}

Take something from here and something from there. Propose up to 3 new Shorts (or series) that join two or more
cards into a story none of them tells alone. Use only the facts listed. Return JSON:
{{"combos": [{{"uses": ["card ids"], "topic": "...", "angle": "...", "pull": ["levers from {', '.join(LEVERS)}"],
 "first_line": "...", "why": "why the join is stronger than each card", "format_idea": "...",
 "parts": [{{"n": 1, "covers": "..."}}], "score": 1-10, "score_why": "..."}}]}}""", system=SNIFF_SYSTEM)
    made = 0
    for c in (raw.get("combos") or [])[:3] if isinstance(raw, dict) else []:
        uses = [u for u in (c.get("uses") or []) if u in by_id]
        if len(uses) < 2 or len(uses) != len(c.get("uses") or []):
            hound_store.event(ledger, "hound", "error", "combine", reason=f"combo cites unknown or too few cards: {c.get('uses')}")
            continue
        try:
            score = max(1.0, min(10.0, float(c.get("score") or 0)))
        except (TypeError, ValueError):
            score = 1.0
        card = {
            "kind": "combo", "topic": str(c.get("topic") or ""), "angle": str(c.get("angle") or ""),
            "pull": [p for p in (c.get("pull") or []) if p in LEVERS], "first_line": str(c.get("first_line") or ""),
            "why": str(c.get("why") or ""), "format_idea": str(c.get("format_idea") or ""),
            "parts": [p for p in (c.get("parts") or []) if isinstance(p, dict)] or [{"n": 1, "covers": str(c.get("angle") or "")}],
            "score": score, "score_why": str(c.get("score_why") or ""), "uses": uses,
            "facts": [{**by_id[u]["fact"], "card_id": u} for u in uses],
            "sources": [s for u in uses for s in by_id[u].get("sources", [])],
            "advice": ([] if all(by_id[u]["fact"]["verified"] for u in uses) else ["one of the joined facts is not verified yet"]),
        }
        card["fact"] = card["facts"][0]
        cid = hound_store.add_card(ledger, card)
        hound_store.event(ledger, "hound", "combo", cid, angle=card["angle"], uses=uses, score=score)
        made += 1
    return made


def dig(ledger: Ledger, runner, card_id: str, *, domains: dict, page_fetch: Callable | None = None,
        discover: Callable | None = None, status: dict | None = None) -> dict:
    """Focus on a chosen card: read more allowlisted pages on its topic and write three more angles, each resting on
    a sentence code checks verbatim."""
    card = hound_store.get_card(ledger, card_id)
    if card is None:
        raise KeyError(card_id)
    st = status if status is not None else {}
    st.update(running=True, now=f"digging: {card['angle']}")
    page_fetch = page_fetch or (lambda led, url: sources.fetch_page(led, url, allowed_domains=domains))
    discover = discover or (lambda q: sources.discover_nasa_pages(q, allowed_domains=domains, max_urls=4))
    hound_store.event(ledger, "hound", "dig", card_id, topic=card["topic"])
    pages = []
    for url in _safe(discover, card["topic"], default=[]) or []:
        try:
            pages.append(page_fetch(ledger, url))
        except Exception as exc:
            hound_store.event(ledger, "hound", "skip", url, reason=f"{type(exc).__name__}: {exc}"[:200])
    sentences, owner = [], []
    for p in pages:
        for s in _numbered(p)[:25]:
            sentences.append(s)
            owner.append(p)
    listed = "\n".join(f"S{i}: {s}" for i, s in enumerate(sentences, 1))
    try:
        raw = runner.complete_json(f"""DIG. The operator chose this card: {card['angle']} (topic: {card['topic']}).
Here are sentences from more primary pages:
{listed or '(none found)'}

Write 3 more angles on it. Each rests on one numbered sentence. Return JSON:
{{"angles": [{{"angle": "...", "first_line": "...", "fact_sid": "S-number", "why": "..."}}]}}""", system=SNIFF_SYSTEM)
    except Exception as exc:
        hound_store.event(ledger, "hound", "error", card_id, reason=f"{type(exc).__name__}: {exc}"[:400])
        st.update(running=False, now="idle")
        return {"angles": []}
    angles = []
    for a in (raw.get("angles") or [])[:3] if isinstance(raw, dict) else []:
        sid = str(a.get("fact_sid") or "").upper()
        idx = int(sid[1:]) if re.fullmatch(r"S\d+", sid) else 0
        ok = 1 <= idx <= len(sentences) and bool(sources.find_quote(owner[idx - 1].blocks, sentences[idx - 1]))
        angles.append({"angle": str(a.get("angle") or ""), "first_line": str(a.get("first_line") or ""),
                       "why": str(a.get("why") or ""),
                       "fact": {"quote": sentences[idx - 1] if ok else "", "url": owner[idx - 1].final_url if ok else "", "verified": ok}})
    dug = {"angles": angles, "pages": [p.final_url for p in pages]}
    hound_store.update_payload(ledger, card_id, dig=dug)
    hound_store.event(ledger, "hound", "dug", card_id, angles=len(angles), pages=len(pages))
    st.update(running=False, now="idle")
    return dug


def operator_idea(ledger: Ledger, runner, text: str, *, domains: dict, page_fetch: Callable | None = None,
                  discover: Callable | None = None, status: dict | None = None) -> str:
    """The operator's own idea becomes a card at once; the hound then reads allowlisted pages on it and fills it in."""
    text = text.strip()
    if not text:
        raise ValueError("empty idea")
    hound_store.ensure(ledger)
    cid = hound_store.add_card(ledger, {"kind": "operator", "topic": text[:80], "angle": text, "score": 0,
                                        "fact": {"quote": "", "url": "", "verified": False}, "advice": [], "sources": []})
    hound_store.decide(ledger, "idea", cid, "added", text)
    st = status if status is not None else {}
    st.update(running=True, now=f"reading for your idea: {text[:60]}")
    page_fetch = page_fetch or (lambda led, url: sources.fetch_page(led, url, allowed_domains=domains))
    discover = discover or (lambda q: sources.discover_nasa_pages(q, allowed_domains=domains, max_urls=3))
    page = None
    for url in _safe(discover, text, default=[]) or []:
        try:
            page = page_fetch(ledger, url)
            break
        except Exception:
            continue
    sentences = _numbered(page)
    try:
        raw = runner.complete_json(_sniff_prompt(text, "the operator's own idea", text, sentences,
                                                 page.final_url if page else ""), system=SNIFF_SYSTEM)
        card = _verify(_card_from_model(raw, sentences), page)
        card["angle"] = card["angle"] or text
        hound_store.update_payload(ledger, cid, **card, operator_text=text)
        with ledger.connect() as con:
            con.execute("UPDATE hound_cards SET angle=?, score=? WHERE card_id=?", (card["angle"], card["score"], cid))
        hound_store.event(ledger, "hound", "card", cid, title="your idea", angle=card["angle"], score=card["score"])
    except Exception as exc:
        hound_store.event(ledger, "hound", "error", cid, reason=f"{type(exc).__name__}: {exc}"[:400])
    st.update(running=False, now="idle")
    return cid


def _safe(fn, *args, default=None):
    if fn is None:
        return default
    try:
        return fn(*args)
    except Exception:
        return default


def _http_get(url: str) -> str:
    import requests

    r = requests.get(url, headers={"User-Agent": radar.USER_AGENT}, timeout=12)
    r.raise_for_status()
    if "charset" not in (r.headers.get("Content-Type") or "").lower():
        r.encoding = "utf-8"  # requests guesses Latin-1 for text/* without a charset; feeds are UTF-8
    return r.text


def _footage_count(query: str) -> int | None:
    from .writer import _default_footage_count

    return _default_footage_count(query)
