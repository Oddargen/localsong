"""Engine contract shared by every model family.

An engine owns exactly one loaded checkpoint and exposes three operations:
`load`, `unload`, `generate`. Progress is reported only from measurements the
model actually gives us; when a backend cannot report real progress the stage
name is sent with `fraction=None` and the UI shows an indeterminate bar instead
of an invented percentage.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..paths import Layout
from ..registry import ModelSpec


class EngineError(RuntimeError):
    """A generation failed for a reason the user can act on."""


class UnsupportedControl(EngineError):
    """The request asked for a control this checkpoint does not implement."""


class GenerationCancelled(EngineError):
    """Raised when the user cancelled the job."""


class RuntimeMissing(EngineError):
    """The Python package that runs this model family is not installed."""


@dataclass
class GenerationRequest:
    """Fully resolved request handed to an engine."""

    mode: str = "simple"
    prompt: str = ""
    caption: str = ""
    lyrics: str = ""
    instrumental: bool = False
    title: str = ""
    genres: list[str] = field(default_factory=list)
    moods: list[str] = field(default_factory=list)
    instruments: str = ""
    duration: float = 30.0
    bpm: int | None = None
    key_scale: str = ""
    language: str = "en"
    vocal_style: str = ""
    vocal_gender: str = ""
    seed: int | None = None

    steps: int | None = None
    guidance_scale: float | None = None
    temperature: float | None = None
    top_k: int | None = None
    top_p: float | None = None
    batch_size: int = 1
    precision: str = "auto"
    cpu_threads: int | None = None
    gpu_offload: bool | None = None
    quantize: bool = False
    repaint_start: float | None = None
    repaint_end: float | None = None
    cover_strength: float | None = None

    source_audio: Path | None = None
    reference_audio: Path | None = None
    source_duration: float = 0.0

    def resolved_seed(self) -> int:
        if self.seed is not None and self.seed >= 0:
            return int(self.seed)
        return int.from_bytes(__import__("os").urandom(4), "little") % (2**31 - 1)


@dataclass
class EngineOutput:
    audio_paths: list[Path]
    sample_rate: int
    seeds: list[int] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def primary(self) -> Path:
        return self.audio_paths[0]


@dataclass
class EngineContext:
    spec: ModelSpec
    family_root: Path
    work_dir: Path
    layout: Layout
    device: str
    profile: str
    options: dict[str, Any] = field(default_factory=dict)
    cancel_event: threading.Event = field(default_factory=threading.Event)
    log: logging.Logger = field(default_factory=lambda: logging.getLogger("localsong.engine"))


class BaseEngine:
    """Shared plumbing: logging, cancellation, capability checks, prompt text."""

    family = "base"

    def __init__(self, ctx: EngineContext) -> None:
        self.ctx = ctx
        self.spec = ctx.spec
        self.log = ctx.log
        self._loaded = False
        self._loaded_at = 0.0

    # -- lifecycle ---------------------------------------------------------
    @property
    def loaded(self) -> bool:
        return self._loaded

    def load(self) -> None:  # pragma: no cover - implemented by subclasses
        raise NotImplementedError

    def unload(self) -> None:  # pragma: no cover - implemented by subclasses
        self._loaded = False

    def generate(self, request: GenerationRequest) -> EngineOutput:  # pragma: no cover
        raise NotImplementedError

    # -- helpers -----------------------------------------------------------
    def progress(self, fraction: float | None, stage: str) -> None:
        callback = self.ctx.options.get("progress")
        if callback:
            callback(fraction, stage)

    def check_cancel(self) -> None:
        if self.ctx.cancel_event.is_set():
            raise GenerationCancelled("Generation cancelled.")

    def timed(self, label: str):
        engine = self

        class _Timer:
            def __enter__(self):
                self.start = time.perf_counter()
                return self

            def __exit__(self, *_exc):
                engine.log.info("%s finished in %.1fs", label, time.perf_counter() - self.start)

        return _Timer()

    def validate(self, request: GenerationRequest) -> None:
        """Reject controls the checkpoint cannot honour, with a usable message."""
        capabilities = set(self.spec.capabilities)

        if request.batch_size > 1 and "batch" not in capabilities:
            # Most diffusion backends batch natively; ACE-Step and MusicGen do.
            if self.spec.family != "acestep":
                raise UnsupportedControl(
                    f"{self.spec.display_name} cannot generate more than one variation per run."
                )
        if request.quantize and not self.spec.supports_quantization:
            raise UnsupportedControl(
                f"{self.spec.display_name} does not ship a quantized inference path. "
                "Choose the Balanced or High profile instead."
            )
        if request.mode == "continue" and "continuation" not in capabilities:
            raise UnsupportedControl(
                f"{self.spec.display_name} does not support continuing an existing track."
            )
        if request.mode == "variation" and "variation" not in capabilities:
            raise UnsupportedControl(
                f"{self.spec.display_name} cannot create variations of an existing track."
            )
        if request.mode == "cover":
            if "cover" not in capabilities:
                raise UnsupportedControl(
                    f"{self.spec.display_name} cannot restyle an existing recording."
                )
            if request.source_audio is None:
                raise EngineError("Cover mode needs a source audio file.")
        if request.mode in {"continue", "variation"} and request.source_audio is None:
            raise EngineError("Choose an existing track for this mode.")
        if request.lyrics and "lyrics" not in capabilities and not request.instrumental:
            raise UnsupportedControl(
                f"{self.spec.display_name} cannot sing lyrics. Switch on instrumental mode, "
                "or pick a vocal-capable checkpoint."
            )
        if request.duration and "duration_control" not in capabilities:
            raise UnsupportedControl(
                f"{self.spec.display_name} does not accept an explicit duration."
            )

    def composed_caption(self, request: GenerationRequest) -> str:
        """Build the style text most lyric-conditioned backends expect."""
        parts = [request.prompt.strip()] if request.prompt.strip() else []
        if request.genres:
            parts.append("Genre: " + ", ".join(request.genres))
        if request.moods:
            parts.append("Mood: " + ", ".join(request.moods))
        if request.instruments:
            parts.append("Instruments: " + request.instruments)
        if request.vocal_style:
            parts.append("Vocals: " + request.vocal_style)
        if request.vocal_gender and not request.instrumental:
            parts.append(f"{request.vocal_gender} lead vocal")
        if request.bpm:
            parts.append(f"{request.bpm} BPM")
        if request.key_scale:
            parts.append(f"Key: {request.key_scale}")
        caption = ". ".join(part.rstrip(".") for part in parts if part)
        return caption or "instrumental music"

    def structured_lyrics(self, text: str) -> str:
        """ACE-Step and HeartMuLa read [Section] tags; normalise loose input."""
        lines = []
        for raw in (text or "").splitlines():
            line = raw.strip()
            if not line:
                lines.append("")
                continue
            lowered = line.lower().strip("[]: ")
            section_map = {
                "verse 1": "[Verse 1]",
                "verse1": "[Verse 1]",
                "verse 2": "[Verse 2]",
                "verse": "[Verse]",
                "pre-chorus": "[Pre-Chorus]",
                "prechorus": "[Pre-Chorus]",
                "chorus": "[Chorus]",
                "bridge": "[Bridge]",
                "final chorus": "[Final Chorus]",
                "outro": "[Outro]",
                "intro": "[Intro]",
            }
            if lowered in section_map and not line.startswith("["):
                lines.append(section_map[lowered])
            else:
                lines.append(line)
        return "\n".join(lines).strip()

    def runtime_available(self) -> tuple[bool, str]:
        import importlib.util

        missing = [
            module
            for module in self.spec.runtime_modules
            if importlib.util.find_spec(module) is None
        ]
        if missing:
            return False, (
                f"Missing Python packages: {', '.join(missing)}. "
                f"Run: python tools/install_backend.py --backend {self.spec.family}"
            )
        return True, ""

    def require_runtime(self) -> None:
        ok, message = self.runtime_available()
        if not ok:
            raise RuntimeMissing(message)

    def resolve_device_arg(self) -> str:
        """Translate our device name into what the libraries expect."""
        device = (self.ctx.device or "cpu").lower()
        if device in {"cuda", "rocm"}:
            return "cuda"
        if device == "mps":
            return "mps"
        if device == "xpu":
            return "xpu"
        return "cpu"

    def torch_dtype(self):
        import torch  # noqa: PLC0415

        precision = (self.ctx.options.get("precision") or "auto").lower()
        device = self.resolve_device_arg()
        if precision == "fp32":
            return torch.float32
        if precision == "fp16":
            return torch.float16
        if precision == "bf16":
            return torch.bfloat16
        if device == "cpu":
            return torch.float32
        if device == "cuda":
            major = 0
            try:
                major = torch.cuda.get_device_capability(0)[0]
            except Exception:  # noqa: BLE001
                pass
            return torch.bfloat16 if major >= 8 else torch.float16
        return torch.float32

    def configure_threads(self) -> int:
        threads = self.ctx.options.get("cpu_threads") or 0
        if threads <= 0:
            return 0
        try:
            import torch  # noqa: PLC0415

            torch.set_num_threads(int(threads))
            torch.set_num_interop_threads(max(1, min(2, int(threads))))
        except Exception:  # noqa: BLE001 - interop threads can only be set once
            try:
                import torch  # noqa: PLC0415

                torch.set_num_threads(int(threads))
            except Exception:  # noqa: BLE001
                pass
        return int(threads)


ProgressCallback = Callable[[float | None, str], None]
