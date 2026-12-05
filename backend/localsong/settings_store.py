"""User-editable settings, persisted in SQLite and layered over env config.

Kept deliberately small: these are the values the Settings page can change
without restarting the process.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from .config import CONFIG
from .models import Setting

DEFAULTS: dict[str, Any] = {
    "models_dir": str(CONFIG.layout().models),
    "output_format": CONFIG.output_format,
    "sample_rate": CONFIG.sample_rate,
    "device": CONFIG.device,
    "cpu_threads": CONFIG.cpu_threads,
    "max_concurrent_jobs": CONFIG.max_concurrent_jobs,
    "quality_profile": CONFIG.default_profile,
    "offline_mode": CONFIG.offline,
    "llm_model": CONFIG.llm_model,
    "llm_threads": CONFIG.llm_threads,
    "download_source": CONFIG.download_source,
    "allow_downloads": CONFIG.allow_downloads,
    "normalize_output": True,
    "autoplay": True,
    "appearance": "dark",
    "reduce_motion": False,
}

# Settings that exist but must never be edited from the UI.
READ_ONLY = {"data_dir"}


def seed_defaults(db: Session) -> None:
    existing = {row.key for row in db.query(Setting).all()}
    for key, value in DEFAULTS.items():
        if key not in existing:
            db.add(Setting(key=key, value=json.dumps(value)))
    db.commit()


def get_setting(db: Session, key: str, fallback: Any = None) -> Any:
    row = db.get(Setting, key)
    if row is None:
        return DEFAULTS.get(key, fallback)
    try:
        return json.loads(row.value)
    except (TypeError, ValueError):
        return row.value


def set_setting(db: Session, key: str, value: Any) -> None:
    row = db.get(Setting, key)
    payload = json.dumps(value)
    if row is None:
        db.add(Setting(key=key, value=payload))
    else:
        row.value = payload


def all_settings(db: Session) -> dict[str, Any]:
    values = dict(DEFAULTS)
    for row in db.query(Setting).all():
        try:
            values[row.key] = json.loads(row.value)
        except (TypeError, ValueError):
            values[row.key] = row.value
    return values


def models_dir(db: Session) -> Path:
    raw = get_setting(db, "models_dir", DEFAULTS["models_dir"])
    path = Path(str(raw)).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def validate_models_dir(db: Session, path: Path) -> tuple[bool, str]:
    """A model folder must be writable and have room for checkpoints."""
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return False, f"Cannot create folder: {exc}"
    if not path.is_dir():
        return False, "Path exists but is not a directory."
    try:
        probe = path / ".localsong-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return False, f"Folder is not writable: {exc}"
    usage = shutil.disk_usage(path)
    if usage.free < 2 * 1024**3:
        return False, "Less than 2 GB free on that drive."
    return True, "OK"
