"""User preferences."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..config import CONFIG
from ..db import get_db
from ..deps import get_layout, get_manager
from ..hardware import backend_packages
from ..paths import build_layout
from ..security import check_local_origin, normalize_path
from ..settings_store import DEFAULTS, READ_ONLY, all_settings, set_setting, validate_models_dir

router = APIRouter(prefix="/api/settings", tags=["settings"])

VALID_DEVICES = {"auto", "cpu", "cuda", "rocm", "mps", "xpu"}
VALID_FORMATS = {"wav", "flac", "mp3"}
VALID_PROFILES = {"high", "balanced", "low_memory"}
VALID_SAMPLE_RATES = {32000, 44100, 48000}


def _coerce_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


@router.get("")
def get_settings(db: Session = Depends(get_db), layout=Depends(get_layout)) -> dict:
    values = all_settings(db)
    values["data_dir"] = str(layout.data)
    values["models_dir"] = str(layout.models)
    return {
        "values": values,
        "defaults": DEFAULTS,
        "read_only": sorted(READ_ONLY),
        "env": {
            "host": CONFIG.host,
            "port": CONFIG.port,
            "offline": CONFIG.offline,
            "allow_downloads": CONFIG.allow_downloads,
            "ffmpeg_available": bool(CONFIG.ffmpeg) or True,
            "packages": backend_packages(),
        },
    }


@router.patch("")
def update_settings(
    payload: dict,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    check_local_origin(request)
    updates = payload.get("values") or {}
    if not isinstance(updates, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Expected {values: {...}}.")

    applied: dict[str, object] = {}
    warnings: list[str] = []

    for key, raw in updates.items():
        if key in READ_ONLY:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"'{key}' is read-only.")
        if key not in DEFAULTS and key != "models_dir":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unknown setting '{key}'.")

        if key == "models_dir":
            path = normalize_path(str(raw))
            ok, message = validate_models_dir(db, path)
            if not ok:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, message)
            set_setting(db, "models_dir", str(path))
            applied[key] = str(path)
            warnings.append("Model folder changed. Installed models in the old folder are not moved.")
            continue

        if key == "output_format":
            value = str(raw).lower()
            if value not in VALID_FORMATS:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Format must be wav, flac or mp3.")
            set_setting(db, key, value)
            applied[key] = value
            continue

        if key == "sample_rate":
            try:
                value = int(raw)
            except (TypeError, ValueError) as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid sample rate.") from exc
            if value not in VALID_SAMPLE_RATES:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "Sample rate must be 32000, 44100 or 48000."
                )
            set_setting(db, key, value)
            applied[key] = value
            continue

        if key == "device":
            value = str(raw).lower()
            if value not in VALID_DEVICES:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown device.")
            set_setting(db, key, value)
            applied[key] = value
            warnings.append("Device changes apply the next time a model is loaded.")
            continue

        if key == "quality_profile":
            value = str(raw).lower()
            if value not in VALID_PROFILES:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "Profile must be high, balanced or low_memory."
                )
            set_setting(db, key, value)
            applied[key] = value
            continue

        if key in {"cpu_threads", "max_concurrent_jobs", "llm_threads"}:
            try:
                value = int(raw)
            except (TypeError, ValueError) as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid {key}.") from exc
            if key == "cpu_threads" and not 0 <= value <= 256:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Threads must be 0-256.")
            if key == "max_concurrent_jobs" and not 1 <= value <= 4:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Workers must be 1-4.")
            if key == "llm_threads" and not 0 <= value <= 256:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "LLM threads must be 0-256.")
            set_setting(db, key, value)
            applied[key] = value
            if key == "max_concurrent_jobs":
                warnings.append("Worker changes need a restart to take effect.")
            continue

        if key == "llm_model":
            raw_value = str(raw).strip()
            if raw_value:
                path = normalize_path(raw_value)
                if not path.is_file():
                    raise HTTPException(
                        status.HTTP_400_BAD_REQUEST, "That LLM file does not exist."
                    )
                set_setting(db, key, str(path))
                applied[key] = str(path)
            else:
                set_setting(db, key, "")
                applied[key] = ""
            continue

        if key in {"normalize_output", "autoplay", "reduce_motion", "allow_downloads", "offline_mode"}:
            value = _coerce_bool(raw)
            set_setting(db, key, value)
            applied[key] = value
            continue

        if key == "appearance":
            value = str(raw).lower()
            if value not in {"dark", "midnight"}:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown appearance.")
            set_setting(db, key, value)
            applied[key] = value
            continue

        set_setting(db, key, raw)
        applied[key] = raw

    db.commit()

    if "models_dir" in applied:
        _activate_models_dir(request, Path(str(applied["models_dir"])))

    return {"updated": applied, "warnings": warnings, "values": all_settings(db)}


def _activate_models_dir(request: Request, path: Path) -> None:
    """Point the running app at a new model folder without a restart."""
    app = request.app
    current = app.state.layout
    new_layout = build_layout(current.data, path).ensure()
    app.state.layout = new_layout
    app.state.manager.layout = new_layout
    app.state.downloads.layout = new_layout
    app.state.queue.layout = new_layout


@router.get("/models-dir/validate")
def validate_models_directory(path: str) -> dict:
    candidate = normalize_path(path)
    ok, message = validate_models_dir(None, candidate)  # type: ignore[arg-type]
    return {"ok": ok, "message": message, "path": str(candidate)}


@router.post("/reset")
def reset_settings(request: Request, db: Session = Depends(get_db)) -> dict:
    check_local_origin(request)
    from ..models import Setting

    db.query(Setting).delete()
    db.commit()
    from ..settings_store import seed_defaults

    seed_defaults(db)
    return {"values": all_settings(db)}
