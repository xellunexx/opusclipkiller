"""`studio board`: one local page to watch the hound and the renders and to take part (choose, reject, ideas, upload).

Stdlib only. Binds 127.0.0.1, refuses foreign Host headers, and every POST needs the start-up token. Long work (a
hound run, a dig, an upload) runs in a thread of this process, one per slot, and stops with it on Ctrl+C.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlsplit

from . import contest, ending, hound_store
from .config import DATA, channel
from .ledger import Ledger

PAGE = Path(__file__).parent / "board" / "index.html"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
MEDIA_NAMES = {"vo.wav", "mix_master.wav", "contact_sheet.jpg", "craft_frame0.jpg"}
MEDIA_TYPES = {".mp4": "video/mp4", ".wav": "audio/wav", ".jpg": "image/jpeg", ".json": "application/json"}
MAX_BODY = 64 * 1024


def stable_token(path: Path) -> str:
    """The board's write token, kept in a local file so the link survives a restart and can be bookmarked (operator,
    2026-12-17: an open tab broke with "missing or wrong token" after every restart). A missing or broken file gets
    a fresh token."""
    try:
        tok = path.read_text(encoding="utf-8").strip()
    except OSError:
        tok = ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,}", tok):
        tok = secrets.token_urlsafe(18)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(tok + "\n", encoding="utf-8")
    return tok
CARD_ACTIONS = {"choose": "chosen", "reject": "rejected", "restore": "reserve"}


def _safe_name(s: str) -> bool:
    return bool(_NAME.match(s)) and ".." not in s


def _read_json(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class Board:
    def __init__(self, ledger: Ledger, *, renders_dir: Path, token: str, ch_name: str,
                 jobs: dict[str, Callable[..., Any]], scripts_dir: Path | None = None):
        self.ledger, self.renders_dir, self.token, self.ch_name, self.jobs = ledger, Path(renders_dir), token, ch_name, jobs
        self.scripts_dir = scripts_dir
        self.status: dict[str, Any] = {"running": False, "now": "idle"}
        self.upload_status: dict[str, Any] = {"running": False, "now": "idle"}
        self._lock = threading.Lock()
        self._busy: dict[str, bool] = {}
        contest.ensure(ledger)

    # ---- jobs ------------------------------------------------------------------------------------
    def start(self, name: str, *args: Any) -> dict:
        slot = "upload" if name in ("upload", "render") else "hound"  # one model job, one render-or-upload job
        with self._lock:
            if self._busy.get(slot):
                return {"started": False, "busy": slot}
            self._busy[slot] = True
        status = self.upload_status if slot == "upload" else self.status

        def work() -> None:
            try:
                status.update(running=True, job=name, started=time.time(), error=None)
                status["result"] = self.jobs[name](status, *args)
            except Exception as exc:  # shown on the page, and kept in the event log
                status["error"] = f"{type(exc).__name__}: {exc}"[:500]
                hound_store.event(self.ledger, "board", "error", name, reason=status["error"])
            finally:
                status.update(running=False, now="idle")
                with self._lock:
                    self._busy[slot] = False

        threading.Thread(target=work, name=f"board-{name}", daemon=True).start()
        return {"started": True}

    def _ending_scripts(self) -> Path:
        return Path(self.scripts_dir or DATA / "scripts") / self.ch_name

    def start_contest(self, card_id: str, idea: str, ending_choice: str = "") -> dict:
        """The contest row is written before the reply, so the page opens this contest (operator, 2026-12-17: the
        row used to be written inside the job, and the page opened the previous contest on the same card)."""
        with self._lock:
            if self._busy.get("hound"):
                return {"started": False, "busy": "hound"}
        if not card_id:  # no card picked: the chosen card first, then the best in the reserve
            card = hound_store.next_topic(self.ledger)
            if card is None:
                return {"started": False, "error": "no card chosen and none in the reserve"}
            card_id = card["card_id"]
        try:
            arm = ending.choose_arm(channel(self.ch_name), self._ending_scripts(), override=ending_choice or None)
            cid = contest.start(self.ledger, card_id=card_id, topic=None, ending_arm=arm,
                                ending_override=bool(ending_choice))
        except contest.ContestError as exc:
            return {"started": False, "error": str(exc)}
        out = self.start("contest", card_id, idea, cid)
        if not out["started"]:  # another job took the slot in between: say so on the row, run nothing
            contest._save(self.ledger, cid, status="failed", payload={"note": f"not started: {out.get('busy')} busy"})
        return {**out, "contest_id": cid}

    # ---- reads -----------------------------------------------------------------------------------
    def _video_name(self, folder: Path) -> str | None:
        cp = _read_json(folder / "checkpoint.json") or {}
        name = ((cp.get("stages") or {}).get("mux_done") or {}).get("video")
        if name and (folder / name).is_file():
            return name
        mp4s = [p.name for p in folder.glob("*.mp4") if not p.name.startswith(("seg_", "video_noaudio"))]
        return sorted(mp4s)[0] if mp4s else None

    def _qc_rows(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        with self.ledger.connect() as con:
            q = f"SELECT render_id, status, qc_json FROM renders WHERE render_id IN ({','.join('?' * len(ids))})"
            return {r["render_id"]: {"status": r["status"], "qc": json.loads(r["qc_json"])} for r in con.execute(q, ids)}

    def renders(self, limit: int = 40) -> list[dict]:
        if not self.renders_dir.is_dir():
            return []
        dirs = sorted((d for d in self.renders_dir.iterdir() if d.is_dir() and _safe_name(d.name)),
                      key=lambda d: d.stat().st_mtime, reverse=True)[:limit]
        rows = self._qc_rows([d.name for d in dirs])
        return [{"id": d.name, "title": (_read_json(d / "script.json") or {}).get("title") or d.name,
                 "video": self._video_name(d), "status": (rows.get(d.name) or {}).get("status", "not in ledger"),
                 "mtime": d.stat().st_mtime} for d in dirs]

    def render_detail(self, rid: str) -> dict | None:
        folder = self.renders_dir / rid
        if not _safe_name(rid) or not folder.is_dir():
            return None
        receipt = _read_json(folder / "receipt.json") or {}
        for a in receipt.get("audio_inputs") or []:
            a.pop("path", None)
        shots = _read_json(folder / "shots.json")
        desc = folder / "youtube_description.txt"
        return {
            "id": rid, "video": self._video_name(folder), "script": _read_json(folder / "script.json"),
            "hook_audit": _read_json(folder / "hook_audit.json"),
            "shots": shots.get("shots", shots) if isinstance(shots, dict) else shots,
            "receipt": {k: receipt.get(k) for k in ("audio_len", "audio_inputs", "craft", "look", "voice_audit", "loudness", "voice")},
            "ledger": self._qc_rows([rid]).get(rid), "checkpoint": _read_json(folder / "checkpoint.json"),
            "description": desc.read_text(encoding="utf-8") if desc.is_file() else None,
            "has_contact_sheet": (folder / "contact_sheet.jpg").is_file(),
            "decisions": [d for d in hound_store.decisions(self.ledger, 200) if d["target_id"] == rid],
        }

    def media_path(self, rid: str, name: str) -> Path | None:
        if not (_safe_name(rid) and _safe_name(name)):
            return None
        if not (name in MEDIA_NAMES or name.endswith((".mp4", ".json"))):
            return None
        p = (self.renders_dir / rid / name).resolve()
        try:
            p.relative_to(self.renders_dir.resolve())
        except ValueError:
            return None
        return p if p.is_file() else None

    def state(self) -> dict:
        return {"hound": {k: v for k, v in self.status.items()}, "upload": dict(self.upload_status),
                "events": hound_store.recent_events(self.ledger, 40), "cards": hound_store.cards(self.ledger),
                "renders": self.renders(), "decisions": hound_store.decisions(self.ledger, 30), "channel": self.ch_name,
                "contests": self.contest_list(), "ending_experiment": self.ending_experiment()}

    def contest_list(self) -> list[dict]:
        """The last contests, each named by its card's one-line angle (the topic key alone did not say which ran)."""
        out = []
        for c in contest.contests(self.ledger, 15):
            card = hound_store.get_card(self.ledger, c["card_id"]) if c.get("card_id") else None
            out.append({**c, "title": ((card or {}).get("angle") or c.get("topic") or "").strip()})
        return out

    def ending_experiment(self) -> dict:
        ch = channel(self.ch_name)
        return {"on": ending.choose_arm(ch, self._ending_scripts()) is not None,
                **ending.counts(ch, self._ending_scripts())}

    def contest_detail(self, cid: str) -> dict | None:
        try:
            c = contest.load(self.ledger, cid)
        except contest.ContestError:
            return None
        folder = Path(c.get("folder") or "")
        scripts = {}
        for letter, pair in c["letters"].items():
            cur = _read_json(folder / f"{pair}-current.json") or {}
            scripts[letter] = {"pair": pair, "doc": cur.get("doc"), "blocking": cur.get("blocking", []),
                               "advice": cur.get("advice", []), "warnings": cur.get("warnings", []),
                               "facts_checked": (cur.get("fact_check") or {}).get("ran", False),
                               "seam": cur.get("seam"),
                               "version": cur.get("version", 0)}
        ballots = [b for b in (_read_json(f) for f in sorted(folder.glob("ballot-*.json"))) if b] if folder.is_dir() else []
        brief = (folder / "brief.md").read_text(encoding="utf-8") if (folder / "brief.md").is_file() else ""
        return {**c, "scripts": scripts, "ballots": ballots, "lead": _read_json(folder / "lead.json"), "brief": brief}

    # ---- writes ----------------------------------------------------------------------------------
    def card_action(self, cid: str, body: dict) -> tuple[int, dict]:
        action, note = str(body.get("action") or ""), str(body.get("note") or "")[:2000]
        if hound_store.get_card(self.ledger, cid) is None:
            return 404, {"error": "no such card"}
        if action == "note":
            hound_store.decide(self.ledger, "card", cid, "note", note)
            return 200, {"ok": True}
        if action == "dig":
            return 200, self.start("dig", cid)
        if action not in CARD_ACTIONS:
            return 400, {"error": f"unknown action {action!r}"}
        hound_store.set_status(self.ledger, cid, CARD_ACTIONS[action], note)
        out: dict[str, Any] = {"ok": True}
        if action == "choose":
            out["dig"] = self.start("dig", cid)  # a chosen card gets the hound's full attention
        return 200, out

    def contest_action(self, cid: str, body: dict) -> tuple[int, dict]:
        action = str(body.get("action") or "")
        try:
            c = contest.load(self.ledger, cid)
        except contest.ContestError:
            return 404, {"error": "no such contest"}
        if action == "stop":
            if contest.request_stop(self.ledger, cid):
                return 200, {"stopping": True}
            return 409, {"error": f"contest is {c['status']}, not running"}
        if c["status"] != "awaiting_operator":
            return 409, {"error": f"contest is {c['status']}, not waiting for you"}
        if action == "send_back":  # a model call: runs in the model slot
            return 200, self.start("contest_act", cid, body)
        try:
            beat = int(body["beat"]) if body.get("beat") not in (None, "") else None
            out = contest.act(self.ledger, None, cid, action, letter=body.get("letter"), beat=beat,
                              text=str(body.get("text") or "")[:2000], note=str(body.get("note") or "")[:2000],
                              ch_name=self.ch_name, scripts_dir=self.scripts_dir)
        except (contest.ContestError, ValueError) as exc:
            return 409, {"error": str(exc)[:500]}
        if action == "accept":
            out["render"] = self.start("render", cid)
        return 200, out

    def render_action(self, rid: str, body: dict) -> tuple[int, dict]:
        action, note = str(body.get("action") or ""), str(body.get("note") or "")[:2000]
        if self.render_detail(rid) is None:
            return 404, {"error": "no such render"}
        if action not in ("approve_upload", "reject", "note"):
            return 400, {"error": f"unknown action {action!r}"}
        hound_store.decide(self.ledger, "render", rid, action, note)
        if action == "approve_upload":
            return 200, self.start("upload", rid)
        return 200, {"ok": True}


