"""YouTube Data API access for one configured channel, behind the channel guard. No secret is ever printed."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Channel
from .ledger import Ledger
from .vault import SCOPES, Vault, project_number

WRITABLE_STATUS = ("privacyStatus", "license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids",
                   "containsSyntheticMedia")
WRITABLE_SNIPPET = ("title", "description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage")


class AuthMissing(RuntimeError):
    pass


class WrongChannel(RuntimeError):
    pass


class Unpinned(RuntimeError):
    pass


def load_credentials(vault: Vault):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    data = vault.load_json("youtube_token")
    if not data:
        raise AuthMissing(f"no youtube_token in {vault.auth_dir}")
    creds = Credentials.from_authorized_user_info(data, list(SCOPES))
    if not creds.valid:
        if not creds.refresh_token:
            raise AuthMissing("token invalid and no refresh token")
        creds.refresh(Request())
        vault.store_json("youtube_token", json.loads(creds.to_json()))
    return creds


def build_service(creds):
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def build_analytics_service(creds):
    from googleapiclient.discovery import build

    return build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)


def list_all_uploads(yt, channel_id: str) -> list[dict[str, Any]]:
    """Read-only: paginate a channel's uploads playlist and return full videos.list items."""
    ch_resp = yt.channels().list(part="contentDetails", id=channel_id).execute()
    ch_items = ch_resp.get("items") or []
    if not ch_items:
        return []
    uploads_pl = ((ch_items[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
    if not uploads_pl:
        return []

    video_ids: list[str] = []
    seen: set[str] = set()
    page_token: str | None = None
    while True:
        kwargs: dict[str, Any] = {
            "part": "contentDetails,snippet,status",
            "playlistId": uploads_pl,
            "maxResults": 50,
        }
        if page_token:
            kwargs["pageToken"] = page_token
        resp = yt.playlistItems().list(**kwargs).execute()
        for it in resp.get("items") or []:
            vid = (it.get("contentDetails") or {}).get("videoId") or (
                (it.get("snippet") or {}).get("resourceId") or {}
            ).get("videoId")
            if vid and vid not in seen:
                seen.add(vid)
                video_ids.append(vid)
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    by_id: dict[str, dict[str, Any]] = {}
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i:i + 50]
        vresp = yt.videos().list(
            part="id,snippet,contentDetails,statistics,status,topicDetails",
            id=",".join(chunk),
            maxResults=50,
        ).execute()
        for vit in vresp.get("items") or []:
            if vit.get("id"):
                by_id[vit["id"]] = vit
    return [by_id[vid] for vid in video_ids if vid in by_id]


class ChannelAPI:
    """One channel's API handle. Every write goes through verify() first."""

    def __init__(self, name: str, ch: Channel, ledger: Ledger, *, creds=None):
        self.name, self.ch, self.ledger = name, ch, ledger
        self.vault = Vault(ch.vault_path())
        self.creds = creds or load_credentials(self.vault)
        self.svc = build_service(self.creds)
        self.project = project_number(getattr(self.creds, "client_id", None))
        self.verified_id: str | None = None

    def _x(self, endpoint: str, units: int, request) -> dict[str, Any]:
        self.ledger.log_api(self.name, endpoint, units)
        return request.execute()

    def whoami(self) -> tuple[str, str]:
        res = self._x("channels.list", 1, self.svc.channels().list(part="id,snippet", mine=True))
        items = res.get("items", [])
        if len(items) != 1:
            raise WrongChannel(f"channels.list(mine) returned {len(items)} channels")
        return items[0]["id"], items[0]["snippet"].get("title", "")

    def verify(self) -> str:
        """Channel guard: the token's channel must equal the pinned channel. A mismatch latches the halt."""
        pin = self.ledger.get_pin(self.name)
        if pin is None:
            raise Unpinned(f"channel {self.name!r} has no pin; run `studio bind`")
        seen, title = self.whoami()
        if seen != pin["channel_id"]:
            self.ledger.halt(self.name, "WRONG_CHANNEL", {"seen": seen, "seen_title": title,
                                                          "expected": pin["channel_id"]})
            raise WrongChannel(f"token channel {seen} != pinned {pin['channel_id']}")
        self.verified_id = seen
        return seen

    def videos_status(self, ids: list[str]) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for i in range(0, len(ids), 50):
            chunk = ids[i:i + 50]
            res = self._x("videos.list", 1, self.svc.videos().list(part="status,snippet,contentDetails",
                                                                   id=",".join(chunk), maxResults=50))
            out.update({it["id"]: it for it in res.get("items", [])})
        return out

    def list_uploads(self) -> list[dict[str, Any]]:
        """Read-only: list all uploaded videos on the verified channel."""
        if self.verified_id is None:
            raise WrongChannel("verify() must pass before listing uploads")
        self.ledger.log_api(self.name, "playlistItems.list+videos.list", 2)
        return list_all_uploads(self.svc, self.verified_id)

    def insert_private(self, path: str, snippet: dict[str, Any], *, made_for_kids: bool = False,
                       synthetic: bool = False, on_progress=None, publish_at: str | None = None,
                       notify_subscribers: bool = True) -> dict[str, Any]:
        from googleapiclient.http import MediaFileUpload

        if self.verified_id is None:
            raise WrongChannel("verify() must pass before an insert")
        status_body: dict[str, Any] = {
            "privacyStatus": "private",
            "selfDeclaredMadeForKids": made_for_kids,
            "containsSyntheticMedia": synthetic,
            "license": "youtube",
            "embeddable": True,
            "publicStatsViewable": True,
        }
        if publish_at is not None:
            status_body["publishAt"] = publish_at
        body = {"snippet": snippet, "status": status_body}
        media = MediaFileUpload(path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
        req = self.svc.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
            notifySubscribers=bool(notify_subscribers),
        )
        self.ledger.log_api(self.name, "videos.insert", 1600)
        resp = None
        started = False
        while resp is None:
            status, resp = req.next_chunk()
            started = True
            if status and on_progress:
                on_progress(status.progress())
        return {"response": resp, "started": started}

    def insert_caption(self, video_id: str, srt_path: Path | str, *, language: str = "en",
                       name: str = "English") -> dict[str, Any]:
        """Upload an .srt caption track to an existing verified video (YouTube Data API captions.insert = 400 units)."""
        from googleapiclient.http import MediaFileUpload

        if self.verified_id is None:
            raise WrongChannel("verify() must pass before uploading captions")
        p = Path(srt_path)
        body = {"snippet": {"videoId": video_id, "language": language, "name": name, "isDraft": False}}
        media = MediaFileUpload(str(p), mimetype="application/octet-stream", resumable=False)
        return self._x(
            "captions.insert",
            400,
            self.svc.captions().insert(part="snippet", body=body, media_body=media),
        )

    def set_thumbnail(self, video_id: str, jpg_path: Path | str) -> dict[str, Any]:
        """Set a video's custom thumbnail (YouTube Data API thumbnails.set = 50 units; a JPEG under 2 MB)."""
        from googleapiclient.http import MediaFileUpload

        if self.verified_id is None:
            raise WrongChannel("verify() must pass before setting a thumbnail")
        media = MediaFileUpload(str(jpg_path), mimetype="image/jpeg", resumable=False)
        return self._x("thumbnails.set", 50, self.svc.thumbnails().set(videoId=video_id, media_body=media))

    def insert_comment(self, video_id: str, text: str) -> dict[str, Any]:
        """Post a top-level comment as the channel (YouTube Data API commentThreads.insert = 50 units)."""
        if self.verified_id is None:
            raise WrongChannel("verify() must pass before commenting")
        body = {"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text}}}}
        return self._x("commentThreads.insert", 50, self.svc.commentThreads().insert(part="snippet", body=body))

    def update_snippet(self, video_id: str, current_snippet: dict[str, Any], *, title: str,
                       description: str) -> dict[str, Any]:
        """Change a video's title and description (videos.update = 50 units). The update replaces the whole snippet,
        so every other writable field is sent back as YouTube has it; a field left out would be wiped."""
        if self.verified_id is None:
            raise WrongChannel("verify() must pass before an update")
        snippet = {k: current_snippet[k] for k in WRITABLE_SNIPPET if k in current_snippet}
        snippet.update(title=title, description=description)
        return self._x("videos.update", 50, self.svc.videos().update(part="snippet",
                                                                       body={"id": video_id, "snippet": snippet}))

    def set_privacy(self, video_id: str, current_status: dict[str, Any], privacy: str) -> dict[str, Any]:
        if self.verified_id is None:
            raise WrongChannel("verify() must pass before an update")
        status = {k: current_status[k] for k in WRITABLE_STATUS if k in current_status}
        status["privacyStatus"] = privacy
        return self._x("videos.update", 50, self.svc.videos().update(part="status",
                                                                       body={"id": video_id, "status": status}))

    def delete_video(self, video_id: str) -> dict[str, Any]:
        if self.verified_id is None:
            raise WrongChannel("verify() must pass before a delete")
        return self._x("videos.delete", 50, self.svc.videos().delete(id=video_id)) or {}


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
