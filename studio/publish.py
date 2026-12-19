"""bind (pin a channel), publish (private upload behind the guard), sweep (soak check -> public, or halt)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from . import classroom, media
from .config import Channel
from .ledger import Ledger, utc_now
from .script import MAX_DESC_BYTES
from .telemetry import redact_secrets
from .vault import SCOPES, Vault, project_number
from .youtube import ChannelAPI, WrongChannel

__all__ = ["MAX_DESC_BYTES"]


class Refused(RuntimeError):
    pass


# The lowest evidence-gate version whose proofs are trusted. Version 2 recognised numbers in free English and was
# shown to let wrong numbers through (second adversarial review, 44 confirmed findings, 2026-12-04): its proofs
# no longer count, so nothing it proved can be uploaded or swept public. Version 3 (numbers computed or quoted,
# never typed) is the first trusted version.
TRUSTED_EVIDENCE_VERSION = 3


def evidence_ok(receipt: dict[str, Any]) -> bool:
    """True only for renders whose every number was expanded and checked by a TRUSTED evidence gate, whose captions
    are the expanded script's own words, whose chart frames drew only proven strings, and whose expanded.json is
    pinned by its sha (publish reads the title and description from it)."""
    ev = receipt.get("evidence") or {}
    if ev.get("version") != TRUSTED_EVIDENCE_VERSION or ev.get("ok") is not True or not ev.get("expanded_sha256"):
        return False
    if receipt.get("caption_source") != "script_text_aligned_to_asr":
        return False
    if receipt.get("caption_mode") == "signaling":
        return False
    return (ev.get("drawn") or {}).get("ok") is True


def _other_pins(ledger: Ledger, name: str) -> list[sqlite3.Row]:
    return [p for p in ledger.all_pins() if p["channel"] != name]


def _check_against_others(ledger: Ledger, name: str, channel_id: str, project: str | None) -> None:
    for p in _other_pins(ledger, name):
        if p["channel_id"] == channel_id:
            raise Refused(f"channel {channel_id} is already pinned to {p['channel']!r}; pick the other channel")
        other_project = json.loads(p["evidence_json"]).get("project")
        if project and other_project and project == other_project:
            raise Refused(f"OAuth client project {project} is already used by {p['channel']!r}")


# ---- bind -----------------------------------------------------------------------------------------
def bind_from_legacy(name: str, ch: Channel, ledger: Ledger, legacy_db: Path) -> dict[str, Any]:
    """Pin a channel whose token already exists, anchored on uploads it is known to have made."""
    if ledger.get_pin(name):
        raise Refused(f"{name!r} is already pinned")
    con = sqlite3.connect(f"file:{legacy_db}?mode=ro", uri=True)
    ids = [r[0] for r in con.execute("SELECT remote_video_id FROM publications WHERE platform='youtube' "
                                     "AND remote_video_id IS NOT NULL")]
    con.close()
    if not ids:
        raise Refused("no legacy uploads to anchor the pin")
    api = ChannelAPI(name, ch, ledger)
    cid, title = api.whoami()
    items = api.videos_status(ids)
    owners = {it["snippet"]["channelId"] for it in items.values()}
    if not items or owners != {cid}:
        raise Refused(f"legacy uploads belong to {sorted(owners)}, token channel is {cid}")
    _check_against_others(ledger, name, cid, api.project)
    evidence = {"method": "legacy_uploads", "legacy_total": len(ids), "legacy_returned": len(items),
                "project": api.project}
    ledger.set_pin(name, cid, title, evidence)
    return {"channel_id": cid, "title": title, **evidence}


def _consent(client_cfg: dict[str, Any], *, timeout: int, open_browser: bool):
    """Interactive Google consent for one OAuth client. The sign-in link is written to stderr
    (SIGN_IN_URL ...), so it can be opened wherever the operator actually is; stdout stays the JSON result."""
    import contextlib
    import sys

    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_config(client_cfg, list(SCOPES))
    with contextlib.redirect_stdout(sys.stderr):  # the library print()s the prompt
        creds = flow.run_local_server(port=0, prompt="select_account consent", timeout_seconds=timeout,
                                      open_browser=open_browser,
                                      authorization_prompt_message="SIGN_IN_URL {url}",
                                      success_message="Done. You can close this tab.")
        sys.stderr.flush()
    if not creds.refresh_token:
        raise Refused("Google returned no refresh token")
    granted = set(creds.granted_scopes or [])
    if granted and SCOPES[0] not in granted:
        raise Refused("youtube.force-ssl scope was not granted")
    return creds


def bind_interactive(name: str, ch: Channel, ledger: Ledger, *, timeout: int = 900,
                     open_browser: bool = True) -> dict[str, Any]:
    """One-time Google sign-in in the browser. Nothing is stored unless every check passes."""
    if ledger.get_pin(name):
        raise Refused(f"{name!r} is already pinned")
    vault = Vault(ch.vault_path(), create=True)
    creds = _consent(vault.client_config(), timeout=timeout, open_browser=open_browser)
    api = ChannelAPI(name, ch, ledger, creds=creds)
    cid, title = api.whoami()
    project = project_number(creds.client_id)
    if project is None:
        raise Refused("could not read the Cloud project number from the client id")
    _check_against_others(ledger, name, cid, project)
    vault.backup("youtube_token", datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    vault.store_json("youtube_token", json.loads(creds.to_json()))
    evidence = {"method": "interactive_consent", "project": project}
    ledger.set_pin(name, cid, title, evidence)
    return {"channel_id": cid, "title": title, **evidence}


def rotate_client(name: str, ch: Channel, ledger: Ledger, staging_dir: Path, *, timeout: int = 900,
                  open_browser: bool = True, consent=None) -> dict[str, Any]:
    """Swap a pinned channel to a new OAuth client (e.g. a Personal-mode project) without unpinning it.
    The new client is read from a DPAPI staging vault. Nothing in the channel vault or the pin changes unless
    Google's consent for the NEW client returns the SAME pinned channel and the new project is not another
    channel's. The old client and token are kept as DPAPI backups."""
    pin = ledger.get_pin(name)
    if pin is None:
        raise Refused(f"{name!r} is not pinned; use `studio bind` first")
    staging = Vault(Path(staging_dir))
    new_cfg = staging.load_json("client_secrets")
    if not new_cfg:
        raise Refused(f"no staged client_secrets in {staging_dir}")
    new_project = project_number((new_cfg.get("installed") or {}).get("client_id"))
    if new_project is None:
        raise Refused("staged client is not an installed (Desktop) client with a numeric project id")
    old_evidence = json.loads(pin["evidence_json"])
    if new_project == old_evidence.get("project"):
        raise Refused(f"staged client is from the current project {new_project}; nothing to rotate")
    _check_against_others(ledger, name, pin["channel_id"], new_project)
    creds = (consent or _consent)(new_cfg, timeout=timeout, open_browser=open_browser)
    api = ChannelAPI(name, ch, ledger, creds=creds)
    cid, title = api.whoami()
    if cid != pin["channel_id"]:
        raise Refused(f"new client signed in to {cid}, but {name!r} is pinned to {pin['channel_id']}; nothing stored")
    if project_number(getattr(creds, "client_id", None)) != new_project:
        raise Refused("credentials do not belong to the staged client")
    vault = Vault(ch.vault_path())
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    vault.backup("client_secrets", stamp)
    vault.backup("youtube_token", stamp)
    vault.store_json("client_secrets", new_cfg)
    vault.store_json("youtube_token", json.loads(creds.to_json()))
    evidence = {**old_evidence, "method": "client_rotation", "project": new_project, "rotated_at": stamp,
                "previous_projects": [*old_evidence.get("previous_projects", []), old_evidence.get("project")]}
    ledger.update_pin_evidence(name, evidence)
    for leftover in ("client_secrets.dpapi", "client_id.txt"):
        (Path(staging_dir) / leftover).unlink(missing_ok=True)
    return {"channel_id": cid, "title": title, **evidence}


