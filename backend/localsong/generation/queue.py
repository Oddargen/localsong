"""Background generation queue.

One worker thread by default. A job walks through real stages; progress only
moves when the backend reports it, otherwise the stage is sent with
`progress=None` and the UI shows an indeterminate bar.

Cancellation is cooperative: the queue sets an event, the engine checks it at
safe points and between phases. A backend that cannot be interrupted
mid-inference (HeartMuLa, YuE2) is cancelled at the end of its call and its
output is discarded, so the library never receives a half-wanted song.
"""

from __future__ import annotations

import json
import logging
import queue
import shutil
import threading
import time
from pathlib import Path
from typing import Any

import psutil
from sqlalchemy.orm import Session

from ..config import CONFIG
from ..db import session_scope
from ..engines.base import EngineError, GenerationCancelled
from ..events import BUS
from ..manager import ModelManager
from ..models import Job, Track, utcnow
from ..paths import Layout
from ..registry import ModelSpec, adapter_available, get_spec
from ..schemas import GenerationRequest as ApiRequest
from ..settings_store import get_setting
from .builder import build_request, check_capabilities
from .store import persist_tracks

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {
    "queued",
    "checking_hardware",
    "loading_model",
    "processing",
    "generating",
    "decoding_audio",
    "saving",
}

TERMINAL_STATUSES = {"completed", "failed", "cancelled"}


