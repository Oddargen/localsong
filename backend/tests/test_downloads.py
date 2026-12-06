"""Installed size and the manifest of a finished download.

Several GGUF models list one component per file while all of them live in the
same folder, so a naive per-component scan counted every file twice: a 0.58 GB
model reported 1.24 GB. Hugging Face's `.cache` bookkeeping folders were counted
as model files too.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

from localsong.downloader import DownloadManager, installed_size, manifest_path
from localsong.paths import build_layout
from localsong.registry import Component, ModelSpec


def _spec(components: tuple[Component, ...]) -> ModelSpec:
    return ModelSpec(
        id="test-gguf",
        display_name="Test GGUF",
        family="stable_audio",
        engine="",
        description="fixture",
        repo_id="owner/repo",
        approx_size_gb=0.6,
        license="test",
        license_url="https://example.invalid",
        capabilities=("text2music",),
        min_ram_gb=1,
        min_vram_gb=1,
        cpu_supported=True,
        required_package="none",
        runtime_modules=(),
        components=components,
    )


def _layout(tmp_path: Path):
    layout = build_layout(tmp_path / "data", tmp_path / "models").ensure()
    (layout.models / "stable-audio-3").mkdir(parents=True, exist_ok=True)
    return layout


def _write(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * size)


def test_shared_folder_is_counted_once_without_a_manifest(tmp_path):
    layout = _layout(tmp_path)
    _write(layout.models / "stable-audio-3" / "a.gguf", 1000)
    _write(layout.models / "stable-audio-3" / "b.gguf", 500)
    spec = _spec(
        (
            Component("owner/repo", ".", 0.001, "A", provides=("a.gguf",), patterns=("a.gguf",)),
            Component("owner/repo", ".", 0.001, "B", provides=("b.gguf",), patterns=("b.gguf",)),
        )
    )

    assert installed_size(layout, spec) == 1500


def test_manifest_ignores_duplicate_and_cache_entries(tmp_path):
    layout = _layout(tmp_path)
    path = manifest_path(layout, _spec(()))
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"path": "a.gguf", "size": 1000, "sha256": "0" * 64}
    path.write_text(
        json.dumps(
            {
                "model_id": "test-gguf",
                "components": [
                    {"repo_id": "owner/repo", "path": "M", "files": [entry]},
                    {"repo_id": "owner/repo", "path": "M", "files": [entry]},
                    {"repo_id": "owner/repo", "path": "M", "files": [
                        {"path": ".cache/huggingface/CACHEDIR.TAG", "size": 7, "sha256": "0" * 64}
                    ]},
                ],
            }
        ),
        "utf-8",
    )

    assert installed_size(layout, _spec(())) == 1000


def test_build_manifest_lists_each_file_once(tmp_path):
    layout = _layout(tmp_path)
    root = layout.models / "stable-audio-3"
    _write(root / "a.gguf", 1000)
    _write(root / "b.gguf", 500)
    _write(root / ".cache" / "huggingface" / "CACHEDIR.TAG", 7)
    spec = _spec(
        (
            Component("owner/repo", ".", 0.001, "A", provides=("a.gguf",), patterns=("a.gguf",)),
            Component("owner/repo", ".", 0.001, "B", provides=("b.gguf",), patterns=("b.gguf",)),
        )
    )

    manifest = DownloadManager(layout)._build_manifest(spec, threading.Event())
    paths = [entry["path"] for component in manifest["components"] for entry in component["files"]]

    assert sorted(paths) == ["a.gguf", "b.gguf"]
