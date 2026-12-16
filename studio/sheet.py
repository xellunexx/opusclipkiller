"""Contact sheet for a mode_b render: one still per shot, with its time, the line spoken over it and the vision
step's verdict (review of 2026-12-04: "Done looks like: a contact sheet for the new render, one still per shot with
its time and the line spoken, and the vision step's verdict per shot")."""

from __future__ import annotations

import io
import json
import subprocess
import textwrap
from pathlib import Path
from typing import Any

TILE_W, TILE_H = 270, 480
TEXT_H = 250
COLS = 5
FONT = Path(r"C:\Windows\Fonts\arial.ttf")
FONT_B = Path(r"C:\Windows\Fonts\arialbd.ttf")


def _still(video: Path, t: float) -> bytes:
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={TILE_W}:{TILE_H}", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError(f"still failed at {t:.2f}s")
    return p.stdout


def verdict(pick: dict[str, Any]) -> dict[str, Any]:
    """Per shot: did every sampled frame pass the safety gate, did it fit the line, any hardware, what it shows."""
    checks = pick.get("frame_checks") or []
    fits = [c.get("fit") or {} for c in checks]
    return {"safe": bool(checks) and all(c.get("ok") for c in checks),
            "fit": pick.get("fit", "unchecked"),
            "hardware": any(f.get("hardware") for f in fits),
            "frames_checked": len(checks),
            "describe": next((f.get("describe") for f in fits if f.get("describe")),
                             next((c.get("describe") for c in checks if c.get("describe")), ""))}


def make(work: Path, final: Path, picks: list[dict[str, Any]], qc_mode_b: dict[str, Any] | None = None) -> Path:
    """Writes contact_sheet.jpg and shots.json into the render folder; returns the sheet's path."""
    from PIL import Image, ImageDraw, ImageFont
    f, fb = ImageFont.truetype(str(FONT), 17), ImageFont.truetype(str(FONT_B), 19)
    rows = (len(picks) + COLS - 1) // COLS
    sheet = Image.new("RGB", (COLS * TILE_W, rows * (TILE_H + TEXT_H)), (18, 18, 24))
    d = ImageDraw.Draw(sheet)
    cov = (qc_mode_b or {}).get("sharp_fraction") or []
    shots = []
    for n, p in enumerate(picks):
        s, e = p["span"]
        v = verdict(p)
        row = {"shot": n + 1, "beat": p["beat"], "start": s, "end": e, "seconds": round(e - s, 2),
               "line": p.get("line", ""), "query": p.get("query", ""), "asset": p["asset_key"],
               "title": p.get("title", ""), **v,
               "sharp_fraction": cov[n] if n < len(cov) else None}
        shots.append(row)
        x, y = (n % COLS) * TILE_W, (n // COLS) * (TILE_H + TEXT_H)
        tile = Image.open(io.BytesIO(_still(final, (s + e) / 2))).convert("RGBA")
        ov = Image.new("RGBA", (TILE_W, TILE_H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        # Subtle YouTube Shorts UI chrome ghost overlay (scaled from 1080x1920 -> 270x480)
        sx, sy = TILE_W / 1080.0, TILE_H / 1920.0
        od.rectangle([0, 0, TILE_W, int(288 * sy)], fill=(255, 60, 60, 28))
        od.rectangle([int(888 * sx), int(288 * sy), TILE_W, int(1500 * sy)], fill=(255, 60, 60, 28))
        od.rectangle([0, int(1500 * sy), TILE_W, TILE_H], fill=(255, 60, 60, 28))
        od.rectangle([int(48 * sx), int(288 * sy), int(888 * sx), int(1500 * sy)], outline=(0, 229, 255, 90), width=1)
        tile = Image.alpha_composite(tile, ov).convert("RGB")
        sheet.paste(tile, (x, y))
        ok = v["safe"] and v["fit"] == "match" and not v["hardware"]
        tag = "MATCH" if v["fit"] == "match" else ("NO MATCH" if v["fit"] == "no_match" else v["fit"].upper())
        d.text((x + 8, y + TILE_H + 6), f"#{n + 1}  {s:.1f}-{e:.1f}s  ({e - s:.1f}s)", font=fb, fill=(255, 255, 255))
        d.text((x + 8, y + TILE_H + 30), f"{tag} | safe {'yes' if v['safe'] else 'NO'} | hw "
               f"{'YES' if v['hardware'] else 'no'}", font=fb, fill=(120, 230, 120) if ok else (255, 170, 60))
        ty = y + TILE_H + 56
        for ln in textwrap.wrap(f"\u201c{row['line']}\u201d", 30)[:5]:
            d.text((x + 8, ty), ln, font=f, fill=(230, 230, 160))
            ty += 21
        if row["query"]:
            d.text((x + 8, ty), f"from: {row['query']}"[:34], font=f, fill=(150, 200, 255))
            ty += 21
        for ln in textwrap.wrap(f"sees: {v['describe']}", 30)[:3]:
            d.text((x + 8, ty), ln, font=f, fill=(180, 190, 210))
            ty += 21
    out = work / "contact_sheet.jpg"
    sheet.save(out, quality=88)
    (work / "shots.json").write_text(json.dumps(shots, indent=1, ensure_ascii=False), encoding="utf-8")
    return out
