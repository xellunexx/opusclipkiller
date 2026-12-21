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

from datetime import datetime, timedelta, timezone

from . import ask_studio, contest, ending, hound, hound_store, proc, push_check
from .config import DATA, channel
from .ledger import Ledger

PAGE = Path(__file__).parent / "board" / "index.html"
ROOM_PAGE = Path(__file__).parent / "board" / "room.html"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
MEDIA_NAMES = {"vo.wav", "mix_master.wav", "contact_sheet.jpg", "craft_frame0.jpg", "thumbnail.jpg", "hook_xray.html"}
MEDIA_TYPES = {".mp4": "video/mp4", ".wav": "audio/wav", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".png": "image/png", ".json": "application/json", ".html": "text/html; charset=utf-8"}
MAX_BODY = 64 * 1024
QUOTA_PER_DAY = 10_000  # shortcut: Google's default project quota; a raised limit needs a channels.yaml field
NOISE_KINDS = ("later",)  # half the event log; the page can still ask for them
UPLOAD_SLOT_JOBS = ("upload", "render", "drawn", "thumb", "verify", "telemetry", "metadata")  # jobs that touch the video or the channel, never the model
OPERATOR_LIMITS = {"title": 100, "description": 4500, "ask": 300}


def _force(body: dict) -> bool:
    """Skip the posting rhythm (daily cap, min gap) only for a video that stays private with no publish time, the
    same rule as `studio publish --hold --force`: the rhythm guards what goes public, and this never does by itself."""
    return bool(body.get("force")) and bool(body.get("hold"))


def operator_fields(body: dict) -> dict[str, str]:
    """The upload form's own title / description / question, only those the page sent, cut to YouTube's sizes."""
    return {k: str(body[k])[:n] for k, n in OPERATOR_LIMITS.items() if isinstance(body.get(k), str)}
STALE_DAYS, OLD_DAYS = 14, 60
ITEM_KINDS = ("hook", "title", "beat", "method")


def _mtime(p: Path) -> str | None:
    try:
        return datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return None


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


def _topic_of(render_id: str) -> str:
    """A render folder is `<channel>-<topic>-<UTC stamp>`: every version of one Short shares the part before the stamp."""
    return re.sub(r"-\d{8}T\d{6}Z$", "", render_id)


