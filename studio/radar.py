"""Automated Science & Astrophysics Discovery Radar (`studio/radar.py`).

Harvests breaking cosmic discoveries from curated Tier-1 primary observatory RSS/Atom feeds
and Tier-2 specialist science/preprint scout feeds (Phys.org, Astrobites, AAS Nova,
Smithsonian SAO, Universe Today, Sky & Telescope, Quanta, Centauri Dreams), automatically
resolving scout articles back to allowlisted primary `.gov` / `.edu` / `.int` / `arxiv.org`
provenance URLs so Evidence Gate v3 remains 100% hallucination-free.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import html
import re
from typing import Any, Callable
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

import requests

USER_AGENT = "CreatorTools-DiscoveryRadar/1.0 (+https://science.nasa.gov)"

PRIMARY_OBSERVATORY_DOMAINS: dict[str, str] = {
    "nasa.gov": "NASA",
    "harvard.edu": "Center for Astrophysics | Harvard & Smithsonian",
    "esa.int": "European Space Agency",
    "esawebb.org": "ESA/Webb",
    "esahubble.org": "ESA/Hubble",
    "eso.org": "European Southern Observatory",
    "noirlab.edu": "NSF NOIRLab",
    "nrao.edu": "National Radio Astronomy Observatory",
    "almaobservatory.org": "ALMA Observatory",
    "keckobservatory.org": "W. M. Keck Observatory",
    "caltech.edu": "Caltech Astronomy",
    "stsci.edu": "Space Telescope Science Institute",
    "noaa.gov": "NOAA Space Weather Prediction Center",
    "arxiv.org": "arXiv Astrophysics Preprints",
}


@dataclass(frozen=True)
class FeedSource:
    id: str
    label: str
    url: str
    kind: str  # "primary" | "scout"
    focus: str


RADAR_FEEDS: tuple[FeedSource, ...] = (
    # Tier 1: Direct Primary Agencies & Observatories (URLs directly pass Evidence Gate)
    FeedSource("nasa_breaking", "NASA Breaking News Releases", "https://www.nasa.gov/news-release/feed/", "primary", "flagship_discoveries"),
    FeedSource("nasa_science", "NASA Science Unified Feed", "https://science.nasa.gov/feed/", "primary", "astrophysics_heliophysics"),
    FeedSource("nasa_webb", "NASA James Webb Mission Blog", "https://blogs.nasa.gov/webb/feed/", "primary", "early_universe_exoplanets"),
    FeedSource("nasa_solar", "NASA Solar Cycle 25 Blog", "https://blogs.nasa.gov/solarcycle25/feed/", "primary", "solar_storms"),
    FeedSource("jpl_news", "NASA JPL News & Discoveries", "https://www.jpl.nasa.gov/feeds/news/", "primary", "planetary_probes"),
    FeedSource("cneos_alerts", "JPL CNEOS Near-Earth Object News", "https://cneos.jpl.nasa.gov/feed/news.xml", "primary", "planetary_defense"),
    FeedSource("chandra_press", "Chandra X-ray Observatory Press", "https://chandra.harvard.edu/press/xml/press.xml", "primary", "black_holes_high_energy"),
    FeedSource("esa_science", "ESA Space Science", "https://www.esa.int/rssfeed/Our_Activities/Space_Science", "primary", "euclid_gaia_solar_orbiter"),
    FeedSource("esa_webb", "ESA/Webb Science Releases", "https://esawebb.org/news/feed/", "primary", "deep_cosmos"),
    FeedSource("eso_news", "European Southern Observatory", "https://www.eso.org/public/news/feed/", "primary", "extreme_exoplanets_quasars"),
    FeedSource("noirlab_news", "NSF NOIRLab (Gemini / DESI / Rubin)", "https://noirlab.edu/public/news/feed/", "primary", "dark_energy_transients"),
    FeedSource("nrao_releases", "NRAO Radio Astronomy Releases", "https://public.nrao.edu/feed/?post_type=release", "primary", "frbs_pulsars_molecules"),
    FeedSource("alma_releases", "ALMA Observatory Press Releases", "https://www.almaobservatory.org/en/press-releases/feed/", "primary", "protoplanetary_prebiotic"),
    FeedSource("keck_news", "W. M. Keck Observatory", "https://keckobservatory.org/feed/", "primary", "galaxies_kinematics"),
    # Tier 2: High-Signal Preprint & Science Journalism Scouts (auto-resolved to primary URLs)
    FeedSource("astrobites", "Astrobites (Daily arXiv PhD Summaries)", "https://astrobites.org/feed/", "scout", "arxiv_mechanisms"),
    FeedSource("aas_nova", "AAS Nova (ApJ / ApJL Research Highlights)", "https://aasnova.org/feed/", "scout", "apj_breakthroughs"),
    FeedSource("phys_space", "Phys.org Space & Astronomy", "https://phys.org/rss-feed/space-news/", "scout", "breaking_preprints_wires"),
    FeedSource("universe_today", "Universe Today", "https://www.universetoday.com/feed/", "scout", "daily_space_arxiv"),
    FeedSource("smithsonian_sci", "Smithsonian Science & SAO", "https://www.smithsonianmag.com/rss/science-nature/", "scout", "human_scale_observatory"),
    FeedSource("sky_telescope", "Sky & Telescope Astronomy News", "https://skyandtelescope.com/astronomy-news/feed/", "scout", "observational_puzzles"),
    FeedSource("sciencedaily_astro", "ScienceDaily Astrophysics", "https://www.sciencedaily.com/rss/space_time/astrophysics.xml", "scout", "university_press_wires"),
    FeedSource("centauri_dreams", "Centauri Dreams (Interstellar & Exoplanets)", "https://www.centauri-dreams.org/feed/", "scout", "interstellar_frontier"),
    FeedSource("starts_with_bang", "Starts With A Bang (Ethan Siegel)", "https://bigthink.com/feed/starts-with-a-bang", "scout", "misconception_mechanisms"),
    FeedSource("quanta_physics", "Quanta Magazine Physics & Cosmology", "https://www.quantamagazine.org/physics/feed/", "scout", "foundational_paradoxes"),
)

_NOVELTY_TERMS = (
    "never-before-seen", "first-ever", "first time", "new energy source", "record",
    "challenges", "overturns", "baffling", "mystery", "unexpected", "impossible",
    "hidden", "discovered", "detects", "reveals", "unprecedented", "strange", "odd",
)
_MAGNITUDE_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:million|billion|trillion|light-years?|kilometers?|km|miles|years?|hours?|seconds?|degrees|times|solar masses)\b",
    re.I,
)
_ASTRO_KEYWORDS = (
    "black hole", "white hole", "neutron star", "magnetar", "pulsar", "quasar",
    "galaxy", "cluster", "solar wind", "solar flare", "corona", "heliosphere",
    "exoplanet", "titan", "europa", "enceladus", "amino acid", "dark matter",
    "dark energy", "supernova", "asteroid", "comet", "interstellar", "voyager",
    "webb", "roman", "euclid", "alma", "magnetic", "aurora", "cosmic",
)
_SKIP_HARDWARE_ADMIN = (
    "budget", "administrator", "committee", "contract award", "internship",
    "anniversary gala", "Hiring", "webinar", "workshop registration",
)


@dataclass
class RadarItem:
    source_id: str
    source_label: str
    kind: str
    title: str
    url: str
    summary: str
    published: str = ""
    ras_score: float = 0.0
    footage_query: str = ""
    primary_urls: list[str] = field(default_factory=list)
    covered_by: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def domain_allowed(url: str, allowed_domains: dict[str, str] | set[str] | None = None) -> bool:
    domains = set(allowed_domains or PRIMARY_OBSERVATORY_DOMAINS)
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    if not host:
        return False
    return any(host == d or host.endswith("." + d) for d in domains)


def _clean_html_text(raw: str) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", txt).strip()


def infer_footage_query(title: str, summary: str = "") -> str:
    blob = f"{title} {summary}".lower()
    mapping = (
        (("solar wind", "corona", "alfven"), "sun corona"),
        (("solar flare", "coronal mass", "sunspot"), "solar flare"),
        (("heliosphere", "interstellar"), "heliosphere"),
        (("aurora", "magnetosphere", "geomagnetic"), "aurora from space"),
        (("black hole", "quasar", "event horizon", "white hole"), "black hole"),
        (("neutron star", "pulsar", "magnetar"), "neutron star"),
        (("galaxy cluster", "early universe", "redshift"), "galaxy cluster"),
        (("galaxy", "milky way", "andromeda"), "spiral galaxy"),
        (("titan", "saturn"), "saturn titan"),
        (("europa", "jupiter"), "jupiter"),
        (("exoplanet", "habitable", "red dwarf"), "exoplanet"),
        (("supernova", "nebula"), "supernova"),
        (("asteroid", "comet", "meteor"), "asteroid"),
    )
    for triggers, query in mapping:
        if any(t in blob for t in triggers):
            return query
    return "deep space galaxy"


def score_discovery_item(title: str, summary: str = "", *, is_primary: bool = False) -> float:
    blob = f"{title} {summary}".lower()
    if any(bad.lower() in blob for bad in _SKIP_HARDWARE_ADMIN):
        return 0.0
    astro_hits = sum(1 for kw in _ASTRO_KEYWORDS if kw in blob)
    if astro_hits == 0:
        return 0.0
    novelty_hits = sum(1 for nw in _NOVELTY_TERMS if nw in blob)
    mag_hits = len(_MAGNITUDE_RE.findall(f"{title} {summary}"))
    question_or_paradox = 1 if ("?" in title or any(w in blob for w in ("why ", "how ", "should not", "defies", "challenges"))) else 0
    score = (
        18.0 * min(3, astro_hits)
        + 12.0 * min(3, novelty_hits)
        + 10.0 * min(2, mag_hits)
        + 8.0 * question_or_paradox
        + (6.0 if is_primary else 0.0)
    )
    return round(min(100.0, score), 1)


def parse_feed_xml(xml_text: str, source: FeedSource, *, keep_all: bool = False) -> list[RadarItem]:
    """Parse RSS 2.0 or Atom XML into scored `RadarItem` entries. `keep_all` keeps the items the word score zeroes
    (the hound sieves them itself and records why)."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError:
        return []

    items: list[RadarItem] = []
    # RSS 2.0 `<item>`
    for elem in root.findall(".//item"):
        title = _clean_html_text(elem.findtext("title") or "")
        link = (elem.findtext("link") or "").strip()
        desc = _clean_html_text(elem.findtext("description") or "")
        pub = (elem.findtext("pubDate") or "").strip()
        if not title or not link:
            continue
        sc = score_discovery_item(title, desc, is_primary=(source.kind == "primary"))
        if sc <= 0 and not keep_all:
            continue
        prim = [link] if domain_allowed(link) else []
        items.append(
            RadarItem(
                source_id=source.id,
                source_label=source.label,
                kind=source.kind,
                title=title,
                url=link,
                summary=desc[:420],
                published=pub,
                ras_score=sc,
                footage_query=infer_footage_query(title, desc),
                primary_urls=prim,
            )
        )

    # Atom `<entry>`
    atom_ns = "{http://www.w3.org/2005/Atom}"
    for elem in root.findall(f".//{atom_ns}entry") + root.findall(".//entry"):
        title = _clean_html_text(
            elem.findtext(f"{atom_ns}title") or elem.findtext("title") or ""
        )
        link = ""
        for lk in elem.findall(f"{atom_ns}link") + elem.findall("link"):
            href = (lk.attrib.get("href") or "").strip()
            rel = (lk.attrib.get("rel") or "alternate").lower()
            if href and rel in ("alternate", ""):
                link = href
                break
        desc = _clean_html_text(
            elem.findtext(f"{atom_ns}summary")
            or elem.findtext(f"{atom_ns}content")
            or elem.findtext("summary")
            or ""
        )
        pub = (
            elem.findtext(f"{atom_ns}updated")
            or elem.findtext(f"{atom_ns}published")
            or elem.findtext("updated")
            or ""
        ).strip()
        if not title or not link:
            continue
        sc = score_discovery_item(title, desc, is_primary=(source.kind == "primary"))
        if sc <= 0 and not keep_all:
            continue
        prim = [link] if domain_allowed(link) else []
        items.append(
            RadarItem(
                source_id=source.id,
                source_label=source.label,
                kind=source.kind,
                title=title,
                url=link,
                summary=desc[:420],
                published=pub,
                ras_score=sc,
                footage_query=infer_footage_query(title, desc),
                primary_urls=prim,
            )
        )
    return items


