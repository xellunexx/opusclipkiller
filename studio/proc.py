"""Long board work (a render) as its own process: a log the page can read, progress parsed from it, and a stop that
takes the whole process tree (the render starts node/ffmpeg children). The board used to run a render inside its own
process, so its `[n/5]` and `frame n/N` lines were lost and nothing could stop it (operator, 2026-12-18)."""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

_STAGE = re.compile(r"\[(\d+)/(\d+)\]\s*([^\r\n]*)")
_FRAME = re.compile(r"frame\s+(\d+)\s*/\s*(\d+)")


def progress(text: str) -> dict:
    """The newest stage line and frame counter in a render log, e.g. {"stage": 2, "of": 5, "label": "pictures",
    "frame": 300, "frames": 4200}; {} when the log has neither yet."""
    out: dict[str, Any] = {}
    stages = _STAGE.findall(text)
    if stages:
        n, of, label = stages[-1]
        out.update(stage=int(n), of=int(of), label=label.strip()[:120])
    frames = _FRAME.findall(text[text.rfind(f"[{out['stage']}/") if out else 0:])  # only frames of the current stage
    if frames:
        out.update(frame=int(frames[-1][0]), frames=int(frames[-1][1]))
    return out


def tail(path: Path, nbytes: int = 4000) -> str:
    try:
        with path.open("rb") as f:
            f.seek(max(0, path.stat().st_size - nbytes))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def spawn(cmd: list[str], *, cwd: Path, log_base: Path) -> subprocess.Popen:
    """Starts `cmd` with stdout to `<log_base>.out` and stderr to `<log_base>.err`, in its own process group so
    `kill_tree` can take its children too."""
    log_base.parent.mkdir(parents=True, exist_ok=True)
    out = open(log_base.with_suffix(".out"), "wb")
    err = open(log_base.with_suffix(".err"), "wb")
    kw: dict[str, Any] = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    try:
        return subprocess.Popen(cmd, cwd=str(cwd), stdout=out, stderr=err, stdin=subprocess.DEVNULL, **kw)
    finally:  # the child holds its own handles
        out.close()
        err.close()


def kill_tree(pid: int) -> bool:
    """Stops a process and every child it started. True when the stop command ran."""
    try:
        if os.name == "nt":
            r = subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True, timeout=30)
            return r.returncode == 0
        os.killpg(os.getpgid(int(pid)), signal.SIGTERM)
        return True
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


def follow(p: subprocess.Popen, err_log: Path, status: dict, *, poll: float = 1.0,
           should_stop: Callable[[], bool] = lambda: False) -> int:
    """Waits for `p`, copying its progress into `status` (for the page) every `poll` seconds. Returns the exit code."""
    while p.poll() is None:
        if should_stop():
            kill_tree(p.pid)
        prog = progress(tail(err_log, 20000))
        if prog:
            status["progress"] = prog
            frame = f" · кадър {prog['frame']}/{prog['frames']}" if "frame" in prog else ""
            status["now"] = f"рендер {prog.get('stage', '?')}/{prog.get('of', '?')} {prog.get('label', '')}{frame}"
        time.sleep(poll)
    return p.returncode


def python_cmd(*args: str) -> list[str]:
    return [sys.executable, "-X", "utf8", "-m", "studio", *args]
