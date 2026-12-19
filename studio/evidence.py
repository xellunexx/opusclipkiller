"""Evidence gate v3: numbers are computed or quoted, never typed.

v1/v2 tried to recognise every way free English can state a quantity and prove each one against numbers pulled from
whole pages. Two adversarial reviews confirmed 30, then 44 holes (2026-12-04): a recogniser over natural language
never becomes complete. v3 removes the recogniser. A number, date, unit or direction reaches a viewer only through:

  {d:<visual id>.<field>}  a phrase the CLI writes from the BLS series that visual draws: the value, unit, month,
                           direction and base are all inside the phrase ("rose from $1.20 in June 2019 to $6.23 a
                           dozen in March 2025"), formatted by values.fmt, the formatter the chart draws with;
  {q:<fact id>|<clause>}   a clause of the fact's verbatim page quote, inserted as the page's own characters,
                           bounded at clause edges so its modifiers ("up to", "down from") travel with the number.

Text outside placeholders ("free text") may carry no digit, number word, quantity phrase, month name, and next to a
value no relation word, negation or time word. Free words must be in the voice engine's own dictionary or on a cited
page, so a misspelt number ("fourty") the voice would still read as a number is refused.

Pure function of (script, channel config, series points, fetched pages). No network here."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from .sources import SUP_CLOSE, SUP_OPEN, Page, find_quote, norm
from .values import fmt, month_label, month_name

EVIDENCE_VERSION = 3
EXPANDED_SCHEMA = "studio.expanded.v1"

# ---- closed lists ----------------------------------------------------------------------------------------------
NUMBER_WORDS = frozenset("""zero two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen
sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million
billion trillion quadrillion zillion gazillion bazillion jillion umpteen umpteenth nil nought naught zilch
second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth
sixteenth seventeenth eighteenth nineteenth twentieth thirtieth fortieth fiftieth sixtieth seventieth eightieth
ninetieth hundredth thousandth millionth billionth trillionth nth half halves halved halving halfway double doubled
doubles doubling triple tripled triples tripling quadruple quadrupled quintuple quintupled twice thrice twofold
threefold fourfold fivefold sixfold sevenfold eightfold ninefold tenfold hundredfold thousandfold manyfold multifold
quartet fiver tenner""".split())
ONE_OK = frozenset({("one", "of"), ("no", "one"), ("one", "another"), ("the", "one"), ("this", "one"),
                    ("that", "one")})
QUANTITY_NOUNS = frozenset("""dollar buck cent penny nickel dime quarter grand percent percentage point dozen couple
pair trio score decade century millennium fortnight year month week day hour minute second mile kilometer kilometre
meter metre foot feet inch yard pound ounce ton tonne gram kilogram liter litre gallon degree digit""".split())
A_WORDS = frozenset({"a", "an", "one", "single"})
MONTH_WORDS = frozenset("""january february april june july august september october november december jan feb apr
jun jul aug sep sept oct nov dec""".split())
MONTH_CASED = frozenset({"May", "MAY", "March", "MARCH"})
# 'May'/'March' are also a modal and a verb, and Title Case capitalises them: the month needs a date context
_CASED_MONTH_DATED = re.compile(
    r"(?i:\b(?:in|by|since|until|till|of|from|through|before|after|during|early|late|mid|last|next|this))[\s-]+"
    r"(?:May|MAY|March|MARCH)\b|\b(?:May|MAY|March|MARCH)\s+\d|\d(?:st|nd|rd|th)?\s+(?:of\s+)?(?:May|March)\b")
TIME_WORDS = frozenset("""today now currently current nowadays presently yesterday tomorrow tonight recently recent
lately latest ago still anymore soon spring summer autumn winter""".split())
TIME_AFTER = frozenset("year month week season quarter decade century time".split())
NEGATORS = frozenset("""not never no nor neither none nobody nothing nowhere without hardly barely scarcely
cannot""".split())
PRE_MOD = frozenset("""about above almost approximately around as below beyond circa exceeding least minus most nearly
negative over plus roughly some than under upward upwards within""".split())
PRE_MOD2 = frozenset({("up", "to"), ("close", "to"), ("upwards", "of"), ("excess", "of"), ("short", "of"),
                      ("shy", "of"), ("out", "of"), ("north", "of"), ("south", "of")})
PRE_REL = frozenset("from to by between versus vs".split())
POST_WORDS = frozenset("""per each apiece every a an more less fewer higher lower cheaper dearer ago earlier later
above below over under than plus minus off""".split()) | QUANTITY_NOUNS | {q + "s" for q in QUANTITY_NOUNS} \
    | NUMBER_WORDS
FREE_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz .,;:!?'\"-()’‘“”–—…")
TAG_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz -'")
# operator 2026-12-18: the title, the hook and the description may carry emojis; they are never spoken and a label
# never holds one. An emoji is a pictograph (Unicode "So"), a skin-tone modifier, or the joiner/selector that builds one.
EMOJI_KINDS = frozenset({"title", "hook", "description"})


def is_emoji(c: str) -> bool:
    return unicodedata.category(c) == "So" or 0x1F3FB <= ord(c) <= 0x1F3FF or c in "‍️"
SPAN_CHARS = FREE_CHARS | frozenset("0123456789$%°/&+×−")

PH_RE = re.compile(r"\{(d|q|p):([^{}]*)\}")
D_RE = re.compile(r"^([a-z][a-z0-9_]{0,23})\.(from|to|move|change|pct|times|from_value|to_value|range|change_short|"
                  r"pct_short)$")
Q_RE = re.compile(r"^([a-z][a-z0-9_]{0,23})\|([^{}|\\\n]{1,200})$")
SPOKEN_FIELDS = frozenset({"from", "to", "move", "change", "pct", "times"})
NAME_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*")
WORD_RE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")
TTS_MARKUP_RE = re.compile(r"\[[^\]]*\]\([^)]*\)")
CLAUSE_OPEN = frozenset(",;:()[]—–\"“‘.!?")
END_RE = re.compile(r"^[\"”’')\]]*(?:$|[;:!?]|,(?=[\"”’']*(?:\s|$))|\.(?=\s|$|[\"”’')\]])|[)\]]|\s+[(\[–—]|\s+-\s)")
SENT_RE = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+")
CLAUSE_RE = re.compile(r"[,;:()!?]|[–—]|\s-\s|\.(?=\s|$)")
SENTINEL = "{}"
SENTINEL_RE = re.compile(r"(\d+)")

HINTS = {
    "PLACEHOLDER_SYNTAX": "write {d:<visual id>.<field>} or {q:<fact id>|<clause of its quote>}",
    "PLACEHOLDER_UNKNOWN_ID": "use the id of a counter/line/compare visual or of a fact in this script",
    "PLACEHOLDER_NOT_ALLOWED": "this field may not hold that placeholder (see the brief's surface table)",
    "HEADLINE_FIELD_IN_PROSE": "narration and description use from/to/move/change/pct/times",
    "LABEL_OTHER_VISUAL": "a label may only show its own visual's values",
    "PLACEHOLDER_GLUED": "put a space or punctuation around every placeholder",
    "PLACEHOLDER_NO_CHANGE": "the two drawn months have the same value; pick other months",
    "TIMES_NEEDS_RISE": "'times' only for a rise of at least 1.1x; use pct for falls",
    "FREE_CHAR": "no digits or symbols outside placeholders; numbers come from {d:...} or {q:...}",
    "FREE_DIGIT": "a name with digits must appear exactly like this in a cited quote",
    "FREE_WORD_UNKNOWN": "use a plain dictionary word, or a word from a cited page",
    "FREE_NUMBER_WORD": "quote the page clause that says it, or reword ('the other', 'both')",
    "FREE_QUANTITY": "no 'a/one + unit' in your own words; quote the clause or use a {d:...} field",
    "FREE_DATE": "dates come inside {d:...} phrases or quoted clauses; remove the month",
    "TIME_WORD_NEAR_VALUE": "the phrase already says its month; remove the time word or split the sentence",
    "NEGATION_NEAR_VALUE": "do not negate a value; state what the data says",
    "PRE_WORD": "the CLI writes relations; use {d:ID.move}/{d:ID.change}/{d:ID.pct} or a verb such as 'hit'",
    "POST_WORD": "the unit and month are inside the phrase; do not add comparisons or units after it",
    "TTS_MARKUP": "no [text](...) markup",
    "SERIES_NOT_IN_TABLE": "use a series listed in channels.yaml (studio series --id prints the row)",
    "SERIES_NOUN_MISSING": "name the product in the same sentence (one of the series' nouns)",
    "SERIES_NOUN_OTHER": "another product's noun is in the same clause; split the sentence",
    "SOURCE_NO_TEXT": "the page gave no readable text (a bot check or a script-only page); cite another copy of the source",
    "QUOTE_NOT_ON_PAGE": "copy 1-3 whole sentences of one paragraph exactly as `studio source` prints them",
    "SPAN_NOT_IN_QUOTE": "the clause must be copied exactly from the fact's quote",
    "PARAPHRASE_NUMBER_NOT_IN_QUOTE": "a paraphrase may only say numbers its fact's page quote says; quote it instead",
    "PARAPHRASE_DROPS_MODIFIER": "keep the quote's word before that number ('approximately', 'more than', 'up to')",
    "PARAPHRASE_WORD_UNKNOWN": "use a plain dictionary word, or a word from a cited page",
    "FACT_UNUSED":"quote a clause of this fact somewhere (narration, title, banner or description), or delete it",
    "SPAN_AMBIGUOUS": "the clause occurs twice in the quote; make it longer",
    "SPAN_CROSSES_SENTENCE": "a clause stays inside one sentence of the quote",
    "SPAN_START_NOT_CLAUSE": "start the clause after a comma, colon, dash, bracket or at the quote start",
    "SPAN_END_NOT_CLAUSE": "end the clause at a comma, semicolon, dash, bracket or sentence end",
    "SPAN_CHAR": "this clause holds characters that cannot be shown or spoken safely; pick another",
    "SPAN_SUPSUB": "superscripts and subscripts cannot be quoted",
    "EXCERPT_NOT_SPOKEN_IN_BEAT": "a card/hook excerpt must be part of a clause spoken in the same beat",
    "EXCERPT_CUTS_TOKEN": "start the excerpt at a whole word",
    "EXCERPT_END_NOT_CLAUSE": "end the excerpt at the clause end",
    "EXCERPT_DROPS_MODIFIER": "keep the word before the number ('up to', 'about') in the excerpt",
    "EXCERPT_DROPS_RANGE": "keep both ends of the range in the excerpt",
    "TITLE_LEN": "title is 10-100 characters after expansion",
    "HOOK_LEN": "hook is at most 40 characters after expansion",
    "CARD_WORDS": "a card is 1-8 words after expansion",
    "CARD_LEN": "a card is at most 60 characters after expansion",
    "LABEL_LEN": "a label is at most 28 characters after expansion",
    "DESCRIPTION_TOO_LONG": "shorten the description or use fewer facts",
    "QUOTE_SUPSUB": "this sentence has a superscript/subscript; quote another",
}


def problem(code: str, where: str, detail: str = "") -> str:
    hint = HINTS.get(code)
    return f"{code}:{where}" + (f":{detail}" if detail else "") + (f" | fix: {hint}" if hint else "")


# ---- the voice engine's dictionary (offline) --------------------------------------------------------------------
@lru_cache(maxsize=1)
def dictionary() -> frozenset[str]:
    """misaki us_gold + us_silver: the words Kokoro reads from its lexicon (anything else goes to the letter-to-sound
    fallback, which reads 'fourty' exactly like 'forty')."""
    import misaki

    base = Path(misaki.__file__).parent / "data"
    words: set[str] = set()
    for f in ("us_gold.json", "us_silver.json"):
        words |= {k.lower() for k in json.loads((base / f).read_text(encoding="utf-8"))}
    return frozenset(words)


SUFFIXES = (("'s", ""), ("s", ""), ("es", ""), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e"), ("ies", "y"))


def known_word(w: str, page_words: frozenset[str] | set[str], words: frozenset[str] | None = None) -> bool:
    words = dictionary() if words is None else words
    w = w.lower().replace("’", "'")
    if w in words or w in page_words:
        return True
    return any(w.endswith(s) and (w[: -len(s)] + r) in words for s, r in SUFFIXES)


def lemma_forms(w: str) -> set[str]:
    w = w.lower()
    out = {w}
    for s, r in (("s", ""), ("es", ""), ("ies", "y"), ("ed", ""), ("ing", "")):
        if w.endswith(s):
            out.add(w[: -len(s)] + r)
    return out


# ---- data expansions ---------------------------------------------------------------------------------------------
def _dec(v: str) -> Decimal:
    return Decimal(v.replace("$", "").replace(",", ""))


def expand_data(row, pts: dict[str, float], vis, fld: str) -> tuple[str, dict[str, int], str | None]:
    """(text, char offsets of the from/to values inside it, error code). Derived values use the DISPLAYED endpoints
    (what the chart draws), computed in Decimal."""
    kind, unit_phrase = row.kind, row.unit_phrase
    v0, v1 = fmt(pts[vis.from_date], kind), fmt(pts[vis.to_date], kind)
    d0, d1 = month_name(vis.from_date), month_name(vis.to_date)
    a, b = _dec(v0), _dec(v1)
    up = f" {unit_phrase}" if unit_phrase else ""
    if fld in ("from", "to", "from_value", "to_value", "range"):
        if fld == "from":
            return f"{v0}{up} in {d0}", {"from": 0}, None
        if fld == "to":
            return f"{v1}{up} in {d1}", {"to": 0}, None
        if fld == "from_value":
            return v0, {"from": 0}, None
        if fld == "to_value":
            return v1, {"to": 0}, None
        return f"{v0} to {v1}", {"from": 0, "to": len(v0) + 4}, None
    if a == b or a == 0:
        return "", {}, "PLACEHOLDER_NO_CHANGE"
    direction = "up" if b > a else "down"
    amount = abs(b - a)
    amt = f"${amount:,.2f}" if kind == "currency" else f"{amount:,.1f} points"
    p = abs(b / a - 1) * 100
    q1 = p.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if q1 == 0:
        return "", {}, "PLACEHOLDER_NO_CHANGE"
    pct = f"{q1}%" if q1 < 10 else f"{p.quantize(Decimal('1'), rounding=ROUND_HALF_UP)}%"
    if fld == "move":
        head = f"{'rose' if b > a else 'fell'} from "
        mid = f"{head}{v0} in {d0} to "
        return f"{mid}{v1}{up} in {d1}", {"from": len(head), "to": len(mid)}, None
    if fld == "change":
        return f"{direction} {amt} from {d0} to {d1}", {}, None
    if fld == "pct":
        return f"{direction} {pct} from {d0} to {d1}", {}, None
    if fld == "change_short":
        return f"{direction} {amt}", {}, None
    if fld == "pct_short":
        return f"{direction} {pct}", {}, None
    # times
    r = (b / a).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if b <= a or r < Decimal("1.1"):
        return "", {}, "TIMES_NEEDS_RISE"
    return f"{r} times as {'much' if kind == 'currency' else 'high'} in {d1} as in {d0}", {}, None


# ---- quote spans -------------------------------------------------------------------------------------------------
def _locate(haystack: str, needle: str, words: frozenset[str]) -> tuple[int, int, str] | None | str:
    """Find needle in haystack (normalised, case-sensitive; the first letter may differ in case when the first token is
    a dictionary word, trailing punctuation aside). Returns (start, end) in haystack chars, 'AMBIGUOUS', or None."""
    nh, ih = norm(haystack)
    nn, _ = norm(needle)
    if not nn:
        return None
    cands = [nn]
    first = re.match(r"([^\W\d_]*)[^\w\s]*$", nn.split(" ")[0])   # the word, then only trailing punctuation ("Dark,")
    first = first.group(1) if first else ""
    if first and known_word(first.lower(), frozenset(), words):   # same notion of a word as the free check
        cands.append(nn[0].swapcase() + nn[1:])
    for c in cands:
        k = nh.find(c)
        if k < 0:
            continue
        if nh.find(c, k + 1) >= 0:
            return "AMBIGUOUS"
        return ih[k], ih[k + len(c) - 1] + 1, c
    return None


def span_problems(quote: str, span: str, where: str, words: frozenset[str]) -> tuple[list[str], str | None]:
    """(problems, the page's own characters of the span)."""
    loc = _locate(quote, span, words)
    if loc is None:
        return [problem("SPAN_NOT_IN_QUOTE", where, repr(span))], None
    if loc == "AMBIGUOUS":
        return [problem("SPAN_AMBIGUOUS", where, repr(span))], None
    a, b, matched = loc
    sub = quote[a:b]
    if matched != norm(span)[0] and sub:
        sub = sub[0].swapcase() + sub[1:]   # the writer's case for a leading dictionary word ('the corona')
    probs = []
    if SUP_OPEN in sub or SUP_CLOSE in sub:
        probs.append(problem("SPAN_SUPSUB", where, repr(span)))
    if any(s.strip() for s in re.split(r"(?<=[.!?])[\"'”’)\]]*\s+(?=[\"'“‘(\[]?[A-Z0-9])", sub)[1:]):
        probs.append(problem("SPAN_CROSSES_SENTENCE", where, repr(span)))
    if a > 0:
        before = quote[:a]
        pre = before.rstrip()
        glued = not (before[-1].isspace() or before[-1] in "([\"“‘'")
        if glued or (pre and pre[-1] not in CLAUSE_OPEN and not pre.endswith(" -")):
            probs.append(problem("SPAN_START_NOT_CLAUSE", where, repr(span)))
    if not END_RE.match(quote[b:]):
        probs.append(problem("SPAN_END_NOT_CLAUSE", where, repr(span)))
    bad = sorted({c for c in sub if not (c in SPAN_CHARS or c.isalpha())})
    if bad:
        probs.append(problem("SPAN_CHAR", where, repr(bad)))
    return probs, sub


def paraphrase_problems(quote: str, span: str, where: str, ctx: "Ctx") -> list[str]:
    """A fact said in other words stays true: every number in it (digits or number word) stands in the page quote, a
    modifier the quote puts right before a number comes with it, and every other word is a known word."""
    probs = []
    strip = ".,;:!?()[]\"“”‘’'"
    qtoks = [t.strip(strip) for t in quote.split()]
    qwords = {w.lower() for w in WORD_RE.findall(quote)}
    stoks = [t.strip(strip) for t in span.split()]
    for j, tok in enumerate(stoks):
        if any(c.isdigit() for c in tok):
            if tok not in qtoks:
                probs.append(problem("PARAPHRASE_NUMBER_NOT_IN_QUOTE", where, repr(tok)))
                continue
            k = qtoks.index(tok)
            mod = qtoks[k - 1].lower() if k else ""
            if mod in PRE_MOD and (j == 0 or stoks[j - 1].lower() != mod):
                probs.append(problem("PARAPHRASE_DROPS_MODIFIER", where, f"{mod!r} before {tok}"))
    for w in WORD_RE.findall(span.replace("-", " ")):
        lw = w.lower().replace("’", "'")
        if lemma_forms(lw) & NUMBER_WORDS:
            if lw not in qwords:
                probs.append(problem("PARAPHRASE_NUMBER_NOT_IN_QUOTE", where, repr(w)))
        elif not known_word(lw, ctx.page_words, ctx.words) and lw not in qwords:
            probs.append(problem("PARAPHRASE_WORD_UNKNOWN", where, repr(w)))
    return probs


def excerpt_problems(full: str, ex: str, where: str, words: frozenset[str]) -> tuple[list[str], str | None]:
    """A card/hook excerpt of a clause spoken in the same beat: starts at a whole word, ends at a clause end, and does
    not drop a modifier or the other end of a range."""
    loc = _locate(full, ex, words)
    if loc is None or loc == "AMBIGUOUS":
        return [problem("EXCERPT_NOT_SPOKEN_IN_BEAT", where, repr(ex))], None
    a, b, _ = loc
    sub = full[a:b]
    if not END_RE.match(full[b:]):
        return [problem("EXCERPT_END_NOT_CLAUSE", where, repr(ex))], None
    if a == 0:
        return [], sub
    if not full[a - 1].isspace():
        return [problem("EXCERPT_CUTS_TOKEN", where, repr(ex))], None
    toks = [t.strip(".,;:()\"'“”‘’").lower() for t in full[:a].split()]
    t1 = toks[-1] if toks else ""
    t2 = toks[-2] if len(toks) > 1 else ""
    if t1 in PRE_MOD or t1 in NEGATORS or t1.endswith("n't") or (t2, t1) in PRE_MOD2:
        return [problem("EXCERPT_DROPS_MODIFIER", where, repr(t1))], None
    raw_last = full[:a].split()[-1] if full[:a].split() else ""
    in_paren_alias = t1 == "or" and "(" in raw_last and ")" not in raw_last
    prev_tail = toks[-3:-1]
    if not in_paren_alias and t1 in ("of", "and", "or", "to", "through", "-", "–") and any(
        any(c.isdigit() for c in x) or x in NUMBER_WORDS for x in prev_tail
    ):
        return [problem("EXCERPT_DROPS_RANGE", where, f"{' '.join(prev_tail)} {t1}".strip())], None
    return [], sub


# ---- the expanded script -----------------------------------------------------------------------------------------
@dataclass
class Slot:
    surface: str
    kind: str              # data | quote
    ref: str               # visual id or fact id
    field: str             # data field, or 'span' / 'excerpt'
    char_start: int
    char_end: int
    values: dict[str, int] = field(default_factory=dict)   # 'from'/'to' -> char offset of that value (data)
    keep_case_from: int | None = None                      # char offset from which the page's case is kept


@dataclass
class Expanded:
    surfaces: dict[str, str] = field(default_factory=dict)
    display: dict[str, str] = field(default_factory=dict)
    slots: list[Slot] = field(default_factory=list)
    facts: list[dict[str, Any]] = field(default_factory=list)
    series: dict[str, dict[str, Any]] = field(default_factory=dict)
    cli_lines: dict[str, Any] = field(default_factory=dict)

    def to_json(self, script_sha256: str) -> bytes:
        doc = {"schema": EXPANDED_SCHEMA, "script_sha256": script_sha256, "evidence_version": EVIDENCE_VERSION,
               "surfaces": self.surfaces, "display": self.display, "slots": [asdict(s) for s in self.slots],
               "facts": self.facts, "series": self.series, "cli_lines": self.cli_lines}
        return json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def slots_for(self, surface: str) -> list[Slot]:
        return [s for s in self.slots if s.surface == surface]

    def apply(self, script):
        """A Script-shaped deep copy carrying the expanded strings (what TTS, captions, charts and publish use)."""
        s = script.model_copy(deep=True)
        g = self.surfaces
        s.title, s.hook_text, s.description = g["title"], g["hook_text"], g["description"]
        if "ask" in g:
            s.ask = g["ask"]
        s.tags = [g[f"tag[{k}]"] for k in range(len(script.tags))]
        for i, b in enumerate(s.beats, 1):
            b.text = g[f"beat[{i}].text"]
            if b.visual is not None:
                if b.visual.label is not None:
                    b.visual.label = g[f"beat[{i}].label"]
                if b.visual.text is not None:
                    b.visual.text = g[f"beat[{i}].card"]
            if getattr(b, "insert", None) is not None and b.insert.kind == "hf_compare":
                ikey = f"beat[{i}].insert_figure"
                if ikey in g:
                    b.insert.compare.figure = g[ikey]
        return s


@dataclass
class Ctx:
    row_of: dict[str, Any]                 # series id -> SeriesRow
    pts: dict[str, dict[str, float]]       # series id -> {ym: value}
    visuals: dict[str, Any]                # visual id -> Visual
    quotes: dict[str, str]                 # fact id -> page quote text
    quote_tokens: set[str]
    page_words: frozenset[str]
    words: frozenset[str]


def _surface_kind(key: str) -> str:
    if key.startswith("beat[") and key.endswith(".text"):
        return "narration"
    if key.endswith(".insert_figure"):
        return "hook"
    for k in ("label", "card", "mark"):
        if f".{k}" in key:
            return k
    if key.startswith("tag["):
        return "tag"
    return {"hook_text": "hook", "ask": "hook"}.get(key, key)


def _slot_is_dated(kind: str, exp: str, has_series: bool) -> bool:
    """True when a placeholder represents a dated BLS series value or a historical calendar year/month quote.
    Undated physical measurements on mode_b ('20,000 years', '1.4 million kilometers') are timeless constants, so
    ongoing present-tense immediacy ('right now', 'tonight') does not misdate them."""
    if kind == "data" or has_series:
        return True
    if re.search(r"\b(?:1[5-9]|2[0-2])\d{2}s?\b", exp):
        return True
    for tok in WORD_RE.findall(exp):
        if tok.lower() in MONTH_WORDS or (tok in MONTH_CASED and _CASED_MONTH_DATED.search(exp)):
            return True
    return False


def _check_string(key: str, text: str, ctx: Ctx, ex: Expanded, *, own_visual=None, spoken: dict | None = None,
                  spoken_out: dict | None = None) -> list[str]:
    """Expand one surface string and run the placeholder, free-text, clause and series-noun rules on it."""
    kind = _surface_kind(key)
    headline = kind in ("title", "hook", "card", "label")
    probs: list[str] = []
    for c in text:
        if c in "   ":
            text = text.replace(c, " ")
    if "{" in PH_RE.sub("", text) or "}" in PH_RE.sub("", text):
        probs.append(problem("PLACEHOLDER_SYNTAX", key, "unmatched brace"))
    segs: list[tuple[str, str, str, Any]] = []   # (kind, raw, expanded, info)
    pos = 0
    for m in PH_RE.finditer(text):
        if m.start() > pos:
            segs.append(("free", text[pos:m.start()], text[pos:m.start()], None))
        pos = m.end()
        typ, body = m.group(1), m.group(2)
        if kind in ("mark", "tag"):
            probs.append(problem("PLACEHOLDER_NOT_ALLOWED", key, m.group(0)))
            segs.append(("bad", m.group(0), "", None))
            continue
        if typ == "d":
            dm = D_RE.match(body)
            if not dm:
                probs.append(problem("PLACEHOLDER_SYNTAX", key, m.group(0)))
                segs.append(("bad", m.group(0), "", None))
                continue
            vid, fld = dm.groups()
            vis = ctx.visuals.get(vid)
            if vis is None:
                probs.append(problem("PLACEHOLDER_UNKNOWN_ID", key, vid))
                segs.append(("bad", m.group(0), "", None))
                continue
            if fld not in SPOKEN_FIELDS and not headline:
                probs.append(problem("HEADLINE_FIELD_IN_PROSE", key, f"{vid}.{fld}"))
            if kind == "label" and (vid != own_visual or fld in SPOKEN_FIELDS):
                probs.append(problem("LABEL_OTHER_VISUAL", key, f"{vid}.{fld}"))
            row = ctx.row_of.get(vis.series)
            pts = ctx.pts.get(vis.series, {})
            if row is None or vis.from_date not in pts or vis.to_date not in pts:
                segs.append(("bad", m.group(0), "", None))
                continue   # SERIES_NOT_IN_TABLE / NO_BLS_VALUE are reported once per visual
            exp, offs, err = expand_data(row, pts, vis, fld)
            if err:
                probs.append(problem(err, key, f"{vid}.{fld}"))
            segs.append(("data", m.group(0), exp, (vid, fld, vis.series, offs)))
            continue
        qm = Q_RE.match(body)
        if qm and typ == "p":   # a recorded take's own words for a fact (operator 2026-12-18)
            fid, span = qm.groups()
            quote = ctx.quotes.get(fid)
            if quote is None:
                probs.append(problem("PLACEHOLDER_UNKNOWN_ID", key, fid))
                segs.append(("bad", m.group(0), "", None))
                continue
            probs += paraphrase_problems(quote, span, f"{key}:{fid}", ctx)
            if kind == "narration" and spoken_out is not None:
                spoken_out.setdefault(fid, []).append(span)
            segs.append(("quote", m.group(0), span, (fid, "paraphrase")))
            continue
        if not qm:
            probs.append(problem("PLACEHOLDER_SYNTAX", key, m.group(0)))
            segs.append(("bad", m.group(0), "", None))
            continue
        fid, span = qm.groups()
        if kind == "label":
            probs.append(problem("PLACEHOLDER_NOT_ALLOWED", key, m.group(0)))
        quote = ctx.quotes.get(fid)
        if quote is None:
            probs.append(problem("PLACEHOLDER_UNKNOWN_ID", key, fid))
            segs.append(("bad", m.group(0), "", None))
            continue
        sp, sub = span_problems(quote, span, f"{key}:{fid}", ctx.words)
        how = "span"
        if sp and kind in ("card", "hook"):
            # a card/hook may also show an excerpt of a clause spoken in its beat. When the excerpt sits inside a
            # spoken clause but breaks a rule, that specific rule is the writer's fix (EXCERPT_CUTS_TOKEN, ..._DROPS_
            # MODIFIER), not the generic 'not spoken' (third-pass finding: the specific code was discarded)
            specific: list[str] = []
            for full in (spoken or {}).get(fid, []):
                ep, esub = excerpt_problems(full, span, f"{key}:{fid}", ctx.words)
                if not ep:
                    sp, sub, how = [], esub, "excerpt"
                    break
                if not ep[0].startswith("EXCERPT_NOT_SPOKEN_IN_BEAT:"):
                    specific = specific or ep
            else:
                sp = specific or sp + [problem("EXCERPT_NOT_SPOKEN_IN_BEAT", f"{key}:{fid}", repr(span))]
        probs += sp
        if not sp and kind == "narration" and spoken_out is not None:
            spoken_out.setdefault(fid, []).append(sub)
        segs.append(("quote", m.group(0), sub or "", (fid, how)))
    if pos < len(text):
        segs.append(("free", text[pos:], text[pos:], None))

    expanded = "".join(s[2] for s in segs)
    if TTS_MARKUP_RE.search(expanded):
        probs.append(problem("TTS_MARKUP", key))

    # placeholder glue (before / after) and the word directly before / after a value
    for i, (k, raw, exp, info) in enumerate(segs):
        if k not in ("data", "quote"):
            continue
        prev = segs[i - 1][2] if i > 0 else ""
        nxt = segs[i + 1][2] if i + 1 < len(segs) else ""
        if prev and not (prev[-1].isspace() or prev[-1] in "(\"“‘"):
            probs.append(problem("PLACEHOLDER_GLUED", key, f"before {raw[:40]}"))
        if nxt and not (nxt[0].isspace() or nxt[0] in ".,;:!?)\"”’"):
            probs.append(problem("PLACEHOLDER_GLUED", key, f"after {raw[:40]}"))
        if i > 0 and segs[i - 1][0] == "free" and re.search(r"[A-Za-z’']+[ \t]+$", prev):
            ws = [w.lower().replace("’", "'") for w in WORD_RE.findall(prev)]
            t1, t2 = ws[-1], (ws[-2] if len(ws) > 1 else "")
            if t1 in PRE_MOD or t1 in PRE_REL or (t2, t1) in PRE_MOD2:
                probs.append(problem("PRE_WORD", key, f"{t1!r} before {raw[:40]}"))
        if i + 1 < len(segs) and segs[i + 1][0] == "free":
            mm = re.match(r"[ \t]+([A-Za-z’']+)", nxt)
            if mm and mm.group(1).lower() in POST_WORDS:
                probs.append(problem("POST_WORD", key, f"{mm.group(1)!r} after {raw[:40]}"))

    # free text: characters, names with digits, dictionary, number words, quantities, months
    free = " ".join(s[2] for s in segs if s[0] == "free")
    if kind in EMOJI_KINDS:
        free = "".join(" " if is_emoji(c) else c for c in free)
    free_raw = free
    allowed = TAG_CHARS if kind == "tag" else FREE_CHARS
    for nm in NAME_RE.finditer(free):
        tok = nm.group(0)
        if any(c.isdigit() for c in tok):
            base = re.sub(r"['’]s$", "", tok)
            m2 = re.match(r"^(.*?\d[A-Za-z0-9]*(?:-[A-Za-z0-9]*\d[A-Za-z0-9]*)*)(?:-[A-Za-z]+)+$", base)
            if base in ctx.quote_tokens:
                free = free.replace(tok, " ", 1)
            elif m2 and m2.group(1) in ctx.quote_tokens:
                # Strip only the verified identifier prefix; never erase trailing "-billion-miles-..." suffixes
                suffix = tok[len(m2.group(1)):].lstrip("-")
                free = free.replace(tok, f" {suffix} ", 1)
            else:
                probs.append(problem("FREE_DIGIT", key, repr(tok)))
                free = free.replace(tok, " ", 1)
    bad = sorted({c for c in free if c not in allowed})
    if bad:
        probs.append(problem("FREE_CHAR", key, repr(bad)))
    toks = WORD_RE.findall(free.replace("-", " "))
    low = [t.lower().replace("’", "'") for t in toks]
    for j, (t, w) in enumerate(zip(toks, low)):
        if not known_word(w, ctx.page_words, ctx.words):
            probs.append(problem("FREE_WORD_UNKNOWN", key, repr(t)))
        if lemma_forms(w) & NUMBER_WORDS:
            probs.append(problem("FREE_NUMBER_WORD", key, repr(t)))
        if w == "one":
            prv = low[j - 1] if j else ""
            nx = low[j + 1] if j + 1 < len(low) else ""
            if (w, nx) not in ONE_OK and (prv, w) not in ONE_OK:
                probs.append(problem("FREE_NUMBER_WORD", key, "'one'"))
        if w in A_WORDS and any(lemma_forms(x) & QUANTITY_NOUNS for x in low[j + 1:j + 3]):
            probs.append(problem("FREE_QUANTITY", key, " ".join(toks[j:j + 3])))
        if w in MONTH_WORDS or (t in MONTH_CASED and _CASED_MONTH_DATED.search(free_raw)):
            probs.append(problem("FREE_DATE", key, repr(t)))

    # clauses around values (time words, negation, other products) and the series noun of each sentence
    skel, phs = "", []
    for k, raw, exp, info in segs:
        if k == "free":
            skel += exp
        elif k in ("data", "quote"):
            skel += " " + SENTINEL.format(len(phs)) + " "
            phs.append((k, info, exp))
    for sent in SENT_RE.split(skel):
        sent_ph = [int(x) for x in SENTINEL_RE.findall(sent)]
        sent_words = {w.lower() for w in WORD_RE.findall(SENTINEL_RE.sub(" ", sent).replace("-", " "))}
        for pi in sent_ph:
            k, info, _ = phs[pi]
            if k == "data":
                row = ctx.row_of[info[2]]
                if not set(row.nouns) & sent_words:
                    probs.append(problem("SERIES_NOUN_MISSING", key, info[2]))
        clauses = CLAUSE_RE.split(sent)
        sent_dated = any(_slot_is_dated(phs[pi][0], phs[pi][2], bool(ctx.row_of)) for pi in sent_ph)
        if sent_dated and len(clauses) > 1 and not SENTINEL_RE.findall(clauses[0]):
            lead_w = [w.lower().replace("’", "'") for w in WORD_RE.findall(clauses[0])]
            if len(lead_w) <= 4:
                for n, w in enumerate(lead_w):
                    if w in TIME_WORDS or (
                        w in ("this", "last", "next") and n + 1 < len(lead_w) and lead_w[n + 1] in TIME_AFTER
                    ):
                        probs.append(problem("TIME_WORD_NEAR_VALUE", key, repr(w)))
        for clause in clauses:
            cph = [int(x) for x in SENTINEL_RE.findall(clause)]
            if not cph:
                continue
            cw = [w.lower().replace("’", "'") for w in WORD_RE.findall(SENTINEL_RE.sub(" ", clause))]
            clause_dated = any(_slot_is_dated(phs[pi][0], phs[pi][2], bool(ctx.row_of)) for pi in cph)
            for n, w in enumerate(cw):
                if w in NEGATORS or w.endswith("n't"):
                    probs.append(problem("NEGATION_NEAR_VALUE", key, repr(w)))
                if clause_dated and (
                    w in TIME_WORDS or (w in ("this", "last", "next") and n + 1 < len(cw) and cw[n + 1] in TIME_AFTER)
                ):
                    probs.append(problem("TIME_WORD_NEAR_VALUE", key, repr(w)))
            for pi in cph:
                k, info, _ = phs[pi]
                if k == "data":
                    for sid, row in ctx.row_of.items():
                        if sid != info[2] and set(row.nouns) & set(cw):
                            probs.append(problem("SERIES_NOUN_OTHER", key, sid))
    if kind == "label" and own_visual is not None:
        own_row = ctx.row_of.get(ctx.visuals[own_visual].series)
        lw = {w.lower() for w in WORD_RE.findall(SENTINEL_RE.sub(" ", skel).replace("-", " "))}
        if own_row is not None and not set(own_row.nouns) & lw:
            probs.append(problem("SERIES_NOUN_MISSING", key, ctx.visuals[own_visual].series))
        for sid, row in ctx.row_of.items():
            if own_row is not None and row is not own_row and set(row.nouns) & lw:
                probs.append(problem("SERIES_NOUN_OTHER", key, sid))

    # record slots (char offsets in the expanded string) and the display form
    off = 0
    disp = []
    for k, raw, exp, info in segs:
        if k == "data":
            vid, fld, sid, offs = info
            ex.slots.append(Slot(key, "data", vid, fld, off, off + len(exp), {n: off + o for n, o in offs.items()}))
            disp.append(exp.upper())
        elif k == "quote":
            fid, how = info
            dig = next((mm.start() for mm in re.finditer(r"\S+", exp) if any(c.isdigit() for c in mm.group(0))), None)
            ex.slots.append(Slot(key, "quote", fid, how, off, off + len(exp),
                                 keep_case_from=None if dig is None else off + dig))
            disp.append(display_quote(exp))
        else:
            disp.append(exp.upper())
        off += len(exp)
    ex.surfaces[key] = expanded
    ex.display[key] = "".join(disp)
    return probs


def _series_lines(script, ctx: Ctx, channel) -> list[str]:
    lines = []
    dates: dict[str, set[str]] = {}
    for b in script.beats:
        v = b.visual
        if v is not None and v.series in ctx.row_of and v.series in ctx.pts:
            dates.setdefault(v.series, set()).update(
                d for d in [v.from_date, v.to_date, *[m.date for m in v.marks]] if d in ctx.pts[v.series])
    for sid in sorted(dates):
        row = ctx.row_of[sid]
        vals = "; ".join(f"{month_label(d)} {fmt(ctx.pts[sid][d], row.kind)}" for d in sorted(dates[sid]))
        lines.append(f"- BLS {sid}, {row.item}: {vals} https://data.bls.gov/timeseries/{sid}")
    return lines


def source_lines(facts: list[dict]) -> list[str]:
    """The description's Sources lines: one per page, its verbatim quotes in script order, so many ladder rungs that
    quote one page do not repeat its URL. A page with one quote gives the same line as before ladder v2."""
    by_url: dict[str, list[str]] = {}
    for f in facts:
        by_url.setdefault(f["url"], []).append(f'"{f["page_quote"]}"')
    return [f"- {' / '.join(qs)} {url}" for url, qs in by_url.items()]


def facts_used(script) -> set[str]:
    """Ids of the facts some surface quotes ({q:id|...}), plus every fact a ladder rung draws its figure from: a
    shown-only rung puts that figure on screen without the voice quoting it."""
    used = {m.group(2).split("|", 1)[0] for m in PH_RE.finditer(script.model_dump_json(exclude={"facts"}))
            if m.group(1) in ("q", "p")}
    lad = getattr(script, "ladder", None)
    return used | ({r.fact for r in lad.rungs} if lad is not None else set())


def expand(script, channel, *, series: dict[str, list[tuple[str, float]]], series_sha: dict[str, str],
           pages: dict[str, Page], words: frozenset[str] | None = None, accessed: str = "") -> tuple[Expanded, list[str]]:
    """Expand every surface and check every rule. `pages` maps each fact URL to its fetched (or stored) Page;
    `series` maps each drawn series id to its points. Returns (expanded, problems); never raises on bad input."""
    from .sources import url_problems

    words = dictionary() if words is None else words
    ex = Expanded()
    probs: list[str] = []
    row_of = dict(channel.series)
    pts = {sid: dict(p) for sid, p in series.items()}
    visuals = {}
    for i, b in enumerate(script.beats, 1):
        v = b.visual
        if v is None or v.type == "card":
            continue
        visuals[v.id] = v
        if v.series not in row_of:
            probs.append(problem("SERIES_NOT_IN_TABLE", f"beat[{i}].visual", v.series))
            continue
        for d in [v.from_date, v.to_date, *[m.date for m in v.marks]]:
            if d not in pts.get(v.series, {}):
                probs.append(f"NO_BLS_VALUE:beat[{i}].visual:{v.series}@{d}")
    quotes: dict[str, str] = {}
    quote_tokens: set[str] = set()
    page_words: set[str] = set()
    for f in script.facts:
        url = str(f.source_url)
        up = url_problems(f"fact[{f.id}]", url, channel.source_domains)
        if up:
            probs += up
            continue
        page = pages.get(url)
        if page is None:
            probs.append(f"SOURCE_NOT_FETCHED:fact[{f.id}]:{url}")
            continue
        if page.final_url:
            fup = url_problems(f"fact[{f.id}].final_url", page.final_url, channel.source_domains)
            if fup:
                probs += fup
                continue
        if not page.blocks:  # a bot wall or a script-only page: the quote cannot be judged, the URL must change
            probs.append(problem("SOURCE_NO_TEXT", f"fact[{f.id}]", url))
            continue
        pq = find_quote(page.blocks, f.quote)
        if pq is None:
            probs.append(problem("QUOTE_NOT_ON_PAGE", f"fact[{f.id}]", f.quote[:60]))
            continue
        if SUP_OPEN in pq or SUP_CLOSE in pq:
            probs.append(problem("QUOTE_SUPSUB", f"fact[{f.id}]"))
            continue
        quotes[f.id] = pq
        quote_tokens |= {t.strip(".,;:!?()[]\"“”‘’'") for t in pq.split()}
        for blk in page.blocks:
            page_words |= {w.lower().replace("’", "'") for w in WORD_RE.findall(blk.text)}
        ex.facts.append({"id": f.id, "url": url, "final_url": page.final_url, "body_sha256": page.body_sha256,
                         "extractor_version": page.extractor_version, "page_quote": pq})
    ctx = Ctx(row_of, pts, visuals, quotes, quote_tokens, frozenset(page_words), words)
    for sid in sorted({v.series for v in visuals.values() if v.series in row_of and v.series in pts}):
        ex.series[sid] = {"raw_sha256": series_sha.get(sid), "row": row_of[sid].model_dump(),
                          "points": {d: pts[sid][d] for b in script.beats if b.visual is not None
                                     and b.visual.series == sid
                                     for d in [b.visual.from_date, b.visual.to_date, *[m.date for m in b.visual.marks]]
                                     if d in pts[sid]}}

    spoken: list[dict] = []
    for i, b in enumerate(script.beats, 1):
        out: dict = {}
        probs += _check_string(f"beat[{i}].text", b.text, ctx, ex, spoken_out=out)
        spoken.append(out)
    probs += _check_string("title", script.title, ctx, ex)
    probs += _check_string("hook_text", script.hook_text, ctx, ex, spoken=spoken[0])
    probs += _check_string("description", script.description, ctx, ex)
    if script.ask is not None:
        probs += _check_string("ask", script.ask, ctx, ex)
    for k, t in enumerate(script.tags):
        probs += _check_string(f"tag[{k}]", t, ctx, ex)
    for i, b in enumerate(script.beats, 1):
        ins = getattr(b, "insert", None)
        if ins is not None and ins.kind == "hf_compare":
            lo = hi = i - 1
            while lo > 0 and getattr(script.beats[lo - 1], "insert", None) is not None and script.beats[lo - 1].insert.insert_id == ins.insert_id:
                lo -= 1
            while hi + 1 < len(script.beats) and getattr(script.beats[hi + 1], "insert", None) is not None and script.beats[hi + 1].insert.insert_id == ins.insert_id:
                hi += 1
            merged_spoken: dict[str, list[str]] = {}
            for k2 in range(lo, hi + 1):
                for fid, vals in spoken[k2].items():
                    merged_spoken.setdefault(fid, []).extend(vals)
            probs += _check_string(f"beat[{i}].insert_figure", ins.compare.figure, ctx, ex, spoken=merged_spoken)
    for i, b in enumerate(script.beats, 1):
        v = b.visual
        if v is None:
            continue
        if v.type == "card":
            probs += _check_string(f"beat[{i}].card", v.text, ctx, ex, spoken=spoken[i - 1])
            n = len(ex.surfaces[f"beat[{i}].card"].split())
            if not 1 <= n <= 8:
                probs.append(problem("CARD_WORDS", f"beat[{i}].card", str(n)))
            if len(ex.surfaces[f"beat[{i}].card"]) > 60:
                probs.append(problem("CARD_LEN", f"beat[{i}].card", str(len(ex.surfaces[f"beat[{i}].card"]))))
        else:
            probs += _check_string(f"beat[{i}].label", v.label, ctx, ex, own_visual=v.id)
            if len(ex.surfaces[f"beat[{i}].label"]) > 28:
                probs.append(problem("LABEL_LEN", f"beat[{i}].label", str(len(ex.surfaces[f"beat[{i}].label"]))))
            for k, mk in enumerate(v.marks):
                probs += _check_string(f"beat[{i}].mark[{k}]", mk.text, ctx, ex)
    if not 10 <= len(ex.surfaces["title"]) <= 100:
        probs.append(problem("TITLE_LEN", "title", str(len(ex.surfaces["title"]))))
    if len(ex.surfaces["hook_text"]) > 40:
        probs.append(problem("HOOK_LEN", "hook_text", str(len(ex.surfaces["hook_text"]))))

    # every fact below becomes a 'Sources:' line, so a quote no surface uses would be published out of context
    used = facts_used(script)
    probs += [problem("FACT_UNUSED", f"fact[{f.id}]") for f in script.facts if f.id not in used]

    # the description the CLI publishes: the writer's text, then source and data lines written by the CLI
    src = source_lines(ex.facts)
    data = _series_lines(script, ctx, channel) if channel.kind == "original" else []
    agencies = []
    for f in ex.facts:
        from .sources import host_allowed
        d = host_allowed(f["url"], channel.source_domains)
        if d and channel.source_domains[d] not in agencies:
            agencies.append(channel.source_domains[d])
    ex.cli_lines = {"sources": src, "series": data, "agencies": agencies, "accessed": accessed}
    from .script import MAX_DESC_BYTES

    budget = len(ex.surfaces["description"].encode("utf-8")) + sum(len((x + "\n").encode("utf-8")) for x in src + data)
    if getattr(script, "ladder", None):     # a real galaxy map's credit line goes in the footer too
        from .ladder import load_map
        maps = {r.map for r in script.ladder.rungs if getattr(r, "map", None) and load_map(r.map)}
        budget += sum(len(load_map(m)["credit"].encode("utf-8")) + 2 for m in maps)
    if budget + 700 > MAX_DESC_BYTES:
        probs.append(problem("DESCRIPTION_TOO_LONG", "description", f"about {budget + 700} bytes"))
    return ex, probs


# Short words that may follow a number and never change meaning in capitals (a closed class: articles, prepositions,
# conjunctions of at most 3 letters). Any OTHER short token right after a number is treated as a unit symbol.
FUNCTION_SHORT = frozenset("""a an the in on at by to of per for and or nor but so as up off out via vs is are was
be its it""".split())
_INNER_CAP = re.compile(r"[a-z].*[A-Z]|[A-Z].*[a-z].*[A-Z]")


def display_quote(text: str) -> str:
    """Display (upper-case) form of a quoted clause. Captions and cards are upper case, but a token whose meaning can
    change with case keeps the page's characters: a token with a digit, a token with an inner capital ('mW', 'kHz',
    'pH'), and a short token (<= 3 letters, not a function word) right after a number ('10 m', '430,000 mph': '10 M'
    could read as ten million). Everything else is upper-cased. Measured on the first v3 renders: keeping the page
    case for the whole rest of the clause showed '50.7 million egg-laying hens LOST' and 'than the surface.'."""
    out = []
    prev_digit = False
    for tok in re.split(r"(\s+)", text):
        if not tok or tok.isspace():
            out.append(tok)
            continue
        core = tok.strip(".,;:!?()[]\"'“”‘’")
        letters = re.sub(r"[^A-Za-z]", "", core)
        keep = (any(c.isdigit() for c in tok) or any(_INNER_CAP.search(p) for p in core.split("-"))  # 'mid-October'
                or (prev_digit and 0 < len(letters) <= 3 and core.lower() not in FUNCTION_SHORT))
        out.append(tok if keep else tok.upper())
        prev_digit = any(c.isdigit() for c in tok)
    return "".join(out)


def token_index(text: str, char_pos: int) -> int:
    """Index of the whitespace token of `text` that contains char_pos."""
    return len(text[:char_pos].split()) - (0 if char_pos == 0 or text[char_pos - 1].isspace() else 1)
