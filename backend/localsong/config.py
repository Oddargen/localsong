"""Environment configuration.

Values here are the *bootstrap* configuration: they are read once at import and
cannot change while the server runs. User-editable preferences (model folder,
output format, device, threads, appearance) live in the `settings` table and are
resolved by `localsong.settings_store`, which layers DB values over these.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from .paths import PROJECT_ROOT, Layout, build_layout

load_dotenv(PROJECT_ROOT / ".env", override=False)


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _path(name: str) -> Path | None:
    raw = os.environ.get(name, "").strip()
    return Path(raw).expanduser() if raw else None


@dataclass(frozen=True)
class Config:
    host: str = field(default_factory=lambda: os.environ.get("LOCALSONG_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _int("LOCALSONG_PORT", 8420))
    dev_port: int = field(default_factory=lambda: _int("LOCALSONG_DEV_PORT", 5173))

    output_format: str = field(
        default_factory=lambda: os.environ.get("LOCALSONG_OUTPUT_FORMAT", "wav").lower()
    )
    sample_rate: int = field(default_factory=lambda: _int("LOCALSONG_SAMPLE_RATE", 48000))

    device: str = field(default_factory=lambda: os.environ.get("LOCALSONG_DEVICE", "auto").lower())
    cpu_threads: int = field(default_factory=lambda: _int("LOCALSONG_CPU_THREADS", 0))
    max_concurrent_jobs: int = field(
        default_factory=lambda: max(1, _int("LOCALSONG_MAX_CONCURRENT_JOBS", 1))
    )
    default_profile: str = field(
        default_factory=lambda: os.environ.get("LOCALSONG_QUALITY_PROFILE", "balanced")
    )
    min_free_ram_mb: int = field(default_factory=lambda: _int("LOCALSONG_MIN_FREE_RAM_MB", 1024))

    offline: bool = field(default_factory=lambda: _bool("LOCALSONG_OFFLINE", True))
    allow_downloads: bool = field(default_factory=lambda: _bool("LOCALSONG_ALLOW_DOWNLOADS", True))
    download_source: str = field(
        default_factory=lambda: os.environ.get("LOCALSONG_DOWNLOAD_SOURCE", "huggingface").lower()
    )
    hf_token: str = field(default_factory=lambda: os.environ.get("HF_TOKEN", "").strip())

    ffmpeg: str = field(default_factory=lambda: os.environ.get("LOCALSONG_FFMPEG", "").strip())
    ffprobe: str = field(default_factory=lambda: os.environ.get("LOCALSONG_FFPROBE", "").strip())

    llm_model: str = field(default_factory=lambda: os.environ.get("LOCALSONG_LLM_MODEL", "").strip())
    llm_threads: int = field(default_factory=lambda: _int("LOCALSONG_LLM_THREADS", 0))

    secret: str = field(default_factory=lambda: os.environ.get("LOCALSONG_SECRET", "").strip())

    data_dir: Path | None = field(default_factory=lambda: _path("LOCALSONG_DATA_DIR"))
    models_dir: Path | None = field(default_factory=lambda: _path("LOCALSONG_MODELS_DIR"))

    test_mode: bool = field(default_factory=lambda: _bool("LOCALSONG_TEST_MODE", False))

    def layout(self, models_dir: Path | None = None) -> Layout:
        return build_layout(self.data_dir, models_dir or self.models_dir)


CONFIG = Config()

# Hugging Face libraries consult these at import time. Setting them here (before
# any model module is imported) is what makes "loaded a model" never reach the
# network. The download manager overrides them per-process when it needs HTTP.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
os.environ.setdefault("DO_NOT_TRACK", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
if CONFIG.offline:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("HF_DATASETS_OFFLINE", "1")
    # Some model repos still phone home for "version checks"; these stop it.
    os.environ.setdefault("DIFFUSERS_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
