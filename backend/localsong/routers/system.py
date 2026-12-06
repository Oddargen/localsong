"""System, hardware and filesystem helpers."""

from __future__ import annotations

import os
import shutil
import string
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from .. import __version__, hardware
from ..config import CONFIG
from ..db import get_db
from ..deps import get_downloads, get_installer, get_layout, get_manager
from ..schemas import DiskInfo, GpuInfo, HardwareInfo, SystemStatus
from ..security import check_local_origin
from ..settings_store import all_settings, get_setting

router = APIRouter(prefix="/api/system", tags=["system"])


def hardware_payload() -> HardwareInfo:
    detected = hardware.detect()
    from ..db import layout

    disks: list[DiskInfo] = []
    seen: set[str] = set()
    for path in (layout().data, layout().models):
        root = path.anchor or str(path)
        if root in seen:
            continue
        seen.add(root)
        try:
            disks.append(DiskInfo(**hardware.disk_info(path)))
        except OSError:
            continue
    return HardwareInfo(
        cpu_name=detected.cpu_name,
        physical_cores=detected.physical_cores,
        logical_cores=detected.logical_cores,
        ram_total_gb=detected.ram_total_gb,
        ram_available_gb=detected.ram_available_gb,
        disks=disks,
        gpus=[
            GpuInfo(
                name=gpu.name,
                vendor=gpu.vendor,
                vram_gb=gpu.vram_gb,
                backend=gpu.backend,
                driver=gpu.driver,
            )
            for gpu in detected.gpus
        ],
        torch_installed=detected.torch_installed,
        torch_version=detected.torch_version,
        cuda_available=detected.cuda_available,
        acceleration_backends=detected.acceleration_backends,
        recommended_device=detected.recommended_device,
        platform=detected.platform,
        python_version=detected.python_version,
        ffmpeg_available=detected.ffmpeg_available,
        ffmpeg_version=detected.ffmpeg_version,
    )


@router.get("/hardware", response_model=HardwareInfo)
def get_hardware() -> HardwareInfo:
    return hardware_payload()


@router.post("/hardware/refresh", response_model=HardwareInfo)
def refresh_hardware(request: Request) -> HardwareInfo:
    check_local_origin(request)
    hardware.refresh()
    return hardware_payload()


@router.get("/status", response_model=SystemStatus)
def get_status(
    request: Request,
    db: Session = Depends(get_db),
    manager=Depends(get_manager),
) -> SystemStatus:
    layout = request.app.state.layout
    jobs = request.app.state.queue
    detected = hardware.detect()
    queued, active = jobs.counts()
    packages = hardware.backend_packages()
    missing = [name for name, present in packages.items() if not present]
    loaded = manager.status()
    return SystemStatus(
        version=__version__,
        offline=CONFIG.offline,
        allow_downloads=CONFIG.allow_downloads,
        device=hardware.resolve_device(str(all_settings(db).get("device", "auto"))),
        host=CONFIG.host,
        port=CONFIG.port,
        data_dir=str(layout.data),
        models_dir=str(layout.models),
        pytorch_ready=detected.torch_installed,
        missing_backend_packages=missing,
        active_jobs=active,
        queued_jobs=queued,
        loaded_model=loaded.get("model_id"),
        llm_ready=bool(CONFIG.llm_model) and Path(CONFIG.llm_model).exists(),
    )


@router.get("/runtimes")
def runtimes(request: Request) -> dict:
    """Installable backends, what is present, and the current install job."""
    installer = get_installer(request)
    return {
        "runtimes": installer.runtimes(),
        "install": installer.status(),
        "allow_downloads": CONFIG.allow_downloads,
    }


@router.get("/install")
def install_status(request: Request) -> dict:
    return get_installer(request).status()


@router.post("/install", status_code=status.HTTP_202_ACCEPTED)
def install_runtime(request: Request, payload: dict) -> dict:
    """Install one backend runtime, in the background, from an allow-list.

    The client never sends a command: only a recipe name (`acestep`, `torch`, …).
    Installing needs internet once; nothing is downloaded from a model repo here.
    """
    check_local_origin(request)
    backend = str(payload.get("backend", "")).strip()
    installer = get_installer(request)
    try:
        return installer.start(backend)
    except KeyError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"There is no install recipe named '{backend}'."
        ) from None
    except RuntimeError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    except ValueError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from None


@router.get("/folders", response_model=list[dict])
def list_folders(
    request: Request,
    path: str = Query("", description="Folder to list, or empty for drives"),
) -> list[dict]:
    """Directory browser for the storage/import pickers (no file reads)."""
    if not path:
        if os.name == "nt":
            drives = []
            for letter in string.ascii_uppercase:
                candidate = Path(f"{letter}:\\")
                if candidate.exists():
                    try:
                        usage = shutil.disk_usage(candidate)
                        drives.append(
                            {
                                "name": candidate.anchor,
                                "path": str(candidate),
                                "free_gb": round(usage.free / 1024**3, 1),
                            }
                        )
                    except OSError:
                        continue
            return drives
        return [{"name": "/", "path": "/", "free_gb": round(shutil.disk_usage("/").free / 1024**3, 1)}]

    folder = Path(path).expanduser()
    if not folder.is_dir():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found.")
    entries: list[dict] = []
    try:
        for child in sorted(folder.iterdir(), key=lambda item: item.name.lower()):
            if child.name.startswith(".") and child.name not in {".config"}:
                continue
            if not child.is_dir():
                continue
            entries.append({"name": child.name, "path": str(child)})
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "That folder is not readable.") from exc
    return entries[:500]


@router.get("/storage")
def storage_usage(
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
) -> dict:
    def folder_size(path: Path) -> int:
        if not path.exists():
            return 0
        return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())

    return {
        "data_dir": str(layout.data),
        "models_dir": str(layout.models),
        "music_bytes": folder_size(layout.music),
        "artwork_bytes": folder_size(layout.artwork),
        "cache_bytes": folder_size(layout.cache),
        "models_bytes": folder_size(layout.models),
        "free_gb": round(shutil.disk_usage(layout.models).free / 1024**3, 1),
        "settings": {
            "output_format": get_setting(db, "output_format", CONFIG.output_format),
            "sample_rate": get_setting(db, "sample_rate", CONFIG.sample_rate),
        },
    }


@router.get("/memory")
def memory_usage() -> dict:
    return {
        "memory": hardware.memory_snapshot(),
        "gpu": hardware.gpu_memory_snapshot(),
    }


@router.get("/version")
def version() -> dict:
    return {
        "version": __version__,
        "offline": CONFIG.offline,
        "backend_packages": hardware.backend_packages(),
    }
