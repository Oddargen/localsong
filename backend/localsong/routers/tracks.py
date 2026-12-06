"""Library: listing, searching, playback, artwork, download, deletion."""

from __future__ import annotations

import mimetypes
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import audio as audio_tools
from ..cleanup import sweep
from ..db import get_db
from ..deps import get_layout
from ..generation.store import export_filename, waveform_for
from ..models import PlaylistTrack, Track
from ..schemas import TrackOut, TrackPage, TrackUpdate
from ..security import check_local_origin, ensure_audio_file, require_id
from ..services import remove_track_files, track_to_dict

router = APIRouter(prefix="/api/tracks", tags=["tracks"])

MIME = {
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".aiff": "audio/aiff",
}


def _sorted_query(db: Session, sort: str):
    query = db.query(Track)
    if sort == "oldest":
        return query.order_by(Track.created_at.asc())
    if sort == "title":
        return query.order_by(func.lower(Track.title).asc())
    if sort == "duration":
        return query.order_by(Track.duration.desc())
    if sort == "plays":
        return query.order_by(Track.play_count.desc(), Track.created_at.desc())
    return query.order_by(Track.created_at.desc())


@router.get("", response_model=TrackPage)
def list_tracks(
    db: Session = Depends(get_db),
    search: str = "",
    sort: str = Query("recent"),
    favorite: bool | None = None,
    instrumental: bool | None = None,
    model_id: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    limit: int = Query(60, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> TrackPage:
    query = _sorted_query(db, sort)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Track.title.ilike(pattern),
                Track.prompt.ilike(pattern),
                Track.lyrics.ilike(pattern),
                Track.genres.ilike(pattern),
            )
        )
    if favorite is not None:
        query = query.filter(Track.favorite.is_(favorite))
    if instrumental is not None:
        query = query.filter(Track.instrumental.is_(instrumental))
    if model_id:
        query = query.filter(Track.model_id == model_id)
    if status_filter:
        query = query.filter(Track.status == status_filter)

    total = query.count()
    rows = query.offset(offset).limit(limit).all()
    return TrackPage(
        items=[TrackOut(**track_to_dict(track)) for track in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/stats")
def library_stats(db: Session = Depends(get_db)) -> dict:
    total = db.query(func.count(Track.id)).scalar() or 0
    duration = db.query(func.coalesce(func.sum(Track.duration), 0.0)).scalar() or 0.0
    favorites = db.query(func.count(Track.id)).filter(Track.favorite.is_(True)).scalar() or 0
    size = db.query(func.coalesce(func.sum(Track.file_size), 0)).scalar() or 0
    return {
        "tracks": total,
        "duration": round(float(duration), 1),
        "favorites": favorites,
        "bytes": int(size),
    }


@router.get("/{track_id}", response_model=TrackOut)
def get_track(track_id: str, db: Session = Depends(get_db)) -> TrackOut:
    track = db.get(Track, require_id(track_id, "track"))
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    return TrackOut(**track_to_dict(track))


@router.patch("/{track_id}", response_model=TrackOut)
def update_track(
    track_id: str,
    payload: TrackUpdate,
    request: Request,
    db: Session = Depends(get_db),
) -> TrackOut:
    check_local_origin(request)
    track = db.get(Track, require_id(track_id, "track"))
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")

    import json

    if payload.title is not None:
        title = payload.title.strip()
        if not title:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Title cannot be empty.")
        track.title = title[:300]
    if payload.lyrics is not None:
        track.lyrics = payload.lyrics
    if payload.favorite is not None:
        track.favorite = payload.favorite
    if payload.genres is not None:
        track.genres = json.dumps(payload.genres)
    if payload.moods is not None:
        track.moods = json.dumps(payload.moods)
    db.commit()
    db.refresh(track)
    return TrackOut(**track_to_dict(track))


@router.post("/{track_id}/play", response_model=TrackOut)
def mark_played(
    track_id: str,
    request: Request,
    db: Session = Depends(get_db),
) -> TrackOut:
    check_local_origin(request)
    from ..models import utcnow

    track = db.get(Track, require_id(track_id, "track"))
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    track.play_count = (track.play_count or 0) + 1
    track.last_played_at = utcnow()
    db.commit()
    db.refresh(track)
    return TrackOut(**track_to_dict(track))


@router.delete("/{track_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_track(
    track_id: str,
    request: Request,
    db: Session = Depends(get_db),
    layout=Depends(get_layout),
):
    check_local_origin(request)
    track = db.get(Track, require_id(track_id, "track"))
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    sweep(layout)
    remove_track_files(track, layout)
    db.query(PlaylistTrack).filter(PlaylistTrack.track_id == track.id).delete()
    db.delete(track)
    db.commit()


@router.get("/{track_id}/audio")
def stream_audio(track_id: str, request: Request, db: Session = Depends(get_db)):
    track = db.get(Track, require_id(track_id, "track"))
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    path = ensure_audio_file(Path(track.file_path))
    media_type = MIME.get(path.suffix.lower(), "application/octet-stream")
    size = path.stat().st_size
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Accept-Ranges": "bytes", "Cache-Control": "no-store"},
        )

    try:
        unit, _, spec = range_header.partition("=")
        if unit.strip().lower() != "bytes":
            raise ValueError
        start_raw, _, end_raw = spec.partition("-")
        start = int(start_raw) if start_raw else 0
        end = int(end_raw) if end_raw else size - 1
        if start < 0 or end >= size or start > end:
            raise ValueError
    except ValueError:
        return Response(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            headers={"Content-Range": f"bytes */{size}"},
        )

    length = end - start + 1

    def iterator():
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(256 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(
        iterator(),
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type=media_type,
        headers={
            "Content-Range": f"bytes {start}-{end}/{size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(length),
            "Cache-Control": "no-store",
        },
    )


@router.get("/{track_id}/artwork")
def get_artwork(track_id: str, db: Session = Depends(get_db)):
    track = db.get(Track, require_id(track_id, "track"))
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    if track.artwork_path and Path(track.artwork_path).is_file():
        return FileResponse(
            track.artwork_path,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    # A tiny inline SVG placeholder keeps the UI intact if art is missing.
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="320">'
        b'<rect width="320" height="320" fill="#141720"/>'
        b'<circle cx="160" cy="160" r="52" fill="none" stroke="#2b3145" stroke-width="10"/>'
        b'</svg>'
    )
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/{track_id}/waveform")
def get_waveform(track_id: str, db: Session = Depends(get_db), layout=Depends(get_layout)):
    track = db.get(Track, require_id(track_id, "track"))
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    peaks = waveform_for(layout, track)
    return JSONResponse({"peaks": peaks, "buckets": len(peaks)})


@router.get("/{track_id}/download")
def download_track(
    track_id: str,
    fmt: str | None = Query(None, pattern="^(wav|mp3|flac)$"),
    db: Session = Depends(get_db),
):
    track = db.get(Track, require_id(track_id, "track"))
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    source = ensure_audio_file(Path(track.file_path))
    filename = export_filename(track, fmt)

    if fmt and fmt.lower() != source.suffix.lstrip(".").lower():
        target_format = fmt.lower()
        if not audio_tools.ffmpeg_available():
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "FFmpeg is required to convert formats. Install it and restart LocalSong.",
            )
        temp_dir = Path(tempfile.mkdtemp(prefix="localsong-export-"))
        destination = temp_dir / f"{Path(filename).stem}.{target_format}"
        try:
            audio_tools.convert(source, destination, target_format)
        except audio_tools.AudioError as exc:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, str(exc)) from exc
        return FileResponse(
            destination,
            media_type=MIME.get(f".{target_format}", "application/octet-stream"),
            filename=filename,
            background=None,
        )

    return FileResponse(
        source,
        media_type=MIME.get(source.suffix.lower(), "application/octet-stream"),
        filename=filename,
        headers={"Cache-Control": "no-store"},
    )
