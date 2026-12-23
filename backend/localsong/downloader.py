"""Model download manager.

Design points that matter:

* Nothing starts automatically. Every download is an explicit user action that
  first shows size, components, licence and hardware.
* Downloads are resumable: Hugging Face keeps `.incomplete` files, so retrying
  continues where it stopped.
* A manifest of every file (size + SHA256) is written after a download, which is
  what `verify` compares against later.
* The rest of the app runs with HF_HUB_OFFLINE=1; this module is the single
  place that temporarily lifts it.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from .config import CONFIG
from .models import DownloadTask
from .paths import Layout
from .registry import Component, ModelSpec, get_spec
from .security import sha256_file

logger = logging.getLogger(__name__)

FAMILY_DIRS = {
    "acestep": "acestep",
    "acestep_gguf": "acestep-gguf",
    "acestep_v1": "acestep-v1",
    "heartmula": "heartmula",
    "minimax": "minimax",
    "ace_music": "ace-music",
    "moss_soundeffect": "moss-soundeffect",
    "stable_audio": "stable-audio-3",
    "yue": "yue2",
    "musicgen": "musicgen",
}


def family_root(layout: Layout, spec: ModelSpec) -> Path:
    return layout.models / FAMILY_DIRS.get(spec.family, spec.family)


def manifest_path(layout: Layout, spec: ModelSpec) -> Path:
    return layout.models / ".manifests" / f"{spec.id}.json"


def component_target(layout: Layout, spec: ModelSpec, component: Component) -> Path | None:
    if component.cache:
        return None
    root = family_root(layout, spec)
    return root if component.folder in {".", ""} else root / component.folder


def _matches(name: str, patterns: tuple[str, ...]) -> bool:
    from fnmatch import fnmatch

    return any(fnmatch(name, pattern) for pattern in patterns)


def _download_in_flight(target: Path) -> bool:
    return any(path.suffix == ".incomplete" for path in target.rglob("*.incomplete"))


def component_present(layout: Layout, spec: ModelSpec, component: Component) -> bool:
    manifest = read_manifest(layout, spec)
    if component.cache:
        return any(
            entry.get("repo_id") == component.repo_id for entry in manifest.get("components", [])
        )
    target = component_target(layout, spec, component)
    if target is None or not target.exists():
        return False
    # Never claim a checkpoint is ready while its files are still arriving.
    if _download_in_flight(target):
        return False
    # The manifest is written by the download manager and by Import once every
    # file is in place, so it — not the presence of a folder — is the truth.
    if not any(
        entry.get("repo_id") == component.repo_id for entry in manifest.get("components", [])
    ):
        return False
    checks = component.provides or ()
    return all((target / check).exists() for check in checks)


def model_installed(layout: Layout, spec: ModelSpec) -> bool:
    required = [component for component in spec.components if not component.optional]
    return bool(required) and all(component_present(layout, spec, item) for item in required)


def read_manifest(layout: Layout, spec: ModelSpec) -> dict[str, Any]:
    path = manifest_path(layout, spec)
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _is_cache_metadata(relative: str) -> bool:
    """Hugging Face leaves .cache bookkeeping next to the weights; it is not the model."""
    return ".cache" in Path(relative).parts


def installed_size(layout: Layout, spec: ModelSpec) -> int:
    manifest = read_manifest(layout, spec)
    if manifest:
        # Several components can share one folder ("-"), so count every file once.
        seen: set[tuple[str, str]] = set()
        total = 0
        for component in manifest.get("components", []):
            root = str(component.get("path", ""))
            for file_entry in component.get("files", []):
                relative = str(file_entry.get("path", ""))
                if _is_cache_metadata(relative):
                    continue
                key = (root, relative.lower())
                if key in seen:
                    continue
                seen.add(key)
                total += int(file_entry.get("size", 0))
        return total
    seen_paths: set[Path] = set()
    total = 0
    for component in spec.components:
        target = component_target(layout, spec, component)
        if not target or not target.exists():
            continue
        for path in target.rglob("*"):
            if not path.is_file():
                continue
            resolved = path.resolve()
            if resolved in seen_paths:
                continue
            seen_paths.add(resolved)
            total += path.stat().st_size
    return total


class _ProgressTqdm:
    """Factory for a tqdm subclass that reports bytes into a DownloadTask."""

    @staticmethod
    def build(manager: "DownloadManager", task_id: str):
        try:
            from tqdm.auto import tqdm
        except Exception:  # noqa: BLE001
            return None

        class _Tqdm(tqdm):  # type: ignore[misc, valid-type]
            def update(self, n=1):  # noqa: D102
                if n and n > 0:
                    manager._add_bytes(task_id, int(n))
                return super().update(n)

        return _Tqdm


@dataclass
class _Active:
    task_id: str
    model_id: str
    cancel: threading.Event
    thread: threading.Thread | None = None


class DownloadManager:
    def __init__(self, layout: Layout) -> None:
        self.layout = layout
        self._lock = threading.Lock()
        self._active: dict[str, _Active] = {}
        self._running_models: set[str] = set()
        self._counters: dict[str, int] = {}
        self._counter_lock = threading.Lock()

    # -- public API --------------------------------------------------------
    def active_tasks(self) -> list[str]:
        with self._lock:
            return list(self._active)

    def is_downloading(self, model_id: str) -> bool:
        with self._lock:
            return model_id in self._running_models

    def start(self, db: Session, spec: ModelSpec) -> DownloadTask:
        if not CONFIG.allow_downloads:
            raise RuntimeError(
                "Downloads are disabled in .env (LOCALSONG_ALLOW_DOWNLOADS=0)."
            )
        with self._lock:
            if spec.id in self._running_models:
                raise RuntimeError(f"{spec.display_name} is already downloading.")
            self._running_models.add(spec.id)

        task = DownloadTask(model_id=spec.id, status="running")
        db.add(task)
        db.commit()
        db.refresh(task)

        cancel = threading.Event()
        thread = threading.Thread(
            target=self._run,
            args=(task.id, spec.id, cancel),
            name=f"download-{spec.id}",
            daemon=True,
        )
        with self._lock:
            self._active[task.id] = _Active(task.id, spec.id, cancel, thread)
        thread.start()
        return task

    def resume(self, db: Session, task_id: str) -> DownloadTask:
        task = db.get(DownloadTask, task_id)
        if task is None:
            raise KeyError("Download task not found.")
        spec = get_spec(task.model_id)
        with self._lock:
            if spec.id in self._running_models:
                raise RuntimeError(f"{spec.display_name} is already downloading.")
        new_task = self.start(db, spec)
        task.status = "superseded"
        db.commit()
        return new_task

    def stop(self, task_id: str, paused: bool = False) -> None:
        with self._lock:
            active = self._active.get(task_id)
        if active is None:
            return
        active.cancel.set()
        active.thread and active.thread.join(timeout=2)
        with self._lock:
            self._active.pop(task_id, None)
            self._running_models.discard(active.model_id)

    # -- internals ---------------------------------------------------------
    def _add_bytes(self, task_id: str, amount: int) -> None:
        # tqdm calls this thousands of times per second; accumulate in memory and
        # let `_flush_loop` persist a few times per second instead.
        with self._counter_lock:
            self._counters[task_id] = self._counters.get(task_id, 0) + int(amount)

    def _flush_loop(self, task_id: str, stop: threading.Event) -> None:
        from .db import session_scope
        from .models import DownloadTask as Task

        while not stop.wait(1.2):
            with self._counter_lock:
                pending = self._counters.pop(task_id, 0)
            if not pending:
                continue
            try:
                with session_scope() as db:
                    task = db.get(Task, task_id)
                    if task is None:
                        return
                    task.bytes_done = min(task.bytes_total or 10**12, task.bytes_done + pending)
            except Exception:  # noqa: BLE001 - progress must never break a download
                logger.debug("Could not record download progress", exc_info=True)

    def _update(self, task_id: str, **fields: Any) -> None:
        from .db import session_scope
        from .models import DownloadTask as Task

        with session_scope() as db:
            task = db.get(Task, task_id)
            if task is None:
                return
            for key, value in fields.items():
                setattr(task, key, value)

    def expected_bytes(self, spec: ModelSpec) -> int:
        """Ask the Hub for exact sizes so the progress bar is truthful."""
        total = 0
        try:
            _enable_network()
            from huggingface_hub import HfApi

            api = HfApi(token=CONFIG.hf_token or None)
            for component in spec.components:
                info = api.model_info(
                    component.repo_id,
                    files_metadata=True,
                    revision="main",
                    token=CONFIG.hf_token or None,
                )
                for sibling in info.siblings or []:
                    name = getattr(sibling, "rfilename", "")
                    if component.patterns and not _matches(name, component.patterns):
                        continue
                    size = getattr(sibling, "size", None)
                    if size is None and getattr(sibling, "lfs", None):
                        size = getattr(sibling.lfs, "size", None)
                    total += int(size or 0)
        except Exception as exc:  # noqa: BLE001 - offline: fall back to catalogue estimate
            logger.info("Could not query exact sizes (%s); using catalogue estimate", exc)
            total = int(spec.approx_size_gb * 1024**3)
        return total

    def _run(self, task_id: str, model_id: str, cancel: threading.Event) -> None:
        from .db import session_scope
        from .models import DownloadTask as Task

        spec = get_spec(model_id)
        self._update(task_id, status="running")
        total = self.expected_bytes(spec)
        self._update(task_id, bytes_total=total)
        started = time.time()
        stop_flush = threading.Event()
        flusher = threading.Thread(
            target=self._flush_loop, args=(task_id, stop_flush), daemon=True
        )
        flusher.start()
        try:
            _enable_network()
            for component in spec.components:
                if cancel.is_set():
                    raise _Paused()
                self._update(task_id, current_file=component.label)
                self._download_component(task_id, spec, component, cancel)

            if cancel.is_set():
                raise _Paused()

            self._update(task_id, status="verifying", current_file="Verifying checksums")
            manifest = self._build_manifest(spec, cancel)
            path = manifest_path(self.layout, spec)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

            size = sum(
                int(file_entry["size"])
                for component in manifest["components"]
                for file_entry in component["files"]
            )
            self._record_install(spec, size, manifest)
            self._update(
                task_id,
                status="completed",
                bytes_done=size,
                bytes_total=size,
                current_file="Installed",
                error="",
            )
            logger.info(
                "Downloaded %s (%.1f GB) in %.0fs",
                spec.id,
                size / 1024**3,
                time.time() - started,
            )
        except _Paused:
            self._update(task_id, status="paused", current_file="Paused")
        except Exception as exc:  # noqa: BLE001
            logger.exception("Download failed for %s", spec.id)
            self._update(task_id, status="failed", error=str(exc)[:2000])
        finally:
            stop_flush.set()
            with self._counter_lock:
                self._counters.pop(task_id, None)
            with self._lock:
                self._active.pop(task_id, None)
                self._running_models.discard(model_id)
            with session_scope() as db:
                task = db.get(Task, task_id)
                if task and task.status == "running":
                    task.status = "failed"
                    task.error = task.error or "Download interrupted"
            _restore_offline()

    def _download_component(
        self, task_id: str, spec: ModelSpec, component: Component, cancel: threading.Event
    ) -> None:
        from huggingface_hub import snapshot_download

        tqdm_cls = _ProgressTqdm.build(self, task_id)
        kwargs: dict[str, Any] = {
            "repo_id": component.repo_id,
            "revision": "main",
            "token": CONFIG.hf_token or None,
            "max_workers": 4,
        }
        # GGUF repositories hold every quantisation of every component; only
        # fetch the files this model entry actually needs.
        if component.patterns:
            kwargs["allow_patterns"] = list(component.patterns)
        if tqdm_cls is not None:
            kwargs["tqdm_class"] = tqdm_cls

        target = component_target(self.layout, spec, component)
        if target is not None:
            target.mkdir(parents=True, exist_ok=True)
            kwargs["local_dir"] = str(target)

        try:
            snapshot_download(**kwargs)
        except TypeError as exc:
            # Hugging Face Hub changed keywords between majors; drop only the
            # optional ones so byte progress keeps working where possible.
            message = str(exc)
            for key in ("tqdm_class", "max_workers"):
                if key in message:
                    kwargs.pop(key, None)
            snapshot_download(**kwargs)

        if cancel.is_set():
            raise _Paused()

    def _build_manifest(self, spec: ModelSpec, cancel: threading.Event) -> dict[str, Any]:
        components = []
        # Components that share a folder must not each claim the same file: the
        # manifest is what sizes and verification are read from.
        seen: set[Path] = set()
        for component in spec.components:
            target = component_target(self.layout, spec, component)
            files = []
            if target is not None and target.exists():
                for file in sorted(target.rglob("*")):
                    if not file.is_file() or file.name.endswith(".incomplete"):
                        continue
                    if _is_cache_metadata(str(file.relative_to(target))):
                        continue
                    resolved = file.resolve()
                    if resolved in seen:
                        continue
                    seen.add(resolved)
                    if cancel.is_set():
                        raise _Paused()
                    files.append(
                        {
                            "path": str(file.relative_to(target)),
                            "size": file.stat().st_size,
                            "sha256": sha256_file(file),
                        }
                    )
            else:
                # Cached component: resolve the snapshot we just fetched.
                from huggingface_hub import snapshot_download

                snapshot = Path(snapshot_download(repo_id=component.repo_id))
                for file in sorted(snapshot.rglob("*")):
                    if file.is_file() and file.suffix != ".incomplete":
                        resolved = file.resolve()
                        if resolved in seen:
                            continue
                        seen.add(resolved)
                        files.append(
                            {
                                "path": str(file.relative_to(snapshot)),
                                "size": file.stat().st_size,
                                "sha256": sha256_file(file),
                            }
                        )
                target = snapshot
            components.append(
                {
                    "repo_id": component.repo_id,
                    "label": component.label,
                    "path": str(target) if target else "",
                    "cache": component.cache,
                    "files": files,
                }
            )
        return {
            "model_id": spec.id,
            "created_at": time.time(),
            "components": components,
        }

    def _record_install(self, spec: ModelSpec, size: int, manifest: dict[str, Any]) -> None:
        from .db import session_scope
        from .models import InstalledModel
        from . import __version__

        with session_scope() as db:
            record = db.get(InstalledModel, spec.id)
            if record is None:
                record = InstalledModel(model_id=spec.id)
                db.add(record)
            record.display_name = spec.display_name
            record.path = str(family_root(self.layout, spec))
            record.size_bytes = size
            record.version = __version__
            record.source = "download"
            record.license = spec.license
            record.components_json = json.dumps(
                [component.repo_id for component in spec.components]
            )
            record.verified = True

    # -- verification ------------------------------------------------------
    def verify(self, spec: ModelSpec) -> tuple[bool, str]:
        """Re-hash installed files and compare against the saved manifest."""
        manifest = read_manifest(self.layout, spec)
        if not manifest:
            return False, "No install manifest - verification is unavailable for this model."
        checked = 0
        for component in manifest.get("components", []):
            root = Path(component.get("path") or "")
            for file_entry in component.get("files", []):
                path = root / file_entry["path"]
                if not path.is_file():
                    return False, f"Missing file: {file_entry['path']}"
                if path.stat().st_size != int(file_entry["size"]):
                    return False, f"Size mismatch: {file_entry['path']}"
                if file_entry.get("sha256") and sha256_file(path) != file_entry["sha256"]:
                    return False, f"Checksum mismatch: {file_entry['path']}"
                checked += 1
        return True, f"Verified {checked} files."


class _Paused(Exception):
    pass


def _enable_network() -> None:
    os.environ["HF_HUB_OFFLINE"] = "0"
    os.environ["TRANSFORMERS_OFFLINE"] = "0"
    # Plain, range-resumable HTTP is far more predictable than the Xet
    # accelerator, which stalls on some Windows connections.
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    try:
        from huggingface_hub import constants as hf_constants

        hf_constants.HF_HUB_OFFLINE = False
    except Exception:  # noqa: BLE001
        pass


def _restore_offline() -> None:
    if not CONFIG.offline:
        return
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        from huggingface_hub import constants as hf_constants

        hf_constants.HF_HUB_OFFLINE = True
    except Exception:  # noqa: BLE001
        pass
