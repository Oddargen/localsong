"""Filesystem layout for LocalSong.

Every path the backend touches is derived from here, so storage stays in one
predictable tree and can be moved by changing `LOCALSONG_DATA_DIR`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


@dataclass(frozen=True)
class Layout:
    root: Path
    data: Path
    music: Path
    artwork: Path
    playlists: Path
    lyrics: Path
    cache: Path
    waveform: Path
    logs: Path
    uploads: Path
    temp: Path
    database: Path
    models: Path

    def ensure(self) -> "Layout":
        for directory in (
            self.data,
            self.music,
            self.artwork,
            self.playlists,
            self.lyrics,
            self.cache,
            self.waveform,
            self.logs,
            self.uploads,
            self.temp,
            self.models,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        return self


def build_layout(data_dir: Path | None, models_dir: Path | None) -> Layout:
    data_root = (data_dir or (PROJECT_ROOT / "data")).resolve()
    models_root = (models_dir or (PROJECT_ROOT / "models")).resolve()
    return Layout(
        root=PROJECT_ROOT,
        data=data_root,
        music=data_root / "music",
        artwork=data_root / "artwork",
        playlists=data_root / "playlists",
        lyrics=data_root / "lyrics",
        cache=data_root / "cache",
        waveform=data_root / "cache" / "waveform",
        logs=data_root / "logs",
        uploads=data_root / "uploads",
        temp=data_root / "cache" / "jobs",
        database=data_root / "database.sqlite",
        models=models_root,
    )
