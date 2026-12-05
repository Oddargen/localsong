"""Install optional AI runtimes for LocalSong.

The core installer never installs these: PyTorch builds differ per GPU vendor and
music models pull in large dependency trees. This script prints exactly what it
will run, asks for confirmation, and reports what succeeded.

    python tools/install_backend.py --check
    python tools/install_backend.py --backend torch
    python tools/install_backend.py --backend musicgen
    python tools/install_backend.py --backend acestep
    python tools/install_backend.py --backend heartmula
    python tools/install_backend.py --backend yue
    python tools/install_backend.py --backend llm
    python tools/install_backend.py --backend all --yes
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THIRD_PARTY = ROOT / "third_party"
PYTHON = sys.executable

BACKENDS = {
    "torch": {
        "description": "PyTorch runtime (required by every model backend)",
        "packages": {
            "torch": ["torch"],
            "transformers": ["transformers>=4.44"],
            "accelerate": ["accelerate>=0.34"],
            "safetensors": ["safetensors"],
        },
    },
    "musicgen": {
        "description": "MusicGen / MusicGen-Melody via Transformers (instrumental)",
        "packages": {
            "transformers": ["transformers>=4.44"],
            "accelerate": ["accelerate>=0.34"],
            "scipy": ["scipy"],
        },
    },
    "acestep": {
        "description": "ACE-Step 1.5 (official package, full songs + vocals)",
        "git": ("https://github.com/ACE-Step/ACE-Step-1.5.git", "ACE-Step-1.5"),
    },
    "heartmula": {
        "description": "HeartMuLa (official heartlib package)",
        "git": ("https://github.com/HeartMuLa/heartlib.git", "heartlib"),
    },
    "yue": {
        "description": "YuE2 (CC BY-NC weights, needs >=24 GB VRAM)",
        "git": ("https://github.com/multimodal-art-projection/YuE.git", "YuE2"),
    },
    "llm": {
        "description": "llama.cpp bindings for local lyric generation",
        "packages": {"llama-cpp-python": ["llama-cpp-python"]},
    },
}


def module_present(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def check() -> int:
    print(f"Python {sys.version.split()[0]} at {PYTHON}\n")
    rows = [
        ("torch", "PyTorch"),
        ("transformers", "Transformers"),
        ("accelerate", "Accelerate"),
        ("acestep", "ACE-Step 1.5"),
        ("heartlib", "HeartMuLa"),
        ("yue2", "YuE2"),
        ("llama_cpp", "llama.cpp (lyrics)"),
        ("audiocraft", "AudioCraft (MusicGen continuation)"),
    ]
    for module, label in rows:
        print(f"  {'[ok]  ' if module_present(module) else '[--]  '} {label}")
    print("\nInstall one with: python tools/install_backend.py --backend acestep")
    return 0


def run(command: list[str]) -> bool:
    print(f"  $ {' '.join(command)}")
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode != 0:
        print(f"  !! failed with exit code {result.returncode}")
        return False
    return True


def detect_torch_index() -> str:
    """Pick the right PyTorch wheel channel for this machine."""
    if shutil.which("nvidia-smi"):
        return "https://download.pytorch.org/whl/cu124"
    if sys.platform == "darwin":
        return "https://download.pytorch.org/whl/default"
    return "https://download.pytorch.org/whl/cpu"


def install_torch() -> bool:
    if module_present("torch"):
        print("  torch already installed")
    else:
        index = detect_torch_index()
        print(f"  Using PyTorch wheels from {index}")
        if not run([PYTHON, "-m", "pip", "install", "torch", "torchaudio", "--index-url", index]):
            return False
    ok = True
    for package in ("transformers>=4.44", "accelerate>=0.34", "safetensors"):
        ok = run([PYTHON, "-m", "pip", "install", package]) and ok
    return ok


def install_git_backend(name: str) -> bool:
    url, folder = BACKENDS[name]["git"]
    THIRD_PARTY.mkdir(exist_ok=True)
    target = THIRD_PARTY / folder
    if target.exists():
        print(f"  {folder} already cloned — pulling latest")
        run(["git", "-C", str(target), "pull", "--ff-only"])
    else:
        if not shutil.which("git"):
            print("  !! git is required. Install it from https://git-scm.com/download/win")
            return False
        if not run(["git", "clone", "--depth", "1", url, str(target)]):
            return False
    if not module_present("torch"):
        print("  Installing PyTorch first (this backend needs it)")
        if not install_torch():
            return False
    extra = []
    if name == "acestep":
        extra = ["--no-deps"]  # ACE-Step pins its own torch build; keep ours
    return run([PYTHON, "-m", "pip", "install", *extra, "-e", str(target)])


def install_packages(name: str) -> bool:
    ok = True
    for package in BACKENDS[name]["packages"].values():
        ok = run([PYTHON, "-m", "pip", "install", *package]) and ok
    return ok


def install_llm() -> bool:
    if sys.platform == "win32":
        return run(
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
    return run([PYTHON, "-m", "pip", "install", "llama-cpp-python"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Install LocalSong AI backends")
    parser.add_argument("--check", action="store_true", help="report what is installed")
    parser.add_argument(
        "--backend",
        choices=[*BACKENDS, "all"],
        help="backend to install",
    )
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = parser.parse_args()

    if args.check or not args.backend:
        return check()

    targets = list(BACKENDS) if args.backend == "all" else [args.backend]
    print("LocalSong will install:\n")
    for name in targets:
        print(f"  * {BACKENDS[name]['description']}")
    print("\nThis needs internet access once. Model weights are NOT downloaded here.\n")
    if not args.yes:
        answer = input("Continue? [y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Cancelled.")
            return 1

    ok = True
    for name in targets:
        print(f"\n== {name} ==")
        if name == "torch":
            ok = install_torch() and ok
        elif name == "llm":
            ok = install_llm() and ok
        elif "git" in BACKENDS[name]:
            ok = install_git_backend(name) and ok
        else:
            ok = install_packages(name) and ok

    print("\nResult:", "done" if ok else "finished with errors")
    print("Re-run `python tools/install_backend.py --check` to confirm.")
    print("Then restart LocalSong and download a checkpoint from the Models page.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
