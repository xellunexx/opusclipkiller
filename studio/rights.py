"""Rights gate: an asset is usable only if its source is allowlisted and no deny cue matches."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .config import RIGHTS_FILE


@dataclass(frozen=True)
class Verdict:
    cleared: bool
    reason: str
    tier: str = "PD_USGOV"
    required_credit: str | None = None
    license_url: str | None = None


@lru_cache(maxsize=4)
def load_policy(path: Path = RIGHTS_FILE) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if data.get("schema_version") != "studio.rights.v1":
        raise ValueError("rights policy: unexpected schema_version")
    for key in ("sources", "deny_cues", "endorsement_lexicon"):
        if not data.get(key):
            raise ValueError(f"rights policy: missing {key}")
    data["_compiled"] = {
        group: [re.compile(p, re.IGNORECASE) for p in patterns] for group, patterns in data["deny_cues"].items()
    }
    return data


def record_sha256(record: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _text_of(record: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("title", "description", "description_508", "photographer", "secondary_creator",
                "location", "credits", "producers", "scientists", "animators", "project"):
        val = record.get(key)
        if val:
            parts.append(str(val))
    kw = record.get("keywords") or []
    parts.extend(str(k) for k in kw)
    return " \n ".join(parts)


def _match_attribution_tier(record: dict[str, Any], center: str, text: str, policy: dict[str, Any]
                            ) -> tuple[str, str | None, str | None] | None:
    attr = policy.get("attribution_sources") or {}
    jpl = attr.get("jpl_caltech")
    if jpl and center in {c.upper() for c in (jpl.get("centers") or [])}:
        return "ATTRIBUTION_COMMERCIAL_OK", jpl.get("required_credit"), jpl.get("license_url")
    esa = attr.get("esa_cc_by_4")
    if esa:
        lic_ok = any(re.search(p, text, re.IGNORECASE) for p in (esa.get("license_patterns") or []))
        org_ok = any(re.search(p, text, re.IGNORECASE) for p in (esa.get("org_patterns") or []))
        if lic_ok and org_ok:
            return "ATTRIBUTION_COMMERCIAL_OK", esa.get("required_credit"), esa.get("license_url")
    return None


def _check_deny_cues(text: str, policy: dict[str, Any], *, skip_jpl: bool = False, skip_esa: bool = False) -> Verdict | None:
    for group, patterns in policy["_compiled"].items():
        for pat in patterns:
            m = pat.search(text)
            if m:
                hit = m.group(0).strip()
                if skip_jpl and group == "partners" and hit.lower() in ("jpl", "caltech"):
                    continue
                if skip_esa and group == "partners" and hit.lower() in ("esa", "european space agency", "stsci"):
                    continue
                return Verdict(False, f"DENY_CUE:{group}:{hit[:40]}")
    return None


def assess_nasa_record(record: dict[str, Any], policy: dict[str, Any] | None = None) -> Verdict:
    """Decide on one NASA Image and Video Library record (the `data[0]` object of a search item)."""
    policy = policy or load_policy()
    src = policy["sources"].get("nasa_images")
    if not src:
        return Verdict(False, "SOURCE_NOT_ALLOWLISTED")
    for field in ("nasa_id", "title", "media_type"):
        if not record.get(field):
            return Verdict(False, f"MISSING_FIELD:{field}")
    center = str(record.get("center") or "").strip().upper()
    if not center:
        return Verdict(False, "NO_CENTER")
    text = _text_of(record)
    pd_ok = center in {c.upper() for c in src["allowed_centers"]}
    tier_hit = _match_attribution_tier(record, center, text, policy)
    if not pd_ok and tier_hit is None:
        return Verdict(False, f"CENTER_NOT_ALLOWED:{center}")
    denied = _check_deny_cues(
        text, policy,
        skip_jpl=(tier_hit is not None and center == "JPL"),
        skip_esa=(tier_hit is not None and center != "JPL"),
    )
    if denied is not None:
        return denied
    if tier_hit is not None:
        return Verdict(True, "CLEARED_ATTRIBUTION", tier=tier_hit[0], required_credit=tier_hit[1], license_url=tier_hit[2])
    return Verdict(True, "CLEARED")


def assess_svs_record(record: dict[str, Any], policy: dict[str, Any] | None = None) -> Verdict:
    """Decide on one NASA Goddard Scientific Visualization Studio (SVS) record (Slice 3, D3=A)."""
    policy = policy or load_policy()
    src = policy["sources"].get("nasa_svs")
    if not src:
        return Verdict(False, "SOURCE_NOT_ALLOWLISTED")
    if not (record.get("svs_id") or record.get("id")):
        return Verdict(False, "MISSING_FIELD:svs_id")
    if not record.get("title"):
        return Verdict(False, "MISSING_FIELD:title")
    center = str(record.get("center") or "GSFC").strip().upper()
    allowed = {c.upper() for c in (src.get("allowed_centers") or ["GSFC"])}
    if center not in allowed:
        return Verdict(False, f"CENTER_NOT_ALLOWED:{center}")
    text = _text_of(record)
    denied = _check_deny_cues(text, policy)
    if denied is not None:
        return denied
    return Verdict(True, "CLEARED")


def endorsement_hits(text: str, policy: dict[str, Any] | None = None) -> list[str]:
    policy = policy or load_policy()
    low = text.lower()
    return [phrase for phrase in policy["endorsement_lexicon"] if phrase in low]