def make_server(port: int, board: Board) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "studio-board"

        def log_message(self, *a: Any) -> None:  # quiet console; the page is the log
            pass

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            return host in ("127.0.0.1", "localhost", "::1")

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code: int, obj: Any) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

        def _parts(self) -> list[str]:
            return [unquote(p) for p in urlsplit(self.path).path.split("/") if p]

        def do_GET(self) -> None:
            if not self._host_ok():
                return self._json(403, {"error": "foreign host"})
            parts = self._parts()
            if not parts:
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if parts == ["api", "state"]:
                return self._json(200, board.state())
            if len(parts) == 3 and parts[:2] == ["api", "render"]:
                d = board.render_detail(parts[2])
                return self._json(200, d) if d else self._json(404, {"error": "no such render"})
            if len(parts) == 3 and parts[:2] == ["api", "contest"]:
                d = board.contest_detail(parts[2])
                return self._json(200, d) if d else self._json(404, {"error": "no such contest"})
            if len(parts) == 3 and parts[0] == "media":
                p = board.media_path(parts[1], parts[2])
                return self._file(p) if p else self._json(404, {"error": "not served"})
            return self._json(404, {"error": "not found"})

        do_HEAD = do_GET

        def _file(self, p: Path) -> None:
            size = p.stat().st_size
            ctype = MEDIA_TYPES.get(p.suffix.lower(), "application/octet-stream")
            m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
            start, end, code = 0, size - 1, 200
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start, end = int(m.group(1)), min(int(m.group(2) or size - 1), size - 1)
                else:
                    start = max(0, size - int(m.group(2)))
                if start > end:
                    return self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
                code = 206
            length = end - start + 1
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            with p.open("rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (ConnectionError, OSError):  # the player seeks and drops connections; that is normal
                        return
                    left -= len(chunk)

        def do_POST(self) -> None:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                self.close_connection = True
                return self._json(413, {"error": "body too large"})
            raw = self.rfile.read(n)  # read before any refusal: an unread body makes Windows reset the connection
            if not self._host_ok() or self.headers.get("X-Board-Token") != board.token:
                return self._json(403, {"error": "missing or wrong token"})
            try:
                body = json.loads(raw or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self._json(400, {"error": "body must be a JSON object"})
            parts = self._parts()
            if parts == ["api", "hound", "run"]:
                return self._json(200, board.start("hound"))
            if parts == ["api", "idea"]:
                text = str(body.get("text") or "").strip()[:2000]
                return self._json(200, board.start("idea", text)) if text else self._json(400, {"error": "empty idea"})
            if parts == ["api", "contest", "start"]:
                card_id, choice = str(body.get("card_id") or ""), str(body.get("ending") or "")
                if choice and choice not in ending.ARMS:
                    return self._json(400, {"error": f"unknown ending {choice!r}: use loop, closed or nothing"})
                return self._json(200, board.start_contest(card_id, str(body.get("idea") or "")[:4000], choice))
            if len(parts) == 3 and parts[:2] == ["api", "contest"]:
                return self._json(*board.contest_action(parts[2], body))
            if len(parts) == 3 and parts[:2] == ["api", "card"]:
                return self._json(*board.card_action(parts[2], body))
            if len(parts) == 3 and parts[:2] == ["api", "render"]:
                return self._json(*board.render_action(parts[2], body))
            return self._json(404, {"error": "not found"})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
