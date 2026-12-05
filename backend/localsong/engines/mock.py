"""Mock engine used exclusively by the test-suite and UI mock mode.

It is never registered in a normal run: the factory only exposes it when a test
registers it. It exists so API and UI tests can exercise the full job pipeline
without a 10 GB checkpoint.

The audio it writes is a deterministic synthesised chord progression, clearly
marked as mock output in its metadata, so it can never be mistaken for model
generation.
"""

from __future__ import annotations

import math
from pathlib import Path

from .base import BaseEngine, EngineOutput, GenerationRequest


class MockEngine(BaseEngine):
    family = "mock"

    def load(self) -> None:
        self.progress(None, "Loading mock engine")
        self._loaded = True

    def unload(self) -> None:
        self._loaded = False

    def generate(self, request: GenerationRequest) -> EngineOutput:
        self.validate(request)
        self.check_cancel()

        import numpy as np
        import soundfile as sf

        duration = max(3.0, min(30.0, float(request.duration)))
        sample_rate = 32000
        total = int(duration * sample_rate)
        time_axis = np.linspace(0, duration, total, endpoint=False, dtype=np.float32)

        root = 110.0 + (len(request.prompt) % 7) * 12.0
        chords = [1.0, 1.25, 1.5, 1.125]
        signal = np.zeros(total, dtype=np.float32)
        bar = duration / max(1, len(chords))
        for index, ratio in enumerate(chords):
            start = int(index * bar * sample_rate)
            end = total if index == len(chords) - 1 else int((index + 1) * bar * sample_rate)
            local = time_axis[start:end] - time_axis[start]
            envelope = np.exp(-local * 0.6).astype(np.float32)
            tone = (
                np.sin(2 * math.pi * root * ratio * local) * 0.35
                + np.sin(2 * math.pi * root * ratio * 2 * local) * 0.12
                + np.sin(2 * math.pi * root * ratio * 3 * local) * 0.06
            ).astype(np.float32)
            signal[start:end] = tone * envelope

        fade = min(total // 8, sample_rate // 2)
        if fade > 0:
            signal[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
            signal[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
        signal = np.clip(signal, -1, 1)

        audio_paths: list[Path] = []
        seeds: list[int] = []
        for index in range(max(1, min(2, request.batch_size))):
            destination = self.ctx.work_dir / f"mock-{index}.wav"
            sf.write(str(destination), signal, sample_rate, subtype="FLOAT")
            audio_paths.append(destination)
            seeds.append(request.resolved_seed() + index)

        for step in range(1, 5):
            self.check_cancel()
            self.progress(step / 5, f"Mock step {step}/5")

        return EngineOutput(
            audio_paths=audio_paths,
            sample_rate=sample_rate,
            seeds=seeds,
            extra={"mock": True, "caption": self.composed_caption(request)},
        )
