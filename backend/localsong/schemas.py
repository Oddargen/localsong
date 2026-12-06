"""Pydantic request/response contracts.

Only fields that a model actually supports are accepted per request; the engine
adapters validate capability support and reject the request with a clear error
instead of silently ignoring a control.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

GenerationMode = Literal["simple", "custom", "instrumental", "continue", "variation", "cover"]
QualityProfile = Literal["high", "balanced", "low_memory"]
JobStatus = Literal[
    "queued",
    "checking_hardware",
    "loading_model",
    "processing",
    "generating",
    "decoding_audio",
    "saving",
    "completed",
    "failed",
    "cancelled",
]


# ---------------------------------------------------------------------------
# System / hardware
# ---------------------------------------------------------------------------
class DiskInfo(BaseModel):
    path: str
    total_gb: float
    free_gb: float
    used_percent: float


class GpuInfo(BaseModel):
    name: str
    vendor: str
    vram_gb: float
    backend: str
    driver: str = ""


class HardwareInfo(BaseModel):
    cpu_name: str
    physical_cores: int
    logical_cores: int
    ram_total_gb: float
    ram_available_gb: float
    disks: list[DiskInfo]
    gpus: list[GpuInfo]
    torch_installed: bool
    torch_version: str = ""
    cuda_available: bool = False
    acceleration_backends: list[str]
    recommended_device: str
    platform: str
    python_version: str
    ffmpeg_available: bool
    ffmpeg_version: str = ""


class SystemStatus(BaseModel):
    version: str
    offline: bool
    allow_downloads: bool
    device: str
    host: str
    port: int
    data_dir: str
    models_dir: str
    pytorch_ready: bool
    missing_backend_packages: list[str]
    active_jobs: int
    queued_jobs: int
    loaded_model: str | None = None
    llm_ready: bool = False


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class ModelCheckpoint(BaseModel):
    id: str
    display_name: str
    family: str
    family_label: str
    description: str
    repo_id: str
    revision: str = "main"
    approx_size_gb: float
    license: str
    license_url: str
    license_note: str = ""
    capabilities: list[str]
    min_ram_gb: float
    min_vram_gb: float
    recommended_vram_gb: float = 0
    cpu_supported: bool
    supports_quantization: bool = False
    required_package: str
    components: list[str]
    notes: str = ""
    quality_rank: int = 50
    deprecated: bool = False


class ModelRecord(BaseModel):
    spec: ModelCheckpoint
    installed: bool = False
    path: str = ""
    size_bytes: int = 0
    installed_at: datetime | None = None
    source: str = ""
    verified: bool = False
    loaded: bool = False
    loadable: bool = False
    compatibility: str = "unknown"
    compatibility_reason: str = ""
    runtime_installed: bool = False
    runtime_hint: str = ""
    # Install recipe ("acestep", "torch", …) that fixes a missing runtime, if any.
    install_backend: str = ""


class DownloadCreate(BaseModel):
    model_id: str
    accept_size_gb: float = Field(0, description="Acknowledged download size")
    components: list[str] | None = None


class DownloadOut(BaseModel):
    id: str
    model_id: str
    status: str
    bytes_total: int
    bytes_done: int
    current_file: str
    error: str
    percent: float


class ModelImportRequest(BaseModel):
    model_id: str
    source_path: str


class LoadModelRequest(BaseModel):
    model_id: str
    profile: QualityProfile = "balanced"
    device: str | None = None


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------
class AdvancedSettings(BaseModel):
    steps: int | None = Field(None, ge=1, le=200)
    guidance_scale: float | None = Field(None, ge=0.0, le=30.0)
    temperature: float | None = Field(None, ge=0.0, le=2.0)
    top_k: int | None = Field(None, ge=0, le=500)
    top_p: float | None = Field(None, ge=0.0, le=1.0)
    batch_size: int | None = Field(None, ge=1, le=8)
    seed: int | None = Field(None, ge=-1, le=2**31 - 1)
    precision: Literal["auto", "fp32", "fp16", "bf16"] | None = None
    cpu_threads: int | None = Field(None, ge=1, le=256)
    gpu_offload: bool | None = None
    quantize: bool | None = None
    repaint_start: float | None = Field(None, ge=0)
    repaint_end: float | None = None
    cover_strength: float | None = Field(None, ge=0.0, le=1.0)


class GenerationRequest(BaseModel):
    mode: GenerationMode = "simple"
    model_id: str
    profile: QualityProfile = "balanced"

    title: str = ""
    prompt: str = ""
    lyrics: str = ""
    negative_prompt: str = ""

    genres: list[str] = Field(default_factory=list)
    moods: list[str] = Field(default_factory=list)
    instruments: str = ""
    bpm: int | None = Field(None, ge=30, le=300)
    key_scale: str = ""
    language: str = "en"
    vocal_style: str = ""
    vocal_gender: Literal["", "female", "male", "duet", "child"] = ""
    duration: float = Field(30, ge=3, le=480)
    instrumental: bool = False

    source_track_id: str | None = None
    source_upload_id: str | None = None
    seed: int | None = None

    advanced: AdvancedSettings = Field(default_factory=AdvancedSettings)

    @field_validator("prompt", "lyrics", "title")
    @classmethod
    def _trim(cls, value: str) -> str:
        return value.strip()

    def effective_instrumental(self) -> bool:
        return self.instrumental or self.mode == "instrumental"


class JobOut(BaseModel):
    id: str
    mode: str
    model_id: str
    engine: str
    profile: str
    status: JobStatus
    stage: str
    progress: float
    prompt: str
    error: str
    track_id: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    cancel_requested: bool
    log_tail: str = ""


# ---------------------------------------------------------------------------
# Tracks & playlists
# ---------------------------------------------------------------------------
class TrackOut(BaseModel):
    id: str
    title: str
    prompt: str
    lyrics: str
    model_id: str
    engine: str
    mode: str
    genres: list[str]
    moods: list[str]
    instruments: str
    bpm: int | None
    key_scale: str
    language: str
    vocal_style: str
    vocal_gender: str
    instrumental: bool
    duration: float
    sample_rate: int
    audio_format: str
    file_size: int
    seed: int | None
    profile: str
    status: str
    favorite: bool
    play_count: int
    created_at: datetime
    source_track_id: str | None
    job_id: str | None
    audio_url: str
    artwork_url: str
    waveform_url: str
    params: dict[str, Any] = Field(default_factory=dict)


class TrackUpdate(BaseModel):
    title: str | None = None
    lyrics: str | None = None
    favorite: bool | None = None
    genres: list[str] | None = None
    moods: list[str] | None = None


class TrackPage(BaseModel):
    items: list[TrackOut]
    total: int
    limit: int
    offset: int


class PlaylistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""


class PlaylistUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None


class PlaylistOut(BaseModel):
    id: str
    name: str
    description: str
    track_count: int
    duration: float
    created_at: datetime
    updated_at: datetime
    cover_urls: list[str] = Field(default_factory=list)


class PlaylistDetail(PlaylistOut):
    tracks: list[TrackOut] = Field(default_factory=list)


class PlaylistTrackAdd(BaseModel):
    track_id: str


# ---------------------------------------------------------------------------
# Lyrics
# ---------------------------------------------------------------------------
class LyricsCreate(BaseModel):
    title: str = "Untitled lyrics"
    body: str = ""
    language: str = "en"


class LyricsUpdate(BaseModel):
    title: str | None = None
    body: str | None = None
    language: str | None = None


class LyricsOut(BaseModel):
    id: str
    title: str
    body: str
    language: str
    created_at: datetime
    updated_at: datetime


class LyricsGenerateRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=800)
    language: str = "en"
    genres: list[str] = Field(default_factory=list)
    moods: list[str] = Field(default_factory=list)
    structure: str = "standard"
    explicit: bool = False
    max_tokens: int = Field(600, ge=100, le=2000)


# ---------------------------------------------------------------------------
# Settings / audio tools
# ---------------------------------------------------------------------------
class SettingsUpdate(BaseModel):
    values: dict[str, Any]


class ConvertRequest(BaseModel):
    track_id: str
    format: Literal["wav", "mp3", "flac"]
    sample_rate: int | None = None


class TrimRequest(BaseModel):
    track_id: str
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    keep_original: bool = True


class ExportResponse(BaseModel):
    path: str
    filename: str
    bytes: int
