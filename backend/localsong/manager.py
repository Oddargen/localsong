"""Model manager: the single owner of "what is installed and what is loaded".

Only one checkpoint is held in memory at a time. That is deliberate: music
models are 4-19 GB, and silently keeping two loaded is how a 16 GB machine ends
up swapping instead of generating.
"""

from __future__ import annotations

import json
import logging
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from . import hardware
from .config import CONFIG
from .downloader import (
    component_target,
    family_root,
    installed_size,
    manifest_path,
    model_installed,
    read_manifest,
)
from .engines import BaseEngine, EngineContext, EngineError, create_engine
from .engines.base import RuntimeMissing
from .models import InstalledModel
from .paths import Layout
from .installer import recipe_for_spec
from .registry import SPECS, ModelSpec, adapter_available, get_spec

logger = logging.getLogger(__name__)


@dataclass
class LoadedState:
    model_id: str
    engine: BaseEngine
    device: str
    profile: str
    loaded_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)


class ModelManager:
    def __init__(self, layout: Layout) -> None:
        self.layout = layout
        self._lock = threading.RLock()
        self._state: LoadedState | None = None
        self._loading: str | None = None
        self._imports: dict[str, dict[str, str]] = {}

    # -- runtime discovery -------------------------------------------------
    def binaries(self, spec: ModelSpec) -> dict[str, Path]:
        """Native executables a family needs (GGUF models run on a *.cpp runtime)."""
        if not spec.runtime_binaries:
            return {}
        from .downloader import FAMILY_DIRS
        from .engines.native import find_binaries

        return find_binaries(
            spec.runtime_env,
            spec.runtime_binaries,
            self.layout.models / FAMILY_DIRS.get(spec.family, spec.family),
        )

    # -- catalogue ---------------------------------------------------------
    def records(self, db: Session, include_loaded: bool = True) -> list[dict[str, Any]]:
        detected = hardware.detect()
        packages = hardware.backend_packages()
        loaded_id = self._state.model_id if self._state else None
        rows: list[dict[str, Any]] = []
        for spec in SPECS:
            installed = model_installed(self.layout, spec)
            record_db = db.get(InstalledModel, spec.id)
            compatibility, reason = self.compatibility(spec, detected)
            binaries = self.binaries(spec)
            runtime_ok = (
                all(packages.get(module, False) for module in spec.runtime_modules)
                and len(binaries) == len(spec.runtime_binaries)
            )
            rows.append(
                {
                    "spec": spec,
                    "installed": installed,
                    "path": str(family_root(self.layout, spec)),
                    "size_bytes": installed_size(self.layout, spec) if installed else 0,
                    "installed_at": record_db.installed_at if record_db else None,
                    "source": record_db.source if record_db else "",
                    "verified": bool(record_db.verified) if record_db else False,
                    "loaded": include_loaded and loaded_id == spec.id,
                    "loadable": installed and compatibility == "ready" and runtime_ok,
                    "compatibility": compatibility,
                    "compatibility_reason": reason,
                    "runtime_installed": runtime_ok,
                    "runtime_hint": self.runtime_hint(spec, packages, binaries),
                    "install_backend": recipe_for_spec(spec),
                }
            )
        return rows

    def runtime_hint(
        self,
        spec: ModelSpec,
        packages: dict[str, bool],
        binaries: dict[str, Path] | None = None,
    ) -> str:
        if spec.runtime_binaries:
            found = self.binaries(spec) if binaries is None else binaries
            missing_bins = [name for name in spec.runtime_binaries if name not in found]
            if missing_bins:
                label = spec.runtime_label
                return (
                    f"Missing native runtime: {', '.join(missing_bins)}. Install {label} "
                    "from Settings → Backend packages, or set "
                    f"{spec.runtime_env} to its folder."
                )
            return ""
        missing = [module for module in spec.runtime_modules if not packages.get(module, False)]
        if not missing:
            return ""
        return (
            f"Missing Python package{'s' if len(missing) > 1 else ''}: "
            f"{', '.join(missing)}. Install the runtime from the card below — "
            "no terminal needed."
        )

    def compatibility(self, spec: ModelSpec, detected=None) -> tuple[str, str]:
        if not adapter_available(spec):
            return "adapter_missing", (
                f"{spec.display_name} is catalogued but this build has no inference "
                "adapter for it yet, so it cannot be loaded or used for generation."
            )

        detected = detected or hardware.detect()
        packages = hardware.backend_packages()
        missing = [m for m in spec.runtime_modules if not packages.get(m, False)]
        if missing:
            return "runtime_missing", (
                f"The {spec.family_label} runtime is not installed ({', '.join(missing)})."
            )

        if spec.runtime_binaries:
            found = self.binaries(spec)
            missing_bins = [name for name in spec.runtime_binaries if name not in found]
            if missing_bins:
                return "runtime_missing", (
                    f"The {spec.family_label} runtime is not installed "
                    f"(missing {', '.join(missing_bins)})."
                )

        if detected.ram_total_gb < spec.min_ram_gb:
            return "ram_low", (
                f"Needs {spec.min_ram_gb:.0f} GB system RAM; this machine has "
                f"{detected.ram_total_gb:.0f} GB."
            )

        vram = max([gpu.vram_gb for gpu in detected.gpus], default=0.0)
        if vram >= spec.min_vram_gb and detected.gpus:
            return "ready", f"Runs on {detected.gpus[0].name} ({vram:.0f} GB VRAM)."

        if spec.cpu_supported:
            if detected.ram_total_gb >= spec.min_ram_gb:
                return (
                    "ready",
                    "No GPU: will run on CPU. Generation is much slower than on a GPU.",
                )
            return "ram_low", f"Needs {spec.min_ram_gb:.0f} GB RAM for CPU inference."

        if not detected.gpus:
            return "gpu_required", (
                f"{spec.display_name} needs a GPU with {spec.min_vram_gb:.0f} GB VRAM. "
                "This machine has no supported GPU."
            )
        return "vram_low", (
            f"Needs {spec.min_vram_gb:.0f} GB VRAM; the installed GPU has {vram:.1f} GB."
        )

    def recommended(self, db: Session) -> ModelSpec | None:
        detected = hardware.detect()
        installed = [
            spec
            for spec in SPECS
            if model_installed(self.layout, spec) and self.compatibility(spec, detected)[0] == "ready"
        ]
        if not installed:
            return None
        return max(installed, key=lambda spec: spec.quality_rank)

    def ensure_installed(self, spec: ModelSpec) -> None:
        if not model_installed(self.layout, spec):
            raise EngineError(
                f"{spec.display_name} is not installed. Download it from the Models page first."
            )

    # -- loading -----------------------------------------------------------
    @property
    def loaded_model_id(self) -> str | None:
        return self._state.model_id if self._state else None

    @property
    def loading_model_id(self) -> str | None:
        return self._loading

    def load(
        self,
        db: Session,
        model_id: str,
        profile: str = "balanced",
        device: str | None = None,
    ) -> BaseEngine:
        spec = get_spec(model_id)
        with self._lock:
            if (
                self._state
                and self._state.model_id == model_id
                and self._state.profile == profile
                and (device is None or self._state.device == hardware.resolve_device(device))
            ):
                self._state.last_used = time.time()
                return self._state.engine

            self.ensure_installed(spec)
            compatibility, reason = self.compatibility(spec)
            if compatibility != "ready":
                raise EngineError(reason)

            resolved_device = hardware.resolve_device(device or self._device_setting(db))
            self._loading = model_id
            try:
                if self._state is not None:
                    logger.info("Unloading %s to make room", self._state.model_id)
                    try:
                        self._state.engine.unload()
                    except Exception:  # noqa: BLE001
                        logger.exception("Unload failed")
                    self._state = None

                ctx = EngineContext(
                    spec=spec,
                    family_root=family_root(self.layout, spec),
                    work_dir=self.layout.temp / "engine",
                    layout=self.layout,
                    device=resolved_device,
                    profile=profile,
                    options={
                        "cpu_threads": hardware.cpu_threads(self._cpu_threads_setting(db)),
                        "precision": "auto",
                    },
                    cancel_event=threading.Event(),
                )
                ctx.work_dir.mkdir(parents=True, exist_ok=True)
                engine = create_engine(ctx)
                engine.load()
                self._state = LoadedState(
                    model_id=model_id, engine=engine, device=resolved_device, profile=profile
                )
                logger.info(
                    "Loaded %s on %s (%s profile)", model_id, resolved_device, profile
                )
                return engine
            finally:
                self._loading = None

    def unload(self) -> None:
        with self._lock:
            if self._state is None:
                return
            try:
                self._state.engine.unload()
            finally:
                self._state = None

    def bind_job(
        self,
        engine: BaseEngine,
        work_dir: Path,
        cancel_event: threading.Event,
        progress,
        options: dict[str, Any],
    ) -> None:
        """Point a cached engine at the current job's scratch folder."""
        work_dir.mkdir(parents=True, exist_ok=True)
        engine.ctx.work_dir = work_dir
        engine.ctx.cancel_event = cancel_event
        engine.ctx.options.update({**options, "progress": progress})
        if self._state:
            self._state.last_used = time.time()

    def status(self) -> dict[str, Any]:
        if self._state is None:
            return {"loaded": False, "model_id": None, "device": None, "profile": None}
        spec = get_spec(self._state.model_id)
        return {
            "loaded": True,
            "model_id": self._state.model_id,
            "display_name": spec.display_name,
            "family": spec.family,
            "device": self._state.device,
            "profile": self._state.profile,
            "loaded_seconds": round(time.time() - self._state.loaded_at, 1),
        }

    # -- settings helpers --------------------------------------------------
    @staticmethod
    def _device_setting(db: Session) -> str:
        from .settings_store import get_setting

        return str(get_setting(db, "device", "auto"))

    @staticmethod
    def _cpu_threads_setting(db: Session) -> int:
        from .settings_store import get_setting

        return int(get_setting(db, "cpu_threads", 0) or 0)

    # -- verification ------------------------------------------------------
    def verify(self, spec: ModelSpec) -> tuple[bool, str]:
        from .downloader import DownloadManager

        if not model_installed(self.layout, spec):
            return False, "Not installed."
        manager = DownloadManager(self.layout)
        return manager.verify(spec)

    # -- deletion ----------------------------------------------------------
    def delete(self, db: Session, model_id: str) -> dict[str, Any]:
        spec = get_spec(model_id)
        with self._lock:
            if self._state and self._state.model_id == model_id:
                raise EngineError(
                    "Unload this model before deleting it so its files are not in use."
                )

        other_installed = [
            other
            for other in SPECS
            if other.id != model_id and model_installed(self.layout, other)
        ]
        shared_repos = {component.repo_id for other in other_installed for component in other.components}

        removed_bytes = 0
        manifest = read_manifest(self.layout, spec)
        for component in spec.components:
            if component.repo_id in shared_repos:
                continue
            if component.cache:
                entries = [
                    entry
                    for entry in manifest.get("components", [])
                    if entry.get("repo_id") == component.repo_id
                ]
                for entry in entries:
                    for file_entry in entry.get("files", []):
                        path = Path(entry.get("path") or "") / file_entry["path"]
                        if path.is_file():
                            removed_bytes += path.stat().st_size
                            path.unlink(missing_ok=True)
                continue

            target = component_target(self.layout, spec, component)
            if target is None or not target.exists():
                continue
            root = family_root(self.layout, spec)
            if component.folder in {".", ""}:
                # Shared folder: remove only what this component "provides".
                for name in component.provides:
                    path = target / name
                    if path.is_dir():
                        removed_bytes += sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
                        shutil.rmtree(path, ignore_errors=True)
                    elif path.is_file():
                        removed_bytes += path.stat().st_size
                        path.unlink(missing_ok=True)
                continue

            if target.resolve() == root.resolve():
                continue
            removed_bytes += sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
            shutil.rmtree(target, ignore_errors=True)

        manifest_path(self.layout, spec).unlink(missing_ok=True)
        record = db.get(InstalledModel, model_id)
        if record is not None:
            db.delete(record)
            db.commit()
        return {"model_id": model_id, "freed_bytes": removed_bytes}

    # -- import ------------------------------------------------------------
    def start_import(self, db: Session, model_id: str, source_path: str) -> dict[str, str]:
        spec = get_spec(model_id)
        source = Path(source_path).expanduser()
        if not source.is_dir():
            raise EngineError("That path is not a folder.")
        if model_id in self._imports and self._imports[model_id]["status"] == "running":
            raise EngineError("An import for this model is already running.")
        self._imports[model_id] = {"status": "running", "message": "Copying files…"}

        def worker() -> None:
            try:
                self._import(spec, source)
                self._imports[model_id] = {"status": "completed", "message": "Imported."}
            except Exception as exc:  # noqa: BLE001
                logger.exception("Import failed for %s", model_id)
                self._imports[model_id] = {"status": "failed", "message": str(exc)}

        threading.Thread(target=worker, name=f"import-{model_id}", daemon=True).start()
        return self._imports[model_id]

    def import_status(self, model_id: str) -> dict[str, str]:
        return self._imports.get(model_id, {"status": "idle", "message": ""})

    def _import(self, spec: ModelSpec, source: Path) -> None:
        root = family_root(self.layout, spec)
        root.mkdir(parents=True, exist_ok=True)
        copied: list[dict[str, Any]] = []

        for component in spec.components:
            if component.cache:
                raise EngineError(
                    f"{spec.display_name} resolves its weights by repository id and must be "
                    "downloaded through the Models page instead of imported."
                )
            target = component_target(self.layout, spec, component)
            assert target is not None
            candidate = self._locate_source(source, component)
            if candidate is None:
                raise EngineError(
                    f"Expected {component.label} (or its files) inside the folder you chose."
                )
            if candidate.resolve() != target.resolve():
                if target.exists():
                    shutil.rmtree(target, ignore_errors=True)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(candidate, target, dirs_exist_ok=True)
            files = [
                {
                    "path": str(path.relative_to(target)),
                    "size": path.stat().st_size,
                }
                for path in target.rglob("*")
                if path.is_file()
            ]
            copied.append(
                {
                    "repo_id": component.repo_id,
                    "label": component.label,
                    "path": str(target),
                    "cache": False,
                    "files": files,
                }
            )

        manifest = {"model_id": spec.id, "created_at": time.time(), "components": copied}
        path = manifest_path(self.layout, spec)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        size = sum(int(entry["size"]) for c in copied for entry in c["files"])
        from .db import session_scope

        with session_scope() as db:
            record = db.get(InstalledModel, spec.id)
            if record is None:
                record = InstalledModel(model_id=spec.id)
                db.add(record)
            record.display_name = spec.display_name
            record.path = str(root)
            record.size_bytes = size
            record.version = "imported"
            record.source = "import"
            record.license = spec.license
            record.components_json = json.dumps([c.repo_id for c in spec.components])
            record.verified = False

    @staticmethod
    def _locate_source(source: Path, component) -> Path | None:
        """Find the component inside an arbitrary folder the user picked."""
        name = component.repo_id.rsplit("/", 1)[-1]
        candidates = [
            source / name,
            source / component.folder if component.folder not in {".", ""} else source / name,
            source,
        ]
        for candidate in candidates:
            if not candidate.is_dir():
                continue
            checks = component.provides or ()
            if all((candidate / check).exists() for check in checks):
                return candidate
            if candidate is source and component.folder in {".", ""}:
                return candidate
            if candidate.name == name:
                return candidate
        return None


_manager: ModelManager | None = None


def get_manager(layout: Layout | None = None) -> ModelManager:
    global _manager
    if _manager is None:
        from .db import layout as current_layout

        _manager = ModelManager(layout or current_layout())
    return _manager


__all__ = ["ModelManager", "get_manager", "RuntimeMissing", "CONFIG"]
