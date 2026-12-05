"""Test fixtures.

Tests never touch the user's real data folder and never require a downloaded
checkpoint: the mock engine is registered only for the test process so the full
job pipeline (queue -> worker -> engine -> audio -> database -> library) can be
exercised honestly.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("LOCALSONG_TEST_MODE", "1")
# Generation tests must not depend on how much RAM this host happens to have free
# while the suite runs; the RAM gate is a separate concern.
os.environ.setdefault("LOCALSONG_MIN_FREE_RAM_MB", "0")

from fastapi.testclient import TestClient  # noqa: E402

from localsong.engines.mock import MockEngine  # noqa: E402
from localsong.main import create_app  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    application = create_app(
        data_dir=tmp_path / "data",
        models_dir=tmp_path / "models",
        start_workers=False,
    )
    return application


@pytest.fixture()
def client(app):
    # Every request carries the client header the API requires for mutations;
    # negative tests override or clear it explicitly.
    with TestClient(app, headers={"X-LocalSong-Client": "desktop"}) as test_client:
        yield test_client


@pytest.fixture()
def layout(app):
    return app.state.layout


def use_mock_engine(monkeypatch):
    """Route generation through the mock engine without a real checkpoint."""
    from localsong import downloader
    from localsong import manager as manager_module

    monkeypatch.setitem(
        __import__("localsong.engines", fromlist=["ENGINES"]).ENGINES, "mock", MockEngine
    )
    monkeypatch.setattr(manager_module, "create_engine", lambda ctx: MockEngine(ctx))
    monkeypatch.setattr(manager_module, "model_installed", lambda layout, spec: True)
    monkeypatch.setattr(downloader, "model_installed", lambda layout, spec: True)
    monkeypatch.setattr(
        manager_module.ModelManager,
        "compatibility",
        lambda self, spec, detected=None: ("ready", "mock runtime"),
    )


@pytest.fixture()
def mock_engine(app, monkeypatch):
    use_mock_engine(monkeypatch)
    app.state.queue.start()
    yield app.state.queue
    app.state.queue.shutdown()


def wait_for_job(client: TestClient, job_id: str, timeout: float = 40.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        response = client.get(f"/api/jobs/{job_id}")
        assert response.status_code == 200, response.text
        last = response.json()
        if last["status"] in {"completed", "failed", "cancelled"}:
            return last
        time.sleep(0.25)
    raise AssertionError(f"Job did not finish in {timeout}s: {last}")


def generation_payload(**overrides) -> dict:
    payload = {
        "mode": "simple",
        "model_id": "acestep-v15-turbo",
        "profile": "balanced",
        "title": "Test Song",
        "prompt": "warm analog synthwave with a driving beat",
        "lyrics": "",
        "negative_prompt": "",
        "genres": ["Synthwave"],
        "moods": ["Nostalgic"],
        "instruments": "",
        "bpm": 110,
        "key_scale": "",
        "language": "en",
        "vocal_style": "",
        "vocal_gender": "",
        "duration": 6,
        "instrumental": True,
        "advanced": {"batch_size": 1},
    }
    payload.update(overrides)
    return payload