# ---- publish --------------------------------------------------------------------------------------
def _targeted_hashtags(ch: Channel) -> list[str]:
    """Build up to 3 targeted hashtags (#shorts + 2 niche tags) for Shorts discovery."""
    raw = list(ch.hashtags) if ch.hashtags else (["space", "nasa"] if ch.kind == "mode_b" else ["economics", "prices"])
    out = ["#shorts"]
    for t in raw:
        clean = re.sub(r"[^A-Za-z0-9]", "", t.lstrip("#")).lower()
        if clean:
            tag = f"#{clean}"
            if tag not in out:
                out.append(tag)
        if len(out) >= 3:
            break
    return out


def next_peak_publish_at(
    now: datetime,
    *,
    min_soak_hours: float = 24.0,
    target_hour_utc: int = 20,
    occupied_isos: Iterable[str] = (),
) -> str:
    """Return an ISO-8601 UTC timestamp (YYYY-MM-DDTHH:00:00Z) aligned to the next US peak slot
    (`target_hour_utc`, default 20:00 UTC / 15:00 EST) that is always >= now + min_soak_hours AND spaced
    past any already-scheduled PRIVATE_SOAKING slots (`occupied_isos`)."""
    base = now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)
    earliest = base + timedelta(hours=min_soak_hours)
    candidate = earliest.replace(hour=target_hour_utc, minute=0, second=0, microsecond=0)
    if candidate < earliest:
        candidate += timedelta(days=1)

    occ_dts: list[datetime] = []
    occ_strs: set[str] = set()
    for raw in occupied_isos or ():
        if not raw:
            continue
        s = str(raw).strip()
        occ_strs.add(s)
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            occ_dts.append(dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc))
        except ValueError:
            continue

    if occ_dts:
        latest_occ = max(occ_dts)
        while candidate <= latest_occ or candidate.strftime("%Y-%m-%dT%H:%M:%SZ") in occ_strs:
            candidate += timedelta(days=1)
    return candidate.strftime("%Y-%m-%dT%H:%M:%SZ")


_TITLE_STOPWORDS = frozenset({"the", "a", "an", "in", "of", "on", "to", "for", "and", "or", "is", "are", "this", "that", "how", "why", "what"})
# "insane" and "crazy" left this list on 2026-12-18: the operator wants a little slang in titles
_VAGUE_TITLE_WORDS = frozenset({"amazing", "incredible", "mindblowing", "mind-blowing", "unbelievable", "ultimate", "shocking"})
_TITLE_DASH_RE = re.compile(r"[–—]|\s-\s")
TITLE_LONG_WORD = 12        # letters; operator 2026-12-18: short, familiar words


def lint_title(title: str) -> dict[str, Any]:
    """Mobile-first packaging lint for YouTube titles (from youtube-agent-skill/title.py, MIT)."""
    clean = str(title or "").strip()
    mobile_preview = clean[:40]
    words = re.findall(r"[A-Za-z0-9'-]+", clean)
    first3 = [w.lower() for w in words[:3]]
    front_loaded = bool(first3) and not all(w in _TITLE_STOPWORDS for w in first3)
    shouting = [w for w in words if len(w) > 2 and w.isupper()]
    vague = [w.lower() for w in words if w.lower() in _VAGUE_TITLE_WORDS]
    from .evidence import is_emoji
    emojis = sum(1 for c in clean if is_emoji(c) and c not in "‍️" and not 0x1F3FB <= ord(c) <= 0x1F3FF)
    long_words = [w for w in words if len(w.strip("'-")) >= TITLE_LONG_WORD]
    warnings: list[str] = []
    # operator 2026-12-18 style: advice only, never a refusal (taste is judged by people, not rules)
    if _TITLE_DASH_RE.search(clean):
        warnings.append("dash: drop the dash; two short sentences or a comma read faster")
    if emojis == 0:
        warnings.append("no_emoji: end on 1-2 emojis that carry the mood")
    elif emojis > 2:
        warnings.append(f"too_many_emoji: {emojis} (keep 1-2)")
    if long_words:
        warnings.append(f"long_words: {long_words} (short, familiar words)")
    if not front_loaded:
        warnings.append("front_load: first 3 words are all stopwords")
    if len(shouting) > 2:
        warnings.append(f"shouting: {len(shouting)} ALL-CAPS words (>2)")
    if vague:
        warnings.append(f"vague_adjectives: {vague}")
    return {
        "ok": not warnings,
        "length": len(clean),
        "mobile_preview": mobile_preview,
        "front_loaded": front_loaded,
        "shouting_words": shouting,
        "vague_words": vague,
        "warnings": warnings,
    }


