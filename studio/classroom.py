"""The classroom path: a finished 16:9 classroom film (code-drawn teacher, students and projector slides) becomes a
render the board can review and upload, through the same publish gates as a Short.

Operator, 2026-12-18: "дяволски мн харесвам училищната стая", upload it with a description and thumbnail, and let a
topic take the classroom path; the evidence gate stays ("Prove every number"), the general scene engine is a later
task ("Film now, engine later"). So this module takes the film and its engine source as they are, and:
- QC: 1920x1080, 60 fps, 30 s to 10 min, -16.5..-11.5 LUFS, true peak <= -1 dBTP, Rec.709 tags, an audio track;
- evidence: every number in every subtitle and slide label is a claim, and every claim is an exact sentence of an
  allowlisted primary page (sources.fetch_page + sources.find_quote, the Shorts' own matcher) whose number equals
  the one shown, or is larger than it when the text says "over", "more than" or ">". A number that is not a claim
  (a figure of speech) must be listed as exempt with its reason; anything else fails;
- the render folder pins the video, the engine source, the proven texts and the receipt (render_id, ledger row)."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from . import media, sources
from .ledger import Ledger, utc_now
from .script import MAX_DESC_BYTES

EVIDENCE_VERSION = "classroom-1"
# operator 2026-12-19: a code-drawn 9:16 Short ("Why Aliens Should Fear Earth") goes up through this same path, with the
# same proof of every number on screen; only the frame, the length and the credit line differ
PROFILES = {
    "classroom_16x9": {"width": 1920, "height": 1080, "fps": 60.0, "min_sec": 30.0, "max_sec": 600.0,
                       "lufs": (-16.5, -11.5), "true_peak_max": -1.0, "format": "long",
                       "credit": "Animation, illustrations, sound and music made in code by this channel. The teacher "
                                 "and students are fictional."},
    "short_9x16": {"width": 1080, "height": 1920, "fps": 30.0, "min_sec": 15.0, "max_sec": 180.0,
                   "lufs": (-16.5, -11.5), "true_peak_max": -1.0, "format": "short",
                   "credit": "Narration: synthetic voice. Every picture is an illustration drawn in code by this "
                             "channel; none is a photograph. Animation and music made in code by this channel."},
}
QC = PROFILES["classroom_16x9"]
THUMB_SIZE = (1280, 720)

_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
          "eleven": 11, "twelve": 12, "twenty": 20, "hundred": 100, "thousand": 1e3, "dozen": 12}
_SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
# a number as shown: digits (with , and .) or a number word, then an optional scale word; "one" is left out (it is
# an article far more often than a count: "one tiny world")
NUMBER = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|(?:" + "|".join(_WORDS) + r")\b)"
                    r"(?:\s+(?:thousand|million|billion|trillion)s?\b)?"
                    r"|\b(?:a\s+)?(?:thousand|million|billion|trillion)s?\b", re.I)
_OVER = re.compile(r"(?:over|more than|>|at least|above)\s*$", re.I)


class ClassroomError(ValueError):
    pass


def value(token: str) -> float | None:
    """'12,756' -> 12756, '4.5 billion' -> 4.5e9, 'four' -> 4, '40,208,000,000,000' -> 4.0208e13; None for a bare
    scale word ('billions')."""
    t = token.lower().strip()
    m = re.match(r"^(?:a\s+)?([\d,]*\.?\d+|[a-z]+)(?:\s+([a-z]+))?$", t)
    if not m:
        return None
    head, scale = m.group(1), (m.group(2) or "").rstrip("s")
    if head.rstrip("s") in _SCALE and not scale:
        return None
    try:
        n = float(head.replace(",", "")) if head[0].isdigit() or head[0] == "." else float(_WORDS[head])
    except (KeyError, ValueError):
        return None
    return n * _SCALE.get(scale, 1.0)


def numbers_in(text: str) -> list[dict]:
    """Every number in an on-screen text, with whether the text says it is a lower bound ('over four years')."""
    out = []
    for m in NUMBER.finditer(text):
        out.append({"says": m.group(0).strip(), "value": value(m.group(0)), "over": bool(_OVER.search(text[:m.start()]))})
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def verify(doc: dict, fetch: Callable[[str], sources.Page]) -> dict:
    """Checks every claim of a classroom script against its fact's page, then that every number on screen is claimed
    or exempt. `doc`: {"texts": [...], "facts": [{"id", "url", "quote"}], "claims": [{"says", "fact"} or
    {"says", "exempt": reason}]}. Returns {"ok", "facts": [...with final_url, page_sha256, verified], "claims": [...],
    "unclaimed": [...], "problems": [...]}."""
    problems: list[str] = []
    facts = {}
    for f in doc.get("facts") or []:
        rec = {"id": f["id"], "url": f["url"], "quote": f["quote"], "verified": False}
        try:
            page = fetch(f["url"])
            if not page.blocks:  # a bot wall or a script-only page: the quote cannot be judged, the URL must change
                problems.append(f"PAGE_UNREADABLE:{f['id']}: {f['url']} gave no readable text (a bot check or a "
                                f"script-only page); cite another copy of the same source (arXiv, the publisher, the author)")
                facts[f["id"]] = rec
                continue
            found = sources.find_quote(page.blocks, f["quote"])
            rec.update(final_url=page.final_url, page_sha256=page.body_sha256, verified=found is not None)
            if found is None:
                problems.append(f"QUOTE_NOT_ON_PAGE:{f['id']}: the quote is not 1-3 whole sentences of {f['url']}")
        except Exception as exc:  # a page that cannot be read proves nothing
            problems.append(f"PAGE_UNREADABLE:{f['id']}:{type(exc).__name__}: {str(exc)[:160]}")
        facts[f["id"]] = rec
    claims = []
    for c in doc.get("claims") or []:
        rec = dict(c)
        if c.get("exempt"):
            rec["ok"] = bool(str(c["exempt"]).strip())
        else:
            f = facts.get(c.get("fact"))
            shown = value(c["says"])
            quoted = [n["value"] for n in numbers_in(f["quote"])] if f else []
            if f is None or not f["verified"]:
                rec["ok"], rec["why"] = False, f"fact {c.get('fact')!r} is missing or not verified"
            elif shown is None:  # a bare scale word ("billions of galaxies") must be the quote's own word
                word = re.sub(r"^a\s+", "", _norm(c["says"]))
                rec["ok"] = word in {re.sub(r"^a\s+", "", _norm(n["says"])) for n in numbers_in(f["quote"])}
                rec["why"] = f"the quote says {word}" if rec["ok"] else f"the quote does not say {word}"
            elif c.get("over"):  # above it, or the same number that the quote also calls a lower bound
                rec["ok"] = any(n["value"] is not None and (n["value"] > shown or (n["over"] and abs(n["value"] - shown) <= 1e-9 * shown))
                                for n in numbers_in(f["quote"]))
                rec["why"] = f"the quote holds a number above {c['says']}" if rec["ok"] else f"no number in the quote is above {c['says']}"
            else:
                rec["ok"] = any(q is not None and abs(q - shown) <= 1e-9 * max(1.0, abs(shown)) for q in quoted)
                rec["why"] = f"the quote says {c['says']}" if rec["ok"] else f"the quote does not say {c['says']}"
        if not rec["ok"]:
            problems.append(f"CLAIM_UNPROVEN:{c['says']}: {rec.get('why') or 'empty exemption'}")
        claims.append(rec)
    by_says: dict[str, list[dict]] = {}
    for c in claims:
        by_says.setdefault(_norm(c["says"]), []).append(c)
    unclaimed = []
    for t in doc.get("texts") or []:
        for n in numbers_in(t):
            mine = by_says.get(_norm(n["says"])) or []
            # a lower bound on screen ("over 40 trillion") needs a claim that checked it as one
            if not any(c.get("exempt") or bool(c.get("over")) == n["over"] for c in mine):
                unclaimed.append({"text": t, "says": n["says"], "over": n["over"]})
    for u in unclaimed:
        why = ""
        if by_says.get(_norm(u["says"])):  # claimed, but not as the text shows it: say how, or the claim is re-sent
            why = (": shown as a lower bound ('over', 'at least'), so its claim needs \"over\": true" if u["over"] else
                   ": shown as an exact number, but its only claim is a lower bound (\"over\": true)")
        problems.append(f"NUMBER_UNCLAIMED:{u['says']!r} in {u['text'][:80]!r}{why}")
    return {"version": EVIDENCE_VERSION, "ok": not problems, "facts": list(facts.values()), "claims": claims,
            "unclaimed": unclaimed, "problems": problems, "texts_sha256": texts_sha(doc.get("texts") or [])}


def texts_sha(texts: Iterable[str]) -> str:
    return hashlib.sha256(json.dumps(list(texts), ensure_ascii=False).encode("utf-8")).hexdigest()


def evidence_ok(receipt: dict, script_doc: dict | None = None) -> bool:
    """publish.evidence_ok for a classroom render: this module's verifier passed, every claim held, and (when the
    script is given) the proven texts are the script's texts."""
    ev = receipt.get("evidence") or {}
    if ev.get("version") != EVIDENCE_VERSION or ev.get("ok") is not True or ev.get("unclaimed"):
        return False
    if not ev.get("claims") or not all(c.get("ok") for c in ev["claims"]) or not all(f.get("verified") for f in ev.get("facts") or []):
        return False
    return script_doc is None or texts_sha(script_doc.get("texts") or []) == ev.get("texts_sha256")


