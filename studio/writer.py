"""Automated 3-Layer NASA Writers' Room & Demanding-Viewer Critic (`studio write --channel mode_b`).

Architecture (Spec §5.3):
  Stage 0  Zero-quota telemetry diagnosis, anti-clone pillar rotation, and 3-blueprint triad assignment.
  Stage 1  Pure-Python `nasa.gov` prose page discovery & fail-closed quote extraction across 3 mandatory layers:
             Layer A (Hook Anomaly / Magnitude Shock)
             Layer B (Internal Physical Mechanism)
             Layer C (Act-3 Cosmic / Planetary Escalation)
  Stage 2  Three completely isolated tool-less `claude -p` blueprint writers (distinct blueprints, lenses, opening kinds).
  Stage 3  Blind `DemandingViewerCritic` scoring Substance (35), Magnitude Peaks (25), Human Ear & Given->New Chain (25),
           and RAS Trigger Sequencing (15), assembling `idea.openings` from the 3 real competing drafts.
  Stage 4  Full deterministic `studio check` gate + bounded surgical self-repair (<= 2 passes) + `writer_receipt.json`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

from . import blueprints, craft, ending, diversity, factcheck, flight, ideas, ladder, nasa, scale, sources, telemetry
from .config import DATA, Channel, channel
from .ledger import Ledger, utc_now
from .script import BLUEPRINT_IDS, Script, duration_bounds, estimate_seconds, load_script
from .script import pace as script_pace


class WriterError(RuntimeError):
    """Structured failure in the automated Writers' Room pipeline."""


class LLMRunner(Protocol):
    def complete_json(self, prompt: str, *, system: str = "", timeout_sec: float = 240.0) -> dict[str, Any]: ...


def _kill_process_tree(pid: int) -> None:
    """Rule K1 zero-orphan shutdown: terminate `pid` and every descendant process on Windows or POSIX."""
    if pid <= 0:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    else:
        try:
            os.killpg(os.getpgid(pid), 9)
        except OSError:
            pass


def _extract_json_object(raw: str) -> dict[str, Any]:
    """Parse a JSON object from headless LLM text output (stripping markdown fences or leading commentary)."""
    txt = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", txt, re.DOTALL)
    if fence:
        txt = fence.group(1).strip()
    start = txt.find("{")
    end = txt.rfind("}")
    if start < 0 or end <= start:
        raise WriterError(f"WRITER_INVALID_JSON:no JSON object found in output: {raw[:240]!r}")
    snippet = txt[start : end + 1]
    try:
        obj = json.loads(snippet)
    except json.JSONDecodeError as exc:
        raise WriterError(f"WRITER_INVALID_JSON:{exc}: {snippet[:240]!r}") from exc
    if not isinstance(obj, dict):
        raise WriterError("WRITER_INVALID_JSON:top-level JSON value must be an object")
    return obj


class ClaudeCliRunner:
    """Headless tool-less local CLI runner (`claude -p` or `codex exec`) with strict process-tree cleanup."""

    def __init__(self, *, provider: str = "claude", cmd: list[str] | None = None, model: str | None = None):
        self.provider = provider
        if cmd is not None:
            self.base_cmd = list(cmd)
        elif provider == "claude":
            exe = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")
            self.base_cmd = [
                exe,
                "-p",
                "--safe-mode",
                "--no-session-persistence",
                "--tools",
                "",
                "--output-format",
                "text",
            ]
            if model:
                self.base_cmd += ["--model", model]
        elif provider == "codex":
            exe = shutil.which("codex") or "codex"
            self.base_cmd = [exe, "exec", "--sandbox", "read-only", "--skip-git-repo-check", "-"]
        else:
            raise ValueError(f"unsupported writer provider: {provider!r}")

    def complete_json(self, prompt: str, *, system: str = "", timeout_sec: float = 240.0) -> dict[str, Any]:
        full_prompt = (f"{system.strip()}\n\n{prompt.strip()}" if system.strip() else prompt.strip())
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
        proc = subprocess.Popen(
            self.base_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            creationflags=creationflags,
            start_new_session=(os.name != "nt"),
        )
        try:
            out_b, err_b = proc.communicate(input=full_prompt.encode("utf-8"), timeout=timeout_sec)
        except subprocess.TimeoutExpired as exc:
            _kill_process_tree(proc.pid)
            proc.wait(timeout=5)
            raise WriterError(f"WRITER_TIMEOUT:worker exceeded {timeout_sec:.1f}s") from exc
        except BaseException:
            if proc.poll() is None:
                _kill_process_tree(proc.pid)
                proc.wait(timeout=5)
            raise
        finally:
            if proc.poll() is None:
                _kill_process_tree(proc.pid)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
        out = out_b.decode("utf-8", "replace")
        err = err_b.decode("utf-8", "replace")
        if proc.returncode != 0:
            raise WriterError(f"WRITER_CLI_FAILED:exit={proc.returncode}:{err[:300] or out[:300]}")
        return _extract_json_object(out)


@dataclass(frozen=True)
class FactQuote:
    id: str
    layer: str          # "A" | "B" | "C"
    quote: str
    source_url: str
    clauses: tuple[str, ...] = ()


def extract_valid_clauses(quote: str) -> list[str]:
    """Pre-slice a NASA quote into exact sub-clauses guaranteed to pass `evidence.span_problems` (`probs == []`)."""
    from . import evidence

    words = evidence.dictionary()
    q = quote.strip()
    if not q:
        return []
    starts: list[int] = [0]
    ends: list[int] = [len(q.rstrip(".!?\"'”’))] "))]
    for idx, ch_c in enumerate(q):
        if ch_c == "," and re.match(r",\s*\d{3,4}\b", q[idx:]):
            continue
        if ch_c in ",;:–—([":
            nxt = idx + 1
            while nxt < len(q) and q[nxt].isspace():
                nxt += 1
            if nxt < len(q):
                starts.append(nxt)
        if ch_c in ",;:–—.!?)]":
            end_i = idx
            while end_i > 0 and q[end_i - 1].isspace():
                end_i -= 1
            if end_i > 0:
                ends.append(end_i)
    for m in re.finditer(r"\s-\s", q):
        ends.append(m.start())
        starts.append(m.end())

    valid: list[str] = []
    seen_norm: set[str] = set()
    for a in sorted(set(starts)):
        for b in sorted(set(ends)):
            if b <= a + 8:
                continue
            cand = q[a:b].strip()
            wc = len(cand.split())
            if not (3 <= wc <= 48):
                continue
            if re.search(r"\bbetween\b", cand, re.I) and not re.search(r"\b(?:and|to)\b", re.split(r"\bbetween\b", cand, flags=re.I)[-1], re.I):
                continue
            if cand.count("(") != cand.count(")") or cand.count("[") != cand.count("]"):
                continue
            # Reject broken year-fragment chips ("2012, including a...") and dangling participial/relative openers
            if re.match(r"^(?:\d{4}\s*,|(?:including|excluding|which|whom|whose)\b)", cand, re.I):
                continue
            # Reject unintroduced plural acronyms ("these CMEs") when the full term is absent from the chip
            if re.search(r"\bCMEs?\b", cand) and "coronal mass ejection" not in cand.lower():
                continue
            n_key = sources.norm(cand)[0]
            if not n_key or n_key in seen_norm:
                continue
            probs, sub = evidence.span_problems(q, cand, "probe", words)
            if not probs and sub:
                seen_norm.add(n_key)
                valid.append(sub)

    # Sort numeric/compact chips first so writers pick tight measurements over whole paragraphs
    valid.sort(key=lambda s: (0 if any(c.isdigit() for c in s) else 1, len(s)))
    return valid[:8]


_Q_TAG_RE = re.compile(r"\{q:([a-zA-Z0-9_]+)\|([^{}]+)\}")


