"""Startup, health, hardware and storage endpoints."""

from __future__ import annotations

from pathlib import Path


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_status_reports_paths(client, layout):
    response = client.get("/api/system/status")
    assert response.status_code == 200
    body = response.json()
    assert Path(body["data_dir"]) == layout.data
    assert Path(body["models_dir"]) == layout.models
    assert body["host"] == "127.0.0.1"
    assert isinstance(body["missing_backend_packages"], list)


def test_hardware_detection(client):
    response = client.get("/api/system/hardware")
    assert response.status_code == 200
    body = response.json()
    assert body["cpu_name"]
    assert body["physical_cores"] >= 1
    assert body["logical_cores"] >= body["physical_cores"]
    assert body["ram_total_gb"] > 0
    assert body["recommended_device"] in {"cpu", "cuda", "rocm", "mps", "xpu"}
    assert "cpu" in body["acceleration_backends"]
    assert isinstance(body["gpus"], list)


def test_storage_and_version(client):
    storage = client.get("/api/system/storage")
    assert storage.status_code == 200
    assert "data_dir" in storage.json()

    version = client.get("/api/system/version")
    assert version.status_code == 200
    assert "backend_packages" in version.json()


def test_folder_listing_never_leaks_files(client, layout):
    (layout.data / "secret.txt").write_text("nope", encoding="utf-8")
    response = client.get("/api/system/folders", params={"path": str(layout.data)})
    assert response.status_code == 200
    names = [entry["name"] for entry in response.json()]
    assert "secret.txt" not in names
    assert "music" in names


def test_root_serves_hint_when_interface_missing(client):
    response = client.get("/")
    # A built interface returns HTML; without a build the API explains itself.
    assert response.status_code in {200, 503}
    if response.status_code == 503:
        assert "not built" in response.json()["detail"].lower()


def test_unknown_api_route_is_json_404(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code in {404, 405}
