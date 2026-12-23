"""MiniMax Music 3, ACE Music V1 Flash and MOSS-SoundEffect v2 through `audio.cpp`.

MiniMax is a component package (language model, flow transformer, RVQ depth
decoder, condition encoder, vocoder, tokenizer and configs) driven with
`audiocpp_cli --task gen --family minimax_music3`. ACE Music V1 Flash is one
self-contained GGUF driven with `--family ace_music`. Both adapters shell out
and import the WAV the CLI writes, so no Python ML stack is loaded and peak
memory stays with the C++ runtime.

Command shape, option names and package layouts come from the upstream docs
(`docs/models/minimax_music3.md` and `docs/models/ace_music.md`). Without an
`audio.cpp` install the engines refuse to run and name the installer.
"""

from __future__ import annotations

import time
import uuid
from pathlib import Path

from .base import (
    BaseEngine,
    EngineError,
    EngineOutput,
    GenerationRequest,
    RuntimeMissing,
)
from .native import (
    NativeEngineMixin,
    device_backend,
    find_binaries,
    runtime_env,
    runtime_label,
)

# Which quantisation of each component to prefer when several are on disk.
QUANT_ORDER = ("q8_0", "q4_k", "q4_0", "bf16")

# role -> file-name prefix; the quantisation is appended (``language_model_q8_0``).
COMPONENTS = {
    "language_model": "language_model",
    "transformer": "transformer",
    "rvq_depth_decoder": "rvq_depth_decoder",
    "condition_encoder": "condition_encoder",
    "vocoder": "vocoder",
}

STEP_PROFILES = {"high": 40, "balanced": 30, "low_memory": 20}
GUIDANCE_PROFILES = {"high": 2.0, "balanced": 1.7, "low_memory": 1.7}


class MossSoundEffectEngine(NativeEngineMixin, BaseEngine):
    """MOSS-SoundEffect v2 from a self-contained GGUF on audio.cpp."""

    family = "moss_soundeffect_gguf"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.root = Path(ctx.family_root)
        self.binary: Path | None = None
        self.model: Path | None = None

    def runtime_available(self) -> tuple[bool, str]:
        found = find_binaries(runtime_env(self.family), self.spec.runtime_binaries)
        missing = [name for name in self.spec.runtime_binaries if name not in found]
        if missing:
            return False, (
                f"audio.cpp is not installed (missing {', '.join(missing)}). Install it "
                "from Settings → Backend packages, or set LOCALSONG_AUDIOCPP to the "
                "extracted audio.cpp folder."
            )
        return True, ""

    def load(self) -> None:
        ok, message = self.runtime_available()
        if not ok:
            raise RuntimeMissing(message)
        self.binary = find_binaries(
            runtime_env(self.family), self.spec.runtime_binaries
        )[self.spec.runtime_binaries[0]]
        self.model = self._select_model()
        if self.model is None:
            expected = ", ".join(
                pattern for component in self.spec.components for pattern in component.patterns
            ) or "moss-soundeffect-v2-*.gguf"
            raise EngineError(
                f"The MOSS-SoundEffect v2 GGUF file is missing from {self.root} "
                f"(expected {expected}). Download it from the Models page first."
            )
        self.progress(None, f"Using {self.model.name}")
        self._loaded = True
        self._loaded_at = time.time()

    def unload(self) -> None:
        self.binary = None
        self.model = None
        self._loaded = False

    def _select_model(self) -> Path | None:
        for component in self.spec.components:
            for pattern in component.patterns:
                candidate = self.root / pattern
                if candidate.is_file():
                    return candidate
        candidates = sorted(self.root.rglob("moss-soundeffect-v2-*.gguf"))
        if candidates:
            return sorted(candidates, key=lambda path: _rank(path.name))[0]
        return None

    def generate(self, request: GenerationRequest) -> EngineOutput:
        if not self._loaded:
            self.load()
        self.validate(request)
        self.check_cancel()

        assert self.binary is not None and self.model is not None
        job_dir = self.ctx.work_dir / f"moss-sfx-{uuid.uuid4().hex[:8]}"
        job_dir.mkdir(parents=True, exist_ok=True)
        output = job_dir / "sound-effect.wav"

        steps = int(request.steps or 100)
        guidance = float(
            request.guidance_scale if request.guidance_scale is not None else 4.0
        )
        seed = int(request.resolved_seed())
        duration = max(0.1, min(30.0, float(request.duration or 10.0)))
        duration = round(duration, 1)

        argv = [
            str(self.binary),
            "--task",
            "gen",
            "--family",
            "moss_soundeffect",
            "--model",
            str(self.model),
            "--backend",
            device_backend(self.ctx.device),
            "--text",
            self.composed_caption(request),
            "--request-option",
            f"duration_sec={duration:g}",
            "--request-option",
            f"num_steps={steps}",
            "--request-option",
            f"guidance_scale={guidance:g}",
            "--request-option",
            f"seed={seed}",
            "--out",
            str(output),
        ]
        threads = int(self.ctx.options.get("cpu_threads") or 0)
        if threads > 0:
            argv.extend(["--threads", str(threads)])

        self.progress(None, "Generating sound effect with audio.cpp")
        self._run(argv, timeout=60 * 45)
        self.check_cancel()

        if not output.is_file() or output.stat().st_size == 0:
            raise EngineError(
                "audiocpp_cli finished without writing audio; check the runtime log for "
                "a missing or corrupt MOSS-SoundEffect v2 GGUF."
            )
        self.progress(1.0, "Sound effect ready")
        return EngineOutput(
            audio_paths=[output],
            sample_rate=48000,
            seeds=[seed],
            extra={
                "engine": "audio.cpp",
                "family": "moss_soundeffect",
                "model": self.model.name,
            },
        )


