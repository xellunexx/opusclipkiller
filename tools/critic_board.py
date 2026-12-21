"""Shared 4-model Publisher Critic Board (Round 1 blind -> Round 2 open debate -> Round 3 consensus).

Default CLI models: Claude Opus 5.5 + Claude Sonnet 5.5 via `claude` CLI (unsets unscoped API env vars in child process).
Additional models (e.g. Gemini Neon High + Gemini Helium High from Antigravity subagents, or Codex) plug in via:
  --extra-r1 extra_r1.json   ({"Gemini Neon (High)": "...", "Gemini Helium (High)": "..."})
  --extra-r2 extra_r2.json   ({"Gemini Neon (High)": "...", "Gemini Helium (High)": "..."})
Saves full transcripts under studio_data/critic_boards/<slug>-<ts>/.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import pathlib
import re
import subprocess
import time

BENCHMARKS = """REAL CHANNEL BENCHMARKS (mode_b / Ghostfaceos):
- ANCHOR_LOW (Slop / Failure): "Simulation v1" (369w, abstract essay lecture, no concrete image per beat) -> drew comment: "what kind of ai fart did i just watch?"
- ANCHOR_HIGH_STW (Hook / Reach): "Hostile Planets (75s)" (211w, escalating concrete hazards + spa/coworker jokes) -> 11.3K views, 81.1% STW.
- ANCHOR_HIGH_APV (Loop / Retention): "Zoom Out (43s)" (111w, clean visual scale ladder) -> 1,311 views, 141.7% APV.
NOTE: Text-only LLMs under-score simple concrete visual lists and over-score smooth abstract prose. Correct for that explicitly."""

ROUND1_PROMPT = """You are on the 4-MODEL SHARED PUBLISHER CRITIC BOARD for a YouTube Shorts channel.
Members: Claude Opus 5.5, Claude Sonnet 5.5, Gemini Neon (High), Gemini Helium (High).
This is ROUND 1 (independent blind pass — you have not seen your peers yet).

{benchmarks}

Evaluate using our 2-Gate + Pairwise standard (NOT a grumpy essay-editor 1–10 rubric!).
Judge strictly for real Shorts viewers on phones: STW (0–2s hook), APV (beat-by-beat novelty & visual delta), and Engagement (comments/shares).

Output EXACTLY (max 300 words, no preamble):
- MODEL: {label}
- GATE_A_FACTS_SLOP: PASS | FAIL (list factual errors, broken joke logic, or "AI fart" abstract lines — or "clean")
- PAIRWISE_VS_SIM_V1: WIN | TIE | LOSE
- PAIRWISE_VS_HOSTILE: WIN | TIE | LOSE
- PAIRWISE_VS_ZOOM_OUT: WIN | TIE | LOSE
- VERDICT: GREENLIGHT | REWRITE | KILL
- EXPECTED_STRENGTH: STW [LOW/MED/HIGH] | APV [LOW/MED/HIGH] | ENGAGEMENT [LOW/MED/HIGH]
- TOP_FLAWS (2–3 concrete lines quoted verbatim + exact why)
- EXACT_REWRITE_MOVES (2–3 line-level swaps for higher views, retention, or shares)

SCRIPT:
{script}
"""

PASSING_BAR = 7.5

ROUND2_PROMPT = """You are on the 4-MODEL SHARED PUBLISHER CRITIC BOARD — ROUND {round_num} (OPEN DEBATE & CONSENSUS).
Members: Claude Opus 5.5, Claude Sonnet 5.5, Gemini Neon (High), Gemini Helium (High).
You can now read ALL peers' previous arguments on the board.

HARD RULE 0 (AUDIENCE PRE-GATE — before everything else): Is the idea instantly digestible by the average scrolling American who'd starve if you didn't show them how to open the fridge?
  (a) What the critics themselves know or understand is NOT a factor at this stage.
  (b) If the idea passes this gate, the job is to make it even MORE digestible, familiar, emotionally resonant, and self-recognizable for that viewer.
