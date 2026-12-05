"""LocalSong - fully offline AI music generation studio.

The package is organised as:

    config      environment + persisted user settings
    paths       filesystem layout, directory creation
    db          SQLAlchemy engine / session
    models      ORM tables
    schemas     Pydantic API contracts
    hardware    CPU / RAM / disk / GPU detection
    registry    static catalogue of supported model checkpoints
    downloader  resumable, checksummed weight downloads
    manager     install / import / load / unload / delete models
    engines     one adapter per model family (real inference)
    generation  job queue, worker, cancellation, progress
    audio       ffmpeg / soundfile / librosa utilities
    routers     REST + websocket endpoints
"""

__version__ = "1.0.0"