class JobReporter:
    """Owns a job's status row, its log file and its progress events."""

    def __init__(self, job_id: str, layout: Layout) -> None:
        self.job_id = job_id
        self.layout = layout
        self.log_path = layout.logs / f"job-{job_id}.log"
        self._last_write = 0.0
        self._last_fraction: float | None = None
        self._handler: logging.Handler | None = None
        self._logger = logging.getLogger("localsong.engine")
        self._logger.setLevel(logging.INFO)

    def __enter__(self) -> "JobReporter":
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(self.log_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        self._handler = handler
        self._logger.addHandler(handler)
        return self

    def __exit__(self, *_exc) -> None:
        if self._handler is not None:
            self._logger.removeHandler(self._handler)
            self._handler.close()
            self._handler = None

    # -- writes ------------------------------------------------------------
    def _write(self, **fields: Any) -> None:
        with session_scope() as db:
            job = db.get(Job, self.job_id)
            if job is None:
                return
            for key, value in fields.items():
                setattr(job, key, value)

    def stage(self, status: str, stage: str, fraction: float | None = None) -> None:
        payload = {
            "status": status,
            "stage": stage,
            "progress": fraction if fraction is not None else 0.0,
        }
        if status == "generating" and fraction is None:
            payload["indeterminate"] = True
        self._write(
            status=status,
            stage=stage,
            progress=fraction if fraction is not None else 0.0,
        )
        BUS.publish("job.updated", {"job_id": self.job_id, **payload})

    def progress(self, fraction: float | None, message: str) -> None:
        """Called from the engine thread, possibly very often."""
        now = time.monotonic()
        if fraction is None:
            # Stage-only update. Throttle hard: the text changes rarely.
            if now - self._last_write < 1.5:
                return
            self._last_write = now
            self._write(stage=message)
            BUS.publish(
                "job.updated",
                {"job_id": self.job_id, "status": "generating", "stage": message, "indeterminate": True},
            )
            return

        self._last_fraction = fraction
        BUS.publish(
            "job.updated",
            {
                "job_id": self.job_id,
                "status": "generating",
                "stage": message,
                "progress": round(fraction, 4),
            },
        )
        if now - self._last_write < 0.8:
            return
        self._last_write = now
        self._write(stage=message, progress=round(fraction, 4))

    def complete(self, track_id: str) -> None:
        with session_scope() as db:
            job = db.get(Job, self.job_id)
            if job is None:
                return
            job.status = "completed"
            job.stage = "Completed"
            job.progress = 1.0
            job.track_id = track_id
            job.finished_at = utcnow()
        BUS.publish(
            "job.updated",
            {
                "job_id": self.job_id,
                "status": "completed",
                "stage": "Completed",
                "progress": 1.0,
                "track_id": track_id,
            },
        )

    def fail(self, status: str, message: str) -> None:
        with session_scope() as db:
            job = db.get(Job, self.job_id)
            if job is None:
                return
            job.status = status
            job.stage = "Cancelled" if status == "cancelled" else "Failed"
            job.error = message[:4000]
            job.finished_at = utcnow()
        BUS.publish(
            "job.updated",
            {"job_id": self.job_id, "status": status, "stage": message, "error": message},
        )

    def log_tail(self, lines: int = 40) -> str:
        try:
            content = self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            return "\n".join(content[-lines:])
        except OSError:
            return ""


def job_log_tail(job: Job, layout: Layout, lines: int = 40) -> str:
    path = Path(job.log_path) if job.log_path else layout.logs / f"job-{job.id}.log"
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(content[-lines:])
    except OSError:
        return ""


class GenerationQueue:
    def __init__(self, manager: ModelManager, layout: Layout, workers: int | None = None) -> None:
        self.manager = manager
        self.layout = layout
        self.worker_count = max(1, workers or CONFIG.max_concurrent_jobs)
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._workers: list[threading.Thread] = []
        self._cancel: dict[str, threading.Event] = {}
        self._active: set[str] = set()
        self._lock = threading.Lock()
        self._stopped = threading.Event()

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        if self._workers:
            return
        for index in range(self.worker_count):
            thread = threading.Thread(
                target=self._loop, name=f"generation-worker-{index}", daemon=True
            )
            thread.start()
            self._workers.append(thread)
        logger.info("Generation queue started with %d worker(s)", self.worker_count)

    def shutdown(self) -> None:
        self._stopped.set()
        for _ in self._workers:
            self._queue.put(None)
        for event in self._cancel.values():
            event.set()
        self._workers.clear()

    # -- public API --------------------------------------------------------
    def submit(self, db: Session, payload: ApiRequest) -> Job:
        spec = get_spec(payload.model_id)  # KeyError -> 404 in the router

        # Catalogue-only entries are refused before the installed check: telling
        # someone to download 53 GB for a model that can never run would be
        # worse than useless.
        if not adapter_available(spec):
            raise EngineError(
                f"{spec.display_name} is catalogued but not runnable in this build: no "
                "inference adapter exists for it yet. Its weights can still be downloaded "
                "and verified from the Models page."
            )

        from ..downloader import model_installed

        if not model_installed(self.layout, spec):
            raise EngineError(
                f"{spec.display_name} is not installed yet. Download it from the Models page."
            )

        compatibility, reason = self.manager.compatibility(spec)
        if compatibility != "ready":
            raise EngineError(reason)

        # Validate now so the user gets an immediate 4xx instead of a failed job.
        check_capabilities(payload, spec)
        build_request(db, self.layout, payload, spec)

        job = Job(
            mode=payload.mode,
            model_id=payload.model_id,
            engine=spec.engine,
            profile=payload.profile,
            status="queued",
            stage="Queued",
            progress=0.0,
            prompt=payload.prompt or payload.lyrics[:200],
            params_json=payload.model_dump_json(),
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        job.log_path = str(self.layout.logs / f"job-{job.id}.log")
        db.commit()

        self._queue.put(job.id)
        BUS.publish(
            "job.created",
            {"job_id": job.id, "status": "queued", "model_id": job.model_id},
        )
        logger.info("Queued job %s (%s / %s)", job.id, payload.mode, spec.id)
        return job

    def cancel(self, db: Session, job_id: str) -> Job:
        job = db.get(Job, job_id)
        if job is None:
            raise KeyError("Job not found.")
        if job.status in TERMINAL_STATUSES:
            return job

        job.cancel_requested = True
        with self._lock:
            event = self._cancel.get(job_id)
        if event is not None:
            event.set()

        if job.status == "queued":
            job.status = "cancelled"
            job.stage = "Cancelled"
            job.finished_at = utcnow()
        else:
            job.stage = "Cancelling…"
        db.commit()
        db.refresh(job)
        BUS.publish("job.updated", {"job_id": job.id, "status": job.status, "stage": job.stage})
        return job

    def counts(self) -> tuple[int, int]:
        with self._lock:
            active = len(self._active)
        return self._queue.qsize(), active

    def active_job_ids(self) -> list[str]:
        with self._lock:
            return sorted(self._active)

    # -- worker ------------------------------------------------------------
    def _loop(self) -> None:
        while not self._stopped.is_set():
            job_id = self._queue.get()
            if job_id is None:
                self._queue.task_done()
                continue
            with self._lock:
                self._active.add(job_id)
            try:
                self._execute(job_id)
            except Exception:  # noqa: BLE001 - a worker must never die
                logger.exception("Unhandled error in job %s", job_id)
            finally:
                with self._lock:
                    self._active.discard(job_id)
                    self._cancel.pop(job_id, None)
                self._queue.task_done()

    def _execute(self, job_id: str) -> None:
        with session_scope() as db:
            job = db.get(Job, job_id)
            if job is None:
                return
            if job.cancel_requested:
                job.status = "cancelled"
                job.stage = "Cancelled"
                job.finished_at = utcnow()
                return
            payload = ApiRequest.model_validate_json(job.params_json)
            spec = get_spec(job.model_id)
            profile = job.profile
            job.started_at = utcnow()
            job.status = "checking_hardware"
            job.stage = "Checking hardware"
            job.log_path = str(self.layout.logs / f"job-{job.id}.log")
            db.commit()

        cancel_event = threading.Event()
        with self._lock:
            self._cancel[job_id] = cancel_event

        work_dir = self.layout.temp / job_id
        with JobReporter(job_id, self.layout) as reporter:
            try:
                self._check_hardware(spec, reporter)
                if cancel_event.is_set():
                    raise GenerationCancelled("Cancelled before generation started.")

                with session_scope() as db:
                    reporter.stage(
                        "loading_model", f"Loading {spec.display_name}", 0.02
                    )
                    engine = self.manager.load(db, spec.id, profile)
                    device = self.manager.status().get("device") or "cpu"
                    reporter.stage(
                        "processing",
                        f"Preparing request ({device.upper()})",
                        0.04,
                    )
                    engine_request = build_request(db, self.layout, payload, spec)
                    settings = {
                        "cpu_threads": int(get_setting(db, "cpu_threads", 0) or 0),
                        "precision": payload.advanced.precision or "auto",
                        "gpu_offload": payload.advanced.gpu_offload,
                        "quantize": bool(payload.advanced.quantize)
                        or profile == "low_memory",
                    }

                self.manager.bind_job(
                    engine, work_dir, cancel_event, reporter.progress, settings
                )
                reporter.stage("generating", "Generating audio", 0.05)
                logger.info(
                    "Job %s: %s via %s, %.0fs target",
                    job_id,
                    payload.mode,
                    spec.id,
                    engine_request.duration,
                )
                output = engine.generate(engine_request)
                if cancel_event.is_set():
                    raise GenerationCancelled("Cancelled during generation.")
                reporter.stage("decoding_audio", "Analysing generated audio", 0.93)
                with session_scope() as db:
                    reporter.stage("saving", "Saving to library", 0.96)
                    job_row = db.get(Job, job_id)
                    assert job_row is not None
                    tracks = persist_tracks(
                        db,
                        self.layout,
                        job=job_row,
                        spec=spec,
                        api_request=payload,
                        engine_request=engine_request,
                        output=output,
                    )
                if not tracks:
                    raise EngineError("Generation produced no audio.")
                reporter.complete(tracks[0].id)
                for track in tracks:
                    BUS.publish(
                        "track.created",
                        {"track_id": track.id, "job_id": job_id, "title": track.title},
                    )
                logger.info("Job %s completed: %s", job_id, tracks[0].id)
            except GenerationCancelled:
                logger.info("Job %s cancelled", job_id)
                reporter.fail("cancelled", "Generation cancelled.")
            except EngineError as exc:
                logger.error("Job %s failed: %s", job_id, exc)
                reporter.fail("failed", str(exc))
            except Exception as exc:  # noqa: BLE001
                logger.exception("Job %s crashed", job_id)
                reporter.fail(
                    "failed",
                    f"Unexpected error: {exc}. See the generation log for details.",
                )
            finally:
                shutil.rmtree(work_dir, ignore_errors=True)

    def _check_hardware(self, spec: ModelSpec, reporter: JobReporter) -> None:
        reporter.stage("checking_hardware", "Checking available memory", 0.01)
        memory = psutil.virtual_memory()
        free_mb = memory.available / (1024**2)
        if free_mb < CONFIG.min_free_ram_mb:
            raise EngineError(
                f"Only {free_mb:.0f} MB of RAM is free. Close other applications "
                f"(LocalSong needs at least {CONFIG.min_free_ram_mb} MB to start a model)."
            )
        if memory.total / (1024**3) < spec.min_ram_gb:
            raise EngineError(
                f"{spec.display_name} needs {spec.min_ram_gb:.0f} GB of system RAM."
            )
        reporter.progress(None, "Memory check passed")


_queue: GenerationQueue | None = None


def get_queue(layout: Layout | None = None) -> GenerationQueue:
    global _queue
    if _queue is None:
        from ..db import layout as current_layout
        from ..manager import get_manager

        resolved = layout or current_layout()
        _queue = GenerationQueue(get_manager(resolved), resolved)
    return _queue


__all__ = ["GenerationQueue", "get_queue", "job_log_tail", "ACTIVE_STATUSES", "TERMINAL_STATUSES"]
