"""Generation jobs and audio uploads."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_jobs, get_layout
from ..engines.base import EngineError
from ..generation.queue import GenerationQueue, job_log_tail
from ..models import Job
from ..schemas import GenerationRequest, JobOut
from ..security import (
    check_local_origin,
    require_id,
    safe_filename,
)
from ..services import job_to_dict

router = APIRouter(prefix="/api", tags=["generation"])

ALLOWED_UPLOAD_SUFFIXES = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".aiff"}


@router.post("/generate", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def create_generation(
    payload: GenerationRequest,
    request: Request,
    db: Session = Depends(get_db),
    queue: GenerationQueue = Depends(get_jobs),
) -> dict:
    check_local_origin(request)
    try:
        job = queue.submit(db, payload)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown model.") from exc
    except EngineError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return job_to_dict(job, queue.layout)


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
    limit: int = Query(30, ge=1, le=200),
    status_filter: str | None = Query(None, alias="status"),
) -> list[dict]:
    query = db.query(Job)
    if status_filter:
        query = query.filter(Job.status == status_filter)
    jobs = query.order_by(Job.created_at.desc()).limit(limit).all()
    return [job_to_dict(job, layout) for job in jobs]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(
    job_id: str,
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
) -> dict:
    job = db.get(Job, require_id(job_id, "job"))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found.")
    return job_to_dict(job, layout)


@router.get("/jobs/{job_id}/log")
def get_job_log(
    job_id: str,
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
    lines: int = Query(200, ge=1, le=2000),
) -> dict:
    job = db.get(Job, require_id(job_id, "job"))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found.")
    return {"job_id": job.id, "log": job_log_tail(job, layout, lines)}


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(
    job_id: str,
    request: Request,
    db: Session = Depends(get_db),
    queue: GenerationQueue = Depends(get_jobs),
) -> dict:
    check_local_origin(request)
    try:
        job = queue.cancel(db, require_id(job_id, "job"))
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found.") from exc
    return job_to_dict(job, queue.layout)


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_job(
    job_id: str,
    request: Request,
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
):
    check_local_origin(request)
    job = db.get(Job, require_id(job_id, "job"))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found.")
    if job.status in {"queued", "checking_hardware", "loading_model", "processing", "generating", "decoding_audio", "saving"}:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Cancel the job before removing it from history."
        )
    log_path = Path(job.log_path) if job.log_path else layout.logs / f"job-{job.id}.log"
    try:
        log_path.resolve().relative_to(layout.data.resolve())
        log_path.unlink(missing_ok=True)
    except (ValueError, OSError):
        pass
    db.delete(job)
    db.commit()


@router.post("/uploads", status_code=status.HTTP_201_CREATED)
async def upload_audio(
    request: Request,
    file: UploadFile = File(...),
    layout=Depends(get_layout),
) -> dict:
    """Store an uploaded reference/cover source inside the managed data folder."""
    check_local_origin(request)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Unsupported audio type '{suffix or 'unknown'}'. "
            f"Allowed: {', '.join(sorted(ALLOWED_UPLOAD_SUFFIXES))}",
        )

    upload_id = uuid.uuid4().hex
    destination = layout.uploads / f"{upload_id}{suffix}"
    size = 0
    try:
        with destination.open("wb") as handle:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > 512 * 1024 * 1024:
                    raise HTTPException(
                        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        "Uploads are limited to 512 MB.",
                    )
                handle.write(chunk)
    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    except OSError as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Upload failed.") from exc
    finally:
        await file.close()

    from .. import audio as audio_tools

    try:
        meta = audio_tools.probe(destination)
    except audio_tools.AudioError as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"That file is not readable audio: {exc}"
        ) from exc

    return {
        "id": upload_id,
        "filename": safe_filename(file.filename or "upload"),
        "size": size,
        "duration": round(meta.duration, 2),
        "sample_rate": meta.sample_rate,
        "channels": meta.channels,
    }
