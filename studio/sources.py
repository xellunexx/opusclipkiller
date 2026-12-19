"""Fact pages for evidence gate v3: allowlisted fetch, raw bytes stored append-only, and the page's PROSE as blocks
of whole sentences. A quote must be 1-3 whole sentences of one block, so navigation, teaser strips, tables and
footers can never back a number ('15 min read' proved '15 minutes' in the second review, C33)."""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Iterable
from urllib.parse import parse_qs, urlparse

from .ledger import Ledger, utc_now

EXTRACTOR_VERSION = "blocks-1"
SCHEMA = """CREATE TABLE IF NOT EXISTS source_pages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL, final_url TEXT, content_type TEXT,
  body_sha256 TEXT NOT NULL, body BLOB NOT NULL, fetched_at TEXT NOT NULL)"""

DROP_TAGS = {"script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside", "form", "table",
             "button", "select", "iframe", "head", "annotation", "annotation-xml"}   # MathML's hidden source text
# a <sup>/<sub> holding only a signed whole number is a power or index the page means: written as the reader sees it
# (10⁻³³); anything else in a script stays fenced by SUP_OPEN/SUP_CLOSE and refused
_SCRIPT_NUM = re.compile(r"\s*([-−–‐+]?)\s*(\d+)\s*")
_TO_SUP = str.maketrans("0123456789-+", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺")
_TO_SUB = str.maketrans("0123456789-+", "₀₁₂₃₄₅₆₇₈₉₋₊")
CHROME_RE = re.compile(r"nav|menu|breadcrumb|related|teaser|footer|header|sidebar|share|social|promo|newsletter|"
                       r"subscribe|skip|cookie", re.IGNORECASE)
BLOCK_TAGS = {"p", "li", "blockquote", "figcaption", "dd", "dt"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track",
             "wbr"}
SUP_OPEN, SUP_CLOSE = "", ""  # wraps <sup>/<sub> text: a quote or span touching it is refused
ABBREV = {"u.s", "u.k", "e.g", "i.e", "etc", "vs", "mr", "mrs", "ms", "dr", "st", "jr", "sr", "inc", "co", "corp",
          "ltd", "no", "fig", "approx", "est", "dept", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept",
          "oct", "nov", "dec", "a.m", "p.m"}
BLS_HOSTS = {"data.bls.gov", "beta.bls.gov", "api.bls.gov"}
SERIES_IN_PATH = re.compile(r"/([A-Z0-9]{8,30})(?:[/?#]|$)")


@dataclass
class Block:
    text: str
    sentences: list[str]


@dataclass
class Page:
    url: str
    final_url: str
    body_sha256: str
    fetched_at: str
    blocks: list[Block] = field(default_factory=list)
    extractor_version: str = EXTRACTOR_VERSION


def _role_words(value: str) -> str:
    """Drop 'has-X' words ('has-header-image', 'gutter-lock--has-sidebar'): they say what a box contains, not what
    it is, and dropped whole articles twice (NASA 2026-12-04, CfA 2026-12-17)."""
    return " ".join(re.sub(r"(?:^|--)has-.*$", "", w) for w in value.split())


class _Blocks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []   # (tag, dropped)
        self.blocks: list[str] = []
        self.cur: list[str] | None = None
        self.depth_block = 0
        self.has_main = False
        self.in_main = 0
        self.main_blocks: list[str] = []
        self.scripts: list[tuple[int, str, int]] = []   # open <sup>/<sub>: (index of SUP_OPEN in cur, kind, depth)
        self.mscripts: list[list] = []                  # open MathML <msup>/<msub>: [depth, children seen, kind]

    def _open_script(self, kind: str) -> None:
        self.cur.append(SUP_OPEN)
        self.scripts.append((len(self.cur) - 1, kind, len(self.stack)))

    def _close_scripts(self) -> None:
        """Close every script opened deeper than the stack now is: digits become ⁻³³ / ₂, anything else is fenced."""
        while self.scripts and self.scripts[-1][2] > len(self.stack):
            at, kind, _ = self.scripts.pop()
            if self.cur is None or at >= len(self.cur) or self.cur[at] != SUP_OPEN:
                continue        # its block was already flushed
            m = _SCRIPT_NUM.fullmatch(html.unescape("".join(self.cur[at + 1:])))
            if m:
                sign = "-" if m.group(1) in "-−–‐" and m.group(1) else m.group(1)
                self.cur[at:] = [(sign + m.group(2)).translate(_TO_SUP if kind == "sup" else _TO_SUB)]
            else:
                self.cur.append(SUP_CLOSE)
        while self.mscripts and self.mscripts[-1][0] > len(self.stack):
            self.mscripts.pop()

    def _dropped(self) -> bool:
        # what is above the innermost <main>/<article> cannot drop it: arXiv wraps its whole page, abstract included,
        # in <div class="flex-wrap-footer"> (2026-12-19, every abstract page read as empty)
        start = max((i for i, (t, _) in enumerate(self.stack) if t in ("main", "article")), default=0)
        return any(d for _, d in self.stack[start:])

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            if tag == "br" and self.cur is not None and not self._dropped():
                self.cur.append(" ")
            return
        a = dict(attrs)
        # page-level containers carry page-wide classes ('has-header-image' on <body> dropped a whole NASA page,
        # measured 2026-12-04); chrome is judged on the elements inside them
        chrome = tag not in ("html", "body", "main", "article") and any(
            CHROME_RE.search(_role_words(a.get(k) or "")) for k in ("class", "id", "role"))
        dropped = tag in DROP_TAGS or chrome
        self.stack.append((tag, dropped))
        if tag in ("main", "article") and not self._dropped():
            self.has_main = True
            self.in_main += 1
        if self._dropped():
            return
        if tag in BLOCK_TAGS:
            if self.cur is not None:  # a nested block closes the outer text run
                self._flush()
            self.cur = []
            self.depth_block = len(self.stack)
        elif tag in ("sup", "sub") and self.cur is not None:
            self._open_script(tag)
        elif self.cur is not None and self.mscripts and len(self.stack) == self.mscripts[-1][0] + 1:
            ms = self.mscripts[-1]      # a direct child of <msup>/<msub>: the second one is the script
            ms[1] += 1
            if ms[1] == 2:
                self._open_script(ms[2])
        if tag in ("msup", "msub") and self.cur is not None:
            self.mscripts.append([len(self.stack), 0, "sup" if tag == "msup" else "sub"])

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        # pop to the matching tag (HTML in the wild is not always well nested)
        for k in range(len(self.stack) - 1, -1, -1):
            if self.stack[k][0] == tag:
                popped = self.stack[k:]
                del self.stack[k:]
                self._close_scripts()
                if any(t in ("main", "article") and not d for t, d in popped):
                    self.in_main = max(0, self.in_main - 1)
                if self.cur is not None and len(self.stack) < self.depth_block:
                    self._flush()
                return

    def handle_data(self, data):
        if self.cur is not None and not self._dropped():
            self.cur.append(data)

    def _flush(self):
        text = re.sub(r"\s+", " ", html.unescape("".join(self.cur or []))).strip()
        if text:
            self.blocks.append(text)
            if self.in_main:
                self.main_blocks.append(text)
        self.cur = None
        self.depth_block = 0

    def close(self):
        super().close()
        if self.cur is not None:
            self._flush()


# a citation marker after the stop belongs to the sentence it closes: "textbooks.[14] In short" (ar5iv, Wikipedia)
SENT_SPLIT = re.compile(r"[.!?][\"'”’)\]]*(?:\[\d+(?:\s*[,–-]\s*\d+)*\])*(?=\s+[\"'“‘(\[]?[A-Z0-9])")


def split_sentences(text: str) -> list[str]:
    """Split after . ! ? (plus closing quotes/brackets) when whitespace and an upper-case letter, digit or opening
    quote follow; never after a single letter or a listed abbreviation. Linear time."""
    out, start = [], 0
    for m in SENT_SPLIT.finditer(text):
        tok = text[start:m.start() + 1].split()[-1] if text[start:m.start() + 1].split() else ""
        word = tok.rstrip(".").lower().lstrip("(\"'“‘")
        if m.group(0)[0] == "." and (len(word) == 1 and word.isalpha() or word in ABBREV):
            continue
        out.append(text[start:m.end()].strip())
        start = m.end()
    rest = text[start:].strip()
    if rest:
        out.append(rest)
    return out


def extract_blocks(body: str, content_type: str) -> list[Block]:
    if "html" in content_type:
        p = _Blocks()
        p.feed(body)
        p.close()
        texts = p.main_blocks if p.has_main else p.blocks
    else:
        texts = [re.sub(r"\s+", " ", t).strip() for t in re.split(r"\n\s*\n", body)]
    return [Block(t, split_sentences(t)) for t in texts if t]


# ---- normalisation used for matching only (never for what is inserted) ----
_TR = {"‘": "'", "’": "'", "“": '"', "”": '"', "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-", "−": "-"}


def norm(s: str) -> tuple[str, list[int]]:
    """NFC (canonical only: no NFKC, no casefold), curly quotes -> straight, dashes -> '-', every whitespace run ->
    one space, trimmed. Returns the normalised text and, per output char, its index in the NFC input."""
    s = unicodedata.normalize("NFC", s)
    out, idx, prev_space = [], [], True
    for i, c in enumerate(s):
        if c.isspace():
            if not prev_space:
                out.append(" ")
                idx.append(i)
            prev_space = True
            continue
        out.append(_TR.get(c, c))
        idx.append(i)
        prev_space = False
    if out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def find_quote(blocks: list[Block], quote: str) -> str | None:
    """The page's own text for `quote` when it equals 1-3 consecutive whole sentences of one block, else None."""
    nq = norm(quote)[0]
    if not nq:
        return None
    for b in blocks:
        for i in range(len(b.sentences)):
            for n in (1, 2, 3):
                if i + n > len(b.sentences):
                    break
                cand = " ".join(b.sentences[i:i + n])
                if norm(cand)[0] == nq:
                    return unicodedata.normalize("NFC", cand)
    return None


# ---- URLs ----
def host_allowed(url: str, domains: Iterable[str]) -> str | None:
    host = (urlparse(url).hostname or "").lower()
    for d in domains:
        d = d.lower().lstrip(".")
        if host == d or host.endswith("." + d):
            return d
    return None


def bls_series_in_url(url: str) -> str | None:
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if not (host == "bls.gov" or host.endswith(".bls.gov")):
        return None
    m = SERIES_IN_PATH.search(p.path + "/")
    if m:
        return m.group(1)
    q = parse_qs(p.query)
    return (q.get("series_id") or [None])[0]


def url_problems(where: str, url: str, domains: Iterable[str]) -> list[str]:
    p = urlparse(url)
    if p.scheme != "https":
        return [f"SOURCE_NOT_HTTPS:{where}:{url}"]
    if p.fragment:
        return [f"SOURCE_URL_FRAGMENT:{where}:{url}"]
    if host_allowed(url, domains) is None:
        return [f"SOURCE_DOMAIN_NOT_ALLOWED:{where}:{p.hostname}"]
    if (p.hostname or "").lower() in BLS_HOSTS or bls_series_in_url(url):
        return [f"FACT_IS_BLS_SERIES:{where}:{url}"]
    return []


# ---- storage ----
def _ensure(ledger: Ledger) -> None:
    with ledger.connect() as con:
        con.execute(SCHEMA)


def _page(url, final_url, ctype, body: bytes, sha, fetched_at) -> Page:
    text = body.decode("utf-8", "replace")
    return Page(url, final_url or url, sha, fetched_at, extract_blocks(text, ctype or "text/html"))


def fetch_page(ledger: Ledger, url: str, *, session=None, max_age_days: float = 7.0,
               allowed_domains: Iterable[str] | None = None, max_redirects: int = 5) -> Page:
    """Fetch an allowlisted page (HTML or plain text), store its raw bytes append-only, return its prose blocks.
    When `allowed_domains` is supplied, every redirect hop and the final URL are re-validated (no open redirect
    into third-party or HTTP hosts). A page stored in the last max_age_days is reused (same bytes, same sha)."""
    import requests
    from datetime import datetime, timedelta, timezone
    from urllib.parse import urljoin

    _ensure(ledger)
    if allowed_domains is not None:
        up = url_problems("fetch", url, allowed_domains)
        if up:
            raise ValueError(up[0])
    with ledger.connect() as con:
        row = con.execute("SELECT * FROM source_pages WHERE url=? ORDER BY id DESC LIMIT 1", (url,)).fetchone()
    if row and datetime.fromisoformat(row["fetched_at"]) > datetime.now(timezone.utc) - timedelta(days=max_age_days):
        if allowed_domains is not None and row["final_url"]:
            up = url_problems("cached_final", row["final_url"], allowed_domains)
            if up:
                raise ValueError(up[0])
        return _page(url, row["final_url"], row["content_type"], row["body"], row["body_sha256"], row["fetched_at"])
    s = session or requests
    headers = {"User-Agent": "Mozilla/5.0 (studio fact-check; personal research tool)",
               "Accept": "text/html,text/plain;q=0.9"}
    cur_url = url
    r = None
    for _ in range(max_redirects + 1):
        r = s.get(cur_url, timeout=45, headers=headers, allow_redirects=False)
        status = getattr(r, "status_code", 200)
        loc = getattr(r, "headers", {}).get("Location") if isinstance(status, int) and 300 <= status < 400 else None
        if loc:
            nxt = urljoin(cur_url, str(loc))
            if allowed_domains is not None:
                up = url_problems("redirect", nxt, allowed_domains)
                if up:
                    raise ValueError(up[0])
            cur_url = nxt
            continue
        break
    else:
        raise ValueError(f"TOO_MANY_REDIRECTS:{url}")
    assert r is not None
    final_url = str(getattr(r, "url", "") or cur_url)
    if allowed_domains is not None and isinstance(final_url, str) and final_url.startswith("http"):
        up = url_problems("final_url", final_url, allowed_domains)
        if up:
            raise ValueError(up[0])
    r.raise_for_status()
    ctype = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if ctype not in ("text/html", "text/plain", "application/xhtml+xml"):
        raise ValueError(f"UNSUPPORTED_SOURCE_TYPE:{ctype or 'unknown'}")
    body = r.content[:3_000_000]
    sha = store_page_snapshot(ledger, url, final_url, ctype, body)
    with ledger.connect() as con:
        row = con.execute("SELECT fetched_at FROM source_pages WHERE url=? AND body_sha256=? ORDER BY id DESC LIMIT 1",
                          (url, sha)).fetchone()
    return _page(url, final_url, ctype, body, sha, row["fetched_at"] if row else utc_now())


def store_page_snapshot(ledger: Ledger, url: str, final_url: str, content_type: str, body: bytes) -> str:
    """Append raw page bytes to `source_pages` and return `body_sha256`."""
    _ensure(ledger)
    sha = hashlib.sha256(body).hexdigest()
    now = utc_now()
    with ledger.connect(immediate=True) as con:
        con.execute("INSERT INTO source_pages(url, final_url, content_type, body_sha256, body, fetched_at) "
                    "VALUES(?,?,?,?,?,?)", (url, final_url, content_type, sha, body, now))
    return sha


_DISCOVER_SKIP_HOSTS = frozenset({"images.nasa.gov", "images-api.nasa.gov", "api.nasa.gov", "data.nasa.gov"})
_DISCOVER_SKIP_EXT = (".pdf", ".mp4", ".mov", ".m4v", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".tif", ".tiff",
                      ".svg", ".zip", ".gz", ".tar", ".json", ".xml", ".csv", ".mp3", ".wav")
_HREF_RE = re.compile(r"""href=["'](https?://[^"'#\s>]+|/[^"'#\s>]+)["']""", re.IGNORECASE)


def _clean_discovered_url(raw_url: str, allowed_domains: Iterable[str]) -> str | None:
    p = urlparse(raw_url.strip())
    if p.scheme != "https":
        return None
    host = (p.hostname or "").lower()
    if not host or host in _DISCOVER_SKIP_HOSTS:
        return None
    path_low = (p.path or "").lower()
    if any(path_low.endswith(ext) for ext in _DISCOVER_SKIP_EXT):
        return None
    if "/wp-json/" in path_low or "/feed/" in path_low or "/wp-admin/" in path_low or "/tag/" in path_low:
        return None
    clean = f"https://{host}{p.path or '/'}"
    if url_problems("discover", clean, allowed_domains):
        return None
    return clean


def discover_nasa_pages(
    query: str,
    *,
    seed_urls: Iterable[str] = (),
    allowed_domains: Iterable[str],
    timeout: float = 20.0,
    max_urls: int = 6,
    session: Any = None,
) -> list[str]:
    """Deterministically discover allowlisted `*.nasa.gov` prose article URLs via public NASA WordPress REST search
    plus in-domain `<a href>` link extraction from seed pages (zero LLM web-tool browsing)."""
    import requests
    from urllib.parse import urljoin

    s = session or requests
    headers = {"User-Agent": "Mozilla/5.0 (studio fact-check; personal research tool)",
               "Accept": "application/json,text/html;q=0.9"}
    found: list[str] = []
    seen: set[str] = set()

    def _add(u: str) -> None:
        cu = _clean_discovered_url(u, allowed_domains)
        if cu and cu not in seen:
            seen.add(cu)
            found.append(cu)

    for wp_endpoint in (
        "https://science.nasa.gov/wp-json/wp/v2/search",
        "https://www.nasa.gov/wp-json/wp/v2/search",
    ):
        if len(found) >= max_urls:
            break
        try:
            r = s.get(
                wp_endpoint,
                params={"search": query, "per_page": 8, "subtype": "post,page"},
                headers=headers,
                timeout=timeout,
            )
            if getattr(r, "status_code", 0) == 200:
                items = r.json()
                if isinstance(items, list):
                    for it in items:
                        if isinstance(it, dict) and it.get("url"):
                            _add(str(it["url"]))
        except Exception:
            continue

    q_toks = {w for w in re.findall(r"[a-z0-9]{3,}", query.lower()) if w not in {"the", "and", "for", "with", "nasa"}}
    for seed in seed_urls:
        _add(seed)
        if len(found) >= max_urls:
            break
        clean_seed = _clean_discovered_url(seed, allowed_domains)
        if not clean_seed:
            continue
        try:
            r = s.get(clean_seed, headers=headers, timeout=timeout)
            if getattr(r, "status_code", 0) != 200:
                continue
            html_txt = getattr(r, "text", "") or ""
            scored_links: list[tuple[int, str]] = []
            for m in _HREF_RE.finditer(html_txt):
                cand = urljoin(clean_seed, m.group(1))
                cu = _clean_discovered_url(cand, allowed_domains)
                if not cu or cu in seen:
                    continue
                overlap = sum(1 for tok in q_toks if tok in cu.lower())
                scored_links.append((overlap, cu))
            scored_links.sort(key=lambda kv: -kv[0])
            for _, cu in scored_links[:4]:
                _add(cu)
                if len(found) >= max_urls:
                    break
        except Exception:
            continue

    return found[:max_urls]


def page_by_sha(ledger: Ledger, url: str, body_sha256: str) -> Page | None:
    """The stored snapshot of a page (recheck never fetches)."""
    _ensure(ledger)
    with ledger.connect() as con:
        row = con.execute("SELECT * FROM source_pages WHERE url=? AND body_sha256=? ORDER BY id DESC LIMIT 1",
                          (url, body_sha256)).fetchone()
    if row is None:
        return None
    return _page(url, row["final_url"], row["content_type"], row["body"], row["body_sha256"], row["fetched_at"])