def _read_json(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class Board:
    def __init__(self, ledger: Ledger, *, renders_dir: Path, token: str, ch_name: str,
                 jobs: dict[str, Callable[..., Any]], scripts_dir: Path | None = None, ch: Any = None):
        self.ledger, self.renders_dir, self.token, self.ch_name, self.jobs = ledger, Path(renders_dir), token, ch_name, jobs
        self.ch = ch  # the channel's settings (config.Channel); the upload preview needs them
        self.scripts_dir = scripts_dir
        self.status: dict[str, Any] = {"running": False, "now": "idle"}
        self.upload_status: dict[str, Any] = {"running": False, "now": "idle"}
        self._lock = threading.Lock()
        self._busy: dict[str, bool] = {}
        self._last: dict[str, tuple[str, tuple]] = {}
        self.jobs.setdefault("contest_accept", self._accept_then_render)
        contest.ensure(ledger)

    # ---- jobs ------------------------------------------------------------------------------------
    def start(self, name: str, *args: Any) -> dict:
        slot = "upload" if name in UPLOAD_SLOT_JOBS else "hound"  # one model job, one render-or-upload job
        with self._lock:
            if self._busy.get(slot):
                return {"started": False, "busy": slot}
            self._busy[slot] = True
            self._last[slot] = (name, args)  # "Опитай пак" runs exactly this again (operator 2026-12-19)
        status = self.upload_status if slot == "upload" else self.status

        def work() -> None:
            try:
                for k in ("pid", "log", "progress", "stopped", "result"):  # nothing carried over from the last job
                    status.pop(k, None)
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
        title = {d.name: (_read_json(d / "script.json") or {}).get("title") for d in dirs}
        key = lambda d: (title[d.name] or "").strip().lower() or _topic_of(d.name)  # what the operator sees
        passed = lambda d: (rows.get(d.name) or {}).get("status") == "QC_PASSED"
        best: dict[str, Path] = {}  # one row per Short (operator 2026-12-18): the newest version that passed, else the newest
        for d in dirs:
            if key(d) not in best or (passed(d) and not passed(best[key(d)])):
                best[key(d)] = d
        return [{"id": d.name, "title": title[d.name] or d.name,
                 "video": self._video_name(d), "status": (rows.get(d.name) or {}).get("status", "not in ledger"),
                 "mtime": d.stat().st_mtime} for d in dirs if best[key(d)] is d]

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
            "has_thumbnail": (folder / "thumbnail.jpg").is_file(), "has_xray": (folder / "hook_xray.html").is_file(),
            "decisions": [d for d in hound_store.decisions(self.ledger, 200) if d["target_id"] == rid],
            "path": receipt.get("path") or "shorts", "upload": self._upload_row(rid),
        }

    def _upload_row(self, rid: str) -> dict | None:
        with self.ledger.connect() as con:
            row = con.execute("SELECT status, video_id, published_at FROM uploads WHERE render_id=? "
                              "AND status<>'RELEASED_BEFORE_UPLOAD' ORDER BY claimed_at DESC LIMIT 1", (rid,)).fetchone()
        return dict(row) if row else None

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
        cards = self.cards()
        renders = self.renders()
        contests = self.contest_list()
        return {"hound": {**self.status, "can_retry": self._can_retry("hound")},
                "upload": {**self.upload_status, "can_retry": self._can_retry("upload")},
                "events": hound_store.recent_events(self.ledger, 60, skip_kinds=NOISE_KINDS), "cards": cards,
                "renders": renders, "decisions": hound_store.decisions(self.ledger, 30), "channel": self.ch_name,
                "contests": contests, "ending_experiment": self.ending_experiment(),
                "inbox": self.inbox(cards, contests, renders), "quota": self.quota()}

    # ---- the operator's view ---------------------------------------------------------------------
    def cards(self) -> dict[str, list[dict]]:
        """The hound's cards, each with its age (from the feed's date; the page never showed it, and stories from
        1998 came through) and its path so far: contest → render → upload."""
        now = datetime.now(timezone.utc)
        with self.ledger.connect() as con:
            cons = {r["card_id"]: dict(r) for r in con.execute(
                "SELECT card_id, contest_id, status, render_id, ts FROM contests WHERE card_id IS NOT NULL ORDER BY ts")}
            ups = {r["render_id"]: dict(r) for r in con.execute("SELECT render_id, status, video_id FROM uploads")}
        out = hound_store.cards(self.ledger)
        for group in out.values():
            for c in group:
                d = hound.parse_published(c.get("published"))
                c["published_iso"] = d.isoformat() if d else None
                c["age_days"] = round((now - d).total_seconds() / 86400, 1) if d else None
                c["freshness"] = ("unknown" if d is None else "fresh" if c["age_days"] <= STALE_DAYS
                                  else "stale" if c["age_days"] <= OLD_DAYS else "old")
                k = cons.get(c["card_id"])
                up = ups.get((k or {}).get("render_id") or "")
                c["journey"] = {"contest": k and {"id": k["contest_id"], "status": k["status"]},
                                "render": (k or {}).get("render_id"), "upload": up and {"status": up["status"], "video_id": up["video_id"]}}
        return out

    def inbox(self, cards: dict, contests: list[dict], renders: list[dict]) -> list[dict]:
        """What waits for the operator's click, in the order of the work."""
        items: list[dict] = []
        for c in cards.get("chosen", []):
            if not (c.get("journey") or {}).get("contest"):
                items.append({"step": "topics", "kind": "card", "id": c["card_id"], "text": c.get("angle") or c.get("topic"),
                              "what": "избрана тема чака конкурс"})
        for c in contests:
            if c["status"] == "awaiting_operator":
                items.append({"step": "room", "kind": "contest", "id": c["contest_id"], "text": c.get("title") or c.get("topic"),
                              "what": "сценариите чакат твоя избор"})
        decided = {d["target_id"] for d in hound_store.decisions(self.ledger, 500) if d["target_kind"] == "render"}
        with self.ledger.connect() as con:  # a topic with any upload (held or public) waits for nothing more
            uploaded = {r["render_id"] for r in con.execute("SELECT render_id FROM uploads")}
            done = {r[0] for r in con.execute("SELECT r.topic_key FROM uploads u JOIN renders r ON r.render_id=u.render_id "
                                              "WHERE u.status != 'RELEASED_BEFORE_UPLOAD'")}
            topic = dict(con.execute("SELECT render_id, topic_key FROM renders").fetchall())
        for r in renders:
            if (r["status"] == "QC_PASSED" and r["id"] not in uploaded and r["id"] not in decided
                    and topic.get(r["id"]) not in done):
                items.append({"step": "render", "kind": "render", "id": r["id"], "text": r["title"],
                              "what": "мина проверките, чака преглед и качване"})
        return items

    def quota(self) -> dict:
        """YouTube API units logged today on this channel. Google's day starts at midnight Pacific time."""
        from zoneinfo import ZoneInfo

        pt = ZoneInfo("America/Los_Angeles")
        start = datetime.now(pt).replace(hour=0, minute=0, second=0, microsecond=0)
        with self.ledger.connect() as con:
            used = con.execute("SELECT COALESCE(SUM(units),0) FROM api_calls WHERE channel=? AND called_at>=?",
                               (self.ch_name, start.astimezone(timezone.utc).isoformat())).fetchone()[0]
        return {"used": int(used), "limit": QUOTA_PER_DAY, "left": QUOTA_PER_DAY - int(used),
                "resets_at": (start + timedelta(days=1)).astimezone(timezone.utc).isoformat()}

    def stats(self) -> dict:
        """The Statistics tab: the channel's pulled telemetry, read from the ledger (nothing is fetched here; the
        'Дърпай сега' job pulls). Joins what the project already computes, one row per video: the latest numbers
        (telemetry snapshots), the diagnosis and its prescription (telemetry.diagnose_channel), the score
        (experiments.channel_report), the views over every pull, the deepest retention drops with the words and shot
        on screen, and where the views came from."""
        from . import experiments, telemetry
        from .drawn import rewards

        diag = telemetry.diagnose_channel(self.ch_name, self.ledger, limit=500)
        rep = experiments.channel_report(self.ledger, self.ch_name)
        scores = {v["video_id"]: v for v in rep.get("videos") or []}
        with self.ledger.connect() as con:
            snaps = [dict(r) for r in con.execute(
                "SELECT * FROM video_telemetry_snapshots WHERE channel=? ORDER BY pulled_at", (self.ch_name,))]
            titles = {r["video_id"]: r["title"] for r in con.execute(
                "SELECT video_id, title FROM channel_archive WHERE channel=?", (self.ch_name,))}
            ups = {r["video_id"]: dict(r) for r in con.execute(
                "SELECT u.video_id, u.render_id, u.uploaded_at, r.video_path, e.length_arm, e.hook_archetype "
                "FROM uploads u LEFT JOIN renders r ON r.render_id=u.render_id "
                "LEFT JOIN experiments e ON e.video_id=u.video_id WHERE u.channel=? AND u.video_id IS NOT NULL",
                (self.ch_name,))}
            last_pull = {r["video_id"]: r["p"] for r in con.execute(
                "SELECT video_id, MAX(pulled_at) p FROM video_retention_drops GROUP BY video_id")}
            drops: dict[str, list] = {}
            for r in con.execute("SELECT * FROM video_retention_drops WHERE delta<0 ORDER BY delta"):
                if r["pulled_at"] == last_pull.get(r["video_id"]) and len(drops.setdefault(r["video_id"], [])) < 5:
                    drops[r["video_id"]].append({k: r[k] for k in ("t_start_sec", "t_end_sec", "from_ratio", "to_ratio",
                                                                   "delta", "words_at_drop", "shot_index")})
        series: dict[str, list] = {}
        latest: dict[str, dict] = {}
        totals: dict[str, int] = {}
        with_traffic: dict[str, str] = {}  # analytics can lag a pull: keep the newest traffic a video had
        for s in snaps:
            v = s["views_data"] or 0
            series.setdefault(s["video_id"], []).append([s["pulled_at"], v])
            latest[s["video_id"]] = s
            if s.get("traffic_json") not in (None, "", "[]"):
                with_traffic[s["video_id"]] = s["traffic_json"]
            # a pull can miss some videos; each one counts with its last known views, so the total never dips
            totals[s["pulled_at"]] = sum((x["views_data"] or 0) for x in latest.values())
        dg = {v["video_id"]: v["diagnosis"] for v in diag.get("videos") or []}
        videos = []
        for vid, s in latest.items():
            up = ups.get(vid) or {}
            title = titles.get(vid)
            if not title and up.get("video_path"):
                title = (_read_json(Path(up["video_path"]).parent / "script.json") or {}).get("title")
            d = dg.get(vid) or {}
            try:
                traffic = sorted(json.loads(with_traffic.get(vid) or "[]"), key=lambda t: -(t.get("views") or 0))
            except ValueError:
                traffic = []
            videos.append({
                "video_id": vid, "title": title or vid, "privacy": s["privacy_status"], "pulled_at": s["pulled_at"],
                **{k: s[k] for k in ("views_data", "engaged_views", "stayed_rate_pct", "avd_sec", "avp_pct", "likes",
                                     "comments", "shares", "subs_gained", "subs_lost", "shorts_feed_views")},
                "score": (scores.get(vid) or {}).get("score"), "settled": (scores.get(vid) or {}).get("settled"),
                "diagnosis": {k: d.get(k) for k in ("code", "severity", "prescription", "do_not")},
                "series": series.get(vid, []), "drops": drops.get(vid, []),
                "traffic": [{"source": t.get("insightTrafficSourceType"), "views": t.get("views")} for t in traffic[:6]],
                "render_id": up.get("render_id"), "uploaded_at": up.get("uploaded_at"),
                "arm": up.get("length_arm"), "archetype": up.get("hook_archetype")})
        videos.sort(key=lambda v: v.get("uploaded_at") or v["pulled_at"], reverse=True)
        return {"channel": self.ch_name, "pulled_at": snaps[-1]["pulled_at"] if snaps else None,
                "pulls": len(totals), "baseline": diag.get("baseline"),
                "directives": diag.get("next_script_directives") or [], "next_arm": rep.get("next_arm"),
                "totals": sorted(totals.items()), "videos": videos,
                "push_check": push_check.check(self.ledger, self.ch_name),
                "rewards": rewards.for_channel(self.ledger, self.ch_name)}

    def stayed_post(self, body: dict) -> tuple[int, dict]:
        """The operator's Studio "Stayed to watch" % for one video (push_check)."""
        try:
            return 200, push_check.enter(self.ledger, self.ch_name, str(body.get("video_id") or ""), body.get("pct"))
        except push_check.Refused as e:
            return 400, {"error": str(e)}

    # ---- stopping --------------------------------------------------------------------------------
    def _can_retry(self, slot: str) -> bool:
        st = self.upload_status if slot == "upload" else self.status
        res = st.get("result")
        failed = bool(st.get("error")) or (isinstance(res, dict) and res.get("ok") is False and not res.get("stopped"))
        return slot in self._last and not st.get("running") and failed

    def retry(self, slot: str) -> tuple[int, dict]:
        """The last job of a slot, again, when it failed (operator 2026-12-19: "i should be able to retrigger")."""
        if not self._can_retry(slot):
            return 409, {"error": "няма паднала работа за повтаряне в този слот"}
        name, args = self._last[slot]
        hound_store.decide(self.ledger, "job", name, "retry", "")
        return 200, self.start(name, *args)

    def stop(self, slot: str) -> tuple[int, dict]:
        """Stops the process a job started (a render). A model job in the hound slot has no process to stop."""
        status = self.upload_status if slot == "upload" else self.status
        if not status.get("running"):
            return 409, {"error": "нищо не тече в този слот"}
        pid = status.get("pid")
        if not pid:
            return 409, {"error": "тази работа не е отделен процес и не може да се спре оттук"}
        status["stopped"] = True
        hound_store.decide(self.ledger, "job", str(status.get("job") or slot), "stop", f"pid {pid}")
        return 200, {"stopping": proc.kill_tree(int(pid))}

    def shutdown(self) -> None:
        """Called when the board stops: a render it started must not outlive it."""
        for status in (self.status, self.upload_status):
            if status.get("running") and status.get("pid"):
                status["stopped"] = True
                proc.kill_tree(int(status["pid"]))

    def contest_list(self) -> list[dict]:
        """The last contests, each named by its card's one-line angle (the topic key alone did not say which ran)."""
        out, seen = [], {}
        for c in contest.contests(self.ledger, 30):
            k = c.get("topic") or c["contest_id"]  # one row per topic: the one waiting for you, else the newest
            if k in seen and not (c["status"] == "awaiting_operator" and out[seen[k]]["status"] != "awaiting_operator"):
                continue
            card = hound_store.get_card(self.ledger, c["card_id"]) if c.get("card_id") else None
            row = {**c, "title": ((card or {}).get("angle") or c.get("topic") or "").strip()}
            if k in seen:
                out[seen[k]] = row
            else:
                seen[k] = len(out)
                out.append(row)
        return out[:15]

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
            draft = (_read_json(folder / f"{pair}-draft.json") or {}).get("doc") or {}
            scripts[letter] = {"pair": pair, "doc": cur.get("doc"), "blocking": cur.get("blocking", []),
                               "problems": list(dict.fromkeys(map(contest.plain, cur.get("blocking", [])))),
                               "advice": cur.get("advice", []), "warnings": cur.get("warnings", []),
                               "facts_checked": (cur.get("fact_check") or {}).get("ran", False),
                               "seam": cur.get("seam"),
                               "version": cur.get("version", 0),
                               # how the hook came to be: the brief's slot, the first draft, the attack, the methods
                               "slot": cur.get("slot"), "attacks": cur.get("attacks") or [], "repaired": cur.get("repaired"),
                               "draft_hook": draft.get("hook_text"), "drafted_at": _mtime(folder / f"{pair}-draft.json"),
                               "checked_at": _mtime(folder / f"{pair}-current.json"),
                               "craft": cur.get("craft") if isinstance(cur.get("craft"), dict) else None}
        ballots = [b for b in (_read_json(f) for f in sorted(folder.glob("ballot-*.json"))) if b] if folder.is_dir() else []
        brief = (folder / "brief.md").read_text(encoding="utf-8") if (folder / "brief.md").is_file() else ""
        pairs = {p: {**v, "reason": "; ".join(dict.fromkeys(contest.plain(x) for x in str(v.get("reason") or "").split("; ") if x))}
                 for p, v in (c.get("pairs") or {}).items()}  # the operator reads plain words, not codes (2026-12-18)
        return {**c, "pairs": pairs, "scripts": scripts, "ballots": ballots, "lead": _read_json(folder / "lead.json"), "brief": brief,
                "items": self.item_verdicts(cid)}

    # ---- the operator's verdict on one part of a script: a hook, the title, a line, a retention method -------------
    def item_verdicts(self, cid: str) -> dict[str, dict]:
        """The latest verdict per item, keyed `<letter>:<kind>:<key>`."""
        out: dict[str, dict] = {}
        for d in reversed(hound_store.decisions(self.ledger, 2000)):  # oldest first, so the newest wins
            if d["target_kind"] == "contest_item" and d["target_id"].startswith(cid + ":"):
                key = d["target_id"][len(cid) + 1:]
                if d["action"] == "clear":
                    out.pop(key, None)
                else:
                    out[key] = {"verdict": d["action"], "note": d["note"], "ts": d["ts"]}
        return out

    def item_action(self, cid: str, body: dict) -> tuple[int, dict]:
        try:
            c = contest.load(self.ledger, cid)
        except contest.ContestError:
            return 404, {"error": "no such contest"}
        letter, kind, key = str(body.get("letter") or ""), str(body.get("kind") or ""), str(body.get("key") or "")
        verdict = str(body.get("verdict") or "")
        if letter not in c["letters"] or kind not in ITEM_KINDS or verdict not in ("take", "drop", "clear") or not key or len(key) > 80:
            return 400, {"error": "needs letter (one of the contest's), kind (hook|title|beat|method), key, verdict (take|drop|clear)"}
        hound_store.decide(self.ledger, "contest_item", f"{cid}:{letter}:{kind}:{key}", verdict, str(body.get("note") or "")[:1000])
        return 200, {"ok": True, "items": self.item_verdicts(cid)}

    def verdict_note(self, cid: str, letter: str) -> str:
        """What the operator kept and rejected in one script, as lines for the writers when it is sent back."""
        mine = {k.split(":", 1)[1]: v for k, v in self.item_verdicts(cid).items() if k.startswith(letter + ":")}
        out = []
        for verdict, head in (("drop", "The operator rejected these; replace them:"), ("take", "The operator wants these kept as they are:")):
            lines = [f"- {k.replace(':', ' ')}{': ' + v['note'] if v['note'] else ''}" for k, v in mine.items() if v["verdict"] == verdict]
            if lines:
                out.append(head + "\n" + "\n".join(lines))
        return "\n\n".join(out)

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

    @staticmethod
    def _refused(c: dict, letter: str) -> bool:
        pair = (c.get("letters") or {}).get(letter.upper())
        cur = _read_json(Path(c.get("folder") or "") / f"{pair}-current.json") if pair else None
        return bool((cur or {}).get("blocking"))

    def _accept_then_render(self, status: dict, cid: str, body: dict) -> dict:
        out = self.jobs["contest_act"](status, cid, body)  # raises in plain words when the repair fails
        out["render"] = self.start("render", cid)
        return out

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
            dropped = self.verdict_note(cid, str(body.get("letter") or ""))
            if dropped:  # the operator's ✓ and ✗ marks travel with the note
                body = {**body, "note": "\n\n".join(x for x in (str(body.get("note") or ""), dropped) if x)}
            return 200, self.start("contest_act", cid, body)
        if action == "accept_all" or (action == "accept" and self._refused(c, str(body.get("letter") or ""))):
            return 200, self.start("contest_accept", cid, body)  # its repair is a model call: the model slot, then render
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
        surfaces = operator_fields(body)
        if action == "approve_upload" and surfaces:  # what the operator changed is in the decision log too
            note = (note + " " + json.dumps(surfaces, ensure_ascii=False)).strip()[:2000]
        hound_store.decide(self.ledger, "render", rid, action, note)
        if action == "approve_upload":
            return 200, self.start("upload", rid, surfaces or None, bool(body.get("hold")), _force(body))
        return 200, {"ok": True}

    def upload_preview(self, rid: str, body: dict) -> tuple[int, dict]:
        """What 'Качи' would send and every gate it would meet (publish.preview): nothing sent, nothing written."""
        if self.render_detail(rid) is None:
            return 404, {"error": "no such render"}
        if self.ch is None:
            return 503, {"error": "the board was started without the channel's settings"}
        from . import publish
        return 200, publish.preview(self.ch_name, self.ch, self.ledger, rid, surfaces=operator_fields(body) or None,
                                    hold=bool(body.get("hold")), force=_force(body))

    def thumbnail_action(self, rid: str, body: dict) -> tuple[int, dict]:
        if self.render_detail(rid) is None:
            return 404, {"error": "no such render"}
        try:
            at = max(0.0, float(body.get("at") or 0))
        except (TypeError, ValueError):
            return 400, {"error": "at must be a number of seconds"}
        return 200, self.start("thumb", rid, str(body.get("text") or "").strip()[:80], at)

    # ---- Ask Studio: the operator's notes per video and what each one becomes ----
    def askstudio(self) -> dict:
        vids = [{k: v[k] for k in ("video_id", "title", "privacy", "views_data")} for v in self.stats()["videos"]]
        for v in vids:
            v.update(live=ask_studio.live_text(self.ledger, self.ch_name, v["video_id"]))
        return {"videos": vids, "notes": ask_studio.notes(self.ledger, self.ch_name), "fix_units": ask_studio.FIX_UNITS}

    def askstudio_post(self, rest: list[str], body: dict) -> tuple[int, dict]:
        try:
            if not rest:
                return 200, {"id": ask_studio.add(self.ledger, self.ch_name, str(body.get("video_id") or ""),
                                                  str(body.get("text") or ""))}
            nid = int(rest[0])
            if len(rest) == 1:
                return 200, ask_studio.decide(self.ledger, self.ch_name, nid, str(body.get("action") or ""))
            n = ask_studio.get(self.ledger, self.ch_name, nid)
            title, desc = str(body.get("title") or ""), str(body.get("description") or "")
            if rest[1] == "check":
                return 200, {"problems": ask_studio.check_fix(self.ledger, self.ch_name, n["video_id"], title, desc)}
            if rest[1] == "fix":
                if self.ch is None:
                    return 503, {"error": "the board runs without a channel"}
                return 200, self.start("metadata", nid, title, desc)
        except ask_studio.Refused as e:
            return 400, {"error": str(e)}
        except ValueError:
            return 400, {"error": "note id must be a number"}
        return 404, {"error": "not found"}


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
                html = PAGE.read_text(encoding="utf-8")
                inj = f"<script>window.__BOARD_TOKEN__={json.dumps(board.token)};</script>"
                html = html.replace("</head>", inj + "</head>", 1) if "</head>" in html else inj + html
                return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            if len(parts) == 2 and parts[0] == "room" and _safe_name(parts[1]):
                html = ROOM_PAGE.read_text(encoding="utf-8")
                inj = f"<script>window.__BOARD_TOKEN__={json.dumps(board.token)};</script>"
                html = html.replace("</head>", inj + "</head>", 1) if "</head>" in html else inj + html
                return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            if len(parts) == 3 and parts[:2] == ["api", "room"] and _safe_name(parts[2]):
                rdir = DATA / "rooms" / parts[2]
                st = _read_json(rdir / "state.json")
                if not st:
                    return self._json(200, {"card_id": parts[2], "status": "waiting", "title": parts[2],
                                            "phase": "Стаята чака старт", "agents": [], "rounds": [],
                                            "assets": [], "plan": [], "events": []})
                evs: list[Any] = []
                evp = rdir / "events.jsonl"
                if evp.is_file():
                    for ln in evp.read_text(encoding="utf-8", errors="ignore").splitlines()[-80:]:
                        try:
                            evs.append(json.loads(ln))
                        except ValueError:
                            pass
                st["events"] = evs
                return self._json(200, st)
            if len(parts) == 3 and parts[0] == "room-asset" and _safe_name(parts[1]) and _safe_name(parts[2]):
                p = DATA / "rooms" / parts[1] / "assets" / parts[2]
                return self._file(p) if p.is_file() else self._json(404, {"error": "not served"})
            if parts == ["api", "state"]:
                return self._json(200, board.state())
            if parts == ["api", "stats"]:
                return self._json(200, board.stats())
            if parts == ["api", "askstudio"]:
                return self._json(200, board.askstudio())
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
            if p.suffix.lower() == ".html":  # a generated report: shown, never allowed to run script against the board
                self.send_header("Content-Security-Policy", "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'")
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
            if parts == ["api", "job", "stop"]:
                slot = str(body.get("slot") or "")
                if slot not in ("hound", "upload"):
                    return self._json(400, {"error": "slot must be hound or upload"})
                return self._json(*board.stop(slot))
            if parts == ["api", "job", "retry"]:
                slot = str(body.get("slot") or "")
                if slot not in ("hound", "upload"):
                    return self._json(400, {"error": "slot must be hound or upload"})
                return self._json(*board.retry(slot))
            if parts == ["api", "drawn"]:  # an idea straight to a film drawn in code (recipe, 2026-12-19)
                text = str(body.get("text") or "").strip()[:4000]
                return self._json(200, board.start("drawn", text)) if text else self._json(400, {"error": "empty idea"})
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
            if len(parts) == 4 and parts[:2] == ["api", "contest"] and parts[3] == "item":
                return self._json(*board.item_action(parts[2], body))
            if len(parts) == 3 and parts[:2] == ["api", "card"]:
                return self._json(*board.card_action(parts[2], body))
            if len(parts) == 3 and parts[:2] == ["api", "render"]:
                return self._json(*board.render_action(parts[2], body))
            if len(parts) == 4 and parts[:2] == ["api", "render"] and parts[3] == "preview":
                return self._json(*board.upload_preview(parts[2], body))
            if len(parts) == 4 and parts[:2] == ["api", "render"] and parts[3] == "thumbnail":
                return self._json(*board.thumbnail_action(parts[2], body))
            if parts == ["api", "channel", "verify"]:
                return self._json(200, board.start("verify"))
            if parts == ["api", "stats", "pull"]:
                return self._json(200, board.start("telemetry"))
            if parts == ["api", "stats", "stayed"]:
                return self._json(*board.stayed_post(body))
            if len(parts) == 4 and parts[:2] == ["api", "room"] and parts[3] == "rerender" and _safe_name(parts[2]):
                cid = parts[2]
                rdir = DATA / "rooms" / cid
                sp = rdir / "state.json"
                if not sp.is_file():
                    return self._json(404, {"error": "room not found"})
                raw_lines = body.get("lines")
                if not isinstance(raw_lines, list):
                    return self._json(400, {"error": "lines must be a list"})
                lines = [str(x).strip() for x in raw_lines if str(x).strip()]
                if not lines:
                    return self._json(400, {"error": "script cannot be empty"})
                note = str(body.get("note") or "").strip()[:500]
                st = _read_json(sp) or {}
                cs = st.setdefault("consolidated_script", {})
                cs["lines"] = lines
                cs["word_count"] = sum(len(l.split()) for l in lines)
                cs["version"] = "OPERATOR EDIT"
                if note:
                    ch = cs.setdefault("changes", [])
                    ch.append(f"Operator: {note}")
                now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ts_s = now_s[-8:]
                st["updated_at"] = now_s
                script_path = st.get("render_script")
                st["phase"] = "RERENDERING (OPERATOR EDIT)..." if script_path else "SCRIPT SAVED (NO AUTO-RENDERER)"
                sp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
                with (rdir / "events.jsonl").open("a", encoding="utf-8") as ef:
                    ef.write(json.dumps({"ts": ts_s, "who": "OPERATOR", "msg": f"Скриптът е редактиран ({cs['word_count']} думи)" + (f" · {note}" if note else "")}, ensure_ascii=False) + "\n")
                if script_path and Path(script_path).is_file():
                    def _run_rr() -> None:
                        try:
                            import subprocess as _sp, sys as _sys
                            if script_path.lower().endswith(".json"):
                                cmd = [_sys.executable, "-m", "studio.short", script_path]
                            else:
                                cmd = [_sys.executable, script_path]
                            p = _sp.run(cmd, cwd=str(Path(__file__).resolve().parent.parent), capture_output=True, text=True, timeout=300)
                            cur = _read_json(sp) or {}
                            t2 = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            cur["updated_at"] = t2
                            if p.returncode != 0:
                                cur["phase"] = "RERENDER FAILED"
                                err_tail = (p.stderr or p.stdout or "").strip()[-240:]
                                with (rdir / "events.jsonl").open("a", encoding="utf-8") as ef2:
                                    ef2.write(json.dumps({"ts": t2[-8:], "who": "RENDER", "msg": f"Грешка при ререндер: {err_tail}"}, ensure_ascii=False) + "\n")
                            sp.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
                        except Exception as exc:
                            with (rdir / "events.jsonl").open("a", encoding="utf-8") as ef2:
                                ef2.write(json.dumps({"ts": datetime.now().strftime("%H:%M:%S"), "who": "RENDER", "msg": f"Грешка: {exc}"}, ensure_ascii=False) + "\n")
                    threading.Thread(target=_run_rr, daemon=True).start()
                    return self._json(200, {"ok": True, "rerendering": True, "word_count": cs["word_count"]})
                return self._json(200, {"ok": True, "rerendering": False, "word_count": cs["word_count"]})
            if parts[:3] == ["api", "askstudio", "note"] and len(parts) <= 5:
                return self._json(*board.askstudio_post(parts[3:], body))
            return self._json(404, {"error": "not found"})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
