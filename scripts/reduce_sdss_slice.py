"""Reduce an SDSS SkyServer CSV of the equatorial slice to the ladder's shipped map (2026-12-18).

The operator ran this query on https://skyserver.sdss.org/dr17/SearchTools/sql (the site forbids automated fetching):
    SELECT ra, dec, z FROM SpecObj WHERE class = 'GALAXY' AND zWarning = 0
    AND dec BETWEEN -2 AND 2 AND z BETWEEN 0.001 AND 0.15
Usage (the CSV is untrusted data, so run with -I):
    python -I scripts/reduce_sdss_slice.py CSV studio/ladder_maps/sdss_equatorial.json
"""
from __future__ import annotations

import csv
import json
import sys

C_KMS, H0 = 299792.458, 71.0          # Gott et al. 2005 §II: "H0 ... = 71 km/sec Mpc"
RA_SIDE = (115.0, 255.0)              # the half of the slice the wall is in
WALL_RA = (8.7 * 15, 13.7 * 15)       # Gott et al. 2005: "stretches from 8.7h to 13.7h"
WALL_D = (215.0, 370.0)               # Gott et al. 2005: "at a distance of 215 – 370 Mpc"
MAX_POINTS = 20000


def main(src: str, out: str) -> None:
    rows = []
    with open(src, encoding="utf-8") as f:
        lines = [ln for ln in f if not ln.startswith("#")]
    for r in csv.DictReader(lines):
        ra, z = float(r["ra"]), float(r["z"])
        if not (RA_SIDE[0] <= ra <= RA_SIDE[1] and abs(float(r["dec"])) <= 2.0 and 0.001 <= z <= 0.15):
            continue
        d = C_KMS * z / H0
        wall = int(WALL_RA[0] <= ra <= WALL_RA[1] and WALL_D[0] <= d <= WALL_D[1])
        rows.append([round(ra, 3), round(d, 1), wall])
    walls = [r for r in rows if r[2]]
    rest = [r for r in rows if not r[2]]
    stride = max(1, -(-len(rest) // max(1, MAX_POINTS - len(walls))))
    pts = sorted(walls + rest[::stride], key=lambda r: r[1])
    doc = {
        "source": "SDSS DR17 SpecObj, equatorial slice (-2 < dec < 2), galaxies with zWarning = 0, 0.001 < z < 0.15",
        "query": "SELECT ra, dec, z FROM SpecObj WHERE class = 'GALAXY' AND zWarning = 0 AND dec BETWEEN -2 AND 2 "
                 "AND z BETWEEN 0.001 AND 0.15",
        "rows_in": len(rows), "stride_outside_wall": stride,
        "h0": H0, "wall_ra_deg": list(WALL_RA), "wall_d_mpc": list(WALL_D),
        "window_source": "Gott et al. 2005, ApJ 624:463 (arXiv astro-ph/0310571)",
        "tag": "SDSS DATA: EACH DOT A REAL GALAXY",
        "credit": "Galaxy map: SDSS DR17 (public domain), sdss.org; the wall's place: Gott et al. 2005, ApJ 624:463",
        "points": pts,
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(doc, f, separators=(",", ":"))
    print(f"{len(rows)} galaxies in the wall's half, {len(walls)} in the wall, {len(pts)} written (stride {stride})")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
