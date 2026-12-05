"""Local audio tools: trim, normalise, concatenate, format export.

Every operation that changes audio writes a *new* track and leaves the source
untouched, so a destructive edit is never one click away.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .. import audio as audio_tools
from ..db import get_db
from ..deps import get_layout
from ..models import Track, new_id
from ..schemas import ConvertRequest, TrimRequest
from ..security import check_local_origin, ensure_audio_file, require_id, sha256_file
from ..services import track_to_dict

router = APIRouter(prefix="/api/tools", tags=["tools"])


def _require_ffmpeg() -> None:
    if not audio_tools.ffmpeg_available():
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "FFmpeg is required for this operation. Run install.bat to install it.",
        )


def _store_derived_track(
    db: Session,
    layout,
    *,
    audio_path: Path,
    title: str,
    source: Track,
    note: str,
) -> dict:
    track_id = new_id()
    extension = audio_path.suffix.lstrip(".").lower() or "wav"
    destination = layout.music / f"{track_id}.{extension}"
    shutil.copy2(audio_path, destination)
    meta = audio_tools.probe(destination)
    artwork = audio_tools.artwork_for(f"{title}:{track_id}", layout.artwork / f"{track_id}.png", title)
    waveform_path = layout.waveform / f"{track_id}.json"
    try:
        audio_tools.write_waveform(destination, waveform_path)
    except audio_tools.AudioError:
        waveform_path = Path("")

    track = Track(
        id=track_id,
        title=title[:300],
        prompt=source.prompt,
        lyrics=source.lyrics,
        model_id=source.model_id,
        engine=source.engine,
        mode=source.mode,
        genres=source.genres,
        moods=source.moods,
        instruments=source.instruments,
        bpm=source.bpm,
        key_scale=source.key_scale,
        language=source.language,
        vocal_style=source.vocal_style,
        vocal_gender=source.vocal_gender,
        instrumental=source.instrumental,
        duration=meta.duration,
        sample_rate=meta.sample_rate,
        channels=meta.channels or 2,
        audio_format=extension,
        file_path=str(destination),
        artwork_path=str(artwork) if Path(artwork).exists() else "",
        waveform=str(waveform_path) if str(waveform_path) and waveform_path.exists() else "",
        file_size=destination.stat().st_size,
        checksum=sha256_file(destination),
        seed=source.seed,
        profile=source.profile,
        params_json=json.dumps({"derived_from": source.id, "note": note}),
        status="ready",
        source_track_id=source.id,
    )
    db.add(track)
    db.commit()
    db.refresh(track)
    return track_to_dict(track)


@router.get("/status")
def tools_status() -> dict:
    return {
        "ffmpeg": audio_tools.ffmpeg_available(),
        "formats": ["wav", "flac", "mp3"],
        "operations": ["trim", "normalize", "concat", "convert"],
    }


@router.post("/trim")
def trim_track(
    payload: TrimRequest,
    request: Request,
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
) -> dict:
    check_local_origin(request)
    _require_ffmpeg()
    source = db.get(Track, require_id(payload.track_id, "track"))
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    path = ensure_audio_file(Path(source.file_path))
    if payload.end <= payload.start:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "End must be after start.")

    work = layout.temp / f"trim-{new_id()}.wav"
    try:
        audio_tools.trim(path, work, payload.start, payload.end)
        return _store_derived_track(
            db,
            layout,
            audio_path=work,
            title=f"{source.title} (trim)",
            source=source,
            note=f"trim {payload.start:.2f}-{payload.end:.2f}s",
        )
    except audio_tools.AudioError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    finally:
        work.unlink(missing_ok=True)


@router.post("/normalize")
def normalize_track(
    payload: ConvertRequest,
    request: Request,
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
) -> dict:
    check_local_origin(request)
    _require_ffmpeg()
    source = db.get(Track, require_id(payload.track_id, "track"))
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    path = ensure_audio_file(Path(source.file_path))
    work = layout.temp / f"norm-{new_id()}.wav"
    try:
        audio_tools.normalize(path, work)
        return _store_derived_track(
            db,
            layout,
            audio_path=work,
            title=f"{source.title} (normalised)",
            source=source,
            note="loudness normalisation -14 LUFS",
        )
    except audio_tools.AudioError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    finally:
        work.unlink(missing_ok=True)


@router.post("/concat")
def concat_tracks(
    payload: dict,
    request: Request,
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
) -> dict:
    check_local_origin(request)
    _require_ffmpeg()
    track_ids = payload.get("track_ids") or []
    if not isinstance(track_ids, list) or len(track_ids) < 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Pick at least two tracks to join.")

    sources: list[Path] = []
    first: Track | None = None
    for raw in track_ids:
        track = db.get(Track, require_id(str(raw), "track"))
        if track is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "A selected track no longer exists.")
        sources.append(ensure_audio_file(Path(track.file_path)))
        first = first or track

    assert first is not None
    work = layout.temp / f"concat-{new_id()}.wav"
    try:
        audio_tools.concat(sources, work)
        title = str(payload.get("title") or f"{first.title} (joined)")
        return _store_derived_track(
            db,
            layout,
            audio_path=work,
            title=title,
            source=first,
            note=f"joined {len(sources)} tracks",
        )
    except audio_tools.AudioError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    finally:
        work.unlink(missing_ok=True)


@router.post("/convert")
def convert_track(
    payload: ConvertRequest,
    request: Request,
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
) -> dict:
    """Create a converted copy as a new library track."""
    check_local_origin(request)
    _require_ffmpeg()
    source = db.get(Track, require_id(payload.track_id, "track"))
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    path = ensure_audio_file(Path(source.file_path))
    work = layout.temp / f"convert-{new_id()}.{payload.format}"
    try:
        audio_tools.convert(path, work, payload.format, payload.sample_rate)
        return _store_derived_track(
            db,
            layout,
            audio_path=work,
            title=f"{source.title} ({payload.format.upper()})",
            source=source,
            note=f"converted to {payload.format}",
        )
    except audio_tools.AudioError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    finally:
        work.unlink(missing_ok=True)
