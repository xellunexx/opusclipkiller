"""Strict SHA-256 allowlisted music & SFX provenance gate (Slice 2, D4=A).

Only YT_AUDIO_LIBRARY and CC0 tracks explicitly listed with a matching SHA-256 in
studio/music_library.yaml may be mixed into a render. Any unlisted file, missing file,
disallowed license, or 1-byte hash mismatch fails closed with RightsError("AUDIO_NOT_ALLOWLISTED").
"""

from __future__ import annotations

import re
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from . import config, media

MUSIC_FILE = Path(__file__).with_name("music_library.yaml")
ALLOWED_LICENSES = frozenset({"YT_AUDIO_LIBRARY", "CC0"})
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class RightsError(RuntimeError):
    """Raised when an audio file fails allowlist, license, or SHA-256 verification."""


@dataclass(frozen=True)
class AudioTrack:
    id: str
    mood: str
    path: Path
    sha256: str
    license: str
    license_url: str = ""
    title: str = ""
    artist: str = ""
    kind: str = "music"   # "music" (a bed a channel's music_mood may pick) or "sfx" (placed by studio.mixer cues)


def _resolve_track_path(raw_path: str | Path, policy_path: Path) -> Path:
    p = Path(raw_path)
    if p.is_absolute():
        return p
    cand_data = config.DATA / "audio" / p
    if cand_data.exists():
        return cand_data
    return policy_path.parent / p


def load_library(policy_path: Path = MUSIC_FILE) -> dict[str, Any]:
    if not policy_path.is_file():
        raise RightsError(f"AUDIO_NOT_ALLOWLISTED: missing policy file {policy_path}")
    data = yaml.safe_load(policy_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict) or data.get("schema_version") != "studio.music.v1":
        raise RightsError("AUDIO_NOT_ALLOWLISTED: invalid music_library schema")
    return data


def _allowed_licenses(policy: dict[str, Any]) -> set[str]:
    declared = policy.get("allowed_licenses") or []
    return {str(x) for x in declared} & set(ALLOWED_LICENSES)


def _entry_to_track(entry: dict[str, Any], policy_path: Path) -> AudioTrack:
    return AudioTrack(
        id=str(entry.get("id") or ""),
        mood=str(entry.get("mood") or ""),
        path=_resolve_track_path(entry.get("path") or "", policy_path),
        sha256=str(entry.get("sha256") or "").strip().lower(),
        license=str(entry.get("license") or "").strip(),
        license_url=str(entry.get("license_url") or "").strip(),
        title=str(entry.get("title") or "").strip(),
        artist=str(entry.get("artist") or "").strip(),
        kind=str(entry.get("kind") or "music").strip().lower(),
    )


def verify_track(track: AudioTrack | Path, *, policy_path: Path = MUSIC_FILE) -> AudioTrack:
    """Verify a track against music_library.yaml and its live SHA-256 on disk. Fails closed."""
    policy = load_library(policy_path)
    allowed = _allowed_licenses(policy)
    entries = policy.get("tracks") or []

    target_path = track.path if isinstance(track, AudioTrack) else Path(track)
    try:
        resolved_target = target_path.resolve()
    except OSError as exc:
        raise RightsError(f"AUDIO_NOT_ALLOWLISTED: cannot resolve {target_path}") from exc

    matched: AudioTrack | None = None
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        cand = _entry_to_track(raw, policy_path)
        if isinstance(track, AudioTrack) and track.id and cand.id == track.id:
            if cand.path.resolve() != resolved_target:
                raise RightsError(
                    f"AUDIO_NOT_ALLOWLISTED: path {target_path} does not match registered path {cand.path} for {cand.id!r}"
                )
            matched = cand
            break
        try:
            if cand.path.resolve() == resolved_target:
                matched = cand
                break
        except OSError:
            continue

    if matched is None:
        raise RightsError(f"AUDIO_NOT_ALLOWLISTED: {target_path} is not registered in {policy_path.name}")
    if matched.license not in allowed:
        raise RightsError(f"AUDIO_NOT_ALLOWLISTED: license {matched.license!r} not in {sorted(allowed)}")
    if not SHA256_RE.match(matched.sha256):
        raise RightsError(f"AUDIO_NOT_ALLOWLISTED: invalid sha256 for {matched.id!r}")
    if not matched.path.is_file():
        raise RightsError(f"AUDIO_NOT_ALLOWLISTED: file missing at {matched.path}")

    actual_sha = media.sha256_file(matched.path).lower()
    if actual_sha != matched.sha256:
        raise RightsError(
            f"AUDIO_NOT_ALLOWLISTED: sha256 mismatch for {matched.id!r} "
            f"(expected {matched.sha256[:12]}..., got {actual_sha[:12]}...)"
        )
    if isinstance(track, AudioTrack) and track.sha256 and track.sha256.lower() != actual_sha:
        raise RightsError(f"AUDIO_NOT_ALLOWLISTED: caller sha256 mismatch for {matched.id!r}")
    return matched


