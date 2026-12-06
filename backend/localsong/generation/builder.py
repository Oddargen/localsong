"""Turn an API request into a fully resolved engine request.

Resolution means: the model exists (or an upload is found), style text is
composed, a source track becomes a real file path, and mode-specific defaults
inherit from the source song.
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.orm import Session

from ..engines.base import EngineError, GenerationRequest as EngineRequest
from ..models import Track
from ..paths import Layout
from ..registry import ModelSpec, adapter_available
from ..schemas import GenerationRequest as ApiRequest
from ..security import require_id

UPLOAD_SUFFIXES = (".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".aiff")


def resolve_source_audio(
    db: Session, layout: Layout, payload: ApiRequest
) -> Path | None:
    if payload.source_upload_id:
        upload_id = require_id(payload.source_upload_id, "upload")
        for suffix in UPLOAD_SUFFIXES:
            candidate = layout.uploads / f"{upload_id}{suffix}"
            if candidate.is_file():
                return candidate
        raise EngineError("That uploaded audio file no longer exists. Upload it again.")

    if payload.source_track_id:
        track_id = require_id(payload.source_track_id, "track")
        track = db.get(Track, track_id)
        if track is None:
            raise EngineError("The source track could not be found.")
        path = Path(track.file_path)
        if not path.is_file():
            raise EngineError("The source track's audio file is missing from disk.")
        return path

    return None


def _derive_title(payload: ApiRequest) -> str:
    if payload.title.strip():
        return payload.title.strip()[:120]
    if payload.prompt.strip():
        words = payload.prompt.strip().split()
        return " ".join(words[:6]).rstrip(",.") or "Untitled"
    if payload.genres:
        return f"{payload.genres[0]} sketch"
    return "Untitled"


def check_capabilities(payload: ApiRequest, spec: ModelSpec) -> None:
    """Pre-flight capability check so bad requests fail with 400, not a dead job.

    The engine repeats these checks at generation time; this catches the request
    while the user is still looking at the form.
    """
    if not adapter_available(spec):
        raise EngineError(
            f"{spec.display_name} is catalogued but not runnable in this build: no "
            "inference adapter exists for it yet. Its weights can still be downloaded "
            "and verified from the Models page."
        )

    capabilities = set(spec.capabilities)
    instrumental = payload.effective_instrumental()

    if payload.lyrics.strip() and not instrumental and "lyrics" not in capabilities:
        raise EngineError(
            f"{spec.display_name} cannot sing lyrics. Switch on instrumental mode, or "
            "choose a vocal-capable checkpoint such as ACE-Step or HeartMuLa."
        )
    if payload.mode == "continue" and "continuation" not in capabilities:
        raise EngineError(
            f"{spec.display_name} does not support continuing an existing track."
        )
    if payload.mode == "variation" and "variation" not in capabilities:
        raise EngineError(
            f"{spec.display_name} cannot create variations of an existing track."
        )
    if payload.mode == "cover" and "cover" not in capabilities:
        raise EngineError(f"{spec.display_name} cannot restyle an existing recording.")
    if payload.advanced.quantize and not spec.supports_quantization:
        raise EngineError(
            f"{spec.display_name} has no quantized inference path. Use the Balanced or "
            "High profile instead."
        )
    if payload.bpm is not None and "bpm" not in capabilities:
        raise EngineError(f"{spec.display_name} does not accept an explicit BPM.")
    if payload.duration and "duration_control" not in capabilities and payload.duration > 30:
        raise EngineError(
            f"{spec.display_name} generates at most 30 seconds per run. Shorten the duration."
        )


def build_request(
    db: Session,
    layout: Layout,
    payload: ApiRequest,
    spec: ModelSpec,
) -> EngineRequest:
    source = resolve_source_audio(db, layout, payload)
    source_track = db.get(Track, payload.source_track_id) if payload.source_track_id else None

    prompt = payload.prompt
    lyrics = payload.lyrics
    genres = list(payload.genres)
    moods = list(payload.moods)
    instruments = payload.instruments
    language = payload.language
    bpm = payload.bpm
    key_scale = payload.key_scale
    vocal_style = payload.vocal_style
    vocal_gender = payload.vocal_gender
    duration = float(payload.duration)

    if source_track is not None and payload.mode in {"continue", "variation", "cover"}:
        # Inherit whatever the user did not override, so "continue this song"
        # keeps the same style instead of asking the model to guess.
        prompt = prompt or source_track.prompt
        if payload.mode == "variation" and not lyrics:
            lyrics = source_track.lyrics
        genres = genres or json.loads(source_track.genres or "[]")
        moods = moods or json.loads(source_track.moods or "[]")
        instruments = instruments or source_track.instruments
        bpm = bpm or source_track.bpm
        key_scale = key_scale or source_track.key_scale
        language = source_track.language or language
        vocal_style = vocal_style or source_track.vocal_style
        vocal_gender = vocal_gender or source_track.vocal_gender
        if payload.mode == "continue" and duration <= source_track.duration:
            duration = min(480.0, source_track.duration + 30.0)

    instrumental = payload.effective_instrumental()
    if instrumental:
        lyrics = ""

    if payload.mode == "simple" and not prompt.strip():
        raise EngineError("Describe the music you want in the prompt field.")

    if payload.mode == "custom" and not lyrics.strip() and not instrumental:
        if "lyrics" in spec.capabilities:
            raise EngineError(
                "Custom song mode needs lyrics. Write them in the studio, or switch on "
                "instrumental mode."
            )

    if payload.mode in {"continue", "variation", "cover"} and source is None:
        raise EngineError("Choose an existing track for this mode.")

    advanced = payload.advanced
    return EngineRequest(
        mode=payload.mode,
        prompt=prompt.strip(),
        caption="",
        lyrics=lyrics.strip(),
        instrumental=instrumental,
        title=_derive_title(payload),
        genres=genres,
        moods=moods,
        instruments=instruments,
        duration=duration,
        bpm=bpm,
        key_scale=key_scale,
        language=language or "en",
        vocal_style=vocal_style,
        vocal_gender=vocal_gender,
        seed=advanced.seed if advanced.seed is not None else payload.seed,
        steps=advanced.steps,
        guidance_scale=advanced.guidance_scale,
        temperature=advanced.temperature,
        top_k=advanced.top_k,
        top_p=advanced.top_p,
        batch_size=advanced.batch_size or 1,
        precision=advanced.precision or "auto",
        cpu_threads=advanced.cpu_threads,
        gpu_offload=advanced.gpu_offload,
        quantize=bool(advanced.quantize),
        repaint_start=advanced.repaint_start,
        repaint_end=advanced.repaint_end,
        cover_strength=advanced.cover_strength,
        source_audio=source,
        reference_audio=source,
        source_duration=source_track.duration if source_track else 0.0,
    )
