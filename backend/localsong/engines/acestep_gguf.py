"""ACE-Step 1.5 through GGUF quantised weights and the acestep.cpp runtime.

This adapter does not load weights into Python. It shells out to a user-built
`acestep.cpp` binary pair (`ace-lm` plans lyrics + audio codes, `ace-synth`
renders the codes to WAV) and imports the audio file they produce. That keeps
the app CPU-friendly, keeps peak RAM at a fraction of the PyTorch build, and
means GGUF support costs no new Python dependency.

The JSON contract and file naming below come from the upstream docs
(`docs/ARCHITECTURE.md`): input `request.json` -> `request0.json` -> `request00.wav`.

Without a local acestep.cpp build the engine refuses to run and says how to
build one; it never pretends the checkpoint works.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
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
from .gguf import ROLES, ROLE_LABELS, find_acestep_cpp, select_components, scan_directory

# Turbo preset from the upstream docs; SFT/base presets are 50 steps, CFG 1.0.
PROFILE_STEPS = {"high": 50, "balanced": 8, "low_memory": 8}
PROFILE_SHIFT = {"high": 1.0, "balanced": 3.0, "low_memory": 3.0}


class AceStepGGUFEngine(BaseEngine):
    family = "acestep_gguf"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.models_dir = Path(ctx.family_root)
        self.binaries: dict[str, Path] = {}
        self.components: dict[str, Any] = {}

    # -- runtime -----------------------------------------------------------
    def runtime_available(self) -> tuple[bool, str]:
        binaries = find_acestep_cpp(self.spec.runtime_binaries, self.models_dir)
        missing = [name for name in self.spec.runtime_binaries if name not in binaries]
        if missing:
            return False, (
                "acestep.cpp is not installed (missing "
                + ", ".join(missing)
                + "). Build it with CMake, then point "
                "LOCALSONG_ACESTEP_CPP at the build folder, e.g. "
                "`set LOCALSONG_ACESTEP_CPP=D:\\tools\\acestep.cpp` in .env."
            )
        return True, ""

    def load(self) -> None:
        ok, message = self.runtime_available()
        if not ok:
            raise RuntimeMissing(message)
        self.binaries = find_acestep_cpp(self.spec.runtime_binaries, self.models_dir)

        files = scan_directory(self.models_dir)
        self.components = select_components(files)
        missing = [ROLE_LABELS[role] for role in ROLES if role not in self.components]
        if missing:
            raise EngineError(
                "This GGUF set is incomplete: missing "
                + ", ".join(missing)
                + f". Put the .gguf files in {self.models_dir} or download the set "
                "from the Models page."
            )
        self.progress(None, f"Using {len(self.components)} GGUF files")
        self._loaded = True
        self._loaded_at = time.time()

    def unload(self) -> None:
        self.binaries = {}
        self.components = {}
        self._loaded = False

    # -- request mapping ---------------------------------------------------
    def request_payload(self, request: GenerationRequest) -> dict[str, Any]:
        spec_id = self.components["dit"].path.name
        lm_id = self.components["lm"].path.name
        profile = self.ctx.profile if self.ctx.profile in PROFILE_STEPS else "balanced"

        lyrics = self.structured_lyrics(request.lyrics)
        if request.instrumental:
            lyrics = "[Instrumental]"

        payload: dict[str, Any] = {
            "caption": self.composed_caption(request),
            "lyrics": lyrics,
            "bpm": int(request.bpm or 0),
            "duration": int(round(request.duration or 0)),
            "keyscale": request.key_scale or "",
            "timesignature": "",
            "vocal_language": request.language or "",
            "seed": int(request.resolved_seed()),
            "lm_batch_size": max(1, int(request.batch_size)),
            "inference_steps": int(request.steps or PROFILE_STEPS[profile]),
            "guidance_scale": float(
                request.guidance_scale if request.guidance_scale is not None else 1.0
            ),
            "shift": PROFILE_SHIFT[profile],
            "task_type": "text2music",
            "output_format": "wav16",
            "synth_model": spec_id,
            "lm_model": lm_id,
        }
        if request.temperature is not None:
            payload["lm_temperature"] = float(request.temperature)
        if request.top_p is not None:
            payload["lm_top_p"] = float(request.top_p)
        if request.top_k is not None:
            payload["lm_top_k"] = int(request.top_k)
        # The engine request type only carries the prompt fields it needs; the
        # negative prompt is optional and may be absent.
        negative = getattr(request, "negative_prompt", "")
        if negative:
            payload["lm_negative_prompt"] = negative

        if request.mode in {"cover", "variation"}:
            payload["task_type"] = "cover"
            payload["audio_cover_strength"] = float(
                request.cover_strength if request.cover_strength is not None else 0.5
            )
        elif request.mode == "repaint":
            payload["task_type"] = "repaint"
            if request.repaint_start is not None:
                payload["repainting_start"] = float(request.repaint_start)
            if request.repaint_end is not None:
                payload["repainting_end"] = float(request.repaint_end)
        return payload

    # -- process helpers ---------------------------------------------------
    def _run(self, argv: list[str], timeout: float) -> None:
        """Run one CLI, streaming nothing but forwarding cancel and errors."""
        self.log.info("acestep.cpp: %s", " ".join(str(part) for part in argv))
        try:
            process = subprocess.Popen(  # noqa: S603 - argv is built here, no shell
                [str(part) for part in argv],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(self.models_dir),
            )
        except FileNotFoundError as exc:
            raise RuntimeMissing(f"Could not start {argv[0]}: {exc}") from exc

        started = time.time()
        while True:
            if self.ctx.cancel_event.is_set():
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                raise GenerationCancelled("Generation cancelled.")
            if process.poll() is not None:
                break
            if time.time() - started > timeout:
                process.kill()
                raise EngineError(
                    f"{Path(argv[0]).name} exceeded {timeout / 60:.0f} minutes and was stopped."
                )
            time.sleep(0.4)

        output = process.stdout.read() if process.stdout else ""
        if process.returncode not in (0, None):
            tail = (output or "").strip().splitlines()[-6:]
            raise EngineError(
                f"{Path(argv[0]).name} failed (exit {process.returncode}). "
                + " ".join(tail)
            )

    @staticmethod
    def _newest(
        directory: Path,
        patterns: tuple[str, ...],
        since: float,
        exclude: Path | None = None,
    ) -> Path | None:
        matches: list[Path] = []
        for pattern in patterns:
            matches.extend(directory.glob(pattern))
        fresh = [
            path
            for path in matches
            if path.is_file() and path != exclude and path.stat().st_mtime >= since
        ]
        if not fresh:
            return None
        return max(fresh, key=lambda path: path.stat().st_mtime)

    # -- generation --------------------------------------------------------
    def generate(self, request: GenerationRequest) -> EngineOutput:
        if not self._loaded:
            self.load()
        self.validate(request)
        self.check_cancel()

        job_dir = self.ctx.work_dir / f"gguf-{uuid.uuid4().hex[:8]}"
        job_dir.mkdir(parents=True, exist_ok=True)
        request_path = job_dir / "request.json"
        payload = self.request_payload(request)
        request_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        source = request.source_audio
        extra: list[str] = []
        if source is not None:
            extra = ["--src-audio", str(source)]

        started = time.time()
        self.progress(None, "Planning lyrics and audio codes (ace-lm)")
        self._run(
            [
                self.binaries["ace-lm"],
                "--models",
                str(self.models_dir),
                "--request",
                str(request_path),
            ],
            timeout=60 * 30,
        )
        self.check_cancel()

        planned = self._newest(job_dir, ("request*.json",), started, exclude=request_path)
        if planned is None:
            raise EngineError(
                "ace-lm finished without writing a request file; check the model "
                "files and that the LM fits in available memory."
            )

        self.progress(None, "Rendering audio (ace-synth)")
        synth_started = time.time()
        self._run(
            [
                self.binaries["ace-synth"],
                "--models",
                str(self.models_dir),
                "--request",
                str(planned),
                *extra,
            ],
            timeout=60 * 60,
        )
        self.check_cancel()

        audio = self._newest(job_dir, ("*.wav", "*.mp3"), synth_started)
        if audio is None:
            raise EngineError(
                "ace-synth finished without writing audio. The VAE or DiT file may be "
                "missing from the GGUF set."
            )

        self.progress(1.0, "Audio ready")
        return EngineOutput(
            audio_paths=[audio],
            sample_rate=48000 if audio.suffix.lower() == ".wav" else 44100,
            seeds=[payload["seed"]],
            extra={"engine": "acestep.cpp", "payload": payload, "request": str(planned)},
        )