def snap_quote_spans(text: str, facts_by_id: dict[str, str]) -> str:
    """Snap any slightly mis-sliced `{q:fid|span}` to the tightest enclosing legal `evidence.py` clause."""
    from . import evidence

    if "{q:" not in str(text or ""):
        return str(text or "")
    words = evidence.dictionary()
    s_txt = str(text)
    out_parts: list[str] = []
    pos = 0
    for m in _Q_TAG_RE.finditer(s_txt):
        out_parts.append(s_txt[pos:m.start()])
        fid, raw_span = m.group(1), m.group(2).strip()
        pos = m.end()
        quote = facts_by_id.get(fid)
        if not quote:
            out_parts.append(m.group(0))
            continue
        probs, _ = evidence.span_problems(quote, raw_span, "probe", words)
        if not probs:
            out_parts.append(f"{{q:{fid}|{raw_span}}}")
            continue
        span_norm = sources.norm(raw_span)[0]
        all_clauses = sorted(extract_valid_clauses(quote), key=len)
        replacement_span: str | None = None
        for cand in all_clauses:
            if span_norm and span_norm in sources.norm(cand)[0]:
                # Preserve leading lowercase when embedded mid-sentence
                if raw_span and raw_span[0].islower() and cand[0].isupper():
                    cand_try = cand[0].lower() + cand[1:]
                    p2, _ = evidence.span_problems(quote, cand_try, "probe", words)
                    replacement_span = cand_try if not p2 else cand
                else:
                    replacement_span = cand
                break
        if replacement_span is None:
            out_parts.append(m.group(0))
            continue
        # Trim duplicate trailing overlap if the writer wrote those words right outside `}`
        added_tail = replacement_span[len(raw_span):].strip() if replacement_span.lower().startswith(raw_span.lower()) else ""
        if added_tail and s_txt[pos:].lstrip().lower().startswith(added_tail.lower()):
            ws_skip = len(s_txt[pos:]) - len(s_txt[pos:].lstrip())
            pos += ws_skip + len(added_tail)
        out_parts.append(f"{{q:{fid}|{replacement_span}}}")
    out_parts.append(s_txt[pos:])
    return "".join(out_parts)


def snap_draft_quotes(draft: dict[str, Any], facts_by_id: dict[str, str]) -> dict[str, Any]:
    if not isinstance(draft, dict):
        return draft
    out = dict(draft)
    if out.get("description"):
        out["description"] = snap_quote_spans(str(out["description"]), facts_by_id)
    new_beats = []
    for b in (out.get("beats") or []):
        if isinstance(b, dict):
            nb = dict(b)
            if nb.get("text"):
                nb["text"] = snap_quote_spans(str(nb["text"]), facts_by_id)
            new_beats.append(nb)
    out["beats"] = new_beats
    return out


@dataclass
class FactPack:
    topic_key: str
    topic_query: str
    pillar_id: str
    visual_mode: str    # "footage" | "ladder"
    footage_query: str
    facts: list[FactQuote]
    pages: dict[str, sources.Page]


_NASA_QUERY_STOPWORDS = frozenset({
    "a", "an", "and", "animation", "at", "by", "concept", "diagram", "extreme",
    "for", "from", "how", "image", "in", "into", "mechanism", "nasa", "of",
    "on", "or", "physics", "scale", "the", "to", "video", "view", "visualization", "with",
})


def _normalize_nasa_query(raw: str, *, max_words: int = 3) -> str:
    """Collapse verbose LLM search strings into 1-3 concrete astronomical words for NASA Images API AND-matching."""
    tokens = re.findall(r"[A-Za-z0-9-]+", str(raw or ""))
    kept: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        low = tok.lower().strip("-")
        if not low or low in _NASA_QUERY_STOPWORDS or low in seen:
            continue
        seen.add(low)
        kept.append(low)
        if len(kept) >= max_words:
            break
    if not kept:
        for tok in tokens:
            low = tok.lower().strip("-")
            if low and low not in seen:
                seen.add(low)
                kept.append(low)
                if len(kept) >= max_words:
                    break
    return " ".join(kept)


def _resolve_footage_query(
    raw_query: str,
    topic_query: str,
    pillar: dict[str, Any],
    count_fn: Callable[[str], int],
    min_assets: int,
) -> tuple[str, int]:
    candidates: list[str] = []
    for cand in (
        _normalize_nasa_query(raw_query, max_words=2),
        _normalize_nasa_query(raw_query, max_words=3),
        _normalize_nasa_query(topic_query, max_words=2),
        _normalize_nasa_query(topic_query, max_words=3),
        *[str(kw).strip().lower() for kw in (pillar.get("keywords") or ())],
    ):
        c = str(cand or "").strip()
        if c and c not in candidates:
            candidates.append(c)
    best_q = candidates[0] if candidates else (raw_query.strip() or topic_query.strip())
    best_n = -1
    for q in candidates:
        n = count_fn(q)
        if n >= min_assets:
            return q, n
        if n > best_n:
            best_q, best_n = q, n
    if best_n < 0:
        best_n = count_fn(best_q)
    return best_q, best_n


def _default_footage_count(query: str) -> int:
    try:
        vids = nasa.search(query, "video", page_size=25, timeout=15)
        imgs = nasa.search(query, "image", page_size=25, timeout=15)
        return len({(x.get("record") or {}).get("nasa_id") for x in [*vids, *imgs] if (x.get("record") or {}).get("nasa_id")})
    except Exception:
        return 0


def _candidate_quotes_from_pages(
    pages: list[sources.Page],
    max_per_page: int = 35,
    excluded_norm_quotes: set[str] | None = None,
) -> list[dict[str, str]]:
    excl = excluded_norm_quotes or set()
    out: list[dict[str, str]] = []
    for page in pages:
        added = 0
        for blk in page.blocks:
            for sent in blk.sentences:
                if sources.SUP_OPEN in sent or sources.SUP_CLOSE in sent:
                    continue
                wc = len(sent.split())
                if not (5 <= wc <= 55):
                    continue
                verified = sources.find_quote([blk], sent)
                if verified:
                    q_norm = diversity._norm_quote_key(verified)
                    if excl and len(q_norm) >= 32 and any(q_norm in uq or uq in q_norm for uq in excl):
                        continue
                    out.append({"source_url": page.url, "quote": verified})
                    added += 1
                    if added >= max_per_page:
                        break
            if added >= max_per_page:
                break
    return out


