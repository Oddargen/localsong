"""Running GGUF checkpoints through a native `*.cpp` runtime.

GGUF music checkpoints are not loaded by Python. Each family is executed by a
separate open-source C++/GGML program:

* `acestep.cpp`  - `ace-lm` + `ace-synth` for ACE-Step 1.5,
* `audio.cpp`    - `audiocpp_cli` for ACE Music V1 Flash, MiniMax Music 3 (and others),
* `sa3.cpp`      - `sa3-generate` for Stable Audio 3.

This module locates those executables and runs them with cancellation and a
timeout. Nothing here downloads anything: the binaries are installed from
Settings → Backend packages, built by the user, or pointed at with an
environment variable. When they are absent the engines refuse to run and say
so instead of pretending the checkpoint works.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .base import EngineError, GenerationCancelled, RuntimeMissing

ROOT = Path(__file__).resolve().parents[3]
THIRD_PARTY = ROOT / "third_party"

# family -> environment variable naming the checkout / build folder
RUNTIME_ENV = {
    "acestep_gguf": "LOCALSONG_ACESTEP_CPP",
    "ace_music_gguf": "LOCALSONG_AUDIOCPP",
    "minimax_gguf": "LOCALSONG_AUDIOCPP",
    "moss_soundeffect_gguf": "LOCALSONG_AUDIOCPP",
    "stable_audio_gguf": "LOCALSONG_SA3_CPP",
}

RUNTIME_LABELS = {
    "acestep_gguf": "acestep.cpp",
    "ace_music_gguf": "audio.cpp",
    "minimax_gguf": "audio.cpp",
    "moss_soundeffect_gguf": "audio.cpp",
    "stable_audio_gguf": "sa3.cpp",
}

# Install recipe that provides each runtime.
RUNTIME_RECIPES = {
    "acestep_gguf": "acestep_cpp",
    "ace_music_gguf": "audiocpp",
    "minimax_gguf": "audiocpp",
    "moss_soundeffect_gguf": "audiocpp",
    "stable_audio_gguf": "sa3_cpp",
}

_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "ggml"}
_MAX_DEPTH = 5
_CACHE: dict[tuple[str, tuple[str, ...], tuple[str, ...]], dict[str, Path]] = {}


def runtime_env(engine: str) -> str:
    return RUNTIME_ENV.get(engine, "")


def runtime_label(engine: str) -> str:
    return RUNTIME_LABELS.get(engine, "the native runtime")


def clear_cache() -> None:
    """Called after an install so a freshly built binary is seen immediately."""
    _CACHE.clear()


def executable(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def _directories(root: Path, depth: int = 0) -> list[Path]:
    found = [root]
    if depth >= _MAX_DEPTH or not root.is_dir():
        return found
    try:
        children = [child for child in root.iterdir() if child.is_dir()]
    except OSError:
        return found
    for child in children:
        if child.name in _SKIP_DIRS or child.name.startswith("."):
            continue
        found.extend(_directories(child, depth + 1))
    return found


def _locate_in(directory: Path, name: str) -> Path | None:
    for candidate in (directory / name, directory / f"{name}.exe"):
        if candidate.is_file():
            return candidate
    return None


def _search(root: Path, name: str) -> Path | None:
    for directory in _directories(root):
        hit = _locate_in(directory, name)
        if hit is not None:
            return hit
    return None


def find_binaries(
    env_var: str,
    names: tuple[str, ...],
    *roots: Path | str,
) -> dict[str, Path]:
    """Locate each executable from an env var, the given roots, or PATH.

    The env var may point at a checkout, a build folder or the executable
    itself; both release archives and CMake builds put the binary a few folders
    deep, so a bounded walk of each root is the reliable answer.
    """
    key = (
        f"{env_var}={os.environ.get(env_var, '') if env_var else ''}",
        tuple(names),
        tuple(str(root) for root in roots),
    )
    cached = _CACHE.get(key)
    if cached is not None:
        return dict(cached)

    directories: list[Path] = []
    raw = os.environ.get(env_var, "").strip() if env_var else ""
    if raw:
        base = Path(raw).expanduser()
        if base.is_file():
            directories.append(base.parent)
        else:
            directories.extend([base, base / "build", base / "bin", base / "build" / "bin"])
    for root in roots:
        base = Path(root)
        directories.extend([base, base / "bin", base / "build"])

    found: dict[str, Path] = {}
    for name in names:
        for directory in directories:
            hit = _locate_in(directory, name)
            if hit is not None:
                found[name] = hit
                break
        if name in found:
            continue
        for root in (*roots, THIRD_PARTY):
            hit = _search(Path(root), name)
            if hit is not None:
                found[name] = hit
                break
        if name in found:
            continue
        which = shutil.which(name) or shutil.which(executable(name))
        if which:
            found[name] = Path(which)

    _CACHE[key] = dict(found)
    return found


def device_backend(device: str) -> str:
    """Map LocalSong's device name onto the backends these runtimes accept."""
    value = (device or "cpu").lower()
    if value in {"cuda", "rocm"}:
        return "cuda" if value == "cuda" else "vulkan"
    if value in {"mps", "metal"}:
        return "metal"
    if value == "vulkan":
        return "vulkan"
    return "cpu"


class NativeEngineMixin:
    """Cancellation-aware subprocess handling shared by the native engines."""

    ctx: object
    log: object

    def _run(self, argv: list[str], timeout: float) -> str:
        ctx = self.ctx  # type: ignore[assignment]
        self.log.info("%s: %s", Path(argv[0]).name, " ".join(str(part) for part in argv))  # type: ignore[attr-defined]
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0  # type: ignore[attr-defined]
        try:
            process = subprocess.Popen(  # noqa: S603 - argv built here, no shell
                [str(part) for part in argv],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=flags,
            )
        except FileNotFoundError as exc:
            raise RuntimeMissing(f"Could not start {argv[0]}: {exc}") from exc

        # Drain the pipe continuously. These runtimes write model-load and
        # step progress to stdout/stderr; if nobody reads it, the pipe buffer
        # fills and the child blocks forever.
        lines: list[str] = []

        def drain() -> None:
            assert process.stdout is not None
            for raw in process.stdout:
                text = raw.rstrip()
                lines.append(text)
                if text:
                    self.log.info("%s: %s", Path(argv[0]).name, text)  # type: ignore[attr-defined]

        reader = threading.Thread(target=drain, name="native-runtime-log", daemon=True)
        reader.start()

        started = time.time()
        try:
            while process.poll() is None:
                if ctx.cancel_event.is_set():  # type: ignore[attr-defined]
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                    raise GenerationCancelled("Generation cancelled.")
                if time.time() - started > timeout:
                    process.kill()
                    raise EngineError(
                        f"{Path(argv[0]).name} exceeded {timeout / 60:.0f} minutes and was stopped."
                    )
                time.sleep(0.2)
        finally:
            reader.join(timeout=5)
            if process.stdout is not None:
                process.stdout.close()

        if process.returncode not in (0, None):
            tail = [line for line in lines if line.strip()][-8:]
            raise EngineError(
                f"{Path(argv[0]).name} failed (exit {process.returncode}). " + " ".join(tail)
            )
        return "\n".join(lines)
