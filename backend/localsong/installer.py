"""Install the optional AI runtimes, from the app or from the CLI.

The install commands live here once. `tools/install_backend.py` is a thin
command-line front end over the same recipes, and the Settings page runs them
through `InstallManager` so nobody has to copy a `pip install` line (or a CMake
invocation) out of a dialog.

Two kinds of recipe:

* Python packages (`torch`, `acestep`, …) — pip, sometimes after a git clone.
* Native `*.cpp` GGML runtimes (`acestep_cpp`, `audiocpp`, `sa3_cpp`) — a
  prebuilt release archive when the upstream project publishes one for this
  platform, otherwise a clone + CMake source build.

Nothing here downloads model weights; installing a runtime needs internet once.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .config import CONFIG
from .paths import Layout

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
THIRD_PARTY = ROOT / "third_party"
PYTHON = sys.executable
RELEASE_API = "https://api.github.com/repos/{repo}/releases/latest"
_RELEASE_CACHE: dict[tuple[str, tuple[str, ...]], tuple[str, str] | None] = {}


class InstallUnavailable(ValueError):
    """No way to install this runtime on this platform without extra tooling."""


def detect_torch_index() -> str:
    """Pick the right PyTorch wheel channel for this machine."""
    if shutil.which("nvidia-smi"):
        return "https://download.pytorch.org/whl/cu124"
    if sys.platform == "darwin":
        return "https://download.pytorch.org/whl/default"
    return "https://download.pytorch.org/whl/cpu"


def module_present(name: str) -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


# -- steps -------------------------------------------------------------------


@dataclass(frozen=True)
class Command:
    argv: tuple[str, ...]

    def describe(self) -> str:
        return " ".join(self.argv)


@dataclass(frozen=True)
class Download:
    """A release archive fetched and unpacked by this process."""

    url: str
    dest: Path

    def describe(self) -> str:
        return f"download {self.url}"


Step = Command | Download


# -- recipes -----------------------------------------------------------------


@dataclass(frozen=True)
class Recipe:
    key: str
    label: str
    description: str
    modules: tuple[str, ...] = ()
    git: tuple[str, str] | None = None
    packages: tuple[str, ...] = ()
    # Native runtimes: executables to look for, the env var that overrides the
    # location, the release repository and the folder under third_party/.
    binaries: tuple[str, ...] = ()
    env: str = ""
    release: str = ""
    folder: str = ""
    build_targets: tuple[str, ...] = ()

    @property
    def native(self) -> bool:
        return bool(self.binaries)


def _platform_key() -> str:
    if sys.platform.startswith("win"):
        return "win32"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"


# Release asset name patterns per recipe. A pattern that does not match is not
# a failure: the recipe falls back to a source build.
PLATFORM_ASSETS: dict[str, dict[str, tuple[str, ...]]] = {
    "win32": {
        "audiocpp": ("audio-v*-bin-windows-x64-cpu.zip",),
        "sa3_cpp": ("sa3-v*-windows-x64-core.zip",),
    },
    "linux": {
        "audiocpp": (
            "audio-v*-bin-ubuntu-x64-cpu.zip",
            "audio-v*-bin-ubuntu-x64-cpu.tar.gz",
            "audio-v*-bin-ubuntu-x64-cpu-portable.tar.gz",
        ),
        "sa3_cpp": ("sa3-v*-linux-x64-core.zip",),
    },
    "darwin": {
        "audiocpp": ("audio-v*-bin-macos-*metal*.zip", "audio-v*-bin-macos-*metal*.tar.gz"),
        "sa3_cpp": ("sa3-v*-macos-universal.zip",),
    },
}


RECIPES: dict[str, Recipe] = {
    "torch": Recipe(
        key="torch",
        label="PyTorch runtime",
        description="PyTorch, Transformers, Accelerate and safetensors — needed by every PyTorch backend.",
        modules=("torch", "transformers", "accelerate"),
        packages=("transformers>=4.44", "accelerate>=0.34", "safetensors"),
    ),
    "musicgen": Recipe(
        key="musicgen",
        label="MusicGen",
        description="MusicGen and MusicGen-Melody through Transformers (instrumental).",
        modules=("transformers", "accelerate"),
        packages=("transformers>=4.44", "accelerate>=0.34", "scipy"),
    ),
    "acestep": Recipe(
        key="acestep",
        label="ACE-Step 1.5",
        description="The official ACE-Step package (full songs with vocals).",
        modules=("acestep",),
        git=("https://github.com/ACE-Step/ACE-Step-1.5.git", "ACE-Step-1.5"),
    ),
    "heartmula": Recipe(
        key="heartmula",
        label="HeartMuLa",
        description="HeartMuLa through the official heartlib package.",
        modules=("heartlib",),
        git=("https://github.com/HeartMuLa/heartlib.git", "heartlib"),
    ),
    "yue": Recipe(
        key="yue",
        label="YuE2",
        description="YuE2 (CC BY-NC weights, wants 24 GB VRAM).",
        modules=("yue2", "yue_inference"),
        git=("https://github.com/multimodal-art-projection/YuE.git", "YuE2"),
    ),
    "llm": Recipe(
        key="llm",
        label="Local lyrics model",
        description="llama.cpp bindings for generating lyrics on this machine.",
        modules=("llama_cpp",),
        packages=("llama-cpp-python",),
    ),
    "acestep_cpp": Recipe(
        key="acestep_cpp",
        label="acestep.cpp (ACE-Step GGUF)",
        description=(
            "Native GGML runtime for the ACE-Step 1.5 GGUF checkpoints. Builds ace-lm "
            "and ace-synth with CMake; needs a C++17 compiler (MSVC Build Tools on Windows)."
        ),
        binaries=("ace-lm", "ace-synth"),
        env="LOCALSONG_ACESTEP_CPP",
        release="ServeurpersoCom/acestep.cpp",
        folder="acestep.cpp",
    ),
    "audiocpp": Recipe(
        key="audiocpp",
        label="audio.cpp (music and sound-effect GGUFs)",
        description=(
            "Native GGML runtime for MiniMax Music 3, ACE Music V1 Flash and "
            "MOSS-SoundEffect v2 GGUF. Installs the upstream prebuilt CPU build for "
            "this platform."
        ),
        binaries=("audiocpp_cli",),
        env="LOCALSONG_AUDIOCPP",
        release="0xShug0/audio.cpp",
        folder="audio.cpp",
        build_targets=("audiocpp_cli",),
    ),
    "sa3_cpp": Recipe(
        key="sa3_cpp",
        label="sa3.cpp (Stable Audio 3 GGUF)",
        description=(
            "Native GGML runtime for Stable Audio 3 GGUF. Installs the upstream "
            "prebuilt core build for this platform."
        ),
        binaries=("sa3-generate",),
        env="LOCALSONG_SA3_CPP",
        release="betweentwomidnights/sa3.cpp",
        folder="sa3.cpp",
    ),
}

# Which recipe a catalogue family needs, when a recipe can fix it at all.
FAMILY_BACKENDS: dict[str, str] = {
    "acestep": "acestep",
    "heartmula": "heartmula",
    "yue": "yue",
    "musicgen": "musicgen",
}

# Families whose adapter is one of the native runtimes above.
ENGINE_BACKENDS: dict[str, str] = {
    "acestep_gguf": "acestep_cpp",
    "ace_music_gguf": "audiocpp",
    "minimax_gguf": "audiocpp",
    "moss_soundeffect_gguf": "audiocpp",
    "stable_audio_gguf": "sa3_cpp",
}


def recipe_for_family(family: str) -> str:
    return FAMILY_BACKENDS.get(family, "")


def recipe_for_spec(spec) -> str:
    """The install recipe (if any) that makes this checkpoint runnable."""
    engine = getattr(spec, "engine", "")
    if engine in ENGINE_BACKENDS:
        return ENGINE_BACKENDS[engine]
    return recipe_for_family(getattr(spec, "family", ""))


def recipe_installed(recipe: Recipe) -> bool:
    if recipe.native:
        from .engines.native import find_binaries

        found = find_binaries(recipe.env, recipe.binaries)
        return all(name in found for name in recipe.binaries)
    return all(module_present(module) for module in recipe.modules)


# -- release downloads -------------------------------------------------------


def latest_asset(repo: str, patterns: tuple[str, ...]) -> tuple[str, str] | None:
    """Newest GitHub release asset whose name matches one of `patterns`.

    Returns `(name, download_url)`. No network, no match or a rate limit all
    yield `None`, and the caller falls back to a source build.
    """
    if not repo or not patterns:
        return None
    key = (repo, patterns)
    if key in _RELEASE_CACHE:
        return _RELEASE_CACHE[key]
    result: tuple[str, str] | None = None
    try:
        request = urllib.request.Request(
            RELEASE_API.format(repo=repo),
            headers={"Accept": "application/vnd.github+json", "User-Agent": "LocalSong"},
        )
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
            payload = json.loads(response.read().decode("utf-8"))
        from fnmatch import fnmatch

        assets = [
            asset
            for asset in payload.get("assets", [])
            if not asset.get("name", "").endswith("SHA256SUMS")
            and not asset.get("name", "").startswith("SHA256SUMS")
        ]
        for pattern in patterns:
            for asset in assets:
                if fnmatch(asset.get("name", ""), pattern):
                    result = (asset["name"], asset["browser_download_url"])
                    break
            if result:
                break
    except (urllib.error.URLError, OSError, ValueError, KeyError) as exc:
        logger.info("Could not look up a release for %s (%s)", repo, exc)
        result = None
    _RELEASE_CACHE[key] = result
    return result


def _safe_members(names: list[str], dest: Path) -> list[str]:
    """Reject archives that would write outside `dest` (zip-slip)."""
    root = dest.resolve()
    for name in names:
        candidate = (dest / name).resolve()
        if root not in candidate.parents and candidate != root:
            raise ValueError(f"Refusing to unpack '{name}' outside {dest}")
    return names


def download_and_extract(url: str, dest: Path, emit) -> int:
    """Fetch a release archive and unpack it into `dest`. Returns an exit code."""
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / os.path.basename(url.split("?")[0])
    emit(f"-> {url}")
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "LocalSong"})
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
            length = int(response.headers.get("Content-Length") or 0)
            done = 0
            with archive.open("wb") as handle:
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if length and done % (1024 * 1024 * 8) < 1024 * 256:
                        emit(f"   {done / 1024**2:.0f} / {length / 1024**2:.0f} MB")
        emit(f"   saved {done / 1024**2:.1f} MB to {archive}")
    except (urllib.error.URLError, OSError) as exc:
        emit(f"!! download failed: {exc}")
        return 1

    try:
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as bundle:
                _safe_members([item.filename for item in bundle.infolist()], dest)
                bundle.extractall(dest)
        else:
            with tarfile.open(archive) as bundle:
                _safe_members([member.name for member in bundle.getmembers()], dest)
                bundle.extractall(dest)  # noqa: S202 - members checked above
    except (zipfile.BadZipFile, tarfile.TarError, OSError, ValueError) as exc:
        emit(f"!! could not unpack {archive.name}: {exc}")
        return 1
    finally:
        archive.unlink(missing_ok=True)
    emit(f"   unpacked into {dest}")
    return 0


# -- planning ----------------------------------------------------------------


def plan(key: str) -> list[Step]:
    """Every step the recipe needs, in order, skipping what is installed."""
    recipe = RECIPES[key]
    if recipe.native:
        return _plan_native(recipe)

    steps: list[Step] = []

    if key == "torch" and not module_present("torch"):
        steps.append(
            Command(
                (
                    PYTHON,
                    "-m",
                    "pip",
                    "install",
                    "torch",
                    "torchaudio",
                    "--index-url",
                    detect_torch_index(),
                )
            )
        )
    if key == "llm" and sys.platform == "win32":
        steps.append(
            Command(
                (
                    PYTHON,
                    "-m",
                    "pip",
                    "install",
                    "llama-cpp-python",
                    "--extra-index-url",
                    "https://abetlen.github.io/llama-cpp-python/whl/cpu",
                )
            )
        )
        return steps

    if recipe.git:
        url, folder = recipe.git
        target = THIRD_PARTY / folder
        if target.exists():
            steps.append(Command(("git", "-C", str(target), "pull", "--ff-only")))
        else:
            steps.append(Command(("git", "clone", "--depth", "1", url, str(target))))
        if key != "torch" and not module_present("torch"):
            steps.extend(plan("torch"))
        extra = ("--no-deps",) if key == "acestep" else ()
        steps.append(Command((PYTHON, "-m", "pip", "install", *extra, "-e", str(target))))
        if key == "acestep":
            # ACE-Step's own package is installed with --no-deps; the vocals LoRA
            # needs PEFT, which is an optional import for the full-song path.
            steps.append(Command((PYTHON, "-m", "pip", "install", "peft>=0.18.0")))
        return steps

    for package in recipe.packages:
        steps.append(Command((PYTHON, "-m", "pip", "install", package)))
    return steps


def _plan_native(recipe: Recipe) -> list[Step]:
    to_build = [target for target in recipe.build_targets]
    if recipe_installed(recipe):
        return []

    dest = THIRD_PARTY / recipe.folder
    asset = latest_asset(recipe.release, PLATFORM_ASSETS.get(_platform_key(), {}).get(recipe.key, ()))
    if asset is not None:
        return [Download(url=asset[1], dest=dest)]

    build_dir = dest / "build"
    if shutil.which("git") and shutil.which("cmake"):
        THIRD_PARTY.mkdir(parents=True, exist_ok=True)
        steps: list[Step] = []
        if not (dest / ".git").exists():
            steps.append(
                Command(
                    (
                        "git",
                        "clone",
                        "--recurse-submodules",
                        "--depth",
                        "1",
                        f"https://github.com/{recipe.release}.git",
                        str(dest),
                    )
                )
            )
        steps.append(
            Command(
                (
                    "cmake",
                    "-S",
                    str(dest),
                    "-B",
                    str(build_dir),
                    "-DCMAKE_BUILD_TYPE=Release",
                )
            )
        )
        build = ["cmake", "--build", str(build_dir), "--config", "Release", "-j", str(os.cpu_count() or 2)]
        for target in to_build:
            build.extend(["--target", target])
        steps.append(Command(tuple(build)))
        return steps

    raise InstallUnavailable(
        f"No prebuilt {recipe.label} archive exists for {platform.system()} "
        f"{platform.machine()}, and CMake is not installed. Install CMake and a C++17 "
        f"compiler, then press Install again — or build "
        f"https://github.com/{recipe.release} yourself and set {recipe.env}."
    )


def run_command(command: list[str] | tuple[str, ...], emit) -> int:
    """Run one command, forwarding its output line by line. Returns the exit code."""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0  # type: ignore[attr-defined]
    try:
        process = subprocess.Popen(
            list(command),
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
        )
    except (OSError, FileNotFoundError) as error:
        emit(f"!! could not start: {error}")
        return 127
    assert process.stdout is not None
    for line in process.stdout:
        emit(line.rstrip())
    return process.wait()


# -- state and manager -------------------------------------------------------


@dataclass
class InstallState:
    backend: str = ""
    label: str = ""
    status: str = "idle"  # idle | running | succeeded | failed
    started_at: float | None = None
    finished_at: float | None = None
    exit_code: int | None = None
    message: str = ""
    lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "backend": self.backend,
            "label": self.label,
            "status": self.status,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "exit_code": self.exit_code,
            "message": self.message,
            "lines": list(self.lines[-160:]),
        }


class InstallManager:
    """Runs one recipe at a time and keeps its recent output for the UI."""

    def __init__(self, layout: Layout):
        self.layout = layout
        self._lock = threading.Lock()
        self._state = InstallState()
        self._thread: threading.Thread | None = None

    # -- queries -----------------------------------------------------------
    def status(self) -> dict:
        with self._lock:
            return self._state.to_dict()

    def runtimes(self) -> list[dict]:
        rows = []
        for recipe in RECIPES.values():
            states = {module: module_present(module) for module in recipe.modules}
            rows.append(
                {
                    "backend": recipe.key,
                    "label": recipe.label,
                    "description": recipe.description,
                    "installed": recipe_installed(recipe),
                    "modules": states,
                    "native": recipe.native,
                    "env": recipe.env,
                    "needs_internet": True,
                }
            )
        return rows

    # -- mutations ---------------------------------------------------------
    def start(self, key: str) -> dict:
        recipe = RECIPES.get(key)
        if recipe is None:
            raise KeyError(key)
        if not CONFIG.allow_downloads:
            raise ValueError(
                "Downloads are switched off in Settings, so runtimes cannot be installed."
            )
        with self._lock:
            if self._state.status == "running":
                raise RuntimeError("An install is already running. Wait for it to finish.")
            steps = plan(key)
            self._state = InstallState(
                backend=key,
                label=recipe.label,
                status="running" if steps else "succeeded",
                started_at=time.time(),
                message="Installing…" if steps else "Already installed.",
            )
            if not steps:
                self._state.finished_at = time.time()
                return self._state.to_dict()
            thread = threading.Thread(target=self._run, args=(key, steps), daemon=True)
            self._thread = thread
            thread.start()
            return self._state.to_dict()

    def _emit(self, line: str) -> None:
        with self._lock:
            self._state.lines.append(line)

    def _run(self, key: str, steps: list[Step]) -> None:
        exit_code = 0
        for step in steps:
            self._emit(f"$ {step.describe()}")
            if isinstance(step, Download):
                exit_code = download_and_extract(step.url, step.dest, self._emit)
            else:
                exit_code = run_command(step.argv, self._emit)
            if exit_code != 0:
                self._emit(f"!! exit code {exit_code}")
                break
        with self._lock:
            self._state.exit_code = exit_code
            self._state.finished_at = time.time()
            self._state.status = "succeeded" if exit_code == 0 else "failed"
            self._state.message = (
                f"{self._state.label} installed. Restart LocalSong before using it."
                if exit_code == 0
                else f"{self._state.label} could not be installed (exit code {exit_code})."
            )
        if exit_code == 0:
            from . import hardware
            from .engines import native

            native.clear_cache()
            hardware.refresh()
            logger.info("Installed runtime %s", key)