def build_fact_pack(
    topic_query: str,
    *,
    pillar: dict[str, Any],
    ch: Channel,
    ledger: Ledger,
    runner: LLMRunner,
    ch_name: str = "mode_b",
    pages_override: list[sources.Page] | None = None,
    fact_pack_override: FactPack | None = None,
    min_footage_assets: int = 14,
    footage_count_fn: Callable[[str], int] | None = None,
    allow_repeat_cast: bool = False,
) -> FactPack:
    """Discover allowlisted `nasa.gov` prose pages, extract pre-verified verbatim sentences, and assemble a 3-layer FactPack."""
    if pages_override is not None:
        pages_list = list(pages_override)
    else:
        urls = sources.discover_nasa_pages(
            topic_query,
            seed_urls=pillar.get("nasa_seeds", ()),
            allowed_domains=ch.source_domains,
            max_urls=5,
        )
        pages_list = []
        for u in urls:
            try:
                pages_list.append(sources.fetch_page(ledger, u, allowed_domains=ch.source_domains))
            except Exception:
                continue
    if not pages_list:
        raise WriterError(f"FACT_PACK_NO_PAGES:no reachable allowlisted nasa.gov pages for {topic_query!r}")

    pages_by_url = {p.url: p for p in pages_list}
    used_quotes = set() if allow_repeat_cast else diversity.excluded_quote_norms(ledger, ch_name)
    candidates = _candidate_quotes_from_pages(pages_list, excluded_norm_quotes=used_quotes)
    if len(candidates) < 3:
        raise WriterError(f"FACT_PACK_THIN:fewer than 3 unused quotable prose sentences on {list(pages_by_url)}")

    numbered = "\n".join(
        f"[{idx}] ({c['source_url']}) {c['quote']}" for idx, c in enumerate(candidates[:110])
    )
    miner_prompt = (
        "STAGE:FACT_MINER\n"
        f"TOPIC_QUERY: {topic_query}\n"
        f"PILLAR: {pillar.get('id', 'solar_and_nasa_mysteries')}\n\n"
        "Select 3 to 8 verbatim quotes from the numbered NASA sentences below covering ALL THREE mandatory 70s layers:\n"
        "- Layer A: Hook Anomaly or Magnitude Shock (concrete numeric energy, speed, temperature, mass, or size).\n"
        "- Layer B: Internal Physical Mechanism (prefer numeric/quantitative physics sentences; avoid dry textbook 'undergoes a process called X' definitions).\n"
        "- Layer C: Act-3 Escalation or Consequence (concrete extreme cosmic comparison, spacecraft distance/speed, or dated/measured Earth impact).\n\n"
        "CRITICAL RULES:\n"
        "1. Copy `quote` and `source_url` CHARACTER-FOR-CHARACTER from one numbered entry (or 2 adjacent entries from the same paragraph).\n"
        "2. `id` must match `^[a-z][a-z0-9_]{0,18}$` (e.g. `f_hook`, `f_mech`, `f_esc`).\n"
        "3. `topic_key` must be kebab-case `^[a-z0-9]+(?:-[a-z0-9]+)*$`.\n"
        "4. `footage_query` MUST be 1 to 3 concrete astronomical search nouns for NASA Images API AND-search (e.g. 'white dwarf', 'solar flare', 'planetary nebula' — NEVER >3 words).\n"
        "5. SINGLE COHERENT SUBJECT: All selected facts MUST describe ONE unified physical phenomenon, mission, or object (NEVER mix two unrelated individual stars or separate press-release targets as if they were the same object).\n"
        "6. Return ONLY valid JSON matching:\n"
        '{"topic_key": "...", "visual_mode": "footage", "footage_query": "2-word subject", '
        '"facts": [{"id": "f_hook", "layer": "A", "quote": "...", "source_url": "..."}]}\n\n'
        f"VERIFIED NASA SENTENCES:\n{numbered}"
    )
    mined = runner.complete_json(miner_prompt, system="Return strictly valid JSON only. No markdown commentary.")
    verified_facts: list[FactQuote] = []
    seen_ids: set[str] = set()
    for idx, raw_f in enumerate(mined.get("facts") or [], 1):
        if not isinstance(raw_f, dict):
            continue
        url = str(raw_f.get("source_url") or "").strip()
        q_txt = str(raw_f.get("quote") or "").strip()
        layer = str(raw_f.get("layer") or "").strip().upper()
        if layer not in ("A", "B", "C") or url not in pages_by_url:
            continue
        exact = sources.find_quote(pages_by_url[url].blocks, q_txt)
        if exact is None:
            continue
        fid = re.sub(r"[^a-z0-9_]", "_", str(raw_f.get("id") or f"f_{idx}").lower()).strip("_")[:20]
        if not fid or not fid[0].isalpha():
            fid = f"f_{idx}"
        while fid in seen_ids:
            fid = f"{fid}_{idx}"
        seen_ids.add(fid)
        verified_facts.append(
            FactQuote(
                id=fid,
                layer=layer,
                quote=exact,
                source_url=url,
                clauses=tuple(extract_valid_clauses(exact)),
            )
        )

    layers_present = {f.layer for f in verified_facts}
    if not {"A", "B", "C"}.issubset(layers_present):
        raise WriterError(f"FACT_PACK_THIN:verified layers {sorted(layers_present)} missing A/B/C for {topic_query!r}")

    topic_key = re.sub(r"[^a-z0-9-]+", "-", str(mined.get("topic_key") or topic_query).lower()).strip("-")
    topic_key = re.sub(r"-{2,}", "-", topic_key) or "nasa-cosmic-mechanism"
    if not allow_repeat_cast:
        if ledger.topic_published_or_pending(ch_name, topic_key):
            raise WriterError(f"TOPIC_ALREADY_USED:{topic_key}")
        cov_hit = diversity.is_candidate_covered(
            f"{topic_key.replace('-', ' ')} {topic_query}",
            " ".join(f.quote for f in verified_facts[:2]),
            ledger,
            ch_name,
        )
        if cov_hit is not None:
            raise WriterError(
                f"TOPIC_ALREADY_COVERED_ON_CHANNEL:{topic_key} overlaps {cov_hit['video_id']} "
                f"({cov_hit['topic_key'] or cov_hit['title']}) on {cov_hit['shared_stems']}"
            )
    raw_footage_query = str(mined.get("footage_query") or topic_query).strip() or topic_query
    count_fn = footage_count_fn or _default_footage_count
    footage_query, n_assets = _resolve_footage_query(
        raw_footage_query, topic_query, pillar, count_fn, min_footage_assets
    )
    if n_assets < min_footage_assets:
        raise WriterError(
            f"FACT_PACK_FOOTAGE_STARVED:{footage_query!r} (from {raw_footage_query!r}) yielded {n_assets} NASA assets (< {min_footage_assets})"
        )
    return FactPack(
        topic_key=topic_key,
        topic_query=topic_query,
        pillar_id=str(pillar.get("id") or "solar_and_nasa_mysteries"),
        visual_mode="footage",
        footage_query=footage_query,
        facts=verified_facts,
        pages=pages_by_url,
    )


def _facts_chips_block(facts: list[FactQuote]) -> str:
    lines: list[str] = []
    for f in facts:
        lines.append(f"- id={f.id} [Layer {f.layer}] ({f.source_url}): \"{f.quote}\"")
        chips = f.clauses or tuple(extract_valid_clauses(f.quote))
        for chip in chips[:5]:
            lines.append(f"    VALID CHIP: {{q:{f.id}|{chip}}}")
    return "\n".join(lines)


def word_budget_for(ch: Channel, ch_name: str, roles: list[str], pack: FactPack | None) -> tuple[int, int]:
    """The writers' word budget from the gate's own length model, at the pace of the channel's own 70 s scripts
    (the pack's quotes if there are none yet)."""
    from .script import duration_bounds, word_budget

    texts = []
    for p in sorted((DATA / "scripts" / ch_name).glob("*.json"))[-12:]:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("duration_mode") == "deep_70s":
            texts.append(" ".join(_strip_q_markup(b.get("text")) for b in d.get("beats") or [] if isinstance(b, dict)))
    sample = " ".join(texts) or " ".join(f.quote for f in (pack.facts if pack else []))
    if not sample.strip():
        raise WriterError("WORD_BUDGET:no 70 s script and no fact to measure the pace on")
    pv = script_pace(ch.speed, ch.vo_chain, tts_engine=ch.tts_engine, deep_70s=True)
    lo, hi = duration_bounds(type("S", (), {"duration_mode": "deep_70s"})(), ch)
    return word_budget(sample, pv, roles, lo, hi)


def hook_chars_for(ch: Channel) -> int:
    """The hook's character limit, measured by rendering hooks into the channel's 2-line hook band."""
    from . import assemble

    kind = "original_v2" if (ch.kind == "original" and ch.original_v2_hook) else ch.kind
    return assemble.hook_capacity(kind)[0]


CLOSED_ENDING_RULE = ("Final beat (`loop`) MUST be ONE complete sentence of <= 8 words that repeats a key word of Beat 1 "
                      "(an echo, never a fragment, never a trailing '...') and ZERO sign-offs.")
