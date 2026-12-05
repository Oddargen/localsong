"""Local audio processing.

Decoding/encoding goes through FFmpeg when it is available (all formats), and
falls back to libsndfile (WAV/FLAC/OGG) so the library still plays, exports and
draws waveforms on machines without FFmpeg installed.

Nothing here resamples or re-encodes a generated track unless the user asked
for an export, so the original AI output is always preserved on disk.
"""

from __future__ import annotations

import json
import logging
import math
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .hardware import find_ffmpeg, find_ffprobe

logger = logging.getLogger(__name__)

FFMPEG_TIMEOUT = 600


class AudioError(RuntimeError):
    pass


@dataclass
class AudioMeta:
    duration: float
    sample_rate: int
    channels: int
    codec: str = ""
    bitrate: int = 0

    def as_dict(self) -> dict:
        return {
            "duration": round(self.duration, 3),
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "codec": self.codec,
            "bitrate": self.bitrate,
        }


def ffmpeg_available() -> bool:
    return find_ffmpeg() is not None


def _run_ffmpeg(args: list[str]) -> subprocess.CompletedProcess:
    binary = find_ffmpeg()
    if not binary:
        raise AudioError("FFmpeg is not installed. Run install.bat to set it up.")
    cmd = [binary, "-hide_banner", "-loglevel", "error", "-y", *args]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise AudioError("FFmpeg timed out.") from exc
    if result.returncode != 0:
        message = (result.stderr or "unknown FFmpeg error").strip().splitlines()[-1]
        raise AudioError(message)
    return result


