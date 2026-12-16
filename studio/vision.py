"""Frame gate with the local vision model (Ollama qwen3-vl:4b). Fails closed: no answer, a flag left unanswered
or any flag set = frame refused."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from typing import Any

import requests

OLLAMA = "http://127.0.0.1:11434/api/chat"
OLLAMA_TAGS = "http://127.0.0.1:11434/api/tags"
MODEL = "qwen3-vl:4b"


class OllamaUnavailable(RuntimeError):
    """Raised when local Ollama is unreachable or the required vision model is not loaded."""


def ensure_ready(timeout: float = 3.0) -> None:
    """Fail-fast preflight check that local Ollama is reachable and has exact MODEL installed."""
    try:
        r = requests.get(OLLAMA_TAGS, timeout=timeout)
        r.raise_for_status()
        data = r.json()
    except Exception as exc:
        raise OllamaUnavailable(f"OLLAMA_UNREACHABLE: {type(exc).__name__}: {exc}") from exc
    models = data.get("models") or []
    names = {str(m.get("name") or "") for m in models if isinstance(m, dict)}
    if MODEL not in names and f"{MODEL}:latest" not in names:
        raise OllamaUnavailable(f"OLLAMA_UNREACHABLE: model {MODEL!r} not found in Ollama ({sorted(names)})")


def prompt_hash(prompt: str) -> str:
    """Stable short hash for SQLite frame_verdicts cache keys, bound to active MODEL."""
    return hashlib.sha256(f"{MODEL}\n{prompt}".encode("utf-8")).hexdigest()[:16]
# Every flag refuses the frame on its own. The verdict reads this tuple, so a flag cannot be asked and then ignored.
# "person" exists because "face" alone let people through: the model saw goggled cleanroom technicians and
# silhouettes by a lake, described them, and still answered face=false (2026-12-04, see CHANGELOG). Hands or arms
# alone, and drawn / cartoon / animated people, pass: operator decisions of the same day. Real people are refused.
FLAGS = ("logo", "face", "person", "text", "blank")
PROMPT = (
    "You check one frame of a video before it is reused. Answer only with JSON.\n"
    "logo: true if any logo, emblem, insignia, seal or mission patch is visible.\n"
    "face: true if a real human face (filmed or photographed) is clearly visible as a main subject. Drawn, cartoon "
    "or animated faces do not count.\n"
    "person: true if any real person (filmed or photographed) is visible anywhere in the frame, even small, blurred, "
    "in silhouette, seen from behind or partly hidden, and even if the face is covered: people in lab coats, "
    "cleanroom suits, masks, goggles, helmets or spacesuits count. Drawn, cartoon or animated people do not count. "
    "Hands or arms alone, with no head or torso in view, do not count.\n"
    "text: true if any title, caption, credit, web address or sentence is visible on screen. "
    "Ignore only tiny instrument labels and small date or time stamps in a corner (such as \"2014 Jun 28\"): "
    "they are not text.\n"
    "blank: true if the frame is almost entirely black or a single flat colour with no visible subject "
    "(a starfield or a planet is NOT blank).\n"
    "describe: at most 12 words describing the frame."
)
SCHEMA = {
    "type": "object",
    "properties": {**{k: {"type": "boolean"} for k in FLAGS}, "describe": {"type": "string"}},
    "required": [*FLAGS, "describe"],
}


def frame_ok(ans: dict[str, Any]) -> bool:
    """A frame passes only if the model answered every flag with a real false. Missing, null or non-boolean
    answers refuse the frame (fail closed)."""
    return all(ans.get(k) is False for k in FLAGS)


def _ask(prompt: str, schema: dict, jpeg: bytes, timeout: float) -> dict[str, Any]:
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt, "images": [base64.b64encode(jpeg).decode("ascii")]}],
        "stream": False,
        "think": False,
        "format": schema,
        "options": {"temperature": 0},
    }
    r = requests.post(OLLAMA, json=body, timeout=timeout)
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])


# Second question, separate from the safety question above (which is measured on 177 frames and stays as it is):
# does the picture fit the narration spoken over it? Review of 2026-12-04: green molecule blobs under the hook,
# station hardware under "Earth's mass", a satellite under "Here's the trick", a spacecraft in a clean room under the
# closing line. Measured on that render's 13 shots: hardware true on all 4 hardware shots, matches false on them,
# matches true on the pulsar field lines and the blue jet that the review said fit.
FIT_PROMPT = (
    "You check whether a video frame fits the narration spoken over it. Answer only with JSON.\n"
    "Narration: \"{line}\"\n"
    "hardware: true if a spacecraft, satellite, rocket, telescope, space station, airplane, aircraft wing, wind "
    "tunnel, instrument, machine or lab equipment is visible.\n"
    "matches: true only if the frame shows what the narration talks about: the physical astronomical object, plasma, "
    "event or phenomenon itself, or a scientific space animation of it. false if it shows something else, such as "
    "hardware, airplanes, 2D continent or country maps, buildings, terrestrial rivers/landscapes/dust, or an "
    "unrelated object.\n"
    "describe: at most 12 words describing the frame."
)
FIT_SCHEMA = {
    "type": "object",
    "properties": {"hardware": {"type": "boolean"}, "matches": {"type": "boolean"}, "describe": {"type": "string"}},
    "required": ["hardware", "matches", "describe"],
}
# Hardware may be shown when the narration is about hardware ("NASA's Parker Solar Probe found ...").
HARDWARE_WORDS = re.compile(
    r"\b(spacecraft|satellites?|probes?|telescopes?|rockets?|stations?|observator(?:y|ies)|instruments?|detectors?|"
    r"missions?|landers?|rovers?|launch(?:es|ed)?|hardware|equipment|camera|antenna|shuttle|capsule)\b", re.I)


def about_hardware(line: str) -> bool:
    return bool(HARDWARE_WORDS.search(line or ""))


def check_fit(jpeg: bytes, line: str, *, timeout: float = 120) -> dict[str, Any]:
    """{hardware, matches, describe, ok, fallback_ok}. ok: the frame shows what the line is about, with no hardware
    unless the line is about hardware. fallback_ok: no hardware (or the line is about it), whatever it shows; the
    picker uses such a frame only when no shot for the query matches, and marks it. Fails closed: a missing or
    non-boolean answer is neither."""
    try:
        ans = _ask(FIT_PROMPT.format(line=line.replace('"', "'")), FIT_SCHEMA, jpeg, timeout)
    except Exception as exc:  # fail closed
        return {"ok": False, "fallback_ok": False, "error": f"{type(exc).__name__}: {exc}"[:200]}
    hw, match = ans.get("hardware"), ans.get("matches")
    clean = hw is False or (hw is True and about_hardware(line))
    return {**ans, "ok": clean and match is True, "fallback_ok": clean and isinstance(match, bool)}


def check_frame(jpeg: bytes, *, timeout: float = 120) -> dict[str, Any]:
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": PROMPT, "images": [base64.b64encode(jpeg).decode("ascii")]}],
        "stream": False,
        "think": False,
        "format": SCHEMA,
        "options": {"temperature": 0},
    }
    try:
        r = requests.post(OLLAMA, json=body, timeout=timeout)
        r.raise_for_status()
        ans = json.loads(r.json()["message"]["content"])
        return {**ans, "ok": frame_ok(ans)}  # the verdict last: nothing in the answer can overwrite it
    except Exception as exc:  # fail closed
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:200]}