HARD RULE 1: Minimum passing score is 7.5/10. STRICT BAN on artificial score inflation, politeness, or nudging a score upward to help a script pass.
HARD RULE 2 (ONE_IDEA_GATE): List every distinct theorem, named person, experiment, or unexplained technical concept the viewer must hold in working memory at 1x audio with NO rewind. If > 2 per Short (or > 1 per 20–30s), or if a distracted 13-year-old cannot restate the core point in ONE sentence on first listen, AUTO-CAP the score at <= 4.0 (HARD REJECT / REWRITE) regardless of clever phrasing.
BONUS (optional, never a gate): If the story naturally invites it, pitch 1 ORIGINAL on-screen running gag (extra layered reward — e.g., persistent badge/counter/tracker that flips or breaks in sync with a beat). Do NOT copy or cling to any previous gag example — repeating old gags is counterproductive; invent fresh for this story only.

{benchmarks}

SCRIPT UNDER REVIEW:
{script}

--- SHARED BOARD (PREVIOUS ROUND) ---
{board_text}
--- END BOARD ---

Your job:
1. Challenge any peer who is falling for literary/essay bias, missing a real factual error, or being too soft on "AI fart" slop.
2. Concede valid points peers caught that you missed.
3. Converge on the most adapted, audience-calibrated verdict and exact line-level changes to maximize VIEWS (STW), RETENTION (APV), and ACTIVITY (comments/shares).

