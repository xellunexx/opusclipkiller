"""The voice is the clock: every picture is timed to a spoken word, and the captions come from the same words."""
from __future__ import annotations

import re
from dataclasses import dataclass


def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9.]", "", w.lower().replace("’", "'")).strip(".")


def glued(a: str, b: str) -> bool:
    """Two normalised words that one number phrase needs on the same caption: a number and its scale word, or a
    lower-bound lead ("at least", "more than", "over", "above") and its number, read the way the evidence check
    reads them."""
    from ..classroom import _SCALE, value
    if b.rstrip("s") in _SCALE:
        return value(a) is not None
    return (a, b) in {("at", "least"), ("more", "than")} or (
        a in {"least", "than", "over", "above"} and value(b) is not None)


class NotSpoken(KeyError):
    pass


@dataclass
class Clock:
    words: list[dict]  # [{"word", "start", "end"}], as the studio's voice step writes vo.words.json

    def __post_init__(self):
        self.tok = [norm(w["word"]) for w in self.words]

    @property
    def end(self) -> float:
        return float(self.words[-1]["end"]) if self.words else 0.0

    def at(self, phrase: str, after: float = 0.0) -> float:
        """Start time of the first spoken occurrence of `phrase` at or after `after` seconds."""
        want = [norm(x) for x in phrase.split() if norm(x)]
        if not want:
            raise NotSpoken(f"empty phrase {phrase!r}")
        for i in range(len(self.words) - len(want) + 1):
            if self.words[i]["start"] >= after - 0.05 and self.tok[i:i + len(want)] == want:
                return float(self.words[i]["start"])
        raise NotSpoken(f"not spoken: {phrase!r} after {after:.2f}s")

    def chunks(self, max_words: int = 3, gap: float = 0.35) -> list[tuple[float, float, list[int]]]:
        """Caption chunks: at most `max_words` words, broken at punctuation and at pauses, but never inside a number
        phrase ("13.8 | billion" or "at least | 1200" would show a different number than the one claimed)."""
        out, cur = [], []
        for i, w in enumerate(self.words):
            cur.append(i)
            nxt = self.words[i + 1] if i + 1 < len(self.words) else None
            punct = bool(re.search(r"[.,?!:;—]$", w["word"]))
            brk = punct or (not (nxt is not None and glued(self.tok[i], self.tok[i + 1])) and (
                len(cur) >= max_words or (nxt is not None and nxt["start"] - w["end"] > gap)))
            if brk or nxt is None:
                out.append(cur)
                cur = []
        res = []
        for k, idx in enumerate(out):
            t0 = self.words[idx[0]]["start"]
            t1 = self.words[out[k + 1][0]]["start"] if k + 1 < len(out) else self.words[idx[-1]]["end"] + 0.6
            res.append((float(t0), float(min(t1, self.words[idx[-1]]["end"] + 0.8)), idx))
        return res
