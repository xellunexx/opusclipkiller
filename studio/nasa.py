"""NASA Image and Video Library adapter (https://images.nasa.gov/docs/images.nasa.gov_api_docs.pdf). No API key."""

from __future__ import annotations

from typing import Any

import requests

API = "https://images-api.nasa.gov/search"
UA = {"User-Agent": "studio-shorts-experiment/1 (+local)"}
VIDEO_PREF = ("~large.mp4", "~orig.mp4", "~medium.mp4")
IMAGE_PREF = ("~orig.jpg", "~large.jpg", "~medium.jpg")


def search(query: str, media_type: str, *, page_size: int = 40, timeout: float = 30) -> list[dict[str, Any]]:
    """Return search items: each has 'record' (data[0]) and 'href' (collection.json)."""
    r = requests.get(API, params={"q": query, "media_type": media_type, "page_size": page_size},
                     headers=UA, timeout=timeout)
    r.raise_for_status()
    out = []
    for item in r.json().get("collection", {}).get("items", []):
        data = item.get("data") or []
        if data and item.get("href"):
            out.append({"record": data[0], "href": item["href"]})
    return out


def collection_urls(href: str, *, timeout: float = 30) -> list[str]:
    r = requests.get(href.replace("http://", "https://", 1), headers=UA, timeout=timeout)
    r.raise_for_status()
    return [u.replace("http://", "https://", 1) for u in r.json()]


def pick_rendition(urls: list[str], media_type: str) -> str | None:
    prefs = VIDEO_PREF if media_type == "video" else IMAGE_PREF
    for suffix in prefs:
        for u in urls:
            if u.lower().endswith(suffix):
                return u
    return None


def download(url: str, dest, *, timeout: float = 120) -> None:
    with requests.get(url, headers=UA, timeout=timeout, stream=True) as r:
        r.raise_for_status()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with open(tmp, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
        tmp.replace(dest)