def has_generated(receipt: dict[str, Any]) -> bool:
    """True when a shot of the render is a generated picture (footage.generated_pick)."""
    return any(str(b.get("asset_key", "")).startswith("generated:") for b in receipt.get("beats") or [])


def _named(line: str, ch: Channel) -> str:
    """A Short's source line with its URL swapped for the source's name (no links in a Short's description; the URL
    stays in the receipt). An unknown host is dropped rather than printed as a domain."""
    from .sources import host_allowed
    m = re.search(r"\s*\(?(https?://[^\s()]+)\)?\s*$", line)
    if not m:
        return line
    name = ch.source_domains.get(host_allowed(m.group(1), ch.source_domains) or "")
    return line[:m.start()] + (f" ({name})" if name else "")


def build_snippet(expanded: dict[str, Any], receipt: dict[str, Any], ch: Channel) -> dict[str, Any]:
    """YouTube title/description/tags from the render's expanded.json (never from the raw script: a placeholder would
    be published as text). The description is the writer's expanded text, then the CLI's own lines: every verbatim
    quote with its source named (no URL: a Short's description has no links), every drawn BLS series with the drawn values, and credits naming only sources actually used.
    Over the limits it raises ValueError (publish releases the upload row) instead of cutting text."""
    from .values import guard

    g = expanded["surfaces"]
    cl = expanded.get("cli_lines") or {}
    title = g["title"]
    if not 10 <= len(title) <= 100:
        raise ValueError(f"TITLE_LEN:{len(title)}")
    lines = ([g["ask"].strip(), ""] if g.get("ask") else []) + [g["description"].strip()]
    src = [_named(x, ch) for x in list(cl.get("sources") or []) + list(cl.get("series") or [])]
    if src:
        lines += ["", "Sources:", *src]
    footage, generated = [], []
    if ch.kind == "mode_b":
        seen = set()
        for b in receipt.get("beats", []):
            if b["asset_key"] in seen:
                continue
            seen.add(b["asset_key"])
            if b["asset_key"].startswith("generated:"):
                generated.append(b["title"].split(":", 1)[-1].strip())
            else:
                footage.append(f"{b['title']} ({b['asset_key'].split(':', 1)[1]})")
    accessed = (receipt.get("created_at") or "")[:10]
    ai = receipt.get("audio_inputs") or []
    voice_in = next((x for x in ai if isinstance(x, dict) and x.get("role") == "voice"), {})
    raw_eng = str(voice_in.get("engine") or "kokoro").lower()
    voice_label = "ElevenLabs" if raw_eng.startswith("elevenlabs") else ("Qwen3-TTS" if "qwen" in raw_eng else "Kokoro")
    if ch.kind == "original":
        names = (["U.S. Bureau of Labor Statistics"] if cl.get("series") else []) + [
            a for a in (cl.get("agencies") or []) if a != "U.S. Bureau of Labor Statistics"]
        if names:
            lines += ["", f"Data: {'; '.join(names)}, accessed {accessed}."]
        if cl.get("series"):
            lines.append("BLS.gov cannot vouch for the data or analyses derived from these data after the data have "
                         "been retrieved from BLS.gov.")
        lines.append(f"Narration: synthetic voice ({voice_label}). Charts drawn by this channel. Not financial advice.")
        footage = []
    else:
        if footage:
            lines += ["", "Footage: NASA Image and Video Library (U.S. government work, public domain): "
                      + "; ".join(footage) + "."]
        made = [str(x) for part in ("ladder", "flight") for x in ((receipt.get(part) or {}).get("drawn") or [])]
        sil = [str(x) for x in ((receipt.get("ladder") or {}).get("silhouettes") or [])]
        if generated:
            lines += ["", "Artist's impressions generated with AI (no photograph exists): "
                      + "; ".join(dict.fromkeys(generated)) + "."]
        lines += [f"{x}." for x in ((receipt.get("ladder") or {}).get("maps") or [])]
        lines += [f"Narration: synthetic voice ({voice_label}). "
                  + (f"Illustrations drawn by this channel: {', '.join(made)}. " if made else "")
                  + (f"Silhouettes (public domain, CC0): {', '.join(sil)}. " if sil else "")
                  + "Written and edited by this channel; not endorsed by NASA."]
    desc = "\n".join(lines)
    while len(desc.encode("utf-8")) > MAX_DESC_BYTES and footage:
        footage.pop()
        desc = "\n".join(lines[:-2] + ["", "Footage: NASA Image and Video Library (U.S. government work, public "
                                       "domain): " + "; ".join(footage) + " and others.", lines[-1]])
    if len(desc.encode("utf-8")) > MAX_DESC_BYTES:
        raise ValueError(f"DESCRIPTION_TOO_LONG:{len(desc.encode('utf-8'))} bytes > {MAX_DESC_BYTES}")
    if ch.append_hashtags:
        ht = _targeted_hashtags(ch)
        while ht:
            candidate = desc + "\n\n" + " ".join(ht)
            if len(candidate.encode("utf-8")) <= MAX_DESC_BYTES:
                desc = candidate
                break
            ht.pop()
    tags = [g[k] for k in sorted((k for k in g if k.startswith("tag[")), key=lambda k: int(k[4:-1]))]
    have = {x.lower() for x in tags}
    extra = [x for x in ch.tags if x.lower() not in have]          # the channel's own tags always make the cut
    tags = tags[:15 - len(extra)] + extra
    guard(title, desc, *tags)
    return {"title": title, "description": desc, "tags": tags, "categoryId": ch.category_id,
            "defaultLanguage": "en", "defaultAudioLanguage": "en"}


