"""Hardware detection.

Nothing here guesses: CPU/RAM/disk come from psutil + the OS, GPU data comes
from PyTorch when it is installed (authoritative for which backends actually
work) and from vendor tools otherwise. `torch_installed=False` is reported
honestly so the UI can tell the user that no accelerator is usable yet.
"""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

import psutil

from .config import CONFIG
from .paths import PROJECT_ROOT


@dataclass
class Gpu:
    name: str
    vendor: str
    vram_gb: float
    backend: str
    driver: str = ""


@dataclass
class Hardware:
    cpu_name: str
    physical_cores: int
    logical_cores: int
    ram_total_gb: float
    ram_available_gb: float
    gpus: list[Gpu] = field(default_factory=list)
    torch_installed: bool = False
    torch_version: str = ""
    cuda_available: bool = False
    acceleration_backends: list[str] = field(default_factory=list)
    recommended_device: str = "cpu"
    platform: str = ""
    python_version: str = ""
    ffmpeg_available: bool = False
    ffmpeg_version: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _windows_cpu_name() -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
        )
        value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
        winreg.CloseKey(key)
        return str(value).strip()
    except OSError:
        return None


def _cpu_name() -> str:
    name = _windows_cpu_name()
    if name:
        return name
    return platform.processor() or platform.machine() or "Unknown CPU"


def find_ffmpeg() -> str | None:
    if CONFIG.ffmpeg and Path(CONFIG.ffmpeg).exists():
        return CONFIG.ffmpeg
    local = PROJECT_ROOT / "tools" / "ffmpeg" / "bin" / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    if local.exists():
        return str(local)
    return shutil.which("ffmpeg")


def find_ffprobe() -> str | None:
    if CONFIG.ffprobe and Path(CONFIG.ffprobe).exists():
        return CONFIG.ffprobe
    local = PROJECT_ROOT / "tools" / "ffmpeg" / "bin" / ("ffprobe.exe" if sys.platform == "win32" else "ffprobe")
    if local.exists():
        return str(local)
    return shutil.which("ffprobe")


@lru_cache(maxsize=1)
def _ffmpeg_version() -> str:
    binary = find_ffmpeg()
    if not binary:
        return ""
    try:
        out = subprocess.run(
            [binary, "-version"], capture_output=True, text=True, timeout=10, check=False
        )
        first = (out.stdout or "").splitlines()
        return first[0] if first else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _nvidia_smi_gpus() -> list[Gpu]:
    if not shutil.which("nvidia-smi"):
        return []
    try:
        out = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        gpus: list[Gpu] = []
        for line in (out.stdout or "").splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 2:
                continue
            try:
                vram = float(parts[1]) / 1024.0
            except ValueError:
                continue
            gpus.append(
                Gpu(
                    name=parts[0],
                    vendor="NVIDIA",
                    vram_gb=round(vram, 1),
                    backend="cuda",
                    driver=parts[2] if len(parts) > 2 else "",
                )
            )
        return gpus
    except (OSError, subprocess.SubprocessError):
        return []


def _torch_probe() -> tuple[bool, str, bool, list[Gpu], list[str]]:
    """Returns (installed, version, cuda_available, gpus, backends)."""
    try:
        import torch  # noqa: PLC0415 - deliberately lazy, torch import is slow
    except Exception:  # noqa: BLE001 - broken installs are reported, not raised
        return False, "", False, [], []

    version = getattr(torch, "__version__", "")
    backends: list[str] = ["cpu"]
    gpus: list[Gpu] = []

    cuda_available = bool(getattr(torch, "cuda", None) and torch.cuda.is_available())
    hip_version = getattr(getattr(torch, "version", None), "hip", None)
    if cuda_available:
        backend = "rocm" if hip_version else "cuda"
        backends.append(backend)
        try:
            for index in range(torch.cuda.device_count()):
                props = torch.cuda.get_device_properties(index)
                gpus.append(
                    Gpu(
                        name=props.name,
                        vendor="AMD" if hip_version else "NVIDIA",
                        vram_gb=round(props.total_memory / (1024**3), 1),
                        backend=backend,
                        driver=str(getattr(torch.version, "cuda", "") or hip_version or ""),
                    )
                )
        except Exception:  # noqa: BLE001
            pass

    mps = getattr(getattr(torch, "backends", None), "mps", None)
    if mps is not None and getattr(mps, "is_available", lambda: False)():
        backends.append("mps")

    xpu = getattr(torch, "xpu", None)
    if xpu is not None and getattr(xpu, "is_available", lambda: False)():
        backends.append("xpu")

    return True, version, cuda_available, gpus, backends


