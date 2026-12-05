"""Offline guarantees.

These are structural tests: they check that inference is configured to read only
local files and that nothing in the engine layer opens a socket.
"""

from __future__ import annotations

import os
from pathlib import Path

from localsong.config import CONFIG

ENGINE_DIR = Path(__file__).resolve().parents[1] / "localsong" / "engines"


def test_offline_env_is_set():
    if not CONFIG.offline:
        return
    assert os.environ.get("HF_HUB_OFFLINE") == "1"
    assert os.environ.get("TRANSFORMERS_OFFLINE") == "1"
    assert os.environ.get("HF_HUB_DISABLE_TELEMETRY") == "1"


def test_transformers_loading_is_local_only():
    source = (ENGINE_DIR / "musicgen.py").read_text(encoding="utf-8")
    assert "local_files_only=True" in source
    assert "trust_remote_code" not in source


def test_engines_never_use_network_clients():
    forbidden = ("import requests", "urllib.request", "http.client", "socket.socket")
    for path in ENGINE_DIR.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in source, f"{path.name} uses {token}"


def test_downloader_is_the_only_network_entry_point():
    source = (Path(__file__).resolve().parents[1] / "localsong" / "downloader.py").read_text(
        encoding="utf-8"
    )
    assert "_enable_network" in source
    assert "_restore_offline" in source
    assert "snapshot_download" in source


def test_missing_runtime_creates_actionable_error():
    from localsong.engines.acestep import AceStepEngine
    from localsong.engines.base import EngineContext
    from localsong.paths import build_layout
    from localsong.registry import get_spec

    layout = build_layout(Path("/tmp/localsong-offline-test"), Path("/tmp/localsong-offline-models"))
    spec = get_spec("heartmula-oss-3b")
    engine = AceStepEngine(
        EngineContext(
            spec=spec,
            family_root=layout.models,
            work_dir=layout.temp,
            layout=layout,
            device="cpu",
            profile="balanced",
        )
    )
    available, message = engine.runtime_available()
    if available:  # a full install may have these packages
        return
    assert "install_backend" in message or "Missing Python packages" in message


def test_model_catalogue_has_no_paid_or_cloud_endpoints():
    from localsong.registry import SPECS

    for spec in SPECS:
        assert "http" not in spec.repo_id
        assert "api." not in spec.repo_id
