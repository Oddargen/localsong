"""Helpers for GGUF checkpoints.

Two jobs:

* read the GGUF header well enough to say what a file *is* (architecture,
  tensor count, quantisation) without importing a runtime or loading weights;
* find the native `acestep.cpp` binaries that execute those files.

No network, no Python ML packages: GGUF is just a container, and the engine
that runs it is a separate executable built by the user.
"""

from __future__ import annotations

import os
import shutil
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

GGUF_MAGIC = 0x46554747  # b"GGUF" little endian

# GGUF metadata value types (gguf spec, versions 2 and 3).
_UINT8, _INT8, _UINT16, _INT16 = 0, 1, 2, 3
_UINT32, _INT32, _FLOAT32, _BOOL = 4, 5, 6, 7
_STRING, _ARRAY, _UINT64, _INT64, _FLOAT64 = 8, 9, 10, 11, 12

_FIXED_SIZES = {
    _UINT8: ("<B", 1),
    _INT8: ("<b", 1),
    _UINT16: ("<H", 2),
    _INT16: ("<h", 2),
    _UINT32: ("<I", 4),
    _INT32: ("<i", 4),
    _FLOAT32: ("<f", 4),
    _BOOL: ("<?", 1),
    _UINT64: ("<Q", 8),
    _INT64: ("<q", 8),
    _FLOAT64: ("<d", 8),
}

# GGML tensor types worth naming in the UI. Only the ones a music checkpoint
# realistically ships are mapped; anything else stays numeric.
GGML_TYPES = {
    0: "F32",
    1: "F16",
    2: "Q4_0",
    3: "Q4_1",
    6: "Q5_0",
    7: "Q5_1",
    8: "Q8_0",
    9: "Q8_1",
    10: "Q2_K",
    11: "Q3_K",
    12: "Q4_K",
    13: "Q5_K",
    14: "Q6_K",
    15: "Q8_K",
    16: "IQ2_XXS",
    17: "IQ2_XS",
    18: "IQ3_XXS",
    19: "IQ1_S",
    20: "IQ4_NL",
    21: "IQ3_S",
    22: "IQ2_S",
    23: "IQ4_XS",
    24: "I8",
    25: "I16",
    26: "I32",
    27: "I64",
    28: "F64",
    30: "BF16",
}

# GGUF "role" for an ACE-Step / acestep.cpp checkpoint set.
ROLES = ("embedding", "lm", "dit", "vae")

ROLE_LABELS = {
    "embedding": "Text encoder",
    "lm": "Language model",
    "dit": "DiT",
    "vae": "VAE",
}


class GGUFError(ValueError):
    """The file is not a GGUF file this build can read."""


@dataclass
class GGUFFile:
    path: Path
    size_bytes: int
    version: int
    tensor_count: int
    architecture: str
    quant: str
    role: str

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.path.name,
            "path": str(self.path),
            "size_bytes": self.size_bytes,
            "version": self.version,
            "tensor_count": self.tensor_count,
            "architecture": self.architecture,
            "quant": self.quant,
            "role": self.role,
        }


def _read_string(handle: BinaryIO) -> str:
    raw = handle.read(8)
    if len(raw) < 8:
        raise GGUFError("Truncated GGUF string length.")
    (length,) = struct.unpack("<Q", raw)
    if length > 64 * 1024 * 1024:
        raise GGUFError(f"Implausible GGUF string length: {length}")
    data = handle.read(length)
    if len(data) < length:
        raise GGUFError("Truncated GGUF string.")
    return data.decode("utf-8", errors="replace")


def _read_scalar(handle: BinaryIO, value_type: int):
    fmt, size = _FIXED_SIZES[value_type]
    raw = handle.read(size)
    if len(raw) < size:
        raise GGUFError("Truncated GGUF value.")
    (value,) = struct.unpack(fmt, raw)
    return value


def _skip_array(handle: BinaryIO) -> None:
    element_type = struct.unpack("<I", handle.read(4))[0]
    count = struct.unpack("<Q", handle.read(8))[0]
    if element_type == _STRING:
        for _ in range(count):
            length = struct.unpack("<Q", handle.read(8))[0]
            handle.seek(length, os.SEEK_CUR)
        return
    if element_type in _FIXED_SIZES:
        handle.seek(_FIXED_SIZES[element_type][1] * count, os.SEEK_CUR)
        return
    raise GGUFError(f"Unknown GGUF array element type: {element_type}")