def _slot(con: sqlite3.Connection, name: str, ch: Channel, now: datetime | None = None) -> dict[str, Any]:
    """Is a new upload of `name` allowed now? Counts hours from the channel's last upload claim (a claim released
    before any upload does not count). One rule for `studio due` and for the upload claim itself."""
    last = con.execute("SELECT MAX(claimed_at) FROM uploads WHERE channel=? AND status<>'RELEASED_BEFORE_UPLOAD'",
                       (name,)).fetchone()[0]
    if last is None or ch.min_gap_hours <= 0:
        return {"due": True, "last_claimed_at": last, "next_due_at": None, "min_gap_hours": ch.min_gap_hours}
    nxt = datetime.fromisoformat(last) + timedelta(hours=ch.min_gap_hours)
    return {"due": (now or datetime.now(timezone.utc)) >= nxt, "last_claimed_at": last,
            "next_due_at": nxt.isoformat(), "min_gap_hours": ch.min_gap_hours}


def next_slot(ledger: Ledger, name: str, ch: Channel, *, now: datetime | None = None) -> dict[str, Any]:
    with ledger.connect() as con:
        return _slot(con, name, ch, now)


OPERATOR_KEYS = ("title", "description", "ask")
# what one board upload spends: channels.list (verify) + videos.insert + captions.insert + thumbnails.set + comment
UPLOAD_UNITS = 1 + 1600 + 400 + 50 + 50