Output EXACTLY (max 280 words, no preamble):
- MODEL: {label}
- CHALLENGES: (1–2 sharp replies naming the peer)
- CONCESSIONS: (1–2 points accepted from peers)
- FINAL_VERDICT: GREENLIGHT | REWRITE | KILL
- FINAL_PAIRWISE_VS_HOSTILE: WIN | TIE | LOSE
- AGREED_REWRITE_LIST: (up to 3 exact line-level changes ranked by impact on STW/APV/Engagement)
- ONE_SENTENCE_CALL: (ship as-is, apply these exact edits, or kill — and why)
- DIRECTOR_JSON: (compact JSON block matching studio/drawn/director.py: `{{"promise": "...", "beats": [{{"at": "<exact spoken phrase>", "role": "hook|escalate|proof|payoff|loop_bridge", "level": 1-5, "contrast": "scale_jump|palette_flip|zoom_cut|hold", "sfx": "riser|hit|silence|none", "asset": "<PRESETS enum or null>"}}], "payoff_proof": "<on-screen element proving reward > promise>", "loop_end": "statement|open"}}`)
"""


def load_script(path: pathlib.Path) -> tuple[str, str]:
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        d = json.loads(raw)
        title = (d.get("surfaces") or {}).get("title") or d.get("title") or path.stem
        lines = []
        if isinstance(d.get("narration"), list):
            lines = d["narration"]
        elif isinstance(d.get("beats"), list):
            lines = [b.get("narration") or b.get("text") or "" for b in d["beats"]]
        txt = re.sub(r"\{q:[^|]+\|([^}]+)\}", r"\1", "\n".join(l for l in lines if l)).strip()
        vis = []
        for i, sc in enumerate(((d.get("film") or {}).get("scenes") or [])):
            labels = [it.get("text") or it.get("ch") or it.get("body") for it in sc.get("items", []) if it.get("kind") in ("text", "emoji", "body")]
            if labels:
                vis.append(f"  [Scene {i+1} @ '{sc.get('at','')}']: " + " / ".join(str(x) for x in labels[:4]))
        body = f"TITLE: {title}\n\nVOICEOVER:\n{txt}"
        if vis:
            body += "\n\nVISUAL HINTS:\n" + "\n".join(vis)
        return path.stem, body
    return path.stem, f"VOICEOVER:\n{raw.strip()}"


def _claude_env() -> dict[str, str]:
    env = os.environ.copy()
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"):
        env.pop(k, None)
    return env


def call_claude(model: str, prompt: str) -> str:
    r = subprocess.run(
        [
            "claude", "-p", "--model", model,
            "--disallowedTools", "Bash,Edit,Write,Read,Glob,Grep,WebFetch,WebSearch,Agent,Task,NotebookEdit",
        ],
        input=prompt.encode("utf-8"),
        capture_output=True,
        env=_claude_env(),
        timeout=150,
    )
    txt = r.stdout.decode("utf-8", errors="replace").strip()
    if not txt:
        err = r.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"claude {model} failed (rc={r.returncode}): {err}")
    return txt


def extract_verdict(txt: str) -> str:
    m = re.search(r"(?:FINAL_)?VERDICT[\*:\s]+(GREENLIGHT|REWRITE|KILL)", txt, re.I)
    return m.group(1).upper() if m else "UNKNOWN"


def main() -> int:
    ap = argparse.ArgumentParser(description="Run shared 4-model Publisher Critic Board.")
    ap.add_argument("script", type=pathlib.Path)
    ap.add_argument("--phase", choices=["all", "r1", "r2"], default="all")
    ap.add_argument("--extra-r1", type=pathlib.Path, default=None, help="JSON map {model_label: round1_text}")
    ap.add_argument("--extra-r2", type=pathlib.Path, default=None, help="JSON map {model_label: round2_text}")
    ap.add_argument("--out-dir", type=pathlib.Path, default=None)
    args = ap.parse_args()

    slug, script_text = load_script(args.script)
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = args.out_dir or (pathlib.Path(__file__).resolve().parents[1] / "studio_data" / "critic_boards" / f"{slug}-{ts}")
    out.mkdir(parents=True, exist_ok=True)
    members = [("Claude Opus 5.5", "opus"), ("Claude Sonnet 5.5", "sonnet")]

    # Round 1
    if args.phase in ("all", "r1"):
        print(f"[BOARD] {slug} — Round 1 (blind, Claude Opus + Sonnet)...", flush=True)
        r1: dict[str, str] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            futs = {label: ex.submit(call_claude, key, ROUND1_PROMPT.format(benchmarks=BENCHMARKS, label=label, script=script_text)) for label, key in members}
            for label, fut in futs.items():
                r1[label] = fut.result()
        if args.extra_r1 and args.extra_r1.exists():
            r1.update(json.loads(args.extra_r1.read_text(encoding="utf-8")))
        (out / "round1.json").write_text(json.dumps(r1, indent=2, ensure_ascii=False), encoding="utf-8")
        board_r1 = "\n\n".join(f"### {k}\n{v}" for k, v in r1.items())
        (out / "round1.md").write_text(f"# Round 1 — Blind Pass ({slug})\n\n{board_r1}\n", encoding="utf-8")
        print(f"  R1 verdicts: { {k: extract_verdict(v) for k, v in r1.items()} } saved={out}", flush=True)
        if args.phase == "r1":
            return 0
    else:
        r1 = json.loads((out / "round1.json").read_text(encoding="utf-8"))
        if args.extra_r1 and args.extra_r1.exists():
            r1.update(json.loads(args.extra_r1.read_text(encoding="utf-8")))
            (out / "round1.json").write_text(json.dumps(r1, indent=2, ensure_ascii=False), encoding="utf-8")
        board_r1 = "\n\n".join(f"### {k}\n{v}" for k, v in r1.items())
        (out / "round1.md").write_text(f"# Round 1 — Blind Pass ({slug})\n\n{board_r1}\n", encoding="utf-8")

    # Round 2
    print(f"[BOARD] {slug} — Round 2 (open debate, {len(r1)} models on board)...", flush=True)
    r2: dict[str, str] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = {
            label: ex.submit(call_claude, key, ROUND2_PROMPT.format(round_num=2, benchmarks=BENCHMARKS, label=label, script=script_text, board_text=board_r1))
            for label, key in members
        }
        for label, fut in futs.items():
            r2[label] = fut.result()
    if args.extra_r2 and args.extra_r2.exists():
        r2.update(json.loads(args.extra_r2.read_text(encoding="utf-8")))
    (out / "round2.json").write_text(json.dumps(r2, indent=2, ensure_ascii=False), encoding="utf-8")
    board_r2 = "\n\n".join(f"### {k}\n{v}" for k, v in r2.items())
    verdicts_r2 = {k: extract_verdict(v) for k, v in r2.items()}
    consensus = next(iter(verdicts_r2.values())) if len(set(verdicts_r2.values())) == 1 and "UNKNOWN" not in verdicts_r2.values() else "SPLIT"
    (out / "round2.md").write_text(f"# Round 2 — Shared Board Debate ({slug})\n\n{board_r2}\n", encoding="utf-8")
    (out / "consensus.md").write_text(
        f"# Consensus Board — {slug} ({len(r2)} models)\n\n- **Consensus:** `{consensus}`\n- **Verdicts:** `{verdicts_r2}`\n\n{board_r2}\n",
        encoding="utf-8",
    )
    (out / "board.json").write_text(json.dumps({"slug": slug, "models": list(r2.keys()), "r1_verdicts": {k: extract_verdict(v) for k, v in r1.items()}, "final_verdicts": verdicts_r2, "consensus": consensus, "out_dir": str(out)}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[BOARD] DONE -> consensus={consensus} verdicts={verdicts_r2} saved={out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