ACE_MUSIC_STEPS = {"high": 15, "balanced": 15, "low_memory": 10}


class AceMusicEngine(NativeEngineMixin, BaseEngine):
    """ACE Music V1 Flash from a self-contained GGUF on audio.cpp."""

    family = "ace_music_gguf"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.root = Path(ctx.family_root)
        self.binary: Path | None = None
        self.model: Path | None = None

    def runtime_available(self) -> tuple[bool, str]:
        found = find_binaries(runtime_env(self.family), self.spec.runtime_binaries)
        missing = [name for name in self.spec.runtime_binaries if name not in found]
        if missing:
            return False, (
                f"audio.cpp is not installed (missing {', '.join(missing)}). Install it "
                "from Settings → Backend packages, or set LOCALSONG_AUDIOCPP to the "
                "extracted audio.cpp folder."
            )
        return True, ""

    def load(self) -> None:
        ok, message = self.runtime_available()
        if not ok:
            raise RuntimeMissing(message)
        self.binary = find_binaries(
            runtime_env(self.family), self.spec.runtime_binaries
        )[self.spec.runtime_binaries[0]]
        self.model = self._select_model()
        if self.model is None:
            expected = ", ".join(
                pattern for component in self.spec.components for pattern in component.patterns
            ) or "ace-music-v1-flash-*.gguf"
            raise EngineError(
                f"The ACE Music V1 Flash GGUF file is missing from {self.root} "
                f"(expected {expected}). Download it from the Models page first."
            )
        self.progress(None, f"Using {self.model.name}")
        self._loaded = True
        self._loaded_at = time.time()

    def unload(self) -> None:
        self.binary = None
        self.model = None
        self._loaded = False

    def _select_model(self) -> Path | None:
        for component in self.spec.components:
            for pattern in component.patterns:
                for path in sorted(self.root.glob(pattern)):
                    if path.is_file():
                        return path
        candidates = sorted(self.root.glob("ace-music-v1-flash-*.gguf"))
        if candidates:
            return sorted(candidates, key=lambda path: _rank(path.name))[0]
        return None

    def generate(self, request: GenerationRequest) -> EngineOutput:
        if not self._loaded:
            self.load()
        self.validate(request)
        self.check_cancel()

        assert self.binary is not None and self.model is not None
        job_dir = self.ctx.work_dir / f"ace-music-{uuid.uuid4().hex[:8]}"
        job_dir.mkdir(parents=True, exist_ok=True)
        output = job_dir / "ace-music.wav"

        profile = self.ctx.profile if self.ctx.profile in ACE_MUSIC_STEPS else "balanced"
        steps = int(request.steps or ACE_MUSIC_STEPS[profile])
        seed = int(request.resolved_seed())
        duration = max(0.08, min(600.0, float(request.duration or 30.0)))
        lyrics = "" if request.instrumental else self.structured_lyrics(request.lyrics)
        language = (request.language or "auto") if lyrics else "zxx"

        argv = [
            str(self.binary),
            "--task",
            "gen",
            "--family",
            "ace_music",
            "--model",
            str(self.model),
            "--backend",
            device_backend(self.ctx.device),
            "--text",
            self.composed_caption(request),
        ]
        if lyrics:
            argv.extend(["--request-option", f"lyrics={lyrics}"])
        argv.extend(
            [
                "--request-option",
                f"duration_sec={duration:g}",
                "--request-option",
                f"language={language}",
                "--request-option",
                f"num_inference_steps={steps}",
                "--seed",
                str(seed),
            ]
        )
        if profile == "low_memory" or self.ctx.options.get("gpu_offload"):
            argv.extend(["--session-option", "mem_saver_level=1"])
        else:
            argv.extend(["--session-option", "perf_mode=cuda_perf"])
        argv.extend(["--out", str(output)])
        threads = int(self.ctx.options.get("cpu_threads") or 0)
        if threads > 0:
            argv.extend(["--threads", str(threads)])

        self.progress(None, "Generating with audio.cpp")
        self._run(argv, timeout=60 * 60)
        self.check_cancel()

        if not output.is_file() or output.stat().st_size == 0:
            raise EngineError(
                "audiocpp_cli finished without writing audio; check the runtime log for "
                "a missing or corrupt ACE Music GGUF."
            )
        self.progress(1.0, "Audio ready")
        return EngineOutput(
            audio_paths=[output],
            sample_rate=48000,
            seeds=[seed],
            extra={"engine": "audio.cpp", "family": "ace_music", "model": self.model.name},
        )


