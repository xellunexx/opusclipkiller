"""Fetch the positions studio/flight.py draws: JPL Horizons, heliocentric ecliptic, AU. Run by hand, not by a render.

    .venv/Scripts/python.exe scripts/fetch_flight_data.py voyager-1
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import requests

API = "https://ssd.jpl.nasa.gov/api/horizons.api"
OUT = Path(__file__).resolve().parent.parent / "studio" / "flight_data"
# craft: Horizons id, then (start, stop, step) spans: fine steps while it passes planets, coarse ones after
CRAFT = {"voyager-1": ("-31", [("1977-09-06", "1982-01-01", "5 d"), ("1982-01-01", "2026-12-10", "60 d")])}
# planet: Horizons id, orbital period in days, sampling step. One full orbit each; flight.py repeats it.
PLANETS = {"earth": ("399", 365.256, "5 d"), "jupiter": ("5", 4332.59, "30 d"), "saturn": ("6", 10759.22, "60 d"),
           "uranus": ("7", 30688.5, "200 d"), "neptune": ("8", 60182.0, "400 d")}


def vectors(body: str, start: str, stop: str, step: str) -> list[list[float]]:
    r = requests.get(API, timeout=90, params={
        "format": "json", "COMMAND": f"'{body}'", "OBJ_DATA": "'NO'", "MAKE_EPHEM": "'YES'",
        "EPHEM_TYPE": "'VECTORS'", "CENTER": "'500@10'", "REF_PLANE": "'ECLIPTIC'", "OUT_UNITS": "'AU-D'",
        "VEC_TABLE": "'1'", "CSV_FORMAT": "'YES'", "START_TIME": f"'{start}'", "STOP_TIME": f"'{stop}'",
        "STEP_SIZE": f"'{step}'"})
    r.raise_for_status()
    text = r.json().get("result", "")
    m = re.search(r"\$\$SOE(.*?)\$\$EOE", text, re.S)
    if not m:
        raise SystemExit(f"{body}: Horizons returned no table: {text[-400:]}")
    rows = [[x.strip() for x in line.split(",")] for line in m.group(1).strip().splitlines()]
    return [[float(p[0]), round(float(p[2]), 5), round(float(p[3]), 5), round(float(p[4]), 5)] for p in rows]


def main(name: str) -> None:
    body, spans = CRAFT[name]
    path: list[list[float]] = []
    for span in spans:
        path += [row for row in vectors(body, *span) if not path or row[0] > path[-1][0]]
    planets = {}
    for planet, (pid, period, step) in PLANETS.items():
        # one whole period that starts early enough to stay inside Horizons' planet tables
        start = 2451545.0 - period
        planets[planet] = {"period": period, "rows": vectors(pid, f"JD{start}", f"JD{start + period}", step)}
    OUT.mkdir(exist_ok=True)
    doc = {"source": "NASA/JPL Horizons, heliocentric ecliptic J2000, AU", "columns": ["jd", "x", "y", "z"],
           "path": path, "planets": planets}
    (OUT / f"{name}.json").write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    print(name, len(path), "positions", {k: len(v["rows"]) for k, v in planets.items()})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "voyager-1")
