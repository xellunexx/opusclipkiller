"""Paths and the strict channel config. A config error raises; nothing falls back to defaults."""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

TOOLS = Path(__file__).resolve().parents[1]
DATA = TOOLS / "studio_data"
SCRIPTS = TOOLS / "scripts"
_LOCAL_VENV_PY = TOOLS / ".venv" / "Scripts" / "python.exe"
# A git worktree of this repo has no .venv of its own (it is git-ignored), so the voice and caption child processes
# died with FileNotFoundError after the render directory was already made (measured 2026-12-13). The children then
# run on the interpreter that runs the CLI itself, which is the one holding the project's packages.
VENV_PY = _LOCAL_VENV_PY if _LOCAL_VENV_PY.is_file() else Path(sys.executable)
CHANNELS_FILE = Path(__file__).with_name("channels.yaml")
RIGHTS_FILE = Path(__file__).with_name("rights_policy.yaml")
MUSIC_FILE = Path(__file__).with_name("music_library.yaml")


class SeriesRow(BaseModel):
    """One BLS series the original channel may draw (evidence gate v3, series identity). `item` is copied from the
    series page data.bls.gov/timeseries/<id>; `nouns` are the whole words a sentence holding one of its values must
    use (and no other row may use); `unit_phrase` is spoken after a value ("$6.23 a dozen")."""
    model_config = ConfigDict(extra="forbid")

    item: str = Field(min_length=3)
    nouns: list[str] = Field(min_length=1)
    unit_phrase: str
    kind: Literal["currency", "index"]


class EndingExperimentConfig(BaseModel):
    """Loop-ending experiment (operator 2026-12-17): alternate LOOP and CLOSED endings from `since`."""
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    since: date


class Deep70sConfig(BaseModel):
    """70-second documentary runtime band for channels cut over to Two-Wave RAS Shorts (`duration_mode='deep_70s'`)."""
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    min_sec: float = Field(default=58.0, ge=30.0, le=120.0)
    max_sec: float = Field(default=78.0, ge=40.0, le=175.0)
    target_sec: tuple[float, float] = (65.0, 74.0)


class Channel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["mode_b", "original"]
    label: str
    vault_dir: str
    theme: str
    voice: str
    speed: float = Field(ge=0.8, le=1.3)
    daily_cap: int = Field(ge=0, le=5)  # uploads per 24 h; 0 = no cap
    soak_hours: float = Field(ge=1.0)
    # least hours between two upload claims of this channel; 0 = only daily_cap limits (publish.next_slot)
    min_gap_hours: float = Field(default=0.0, ge=0.0)
    # when True, a PRIVATE_SOAKING upload manually flipped to public in Studio reconciles to PUBLIC_MANUAL instead of halting
    allow_manual_public: bool = True
    # optional Slice 2 audio bed settings (null/False = voice-only default, instant rollback switch)
    music_mood: str | None = None
    sfx_enabled: bool = False
    # viral craft v2 (2026-12-13), every switch off by default so a channel opts in and can roll back one at a time:
    # vo_chain: per-beat synthesis, internal dead-air tightening and the broadcast vocal chain (studio.voice/mixer)
    # kinetic_captions: pop-in caption chunks, power-word colour, gold hook box, stat badges (assemble.build_ass)
    # visual_motion: push-in / punch-in on every shot, the grade + vignette and the hook/twist flash (studio.look)
    # craft_min_score: a render (0-100) or a script (its 0-50 half, scaled) under this viral-craft score is refused
    vo_chain: bool = False
    kinetic_captions: bool = False
    visual_motion: bool = False
    craft_min_score: int | None = Field(default=None, ge=0, le=100)
    # what draws a zoom-out ladder (2026-12-15): "painter" = studio.ladder's own Python drawing; "hyperframes" = the
    # same frames drawn by studio/hf (lit spheres, glows, star streaks; needs Node and `npm ci` in studio/hf). A
    # hyperframes render that fails stops the render: the painter is a switch here, never a silent fallback.
    ladder_renderer: Literal["painter", "hyperframes"] = "painter"
    # optional Viral v3 caption forced alignment, expressive TTS, and objective Voice Quality Gate switches
    align_mode: Literal["whisper", "forced"] = "whisper"
    tts_engine: Literal["kokoro", "elevenlabs"] = "kokoro"
    tts_model: str | None = None
    tts_instruct: str | None = None
    tts_stability: float | None = Field(default=None, ge=0.0, le=1.0)
    tts_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    wpm_min: float = Field(default=155.0, ge=80.0, le=220.0)
    wpm_max: float = Field(default=190.0, ge=100.0, le=250.0)
    enforce_voice_audit: bool = False
    # optional Slice 4 retention, packaging & peak-window scheduling switches (all backward-compatible defaults)
    enforce_beat1_punch: bool = False
    soak_mode: Literal["manual_reconcile", "scheduled_publish_at", "strict_private_soak"] = "manual_reconcile"
    schedule_peak_hour_utc: int | None = Field(default=None, ge=0, le=23)
    append_hashtags: bool = False
    hashtags: list[str] = Field(default_factory=list, max_length=5)
    tags: list[str] = Field(default_factory=list, max_length=5)   # added to every upload's own tags (operator)
    notify_subscribers: bool = True
    original_v2_hook: bool = False
    caption_mode: Literal["verbatim", "signaling"] = "verbatim"
    breathing_score: bool = False
    enforce_bible_rules: bool = False
    # idea_gate: a script needs an `idea` block and may not repeat recent uploads (studio/ideas.py)
    idea_gate: bool = False
    voice_pool: list[str] = Field(default_factory=list)
    deep_70s: Deep70sConfig | None = None
    ending_experiment: EndingExperimentConfig | None = None
    related_video_id: str | None = None
    category_id: str
    sources: list[str]
    # domains whose pages may back a fact, mapped to the credit name shown on screen / in the description
    source_domains: dict[str, str] = Field(min_length=1)
    series: dict[str, SeriesRow] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _series_rows(self):
        owner: dict[str, str] = {}
        for sid, row in self.series.items():
            want = {"AP": "currency", "CU": "index", "CW": "index"}.get(sid[:2])
            if want != row.kind:
                raise ValueError(f"series {sid}: kind {row.kind!r} disagrees with its id prefix ({want})")
            for n in row.nouns:
                if n != n.lower() or not n.isalpha():
                    raise ValueError(f"series {sid}: noun {n!r} must be one lower-case word")
                if n in owner:
                    raise ValueError(f"noun {n!r} is used by both {owner[n]} and {sid}")
                owner[n] = sid
        return self

    def vault_path(self) -> Path:
        return Path(os.path.expandvars(self.vault_dir))


class ChannelsFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["studio.channels.v1"]
    channels: dict[str, Channel]


def load_channels(path: Path = CHANNELS_FILE) -> dict[str, Channel]:
    cf = ChannelsFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    seen: dict[str, str] = {}
    for name, ch in cf.channels.items():
        key = str(ch.vault_path().resolve()).casefold()
        if key in seen:
            raise ValueError(f"channels {seen[key]!r} and {name!r} share vault_dir {ch.vault_dir!r}")
        seen[key] = name
    return cf.channels


def channel(name: str) -> Channel:
    chans = load_channels()
    if name not in chans:
        raise KeyError(f"unknown channel {name!r}; configured: {sorted(chans)}")
    return chans[name]