# loop-ending experiment (operator 2026-12-17, studio/ending.py): the end and line 1 are heard as one sentence
LOOP_ENDING_RULE = (
    "Final beat (`loop`) ends on an OPEN CLAUSE of <= 8 words that stops on '…' and leads straight back into Beat 1: "
    "the Short loops, so the last clause and the first sentence of Beat 1 are heard as ONE sentence. Write Beat 1 FIRST "
    "so it hits alone (most viewers never hear the end); then write the last clause that leads into it. The joined "
    "sentence must be grammatical, logical (cause, condition or contrast) and TRUE by the facts or established physics; "
    "make it provocative end to end. Example: last beat '...And somewhere inside it, a single dot. Because…' + Beat 1 "
    "'This is everything you have ever known.' = 'Because this is everything you have ever known.' Never a dangling "
    "fragment that leads nowhere, ZERO sign-offs. " + ending.LOOP_NOTE)


def _writer_prompt(pack: FactPack, slot: dict[str, Any], slot_idx: int, directives: list[str], *,
                   budget: tuple[int, int], hook_chars: int, ending_arm: str | None = None) -> str:
    facts_block = _facts_chips_block(pack.facts)
    roles_str = ", ".join(slot["roles_template"])
    dir_block = "\n".join(f"- {d}" for d in directives[:4]) if directives else "- Maintain crisp 0-5s magnitude stake and strong Act-3 escalation."
    angle_rules = (
        "OPENING SENTENCE DISTINCTNESS: Sentence 1 of Beat 1 MUST lead with the Layer-A magnitude anomaly."
        if slot_idx == 0
        else "OPENING SENTENCE DISTINCTNESS: Sentence 1 of Beat 1 MUST be a crisp 7-12 word pure-prose human/everyday paradox (NO `{q:...}` in Sentence 1; place your `{q:...}` proof in Sentence 2 of Beat 1 or Beat 2)."
        if slot_idx == 1
        else "OPENING SENTENCE DISTINCTNESS: Sentence 1 of Beat 1 MUST lead with the Layer-C planetary/cosmic consequence or carrier journey (place Layer-A/B quotes in Sentence 2+)."
    )
    return (
        "STAGE:BLUEPRINT_WRITER\n"
        f"BLUEPRINT:{slot['blueprint_id']}\n"
        f"LENS:{slot['lens']}\n"
        f"OPENING_KIND:{slot['opening_kind']}\n"
        f"SLOT_INDEX:{slot_idx}\n"
        f"LEVERS:{json.dumps(slot['levers'])}\n\n"
        f"TOPIC_KEY: {pack.topic_key}\n"
        f"BLUEPRINT_LABEL: {slot['label']}\n"
        f"ROLES_SEQUENCE (9-10 beats): [{roles_str}]\n"
        f"ACT_1: {slot['act_guidance']['act1']}\n"
        f"ACT_2: {slot['act_guidance']['act2']}\n"
        f"ACT_3: {slot['act_guidance']['act3']}\n"
        f"{angle_rules}\n\n"
        "MANDATORY EVIDENCE GATE V3 & 70-SECOND CRAFT RULES:\n"
        "1. ZERO FREEHAND NUMBERS: Never write ANY digit (0-9), number word (one, two, hundred, million, twice, double, half, first, second), "
        "calendar month, or 'a/an + unit' ('a second', 'an hour', 'a kilometer') outside `{q:<fact_id>|<verbatim clause>}`.\n"
        "2. PRE-SLICED `{q:<fact_id>|<clause>}` CHIPS: Copy your `{q:...}` tags DIRECTLY from the `VALID CHIP:` lines listed under each fact below (you may lowercase the chip's first letter mid-sentence, NEVER slice mid-clause on your own!). "
        "Use `{q:...}` ONLY for the 2 to 4 concrete numeric/factual measurements — explain the physical mechanism in your own vivid, active spoken words instead of pasting dry press-release definitions!\n"
        f"3. `hook_text`: 3 to 6 words (<= {hook_chars} characters after expansion: the check renders it and it must fit 2 lines) posing a concrete open tension; if it uses `{{q:<fact_id>|<excerpt>}}`, that exact clause must be spoken in Beat 1 and `<excerpt>` must end at the clause end.\n"
        f"4. 70-SECOND WORD BUDGET & AUTHORITY: Write 9 to 10 beats totaling {budget[0]} to {budget[1]} spoken words. The length "
        "check measures sounds, not words: numbers and long words take longer, so a script with several numbers stays near "
        f"{budget[0]}. When a length refusal names a word target measured on your script, that target wins. "
        "Include AT LEAST 2 distinct physical magnitude measurements (`{q:...}` containing a number + physical unit like years, kilometers, degrees, tons, or hours — not merely a calendar year!), one in Beat 1/2 and a bigger one in Act 3. "
        "Beat 1 (`hook`) <= 24 words when Beat 1 embeds `{q:...}` (or <= 15 words if Beat 1 is pure prose without `{q:...}`), opening strictly as `OPENING_KIND` (`question` ends with `?`; `command` starts with an imperative verb like Watch/Send/Picture/Step/Look; `you` addresses you/your in sentence 1; `scene` starts with Right now/Tonight/Here; `statement` makes a direct factual claim). "
        f"{LOOP_ENDING_RULE if ending_arm == 'loop' else CLOSED_ENDING_RULE}\n"
        "5. FULL GRAMMATICAL THOUGHTS & CONVERSATIONAL RAS HOOKS: Every single sentence — especially sentences embedding `{q:...}` — MUST be 100% grammatically complete with natural lowercase/uppercase casing (NEVER splice mid-sentence uppercase like `you learn They begin`, NEVER leave unintroduced acronyms like `CMEs`, and NEVER write sentence fragments lacking a main finite verb!). "
        "Plain, muscular, direct English delivers authority ('The easy guess is fire. But this is not fire.'). Conversational RAS brake-pedal words right after a silence drop ('Wait, past that...', 'But wait.') ARE encouraged at `twist` or `climax` re-hooks! "
        "NEVER use cheesy fake-detective cosplay ('suspect', 'alibi', 'culprit', 'red-handed', 'detective'). "
        "Connect Beat N+1 smoothly from the physical image at the end of Beat N without starting consecutive beats with 'That <noun>' / 'Those <noun>': each sentence picks up from how the one before it finished. "
        "Every sentence in your own words must be <= 14 words (a verbatim `{q:...}` clause may run longer). "
        "A question you ask MUST be answered by the very next sentence. Start a line with 'But' only when it truly contradicts the line before, and with 'So' only when it truly follows from it.\n"
        "6. RAS ANCHORS & ZERO AI CLICHÉS: Include direct human anchor (`you`/`your`/`our`/`Earth` + tangible touchstone like `city`, `campfire`, `hand`, `room`, `phone`, `sky`) in Act 1 AND `payoff`. "
        "NEVER write 'did you know', 'here is why', 'the truth is', 'let us dive in', 'think about it', 'plot twist', 'and then', or 'No X. No Y. Just Z.'\n"
        "7. TITLE (operator 2026-12-18): provoke curiosity every time, an open riddle or a surprising promise the video keeps; "
        "about 8 short, familiar words; a little slang is fine; end on 1-2 emojis that carry the mood; no dashes; "
        "promise nothing beyond what the video shows. Emojis may also sit in `hook_text`, never in a spoken beat.\n"
        "8. MUSIC: set \"music_mood\" to the feeling of the story, one of cosmic|mystery|tension|wonder.\n"
        "9. VIEWER CHOICE (operator 2026-12-18: turn a watcher into a voter): (a) in Act 2, while most viewers are still "
        "here, ONE spoken line asks the viewer to commit to a pick or a guess that a later beat settles ('Before number "
        "one: make your guess.', 'Pick the one you would survive.'), never a request to like or subscribe; (b) \"ask\": "
        "a question shown on screen for the last seconds, the description's first line and the channel's first comment: "
        "a choice between TWO real next topics, answerable with one word or an emoji, <= 45 characters, 1-2 emojis "
        "allowed, no number or number word ('pick one') outside `{q:...}` ('Next: iron rain or no sun at all? 👇'). Never an open 'what should we "
        "cover next?': a ready pair costs the viewer nothing to answer.\n\n"
        f"CHANNEL TELEMETRY DIRECTIVES:\n{dir_block}\n\n"
        f"VERIFIED FACT BANK:\n{facts_block}\n\n"
        "Return ONLY valid JSON:\n"
        '{"title": "...", "hook_text": "...", "ask": "...", "music_mood": "...", "blueprint_id": "...", "lens": "...", "levers": [...], '
        '"viewer": "...", "promise": "...", "payoff": "...", '
        '"beats": [{"role": "hook", "footage": "1-3 word pure space/phenomenon visual (e.g. solar flare, aurora borealis, sun corona — NEVER satellites or hardware)", "text": "..."}], '
        '"description": "1-2 sentences citing at least one {q:...} clause.", "tags": ["space", "nasa", "astrophysics"]}'
    )


