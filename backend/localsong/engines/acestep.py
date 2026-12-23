"""ACE-Step 1.5 adapter - the primary backend.

Uses the official `acestep` package exactly as documented:
`AceStepHandler.initialize_service` + `LLMHandler.initialize` +
`acestep.inference.generate_music`. There is no re-implementation of the model
here; the adapter only maps LocalSong requests onto `GenerationParams` and
translates the returned audio into files.

Install (once, internet required):
    git clone https://github.com/ACE-Step/ACE-Step-1.5 third_party/ACE-Step-1.5
    pip install -e third_party/ACE-Step-1.5
or `python tools/install_backend.py --backend acestep`.
"""

from __future__ import annotations

import inspect
import shutil
import time
from pathlib import Path
from typing import Any

from .base import (
    BaseEngine,
    EngineError,
    EngineOutput,
    GenerationCancelled,
    GenerationRequest,
    RuntimeMissing,
)

# Profile -> (inference steps override, lm size preference)
PROFILE_DEFAULTS = {
    "high": {"steps": None, "lm": ("acestep-5Hz-lm-4B", "acestep-5Hz-lm-1.7B", "acestep-5Hz-lm-0.6B")},
    "balanced": {"steps": None, "lm": ("acestep-5Hz-lm-1.7B", "acestep-5Hz-lm-0.6B")},
    "low_memory": {"steps": 8, "lm": ("acestep-5Hz-lm-0.6B",)},
}


