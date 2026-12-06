"""Delete files now, or queue them when the OS still holds them open.

Deleting a song that is playing used to fail outright on Windows: the audio
stream route has the file open, `Path.unlink` raises `PermissionError`
(WinError 32) and the whole request returned 500 while the song stayed put.

The track row must go regardless, so a file that cannot be removed yet is
written to a small queue in the data folder and retried on the next start, the
next delete, or the next sweep. Nothing is ever reported as deleted when it was
not: the queue is kept in `data/pending-deletions.json` and is visible on disk.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path

from .paths import Layout

logger = logging.getLogger(__name__)

QUEUE_NAME = "pending-deletions.json"
_LOCK = threading.Lock()
RETRIES = 4
DELAY = 0.12


def queue_path(layout: Layout) -> Path:
    return layout.data / QUEUE_NAME


def _read(layout: Layout) -> list[Path]:
    path = queue_path(layout)
    try:
        raw = json.loads(path.read_text("utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(raw, list):
        return []
    return [Path(str(entry)) for entry in raw if isinstance(entry, str) and entry]


def _write(layout: Layout, paths: list[Path]) -> None:
    target = queue_path(layout)
    if not paths:
        target.unlink(missing_ok=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps([str(p) for p in paths], indent=2), "utf-8")


def inside_data(path: Path, layout: Layout) -> bool:
    """Only files LocalSong owns may be deleted, whatever the database says."""
    try:
        path.resolve().relative_to(layout.data.resolve())
    except (ValueError, OSError):
        return False
    return True


def defer(path: Path, layout: Layout) -> None:
    with _LOCK:
        known = _read(layout)
        if path not in known:
            known.append(path)
            _write(layout, known)


def delete_file(path: Path, layout: Layout, retries: int = RETRIES) -> bool:
    """Remove one file inside the data folder, queueing it if it is still open.

    Returns True when the file is gone, False when removal was deferred.
    """
    if not path:
        return True
    if not inside_data(path, layout):
        logger.warning("Refusing to delete %s outside the data folder", path)
        return False
    for attempt in range(retries):
        try:
            path.unlink(missing_ok=True)
            return True
        except FileNotFoundError:
            return True
        except OSError as error:
            if attempt == retries - 1:
                logger.info("Deferred delete of %s (%s); retrying later", path, error)
                defer(path, layout)
                return False
            time.sleep(DELAY)
    return False


def sweep(layout: Layout) -> int:
    """Retry every queued file. Returns how many were removed."""
    with _LOCK:
        pending = _read(layout)
        if not pending:
            return 0
        remaining: list[Path] = []
        removed = 0
        for path in pending:
            if not inside_data(path, layout):
                logger.warning("Dropping queued path outside the data folder: %s", path)
                continue
            try:
                path.unlink(missing_ok=True)
                removed += 1
            except FileNotFoundError:
                removed += 1
            except OSError:
                remaining.append(path)
        _write(layout, remaining)
    if removed:
        logger.info("Swept %d deferred file deletion(s)", removed)
    return removed


def pending(layout: Layout) -> list[str]:
    return [str(path) for path in _read(layout)]
