"""YuE2 adapter - optional advanced backend.

YuE2 (m-a-p/YuE2-3B) plans a melody/chord score and realises it as a 48 kHz
stereo song. It is heavy (>=24 GB VRAM, BF16) and its weights are CC BY-NC 4.0
with an additional creator permission, so LocalSong flags the restriction in the
model card, the load dialog and every exported track's metadata.

Install (once, internet required):
    git clone https://github.com/multimodal-art-projection/YuE third_party/YuE2
    pip install third_party/YuE2
"""

from __future__ import annotations

import inspect
import shutil
import time
from pathlib import Path

from .base import (
    BaseEngine,
    EngineError,
    EngineOutput,
    GenerationCancelled,
    GenerationRequest,
    RuntimeMissing,
)

LICENSE_NOTICE = (
    "YuE2 model weights: CC BY-NC 4.0 with additional creator permission. "
    "Personal and creator use is allowed; commercial use by companies requires a licence."
)


class YuE2Engine(BaseEngine):
    family = "yue"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self._pipeline = None

    def load(self) -> None:
        self.require_runtime()
        try:
            from yue2 import YuE2Pipeline  # noqa: PLC0415
        except Exception as exc:  # noqa: BLE001
            raise RuntimeMissing(
                "The official YuE2 package is not installed. Run "
                f"`python tools/install_backend.py --backend yue` (import error: {exc})"
            ) from exc

        device = self.resolve_device_arg()
        if device == "cpu":
            raise EngineError(
                "YuE2 requires an NVIDIA GPU with 24 GB VRAM. This machine has no CUDA "
                "device, so YuE2 cannot run here. Choose ACE-Step 1.5 2B Turbo or MusicGen."
            )

        self.configure_threads()
        self.progress(None, f"Loading {self.spec.display_name}")
        model_ref = self._model_reference()
        try:
            kwargs = {"device": device}
            signature = inspect.signature(YuE2Pipeline.from_pretrained)
            if "device" not in signature.parameters and not any(
                p.kind is inspect.Parameter.VAR_KEYWORD for p in signature.parameters.values()
            ):
                kwargs = {}
            self._pipeline = YuE2Pipeline.from_pretrained(model_ref, **kwargs)
        except Exception as exc:  # noqa: BLE001
            raise EngineError(
                f"Could not load YuE2: {exc}. {LICENSE_NOTICE}"
            ) from exc

        self._loaded = True
        self._loaded_at = time.time()

    def _model_reference(self) -> str:
        """Prefer a local folder; fall back to the repository id in the HF cache."""
        local = self.ctx.family_root / "YuE2-3B"
        if local.is_dir() and any(local.iterdir()):
            return str(local)
        return self.spec.repo_id

    def unload(self) -> None:
        if not self._loaded:
            return
        close = getattr(self._pipeline, "__exit__", None)
        try:
            if close is not None:
                self._pipeline.__exit__(None, None, None)
        except Exception:  # noqa: BLE001
            pass
        self._pipeline = None
        self._loaded = False
        try:
            import gc

            import torch  # noqa: PLC0415

            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass

    def _call_pipeline(self, style: str, lyrics: str, seed: int):
        assert self._pipeline is not None
        kwargs: dict = {"style": style, "lyrics": lyrics, "seed": seed}
        if self.ctx.profile == "high":
            kwargs["cot"] = "full"
        elif self.ctx.profile == "low_memory":
            kwargs["cot"] = "off"

        signature = inspect.signature(self._pipeline.__call__)
        accepted = {
            key: value
            for key, value in kwargs.items()
            if key in signature.parameters
            or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in signature.parameters.values())
        }
        return self._pipeline(**accepted)

    def generate(self, request: GenerationRequest) -> EngineOutput:
        self.validate(request)
        if not self._loaded:
            self.load()

        if request.instrumental and not request.lyrics:
            raise EngineError(
                "YuE2 is a song model: provide lyrics (or use ACE-Step / MusicGen for "
                "instrumentals)."
            )

        self.check_cancel()
        style = self.composed_caption(request)
        lyrics = self.structured_lyrics(request.lyrics)
        seed = request.resolved_seed()
        job_dir = self.ctx.work_dir / "yue2"
        job_dir.mkdir(parents=True, exist_ok=True)

        self.progress(None, "Planning score and generating song with YuE2")
        try:
            song = self._call_pipeline(style, lyrics, seed)
        except GenerationCancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if "out of memory" in message.lower():
                raise EngineError(
                    "YuE2 ran out of VRAM (it needs about 24 GB). Free GPU memory or use "
                    "ACE-Step instead."
                ) from exc
            raise EngineError(f"YuE2 generation failed: {message}") from exc

        if self.ctx.cancel_event.is_set():
            raise GenerationCancelled("Generation cancelled.")

        self.progress(0.9, "Decoding 48 kHz audio")
        try:
            song.save_artifacts(str(job_dir))
        except Exception as exc:  # noqa: BLE001
            raise EngineError(f"YuE2 could not save its output: {exc}") from exc

        produced = None
        for pattern in ("audio.flac", "audio.wav", "*.flac", "*.wav"):
            matches = sorted(job_dir.glob(pattern))
            if matches:
                produced = matches[0]
                break
        if produced is None:
            raise EngineError("YuE2 finished without an audio artefact.")

        from .. import audio as audio_tools  # noqa: PLC0415

        destination = self.ctx.work_dir / "yue2-song.wav"
        meta = audio_tools.probe(produced)
        if produced.suffix.lower() == ".wav":
            shutil.copy2(produced, destination)
        else:
            audio_tools.convert(produced, destination, "wav", meta.sample_rate or 48000)

        return EngineOutput(
            audio_paths=[destination],
            sample_rate=meta.sample_rate or 48000,
            seeds=[seed],
            extra={"style": style, "license_notice": LICENSE_NOTICE},
        )
