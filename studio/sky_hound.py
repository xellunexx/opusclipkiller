"""The sky hound: asks the SDSS archive for strange real objects and turns each into a topic card with its real picture.

News is what the other hound reads (studio/hound.py); this one reads data. Numbers come from the SQL row, never from
the model. No page confirms an object yet, so every card says "unconfirmed" until a writer finds one: the archive's
automatic fits are wrong at their extremes often enough that a card never presents a row as a discovery.
Design: docs/superpowers/specs/2026-12-18-sky-hound-sdss-design.md
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode

import yaml

from . import hound, hound_store
from .ledger import Ledger

DR = "https://skyserver.sdss.org/dr18"
SQL_URL = f"{DR}/SkyServerWS/SearchTools/SqlSearch"
CUTOUT_URL = f"{DR}/SkyServerWS/ImgCutout/getjpeg"
CREDIT = "Image: Sloan Digital Sky Survey (SDSS), CC BY 4.0, www.sdss.org"
QUERIES = Path(__file__).with_name("sky_queries.yaml")
PICTURES = Path(__file__).resolve().parents[1] / "studio_data" / "sky_hound"
PIPELINE_RISK = "automatic archive fit: at its extremes it is often a fitting error; check the picture and find a page"

SKY_SYSTEM = (
    "You are the hound of a faceless space Shorts channel. You get one real object from the SDSS sky survey: its "
    "numbers and the question it was found for. Find the story a viewer would stop for. Never invent a fact or a "
    "number: use only the numbers given. Return strictly valid JSON only."
)


def load_queries(path: Path = QUERIES) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


def _http_get(url: str) -> bytes:
    import requests
    r = requests.get(url, timeout=90)
    r.raise_for_status()
    return r.content


def sql(cmd: str, http_get: Callable[[str], bytes] = _http_get) -> list[dict]:
    data = json.loads(http_get(f"{SQL_URL}?{urlencode({'format': 'json', 'cmd': cmd})}"))
    if isinstance(data, dict):                                   # SkyServer answers errors as one JSON object
        raise hound.HoundError(f"SkyServer: {data.get('ErrorMessage') or data}"[:300])
    return list(data[0].get("Rows") or [])


def cutout(ra: float, dec: float, path: Path, http_get: Callable[[str], bytes] = _http_get) -> None:
    path.write_bytes(http_get(f"{CUTOUT_URL}?{urlencode({'ra': ra, 'dec': dec, 'scale': 0.2, 'width': 512, 'height': 512})}"))


def explore_url(ra: float, dec: float) -> str:
    return f"{DR}/VisualTools/explore/summary?{urlencode({'ra': ra, 'dec': dec})}"


def _prompt(q: dict, row: dict) -> str:
    return f"""QUESTION THIS OBJECT WAS FOUND FOR: {q['question']}
HOW IT WAS FOUND: {q.get('note') or 'the archive automatic fit'}
ITS ROW FROM THE SDSS ARCHIVE (the only numbers you may use): {json.dumps(row)}

Return JSON with exactly these keys:
{{"topic": "2-6 word topic", "angle": "the story the way a viewer would retell it, one sentence",
 "pull": ["lever names from: {', '.join(hound.LEVERS)}"], "pull_evidence": "which number or label in the row makes it pull",
 "first_line": "the first spoken line of the Short", "scale": "a familiar comparison, with no number that is not in the row",
 "fact_sid": null, "risks": ["what a writer must check"], "format_idea": "optional", "footage_query": "2-3 words",
 "parts": [{{"n": 1, "covers": "what part 1 covers"}}], "score": 1-10, "score_why": "one sentence"}}"""


def run(ledger: Ledger, runner, *, queries: list[dict] | None = None, http_get: Callable[[str], bytes] = _http_get,
        cutout: Callable[[float, float, Path], None] | None = None, pictures: Path = PICTURES,
        status: Callable[..., Any] | None = None) -> dict:
    """One pass over the queries; returns counts. A query or object that fails is recorded and skipped."""
    hound_store.ensure(ledger)
    cut = cutout or (lambda ra, dec, p: globals()["cutout"](ra, dec, p, http_get))
    pictures.mkdir(parents=True, exist_ok=True)
    seen = hound._seen_urls(ledger)
    counts = {"queries": 0, "cards": 0, "skipped": 0}
    for q in (load_queries() if queries is None else queries):
        if status:
            status(now=f"sky hound: {q['id']}")
        try:
            rows = sql(q["sql"], http_get)
        except Exception as exc:  # noqa: BLE001 - one bad query never stops the others
            hound_store.event(ledger, "sky_hound", "skip", q["id"], reason=f"{type(exc).__name__}: {exc}"[:300])
            counts["skipped"] += 1
            continue
        counts["queries"] += 1
        new = [r for r in rows if explore_url(r["ra"], r["dec"]) not in seen][: int(q.get("top", 1))]
        for row in new:
            url = explore_url(row["ra"], row["dec"])
            try:
                pic = pictures / f"{q['id']}-{row.get('objid') or row.get('specobjid')}.jpg"
                cut(row["ra"], row["dec"], pic)
                card = hound._verify(hound._card_from_model(runner.complete_json(_prompt(q, row), system=SKY_SYSTEM), []), None)
            except Exception as exc:  # noqa: BLE001
                hound_store.event(ledger, "sky_hound", "skip", url, reason=f"{type(exc).__name__}: {exc}"[:300])
                counts["skipped"] += 1
                continue
            card["fact"]["url"] = url
            card["advice"] = ["unconfirmed: no page names this object yet; the writer must find one"]
            card["risks"] = [q["note"] if q.get("trust") == "voted" and q.get("note") else PIPELINE_RISK, *card["risks"]]
            card.update(kind="sky", sources=[{"url": url, "label": "SDSS SkyServer"}],
                        sky={"query": q["id"], "question": q["question"], "row": row, "picture": str(pic), "credit": CREDIT})
            hound_store.add_card(ledger, card)
            seen.add(url)
            counts["cards"] += 1
    return counts
