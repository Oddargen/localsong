"""Engine factory.

Adding a family means: write an adapter, add its specs to `registry.py`, and
register it here. Nothing else in LocalSong needs to change.
"""

from __future__ import annotations

from .base import (
    BaseEngine,
    EngineContext,
    EngineError,
    EngineOutput,
    GenerationCancelled,
    GenerationRequest,
    RuntimeMissing,
    UnsupportedControl,
)

ENGINES: dict[str, type[BaseEngine]] = {}


def _register() -> None:
    from .acestep import AceStepEngine
    from .acestep_gguf import AceStepGGUFEngine
    from .audiocpp import AceMusicEngine, MiniMaxMusic3Engine, MossSoundEffectEngine
    from .heartmula import HeartMuLaEngine
    from .musicgen import MusicGenEngine
    from .sa3 import StableAudioGGUFEngine
    from .yue2 import YuE2Engine

    ENGINES.update(
        {
            "acestep": AceStepEngine,
            "acestep_gguf": AceStepGGUFEngine,
            "ace_music_gguf": AceMusicEngine,
            "heartmula": HeartMuLaEngine,
            "minimax_gguf": MiniMaxMusic3Engine,
            "moss_soundeffect_gguf": MossSoundEffectEngine,
            "musicgen": MusicGenEngine,
            "stable_audio_gguf": StableAudioGGUFEngine,
            "yue2": YuE2Engine,
        }
    )


_register()


def create_engine(ctx: EngineContext) -> BaseEngine:
    engine_cls = ENGINES.get(ctx.spec.engine)
    if engine_cls is None:
        raise EngineError(f"No adapter registered for model family '{ctx.spec.engine}'.")
    return engine_cls(ctx)


def register_engine(name: str, engine_cls: type[BaseEngine]) -> None:
    """Test hook / extension point."""
    ENGINES[name] = engine_cls


__all__ = [
    "BaseEngine",
    "EngineContext",
    "EngineError",
    "EngineOutput",
    "GenerationCancelled",
    "GenerationRequest",
    "RuntimeMissing",
    "UnsupportedControl",
    "create_engine",
    "register_engine",
    "ENGINES",
]
