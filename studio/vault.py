"""DPAPI secret vault, file-compatible with the APEX factory vault (%LOCALAPPDATA%\\clippipe\\<dir>\\<name>.dpapi).
Nothing here prints or logs secret values."""

from __future__ import annotations

import ctypes
import json
import os
import uuid
from ctypes import wintypes
from pathlib import Path
from typing import Any

SCOPES = (
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
)


class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _configure_dpapi() -> tuple[Any, Any, Any] | None:
    """Bind 64-bit safe argtypes/restype for Windows DPAPI functions so pbData pointers never truncate."""
    if not hasattr(ctypes, "windll"):
        return None
    p_blob = ctypes.POINTER(_BLOB)
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    for fn, args in (
        (crypt32.CryptProtectData,
         [p_blob, wintypes.LPCWSTR, p_blob, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, p_blob]),
        (crypt32.CryptUnprotectData,
         [p_blob, ctypes.POINTER(wintypes.LPWSTR), p_blob, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, p_blob]),
    ):
        fn.argtypes = args
        fn.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL
    return crypt32.CryptProtectData, crypt32.CryptUnprotectData, kernel32.LocalFree


def _crypt(data: bytes, protect: bool) -> bytes:
    apis = _configure_dpapi()
    if apis is None:
        raise OSError("Windows DPAPI is unavailable on this platform")
    prot_fn, unprot_fn, free_fn = apis
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in, blob_out = _BLOB(len(data), buf), _BLOB()
    fn = prot_fn if protect else unprot_fn
    args = (ctypes.byref(blob_in), "studio" if protect else None, None, None, None, 0, ctypes.byref(blob_out))
    if not fn(*args):
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        free_fn(ctypes.cast(blob_out.pbData, wintypes.HLOCAL))


class Vault:
    def __init__(self, auth_dir: Path, *, create: bool = False):
        self.auth_dir = Path(auth_dir)
        if create:
            self.auth_dir.mkdir(parents=True, exist_ok=True)
        if not self.auth_dir.is_dir():
            raise FileNotFoundError(f"vault directory missing: {self.auth_dir}")

    def _path(self, name: str) -> Path:
        return self.auth_dir / f"{name}.dpapi"

    def has(self, name: str) -> bool:
        return self._path(name).is_file()

    def load_json(self, name: str) -> dict[str, Any] | None:
        p = self._path(name)
        return json.loads(_crypt(p.read_bytes(), False).decode("utf-8")) if p.is_file() else None

    def store_json(self, name: str, payload: dict[str, Any]) -> None:
        out = self._path(name)
        tmp = out.with_name(f"{out.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
        tmp.write_bytes(_crypt(json.dumps(payload).encode("utf-8"), True))
        tmp.replace(out)

    def backup(self, name: str, suffix: str) -> Path | None:
        p = self._path(name)
        if not p.is_file():
            return None
        dst = p.with_name(f"{p.name}.bak-{suffix}")
        dst.write_bytes(p.read_bytes())  # stays DPAPI-encrypted
        return dst

    def client_config(self) -> dict[str, Any]:
        """client_secrets.dpapi, or migrate the newest client_secret*.json in the vault dir (plaintext left in place,
        operator decision 2026-12-03)."""
        cfg = self.load_json("client_secrets")
        if cfg:
            return cfg
        plain = sorted(self.auth_dir.glob("client_secret*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not plain:
            raise FileNotFoundError(f"no client_secrets in {self.auth_dir}")
        cfg = json.loads(plain[0].read_text(encoding="utf-8"))
        self.store_json("client_secrets", cfg)
        return cfg


def project_number(client_id: str | None) -> str | None:
    """Numeric Cloud project prefix of an OAuth client id ('<digits>-<hash>.apps.googleusercontent.com')."""
    if not client_id:
        return None
    head = client_id.split("-", 1)[0]
    return head if head.isdigit() else None
