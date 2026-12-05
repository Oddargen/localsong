"""Full generation pipeline against the mock engine.

These tests exercise the real queue, real worker thread, real audio writing and
real database persistence. Only the neural network is replaced.
"""

from __future__ import annotations

from pathlib import Path

from conftest import generation_payload, wait_for_job


def test_generation_completes_and_persists_audio(client, mock_engine, layout):
    response = client.post("/api/generate", json=generation_payload())
    assert response.status_code == 202, response.text
    job = response.json()
    assert job["status"] == "queued"

    final = wait_for_job(client, job["id"])
    assert final["status"] == "completed", final
    assert final["progress"] == 1.0
    assert final["track_id"]

    track = client.get(f"/api/tracks/{final['track_id']}").json()
    stored = Path(layout.music) / f"{track['id']}.wav"
    assert stored.is_file()
    assert stored.stat().st_size > 1000
    assert track["duration"] > 0
    assert track["seed"] is not None
    assert track["model_id"] == "acestep-v15-turbo"
    assert track["audio_url"].endswith("/audio")

    waveform = client.get(f"/api/tracks/{track['id']}/waveform").json()
    assert len(waveform["peaks"]) > 10
    assert max(waveform["peaks"]) <= 1.0


def test_generation_stages_are_real(client, mock_engine):
    response = client.post("/api/generate", json=generation_payload(title="Stages"))
    job_id = response.json()["id"]
    wait_for_job(client, job_id)

    log_response = client.get(f"/api/jobs/{job_id}/log")
    assert log_response.status_code == 200
    assert "log" in log_response.json()
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["stage"] == "Completed"
    assert job["started_at"] and job["finished_at"]


def test_batch_generation_creates_multiple_tracks(client, mock_engine):
    payload = generation_payload(advanced={"batch_size": 2}, title="Pair")
    job_id = client.post("/api/generate", json=payload).json()["id"]
    final = wait_for_job(client, job_id)
    assert final["status"] == "completed"

    listing = client.get("/api/tracks", params={"search": "Pair"}).json()
    assert listing["total"] == 2
    assert all(item["job_id"] == job_id for item in listing["items"])


def test_cancel_queued_job(client, mock_engine, monkeypatch):
    import time

    from localsong.engines.mock import MockEngine

    original = MockEngine.generate

    def slow_generate(self, request):
        time.sleep(0.8)
        return original(self, request)

    monkeypatch.setattr(MockEngine, "generate", slow_generate)

    # Fill the single worker with a job, then cancel a second one while queued.
    first = client.post("/api/generate", json=generation_payload(title="Blocker")).json()
    second = client.post("/api/generate", json=generation_payload(title="Doomed")).json()

    cancelled = client.post(f"/api/jobs/{second['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["cancel_requested"] is True

    wait_for_job(client, first["id"])
    final = wait_for_job(client, second["id"])
    assert final["status"] == "cancelled"
    assert client.get("/api/tracks", params={"search": "Doomed"}).json()["total"] == 0


def test_unsupported_control_is_rejected(client, mock_engine):
    # MusicGen genuinely cannot sing; the API must refuse rather than ignore lyrics.
    payload = generation_payload(model_id="musicgen-small", lyrics="la la", instrumental=False)
    response = client.post("/api/generate", json=payload)
    assert response.status_code == 400
    detail = response.json()["detail"].lower()
    assert "sing" in detail or "lyrics" in detail


def test_missing_prompt_is_rejected(client, mock_engine):
    response = client.post("/api/generate", json=generation_payload(prompt=""))
    assert response.status_code == 400
    assert "describe" in response.json()["detail"].lower()


def test_engine_failure_marks_job_failed(client, mock_engine, monkeypatch):
    from localsong.engines.base import EngineError
    from localsong.engines.mock import MockEngine

    def explode(self, request):
        raise EngineError("Simulated CUDA failure")

    monkeypatch.setattr(MockEngine, "generate", explode)
    job_id = client.post("/api/generate", json=generation_payload(title="Fails")).json()["id"]
    final = wait_for_job(client, job_id)
    assert final["status"] == "failed"
    assert "Simulated CUDA failure" in final["error"]
    assert client.get("/api/tracks", params={"search": "Fails"}).json()["total"] == 0


def test_generation_rejects_unknown_model(client, mock_engine):
    response = client.post("/api/generate", json=generation_payload(model_id="ghost"))
    assert response.status_code == 404


def test_job_history_and_delete(client, mock_engine):
    job_id = client.post("/api/generate", json=generation_payload(title="History")).json()["id"]
    wait_for_job(client, job_id)
    jobs = client.get("/api/jobs").json()
    assert any(item["id"] == job_id for item in jobs)

    deleted = client.delete(f"/api/jobs/{job_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    # The generated track survives job-history cleanup.
    assert client.get("/api/tracks", params={"search": "History"}).json()["total"] == 1
