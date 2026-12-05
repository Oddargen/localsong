"""Library, playlist and lyrics management."""

from __future__ import annotations

from conftest import generation_payload, wait_for_job


def _make_track(client, title: str, **overrides) -> dict:
    job = client.post("/api/generate", json=generation_payload(title=title, **overrides)).json()
    final = wait_for_job(client, job["id"])
    assert final["status"] == "completed", final
    return client.get(f"/api/tracks/{final['track_id']}").json()


def test_library_search_sort_and_pagination(client, mock_engine):
    _make_track(client, "Midnight Drive")
    _make_track(client, "Morning Rain")

    listing = client.get("/api/tracks").json()
    assert listing["total"] == 2
    assert {item["title"] for item in listing["items"]} == {"Midnight Drive", "Morning Rain"}

    search = client.get("/api/tracks", params={"search": "midnight"}).json()
    assert search["total"] == 1

    page = client.get("/api/tracks", params={"limit": 1, "offset": 1}).json()
    assert len(page["items"]) == 1

    stats = client.get("/api/tracks/stats").json()
    assert stats["tracks"] == 2
    assert stats["duration"] > 0


def test_rename_favourite_and_delete(client, mock_engine, layout):
    track = _make_track(client, "Rename Me")
    audio_path = layout.music / f"{track['id']}.wav"
    assert audio_path.is_file()

    renamed = client.patch(f"/api/tracks/{track['id']}", json={"title": "Renamed", "favorite": True})
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Renamed"
    assert renamed.json()["favorite"] is True

    favourites = client.get("/api/tracks", params={"favorite": True}).json()
    assert favourites["total"] == 1

    played = client.post(f"/api/tracks/{track['id']}/play").json()
    assert played["play_count"] == 1

    assert client.delete(f"/api/tracks/{track['id']}").status_code == 204
    assert not audio_path.exists()
    assert client.get(f"/api/tracks/{track['id']}").status_code == 404


def test_audio_streaming_supports_ranges(client, mock_engine):
    track = _make_track(client, "Range Test")
    full = client.get(f"/api/tracks/{track['id']}/audio")
    assert full.status_code == 200
    assert full.headers["content-type"].startswith("audio/")
    assert int(full.headers["content-length"]) > 0

    partial = client.get(
        f"/api/tracks/{track['id']}/audio", headers={"Range": "bytes=0-99"}
    )
    assert partial.status_code == 206
    assert len(partial.content) == 100
    assert partial.headers["content-range"].startswith("bytes 0-99/")


def test_download_sets_attachment_filename(client, mock_engine):
    track = _make_track(client, "Download Me")
    response = client.get(f"/api/tracks/{track['id']}/download")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"].lower()


def test_playlist_lifecycle(client, mock_engine):
    first = _make_track(client, "Playlist One")
    second = _make_track(client, "Playlist Two")

    created = client.post("/api/playlists", json={"name": "Night Drive", "description": "synths"})
    assert created.status_code == 201
    playlist = created.json()
    assert playlist["track_count"] == 0

    client.post(f"/api/playlists/{playlist['id']}/tracks", json={"track_id": first["id"]})
    client.post(f"/api/playlists/{playlist['id']}/tracks", json={"track_id": second["id"]})
    detail = client.get(f"/api/playlists/{playlist['id']}").json()
    assert [item["id"] for item in detail["tracks"]] == [first["id"], second["id"]]

    reordered = client.put(
        f"/api/playlists/{playlist['id']}/order",
        json={"track_ids": [second["id"], first["id"]]},
    ).json()
    assert [item["id"] for item in reordered["tracks"]] == [second["id"], first["id"]]

    removed = client.delete(f"/api/playlists/{playlist['id']}/tracks/{second['id']}").json()
    assert removed["track_count"] == 1

    assert client.delete(f"/api/playlists/{playlist['id']}").status_code == 204
    # Deleting a playlist never deletes the songs.
    assert client.get(f"/api/tracks/{first['id']}").status_code == 200


def test_deleting_track_removes_playlist_links(client, mock_engine):
    track = _make_track(client, "Linked")
    playlist = client.post("/api/playlists", json={"name": "Linked list"}).json()
    client.post(f"/api/playlists/{playlist['id']}/tracks", json={"track_id": track["id"]})
    client.delete(f"/api/tracks/{track['id']}")
    detail = client.get(f"/api/playlists/{playlist['id']}").json()
    assert detail["track_count"] == 0


def test_lyrics_crud_and_export(client):
    created = client.post("/api/lyrics", json={"title": "Verse draft", "body": "[Verse 1]\nHello"})
    assert created.status_code == 201
    doc = created.json()

    updated = client.patch(f"/api/lyrics/{doc['id']}", json={"body": "[Chorus]\nWorld"})
    assert updated.json()["body"].endswith("World")

    listing = client.get("/api/lyrics").json()
    assert len(listing) == 1

    export = client.get(f"/api/lyrics/{doc['id']}/export")
    assert export.status_code == 200
    assert "attachment" in export.headers["content-disposition"].lower()
    assert "[Chorus]" in export.text

    assert client.delete(f"/api/lyrics/{doc['id']}").status_code == 204


def test_lyrics_generation_requires_configured_llm(client):
    status = client.get("/api/lyrics/llm/status").json()
    assert status["ready"] is False
    response = client.post(
        "/api/lyrics/generate",
        json={"topic": "a song about rain", "language": "en"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]