def probe(path: Path) -> AudioMeta:
    """Read container metadata. FFprobe first, libsndfile fallback."""
    path = Path(path)
    if not path.is_file():
        raise AudioError(f"Missing audio file: {path.name}")

    probe_bin = find_ffprobe()
    if probe_bin:
        try:
            result = subprocess.run(
                [
                    probe_bin,
                    "-v",
                    "error",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=codec_name,sample_rate,channels,bit_rate:format=duration",
                    "-of",
                    "json",
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode == 0 and result.stdout.strip():
                data = json.loads(result.stdout)
                stream = (data.get("streams") or [{}])[0]
                duration = float(data.get("format", {}).get("duration") or 0.0)
                return AudioMeta(
                    duration=duration,
                    sample_rate=int(stream.get("sample_rate") or 0),
                    channels=int(stream.get("channels") or 0),
                    codec=str(stream.get("codec_name") or ""),
                    bitrate=int(stream.get("bit_rate") or 0),
                )
        except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
            logger.debug("ffprobe failed for %s, falling back to libsndfile", path.name)

    try:
        import soundfile as sf  # noqa: PLC0415

        info = sf.info(str(path))
        return AudioMeta(
            duration=float(info.frames) / float(info.samplerate or 1),
            sample_rate=int(info.samplerate),
            channels=int(info.channels),
            codec=info.format.lower(),
        )
    except Exception as exc:  # noqa: BLE001
        raise AudioError(f"Cannot read audio metadata: {exc}") from exc


def read_samples(path: Path, target_rate: int | None = None, mono: bool = True) -> tuple[np.ndarray, int]:
    """Decode to float32 numpy. Used for waveforms and engine inputs."""
    try:
        import soundfile as sf  # noqa: PLC0415

        data, rate = sf.read(str(path), dtype="float32", always_2d=True)
        if mono and data.shape[1] > 1:
            data = data.mean(axis=1, keepdims=True)
        samples = data[:, 0] if mono else data
        if target_rate and rate != target_rate:
            samples = resample(samples, rate, target_rate)
            rate = target_rate
        return samples.astype(np.float32), int(rate)
    except Exception:
        if not ffmpeg_available():
            raise AudioError("Cannot decode this format without FFmpeg.")
        with _temp_wav(path, target_rate or 44100, 1 if mono else 2) as wav:
            import soundfile as sf  # noqa: PLC0415

            data, rate = sf.read(str(wav), dtype="float32", always_2d=True)
            samples = data[:, 0] if mono else data
            return samples.astype(np.float32), int(rate)


class _temp_wav:
    """Context manager that transcodes a file to a temporary WAV."""

    def __init__(self, source: Path, rate: int, channels: int) -> None:
        self.source = Path(source)
        self.rate = rate
        self.channels = channels
        self.path: Path | None = None

    def __enter__(self) -> Path:
        import tempfile

        handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        handle.close()
        self.path = Path(handle.name)
        _run_ffmpeg(
            [
                "-i",
                str(self.source),
                "-vn",
                "-ac",
                str(self.channels),
                "-ar",
                str(self.rate),
                "-c:a",
                "pcm_s16le",
                str(self.path),
            ]
        )
        return self.path

    def __exit__(self, *_exc) -> None:
        if self.path and self.path.exists():
            self.path.unlink(missing_ok=True)


def resample(samples: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    if source_rate == target_rate:
        return samples
    try:
        from scipy.signal import resample_poly  # noqa: PLC0415

        gcd = math.gcd(int(source_rate), int(target_rate))
        return resample_poly(samples, target_rate // gcd, source_rate // gcd).astype(np.float32)
    except Exception:  # noqa: BLE001
        import librosa  # noqa: PLC0415

        return librosa.resample(samples, orig_sr=source_rate, target_sr=target_rate).astype(
            np.float32
        )


def peaks(path: Path, buckets: int = 800) -> list[float]:
    """Per-bucket peak amplitude in 0..1 for waveform rendering."""
    samples, _ = read_samples(path, mono=True)
    if samples.size == 0:
        return []
    samples = np.nan_to_num(samples)
    bucket_count = max(16, min(buckets, samples.size))
    edges = np.linspace(0, samples.size, bucket_count + 1, dtype=int)
    values = []
    for start, end in zip(edges[:-1], edges[1:]):
        chunk = samples[start:end]
        if chunk.size == 0:
            values.append(0.0)
            continue
        values.append(float(np.abs(chunk).max()))
    top = max(values) or 1.0
    return [round(min(1.0, value / top), 4) for value in values]


def write_waveform(path: Path, destination: Path, buckets: int = 800) -> list[float]:
    data = peaks(path, buckets)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps({"peaks": data, "buckets": len(data)}), encoding="utf-8")
    return data


def convert(
    source: Path,
    destination: Path,
    fmt: str = "wav",
    sample_rate: int | None = None,
    bitrate: str = "320k",
) -> Path:
    """Encode to a new container. Never touches the source file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    codec_args: list[str] = []
    suffix = fmt.lower()
    if suffix == "wav":
        codec_args = ["-c:a", "pcm_s24le"]
    elif suffix == "flac":
        codec_args = ["-c:a", "flac", "-compression_level", "8"]
    elif suffix == "mp3":
        codec_args = ["-c:a", "libmp3lame", "-b:a", bitrate]
    elif suffix == "ogg":
        codec_args = ["-c:a", "libvorbis", "-q:a", "6"]
    else:
        raise AudioError(f"Unsupported export format: {fmt}")

    args = ["-i", str(source), "-vn"]
    if sample_rate:
        args += ["-ar", str(sample_rate)]
    args += [*codec_args, str(destination)]
    _run_ffmpeg(args)
    return destination


def trim(source: Path, destination: Path, start: float, end: float, fmt: str = "wav") -> Path:
    if end <= start:
        raise AudioError("Trim end must be after trim start.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    _run_ffmpeg(
        [
            "-i",
            str(source),
            "-ss",
            f"{start:.3f}",
            "-to",
            f"{end:.3f}",
            "-vn",
            "-c:a",
            "flac" if fmt == "flac" else "pcm_s24le",
            str(destination),
        ]
    )
    return destination


def concat(sources: list[Path], destination: Path, fmt: str = "wav") -> Path:
    if not sources:
        raise AudioError("Nothing to concatenate.")
    import tempfile

    listing = Path(tempfile.mkstemp(suffix=".txt")[1])
    try:
        listing.write_text(
            "\n".join(f"file '{Path(item).as_posix().replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for item in sources),
            encoding="utf-8",
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        _run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(listing),
                "-c:a",
                "flac" if fmt == "flac" else "pcm_s24le",
                str(destination),
            ]
        )
        return destination
    finally:
        listing.unlink(missing_ok=True)


def normalize(source: Path, destination: Path, target_lufs: float = -14.0) -> Path:
    """Single-pass EBU R128 loudness normalisation via FFmpeg loudnorm."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    _run_ffmpeg(
        [
            "-i",
            str(source),
            "-af",
            f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11",
            "-c:a",
            "pcm_s24le" if destination.suffix.lower() == ".wav" else "flac",
            str(destination),
        ]
    )
    return destination


def fade(source: Path, destination: Path, fade_in: float = 0.0, fade_out: float = 0.0) -> Path:
    meta = probe(source)
    filters = []
    if fade_in > 0:
        filters.append(f"afade=t=in:st=0:d={fade_in:.2f}")
    if fade_out > 0:
        start = max(0.0, meta.duration - fade_out)
        filters.append(f"afade=t=out:st={start:.2f}:d={fade_out:.2f}")
    if not filters:
        shutil.copy2(source, destination)
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    _run_ffmpeg(
        [
            "-i",
            str(source),
            "-af",
            ",".join(filters),
            "-c:a",
            "pcm_s24le" if destination.suffix.lower() == ".wav" else "flac",
            str(destination),
        ]
    )
    return destination


def write_metadata(source: Path, destination: Path, tags: dict[str, str]) -> Path:
    """Embed title/artist/comment tags (works for mp3, flac, ogg, m4a)."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    args = ["-i", str(source)]
    for key, value in tags.items():
        if value:
            args += ["-metadata", f"{key}={value}"]
    args += ["-c:a", "copy", str(destination)]
    _run_ffmpeg(args)
    return destination


def artwork_for(seed_text: str, destination: Path, title: str = "") -> Path:
    """Deterministic procedural cover art (no downloaded images)."""
    import hashlib

    digest = hashlib.sha256(seed_text.encode("utf-8")).digest()
    base = np.array([digest[0], digest[1], digest[2]], dtype=np.float32) / 255.0
    accent = np.array([digest[3], digest[4], digest[5]], dtype=np.float32) / 255.0
    # Keep palettes deep and saturated so white type stays readable.
    base = 0.10 + base * 0.45
    accent = 0.20 + accent * 0.65

    size = 640
    ys, xs = np.mgrid[0:size, 0:size].astype(np.float32)
    cx, cy = size * (0.30 + digest[6] / 512.0), size * (0.30 + digest[7] / 512.0)
    radius = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2) / (size * 0.95)
    radius = np.clip(radius, 0, 1)[..., None]
    gradient = (1 - radius) ** 1.7
    field = base + (accent - base) * gradient

    # Soft diagonal banding for texture.
    band = (np.sin((xs + ys) / size * math.pi * (2 + digest[8] % 4)) * 0.035)[..., None]
    field = np.clip(field + band, 0, 1)
    rgb = (field * 255).astype(np.uint8)

    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image, ImageDraw, ImageFilter  # noqa: PLC0415

        image = Image.fromarray(rgb, mode="RGB").filter(ImageFilter.GaussianBlur(0.6))
        draw = ImageDraw.Draw(image, "RGBA")
        draw.ellipse(
            [
                cx - size * 0.18,
                cy - size * 0.18,
                cx + size * 0.18,
                cy + size * 0.18,
            ],
            outline=(255, 255, 255, 26),
            width=2,
        )
        draw.ellipse(
            [
                cx - size * 0.03,
                cy - size * 0.03,
                cx + size * 0.03,
                cy + size * 0.03,
            ],
            fill=(255, 255, 255, 18),
        )
        image.save(destination, format="PNG", optimize=True)
    except Exception:  # noqa: BLE001 - Pillow is optional; a flat PPM is still valid art
        destination.with_suffix(".ppm").write_bytes(
            f"P6\n{size} {size}\n255\n".encode() + rgb.tobytes()
        )
    return destination


def to_engine_input(source: Path, destination: Path, sample_rate: int, channels: int = 2) -> Path:
    """Convert an upload/reference into the PCM layout a model expects."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    _run_ffmpeg(
        [
            "-i",
            str(source),
            "-vn",
            "-ac",
            str(channels),
            "-ar",
            str(sample_rate),
            "-c:a",
            "pcm_s16le",
            str(destination),
        ]
    )
    return destination


def duration(path: Path) -> float:
    try:
        return probe(path).duration
    except AudioError:
        return 0.0