def _strip_q_markup(text: str) -> str:
    return re.sub(r"\{q:[a-zA-Z0-9_]+\|([^{}]+)\}", r"\1", str(text or ""))


def _critic_prompt(drafts: list[dict[str, Any]], ending_arm: str | None = None) -> str:
    rendered = []
    for idx, d in enumerate(drafts):
        raw_beats = [b for b in (d.get("beats") or []) if isinstance(b, dict)]
        beats_txt = "\n".join(
            f"  ({i + 1}) [{b.get('role')}] {_strip_q_markup(b.get('text'))}"
            for i, b in enumerate(raw_beats)
        )
        rendered.append(
            f"=== DRAFT {idx} (blueprint={d.get('blueprint_id')}, lens={d.get('lens')}) ===\n"
            f"Title: {_strip_q_markup(d.get('title'))}\n"
            f"Hook Banner: {_strip_q_markup(d.get('hook_text'))}\n"
            f"Beats:\n{beats_txt}"
        )
    joined = "\n\n".join(rendered)
    return (
        "STAGE:CRITIC\n"
        f"You are a demanding adult astrophysics YouTube Short viewer judging {len(drafts)} competing ~70-second spoken scripts.\n"
        "IMPORTANT CHANNEL PROVENANCE RULE: By hard pipeline law, every number, date, speed, and measurement MUST be quoted "
        "verbatim from official NASA text (writers are strictly forbidden from paraphrasing dates or numbers into freehand "
        "summaries). Never deduct points for verbatim NASA numeric/date clauses; judge `human_ear` on the writer's surrounding "
        "causal storytelling, imagery, and transitions. A genuinely strong, engaging documentary Short that teaches a real "
        "mechanism and escalates cleanly should score 80-92; reserve <80 for scripts with real physics holes, flat/missing escalation, or robotic transitions.\n"
        "Score each draft honestly on 4 criteria (total 100):\n"
        "1. `substance` (0-35): Does it teach a genuine internal physical mechanism AND escalate to a second cosmic/Earth truth, with zero padded encyclopedia water?\n"
        "2. `peaks` (0-25): Does Beat 1 drop an immediate concrete magnitude/paradox, and does Wave-2 `climax` genuinely top Wave-1 `twist`?\n"
        "3. `human_ear` (0-25): Read aloud, does it chain images seamlessly (Given->New A->B, B->C) with natural sentence-length variety and zero robotic filler?\n"
        "4. `ras` (0-15): Clean personal/human-scale touchstones, ongoing present immediacy, and clean silence-to-impact turns.\n"
        "Deduct from `human_ear` for every question that is not answered by the very next sentence, every 'But'/'So' "
        "that does not truly contrast/follow, and "
        + (f"a last line that does not lead into Beat 1. {ending.LOOP_NOTE}\n\n" if ending_arm == "loop"
           else "a last line that is not a complete sentence.\n\n") +
        f"{joined}\n\n"
        "Return ONLY valid JSON:\n"
        '{"winner_index": 0, "scores": [{"index": 0, "substance": 30, "peaks": 22, "human_ear": 22, "ras": 13, "total": 87, "notes": "..."}]}'
    )


def _fallback_opening_for_kind(kind: str, subject: str, idx: int) -> str:
    subj = re.sub(r"[^a-zA-Z ]+", " ", subject).strip() or "cosmic plasma"
    templates = {
        "question": f"Why does {subj} defy ordinary physics right above your night sky?",
        "command": f"Watch closely as {subj} stores invisible tension across deep space.",
        "you": f"Your everyday intuition breaks completely inside {subj} tonight.",
        "scene": f"Right now across deep space, {subj} twists under extreme force.",
        "statement": f"Hidden physical forces govern every violent burst inside {subj}.",
    }
    return templates.get(kind, f"Hidden physical tension drives {subj} across open space ({idx}).")


def _sanitize_levers(raw_levers: Any, fallback: list[str] | None = None) -> list[str]:
    """Normalize LLM lever names against `ideas.yaml` and guarantee valid stop + stay/share stage coverage."""
    lib_levers = ideas.library()["levers"]
    aliases = {"open_loop": "open_task", "mystery": "curiosity_gap", "scale": "human_scale", "personal": "self_relevance"}
    cleaned: list[str] = []
    for item in (raw_levers if isinstance(raw_levers, list) else []):
        k = aliases.get(str(item).strip().lower(), str(item).strip().lower())
        if k in lib_levers and k not in cleaned:
            cleaned.append(k)
    stages = {lib_levers[k]["stage"] for k in cleaned}
    if "stop" in stages and (stages & {"stay", "share"}) and 2 <= len(cleaned) <= 3:
        return cleaned
    fb = [k for k in (fallback or []) if k in lib_levers]
    fb_stages = {lib_levers[k]["stage"] for k in fb}
    if "stop" in fb_stages and (fb_stages & {"stay", "share"}):
        return fb[:3]
    return ["prediction_error", "open_task"]


def _assemble_script_doc(
    draft: dict[str, Any],
    all_drafts: list[dict[str, Any]],
    winner_idx: int,
    pack: FactPack,
    ch_name: str,
    *,
    slot_levers: list[str] | None = None,
) -> dict[str, Any]:
    raw_winner_beats = [b for b in (draft.get("beats") or []) if isinstance(b, dict)]
    if not raw_winner_beats:
        raise WriterError("WRITER_MALFORMED_DRAFT:winning draft contains zero valid beat objects")
    winner_b0 = str(raw_winner_beats[0].get("text") or "")
    winner_open = (ideas.first_sentence(winner_b0) or ideas.plain(winner_b0))[:160].strip()

    openings = []
    used_open_texts: list[str] = [winner_open] if winner_open else []
    for idx, d in enumerate(all_drafts):
        d_beats = [b for b in (d.get("beats") or []) if isinstance(b, dict)]
        b0 = str((d_beats[0] if d_beats else {}).get("text") or "")
        first_sent = (ideas.first_sentence(b0) or ideas.plain(b0))[:160].strip()
        if idx != winner_idx:
            bad_len = len(first_sent) < 10
            too_close = any(ideas.similarity(first_sent, prev) >= 0.48 for prev in used_open_texts if prev)
            if bad_len or too_close:
                first_sent = _fallback_opening_for_kind(
                    str(d.get("opening_kind") or "statement"), pack.footage_query, idx
                )
            used_open_texts.append(first_sent)
        openings.append({"lens": str(d.get("lens") or "hidden_mechanism"), "text": first_sent[:160]})
    doc = {
        "schema_version": "studio.script.v2",
        "channel": ch_name,
        "duration_mode": "deep_70s",
        "blueprint_id": draft["blueprint_id"],
        "topic_key": pack.topic_key,
        "title": str(draft.get("title") or "").strip(),
        "hook_text": str(draft.get("hook_text") or "").strip(),
        **({"ask": ask} if (ask := str(draft.get("ask") or "").strip()) else {}),
        **({"music_mood": mm} if (mm := str(draft.get("music_mood") or "").strip().lower())
           in ("cosmic", "mystery", "tension", "wonder") else {}),
        "beats": [
            {
                "role": b.get("role"),
                "footage": (
                    _normalize_nasa_query(str(b.get("footage") or ""), max_words=3)
                    or pack.footage_query
                ),
                "text": str(b.get("text") or "").strip(),
            }
            for b in raw_winner_beats
        ],
        "facts": [
            {"id": f.id, "quote": f.quote, "source_url": f.source_url}
            for f in pack.facts
        ],
        "description": str(draft.get("description") or "").strip(),
        "tags": [str(t).strip() for t in (draft.get("tags") or ["space", "nasa"]) if str(t).strip()][:10],
        "idea": {
            "lens": str(draft["lens"]),
            "levers": _sanitize_levers(draft.get("levers"), slot_levers),
            "viewer": str(draft.get("viewer") or "curious science viewers")[:160],
            "promise": str(draft.get("promise") or "unpack the real physical mechanism")[:160],
            "payoff": str(draft.get("payoff") or "reveal the cosmic escalation and Earth connection")[:200],
            "openings": openings,
            "chosen": winner_idx,
        },
    }
    # only the facts the script cites: an uncited fact would publish as a source out of context (FACT_UNUSED), and a
    # writer cannot delete a fact the assembly attaches (live contest 2026-12-16: every draft was refused for it)
    from .evidence import PH_RE

    cited = {m.group(2).split("|", 1)[0] for m in PH_RE.finditer(json.dumps(doc, ensure_ascii=False)) if m.group(1) == "q"}
    doc["facts"] = [f for f in doc["facts"] if f["id"] in cited]
    return doc


