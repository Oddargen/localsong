"""Serialisation helpers shared by the routers."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from .models import Job, Playlist, Track
from .paths import Layout

logger = logging.getLogger(__name__)


def _json_list(raw: str | None) -> list[str]:
    try:
        value = json.loads(raw or "[]")
        return [str(item) for item in value] if isinstance(value, list) else []
    except (TypeError, ValueError):
        return []


def track_to_dict(track: Track) -> dict[str, Any]:
    return {
        "id": track.id,
        "title": track.title,
        "prompt": track.prompt,
        "lyrics": track.lyrics,
        "model_id": track.model_id,
        "engine": track.engine,
        "mode": track.mode,
        "genres": _json_list(track.genres),
        "moods": _json_list(track.moods),
        "instruments": track.instruments,
        "bpm": track.bpm,
        "key_scale": track.key_scale,
        "language": track.language,
        "vocal_style": track.vocal_style,
        "vocal_gender": track.vocal_gender,
        "instrumental": bool(track.instrumental),
        "duration": round(float(track.duration or 0), 3),
        "sample_rate": track.sample_rate,
        "audio_format": track.audio_format,
        "file_size": track.file_size,
        "seed": track.seed,
        "profile": track.profile,
        "status": track.status,
        "favorite": bool(track.favorite),
        "play_count": track.play_count,
        "created_at": track.created_at,
        "source_track_id": track.source_track_id,
        "job_id": track.job_id,
        "audio_url": f"/api/tracks/{track.id}/audio",
        "artwork_url": f"/api/tracks/{track.id}/artwork",
        "waveform_url": f"/api/tracks/{track.id}/waveform",
        "params": _safe_params(track),
    }


def _safe_params(track: Track) -> dict[str, Any]:
    try:
        value = json.loads(track.params_json or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def job_to_dict(job: Job, layout: Layout | None = None) -> dict[str, Any]:
    from .generation.queue import job_log_tail

    tail = job_log_tail(job, layout) if layout else ""
    return {
        "id": job.id,
        "mode": job.mode,
        "model_id": job.model_id,
        "engine": job.engine,
        "profile": job.profile,
        "status": job.status,
        "stage": job.stage,
        "progress": float(job.progress or 0),
        "prompt": job.prompt,
        "error": job.error,
        "track_id": job.track_id,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "cancel_requested": bool(job.cancel_requested),
        "log_tail": tail,
    }


def playlist_to_dict(playlist: Playlist) -> dict[str, Any]:
    items = sorted(playlist.items, key=lambda item: item.position)
    tracks = [item.track for item in items if item.track is not None]
    return {
        "id": playlist.id,
        "name": playlist.name,
        "description": playlist.description,
        "track_count": len(tracks),
        "duration": round(sum(float(track.duration or 0) for track in tracks), 2),
        "created_at": playlist.created_at,
        "updated_at": playlist.updated_at,
        "cover_urls": [f"/api/tracks/{track.id}/artwork" for track in tracks[:4]],
    }


def playlist_detail(playlist: Playlist) -> dict[str, Any]:
    data = playlist_to_dict(playlist)
    items = sorted(playlist.items, key=lambda item: item.position)
    data["tracks"] = [track_to_dict(item.track) for item in items if item.track is not None]
    return data


def remove_track_files(track: Track, layout: Layout) -> None:
    """Delete a track's audio, artwork and waveform without touching others."""
    for raw in (track.file_path, track.artwork_path, track.waveform):
        if not raw:
            continue
        path = Path(raw)
        try:
            path.resolve().relative_to(layout.data.resolve())
        except ValueError:
            logger.warning("Refusing to delete %s outside the data folder", path)
            continue
        path.unlink(missing_ok=True)

    # Originals are referenced through params_json so we can remove them too.
    try:
        params = json.loads(track.params_json or "{}")
        original = params.get("original")
        if original:
            path = Path(original)
            path.resolve().relative_to(layout.data.resolve())
            path.unlink(missing_ok=True)
    except (ValueError, TypeError, OSError, json.JSONDecodeError):
        pass


def playlist_track_ids(db: Session, playlist_id: str) -> list[str]:
    from .models import PlaylistTrack

    rows = (
        db.query(PlaylistTrack)
        .filter(PlaylistTrack.playlist_id == playlist_id)
        .order_by(PlaylistTrack.position)
        .all()
    )
    return [row.track_id for row in rows]