class MiniMaxMusic3Engine(NativeEngineMixin, BaseEngine):
    family = "minimax_gguf"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.root = Path(ctx.family_root)
        self.binary: Path | None = None
        self.components: dict[str, Path] = {}

    # -- runtime -----------------------------------------------------------
    def runtime_available(self) -> tuple[bool, str]:
        found = find_binaries(runtime_env(self.family), self.spec.runtime_binaries)
        missing = [name for name in self.spec.runtime_binaries if name not in found]
        if missing:
            return False, (
                f"audio.cpp is not installed (missing {', '.join(missing)}). Install it "
                "from Settings → Backend packages, or set LOCALSONG_AUDIOCPP to the "
                "extracted audio.cpp folder."
            )
        return True, ""

    def load(self) -> None:
        ok, message = self.runtime_available()
        if not ok:
            raise RuntimeMissing(message)
        self.binary = find_binaries(
            runtime_env(self.family), self.spec.runtime_binaries
        )[self.spec.runtime_binaries[0]]
        self.components = self._select_components()
        missing = [role for role in COMPONENTS if role not in self.components]
        if missing:
            raise EngineError(
                "The MiniMax Music 3 GGUF package is incomplete: missing "
                + ", ".join(missing)
                + f". Download the set from the Models page into {self.root}."
            )
        required_config = self.CONFIG_FILES
        missing_config = [
            relative
            for relative in required_config
            if not (self.root / relative).is_file()
        ]
        if missing_config:
            raise EngineError(
                "The MiniMax Music 3 GGUF package is missing the component configs "
                f"or tokenizer: {', '.join(missing_config)}. The runtime cannot load "
                "the components without them."
            )
        self.progress(None, f"Using {len(self.components)} GGUF components")
        self._loaded = True
        self._loaded_at = time.time()

    def unload(self) -> None:
        self.binary = None
        self.components = {}
        self._loaded = False

    # Files audio.cpp reads before it loads any weights.
    CONFIG_FILES = (
        "config.json",
        "config/language_model.json",
        "config/rvq_depth_decoder.json",
        "config/condition_encoder.json",
        "config/transformer.json",
        "config/vocoder.json",
        "tokenizer/tokenizer.json",
        "tokenizer/tokenizer_config.json",
    )

    def _select_components(self) -> dict[str, Path]:
        chosen: dict[str, Path] = {}
        for role, prefix in COMPONENTS.items():
            candidates = sorted(self.root.glob(f"{prefix}*.gguf"))
            if not candidates:
                continue
            ranked = sorted(candidates, key=lambda path: _rank(path.name))
            chosen[role] = ranked[0]
        return chosen

    # -- generation --------------------------------------------------------
    def generate(self, request: GenerationRequest) -> EngineOutput:
        if not self._loaded:
            self.load()
        self.validate(request)
        self.check_cancel()

        assert self.binary is not None
        job_dir = self.ctx.work_dir / f"minimax-{uuid.uuid4().hex[:8]}"
        job_dir.mkdir(parents=True, exist_ok=True)
        output = job_dir / "minimax.wav"

        profile = self.ctx.profile if self.ctx.profile in STEP_PROFILES else "balanced"
        steps = int(request.steps or STEP_PROFILES[profile])
        guidance = float(
            request.guidance_scale
            if request.guidance_scale is not None
            else GUIDANCE_PROFILES[profile]
        )
        lyrics = "" if request.instrumental else self.structured_lyrics(request.lyrics)
        if not lyrics:
            lyrics = "[instrumental]"
        seed = int(request.resolved_seed())
        duration = max(1.0, float(request.duration or 30.0))

        argv = [
            str(self.binary),
            "--task",
            "gen",
            "--family",
            "minimax_music3",
            "--model",
            str(self.root),
            "--backend",
            device_backend(self.ctx.device),
            "--text",
            self.composed_caption(request),
            "--request-option",
            f"lyrics={lyrics}",
            "--request-option",
            f"duration_sec={duration:.0f}",
            "--request-option",
            f"num_inference_steps={steps}",
            "--request-option",
            f"guidance_scale={guidance}",
            "--request-option",
            f"seed={seed}",
            "--out",
            str(output),
        ]
        threads = int(self.ctx.options.get("cpu_threads") or 0)
        if threads > 0:
            argv.extend(["--threads", str(threads)])

        self.progress(None, "Generating with audio.cpp")
        self._run(argv, timeout=60 * 45)
        self.check_cancel()

        if not output.is_file() or output.stat().st_size == 0:
            raise EngineError(
                "audiocpp_cli finished without writing audio; check the runtime log for "
                "a mismatched component quantisation."
            )
        self.progress(1.0, "Audio ready")
        return EngineOutput(
            audio_paths=[output],
            sample_rate=44100,
            seeds=[seed],
            extra={"engine": "audio.cpp", "components": {k: v.name for k, v in self.components.items()}},
        )


def _rank(name: str) -> tuple[int, str]:
    lowered = name.lower()
    for index, quant in enumerate(QUANT_ORDER):
        if quant in lowered:
            return index, name
    return len(QUANT_ORDER), name