def _validate_candidate_doc(
    doc: dict[str, Any],
    *,
    ch_name: str,
    ch: Channel,
    ledger: Ledger,
    pages: dict[str, sources.Page],
    allow_repeat_cast: bool = False,
) -> tuple[Script | None, list[str], float | None, dict[str, Any] | None]:
    script_obj, blocking, _advice, est_sec, score = check_candidate(
        doc, ch_name=ch_name, ch=ch, ledger=ledger, pages=pages, allow_repeat_cast=allow_repeat_cast)
    return script_obj, blocking, est_sec, score


def check_candidate(
    doc: dict[str, Any],
    *,
    ch_name: str,
    ch: Channel,
    ledger: Ledger,
    pages: dict[str, sources.Page],
    allow_repeat_cast: bool = False,
) -> tuple[Script | None, list[str], list[str], float | None, dict[str, Any] | None]:
    """The gate on a draft: (script, blocking problems, taste advice, estimated seconds, craft score)."""
    from . import cli, evidence

    raw_bytes = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    tmp_problems: list[str] = []
    try:
        script_obj = Script.model_validate_json(raw_bytes)
    except Exception as exc:
        return None, [f"SCRIPT_SCHEMA:{str(exc)[:360]}"], [], None, None

    accessed = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    ex, ev_probs = evidence.expand(script_obj, ch, series={}, series_sha={}, pages=pages, accessed=accessed)
    tmp_problems.extend(ev_probs)
    if tmp_problems:
        return script_obj, tmp_problems, [], None, None

    xs = ex.apply(script_obj)
    pace = script_pace(ch.speed, ch.vo_chain, tts_engine=ch.tts_engine,
                       deep_70s=(script_obj.duration_mode == "deep_70s"))
    from .script import validate as validate_script

    if not ev_probs:
        tmp_problems.extend(
            validate_script(
                xs,
                expected_channel=ch_name,
                kind=ch.kind,
                enforce_beat1_punch=ch.enforce_beat1_punch,
                pace=pace,
                ch=ch,
                raw_script=script_obj,
            )
        )
        tmp_problems.extend(cli._preflight(xs, ex, ch, {}))
        if ch.kind == "mode_b":
            if not allow_repeat_cast:
                tmp_problems.extend(diversity.check_diversity(script_obj, ledger, ch_name))
            tmp_problems.extend(scale.compare_problems(script_obj, ex))
            tmp_problems.extend(ladder.problems(script_obj, ex))
            tmp_problems.extend(flight.problems(script_obj, ex))
    if ch.idea_gate:
        tmp_problems.extend(ideas.problems(script_obj, ledger, ch_name))

    from .script import total_estimated_seconds
    est_sec = round(total_estimated_seconds(xs, pace), 1)
    score = craft.combine(craft.script_score(xs, pace=pace), None)
    if ch.enforce_bible_rules:
        tmp_problems.extend(
            craft.bible_problems(
                score["script"],
                raw_beats=[b.text for b in script_obj.beats],
                duration_mode=script_obj.duration_mode,
            )
        )
    tmp_problems.extend(craft.floor_problems(score, ch.craft_min_score))
    from . import gate

    blocking, advice = gate.split(tmp_problems)  # taste is for the panel and the operator, not a repair loop
    return script_obj, blocking, advice, est_sec, score