_HREF_RE = re.compile(r'href=["\'](https?://[^"\'#\s>]+)', re.I)
_ARXIV_ID_RE = re.compile(r"arxiv[.:/]+(?:abs/|pdf/)?(\d{4}\.\d{4,5})", re.I)


def extract_primary_urls_from_html(
    page_html: str,
    allowed_domains: dict[str, str] | set[str] | None = None,
) -> list[str]:
    """Extract allowlisted primary observatory/preprint URLs linked inside a science news article."""
    domains = set(allowed_domains or PRIMARY_OBSERVATORY_DOMAINS)
    found: list[str] = []
    for m in _HREF_RE.finditer(page_html or ""):
        href = html.unescape(m.group(1)).strip().rstrip(".,;)")
        # Normalize arXiv DOI or PDF links to `https://arxiv.org/abs/<id>` HTML abstract page
        ax = _ARXIV_ID_RE.search(href)
        if ax and "arxiv.org" in domains:
            norm_ax = f"https://arxiv.org/abs/{ax.group(1)}"
            if norm_ax not in found:
                found.append(norm_ax)
            continue
        if domain_allowed(href, domains) and href not in found:
            found.append(href)
    return found


def scan_radar(
    *,
    feeds: tuple[FeedSource, ...] = RADAR_FEEDS,
    limit: int = 12,
    max_per_source: int = 2,
    resolve_scouts: bool = True,
    allowed_domains: dict[str, str] | set[str] | None = None,
    ledger: Any = None,
    channel: str = "mode_b",
    exclude_covered: bool = True,
    http_get: Callable[[str], str] | None = None,
    timeout: float = 10.0,
) -> list[RadarItem]:
    """Poll configured discovery feeds, enforce cross-source diversity & channel-archive dedup, and resolve primary URLs."""
    from . import diversity

    domains = set(allowed_domains or PRIMARY_OBSERVATORY_DOMAINS)
    corpus = diversity.channel_archive_corpus(ledger, channel) if ledger is not None else []

    def _fetch(u: str) -> str:
        if http_get is not None:
            return http_get(u)
        resp = requests.get(u, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        resp.raise_for_status()
        return resp.text

    collected: list[RadarItem] = []
    seen_titles: set[str] = set()
    for src in feeds:
        try:
            xml_txt = _fetch(src.url)
        except Exception:
            continue
        src_items = parse_feed_xml(xml_txt, src)
        src_items.sort(key=lambda x: x.ras_score, reverse=True)
        kept_for_src = 0
        for item in src_items:
            t_key = re.sub(r"[^a-z0-9]+", " ", item.title.lower()).strip()
            if not t_key or t_key in seen_titles:
                continue
            cov = diversity.is_candidate_covered(item.title, item.summary, ledger, channel, corpus=corpus) if corpus else None
            if cov is not None:
                if exclude_covered:
                    continue
                item = RadarItem(**{**item.to_dict(), "covered_by": cov})
            seen_titles.add(t_key)
            collected.append(item)
            kept_for_src += 1
            if max_per_source > 0 and kept_for_src >= max_per_source:
                break

    collected.sort(key=lambda x: (1 if x.primary_urls else 0, x.ras_score), reverse=True)
    top = collected[: max(1, limit * 2)]

    if resolve_scouts:
        resolved: list[RadarItem] = []
        for item in top:
            if item.primary_urls:
                resolved.append(item)
                continue
            try:
                art_html = _fetch(item.url)
                prim = extract_primary_urls_from_html(art_html, domains)
                if prim:
                    item = RadarItem(
                        **{
                            **item.to_dict(),
                            "primary_urls": prim[:5],
                            "ras_score": round(min(100.0, item.ras_score + 6.0), 1),
                        }
                    )
            except Exception:
                pass
            resolved.append(item)
        resolved.sort(key=lambda x: (1 if x.primary_urls else 0, x.ras_score), reverse=True)
        return resolved[:limit]

    return top[:limit]
