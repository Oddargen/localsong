"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, db, hardware
from .audio import AudioError
from .config import CONFIG
from .cleanup import sweep
from .downloader import DownloadManager
from .engines.base import EngineError
from .installer import InstallManager
from .events import BUS
from .generation.queue import GenerationQueue
from .manager import ModelManager
from .paths import PROJECT_ROOT, build_layout
from .routers import (
    edits,
    events,
    generate,
    lyrics,
    models,
    playlists,
    settings,
    system,
    tracks,
)
from .security import LOCAL_HOSTS
from .settings_store import get_setting

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("localsong")

LOOPBACK_HOSTS = LOCAL_HOSTS


def _settle_interrupted_downloads(layout) -> None:
    """A download thread cannot survive a restart, so settle leftover rows.

    Without this the Models page keeps showing a download as running forever.
    """
    from .downloader import model_installed
    from .models import DownloadTask
    from .registry import get_spec

    settled = 0
    with db.session_scope() as session:
        stuck = (
            session.query(DownloadTask)
            .filter(DownloadTask.status.in_(("queued", "running", "verifying")))
            .all()
        )
        for task in stuck:
            spec = get_spec(task.model_id)
            if spec is not None and model_installed(layout, spec):
                task.status = "completed"
                task.bytes_done = task.bytes_total
                task.error = ""
            else:
                task.status = "paused"
                task.error = "Interrupted when LocalSong stopped. Resume to continue."
            settled += 1
    if settled:
        logger.info("Settled %d interrupted download(s)", settled)


def create_app(
    data_dir: Path | None = None,
    models_dir: Path | None = None,
    start_workers: bool = True,
) -> FastAPI:
    """Build the app. Tests pass their own folders and `start_workers=False`."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        layout = build_layout(data_dir or CONFIG.data_dir, models_dir or CONFIG.models_dir).ensure()
        db.configure(layout)
        db.init_db()

        # A model folder chosen in Settings takes priority over .env, unless the
        # caller passed an explicit folder (tests and portable launches).
        if models_dir is None:
            with db.session_scope() as session:
                stored = str(get_setting(session, "models_dir", str(layout.models)))
            stored_path = Path(stored).expanduser()
            if stored_path.resolve() != layout.models.resolve():
                layout = build_layout(layout.data, stored_path).ensure()
                db.configure(layout)
                db.init_db()

        app.state.layout = layout
        app.state.manager = ModelManager(layout)
        app.state.downloads = DownloadManager(layout)
        app.state.installer = InstallManager(layout)
        # Files that were open when a song was deleted are retried here.
        sweep(layout)
        _settle_interrupted_downloads(layout)
        app.state.queue = GenerationQueue(
            app.state.manager, layout, workers=CONFIG.max_concurrent_jobs
        )
        if start_workers:
            app.state.queue.start()

        BUS.bind_loop(asyncio.get_running_loop())
        detected = hardware.detect()
        logger.info(
            "LocalSong %s | %s | %d cores / %.0f GB RAM | device=%s | offline=%s",
            __version__,
            detected.cpu_name,
            detected.logical_cores,
            detected.ram_total_gb,
            hardware.resolve_device(),
            CONFIG.offline,
        )
        logger.info("Data: %s | Models: %s", layout.data, layout.models)
        app.state.iteration = 0
        try:
            yield
        finally:
            app.state.queue.shutdown()
            app.state.manager.unload()
            logger.info("LocalSong stopped")

    app = FastAPI(
        title="LocalSong",
        version=__version__,
        description="Fully offline AI music generation studio",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    @app.middleware("http")
    async def loopback_guard(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in LOOPBACK_HOSTS:
            return JSONResponse(
                {"detail": "LocalSong only accepts requests from this computer."},
                status_code=status.HTTP_403_FORBIDDEN,
            )
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if not request.url.path.startswith("/docs") and "text/html" in response.headers.get(
            "content-type", ""
        ):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*",
            )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://127.0.0.1:{CONFIG.dev_port}",
            f"http://localhost:{CONFIG.dev_port}",
            f"http://127.0.0.1:{CONFIG.port}",
            f"http://localhost:{CONFIG.port}",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    for module in (
        system,
        models,
        generate,
        tracks,
        playlists,
        lyrics,
        edits,
        settings,
        events,
    ):
        app.include_router(module.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "offline": CONFIG.offline}

    @app.exception_handler(AudioError)
    async def audio_error_handler(_request: Request, exc: AudioError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=status.HTTP_400_BAD_REQUEST)

    @app.exception_handler(EngineError)
    async def engine_error_handler(_request: Request, exc: EngineError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=status.HTTP_400_BAD_REQUEST)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        messages = []
        for error in exc.errors():
            location = ".".join(str(part) for part in error.get("loc", []) if part != "body")
            messages.append(f"{location}: {error.get('msg')}")
        return JSONResponse(
            {"detail": "; ".join(messages) or "Invalid request."},
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    dist = PROJECT_ROOT / "frontend" / "dist"
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    index_file = dist / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "ws":
            return JSONResponse({"detail": "Not found."}, status_code=status.HTTP_404_NOT_FOUND)
        if index_file.is_file():
            candidate = (dist / full_path).resolve()
            try:
                candidate.relative_to(dist.resolve())
            except ValueError:
                return JSONResponse({"detail": "Not found."}, status_code=status.HTTP_404_NOT_FOUND)
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(index_file)
        return JSONResponse(
            {
                "detail": "The interface is not built yet.",
                "hint": "Run `npm --prefix frontend run build`, or use the Vite dev server "
                "on http://127.0.0.1:5173 during development.",
                "api_docs": "/api/docs",
            },
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


app = create_app()