def read_gguf(path: Path, keep_tensor_types: bool = True) -> GGUFFile:
    """Parse one GGUF file's header, metadata and tensor table.

    Raises `GGUFError` for anything that is not a readable GGUF file, so a
    stray `.bin` renamed to `.gguf` is reported instead of half-loaded.
    """
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as handle:
        raw = handle.read(4)
        if len(raw) < 4 or struct.unpack("<I", raw)[0] != GGUF_MAGIC:
            raise GGUFError(f"{path.name} is not a GGUF file (bad magic).")
        version = struct.unpack("<I", handle.read(4))[0]
        if version not in (2, 3):
            raise GGUFError(f"{path.name} uses unsupported GGUF version {version}.")
        tensor_count = struct.unpack("<Q", handle.read(8))[0]
        kv_count = struct.unpack("<Q", handle.read(8))[0]

        metadata: dict[str, object] = {}
        for _ in range(kv_count):
            key = _read_string(handle)
            value_type = struct.unpack("<I", handle.read(4))[0]
            if value_type == _STRING:
                metadata[key] = _read_string(handle)
            elif value_type == _ARRAY:
                _skip_array(handle)
            elif value_type in _FIXED_SIZES:
                metadata[key] = _read_scalar(handle, value_type)
            else:
                raise GGUFError(f"Unknown GGUF metadata type {value_type} for '{key}'.")

        quants: list[str] = []
        if keep_tensor_types:
            for _ in range(tensor_count):
                _read_string(handle)  # tensor name
                n_dims = struct.unpack("<I", handle.read(4))[0]
                handle.seek(8 * n_dims, os.SEEK_CUR)
                tensor_type = struct.unpack("<I", handle.read(4))[0]
                handle.seek(8, os.SEEK_CUR)  # offset
                quants.append(GGML_TYPES.get(tensor_type, f"type{tensor_type}"))

    architecture = str(
        metadata.get("general.architecture")
        or metadata.get("general.name")
        or ""
    )
    if quants:
        unique = sorted(set(quants))
        quant = unique[0] if len(unique) == 1 else "+".join(unique[:3])
    else:
        quant = "unknown"
    return GGUFFile(
        path=path,
        size_bytes=size,
        version=version,
        tensor_count=tensor_count,
        architecture=architecture,
        quant=quant,
        role=role_for(path.name),
    )


def role_for(filename: str) -> str:
    """Guess which ACE-Step component a GGUF file holds from its name."""
    name = filename.lower()
    if "5hz-lm" in name or "5hz_lm" in name or "-lm-" in name or name.startswith("lm"):
        return "lm"
    if "embedding" in name or "text-encoder" in name or "text_encoder" in name:
        return "embedding"
    if "vae" in name:
        return "vae"
    if "acestep-v15" in name or "dit" in name:
        return "dit"
    return "unknown"


def scan_directory(directory: Path) -> list[GGUFFile]:
    """Every readable `.gguf` under `directory`, recursively, newest first."""
    directory = Path(directory)
    if not directory.is_dir():
        return []
    found: list[GGUFFile] = []
    for path in sorted(directory.rglob("*.gguf")):
        try:
            found.append(read_gguf(path))
        except (GGUFError, OSError):
            continue
    return found


def select_components(files: list[GGUFFile]) -> dict[str, GGUFFile]:
    """One file per role, preferring the smallest quantisation per role.

    Users routinely keep several quants of the same role around; picking the
    smallest that exists keeps a CPU-only machine from trying the BF16 set.
    """
    chosen: dict[str, GGUFFile] = {}
    for item in sorted(files, key=lambda entry: entry.size_bytes):
        if item.role == "unknown":
            continue
        chosen.setdefault(item.role, item)
    return chosen


def find_acestep_cpp(names: tuple[str, ...], *extra_dirs: Path) -> dict[str, Path]:
    """Locate `ace-lm`, `ace-synth`, ... from an env var, PATH or a models folder.

    `LOCALSONG_ACESTEP_CPP` may be either a directory (the acestep.cpp checkout
    or build folder) or the binary itself. Windows builds add `.exe`.
    """
    candidates: list[Path] = []
    raw = os.environ.get("LOCALSONG_ACESTEP_CPP", "").strip()
    if raw:
        base = Path(raw).expanduser()
        if base.is_file():
            candidates.extend([base.parent, base.parent / "build"])
        else:
            candidates.extend(
                [base, base / "build", base / "bin", base / "build" / "bin"]
            )
    for directory in extra_dirs:
        candidates.extend([Path(directory) / "bin", Path(directory)])

    found: dict[str, Path] = {}
    for name in names:
        for directory in candidates:
            for candidate in (directory / name, directory / f"{name}.exe"):
                if candidate.is_file():
                    found[name] = candidate
                    break
            if name in found:
                break
        if name not in found:
            located = shutil.which(name)
            if located:
                found[name] = Path(located)
    return found


def binary(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name