# ---- the engine's texts --------------------------------------------------------------------------------------------
def engine_texts(source: Path) -> dict:
    """The subtitles (timeline.subs) and the slide labels (string literals passed to film.py's text()) of an engine
    folder: what the film shows, read from the source that rendered it."""
    spec = importlib.util.spec_from_file_location("_classroom_timeline", source / "timeline.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # the timeline is plain data built at import (no I/O)
    subs = [{"t0": round(a, 3), "t1": round(b, 3), "speaker": who, "text": txt} for a, b, who, txt in mod.subs]
    labels: list[str] = []
    for node in ast.walk(ast.parse((source / "film.py").read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "text" and len(node.args) >= 2:
            a = node.args[1]
            if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.strip() and a.value not in labels:
                labels.append(a.value)
    return {"subs": subs, "labels": labels}


def srt(subs: list[dict]) -> str:
    def ts(x: float) -> str:
        ms = int(round(x * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{ts(s['t0'])} --> {ts(s['t1'])}\n{s['text']}\n" for i, s in enumerate(subs, 1))


# ---- QC --------------------------------------------------------------------------------------------------------------
def probe(video: Path) -> dict:
    """Measured facts of a video file (ffprobe + ffmpeg ebur128)."""
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
                                   capture_output=True, text=True, check=True).stdout)
    v = next((s for s in pr["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in pr["streams"] if s["codec_type"] == "audio"), None)
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    out = {"width": v.get("width"), "height": v.get("height"), "fps": round(float(num) / float(den or 1), 3),
           "duration": round(float(pr["format"].get("duration") or 0), 3), "has_audio": a is not None,
           "color": {k: v.get(k) for k in ("color_primaries", "color_transfer", "color_space")}}
    if a is not None:
        log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vn", "-af", "ebur128=peak=true",
                              "-f", "null", "-"], capture_output=True, text=True).stderr
        tail = log[log.rfind("Summary:"):]
        i = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
        p = re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail)
        out.update(lufs=float(i.group(1)) if i else None, true_peak=float(p.group(1)) if p else None)
    return out


def qc_problems(m: dict, profile: str = "classroom_16x9") -> list[str]:
    QC = PROFILES[profile]
    p = []
    if (m.get("width"), m.get("height")) != (QC["width"], QC["height"]):
        p.append(f"QC_SIZE:{m.get('width')}x{m.get('height')}, want {QC['width']}x{QC['height']}")
    if abs((m.get("fps") or 0) - QC["fps"]) > 0.01:
        p.append(f"QC_FPS:{m.get('fps')}, want {QC['fps']:g}")
    if not QC["min_sec"] <= (m.get("duration") or 0) <= QC["max_sec"]:
        p.append(f"QC_DURATION:{m.get('duration')} s, want {QC['min_sec']:g}-{QC['max_sec']:g} s")
    if not m.get("has_audio"):
        p.append("QC_NO_AUDIO")
    elif m.get("lufs") is None or not QC["lufs"][0] <= m["lufs"] <= QC["lufs"][1]:
        p.append(f"QC_LOUDNESS:{m.get('lufs')} LUFS, want {QC['lufs'][0]}..{QC['lufs'][1]}")
    elif m.get("true_peak") is None or m["true_peak"] > QC["true_peak_max"]:
        p.append(f"QC_TRUE_PEAK:{m.get('true_peak')} dBTP, want <= {QC['true_peak_max']}")
    if any(v != "bt709" for v in (m.get("color") or {}).values()):
        p.append(f"QC_COLOR:{m.get('color')}, want bt709 primaries, transfer and matrix")
    return p


# ---- thumbnail -------------------------------------------------------------------------------------------------------
def thumb_size(video: Path) -> tuple[int, int]:
    """1280x720 for a landscape film, 720x1280 for a portrait one (a Short): the frame keeps its own shape."""
    m = probe_size(video)
    return THUMB_SIZE if m[0] >= m[1] else (THUMB_SIZE[1], THUMB_SIZE[0])


def probe_size(video: Path) -> tuple[int, int]:
    v = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height", "-of", "json", str(video)],
                                  capture_output=True, text=True, check=True).stdout)["streams"][0]
    return int(v["width"]), int(v["height"])


def thumbnail(video: Path, at: float, out: Path, text: str = "") -> None:
    """A frame of the film at `at` seconds (1280x720, or 720x1280 for a portrait film), with `text` (optional) set
    large on its left third."""
    from PIL import Image, ImageDraw, ImageFont

    THUMB_SIZE = thumb_size(video)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at:.3f}", "-i", str(video), "-frames:v", "1",
                          "-vf", f"scale={THUMB_SIZE[0]}:{THUMB_SIZE[1]}", "-f", "image2pipe", "-vcodec", "png", "-"],
                         capture_output=True, check=True).stdout
    import io
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    if text:
        d = ImageDraw.Draw(im)
        font_path = next((p for p in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf") if Path(p).is_file()), None)
        size = 96
        font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()
        words, lines, cur = text.split(), [], ""
        for w in words:  # wrap to about 40% of the width
            trial = (cur + " " + w).strip()
            if d.textlength(trial, font=font) > THUMB_SIZE[0] * 0.46 and cur:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        lines.append(cur)
        y = (THUMB_SIZE[1] - len(lines) * size * 1.08) / 2
        for ln in lines:
            d.text((64, y), ln, font=font, fill=(255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0))
            y += size * 1.08
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=92)


# ---- import ----------------------------------------------------------------------------------------------------------
def import_film(ledger: Ledger, ch_name: str, *, video: Path, source: Path, claims_doc: dict, surfaces: dict,
                topic_key: str, renders_dir: Path, fetch: Callable[[str], sources.Page],
                thumb_at: float = 0.0, thumb_text: str = "", measure: Callable[[Path], dict] = probe,
                profile: str = "classroom_16x9", engine: dict | None = None) -> dict:
    """Makes a render of a finished classroom film. `claims_doc`: {"facts": [...], "claims": [...]} (the texts are
    read from `source`, or given as `engine` = {"subs": [...], "labels": [...]} by an engine that records what it
    drew); `surfaces`: {"title", "description", "tags": [...], "ask"?}; `profile`: a key of PROFILES. Records
    QC_PASSED only when the QC and the evidence both pass; either way the folder and the ledger row say why."""
    if profile not in PROFILES:
        raise ClassroomError(f"profile {profile!r}: one of {sorted(PROFILES)}")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,80}", topic_key):
        raise ClassroomError(f"topic_key {topic_key!r}: lowercase letters, digits and dashes")
    title = str(surfaces.get("title") or "")
    if not 10 <= len(title) <= 100:
        raise ClassroomError(f"TITLE_LEN:{len(title)}")
    eng = engine or engine_texts(source)
    texts = [s["text"] for s in eng["subs"]] + eng["labels"]
    ev = verify({"texts": texts, **claims_doc}, fetch)
    m = measure(video)
    fmt = PROFILES[profile]["format"]
    qc = {"measured": m, "problems": qc_problems(m, profile), "profile": profile, "passed": not qc_problems(m, profile),
          "duration": m.get("duration")}
    stamp = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    rid = f"{ch_name}-{topic_key}-{stamp}"
    work = renders_dir / rid
    (work / "source").mkdir(parents=True)
    film = work / "film.mp4"
    shutil.copy2(video, film)
    src_sha = {}
    for p in sorted([*source.glob("*.py"), *source.glob("film.json")]):  # a drawn film's source is its document
        shutil.copy2(p, work / "source" / p.name)
        src_sha[p.name] = media.sha256_file(p)
    doc = {"path": "classroom", "format": fmt, "channel": ch_name, "topic_key": topic_key, "title": title,
           "texts": texts, "subs": eng["subs"], "labels": eng["labels"], **claims_doc, "surfaces": surfaces}
    raw = json.dumps(doc, ensure_ascii=False, indent=1).encode("utf-8")
    (work / "script.json").write_bytes(raw)
    (work / "captions.srt").write_text(srt(eng["subs"]), encoding="utf-8")
    thumbnail(film, thumb_at, work / "thumbnail.jpg", thumb_text)
    receipt = {"path": "classroom", "format": fmt, "evidence": ev, "source_sha256": src_sha, "qc": qc,
               "texts_from": "engine" if engine else "timeline.py + film.py text() literals",
               "created_at": utc_now(), "thumbnail": {"at": thumb_at, "text": thumb_text, "size": list(thumb_size(film))}}
    (work / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
    (work / "checkpoint.json").write_text(json.dumps({"stages": {k: {"at": utc_now(), **({"video": "film.mp4"} if k == "mux_done" else {})}
                                                                 for k in ("voice_done", "footage_done", "mux_done", "qc_done")},
                                                      "last_stage": "qc_done"}), encoding="utf-8")
    status = "QC_PASSED" if qc["passed"] and ev["ok"] else "QC_FAILED"
    ledger.record_render({"render_id": rid, "channel": ch_name, "topic_key": topic_key,
                          "script_sha256": hashlib.sha256(raw).hexdigest(), "video_path": str(film),
                          "video_sha256": media.sha256_file(film), "receipt_json": receipt,
                          "qc_json": {**qc, "problems": qc["problems"] + ev["problems"]}, "status": status,
                          "created_at": utc_now()})
    return {"ok": status == "QC_PASSED", "render_id": rid, "status": status, "folder": str(work),
            "problems": qc["problems"] + ev["problems"], "claims": len(ev["claims"]), "facts": len(ev["facts"])}


# ---- upload ----------------------------------------------------------------------------------------------------------
def build_snippet(doc: dict, receipt: dict, ch) -> dict:
    """Title, description and tags of a long classroom film: the operator's text, then every fact's source, then the
    credits. No #shorts. Over the limits it raises ValueError instead of cutting."""
    from .values import guard

    s = doc["surfaces"]
    title = str(s["title"])
    if not 10 <= len(title) <= 100:
        raise ValueError(f"TITLE_LEN:{len(title)}")
    profile = (receipt.get("qc") or {}).get("profile") or "classroom_16x9"
    lines = ([str(s["ask"]).strip(), ""] if s.get("ask") else []) + [str(s["description"]).strip(), "", "Sources:"]
    urls = list(dict.fromkeys(f["url"] for f in (receipt.get("evidence") or {}).get("facts") or []))
    if PROFILES[profile]["format"] == "short":  # no links in a Short's description: the sources by name, URLs in the receipt
        from .sources import host_allowed
        names = [ch.source_domains.get(host_allowed(u, ch.source_domains) or "") for u in urls]
        lines[-1] = "Sources: " + ", ".join(dict.fromkeys(n for n in names if n))
    else:
        lines += urls
    lines += ["", PROFILES[profile]["credit"] + " Numbers are quoted from the sources above; not endorsed by NASA."]
    if PROFILES[profile]["format"] == "short" and ch.append_hashtags:
        from .publish import _targeted_hashtags  # the same #shorts line every studio Short carries
        lines += ["", " ".join(_targeted_hashtags(ch))]
    desc = "\n".join(lines)
    if len(desc.encode("utf-8")) > MAX_DESC_BYTES:
        raise ValueError(f"DESCRIPTION_TOO_LONG:{len(desc.encode('utf-8'))} bytes > {MAX_DESC_BYTES}")
    tags = list(dict.fromkeys([*(s.get("tags") or []), *ch.tags]))[:15]
    guard(title, desc, *tags)
    return {"title": title, "description": desc, "tags": tags, "categoryId": ch.category_id,
            "defaultLanguage": "en", "defaultAudioLanguage": "en"}
