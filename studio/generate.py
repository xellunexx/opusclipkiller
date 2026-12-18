"""A picture generated where the archive has none that fits a sentence (operator, 2026-12-18: "просто генерираме добра
версия на как би изглеждала подобна среда и точка"). Exoplanets and other unphotographed places have no NASA picture
that fits; the search spent hours there and still ended on shots QC refused.

One picture per prompt through the Muapi CLI (the operator's own account, key in the OS keychain), cached by prompt, so
a re-render never pays twice. Measured 2026-12-18: flux-dev 768x1344, 7 s, $0.015 a picture. The shot is labelled on
screen (BADGE) and the upload says so (publish: containsSyntheticMedia, description line)."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

MODEL = "flux-dev"
WIDTH, HEIGHT = 768, 1344     # 9:16, the Short's shape
BADGE = "ARTIST’S IMPRESSION"
TIMEOUT_SEC = 300


class GenerationUnavailable(RuntimeError):
    pass


VIEWS = ("", "Wide establishing view. ", "Close view of the surface. ", "Seen from orbit. ",
         "Low angle from the ground, looking up. ")


def prompt_for(line: str, subject: str, variant: int = 0) -> str:
    """`variant` picks a camera view (VIEWS), so two shots of one line are two pictures, not one paid twice."""
    return (f"{VIEWS[variant % len(VIEWS)]}Photorealistic, scientifically plausible view of {subject}, showing: {line} "
            "Cinematic light, sharp detail, natural colours. No text, no letters, no logos, no people, no spacecraft.")


def find_cli() -> str:
    """The muapi CLI: on PATH, or MUAPI_CLI, or npm's global folder (where `npm install -g muapi-cli` put it)."""
    hit = shutil.which("muapi") or os.environ.get("MUAPI_CLI")
    if hit:
        return hit
    try:
        prefix = subprocess.run(["npm", "prefix", "-g"], capture_output=True, text=True, timeout=30,
                                shell=os.name == "nt").stdout.strip()
    except Exception:
        prefix = ""
    for name in ("muapi.cmd", "muapi"):
        if prefix and (Path(prefix) / name).is_file():
            return str(Path(prefix) / name)
    raise GenerationUnavailable("GENERATION_UNAVAILABLE: muapi CLI not found (npm install -g muapi-cli)")


def generate(prompt: str, cache: Path, *, run=subprocess.run, cli: str | None = None) -> Path:
    """The generated picture for `prompt`: cache/generated/<hash>.png, made once."""
    key = hashlib.sha256(f"{MODEL}|{WIDTH}x{HEIGHT}|{prompt}".encode("utf-8")).hexdigest()[:24]
    out = Path(cache) / "generated" / f"{key}.png"
    if out.is_file():
        return out
    part = out.parent / f"{key}.part"
    if part.exists():
        shutil.rmtree(part)
    part.mkdir(parents=True)
    cmd = [cli or find_cli(), "--no-color", "image", "generate", "-", "--model", MODEL,
           "--width", str(WIDTH), "--height", str(HEIGHT), "--download", str(part)]
    p = run(cmd, input=prompt, text=True, capture_output=True, timeout=TIMEOUT_SEC)
    files = sorted(part.glob("*.png")) + sorted(part.glob("*.jpg")) + sorted(part.glob("*.webp"))
    if p.returncode != 0 or not files:
        shutil.rmtree(part, ignore_errors=True)
        raise RuntimeError(f"GENERATION_FAILED: exit {p.returncode}: {(p.stderr or p.stdout or '')[-200:]}")
    files[0].replace(out)
    shutil.rmtree(part, ignore_errors=True)
    return out
