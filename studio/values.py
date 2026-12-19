"""How a value is written for the viewer. One formatter for every value that is drawn, spoken, captioned or
published, so the chart and the narration can never disagree (second review C34)."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

STEP = {"currency": Decimal("0.01"), "index": Decimal("0.1")}
MONTHS_FULL = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
               "November", "December"]


def quantize(v: float | str, unit: str) -> Decimal:
    """Half-up from the shortest decimal repr: a binary float 3.775 printed with '.2f' gave 3.77."""
    d = Decimal(v) if isinstance(v, str) else Decimal(repr(float(v)))
    return d.quantize(STEP.get(unit, Decimal("0.01")), rounding=ROUND_HALF_UP)


def fmt(v: float | str, unit: str) -> str:
    q = quantize(v, unit)
    return f"${q:,}" if unit == "currency" else f"{q:,}"


def month_name(ym: str) -> str:
    """'2019-06' -> 'June 2019' (spoken / written form)."""
    return f"{MONTHS_FULL[int(ym[5:7]) - 1]} {ym[:4]}"


def month_label(ym: str) -> str:
    """'2019-06' -> 'Jun 2019' (chart label form)."""
    return datetime.strptime(ym, "%Y-%m").strftime("%b %Y")


def axis_years(dates: list[str]) -> list[tuple[int, str]]:
    """Year tick labels a line chart prints for these monthly dates: Januaries (or the first point when there is
    none), thinned to at most 4."""
    years = [(i, d[:4]) for i, d in enumerate(dates) if d.endswith("-01")]
    if not years:
        years = [(0, dates[0][:4])] if dates else []
    step = max(1, -(-len(years) // 4))
    return years[::step]


class ExpansionGuard(RuntimeError):
    """A string still holding a placeholder brace reached a renderer, the voice or the publisher: fail closed (an
    unexpanded '{d:x.to}' would otherwise be spoken, burned into captions or published as a title)."""


def guard(*texts: str | None) -> None:
    for t in texts:
        if t and ("{" in t or "}" in t):
            raise ExpansionGuard(f"unexpanded placeholder text reached output: {t[:80]!r}")


# Operator rule (2026-12-19): a Short's description has no links: a URL, a www. address, youtu.be, or a bare domain.
LINK_RE = re.compile(r"https?://|\bwww\.|\byoutu\.be/|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|gov|edu|int|io|co|"
                     r"uk|de|eu|me|ly|tv|ai|app|dev|info)\b(?!\.?[a-z])", re.I)


def has_link(text: str | None) -> str | None:
    """The first link-looking piece of `text`, or None."""
    m = LINK_RE.search(text or "")
    return m.group(0) if m else None