def select_track(mood: str | None, *, policy_path: Path = MUSIC_FILE, seed: str | None = None) -> AudioTrack | None:
    """Select an allowlisted music track matching `mood` and verify its SHA-256 on disk.
    Without `seed`, selects the first matching track deterministically; with `seed` (e.g. script topic_key),
    deterministically rotates across all verified tracks matching `mood` so Shorts avoid sonic monotony.
    Sound effects (kind: sfx) are never a bed: they are fetched by id (get_track)."""
    if not mood:
        return None
    policy = load_library(policy_path)
    want = mood.strip().casefold()
    matches = [
        raw
        for raw in (policy.get("tracks") or [])
        if isinstance(raw, dict)
        and str(raw.get("kind") or "music").strip().lower() == "music"
        and want in {str(m).strip().casefold() for m in [raw.get("mood") or "", *(raw.get("also") or [])]}
    ]
    if not matches:
        return None
    idx = (zlib.crc32(seed.encode("utf-8")) % len(matches)) if seed else 0
    return verify_track(_entry_to_track(matches[idx], policy_path), policy_path=policy_path)


def get_track(track_id: str, *, policy_path: Path = MUSIC_FILE) -> AudioTrack:
    """The registered track with this id, verified against its SHA-256 on disk. Fails closed (RightsError) when the
    id is not registered: a sound the library does not list is never mixed."""
    policy = load_library(policy_path)
    for raw in policy.get("tracks") or []:
        if isinstance(raw, dict) and str(raw.get("id") or "") == track_id:
            return verify_track(_entry_to_track(raw, policy_path), policy_path=policy_path)
    raise RightsError(f"AUDIO_NOT_ALLOWLISTED: no track with id {track_id!r} in {policy_path.name}")


def validate_audio_inputs(audio_inputs: list[dict[str, Any]], *, policy_path: Path | None = None) -> list[str]:
    """Validate audio_inputs provenance for QC. Every non-voice input must carry an allowlisted license
    and a valid, matching SHA-256."""
    problems: list[str] = []
    voices = [x for x in audio_inputs if x.get("role") == "voice"]
    if len(voices) != 1:
        problems.append(f"AUDIO_PROVENANCE:expected 1 voice input, got {len(voices)}")

    allowlisted_shas: set[str] | None = None
    if policy_path is not None:
        try:
            pol = load_library(policy_path)
            allowed = _allowed_licenses(pol)
            allowlisted_shas = {
                str(t.get("sha256") or "").strip().lower()
                for t in (pol.get("tracks") or [])
                if isinstance(t, dict) and str(t.get("license") or "").strip() in allowed
            }
        except RightsError as exc:
            problems.append(f"AUDIO_PROVENANCE:{exc}")
            return problems

    for idx, item in enumerate(audio_inputs):
        role = str(item.get("role") or "")
        raw_path = item.get("path")
        sha = str(item.get("sha256") or "").strip().lower()
        if role == "voice":
            if not raw_path or not Path(str(raw_path)).is_file():
                problems.append(f"AUDIO_PROVENANCE:input[{idx}] missing voice file path")
            elif SHA256_RE.match(sha) and media.sha256_file(Path(str(raw_path))).lower() != sha:
                problems.append(f"AUDIO_PROVENANCE:input[{idx}] voice sha256 mismatch on disk")
            continue
        lic = str(item.get("license") or "").strip()
        if lic not in ALLOWED_LICENSES:
            problems.append(f"AUDIO_PROVENANCE:input[{idx}] role={role!r} disallowed or missing license {lic!r}")
        if not SHA256_RE.match(sha):
            problems.append(f"AUDIO_PROVENANCE:input[{idx}] role={role!r} missing or invalid sha256")
            continue
        if not raw_path:
            problems.append(f"AUDIO_PROVENANCE:input[{idx}] role={role!r} missing file path")
            continue
        p = Path(str(raw_path))
        if not p.is_file():
            problems.append(f"AUDIO_PROVENANCE:input[{idx}] file missing at {p}")
        else:
            actual = media.sha256_file(p).lower()
            if actual != sha:
                problems.append(f"AUDIO_PROVENANCE:input[{idx}] sha256 mismatch on disk")
        if allowlisted_shas is not None and sha not in allowlisted_shas:
            problems.append(f"AUDIO_PROVENANCE:input[{idx}] sha256 not in music_library allowlist")
    return problems
