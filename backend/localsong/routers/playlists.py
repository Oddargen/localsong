"""Playlist management."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Playlist, PlaylistTrack, Track
from ..schemas import (
    PlaylistCreate,
    PlaylistDetail,
    PlaylistOut,
    PlaylistTrackAdd,
    PlaylistUpdate,
)
from ..security import check_local_origin, require_id
from ..services import playlist_detail, playlist_to_dict

router = APIRouter(prefix="/api/playlists", tags=["playlists"])


def _get_playlist(db: Session, playlist_id: str) -> Playlist:
    playlist = db.get(Playlist, require_id(playlist_id, "playlist"))
    if playlist is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Playlist not found.")
    return playlist


@router.get("", response_model=list[PlaylistOut])
def list_playlists(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(Playlist).order_by(Playlist.updated_at.desc()).all()
    return [playlist_to_dict(playlist) for playlist in rows]


@router.post("", response_model=PlaylistDetail, status_code=status.HTTP_201_CREATED)
def create_playlist(
    payload: PlaylistCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    check_local_origin(request)
    playlist = Playlist(name=payload.name.strip(), description=payload.description.strip())
    db.add(playlist)
    db.commit()
    db.refresh(playlist)
    return playlist_detail(playlist)


@router.get("/{playlist_id}", response_model=PlaylistDetail)
def get_playlist(playlist_id: str, db: Session = Depends(get_db)) -> dict:
    return playlist_detail(_get_playlist(db, playlist_id))


@router.patch("/{playlist_id}", response_model=PlaylistDetail)
def update_playlist(
    playlist_id: str,
    payload: PlaylistUpdate,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    check_local_origin(request)
    playlist = _get_playlist(db, playlist_id)
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Name cannot be empty.")
        playlist.name = name
    if payload.description is not None:
        playlist.description = payload.description
    db.commit()
    db.refresh(playlist)
    return playlist_detail(playlist)


@router.delete("/{playlist_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_playlist(
    playlist_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """Deletes the playlist only. The songs inside stay in the library."""
    check_local_origin(request)
    playlist = _get_playlist(db, playlist_id)
    db.query(PlaylistTrack).filter(PlaylistTrack.playlist_id == playlist.id).delete()
    db.delete(playlist)
    db.commit()


@router.post("/{playlist_id}/tracks", response_model=PlaylistDetail)
def add_track(
    playlist_id: str,
    payload: PlaylistTrackAdd,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    check_local_origin(request)
    playlist = _get_playlist(db, playlist_id)
    track_id = require_id(payload.track_id, "track")
    track = db.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")

    existing = (
        db.query(PlaylistTrack)
        .filter(PlaylistTrack.playlist_id == playlist.id, PlaylistTrack.track_id == track_id)
        .first()
    )
    if existing is not None:
        return playlist_detail(playlist)

    last = (
        db.query(PlaylistTrack)
        .filter(PlaylistTrack.playlist_id == playlist.id)
        .order_by(PlaylistTrack.position.desc())
        .first()
    )
    position = (last.position + 1) if last else 0
    db.add(PlaylistTrack(playlist_id=playlist.id, track_id=track_id, position=position))
    db.commit()
    db.refresh(playlist)
    return playlist_detail(playlist)


@router.delete("/{playlist_id}/tracks/{track_id}", response_model=PlaylistDetail)
def remove_track(
    playlist_id: str,
    track_id: str,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    check_local_origin(request)
    playlist = _get_playlist(db, playlist_id)
    db.query(PlaylistTrack).filter(
        PlaylistTrack.playlist_id == playlist.id,
        PlaylistTrack.track_id == require_id(track_id, "track"),
    ).delete()
    db.commit()
    db.refresh(playlist)
    return playlist_detail(playlist)


@router.put("/{playlist_id}/order", response_model=PlaylistDetail)
def reorder(
    playlist_id: str,
    payload: dict,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    check_local_origin(request)
    playlist = _get_playlist(db, playlist_id)
    order = payload.get("track_ids") or []
    if not isinstance(order, list):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Expected {track_ids: [...]}.")

    current = {item.track_id: item for item in playlist.items}
    position = 0
    for track_id in order:
        item = current.pop(str(track_id), None)
        if item is None:
            continue
        item.position = position
        position += 1
    for item in current.values():
        item.position = position
        position += 1
    db.commit()
    db.refresh(playlist)
    return playlist_detail(playlist)
