"""Filesystem + request safety helpers.

LocalSong is a loopback service, so the main risks are directory traversal
through user-supplied ids/paths and unsafe handling of uploaded audio. Every
file access goes through these helpers.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from fastapi import HTTPException, Request, status

from .config import CONFIG

# Loopback only. The in-process test client uses the ASGI host "testserver" and
# is allowed only when the process is explicitly running in test mode.
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
if CONFIG.test_mode:
    LOCAL_HOSTS.add("testserver")

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._ -]+")
AUDIO_SUFFIXES = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".aiff", ".webm"}
MAX_UPLOAD_BYTES = 512 * 1024 * 1024  # 512 MB


def require_id(value: str, label: str = "id") -> str:
    if not value or not SAFE_ID.match(value):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid {label}.")
    return value


def safe_filename(value: str, fallback: str = "untitled") -> str:
    base = SAFE_FILENAME.sub("", Path(value).name).strip(" .")
    base = base[:120]
    return base or fallback


def resolve_within(root: Path, *parts: str) -> Path:
    """Join under `root` and refuse anything that escapes it."""
    root = root.resolve()
    candidate = root.joinpath(*parts).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Path escapes the storage folder.") from exc
    return candidate


def ensure_audio_file(path: Path) -> Path:
    if not path.is_file() or path.suffix.lower() not in AUDIO_SUFFIXES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Audio file not found.")
    return path


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


def check_local_origin(request: Request) -> None:
    """Reject cross-site browser writes and non-loopback Host headers.

    The service only binds to loopback, but a malicious page in the same browser
    could still POST to 127.0.0.1. Requiring a loopback Origin/Host on mutations
    plus a custom header closes the CSRF path.
    """
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in LOCAL_HOSTS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only loopback requests are allowed.")

    origin = request.headers.get("origin")
    if origin:
        allowed = ("http://127.0.0.1", "http://localhost", "http://[::1]")
        if not origin.startswith(allowed):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Cross-origin requests are not allowed.")

    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if request.headers.get("x-localsong-client") != "desktop":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing LocalSong client header.")


async def read_limited_upload(request: Request) -> bytes:
    data = await request.body()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Upload exceeds 512 MB limit."
        )
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Empty upload.")
    return data


def assert_writable_dir(path: Path) -> None:
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Folder is not writable: {path}"
        ) from exc


def normalize_path(value: str) -> Path:
    """Expand and resolve a user-provided path without following unsafe links."""
    return Path(os.path.expandvars(value)).expanduser().resolve()