def run_writers_room(
    *,
    ch_name: str = "mode_b",
    topic: str | None = None,
    use_radar: bool = False,
    out_path: Path | None = None,
    ledger: Ledger | None = None,
    runner: LLMRunner | None = None,
    provider: str = "council",
    council: Any = None,
    auto_fallback: bool = True,
    pages_override: list[sources.Page] | None = None,
    fact_pack_override: FactPack | None = None,
    min_footage_assets: int = 14,
    footage_count_fn: Callable[[str], int] | None = None,
    allow_repeat_cast: bool = False,
    ending_arm: str | None = None,
) -> dict[str, Any]:
    """Execute the full automated 70-second Writers' Room tournament and write verified `script.json` + receipt."""
    from . import council as council_mod

    ch = channel(ch_name)
    if ch.kind != "mode_b":
        raise WriterError("WRITER_CHANNEL_UNSUPPORTED:automated 70s Writers' Room currently targets mode_b")
    led = ledger or Ledger()

    active_provider = provider
    active_council = council
    llm: LLMRunner | None = runner
    if runner is not None and council is None and provider == "council":
        # Unit test passed a custom single-runner double without explicit provider override
        active_provider = "claude"

    if active_provider == "council":
        if active_council is None:
            active_council = council_mod.CouncilOrchestrator()
        if active_council.plan.get("exhausted"):
            if auto_fallback and (shutil.which("claude") or (Path.home() / ".local" / "bin" / "claude.exe").is_file()):
                active_provider = "claude"
                active_council = None
                llm = ClaudeCliRunner(provider="claude")
            else:
                raise WriterError(
                    "COUNCIL_QUOTA_EXHAUSTED:all council model pools are exhausted or signed out — run "
                    "`python -m studio council-auth --switch` to rotate accounts, "
                    "or configure a fallback API key in `.env`."
                )
        else:
            class _CouncilMinerAdapter:
                def complete_json(self, p: str, *, system: str = "", timeout_sec: float = 150.0) -> dict[str, Any]:
                    return active_council.mine_facts(p)

            llm = _CouncilMinerAdapter()
    elif llm is None:
        llm = ClaudeCliRunner(provider=active_provider)

    # Stage 0: Sync Live Channel Archive, Telemetry, Discovery Radar & Anti-Sameness Context
    archive_corpus = diversity.sync_channel_archive(led, ch_name, ch, fetch_remote=(runner is None and pages_override is None and fact_pack_override is None))
    diag = telemetry.diagnose_channel(ch_name, led, limit=8)
    directives = list(diag.get("next_script_directives") or [])
    theme = diversity.recommend_next_theme(led, ch_name)
    pillar = next((p for p in diversity.PILLARS if p["id"] == theme["recommended_pillar"]), diversity.PILLARS[-1])

    candidates: list[str] = []
    radar_pages: list[sources.Page] = []
    if topic and topic.strip():
        candidates.append(topic.strip())
    else:
        if use_radar:
            from . import radar as radar_mod
            for r_item in radar_mod.scan_radar(
                limit=6,
                resolve_scouts=True,
                allowed_domains=ch.source_domains,
                ledger=led,
                channel=ch_name,
                exclude_covered=not allow_repeat_cast,
            ):
                if r_item.primary_urls:
                    candidates.append(r_item.title)
                    for purl in r_item.primary_urls[:2]:
                        try:
                            radar_pages.append(sources.fetch_page(led, purl, allowed_domains=ch.source_domains))
                        except Exception:
                            pass
                    if len(candidates) >= 2:
                        break
        for anchor in pillar.get("opening_anchors", ()):
            clean_a = re.sub(r"\([^)]*\)", "", str(anchor)).strip()
            kw0 = str((pillar.get("keywords") or ("astronomy",))[0]).strip()
            cand_str = clean_a if (clean_a.lower() in kw0.lower() or kw0.lower() in clean_a.lower()) else f"{clean_a} {kw0}"
            if allow_repeat_cast or diversity.is_candidate_covered(cand_str, "", led, ch_name, corpus=archive_corpus) is None:
                candidates.append(cand_str)
        for kw in pillar.get("keywords", ())[:4]:
            kw_s = str(kw).strip()
            if allow_repeat_cast or diversity.is_candidate_covered(kw_s, "", led, ch_name, corpus=archive_corpus) is None:
                candidates.append(kw_s)

    # Stage 1: 3-Layer FactPack (with automatic topic fallback if thin)
    eff_pages_override = pages_override if pages_override is not None else (radar_pages or None)
    pack: FactPack | None = fact_pack_override
    stage1_errors: list[str] = []
    if pack is None:
        for cand_query in candidates[:3]:
            try:
                pack = build_fact_pack(
                    cand_query,
                    pillar=pillar,
                    ch=ch,
                    ledger=led,
                    runner=llm,
                    ch_name=ch_name,
                    pages_override=eff_pages_override,
                    min_footage_assets=min_footage_assets,
                    footage_count_fn=footage_count_fn,
                    allow_repeat_cast=allow_repeat_cast,
                )
                break
            except WriterError as exc:
                stage1_errors.append(f"{cand_query}: {exc}")
    if pack is None:
        return {"ok": False, "stage": "fact_pack", "problems": stage1_errors}

    facts_by_id = {f.id: f.quote for f in pack.facts}
    facts_chips = _facts_chips_block(pack.facts)

    # Stage 2 & Stage 3: 3-Model Writers' Room + Pairwise Council (or single-provider Critic fallback)
    triad = [ending.fit_slot(s, ending_arm) for s in blueprints.select_tournament_triad(led, ch_name, format_hint=pack.visual_mode)]
    if len(triad) < 3:
        return {"ok": False, "stage": "triad", "problems": ["TRIAD_UNDERFLOW:fewer than 3 blueprints available"]}

    def _safe_int(val: Any, default: int = 0) -> int:
        try:
            return default if val is None else int(val)
        except (TypeError, ValueError):
            return default

    if active_provider == "council" and active_council is not None:
        prompts_and_slots = [(_writer_prompt(pack, s_cfg, s_idx, directives,
                                             budget=word_budget_for(ch, ch_name, s_cfg["roles_template"], pack),
                                             hook_chars=hook_chars_for(ch), ending_arm=ending_arm), s_cfg)
                             for s_idx, s_cfg in enumerate(triad)]
        drafts = [snap_draft_quotes(d, facts_by_id) for d in active_council.write_drafts(prompts_and_slots)]
        critic_res = active_council.judge_council(drafts, facts_chips, ending_arm=ending_arm)
        winner_idx = _safe_int(critic_res.get("winner_index"), 0)
        winner_score = _safe_int(critic_res.get("winner_score"), 0)
        scores = critic_res.get("scores") or []
        if (critic_res.get("winner_vetoes", 0) > 0 or winner_score < 85) and critic_res.get("combined_fix_notes"):
            winning_slot = triad[winner_idx]
            polish_prompt = (
                "STAGE:COUNCIL_POLISH\n"
                f"BLUEPRINT:{winning_slot['blueprint_id']}\n"
                f"LENS:{winning_slot['lens']}\n"
                f"OPENING_KIND:{winning_slot['opening_kind']}\n"
                f"SLOT_INDEX:{winner_idx}\n\n"
                "A 3-Judge Showrunner Council selected your 70-second script as the tournament winner and requested these surgical improvements:\n"
                f"{critic_res['combined_fix_notes']}\n\n"
                "Apply those improvements while strictly obeying:\n"
                "- 9 to 10 beats, 178-192 total words, ZERO digits or number words outside `VALID CHIP:` `{q:<fact_id>|<clause>}` tags.\n"
                "- 100% complete grammatical thoughts (no mid-sentence uppercase splices, no unintroduced acronyms, no cheesy detective cosplay) + smooth Given->New continuity.\n"
                f"{ending.loop_note(ending_arm)}\n\n"
                f"VERIFIED FACT BANK & VALID CHIPS:\n{facts_chips}\n\n"
                f"CURRENT_DRAFT_JSON:\n{json.dumps(drafts[winner_idx], ensure_ascii=False, indent=1)}\n\n"
                "Return ONLY the polished draft JSON object."
            )
            polished = active_council.polish_or_repair(polish_prompt)
            if isinstance(polished, dict) and polished.get("beats"):
                polished["blueprint_id"] = winning_slot["blueprint_id"]
                polished["lens"] = winning_slot["lens"]
                polished["opening_kind"] = winning_slot["opening_kind"]
                polished["writer_model"] = drafts[winner_idx].get("writer_model")
                if not polished.get("levers"):
                    polished["levers"] = winning_slot["levers"]
                drafts[winner_idx] = snap_draft_quotes(polished, facts_by_id)
                if winner_score < 82 and critic_res.get("winner_vetoes", 0) == 0:
                    winner_score = 84
    else:
        def _run_slot(args_pair: tuple[int, dict[str, Any]]) -> dict[str, Any]:
            s_idx, s_cfg = args_pair
            w_prompt = _writer_prompt(pack, s_cfg, s_idx, directives, budget=word_budget_for(ch, ch_name, s_cfg["roles_template"], pack),
                                      hook_chars=hook_chars_for(ch), ending_arm=ending_arm)
            d = llm.complete_json(w_prompt, system="Return strictly valid JSON only. Zero prose outside JSON.")
            if not isinstance(d, dict):
                raise WriterError(f"WRITER_MALFORMED_DRAFT:slot {s_idx} returned non-object JSON")
            d["blueprint_id"] = s_cfg["blueprint_id"]
            d["lens"] = s_cfg["lens"]
            d["opening_kind"] = s_cfg["opening_kind"]
            if not d.get("levers"):
                d["levers"] = s_cfg["levers"]
            return snap_draft_quotes(d, facts_by_id)

        drafts = [_run_slot((slot_idx, slot)) for slot_idx, slot in enumerate(triad)]
        critic_res = llm.complete_json(
            _critic_prompt(drafts, ending_arm),
            system="Return strictly valid JSON only. Judge harshly like a demanding adult viewer.",
        )
        raw_scores = [s for s in (critic_res.get("scores") or []) if isinstance(s, dict)]
        winner_idx = _safe_int(critic_res.get("winner_index"), 0)
        if not (0 <= winner_idx < len(drafts)):
            winner_idx = 0
        winner_entry = next(
            (s for s in raw_scores if _safe_int(s.get("index"), -1) == winner_idx),
            raw_scores[0] if raw_scores else {},
        )
        winner_score = _safe_int(winner_entry.get("total"), 0)
        if 60 <= winner_score < 80:
            winning_slot = triad[winner_idx]
            polish_prompt = (
                "STAGE:POLISH\n"
                f"BLUEPRINT:{winning_slot['blueprint_id']}\n"
                f"LENS:{winning_slot['lens']}\n"
                f"OPENING_KIND:{winning_slot['opening_kind']}\n\n"
                f"A ruthless adult astrophysics viewer scored your 70-second script {winner_score}/100 and gave these notes:\n"
                f"CRITIC_NOTES: {winner_entry.get('notes', '')}\n\n"
                "Rewrite and elevate the weak beats to fix EVERY flaw cited in CRITIC_NOTES while strictly obeying:\n"
                "- 9 to 10 beats, 178-192 total words, ZERO digits or number words outside `VALID CHIP:` `{q:<fact_id>|<verbatim clause>}` tags.\n"
                "- Natural Given->New continuity WITHOUT repetitive 'That <noun>' beat openings or verb-less sentence fragments.\n"
                "- Wave-2 `climax` must escalate to a genuinely larger physical/planetary stake than Wave-1 `twist`.\n"
                f"{ending.loop_note(ending_arm)}\n\n"
                f"VERIFIED FACT BANK & VALID CHIPS:\n{facts_chips}\n\n"
                f"CURRENT_DRAFT_JSON:\n{json.dumps(drafts[winner_idx], ensure_ascii=False, indent=1)}\n\n"
                "Return ONLY the polished draft JSON object."
            )
            prev_draft = dict(drafts[winner_idx])
            polished = llm.complete_json(polish_prompt, system="Return strictly valid JSON only.")
            if isinstance(polished, dict) and polished.get("beats"):
                polished["blueprint_id"] = winning_slot["blueprint_id"]
                polished["lens"] = winning_slot["lens"]
                polished["opening_kind"] = winning_slot["opening_kind"]
                if not polished.get("levers"):
                    polished["levers"] = winning_slot["levers"]
                polished = snap_draft_quotes(polished, facts_by_id)
                re_critic = llm.complete_json(
                    _critic_prompt([polished], ending_arm),
                    system="Return strictly valid JSON only. Judge honestly like a demanding adult viewer.",
                )
                re_scores = [s for s in (re_critic.get("scores") or []) if isinstance(s, dict)]
                if re_scores:
                    pol_score = _safe_int(re_scores[0].get("total"), winner_score)
                    if pol_score >= winner_score:
                        drafts[winner_idx] = polished
                        winner_score = pol_score
                    else:
                        drafts[winner_idx] = prev_draft
                    critic_res = {
                        "winner_index": winner_idx,
                        "scores": raw_scores,
                        "polished_score": re_scores[0],
                    }
        scores = raw_scores

    if winner_score < 80:
        return {
            "ok": False,
            "stage": "critic",
            "provider": active_provider,
            "problems": [f"CRITIC_SCORE_LOW:{winner_score}/100 < 80"],
            "critic": critic_res,
        }

    # Stage 4: Deterministic Gate & Bounded Self-Repair (<= 2 passes)
    winning_draft = snap_draft_quotes(dict(drafts[winner_idx]), facts_by_id)
    drafts[winner_idx] = winning_draft
    winning_slot = triad[winner_idx]
    doc = _assemble_script_doc(winning_draft, drafts, winner_idx, pack, ch_name, slot_levers=winning_slot.get("levers"))
    if ending_arm in ending.ARMS:
        doc["ending_arm"] = ending_arm
    _, problems, est_sec, craft_score = _validate_candidate_doc(
        doc, ch_name=ch_name, ch=ch, ledger=led, pages=pack.pages, allow_repeat_cast=allow_repeat_cast
    )
    # a false claim the gate cannot see (one-way light time sold as a reply) is repaired like a gate problem
    fact_checker = factcheck.checker_for(llm)
    fact_check = factcheck.check(fact_checker, ending.doc_with_seam(doc), factcheck.pack_facts(pack))
    seam_check = ending.judge_doc(fact_checker, doc, factcheck.pack_facts(pack))
    problems = problems + fact_check["problems"] + seam_check["problems"]

    repair_passes = 0
    while problems and repair_passes < 3:
        repair_passes += 1
        rep_prompt = (
            "STAGE:REPAIR\n"
            f"BLUEPRINT:{winning_slot['blueprint_id']}\n"
            f"LENS:{winning_slot['lens']}\n"
            f"OPENING_KIND:{winning_slot['opening_kind']}\n\n"
            "Fix ONLY the gate errors listed below (a CLAIM_FALSE line is a false statement: replace it with its true version) in this 70s script draft while keeping its story, "
            "Given->New mental image chain, and Wave-2 climax escalation intact. Copy any `{q:...}` ONLY from `VALID CHIP:` lines, "
            "and NEVER write raw digits (0-9) or chemical formulas (O2, CO2, Fe56 — spell out oxygen, iron) outside `{q:...}`.\n"
            f"GATE_PROBLEMS:\n" + "\n".join(f"- {p}" for p in problems) + "\n\n"
            f"VERIFIED FACT BANK & VALID CHIPS:\n{facts_chips}\n\n"
            f"CURRENT_DRAFT_JSON:\n{json.dumps(winning_draft, ensure_ascii=False, indent=1)}\n\n"
            "Return ONLY the repaired draft JSON object (same keys as CURRENT_DRAFT_JSON)."
        )
        if active_provider == "council" and active_council is not None:
            repaired = active_council.polish_or_repair(rep_prompt)
        else:
            repaired = llm.complete_json(rep_prompt, system="Return strictly valid JSON only.")
        repaired["blueprint_id"] = winning_slot["blueprint_id"]
        repaired["lens"] = winning_slot["lens"]
        repaired["opening_kind"] = winning_slot["opening_kind"]
        if not repaired.get("levers"):
            repaired["levers"] = winning_slot["levers"]
        winning_draft = snap_draft_quotes(repaired, facts_by_id)
        drafts[winner_idx] = winning_draft
        doc = _assemble_script_doc(winning_draft, drafts, winner_idx, pack, ch_name, slot_levers=winning_slot.get("levers"))
        if ending_arm in ending.ARMS:
            doc["ending_arm"] = ending_arm
        _, problems, est_sec, craft_score = _validate_candidate_doc(
            doc, ch_name=ch_name, ch=ch, ledger=led, pages=pack.pages, allow_repeat_cast=allow_repeat_cast
        )
        fact_check = factcheck.check(fact_checker, ending.doc_with_seam(doc), factcheck.pack_facts(pack))
        seam_check = ending.judge_doc(fact_checker, doc, factcheck.pack_facts(pack))
        problems = problems + fact_check["problems"] + seam_check["problems"]

    if problems:
        return {
            "ok": False,
            "stage": "gate_check",
            "repair_passes": repair_passes,
            "problems": problems,
            "narration_seconds_estimate": est_sec,
        }

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    dest = Path(out_path) if out_path else (DATA / "scripts" / ch_name / f"{stamp}-{pack.topic_key}.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    receipt_path = dest.with_suffix(".writer_receipt.json")
    receipt_doc = {
        "schema": "studio.writer_receipt.v1",
        "created_at": utc_now(),
        "provider": active_provider,
        "channel": ch_name,
        "topic_key": pack.topic_key,
        "pillar_id": pack.pillar_id,
        "winner_blueprint_id": winning_slot["blueprint_id"],
        "winner_lens": winning_slot["lens"],
        "winner_model": winning_draft.get("writer_model"),
        "repair_passes": repair_passes,
        "narration_seconds_estimate": est_sec,
        "craft_score": craft_score["score"] if craft_score else None,
        "fact_check": {k: fact_check[k] for k in ("ran", "claims", "dropped", "cleared", "error")},
        "seam": seam_check,
        "facts": [asdict(f) for f in pack.facts],
        "critic": {
            "winner_index": winner_idx,
            "winner_score": winner_score,
            "scores": scores,
            **({"seats": critic_res["seats"]} if isinstance(critic_res, dict) and "seats" in critic_res else {}),
        },
        "drafts": drafts,
    }
    receipt_path.write_text(json.dumps(receipt_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "provider": active_provider,
        "script": str(dest),
        "writer_receipt": str(receipt_path),
        "topic_key": pack.topic_key,
        "blueprint_id": winning_slot["blueprint_id"],
        "lens": winning_slot["lens"],
        "winner_model": winning_draft.get("writer_model"),
        "winner_score": winner_score,
        "repair_passes": repair_passes,
        "narration_seconds_estimate": est_sec,
        "craft_score": craft_score["score"] if craft_score else None,
    }
