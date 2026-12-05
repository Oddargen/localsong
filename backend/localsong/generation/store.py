"""Persist generated audio into the library.

The model's own output is preserved byte-for-byte whenever the user's export
format is WAV. Converting to another format keeps the original alongside so a
lossy export can never destroy the master.
"""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from sqlalchemy.orm import Session

from .. import audio as audio_tools
from ..engines.base import EngineOutput, GenerationRequest
from ..models import Job, Track, new_id
from ..paths import Layout
from ..registry import ModelSpec
from ..schemas import GenerationRequest as ApiRequest
from ..security import safe_filename, sha256_file
from ..settings_store import get_setting

logger = logging.getLogger(__name__)


def _title_for(request: GenerationRequest, index: int, total: int) -> str:
    base = request.title or "Untitled"
    if total > 1:
        return f"{base} ({index + 1})"
    return base


def persist_tracks(
    db: Session,
    layout: Layout,
    *,
    job: Job,
    spec: ModelSpec,
    api_request: ApiRequest,
    engine_request: GenerationRequest,
    output: EngineOutput,
) -> list[Track]:
    output_format = str(get_setting(db, "output_format", "wav")).lower()
    if output_format not in {"wav", "flac", "mp3"}:
        output_format = "wav"
    if output_format != "wav" and not audio_tools.ffmpeg_available():
        logger.warning("FFmpeg missing: storing generated audio as WAV instead of %s", output_format)
        output_format = "wav"

    normalize = bool(get_setting(db, "normalize_output", False))
    tracks: list[Track] = []

    for index, source_path in enumerate(output.audio_paths):
        track_id = new_id()
        title = _title_for(engine_request, index, len(output.audio_paths))
        destination = layout.music / f"{track_id}.{output_format}"

        original_path = ""
        if output_format == "wav":
            if normalize and audio_tools.ffmpeg_available():
                original_path = str(layout.music / "originals" / f"{track_id}.wav")
                Path(original_path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_path, original_path)
                audio_tools.normalize(source_path, destination)
            else:
                # Keep exactly what the model produced.
                shutil.copy2(source_path, destination)
        else:
            original_path = str(layout.music / "originals" / f"{track_id}.wav")
            Path(original_path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, original_path)
            try:
                audio_tools.convert(
                    source_path,
                    destination,
                    output_format,
                    int(get_setting(db, "sample_rate", 48000) or 48000),
                )
            except Exception:  # noqa: BLE001
                logger.exception("Conversion to %s failed; keeping WAV", output_format)
                destination = layout.music / f"{track_id}.wav"
                shutil.copy2(source_path, destination)
                output_format = "wav"

        meta = audio_tools.probe(destination)
        artwork_dir = layout.artwork / f"{track_id}.png"
        artwork = audio_tools.artwork_for(f"{title}:{output.seeds[index] if index < len(output.seeds) else 0}", artwork_dir, title)
        waveform_path = layout.waveform / f"{track_id}.json"
        try:
            audio_tools.write_waveform(destination, waveform_path)
        except Exception:  # noqa: BLE001
            logger.warning("Waveform generation failed for %s", track_id, exc_info=True)
            waveform_path = Path("")

        track = Track(
            id=track_id,
            title=title,
            prompt=engine_request.prompt,
            lyrics=engine_request.lyrics,
            model_id=spec.id,
            engine=spec.engine,
            mode=api_request.mode,
            genres=json.dumps(api_request.genres),
            moods=json.dumps(api_request.moods),
            instruments=api_request.instruments,
            bpm=engine_request.bpm,
            key_scale=engine_request.key_scale,
            language=engine_request.language,
            vocal_style=engine_request.vocal_style,
            vocal_gender=api_request.vocal_gender,
            instrumental=engine_request.instrumental,
            duration=meta.duration or engine_request.duration,
            sample_rate=meta.sample_rate,
            channels=meta.channels or 2,
            audio_format=output_format,
            file_path=str(destination),
            artwork_path=str(artwork) if Path(artwork).exists() else "",
            waveform=str(waveform_path) if str(waveform_path) and waveform_path.exists() else "",
            file_size=destination.stat().st_size,
            checksum=sha256_file(destination),
            seed=output.seeds[index] if index < len(output.seeds) else engine_request.seed,
            profile=job.profile,
            params_json=json.dumps(
                {
                    "request": api_request.model_dump(mode="json"),
                    "engine": output.extra,
                    "original": original_path,
                }
            ),
            status="ready",
            source_track_id=api_request.source_track_id,
            job_id=job.id,
        )
        db.add(track)
        tracks.append(track)

    db.commit()
    for track in tracks:
        db.refresh(track)
    return tracks


def waveform_for(layout: Layout, track: Track) -> list[float]:
    """Return cached peaks, computing them once if the job could not."""
    if track.waveform:
        path = Path(track.waveform)
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8")).get("peaks", [])
            except (OSError, json.JSONDecodeError):
                pass
    source = Path(track.file_path)
    if not source.is_file():
        return []
    path = layout.waveform / f"{track.id}.json"
    try:
        return audio_tools.write_waveform(source, path)
    except Exception:  # noqa: BLE001
        logger.warning("Waveform failed for %s", track.id, exc_info=True)
        return []


def export_filename(track: Track, fmt: str | None = None) -> str:
    stem = safe_filename(track.title, "track")
    extension = fmt or track.audio_format or "wav"
    return f"{stem}.{extension}"
