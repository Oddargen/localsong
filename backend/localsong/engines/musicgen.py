"""MusicGen adapter (Meta AudioCraft) through Hugging Face Transformers.

MusicGen is an instrumental model: it composes music from a text prompt (and,
for the melody checkpoint, an input melody). It does not sing lyrics, so the
adapter refuses lyric requests instead of producing wordless "vocals".

Real progress comes from a generation callback: MusicGen emits EnCodec frames
at 50 Hz, so the number of decoding steps maps directly to seconds of audio.
"""

from __future__ import annotations

import math
import time
from pathlib import Path

from .base import (
    BaseEngine,
    EngineError,
    EngineOutput,
    GenerationRequest,
    RuntimeMissing,
)

FRAME_RATE = 50  # EnCodec frames per second used by MusicGen
MAX_SECONDS = 30.0  # MusicGen is trained on 30 s windows


class MusicGenEngine(BaseEngine):
    family = "musicgen"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self._model = None
        self._processor = None
        self._sample_rate = 32000
        self._is_melody = "melody" in self.spec.id
        self._generated_tokens = 0
        self._target_tokens = 0

    def model_dir(self) -> Path:
        component = self.spec.components[0]
        return self.ctx.family_root / component.folder

    def load(self) -> None:
        self.require_runtime()
        directory = self.model_dir()
        if not directory.is_dir():
            raise EngineError(
                f"MusicGen is not downloaded yet. Expected weights in {directory}. "
                "Open Models and download this checkpoint first."
            )

        try:
            import torch  # noqa: PLC0415
            from transformers import (  # noqa: PLC0415
                AutoProcessor,
                MusicgenForConditionalGeneration,
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeMissing(
                "Transformers/PyTorch are missing. Run "
                f"`python tools/install_backend.py --backend musicgen` (import error: {exc})"
            ) from exc

        model_cls = MusicgenForConditionalGeneration
        if self._is_melody:
            from transformers import MusicgenMelodyForConditionalGeneration  # noqa: PLC0415

            model_cls = MusicgenMelodyForConditionalGeneration

        self.configure_threads()
        dtype = self.torch_dtype()
        self.progress(None, f"Loading {self.spec.display_name}")

        try:
            self._processor = AutoProcessor.from_pretrained(
                str(directory), local_files_only=True
            )
            self._model = model_cls.from_pretrained(
                str(directory),
                torch_dtype=dtype,
                low_cpu_mem_usage=True,
                local_files_only=True,
            )
            device = self.resolve_device_arg()
            self._model.to(device)
            self._model.eval()
        except OSError as exc:
            raise EngineError(
                "The MusicGen weights are incomplete or corrupt. Re-download them from "
                f"the Models page. ({exc})"
            ) from exc
        except Exception as exc:  # noqa: BLE001
            raise EngineError(f"Could not load MusicGen: {exc}") from exc

        try:
            self._sample_rate = int(self._model.config.audio_encoder.sampling_rate)
        except Exception:  # noqa: BLE001
            self._sample_rate = 32000

        self._loaded = True
        self._loaded_at = time.time()

    def unload(self) -> None:
        if not self._loaded:
            return
        self._model = None
        self._processor = None
        self._loaded = False
        try:
            import gc

            import torch  # noqa: PLC0415

            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass

    def generate(self, request: GenerationRequest) -> EngineOutput:
        self.validate(request)
        if not self._loaded:
            self.load()

        assert self._model is not None and self._processor is not None
        import torch  # noqa: PLC0415

        if request.duration > MAX_SECONDS + 0.5:
            raise EngineError(
                f"MusicGen generates at most {int(MAX_SECONDS)} seconds per run. "
                "Shorten the duration, or use ACE-Step / HeartMuLa for full-length songs."
            )

        seed = request.resolved_seed()
        torch.manual_seed(seed)
        caption = self.composed_caption(request)

        batch = max(1, min(4, request.batch_size))
        prompts = [caption] * batch
        max_new_tokens = max(64, int(math.ceil(request.duration * FRAME_RATE)))
        self._target_tokens = max_new_tokens
        self._generated_tokens = 0

        processor_kwargs: dict = {
            "text": prompts,
            "padding": True,
            "return_tensors": "pt",
        }
        melody_source = request.source_audio if self._is_melody else None
        if melody_source is not None:
            processor_kwargs["audio"] = str(melody_source)
            processor_kwargs["sampling_rate"] = 32000

        try:
            inputs = self._processor(**processor_kwargs)
        except TypeError:
            # Older processors have no audio argument; fall back to text only.
            inputs = self._processor(
                text=prompts, padding=True, return_tensors="pt"
            )
        device = self.resolve_device_arg()
        inputs = {key: value.to(device) if hasattr(value, "to") else value for key, value in inputs.items()}

        generate_kwargs: dict = {
            "max_new_tokens": max_new_tokens,
            "do_sample": True,
            "guidance_scale": (
                float(request.guidance_scale) if request.guidance_scale is not None else 3.0
            ),
            "temperature": (
                float(request.temperature) if request.temperature is not None else 1.0
            ),
        }
        if request.top_k:
            generate_kwargs["top_k"] = int(request.top_k)
        if request.top_p:
            generate_kwargs["top_p"] = float(request.top_p)

        # Real progress: one callback per EnCodec frame batch actually decoded.
        engine = self

        class _ProgressCriteria:
            def __call__(self, input_ids, scores, **kwargs):
                engine._generated_tokens = int(input_ids.shape[-1])
                fraction = min(0.98, engine._generated_tokens / max(1, engine._target_tokens))
                seconds = engine._generated_tokens / FRAME_RATE
                engine.progress(
                    0.05 + fraction * 0.85,
                    f"Composing audio - {seconds:.1f}s / {request.duration:.0f}s",
                )
                engine.check_cancel()
                return False

        try:
            from transformers import StoppingCriteriaList  # noqa: PLC0415

            generate_kwargs["stopping_criteria"] = StoppingCriteriaList([_ProgressCriteria()])
        except Exception:  # noqa: BLE001
            self.progress(None, "Composing audio")

        self.progress(0.05, "Composing audio")
        try:
            with torch.no_grad():
                audio_values = self._model.generate(**inputs, **generate_kwargs)
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            if "out of memory" in message.lower():
                raise EngineError(
                    "Ran out of memory. Try MusicGen Small, a shorter duration, or the "
                    "Low memory profile."
                ) from exc
            raise EngineError(f"MusicGen generation failed: {message}") from exc

        self.progress(0.92, "Writing audio")
        self.check_cancel()

        import numpy as np  # noqa: PLC0415
        import soundfile as sf  # noqa: PLC0415

        outputs = audio_values.detach().to("cpu").float().numpy()
        if outputs.ndim == 2:
            outputs = outputs[:, None, :]

        paths: list[Path] = []
        seeds: list[int] = []
        for index in range(outputs.shape[0]):
            samples = np.clip(outputs[index, 0], -1.0, 1.0)
            destination = self.ctx.work_dir / f"musicgen-{index}.wav"
            sf.write(str(destination), samples, self._sample_rate, subtype="FLOAT")
            paths.append(destination)
            seeds.append(seed + index)

        if not paths:
            raise EngineError("MusicGen produced no audio.")

        return EngineOutput(
            audio_paths=paths,
            sample_rate=self._sample_rate,
            seeds=seeds,
            extra={"caption": caption, "tokens": self._generated_tokens},
        )
