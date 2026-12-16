"""NASA Scientific Visualization Studio (SVS) keyless adapter (https://svs.gsfc.nasa.gov/api/).

Slice 3 (D3=A): US government public domain (GSFC) animations & visualizations, including native
1080x1920 vertical 9:16 assets. Prioritizes native vertical assets first when `vertical_first=True`.
Audio is ALWAYS stripped downstream via `-an` because some SVS releases include third-party music.
"""

from __future__ import annotations

from typing import Any

import requests

API = "https://svs.gsfc.nasa.gov/api/"
UA = {"User-Agent": "studio-shorts-experiment/1 (+local)"}
VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".webm")


def _extract_media_items(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect candidate video file dicts from SVS API entry (supports media_groups, movies, files)."""
    out: list[dict[str, Any]] = []
    for grp in entry.get("media_groups") or []:
        if not isinstance(grp, dict):
            continue
        for item in grp.get("items") or []:
            if isinstance(item, dict) and item.get("url"):
                out.append(item)
    for key in ("movies", "files", "media"):
        vals = entry.get(key)
        if isinstance(vals, list):
            for item in vals:
                if isinstance(item, dict) and item.get("url"):
                    out.append(item)
    return out


def _is_video_item(item: dict[str, Any]) -> bool:
    url = str(item.get("url") or "").lower().split("?", 1)[0]
    mtype = str(item.get("media_type") or item.get("type") or "").lower()
    if any(url.endswith(ext) for ext in VIDEO_EXTS):
        return True
    return mtype in ("movie", "video") and bool(url)


def _pick_best_video(items: list[dict[str, Any]], *, vertical_first: bool) -> tuple[str, int, int] | None:
    vids = [it for it in items if _is_video_item(it)]
    if not vids:
        return None

    def rank(it: dict[str, Any]) -> tuple[int, int, int]:
        w = int(it.get("width") or 0)
        h = int(it.get("height") or 0)
        url = str(it.get("url") or "").lower()
        is_mp4 = 0 if url.split("?", 1)[0].endswith(".mp4") else 1
        if vertical_first:
            if w == 1080 and h == 1920:
                tier = 0
            elif h > w > 0:
                tier = 1
            else:
                tier = 2
        else:
            tier = 0
        return (tier, is_mp4, -(w * h))

    best = min(vids, key=rank)
    url = str(best["url"]).replace("http://", "https://", 1)
    return url, int(best.get("width") or 0), int(best.get("height") or 0)


def _provenance_badge(entry: dict[str, Any]) -> str:
    text = f"{entry.get('title') or ''} {entry.get('description') or ''}".lower()
    if any(k in text for k in ("camera", "footage", "photograph", "imagery", "sdo", "iris", "solar dynamics")):
        return "CAMERA"
    return "VISUALIZATION"


def search(query: str, *, vertical_first: bool = True, limit: int = 30, timeout: float = 30.0) -> list[dict[str, Any]]:
    """Query the keyless NASA SVS API and return normalized video items, native 1080x1920 vertical first."""
    r = requests.get(API, params={"search": query, "limit": limit}, headers=UA, timeout=timeout)
    r.raise_for_status()
    payload = r.json()
    raw_entries = payload.get("results", []) if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])

    items: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_entries):
        if not isinstance(entry, dict):
            continue
        svs_id = entry.get("id") or entry.get("svs_id")
        if svs_id is None:
            continue
        picked = _pick_best_video(_extract_media_items(entry), vertical_first=vertical_first)
        if not picked:
            continue
        url, w, h = picked
        rec = {
            "svs_id": str(svs_id),
            "title": str(entry.get("title") or ""),
            "description": str(entry.get("description") or ""),
            "keywords": entry.get("keywords") or [],
            "credits": entry.get("credits") or "",
            "producers": entry.get("producers") or "",
            "scientists": entry.get("scientists") or "",
            "animators": entry.get("animators") or "",
            "project": entry.get("project") or "",
            "release_date": str(entry.get("release_date") or ""),
            "center": str(entry.get("center") or "GSFC"),
            "media_type": "video",
        }
        items.append({
            "source": "nasa_svs",
            "svs_id": str(svs_id),
            "asset_key": f"nasa_svs:{svs_id}",
            "media_type": "video",
            "url": url,
            "width": w,
            "height": h,
            "is_vertical": bool(h > w > 0),
            "provenance_badge": _provenance_badge(entry),
            "record": rec,
            "_order": idx,
        })

    if vertical_first:
        items.sort(key=lambda x: (
            0 if (x["width"] == 1080 and x["height"] == 1920) else (1 if x["is_vertical"] else 2),
            x["_order"],
        ))
    for it in items:
        it.pop("_order", None)
    return items[:limit]
