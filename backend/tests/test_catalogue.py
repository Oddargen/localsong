"""Catalogued releases that ship without an inference adapter.

These entries exist so the weights can be downloaded, verified and deleted with
the same manager as everything else. They must never be advertised as runnable:
the manager reports `adapter_missing`, the recommendation never picks them, and
the generation pre-flight refuses them instead of queueing a job that must fail.
"""

from __future__ import annotations

from fnmatch import fnmatch
from pathlib import Path

import pytest

from localsong import registry
from localsong.engines.base import EngineError
from localsong.generation.builder import check_capabilities
from localsong.manager import ModelManager
from localsong.paths import build_layout
from localsong.schemas import GenerationRequest as ApiRequest

CATALOGUE_IDS = (
    "minimax-music3",
    "acestep-v1-3-5b",
    "stable-audio-3-small-music",
)


@pytest.mark.parametrize("model_id", CATALOGUE_IDS)
def test_entry_is_catalogued_but_not_runnable(model_id: str) -> None:
    spec = registry.get_spec(model_id)

    assert spec.repo_id in {
        "MiniMaxAI/MiniMax-Music3",
        "ACE-Music/ACE-Step-v1-3.5B",
        "stabilityai/stable-audio-3-small-music",
    }
    assert spec.license and spec.license_url.startswith("http")
    assert spec.capabilities
    assert spec.components
    assert not registry.adapter_available(spec)
    assert "Catalogue entry only" in spec.notes


@pytest.mark.parametrize("model_id", CATALOGUE_IDS)
def test_catalogue_sizes_match_their_components(model_id: str) -> None:
    spec = registry.get_spec(model_id)
    listed = sum(component.size_gb for component in spec.components)

    assert listed == pytest.approx(spec.approx_size_gb, abs=0.15)


def test_gguf_components_download_only_their_files() -> None:
    for model_id in (
        "acestep-gguf-turbo-q8",
        "ace-music-v1-flash-gguf-q8",
        "ace-music-v1-flash-gguf-q4",
        "minimax-music3-gguf-q8",
        "moss-soundeffect-v2-gguf-q8",
        "moss-soundeffect-v2-gguf-bf16",
        "stable-audio-3-small-music-gguf-q8",
    ):
        spec = registry.get_spec(model_id)
        for component in spec.components:
            assert component.patterns, f"{model_id}:{component.label} has no pattern"
            for needed in component.provides:
                assert any(fnmatch(needed, pattern) for pattern in component.patterns), (
                    f"{model_id}:{needed}"
                )
            for pattern in component.patterns:
                assert pattern.endswith(".gguf") or pattern.endswith(".json")


def test_gated_repository_is_declared() -> None:
    assert registry.get_spec("stable-audio-3-small-music").hf_gated is True
    assert registry.get_spec("minimax-music3").hf_gated is False


def test_manager_reports_adapter_missing(tmp_path: Path) -> None:
    manager = ModelManager(build_layout(tmp_path / "data", tmp_path / "models").ensure())
    spec = registry.get_spec("minimax-music3")

    compatibility, reason = manager.compatibility(spec)

    assert compatibility == "adapter_missing"
    assert "no inference adapter" in reason


def test_generation_pre_flight_refuses_catalogue_only_models() -> None:
    spec = registry.get_spec("acestep-v1-3-5b")

    with pytest.raises(EngineError) as caught:
        check_capabilities(
            ApiRequest(model_id=spec.id, prompt="warm lo-fi beat", instrumental=True),
            spec,
        )
    assert "not runnable in this build" in str(caught.value)


def test_installed_check_does_not_hide_the_adapter_refusal(tmp_path: Path) -> None:
    """A user must not be told to download 53 GB for a model that cannot run."""
    from localsong.downloader import model_installed
    from localsong.generation.queue import GenerationQueue

    layout = build_layout(tmp_path / "data", tmp_path / "models").ensure()
    queue = GenerationQueue(ModelManager(layout), layout, workers=0)
    spec = registry.get_spec("minimax-music3")

    assert not model_installed(layout, spec)
    with pytest.raises(EngineError) as caught:
        queue.submit(None, ApiRequest(model_id=spec.id, prompt="ambient", instrumental=True))
    assert "no inference adapter" in str(caught.value)


def test_recommendation_skips_catalogue_only_entries() -> None:
    # A machine big enough for the 53 GB MiniMax set must still be offered a
    # runnable checkpoint.
    choice = registry.recommended_for_hardware(vram_gb=48, ram_gb=64, cpu_only=False)

    assert registry.adapter_available(choice)
