"""Loopback-only access, CSRF protection and path handling."""

from __future__ import annotations

import io

from conftest import generation_payload


def test_mutation_requires_desktop_header(client):
    response = client.post(
        "/api/generate",
        json=generation_payload(),
        headers={"X-LocalSong-Client": ""},
    )
    assert response.status_code == 403
    assert "client header" in response.json()["detail"].lower()


def test_cross_origin_mutation_is_rejected(client):
    response = client.post(
        "/api/generate",
        json=generation_payload(),
        headers={"Origin": "https://evil.example", "X-LocalSong-Client": "desktop"},
    )
    assert response.status_code == 403


def test_foreign_host_header_is_rejected(client):
    response = client.get("/api/health", headers={"Host": "example.com"})
    assert response.status_code == 403
    assert "this computer" in response.json()["detail"].lower()


def test_path_traversal_in_track_id_is_refused(client):
    # Ids are opaque hex; anything else must be rejected before it reaches disk.
    for candidate in ["..%2f..%2fetc%2fpasswd", "..", "a%2Fb", "0" * 80]:
        response = client.get(f"/api/tracks/{candidate}/audio")
        assert response.status_code in {400, 404, 405}, (candidate, response.status_code)
        assert b"root:" not in response.content


def test_upload_rejects_unknown_extension(client):
    response = client.post(
        "/api/uploads",
        files={"file": ("evil.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
    )
    assert response.status_code == 400
    assert "unsupported" in response.json()["detail"].lower()


def test_upload_accepts_real_wav(client, tmp_path):
    import numpy as np
    import soundfile as sf

    buffer = io.BytesIO()
    wav_path = tmp_path / "upload.wav"
    sf.write(str(wav_path), np.zeros(16000, dtype=np.float32), 16000, format="WAV")
    buffer.write(wav_path.read_bytes())
    buffer.seek(0)

    response = client.post(
        "/api/uploads",
        files={"file": ("melody.wav", buffer, "audio/wav")},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["id"]
    assert body["sample_rate"] == 16000


def test_upload_rejects_non_audio(client):
    response = client.post(
        "/api/uploads",
        files={"file": ("fake.wav", io.BytesIO(b"not really audio"), "audio/wav")},
    )
    assert response.status_code == 400
    assert "not readable audio" in response.json()["detail"].lower()


def test_export_format_is_validated(client):
    response = client.get("/api/tracks/abc/download", params={"fmt": "exe"})
    assert response.status_code == 422


def test_settings_reject_read_only_and_unknown_keys(client):
    read_only = client.patch("/api/settings", json={"values": {"data_dir": "/tmp/x"}})
    assert read_only.status_code == 400
    unknown = client.patch("/api/settings", json={"values": {"hack": True}})
    assert unknown.status_code == 400


def test_settings_validation_for_device_and_format(client):
    assert client.patch("/api/settings", json={"values": {"device": "quantum"}}).status_code == 400
    assert client.patch("/api/settings", json={"values": {"output_format": "aiff"}}).status_code == 400
    ok = client.patch("/api/settings", json={"values": {"output_format": "flac"}})
    assert ok.status_code == 200
    assert ok.json()["values"]["output_format"] == "flac"