def _strings(x: Any) -> Iterable[str]:
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def operator_surfaces(expanded: dict[str, Any], surfaces: dict[str, Any] | None) -> tuple[dict[str, Any], str | None]:
    """The operator's own title, description and question (the board's upload form) in place of the writer's. A number
    that the proven texts never said is refused: numbers are quoted or computed, never typed (evidence gate v3).
    Returns the texts to publish and the sha256 of the operator's fields (None when there are none)."""
    if not surfaces:
        return expanded, None
    extra = sorted(set(surfaces) - set(OPERATOR_KEYS))
    if extra:
        raise Refused(f"OPERATOR_FIELDS:{extra}: only {list(OPERATOR_KEYS)} can be edited")
    clean = {k: str(v).strip() for k, v in surfaces.items() if v is not None}

    def key(s: str) -> str:
        return re.sub(r"\s+", " ", s.strip().lower())

    proven = {key(n["says"]) for s in _strings(expanded) for n in classroom.numbers_in(s)}
    typed = [n["says"] for v in clean.values() for n in classroom.numbers_in(v) if key(n["says"]) not in proven]
    if typed:
        raise Refused(f"OPERATOR_NUMBER_UNPROVEN:{typed}: a number in the title, description or question must be one "
                      "the checked script already says")
    out = json.loads(json.dumps(expanded))
    out.setdefault("surfaces", {}).update(clean)
    return out, hashlib.sha256(json.dumps(clean, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _load(name: str, ch: Channel, ledger: Ledger, render_id: str, surfaces: dict[str, Any] | None = None):
    """Everything an upload reads from the render, after its proofs are checked; raises Refused otherwise."""
    if ledger.get_halt(name):
        raise Refused(f"{name!r} is halted: {dict(ledger.get_halt(name))}")
    r = ledger.get_render(render_id)
    if r is None or r["channel"] != name or r["status"] != "QC_PASSED":
        raise Refused(f"render {render_id} is not a QC_PASSED render of {name!r}")
    path = Path(r["video_path"])
    if media.sha256_file(path) != r["video_sha256"]:
        raise Refused("video bytes changed since QC")
    work = path.parent
    receipt = json.loads(r["receipt_json"])
    long_form = receipt.get("path") == "classroom"
    if not long_form and not evidence_ok(receipt):  # before parsing anything of the render
        raise Refused("render has no passing v3 evidence receipt; render the topic again with the current gate")
    raw_script = (work / "script.json").read_bytes()
    if hashlib.sha256(raw_script).hexdigest() != r["script_sha256"]:
        raise Refused("script.json changed since the render; its title/description/facts were never checked")
    if long_form:  # the classroom path proves its own texts (studio/classroom.py) and has no expanded.json
        expanded = json.loads(raw_script)
        if not classroom.evidence_ok(receipt, expanded):
            raise Refused("classroom render: a number on screen is not proven by its quoted source")
    else:
        exp_path = work / "expanded.json"
        exp_bytes = exp_path.read_bytes() if exp_path.exists() else b""
        if hashlib.sha256(exp_bytes).hexdigest() != receipt["evidence"]["expanded_sha256"]:
            raise Refused("EXPANDED_SHA_MISMATCH: expanded.json is not the one the render was proven with")
        expanded = json.loads(exp_bytes)
    expanded, op_sha = operator_surfaces(expanded, surfaces)
    return r, path, work, receipt, long_form, expanded, op_sha


def _snippet(expanded: dict[str, Any], receipt: dict[str, Any], ch: Channel, long_form: bool) -> dict[str, Any]:
    sn = classroom.build_snippet(expanded, receipt, ch) if long_form else build_snippet(expanded, receipt, ch)
    if long_form and receipt.get("format") != "short":  # a drawn Short comes through the classroom route too
        return sn
    from .values import has_link
    if link := has_link(sn["description"]):
        raise ValueError(f"SHORT_DESC_LINK: a Short's description has no links; found {link!r}")
    return sn


DELETED = "DELETED_BY_OPERATOR"


def delete_upload(name: str, ch: Channel, ledger: Ledger, video_id: str, *, log=print) -> dict[str, Any]:
    """The operator deletes one of the channel's videos: off YouTube, and its upload row becomes
    DELETED_BY_OPERATOR, so the sync does not take the missing video for a hazard (and halt the channel) and its
    topic is free again."""
    with ledger.connect() as con:
        row = con.execute("SELECT upload_id, status FROM uploads WHERE channel=? AND video_id=?",
                          (name, video_id)).fetchone()
    if row is None:
        raise ValueError(f"{video_id} is not an upload of {name!r} in this ledger")
    api = ChannelAPI(name, ch, ledger)
    api.verify()
    try:
        api.delete_video(video_id)
        gone_before = False
    except Exception as e:  # already deleted in YouTube Studio: YouTube answers 404 videoNotFound
        if getattr(getattr(e, "resp", None), "status", None) != 404:
            raise
        gone_before = True
    check = {"deleted_at": utc_now(), "from_status": row["status"], "already_gone": gone_before}
    with ledger.connect(immediate=True) as con:
        con.execute("UPDATE uploads SET status=?, last_check_json=? WHERE upload_id=?",
                    (DELETED, json.dumps(check), row["upload_id"]))
    log(f"  deleted {video_id} ({row['status']} -> {DELETED})")
    return {"upload_id": row["upload_id"], "video_id": video_id, **check}


def _claim_problems(con: sqlite3.Connection, name: str, ch: Channel, r: sqlite3.Row, *, force: bool,
                    hold: bool) -> list[str]:
    """Why this render may not take an upload row now (empty: it may). One list for the upload and its preview."""
    out = []
    if con.execute("SELECT 1 FROM halts WHERE channel=?", (name,)).fetchone():
        out.append(f"{name!r} is halted")
    if con.execute("SELECT 1 FROM uploads WHERE render_id=?", (r["render_id"],)).fetchone():
        out.append("this render already has an upload row")
    # operator 2026-12-18: --hold --force may upload a new version of a topic whose earlier uploads are all still
    # private (PRIVATE_HOLD); a topic seen in public, or any other publish, stays refused
    allowed = ("RELEASED_BEFORE_UPLOAD", "PRIVATE_HOLD") if (force and hold) else ("RELEASED_BEFORE_UPLOAD",)
    allowed += (DELETED,)  # a video the operator deleted is no longer on the channel
    if con.execute(
        "SELECT 1 FROM uploads u JOIN renders r2 ON r2.render_id=u.render_id "
        f"WHERE u.channel=? AND r2.topic_key=? AND u.status NOT IN ({','.join('?' * len(allowed))})",
        (name, r["topic_key"], *allowed),
    ).fetchone():
        out.append(f"TOPIC_ALREADY_UPLOADED:{r['topic_key']} already published or pending on {name!r}")
    if not force:
        since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        n = con.execute("SELECT COUNT(*) FROM uploads WHERE channel=? AND claimed_at>=? "
                        "AND status<>'RELEASED_BEFORE_UPLOAD'", (name, since)).fetchone()[0]
        if ch.daily_cap and n >= ch.daily_cap:  # 0 = no cap (recipe, 2026-12-19)
            out.append(f"daily cap reached ({n}/{ch.daily_cap})")
        slot = _slot(con, name, ch)
        if not slot["due"]:
            out.append(f"MIN_GAP: last upload claimed {slot['last_claimed_at']}; next allowed at "
                       f"{slot['next_due_at']} (min_gap_hours={ch.min_gap_hours:g})")
    return out


def _publish_at(ledger: Ledger, name: str, ch: Channel, hold: bool) -> str | None:
    if ch.soak_mode != "scheduled_publish_at" or hold:
        return None
    target_hour = 20 if ch.schedule_peak_hour_utc is None else ch.schedule_peak_hour_utc
    with ledger.connect() as con:
        occupied = [row[0] for row in con.execute(
            "SELECT published_at FROM uploads WHERE channel=? AND status='PRIVATE_SOAKING' AND published_at IS NOT NULL",
            (name,)).fetchall() if row[0]]
    return next_peak_publish_at(datetime.now(timezone.utc), min_soak_hours=ch.soak_hours, target_hour_utc=target_hour,
                                occupied_isos=occupied)


def preview(name: str, ch: Channel, ledger: Ledger, render_id: str, *, surfaces: dict[str, Any] | None = None,
            hold: bool = False, force: bool = False) -> dict[str, Any]:
    """What an upload of this render would send, and every gate it would meet: no API call, nothing written. The
    channel link itself (verify()) is checked only by the upload, or by the board's own check button."""
    try:
        r, _path, work, receipt, long_form, expanded, op_sha = _load(name, ch, ledger, render_id, surfaces)
    except Refused as exc:  # nothing else about the upload is known yet: the page shows this reason alone
        return {"ok": False, "refused": True, "problems": [str(exc)]}
    problems: list[str] = []
    snippet = None
    try:
        snippet = _snippet(expanded, receipt, ch, long_form)
    except Exception as exc:  # a too-long description, an unexpanded placeholder: shown, not raised
        problems.append(f"{type(exc).__name__}: {exc}")
    with ledger.connect() as con:
        problems += _claim_problems(con, name, ch, r, force=force, hold=hold)
    pin = ledger.get_pin(name)
    if pin is None:
        problems.append(f"NO_PIN: {name!r} is not bound to a YouTube channel (studio bind)")
    title = (snippet or {}).get("title") or (expanded.get("surfaces") or {}).get("title") or ""
    return {"ok": not problems, "problems": problems, "snippet": snippet, "lint": lint_title(title),
            "long_form": long_form, "hold": hold, "publish_at": _publish_at(ledger, name, ch, hold),
            "units": UPLOAD_UNITS, "operator_surfaces_sha256": op_sha,
            "surfaces": {k: (expanded.get("surfaces") or {}).get(k) or "" for k in OPERATOR_KEYS},
            "has": {"thumbnail": (work / "thumbnail.jpg").is_file(), "captions": (work / "captions.srt").is_file()},
            "channel": {"id": pin["channel_id"], "title": pin["channel_title"]} if pin is not None else None}


def publish_render(name: str, ch: Channel, ledger: Ledger, render_id: str, *, log=print, force: bool = False,
                   hold: bool = False, surfaces: dict[str, Any] | None = None) -> dict[str, Any]:
    """hold=True: the operator keeps it private. No scheduled publish time, and status PRIVATE_HOLD, which the
    sweep never publishes; only the operator makes it public (sync then reconciles it to PUBLIC_MANUAL).
    surfaces: the operator's own title/description/question (operator_surfaces); kept in surfaces_operator.json."""
    r, path, work, receipt, long_form, expanded, op_sha = _load(name, ch, ledger, render_id, surfaces)

    upload_id = f"up-{uuid.uuid4().hex[:12]}"
    owner = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
    with ledger.connect(immediate=True) as con:
        problems = _claim_problems(con, name, ch, r, force=force, hold=hold)
        if problems:
            raise Refused(problems[0])
        if force:
            log(f"  force override: bypassing cadence checks (daily_cap={ch.daily_cap}, min_gap_hours={ch.min_gap_hours:g})")
        con.execute("INSERT INTO uploads(upload_id, render_id, channel, status, claim_owner, claimed_at) "
                    "VALUES(?,?,?,?,?,?)", (upload_id, render_id, name, "UPLOADING", owner, utc_now()))

    def _set(status: str, **cols) -> None:
        sets = ", ".join([f"{k}=?" for k in cols] + ["status=?"])
        with ledger.connect(immediate=True) as con:
            rc = con.execute(f"UPDATE uploads SET {sets} WHERE upload_id=? AND claim_owner=? AND status='UPLOADING'",
                             [*cols.values(), status, upload_id, owner]).rowcount
            if rc != 1:
                raise RuntimeError(f"upload row {upload_id} was not in UPLOADING")

    try:
        api = ChannelAPI(name, ch, ledger)
        pinned = api.verify()
        snippet = _snippet(expanded, receipt, ch, long_form)
        if op_sha:
            (work / "surfaces_operator.json").write_text(json.dumps(
                {"upload_id": upload_id, "sha256": op_sha, "at": utc_now(),
                 "surfaces": {k: (expanded.get("surfaces") or {}).get(k) for k in OPERATOR_KEYS if k in (surfaces or {})}},
                ensure_ascii=False, indent=1), encoding="utf-8")
    except BaseException:
        _set("RELEASED_BEFORE_UPLOAD")
        raise
    publish_at = _publish_at(ledger, name, ch, hold)
    insert_kw: dict[str, Any] = {
        "synthetic": has_generated(receipt),   # YouTube's altered-or-synthetic disclosure (2026-12-18)
        "on_progress": lambda p: log(f"  upload {p:.0%}"),
        "publish_at": publish_at,
        "notify_subscribers": bool(ch.notify_subscribers),
    }
    try:
        res = api.insert_private(str(path), snippet, **insert_kw)
    except BaseException as exc:
        _set("UPLOAD_UNKNOWN")
        ledger.halt(name, "UPLOAD_UNKNOWN", {"upload_id": upload_id, "error": redact_secrets(str(exc))[:300]})
        raise
    resp = res["response"]
    vid, seen = resp.get("id"), (resp.get("snippet") or {}).get("channelId")
    if seen != pinned:
        _set("WRONG_CHANNEL", video_id=vid, remote_channel_id=seen, uploaded_at=utc_now())
        ledger.halt(name, "WRONG_CHANNEL_UPLOADED", {"video_id": vid, "seen": seen, "expected": pinned})
        raise WrongChannel(f"uploaded to {seen}, expected {pinned}; video left private, channel halted")
    _set("PRIVATE_HOLD" if hold else "PRIVATE_SOAKING", video_id=vid, remote_channel_id=seen, uploaded_at=utc_now(),
         **({"published_at": publish_at} if publish_at else {}))
    srt_path = work / "captions.srt"
    caption_id = None
    caption_error = None
    if srt_path.is_file():
        try:
            cap_res = api.insert_caption(vid, srt_path)
            caption_id = cap_res.get("id")
        except Exception as exc:
            caption_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            log(f"  caption upload failed: {caption_error}")
    # operator 2026-12-18: every upload carries its own thumbnail; a refusal (Shorts, an unverified channel, any HTTP
    # error) is reported and the upload stands
    thumb_path, thumb_state, thumb_error = work / "thumbnail.jpg", None, None
    if thumb_path.is_file():
        try:
            api.set_thumbnail(vid, thumb_path)
            thumb_state = "set"
        except Exception as exc:
            thumb_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            log(f"  thumbnail refused: {thumb_error}")
    # operator 2026-12-18: the Short's question is also the channel's first comment; pinning it stays by hand
    ask_text = (expanded.get("surfaces") or {}).get("ask")
    ask_state, ask_error = None, None
    if ask_text:
        try:
            api.insert_comment(vid, ask_text)
            ask_state = "posted"
        except Exception as exc:
            ask_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            log(f"  ask comment refused: {ask_error}")
    try:
        qc_doc = json.loads(r["qc_json"] or "{}")
        dur_v = float(qc_doc.get("duration") or receipt.get("audio_len") or 0.0)
        raw_sdoc: dict[str, Any] = {}
        if (work / "script.json").is_file():
            try:
                raw_sdoc = json.loads((work / "script.json").read_text(encoding="utf-8"))
            except Exception:
                raw_sdoc = {}
        idea_doc = raw_sdoc.get("idea") or {}
        dur_mode = raw_sdoc.get("duration_mode") or "standard"
        bp_id = raw_sdoc.get("blueprint_id")
        pic_fmt = "flight" if receipt.get("flight") else "ladder" if receipt.get("ladder") else "compare" if raw_sdoc.get("compare") else "footage"
        drawn_short = long_form and receipt.get("format") == "short"  # a code-drawn Short on the classroom path
        if drawn_short:
            pic_fmt = "drawn"
        if long_form and not drawn_short:
            pic_fmt, len_arm = "classroom", "LONG"
        elif dur_mode == "deep_70s" or dur_v >= 58.0:
            len_arm = "DEEP_70S"
        elif dur_v and dur_v <= 36.0:
            len_arm = "SHORT"
        else:
            len_arm = "STANDARD"
        voice_in = next((x for x in (receipt.get("audio_inputs") or []) if isinstance(x, dict) and x.get("role") == "voice"), {})
        va = receipt.get("voice_audit") or {}
        ledger.record_experiment({
            "channel": name,
            "video_id": vid,
            "render_id": render_id,
            "length_arm": len_arm,
            "hook_archetype": bp_id or pic_fmt,
            "publish_hour_utc": datetime.now(timezone.utc).hour,
            "meta_json": {
                "voice": voice_in.get("voice"),
                "engine": voice_in.get("engine"),
                "wpm": va.get("wpm"),
                "silence_pct": va.get("silence_pct"),
                "ladder_renderer": (receipt.get("ladder") or {}).get("renderer"),
                "blueprint_id": bp_id,
                "duration_mode": dur_mode,
                "lens": idea_doc.get("lens"),
                "levers": idea_doc.get("levers"),
                "picture_format": pic_fmt,
                "ending_arm": raw_sdoc.get("ending_arm"),
            },
        })
    except Exception as exc:
        log(f"  experiment record warning: {type(exc).__name__}")
    out = {"upload_id": upload_id, "video_id": vid, "privacy": resp.get("status", {}).get("privacyStatus"),
           "channel_id": seen}
    if caption_id is not None:
        out["caption_id"] = caption_id
    if caption_error is not None:
        out["caption_error"] = caption_error
    if thumb_state is not None:
        out["thumbnail"] = thumb_state
    if ask_state is not None:
        out["ask_comment"] = ask_state
    if ask_error is not None:
        out["ask_comment_error"] = ask_error
    if thumb_error is not None:
        out["thumbnail_error"] = thumb_error
    if ch.related_video_id:
        out["related_video_id"] = ch.related_video_id
    if publish_at is not None:
        out["publish_at"] = publish_at
    if op_sha:
        out["operator_surfaces_sha256"] = op_sha
    return out


# ---- sweep ----------------------------------------------------------------------------------------
PROCESSING_GRACE_H = 48


def hazards(item: dict[str, Any] | None, pinned: str, *, allow_manual_public: bool = False) -> list[str]:
    if item is None:
        return ["VIDEO_MISSING"]
    st, sn, cd = item.get("status", {}), item.get("snippet", {}), item.get("contentDetails", {})
    out = []
    if sn.get("channelId") != pinned:
        out.append(f"CHANNEL:{sn.get('channelId')}")
    if st.get("rejectionReason"):
        out.append(f"REJECTED:{st['rejectionReason']}")
    if st.get("failureReason"):
        out.append(f"FAILED:{st['failureReason']}")
    if st.get("uploadStatus") in ("rejected", "failed", "deleted"):
        out.append(f"UPLOAD_STATUS:{st['uploadStatus']}")
    rr = cd.get("regionRestriction") or {}
    if rr.get("blocked") or rr.get("allowed") is not None:
        out.append("REGION_RESTRICTED")
    priv = st.get("privacyStatus")
    if priv != "private":
        if not (allow_manual_public and priv == "public"):
            out.append(f"PRIVACY_CHANGED:{priv}")
    return out


def set_render_thumbnail(name: str, ch: Channel, ledger: Ledger, render_id: str) -> dict[str, Any]:
    """Send a render's thumbnail.jpg to the video it was uploaded as (a new title, a hand-picked frame): no re-upload."""
    with ledger.connect() as con:
        row = con.execute("SELECT video_id FROM uploads WHERE channel=? AND render_id=? AND video_id IS NOT NULL",
                          (name, render_id)).fetchone()
    if row is None:
        raise Refused(f"render {render_id} has no uploaded video on {name}")
    r = ledger.get_render(render_id)
    path = Path(r["video_path"]).parent / "thumbnail.jpg"
    if not path.is_file():
        raise Refused(f"no thumbnail.jpg in the render folder: make one with `studio thumbnail --render {render_id}`")
    api = ChannelAPI(name, ch, ledger)
    api.verify()
    api.set_thumbnail(row[0], path)
    return {"video_id": row[0], "thumbnail": str(path)}


def reconcile_uploads(name: str, ch: Channel, ledger: Ledger, *, apply: bool = False) -> dict[str, Any]:
    """Compare local ledger uploads against live YouTube state for a pinned channel.

    Read-only by default (apply=False). When apply=True:
    - PRIVATE_SOAKING uploads flipped to public on YouTube (with zero real hazards) transition to PUBLIC_MANUAL
      when ch.allow_manual_public is True, without halting the channel.
    - Real hazards (or PRIVACY_CHANGED when allow_manual_public is False) mark HAZARD and latch halts.
    - External/manual YouTube videos not tracked in ledger are reported in external_uploads without touching uploads.
    """
    api = ChannelAPI(name, ch, ledger)
    pinned = api.verify()

    with ledger.connect() as con:
        rows = list(con.execute(
            "SELECT * FROM uploads WHERE channel=? AND video_id IS NOT NULL AND status<>? ORDER BY claimed_at DESC",
            (name, DELETED),
        ))

    remote_list = api.list_uploads() if hasattr(api, "list_uploads") else []
    remote_by_id: dict[str, dict[str, Any]] = {it["id"]: it for it in remote_list if it.get("id")}
    missing_ids = [r["video_id"] for r in rows if r["video_id"] not in remote_by_id]
    if missing_ids:
        remote_by_id.update(api.videos_status(missing_ids))

    reconciled: list[dict[str, Any]] = []
    hazards_found: list[dict[str, Any]] = []
    unchanged: list[dict[str, Any]] = []
    tracked_ids: set[str] = set()

    for r in rows:
        vid = r["video_id"]
        tracked_ids.add(vid)
        it = remote_by_id.get(vid)
        st = (it or {}).get("status") or {}
        sn = (it or {}).get("snippet") or {}
        priv = st.get("privacyStatus")
        allow_pub = ch.allow_manual_public or r["status"] in ("PUBLIC", "PUBLIC_MANUAL")
        probs = hazards(it, pinned, allow_manual_public=allow_pub)
        check = {
            "checked_at": utc_now(),
            "problems": probs,
            "status": st,
            "regionRestriction": (it or {}).get("contentDetails", {}).get("regionRestriction"),
        }
        if probs:
            hazards_found.append({
                "upload_id": r["upload_id"],
                "video_id": vid,
                "problems": probs,
                "action": "halt" if apply else "would_halt",
            })
            if apply:
                with ledger.connect(immediate=True) as con:
                    con.execute(
                        "UPDATE uploads SET status='HAZARD', last_check_json=? WHERE upload_id=?",
                        (json.dumps(check), r["upload_id"]),
                    )
                ledger.halt(name, "SYNC_HAZARD", {"video_id": vid, "problems": probs})
        elif r["status"] in ("PRIVATE_SOAKING", "PRIVATE_HOLD") and priv == "public" and ch.allow_manual_public:
            reconciled.append({
                "upload_id": r["upload_id"],
                "video_id": vid,
                "from_status": r["status"],
                "to_status": "PUBLIC_MANUAL",
                "action": "reconciled" if apply else "would_reconcile",
            })
            if apply:
                pub_at = sn.get("publishedAt") or utc_now()
                with ledger.connect(immediate=True) as con:
                    con.execute(
                        "UPDATE uploads SET status='PUBLIC_MANUAL', published_at=COALESCE(published_at, ?), "
                        "last_check_json=? WHERE upload_id=?",
                        (pub_at, json.dumps(check), r["upload_id"]),
                    )
        else:
            unchanged.append({
                "upload_id": r["upload_id"],
                "video_id": vid,
                "status": r["status"],
                "privacy_status": priv,
            })

    external_uploads: list[dict[str, Any]] = []
    for it in remote_list:
        vid = it.get("id")
        if not vid or vid in tracked_ids:
            continue
        sn = it.get("snippet") or {}
        st = it.get("status") or {}
        external_uploads.append({
            "video_id": vid,
            "title": sn.get("title"),
            "privacy_status": st.get("privacyStatus"),
            "upload_status": st.get("uploadStatus"),
            "published_at": sn.get("publishedAt"),
        })

    return {
        "channel": name,
        "pinned_channel_id": pinned,
        "apply": apply,
        "allow_manual_public": ch.allow_manual_public,
        "reconciled": reconciled,
        "hazards": hazards_found,
        "unchanged": unchanged,
        "external_uploads": external_uploads,
    }


def sweep_channel(name: str, ch: Channel, ledger: Ledger, *, dry_run: bool, log=print) -> dict[str, Any]:
    if ledger.get_halt(name):
        return {"skipped": "halted"}
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=ch.soak_hours)).isoformat()
    with ledger.connect() as con:
        rows = list(con.execute("SELECT * FROM uploads WHERE channel=? AND status='PRIVATE_SOAKING' AND uploaded_at<=?",
                                (name, cutoff)))
    if not rows:
        return {"due": 0}
    api = ChannelAPI(name, ch, ledger)
    pinned = api.verify()
    items = api.videos_status([r["video_id"] for r in rows])
    report = []
    for r in rows:
        rr = ledger.get_render(r["render_id"])
        rec = json.loads(rr["receipt_json"]) if rr is not None else {}
        if rr is None or not (classroom.evidence_ok(rec) if rec.get("path") == "classroom" else evidence_ok(rec)):
            # made before the evidence gate (or it failed): never public until `studio recheck` proves it
            report.append({"video_id": r["video_id"], "action": "hold_no_evidence", "render_id": r["render_id"]})
            continue
        it = items.get(r["video_id"])
        st = (it or {}).get("status", {})
        sn = (it or {}).get("snippet", {})
        age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(r["uploaded_at"])).total_seconds() / 3600
        probs = hazards(it, pinned, allow_manual_public=ch.allow_manual_public)
        if not probs and st.get("uploadStatus") != "processed":
            if age_h < PROCESSING_GRACE_H:
                report.append({"video_id": r["video_id"], "action": "wait", "uploadStatus": st.get("uploadStatus")})
                continue
            probs = [f"NOT_PROCESSED_AFTER_{PROCESSING_GRACE_H}H:{st.get('uploadStatus')}"]
        check = {"checked_at": utc_now(), "problems": probs, "status": st,
                 "regionRestriction": (it or {}).get("contentDetails", {}).get("regionRestriction")}
        if probs:
            if dry_run:
                report.append({"video_id": r["video_id"], "action": "would_halt", "problems": probs})
                break
            with ledger.connect(immediate=True) as con:
                con.execute("UPDATE uploads SET status='HAZARD', last_check_json=? WHERE upload_id=?",
                            (json.dumps(check), r["upload_id"]))
            ledger.halt(name, "SOAK_HAZARD", {"video_id": r["video_id"], "problems": probs})
            report.append({"video_id": r["video_id"], "action": "halt", "problems": probs})
            break
        if ch.allow_manual_public and st.get("privacyStatus") == "public":
            if dry_run:
                report.append({"video_id": r["video_id"], "action": "would_reconcile_manual_public"})
                continue
            pub_at = sn.get("publishedAt") or utc_now()
            with ledger.connect(immediate=True) as con:
                con.execute(
                    "UPDATE uploads SET status='PUBLIC_MANUAL', published_at=COALESCE(published_at, ?), "
                    "last_check_json=? WHERE upload_id=?",
                    (pub_at, json.dumps(check), r["upload_id"]),
                )
            report.append({"video_id": r["video_id"], "action": "reconciled_manual_public"})
            continue
        if ch.soak_mode == "scheduled_publish_at":
            sched_raw = st.get("publishAt") or r["published_at"]
            if sched_raw:
                try:
                    sched_dt = datetime.fromisoformat(str(sched_raw).replace("Z", "+00:00"))
                    if sched_dt.tzinfo is None:
                        sched_dt = sched_dt.replace(tzinfo=timezone.utc)
                    if sched_dt > datetime.now(timezone.utc):
                        report.append({"video_id": r["video_id"], "action": "scheduled_wait", "publish_at": sched_raw})
                        continue
                except ValueError:
                    report.append({"video_id": r["video_id"], "action": "hold_bad_publish_at", "publish_at": sched_raw})
                    continue
        if dry_run:
            report.append({"video_id": r["video_id"], "action": "would_publish"})
            continue
        api.set_privacy(r["video_id"], st, "public")
        after = api.videos_status([r["video_id"]]).get(r["video_id"], {}).get("status", {})
        ok = after.get("privacyStatus") == "public"
        with ledger.connect(immediate=True) as con:
            con.execute("UPDATE uploads SET status=?, published_at=?, last_check_json=? WHERE upload_id=?",
                        ("PUBLIC" if ok else "PUBLISH_UNCONFIRMED", utc_now() if ok else None, json.dumps(check),
                         r["upload_id"]))
        report.append({"video_id": r["video_id"], "action": "published" if ok else "publish_unconfirmed"})
    return {"due": len(rows), "report": report}