class AceStepEngine(BaseEngine):
    family = "acestep"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self._dit = None
        self._llm = None
        self._generate_music = None
        self._params_cls = None
        self._config_cls = None
        self._checkpoints_dir: Path | None = None
        self._lm_model_name = ""
        self._lora_active = False

    # -- paths -------------------------------------------------------------
    def checkpoints_dir(self) -> Path:
        """ACE-Step keeps every checkpoint in one folder; the DiT is a subdir."""
        candidates = [
            self.ctx.family_root / "checkpoints",
            self.ctx.family_root,
        ]
        checkpoint_name = self.spec.base_checkpoint or self.spec.repo_id.rsplit("/", 1)[-1]
        for candidate in candidates:
            if (candidate / checkpoint_name).is_dir():
                return candidate
        return candidates[0]

    def _available_lm(self) -> str | None:
        directory = self._checkpoints_dir or self.checkpoints_dir()
        preference = PROFILE_DEFAULTS.get(self.ctx.profile, PROFILE_DEFAULTS["balanced"])["lm"]
        for name in preference:
            if (directory / name).is_dir():
                return name
        # Any 5Hz LM that happens to be present will do.
        for child in sorted(directory.glob("acestep-5Hz-lm-*")):
            if child.is_dir():
                return child.name
        return None

    # -- lifecycle ---------------------------------------------------------
    def _import_official(self):
        try:
            from acestep.handler import AceStepHandler  # noqa: PLC0415
            from acestep.inference import (  # noqa: PLC0415
                GenerationConfig,
                GenerationParams,
                generate_music,
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeMissing(
                "The official ACE-Step package is not installed. Run "
                "`python tools/install_backend.py --backend acestep` "
                f"(import error: {exc})"
            ) from exc

        try:
            from acestep.llm_inference import LLMHandler  # noqa: PLC0415
        except Exception:  # noqa: BLE001 - DiT-only mode is still valid
            LLMHandler = None  # type: ignore[assignment]

        return AceStepHandler, LLMHandler, GenerationParams, GenerationConfig, generate_music

    def load(self) -> None:
        self.require_runtime()
        AceStepHandler, LLMHandler, params_cls, config_cls, generate_music = (
            self._import_official()
        )

        self._checkpoints_dir = self.checkpoints_dir()
        config_path = self.spec.base_checkpoint or self.spec.repo_id.rsplit("/", 1)[-1]
        if not (self._checkpoints_dir / config_path).is_dir():
            raise EngineError(
                f"Checkpoint '{config_path}' is missing from {self._checkpoints_dir}. "
                "Download it from the Models page first."
            )
        adapter_dir: Path | None = None
        if self.spec.lora_folder:
            adapter_dir = self._checkpoints_dir / self.spec.lora_folder
            missing_adapter = [
                name
                for name in ("adapter_config.json", "adapter_model.safetensors")
                if not (adapter_dir / name).is_file()
            ]
            if missing_adapter:
                raise EngineError(
                    f"The {self.spec.display_name} adapter is incomplete: missing "
                    f"{', '.join(missing_adapter)} in {adapter_dir}. Download the model "
                    "from the Models page first."
                )

        device = self.resolve_device_arg()
        self.configure_threads()
        self.progress(None, f"Loading {self.spec.display_name} on {device}")
        self._dit = AceStepHandler()

        init_kwargs: dict[str, Any] = {
            "project_root": str(self.ctx.family_root),
            "config_path": config_path,
            "device": device,
        }
        if self.ctx.profile == "low_memory":
            init_kwargs["offload_to_cpu"] = True
        if self.ctx.options.get("gpu_offload"):
            init_kwargs["offload_to_cpu"] = True
        if self.ctx.options.get("quantize"):
            init_kwargs["quantize"] = True

        # Only pass keywords the installed build actually understands: ACE-Step
        # renamed these between 1.5.x point releases.
        signature = inspect.signature(self._dit.initialize_service)
        accepted = {
            key: value
            for key, value in init_kwargs.items()
            if key in signature.parameters or any(
                p.kind is inspect.Parameter.VAR_KEYWORD for p in signature.parameters.values()
            )
        }
        try:
            self._dit.initialize_service(**accepted)
        except TypeError as exc:
            raise EngineError(f"ACE-Step rejected the init arguments: {exc}") from exc

        if adapter_dir is not None:
            try:
                self._dit.load_lora(str(adapter_dir))
                self._dit.set_use_lora(True)
                self._dit.set_lora_scale(1.0)
                status = (
                    self._dit.get_lora_status()
                    if hasattr(self._dit, "get_lora_status")
                    else {}
                )
            except Exception as exc:  # noqa: BLE001
                raise EngineError(
                    f"Could not activate the {self.spec.display_name} adapter: {exc}"
                ) from exc
            if status and not (status.get("loaded") and status.get("active")):
                raise EngineError(
                    f"ACE-Step did not activate the {self.spec.display_name} adapter: {status}"
                )
            self._lora_active = True

        self._params_cls = params_cls
        self._config_cls = config_cls
        self._generate_music = generate_music

        lm_name = None if self.ctx.profile == "low_memory" and device == "cpu" else self._available_lm()
        if LLMHandler is not None and lm_name:
            try:
                self._llm = LLMHandler()
                lm_kwargs = {
                    "checkpoint_dir": str(self._checkpoints_dir),
                    "lm_model_path": lm_name,
                    "backend": "pt",
                    "device": device,
                }
                lm_sig = inspect.signature(self._llm.initialize)
                accepted_lm = {
                    key: value
                    for key, value in lm_kwargs.items()
                    if key in lm_sig.parameters
                    or any(
                        p.kind is inspect.Parameter.VAR_KEYWORD
                        for p in lm_sig.parameters.values()
                    )
                }
                self.progress(None, f"Loading language model {lm_name}")
                self._llm.initialize(**accepted_lm)
                self._lm_model_name = lm_name
            except Exception as exc:  # noqa: BLE001
                # DiT-only generation is officially supported; report and go on.
                self.log.warning("ACE-Step LM unavailable, continuing without it: %s", exc)
                self._llm = None
                self._lm_model_name = ""
        else:
            self.log.info("ACE-Step running in DiT-only mode (no 5Hz LM).")

        self._loaded = True
        self._loaded_at = time.time()

    def unload(self) -> None:
        if not self._loaded:
            return
        self._dit = None
        self._llm = None
        self._generate_music = None
        self._lora_active = False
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
    def _task_type(self, request: GenerationRequest) -> str:
        if request.mode == "cover":
            return "cover"
        if request.mode == "continue":
            if "stems" not in self.spec.capabilities:
                raise EngineError(
                    f"{self.spec.display_name} cannot continue audio. ACE-Step continuation "
                    "uses the 'complete' task, which only the Base checkpoint supports - "
                    "install ACE-Step 1.5 2B Base for this mode."
                )
            return "complete"
        if request.mode == "variation":
            if request.repaint_start is not None:
                return "repaint"
            return "text2music"
        return "text2music"

    def generate(self, request: GenerationRequest) -> EngineOutput:
        self.validate(request)
        if not self._loaded:
            self.load()

        task = self._task_type(request)
        seed = request.resolved_seed()
        caption = self.composed_caption(request)
        lyrics = "" if request.instrumental else self.structured_lyrics(request.lyrics)
        if request.instrumental:
            lyrics = "[Instrumental]"

        if self._lora_active and not request.instrumental and not lyrics:
            raise EngineError(
                f"{self.spec.display_name} is a vocals generator and needs lyrics. "
                "Write lyrics in the studio (Bengali is supported) and generate again."
            )
        if self._lora_active and not (
            request.prompt.strip()
            or request.genres
            or request.moods
            or request.vocal_style
            or request.vocal_gender
        ):
            caption = "A solo singer performs unaccompanied, close and dry."

        params_kwargs: dict[str, Any] = {
            "task_type": task,
            "caption": caption[:512],
            "lyrics": lyrics[:4096],
            "instrumental": bool(request.instrumental),
            "vocal_language": request.language or "unknown",
            "bpm": request.bpm,
            "keyscale": request.key_scale or "",
            "duration": float(request.duration),
            "seed": seed,
        }
        if request.guidance_scale is not None:
            params_kwargs["guidance_scale"] = float(request.guidance_scale)
        elif self._lora_active:
            params_kwargs["guidance_scale"] = 7.0
        if request.steps is not None:
            params_kwargs["inference_steps"] = int(request.steps)
        elif self._lora_active:
            params_kwargs["inference_steps"] = 50
        elif self.ctx.profile == "low_memory":
            params_kwargs["inference_steps"] = PROFILE_DEFAULTS["low_memory"]["steps"]
        if request.temperature is not None:
            params_kwargs["lm_temperature"] = float(request.temperature)
        elif self._lora_active:
            params_kwargs["lm_temperature"] = 0.85
        if self._lora_active:
            params_kwargs.update(
                {
                    "dcw_enabled": False,
                    "thinking": True,
                    "use_cot_metas": True,
                    "use_cot_caption": False,
                    "use_cot_language": False,
                }
            )
        if request.top_k is not None:
            params_kwargs["lm_top_k"] = int(request.top_k)
        if request.top_p is not None:
            params_kwargs["lm_top_p"] = float(request.top_p)
        if request.source_audio is not None:
            if task in {"cover", "repaint", "complete"}:
                params_kwargs["src_audio"] = str(request.source_audio)
            else:
                params_kwargs["reference_audio"] = str(request.source_audio)
        if task == "repaint":
            params_kwargs["repainting_start"] = float(request.repaint_start or 0.0)
            params_kwargs["repainting_end"] = float(
                request.repaint_end if request.repaint_end is not None else -1
            )
        if task == "cover":
            params_kwargs["audio_cover_strength"] = float(
                request.cover_strength if request.cover_strength is not None else 0.7
            )

        params_signature = inspect.signature(self._params_cls)
        has_var_kwargs = any(
            p.kind is inspect.Parameter.VAR_KEYWORD
            for p in params_signature.parameters.values()
        )
        if self._lora_active and "dcw_enabled" not in params_signature.parameters and not has_var_kwargs:
            raise EngineError(
                "This ACE-Step build does not accept dcw_enabled, which the vocals LoRA "
                "needs to avoid corrupted audio. Update the ACE-Step runtime and try again."
            )
        params = self._params_cls(
            **{
                key: value
                for key, value in params_kwargs.items()
                if key in params_signature.parameters or has_var_kwargs
            }
        )

        config = self._config_cls(
            batch_size=max(1, min(4, request.batch_size)),
            audio_format="wav",
            use_random_seed=False,
            seeds=[seed + offset for offset in range(max(1, min(4, request.batch_size)))],
        )

        out_dir = self.ctx.work_dir / "acestep"
        out_dir.mkdir(parents=True, exist_ok=True)
        self.progress(0.02, f"Generating with {self.spec.display_name}")

        def bridge_progress(*args, **kwargs):
            """ACE-Step passes either (fraction, message) or a single value."""
            self.check_cancel()
            fraction = None
            message = "Generating"
            for arg in args:
                if isinstance(arg, (int, float)) and fraction is None:
                    value = float(arg)
                    fraction = value if value <= 1.0 else value / 100.0
                elif isinstance(arg, str):
                    message = arg
            for key in ("fraction", "progress", "value"):
                if key in kwargs and fraction is None and isinstance(kwargs[key], (int, float)):
                    fraction = float(kwargs[key])
            if "desc" in kwargs and isinstance(kwargs["desc"], str):
                message = kwargs["desc"]
            if fraction is not None:
                fraction = max(0.0, min(0.99, 0.05 + fraction * 0.9))
            self.progress(fraction, message)

        progress_arg = None
        if "progress" in inspect.signature(self._generate_music).parameters:
            progress_arg = bridge_progress

        self.progress(None, "Running diffusion + language model")
        try:
            result = self._generate_music(
                self._dit,
                self._llm,
                params,
                config,
                save_dir=str(out_dir),
                progress=progress_arg,
            )
        except GenerationCancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            if "out of memory" in str(exc).lower():
                raise EngineError(
                    "The GPU ran out of memory. Try the Low memory profile, a smaller "
                    "checkpoint, or a shorter duration."
                ) from exc
            raise EngineError(f"ACE-Step generation failed: {exc}") from exc

        self.check_cancel()
        self.progress(0.92, "Collecting audio")

        if not getattr(result, "success", False):
            raise EngineError(
                f"ACE-Step reported failure: {getattr(result, 'error', '') or getattr(result, 'status_message', 'unknown error')}"
            )

        audios = getattr(result, "audios", None) or []
        if not audios:
            raise EngineError("ACE-Step returned no audio.")

        paths: list[Path] = []
        seeds: list[int] = []
        sample_rate = 48000
        for entry in audios:
            produced = Path(entry.get("path", ""))
            if not produced.is_file():
                continue
            destination = self.ctx.work_dir / f"acestep-{len(paths)}.wav"
            if produced.suffix.lower() != ".wav":
                from .. import audio as audio_tools  # noqa: PLC0415

                audio_tools.convert(produced, destination, "wav", 48000)
            else:
                shutil.copy2(produced, destination)
            paths.append(destination)
            sample_rate = int(entry.get("sample_rate") or 48000)
            seeds.append(int(entry.get("params", {}).get("seed", seed)))

        if not paths:
            raise EngineError("ACE-Step produced files that could not be read.")

        return EngineOutput(
            audio_paths=paths,
            sample_rate=sample_rate,
            seeds=seeds or [seed],
            extra={
                "caption": caption,
                "task_type": task,
                "lm_model": self._lm_model_name,
                "time_costs": getattr(result, "extra_outputs", {}).get("time_costs", {}),
            },
        )
