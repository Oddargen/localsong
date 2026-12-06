"""Deleting one song must work while it plays, and runtimes install in-app.

Both cover a real failure of the shipped app: deleting a song that was being
streamed raised WinError 32 and returned 500, and a missing backend could only be
installed by copying a `pip install` line into a terminal.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from conftest import generation_payload, wait_for_job
from localsong import cleanup


def _make_track(client, title: str) -> dict:
    job = client.post("/api/generate", json=generation_payload(title=title)).json()
    final = wait_for_job(client, job["id"])
    assert final["status"] == "completed", final
    return client.get(f"/api/tracks/{final['track_id']}").json()


# -- deleting a single song --------------------------------------------------


def test_delete_while_the_song_is_streaming(client, mock_engine, layout):
    track = _make_track(client, "Playing Out Loud")
    audio = Path(layout.music) / f"{track['id']}.wav"
    assert audio.is_file()

    # An open handle stands in for the in-flight /audio response.
    handle = open(audio, "rb")
    try:
        response = client.delete(f"/api/tracks/{track['id']}")
    finally:
        handle.close()

    assert response.status_code == 204
    assert client.get(f"/api/tracks/{track['id']}").status_code == 404


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to unlink open files")
def test_locked_audio_is_queued_and_removed_on_the_next_sweep(
    client, mock_engine, layout
):
    track = _make_track(client, "Still Playing")
    audio = Path(layout.music) / f"{track['id']}.wav"

    handle = open(audio, "rb")
    try:
        assert client.delete(f"/api/tracks/{track['id']}").status_code == 204
        assert audio.exists(), "the locked file must stay on disk for now"
        assert str(audio) in cleanup.pending(layout)
    finally:
        handle.close()

    assert cleanup.sweep(layout) == 1
    assert not audio.exists()
    assert cleanup.pending(layout) == []


def test_cleanup_never_deletes_outside_the_data_folder(client, tmp_path, layout):
    outsider = tmp_path / "not-ours.txt"
    outsider.write_text("keep me", "utf-8")

    assert cleanup.delete_file(outsider, layout) is False
    assert outsider.exists()


def test_cleanup_removes_a_normal_file(client, layout):
    target = Path(layout.music) / "orphan.wav"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"RIFF")

    assert cleanup.delete_file(target, layout) is True
    assert not target.exists()


# -- installing runtimes from the app ---------------------------------------


def test_runtime_list_is_an_allow_list(client):
    payload = client.get("/api/system/runtimes").json()

    backends = {row["backend"] for row in payload["runtimes"]}
    assert {"torch", "musicgen", "acestep", "heartmula", "yue", "llm"} <= backends
    assert {"acestep_cpp", "audiocpp", "sa3_cpp"} <= backends
    assert payload["install"]["status"] in {"idle", "running", "succeeded", "failed"}


def test_install_rejects_anything_not_in_the_allow_list(client):
    response = client.post("/api/system/install", json={"backend": "rm -rf /"})

    assert response.status_code == 404
    assert "install recipe" in response.json()["detail"]


def test_install_refuses_to_start_twice(client, app):
    app.state.installer._state.status = "running"

    response = client.post("/api/system/install", json={"backend": "acestep"})

    assert response.status_code == 409
    app.state.installer._state.status = "idle"


def test_model_records_name_the_recipe_that_fixes_them(client):
    rows = client.get("/api/models").json()

    acestep = next(row for row in rows if row["spec"]["family"] == "acestep")
    assert acestep["install_backend"] == "acestep"
    # GGUF entries need a native runtime, so they name its install recipe.
    gguf = next(row for row in rows if row["spec"]["family"] == "acestep_gguf")
    assert gguf["install_backend"] == "acestep_cpp"
    minimax = next(row for row in rows if row["spec"]["id"] == "minimax-music3-gguf-q8")
    assert minimax["install_backend"] == "audiocpp"


def test_install_runs_the_recipe_commands(client, monkeypatch):
    from localsong import installer as module

    calls: list[list[str]] = []

    def fake_run(command, emit):
        calls.append(list(command))
        emit(f"ran {' '.join(command)}")
        return 0

    monkeypatch.setattr(module, "run_command", fake_run)
    monkeypatch.setattr(
        module,
        "plan",
        lambda key: [module.Command(("python", "-m", "pip", "install", "acestep"))],
    )
    monkeypatch.setattr(module, "module_present", lambda name: False)

    started = client.post("/api/system/install", json={"backend": "acestep"})
    assert started.status_code == 202

    deadline = time.time() + 5
    status = started.json()
    while status["status"] == "running" and time.time() < deadline:
        time.sleep(0.05)
        status = client.get("/api/system/install").json()

    assert status["status"] == "succeeded", status
    assert calls == [["python", "-m", "pip", "install", "acestep"]]
    assert any("pip install acestep" in line for line in status["lines"])


def test_install_reports_a_failure_honestly(client, monkeypatch):
    from localsong import installer as module

    monkeypatch.setattr(module, "run_command", lambda command, emit: 2)
    monkeypatch.setattr(
        module,
        "plan",
        lambda key: [module.Command(("python", "-m", "pip", "install", "nope"))],
    )

    assert client.post("/api/system/install", json={"backend": "heartmula"}).status_code == 202

    deadline = time.time() + 5
    status = client.get("/api/system/install").json()
    while status["status"] == "running" and time.time() < deadline:
        time.sleep(0.05)
        status = client.get("/api/system/install").json()

    assert status["status"] == "failed"
    assert status["exit_code"] == 2
    assert "could not be installed" in status["message"]
