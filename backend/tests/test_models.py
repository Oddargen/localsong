"""Model registry integrity and manager behaviour that needs no weights."""

from __future__ import annotations

import pytest

from localsong import registry
from localsong.hardware import Hardware
from localsong.manager import ModelManager
from localsong.paths import build_layout


def test_every_spec_is_complete():
    for spec in registry.SPECS:
        assert spec.display_name
        assert spec.repo_id
        assert spec.approx_size_gb > 0
        assert spec.license
        assert spec.license_url.startswith("http")
        assert spec.capabilities, spec.id
        assert spec.components, spec.id
        # "" marks a catalogue-only entry: downloadable, but with no adapter.
        assert spec.engine in {
            "",
            "acestep",
            "acestep_gguf",
            "ace_music_gguf",
            "heartmula",
            "minimax_gguf",
            "moss_soundeffect_gguf",
            "musicgen",
            "stable_audio_gguf",
            "yue2",
        }
        assert registry.adapter_available(spec) is bool(spec.engine)
        if spec.runtime_binaries:
            assert not spec.runtime_modules, spec.id
        assert spec.min_ram_gb > 0
        assert spec.quality_rank > 0


def test_non_commercial_licences_are_declared():
    yue = registry.get_spec("yue2-3b")
    assert "NC" in yue.license or "non-commercial" in yue.license_note.lower()
    assert "commercial" in yue.license_note.lower()
    for spec in registry.by_family("musicgen"):
        assert "NC" in spec.license


def test_musicgen_is_not_advertised_as_vocal():
    for spec in registry.by_family("musicgen"):
        assert "vocals" not in spec.capabilities
        assert "lyrics" not in spec.capabilities


def test_ace_step_xl_is_not_marked_cpu_capable():
    for spec in registry.by_family("acestep"):
        if "xl" in spec.id:
            assert spec.cpu_supported is False


def test_unknown_model_lookup_raises():
    with pytest.raises(KeyError):
        registry.get_spec("not-a-model")


def _hardware(vram: float, ram: float, gpus=True) -> Hardware:
    from localsong.hardware import Gpu

    return Hardware(
        cpu_name="Test CPU",
        physical_cores=2,
        logical_cores=4,
        ram_total_gb=ram,
        ram_available_gb=ram * 0.8,
        gpus=[Gpu(name="Test GPU", vendor="NVIDIA", vram_gb=vram, backend="cuda")] if gpus else [],
        acceleration_backends=["cpu", "cuda"] if gpus else ["cpu"],
    )


def test_compatibility_without_gpu_requires_cpu_capable_model(tmp_path):
    manager = ModelManager(build_layout(tmp_path / "data", tmp_path / "models"))
    xl = registry.get_spec("acestep-v15-xl-sft")
    turbo = registry.get_spec("acestep-v15-turbo")

    state, reason = manager.compatibility(xl, _hardware(0, 32, gpus=False))
    # Without the runtime installed that is the first blocker; once it exists the
    # missing GPU is. Either way XL must never be reported as runnable here.
    assert state in {"gpu_required", "runtime_missing"}
    if state == "gpu_required":
        assert "GPU" in reason

    assert manager.compatibility(turbo, _hardware(0, 32, gpus=False))[0] in {
        "ready",
        "runtime_missing",
    }
    state, _ = manager.compatibility(turbo, _hardware(0, 32, gpus=False))
    # Runtime may be absent in the test environment; both outcomes are honest.
    assert state in {"ready", "runtime_missing"}


def test_compatibility_flags_small_vram(tmp_path):
    manager = ModelManager(build_layout(tmp_path / "data", tmp_path / "models"))
    spec = registry.get_spec("acestep-v15-xl-sft")
    state, reason = manager.compatibility(spec, _hardware(6, 32))
    assert state in {"vram_low", "runtime_missing"}
    if state == "vram_low":
        assert "12" in reason


def test_api_lists_models_without_installing_anything(client):
    response = client.get("/api/models")
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == len(registry.SPECS)
    assert all(row["installed"] is False for row in rows)
    assert all(row["spec"]["license"] for row in rows)
    families = {row["spec"]["family"] for row in rows}
    assert {"acestep", "heartmula", "yue", "musicgen"} <= families


def test_download_requires_size_confirmation(client):
    response = client.post(
        "/api/models/download",
        json={"model_id": "acestep-v15-turbo", "accept_size_gb": 0},
    )
    assert response.status_code == 400
    assert "confirm" in response.json()["detail"].lower()


def test_unknown_model_endpoints_404(client):
    assert client.get("/api/models/nope").status_code == 404
    assert client.post("/api/models/nope/load", json={"model_id": "nope"}).status_code == 404
    assert client.delete("/api/models/nope").status_code == 404
