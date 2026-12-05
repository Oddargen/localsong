"""HeartMuLa adapter (official heartlib pipeline).

HeartMuLa takes a tag string plus section-tagged lyrics and returns a full song.
The official example passes *file paths* to the pipeline, so this adapter writes
the lyrics and tags next to the job and hands over those paths.

Install (once, internet required):
    git clone https://github.com/HeartMuLa/heartlib third_party/heartlib
    pip install -e third_party/heartlib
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

IMPORT_CANDIDATES = (
    "heartlib",
    "heartlib.pipelines",
    "heartlib.pipeline",
    "heartlib.generate",
)


class HeartMuLaEngine(BaseEngine):
    family = "heartmula"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self._pipeline = None

    # -- paths -------------------------------------------------------------
    def checkpoint_root(self) -> Path:
        return self.ctx.family_root

    def _mula_version(self) -> str:
        # heartlib selects the 3B architecture; the RL checkpoint uses it too.
        return "3B"

    def _import_pipeline(self):
        import importlib

        errors: list[str] = []
        for module_name in IMPORT_CANDIDATES:
            try:
                module = importlib.import_module(module_name)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{module_name}: {exc}")
                continue
            for attr in ("HeartMuLaGenPipeline", "HeartMuLaPipeline"):
                pipeline_cls = getattr(module, attr, None)
                if pipeline_cls is not None:
                    return pipeline_cls
        raise RuntimeMissing(
            "The official HeartMuLa package (heartlib) is not importable. Run "
            "`python tools/install_backend.py --backend heartmula`. "
            f"Tried: {'; '.join(errors[:3])}"
        )

    # -- lifecycle ---------------------------------------------------------
    def load(self) -> None:
        self.require_runtime()
        root = self.checkpoint_root()
        required = [root / "HeartCodec-oss", root / "HeartMuLa-oss-3B"]
        missing = [path.name for path in required if not path.is_dir()]
        if missing:
            raise EngineError(
                f"Missing HeartMuLa components: {', '.join(missing)} in {root}. "
                "Download the checkpoint from the Models page first."
            )

        import torch  # noqa: PLC0415

        pipeline_cls = self._import_pipeline()
        self.configure_threads()
        device = self.resolve_device_arg()
        if device == "cpu":
            raise EngineError(
                "HeartMuLa's official pipeline expects a CUDA device. This machine has no "
                "supported GPU, so this checkpoint cannot run here. Try ACE-Step 1.5 2B "
                "Turbo (CPU-capable) or MusicGen Small instead."
            )

        dtype = self.torch_dtype()
        self.progress(None, f"Loading {self.spec.display_name}")

        kwargs = {
            "device": {"mula": torch.device(device), "codec": torch.device(device)},
            "dtype": {"mula": dtype, "codec": torch.float32},
            "version": self._mula_version(),
            "lazy_load": True,
        }
        signature = inspect.signature(pipeline_cls.from_pretrained)
        accepted = {
            key: value
            for key, value in kwargs.items()
            if key in signature.parameters
            or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in signature.parameters.values())
        }
        try:
            self._pipeline = pipeline_cls.from_pretrained(str(root), **accepted)
        except Exception as exc:  # noqa: BLE001
            raise EngineError(f"Could not load HeartMuLa: {exc}") from exc

        self._loaded = True
        self._loaded_at = time.time()

    def unload(self) -> None:
        if not self._loaded:
            return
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

    # -- generation --------------------------------------------------------
    def generate(self, request: GenerationRequest) -> EngineOutput:
        self.validate(request)
        if not self._loaded:
            self.load()

        assert self._pipeline is not None
        self.check_cancel()

        seed = request.resolved_seed()
        try:
            import torch  # noqa: PLC0415

            torch.manual_seed(seed)
        except Exception:  # noqa: BLE001
            pass

        tags = self.composed_caption(request)
        lyrics = self.structured_lyrics(request.lyrics) if not request.instrumental else "[Instrumental]"
        if not request.instrumental and not lyrics:
            raise EngineError(
                "HeartMuLa is a lyrics-to-song model. Write lyrics in the studio, or switch "
                "on instrumental mode and use ACE-Step / MusicGen instead."
            )

        job_dir = self.ctx.work_dir / "heartmula"
        job_dir.mkdir(parents=True, exist_ok=True)
        lyrics_file = job_dir / "lyrics.txt"
        tags_file = job_dir / "tags.txt"
        lyrics_file.write_text(lyrics, encoding="utf-8")
        tags_file.write_text(tags, encoding="utf-8")
        target = job_dir / "song.wav"

        max_ms = int(max(10.0, min(240.0, request.duration)) * 1000)
        self.progress(None, "Generating song with HeartMuLa")

        call_kwargs = {
            "max_audio_length_ms": max_ms,
            "save_path": str(target),
            "topk": int(request.top_k) if request.top_k else 50,
            "temperature": float(request.temperature) if request.temperature is not None else 1.0,
            "cfg_scale": float(request.guidance_scale) if request.guidance_scale is not None else 3.0,
        }
        if request.seed is not None and request.seed >= 0:
            call_kwargs["seed"] = int(request.seed)

        call_signature = inspect.signature(self._pipeline.__call__)
        call_kwargs = {
            key: value
            for key, value in call_kwargs.items()
            if key in call_signature.parameters
            or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in call_signature.parameters.values())
        }

        try:
            with __import__("torch").no_grad():
                self._pipeline(
                    {"lyrics": str(lyrics_file), "tags": str(tags_file)},
                    **call_kwargs,
                )
        except GenerationCancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if "out of memory" in message.lower():
                raise EngineError(
                    "HeartMuLa ran out of GPU memory. Close other GPU apps or pick a "
                    "smaller checkpoint."
                ) from exc
            raise EngineError(f"HeartMuLa generation failed: {message}") from exc

        # The pipeline cannot be interrupted mid-inference; honour a cancel that
        # arrived during generation by discarding the result.
        if self.ctx.cancel_event.is_set():
            target.unlink(missing_ok=True)
            raise GenerationCancelled("Generation cancelled.")

        produced = self._find_output(job_dir, target)
        if produced is None:
            raise EngineError("HeartMuLa finished without writing an audio file.")

        from .. import audio as audio_tools  # noqa: PLC0415

        destination = self.ctx.work_dir / "heartmula-song.wav"
        if produced.suffix.lower() == ".wav":
            shutil.copy2(produced, destination)
            sample_rate = audio_tools.probe(destination).sample_rate or 48000
        else:
            meta = audio_tools.probe(produced)
            audio_tools.convert(produced, destination, "wav", meta.sample_rate or 48000)
            sample_rate = meta.sample_rate or 48000

        self.progress(0.95, "Song ready")
        return EngineOutput(
            audio_paths=[destination],
            sample_rate=sample_rate,
            seeds=[seed],
            extra={"tags": tags},
        )

    @staticmethod
    def _find_output(job_dir: Path, expected: Path) -> Path | None:
        if expected.is_file() and expected.stat().st_size > 1024:
            return expected
        for candidate in sorted(job_dir.glob("*")):
            if candidate.suffix.lower() in {".wav", ".mp3", ".flac", ".ogg"}:
                return candidate
        return None
