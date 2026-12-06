"""Install the optional AI runtimes, from the app or from the CLI.

The install commands live here once. `tools/install_backend.py` is a thin
command-line front end over the same recipes, and the Settings page runs them
through `InstallManager` so nobody has to copy a `pip install` line out of a
dialog. Nothing here downloads model weights; it installs packages (or clones a
backend repository into `third_party/`) and needs internet once.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import CONFIG
from .paths import Layout

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
THIRD_PARTY = ROOT / "third_party"
PYTHON = sys.executable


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


@dataclass(frozen=True)
class Recipe:
    key: str
    label: str
    description: str
    modules: tuple[str, ...]
    git: tuple[str, str] | None = None
    packages: tuple[str, ...] = ()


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
}

# Which recipe a catalogue family needs, when a recipe can fix it at all.
FAMILY_BACKENDS: dict[str, str] = {
    "acestep": "acestep",
    "heartmula": "heartmula",
    "yue": "yue",
    "musicgen": "musicgen",
}


def recipe_for_family(family: str) -> str:
    return FAMILY_BACKENDS.get(family, "")


def plan(key: str) -> list[list[str]]:
    """Every command the recipe needs, in order, skipping what is installed."""
    recipe = RECIPES[key]
    steps: list[list[str]] = []

    if key == "torch" and not module_present("torch"):
        steps.append(
            [PYTHON, "-m", "pip", "install", "torch", "torchaudio", "--index-url", detect_torch_index()]
        )
    if key == "llm" and sys.platform == "win32":
        steps.append(
            [
                PYTHON,
                "-m",
                "pip",
                "install",
                "llama-cpp-python",
                "--extra-index-url",
                "https://abetlen.github.io/llama-cpp-python/whl/cpu",
            ]
        )
        return steps

    if recipe.git:
        url, folder = recipe.git
        target = THIRD_PARTY / folder
        if target.exists():
            steps.append(["git", "-C", str(target), "pull", "--ff-only"])
        else:
            steps.append(["git", "clone", "--depth", "1", url, str(target)])
        if key != "torch" and not module_present("torch"):
            steps.extend(plan("torch"))
        extra = ["--no-deps"] if key == "acestep" else []
        steps.append([PYTHON, "-m", "pip", "install", *extra, "-e", str(target)])
        return steps

    for package in recipe.packages:
        steps.append([PYTHON, "-m", "pip", "install", package])
    return steps


def run_command(command: list[str], emit) -> int:
    """Run one command, forwarding its output line by line. Returns the exit code."""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0  # type: ignore[attr-defined]
    try:
        process = subprocess.Popen(
            command,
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
                    "installed": all(states.values()),
                    "modules": states,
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

    def _run(self, key: str, steps: list[list[str]]) -> None:
        exit_code = 0
        for command in steps:
            self._emit(f"$ {' '.join(command)}")
            exit_code = run_command(command, self._emit)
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

            hardware.refresh()
            logger.info("Installed runtime %s", key)
