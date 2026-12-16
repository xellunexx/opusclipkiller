"""Unified safe-box geometry and layout timeline validation for 9:16 Shorts and 16:9 long-form renders."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    """Axis-aligned pixel rectangle (top-left origin: x0 < x1, y0 < y1)."""
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def w(self) -> float:
        return max(0.0, self.x1 - self.x0)

    @property
    def h(self) -> float:
        return max(0.0, self.y1 - self.y0)

    @property
    def cx(self) -> float:
        return 0.5 * (self.x0 + self.x1)

    @property
    def cy(self) -> float:
        return 0.5 * (self.y0 + self.y1)

    def intersects(self, other: "Rect", *, margin: float = 0.0) -> bool:
        return (
            self.x0 < other.x1 + margin
            and self.x1 + margin > other.x0
            and self.y0 < other.y1 + margin
            and self.y1 + margin > other.y0
        )

    def contains(self, other: "Rect", *, tol: float = 0.5) -> bool:
        return (
            other.x0 >= self.x0 - tol
            and other.x1 <= self.x1 + tol
            and other.y0 >= self.y0 - tol
            and other.y1 <= self.y1 + tol
        )

    def clamped_to(self, bounds: "Rect") -> "Rect":
        w = min(self.w, bounds.w)
        h = min(self.h, bounds.h)
        x0 = min(max(self.x0, bounds.x0), bounds.x1 - w)
        y0 = min(max(self.y0, bounds.y0), bounds.y1 - h)
        return Rect(x0, y0, x0 + w, y0 + h)


@dataclass(frozen=True)
class AspectProfile:
    """Output frame dimensions, optical horizontal center, and safe chrome rectangle."""
    name: str
    w: int
    h: int
    safe_chrome: Rect
    cx: int


# YouTube Shorts player safe zone on 1080x1920:
# - Top chrome (<288 px): search/camera/back controls
# - Right rail (x >= 888 px): like/comment/share/remix buttons
# - Bottom chrome (y > 1500 px): title, channel handle, audio pill, progress scrubber
SHORTS_9_16 = AspectProfile(
    name="9:16",
    w=1080,
    h=1920,
    safe_chrome=Rect(48.0, 288.0, 888.0, 1500.0),
    cx=468,
)

LONGFORM_16_9 = AspectProfile(
    name="16:9",
    w=1920,
    h=1080,
    safe_chrome=Rect(96.0, 64.0, 1824.0, 1016.0),
    cx=960,
)


@dataclass(frozen=True)
class PlacedBox:
    """Timed bounding box of an on-screen visual/text overlay element."""
    label: str
    rect: Rect
    t0: float
    t1: float


def check_layout_timeline(
    boxes: list[PlacedBox],
    profile: AspectProfile = SHORTS_9_16,
    *,
    min_gap_px: float = 0.0,
) -> list[str]:
    """Return layout violation strings if any box leaves safe_chrome or overlaps another box in space+time."""
    problems: list[str] = []
    safe = profile.safe_chrome
    for b in boxes:
        if b.t1 <= b.t0:
            continue
        if not safe.contains(b.rect):
            problems.append(
                f"LAYOUT_OUT_OF_SAFE_BOX:{b.label} "
                f"[{b.rect.x0:.0f},{b.rect.y0:.0f},{b.rect.x1:.0f},{b.rect.y1:.0f}] "
                f"outside [{safe.x0:.0f},{safe.y0:.0f},{safe.x1:.0f},{safe.y1:.0f}]"
            )
    for i, a in enumerate(boxes):
        if a.t1 <= a.t0:
            continue
        for b in boxes[i + 1:]:
            if b.t1 <= b.t0:
                continue
            if a.t0 < b.t1 and b.t0 < a.t1 and a.rect.intersects(b.rect, margin=min_gap_px):
                problems.append(
                    f"LAYOUT_COLLISION:{a.label} & {b.label} overlap during "
                    f"[{max(a.t0, b.t0):.2f},{min(a.t1, b.t1):.2f}]"
                )
    return problems
