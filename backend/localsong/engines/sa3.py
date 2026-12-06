"""Stable Audio 3 through GGUF weights and the `sa3.cpp` runtime.

A Stable Audio 3 model is assembled from five files: the DiT, the SAME
autoencoder, a small conditioner sidecar, and the shared T5Gemma text encoder
plus its tokenizer. `sa3-generate` takes each component explicitly
(`--dit --same --cond --t5 --tok`), which is what this adapter passes, along
with the prompt, duration and output path.

Flags come from the upstream CLI guide (`docs/CLI.md`). Without an sa3.cpp
build the engine refuses to run and names the installer.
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
from .native import NativeEngineMixin, find_binaries, runtime_env

# role -> glob for the file the runtime expects
COMPONENT_GLOBS = {
    "dit": "stable-audio-3-small-music-dit-*.gguf",
    "same": "stable-audio-3-small-music-same-s-*.gguf",
    "conditioner": "*conditioner*.gguf",
    "t5": "t5gemma-b-b-ul2-encoder-*.gguf",
    "tok": "*vocab.gguf",
}

COMPONENT_LABELS = {
    "dit": "DiT",
    "same": "SAME autoencoder",
    "conditioner": "conditioner",
    "t5": "T5Gemma text encoder",
    "tok": "tokenizer",
}

QUANT_ORDER = ("q8_0", "f16", "f32", "q5_k_m", "q4_k_m")


class StableAudioGGUFEngine(NativeEngineMixin, BaseEngine):
    family = "stable_audio_gguf"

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
                f"sa3.cpp is not installed (missing {', '.join(missing)}). Install it "
                "from Settings → Backend packages, or set LOCALSONG_SA3_CPP to the "
                "extracted sa3.cpp folder."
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
        missing = [
            COMPONENT_LABELS[role] for role in COMPONENT_GLOBS if role not in self.components
        ]
        if missing:
            raise EngineError(
                "This Stable Audio 3 GGUF set is incomplete: missing "
                + ", ".join(missing)
                + f". Download the diT, SAME, conditioner, T5Gemma encoder and tokenizer "
                f"from the Models page into {self.root}."
            )
        self.progress(None, f"Using {len(self.components)} GGUF components")
        self._loaded = True
        self._loaded_at = time.time()

    def unload(self) -> None:
        self.binary = None
        self.components = {}
        self._loaded = False

    def _select_components(self) -> dict[str, Path]:
        chosen: dict[str, Path] = {}
        for role, pattern in COMPONENT_GLOBS.items():
            candidates = [path for path in self.root.glob(pattern) if path.is_file()]
            if not candidates:
                continue
            chosen[role] = sorted(candidates, key=lambda path: _rank(path.name))[0]
        return chosen

    # -- generation --------------------------------------------------------
    def generate(self, request: GenerationRequest) -> EngineOutput:
        if not self._loaded:
            self.load()
        self.validate(request)
        self.check_cancel()

        assert self.binary is not None
        job_dir = self.ctx.work_dir / f"sa3-{uuid.uuid4().hex[:8]}"
        job_dir.mkdir(parents=True, exist_ok=True)
        output = job_dir / "stable-audio.wav"
        seconds = max(1.0, min(180.0, float(request.duration or 30.0)))
        seed = int(request.resolved_seed())

        argv = [
            str(self.binary),
            "--dit",
            str(self.components["dit"]),
            "--same",
            str(self.components["same"]),
            "--cond",
            str(self.components["conditioner"]),
            "--t5",
            str(self.components["t5"]),
            "--tok",
            str(self.components["tok"]),
            "--prompt",
            self.composed_caption(request),
            "--duration",
            f"{seconds:.0f}",
            "--seed",
            str(seed),
            "--out",
            str(output),
        ]
        if request.steps:
            argv.extend(["--steps", str(int(request.steps))])
        threads = int(self.ctx.options.get("cpu_threads") or 0)
        if threads > 0:
            argv.extend(["--threads", str(threads)])

        self.progress(None, "Generating with sa3.cpp")
        self._run(argv, timeout=60 * 30)
        self.check_cancel()

        if not output.is_file() or output.stat().st_size == 0:
            raise EngineError(
                "sa3-generate finished without writing audio; check that every component "
                "GGUF belongs to the same model version."
            )
        self.progress(1.0, "Audio ready")
        return EngineOutput(
            audio_paths=[output],
            sample_rate=44100,
            seeds=[seed],
            extra={"engine": "sa3.cpp", "components": {k: v.name for k, v in self.components.items()}},
        )


def _rank(name: str) -> tuple[int, str]:
    lowered = name.lower()
    for index, quant in enumerate(QUANT_ORDER):
        if quant in lowered:
            return index, name
    return len(QUANT_ORDER), name
