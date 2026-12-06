"""Model catalogue, downloads, loading and storage."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..config import CONFIG
from ..db import get_db
from ..deps import get_downloads, get_layout, get_manager
from ..downloader import DownloadManager, model_installed, read_manifest
from ..engines.base import EngineError
from ..manager import ModelManager
from ..models import DownloadTask
from ..registry import SPECS, by_family, get_spec
from ..schemas import (
    DownloadCreate,
    DownloadOut,
    LoadModelRequest,
    ModelImportRequest,
    ModelRecord,
)
from ..security import check_local_origin

router = APIRouter(prefix="/api/models", tags=["models"])


def _download_out(task: DownloadTask) -> DownloadOut:
    percent = 0.0
    if task.bytes_total:
        percent = min(100.0, (task.bytes_done / task.bytes_total) * 100)
    return DownloadOut(
        id=task.id,
        model_id=task.model_id,
        status=task.status,
        bytes_total=task.bytes_total,
        bytes_done=task.bytes_done,
        current_file=task.current_file,
        error=task.error,
        percent=round(percent, 2),
    )


@router.get("", response_model=list[ModelRecord])
def list_models(
    db: Session = Depends(get_db),
    manager: ModelManager = Depends(get_manager),
) -> list[ModelRecord]:
    records = []
    for row in manager.records(db):
        spec = row["spec"]
        records.append(
            ModelRecord(
                spec={
                    "id": spec.id,
                    "display_name": spec.display_name,
                    "family": spec.family,
                    "family_label": spec.family_label,
                    "description": spec.description,
                    "repo_id": spec.repo_id,
                    "approx_size_gb": spec.approx_size_gb,
                    "license": spec.license,
                    "license_url": spec.license_url,
                    "license_note": spec.license_note,
                    "capabilities": list(spec.capabilities),
                    "min_ram_gb": spec.min_ram_gb,
                    "min_vram_gb": spec.min_vram_gb,
                    "recommended_vram_gb": spec.recommended_vram_gb,
                    "cpu_supported": spec.cpu_supported,
                    "supports_quantization": spec.supports_quantization,
                    "required_package": spec.required_package,
                    "components": [component.label for component in spec.components],
                    "notes": spec.notes,
                    "quality_rank": spec.quality_rank,
                    "tasks": list(spec.tasks),
                },
                installed=row["installed"],
                path=row["path"],
                size_bytes=row["size_bytes"],
                installed_at=row["installed_at"],
                source=row["source"],
                verified=row["verified"],
                loaded=row["loaded"],
                loadable=row["loadable"],
                compatibility=row["compatibility"],
                compatibility_reason=row["compatibility_reason"],
                runtime_installed=row["runtime_installed"],
                runtime_hint=row["runtime_hint"],
                install_backend=row["install_backend"],
            )
        )
    return records


@router.get("/families")
def list_families() -> list[dict]:
    families: dict[str, dict] = {}
    for spec in SPECS:
        entry = families.setdefault(
            spec.family,
            {
                "id": spec.family,
                "label": spec.family_label,
                "models": [],
                "licenses": set(),
                "capabilities": set(),
            },
        )
        entry["models"].append(spec.id)
        entry["licenses"].add(spec.license)
        entry["capabilities"].update(spec.capabilities)
    return [
        {
            **value,
            "licenses": sorted(value["licenses"]),
            "capabilities": sorted(value["capabilities"]),
            "model_count": len(value["models"]),
        }
        for value in families.values()
    ]


@router.get("/downloads", response_model=list[DownloadOut])
def list_downloads(db: Session = Depends(get_db)) -> list[DownloadOut]:
    tasks = (
        db.query(DownloadTask)
        .order_by(DownloadTask.created_at.desc())
        .limit(30)
        .all()
    )
    return [_download_out(task) for task in tasks]


@router.post("/download", response_model=DownloadOut, status_code=status.HTTP_202_ACCEPTED)
def start_download(
    payload: DownloadCreate,
    request: Request,
    db: Session = Depends(get_db),
    downloads: DownloadManager = Depends(get_downloads),
    manager: ModelManager = Depends(get_manager),
) -> DownloadOut:
    check_local_origin(request)
    try:
        spec = get_spec(payload.model_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.") from exc

    if not CONFIG.allow_downloads:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Downloads are disabled. Set LOCALSONG_ALLOW_DOWNLOADS=1 in .env to enable them.",
        )
    if model_installed(downloads.layout, spec):
        raise HTTPException(status.HTTP_409_CONFLICT, "That model is already installed.")
    if downloads.is_downloading(spec.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "That model is already downloading.")
    if payload.accept_size_gb < spec.approx_size_gb * 0.5:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "The download size was not confirmed. LocalSong never starts a large transfer "
            "without explicit confirmation.",
        )
    compatibility, reason = manager.compatibility(spec)
    if compatibility == "runtime_missing":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, reason)

    try:
        task = downloads.start(db, spec)
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return _download_out(task)


@router.post("/downloads/{task_id}/pause", response_model=DownloadOut)
def pause_download(
    task_id: str,
    request: Request,
    db: Session = Depends(get_db),
    downloads: DownloadManager = Depends(get_downloads),
) -> DownloadOut:
    check_local_origin(request)
    task = db.get(DownloadTask, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Download not found.")
    downloads.stop(task_id, paused=True)
    task.status = "paused"
    db.commit()
    db.refresh(task)
    return _download_out(task)


@router.post("/downloads/{task_id}/resume", response_model=DownloadOut)
def resume_download(
    task_id: str,
    request: Request,
    db: Session = Depends(get_db),
    downloads: DownloadManager = Depends(get_downloads),
) -> DownloadOut:
    check_local_origin(request)
    try:
        task = downloads.resume(db, task_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Download not found.") from exc
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return _download_out(task)


@router.post("/downloads/{task_id}/cancel", response_model=DownloadOut)
def cancel_download(
    task_id: str,
    request: Request,
    db: Session = Depends(get_db),
    downloads: DownloadManager = Depends(get_downloads),
) -> DownloadOut:
    check_local_origin(request)
    task = db.get(DownloadTask, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Download not found.")
    downloads.stop(task_id)
    task.status = "cancelled"
    db.commit()
    db.refresh(task)
    return _download_out(task)


@router.post("/{model_id}/load")
def load_model(
    model_id: str,
    payload: LoadModelRequest,
    request: Request,
    db: Session = Depends(get_db),
    manager: ModelManager = Depends(get_manager),
) -> dict:
    check_local_origin(request)
    try:
        spec = get_spec(model_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.") from exc
    try:
        manager.load(db, spec.id, profile=payload.profile, device=payload.device)
    except EngineError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return manager.status()


@router.post("/unload")
def unload_model(request: Request, manager: ModelManager = Depends(get_manager)) -> dict:
    check_local_origin(request)
    manager.unload()
    return manager.status()


@router.post("/import")
def import_model(
    payload: ModelImportRequest,
    request: Request,
    db: Session = Depends(get_db),
    manager: ModelManager = Depends(get_manager),
) -> dict:
    check_local_origin(request)
    try:
        get_spec(payload.model_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.") from exc
    try:
        return manager.start_import(db, payload.model_id, payload.source_path)
    except EngineError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.get("/import/{model_id}")
def import_status(model_id: str, manager: ModelManager = Depends(get_manager)) -> dict:
    return manager.import_status(model_id)


@router.get("/{model_id}/verify")
def verify_model(
    model_id: str,
    manager: ModelManager = Depends(get_manager),
) -> dict:
    try:
        spec = get_spec(model_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.") from exc
    ok, message = manager.verify(spec)
    return {"ok": ok, "message": message}


@router.delete("/{model_id}")
def delete_model(
    model_id: str,
    request: Request,
    db: Session = Depends(get_db),
    manager: ModelManager = Depends(get_manager),
) -> dict:
    check_local_origin(request)
    try:
        spec = get_spec(model_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.") from exc
    try:
        return manager.delete(db, spec.id)
    except EngineError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/{model_id}/manifest")
def model_manifest(
    model_id: str,
    layout=Depends(get_layout),
) -> dict:
    try:
        spec = get_spec(model_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.") from exc
    manifest = read_manifest(layout, spec)
    if not manifest:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No manifest recorded for this model.")
    return manifest


@router.get("/{model_id}")
def get_model(
    model_id: str,
    db: Session = Depends(get_db),
    manager: ModelManager = Depends(get_manager),
) -> dict:
    try:
        spec = get_spec(model_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.") from exc
    for row in manager.records(db):
        if row["spec"].id == model_id:
            return {
                "id": spec.id,
                "family": spec.family,
                "description": spec.description,
                "installed": row["installed"],
                "path": row["path"],
                "size_bytes": row["size_bytes"],
                "compatibility": row["compatibility"],
                "compatibility_reason": row["compatibility_reason"],
                "capabilities": list(spec.capabilities),
                "components": [
                    {"repo_id": c.repo_id, "label": c.label, "size_gb": c.size_gb}
                    for c in spec.components
                ],
                "siblings": [item.id for item in by_family(spec.family)],
                "notes": spec.notes,
                "license": spec.license,
                "license_note": spec.license_note,
                "license_url": spec.license_url,
            }
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.")


@router.get("/{model_id}/path")
def model_path(model_id: str, layout=Depends(get_layout)) -> dict:
    from ..downloader import family_root

    try:
        spec = get_spec(model_id)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.") from exc
    path = family_root(layout, spec)
    return {"path": str(path), "exists": Path(path).exists()}