@lru_cache(maxsize=1)
def detect() -> Hardware:
    memory = psutil.virtual_memory()
    torch_installed, torch_version, cuda_available, gpus, backends = _torch_probe()
    # CPU inference is always an available backend, torch or not.
    backends = list(dict.fromkeys(["cpu", *backends]))
    if not gpus:
        gpus = _nvidia_smi_gpus()
        if gpus:
            backends = list(dict.fromkeys([*backends, "cuda"]))

    if cuda_available:
        recommended = "rocm" if "rocm" in backends else "cuda"
    elif "mps" in backends:
        recommended = "mps"
    elif "xpu" in backends:
        recommended = "xpu"
    else:
        recommended = "cpu"

    ffmpeg = find_ffmpeg()
    return Hardware(
        cpu_name=_cpu_name(),
        physical_cores=psutil.cpu_count(logical=False) or 1,
        logical_cores=psutil.cpu_count(logical=True) or 1,
        ram_total_gb=round(memory.total / (1024**3), 1),
        ram_available_gb=round(memory.available / (1024**3), 1),
        gpus=gpus,
        torch_installed=torch_installed,
        torch_version=torch_version,
        cuda_available=cuda_available,
        acceleration_backends=backends,
        recommended_device=recommended,
        platform=f"{platform.system()} {platform.release()} ({platform.machine()})",
        python_version=platform.python_version(),
        ffmpeg_available=bool(ffmpeg),
        ffmpeg_version=_ffmpeg_version(),
    )


def refresh() -> Hardware:
    detect.cache_clear()
    _ffmpeg_version.cache_clear()
    return detect()


def disk_info(path: Path) -> dict:
    usage = shutil.disk_usage(path)
    return {
        "path": str(path),
        "total_gb": round(usage.total / (1024**3), 1),
        "free_gb": round(usage.free / (1024**3), 1),
        "used_percent": round((usage.used / usage.total) * 100, 1),
    }


def memory_snapshot() -> dict:
    memory = psutil.virtual_memory()
    swap = psutil.swap_memory()
    return {
        "total_gb": round(memory.total / (1024**3), 2),
        "available_gb": round(memory.available / (1024**3), 2),
        "used_percent": memory.percent,
        "swap_used_gb": round(swap.used / (1024**3), 2),
    }


def gpu_memory_snapshot() -> list[dict]:
    """Live VRAM usage, only when PyTorch can report it."""
    try:
        import torch  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return []
    if not (getattr(torch, "cuda", None) and torch.cuda.is_available()):
        return []
    rows = []
    try:
        for index in range(torch.cuda.device_count()):
            allocated = torch.cuda.memory_allocated(index) / (1024**3)
            reserved = torch.cuda.memory_reserved(index) / (1024**3)
            total = torch.cuda.get_device_properties(index).total_memory / (1024**3)
            rows.append(
                {
                    "index": index,
                    "allocated_gb": round(allocated, 2),
                    "reserved_gb": round(reserved, 2),
                    "total_gb": round(total, 1),
                }
            )
    except Exception:  # noqa: BLE001
        return rows
    return rows


def torch_available() -> bool:
    return detect().torch_installed


def resolve_device(preferred: str | None = None) -> str:
    """Map a preference onto a backend that is actually usable."""
    hardware = detect()
    wanted = (preferred or CONFIG.device or "auto").lower()
    if wanted == "auto":
        return hardware.recommended_device
    if wanted in hardware.acceleration_backends:
        return wanted
    return "cpu"


def cpu_threads(preferred: int | None = None) -> int:
    if preferred and preferred > 0:
        return preferred
    if CONFIG.cpu_threads > 0:
        return CONFIG.cpu_threads
    logical = psutil.cpu_count(logical=True) or 2
    return max(1, logical - 1)


def backend_packages() -> dict[str, bool]:
    """Which optional inference runtimes are importable right now."""
    import importlib.util

    packages = {
        "torch": "torch",
        "transformers": "transformers",
        "accelerate": "accelerate",
        "audiocraft": "audiocraft",
        "acestep": "acestep",
        "heartlib": "heartlib",
        "yue2": "yue2",
        "yue_inference": "yue_inference",
    }
    result = {}
    for key, module in packages.items():
        try:
            result[key] = importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            result[key] = False
    return result


def snapshot_json() -> str:
    return json.dumps(detect().to_dict(), indent=2)
