"""SQLite engine and session management."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import CONFIG
from .paths import Layout


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal: sessionmaker[Session] | None = None
_layout: Layout | None = None


def configure(layout: Layout) -> None:
    """(Re)bind the engine to a layout. Called once by the app factory."""
    global _engine, _SessionLocal, _layout
    _layout = layout.ensure()
    _engine = create_engine(
        f"sqlite:///{_layout.database.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(_engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - driver hook
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)


def layout() -> Layout:
    if _layout is None:
        configure(CONFIG.layout())
    assert _layout is not None
    return _layout


def engine():
    if _engine is None:
        configure(CONFIG.layout())
    return _engine


def session_factory() -> sessionmaker[Session]:
    if _SessionLocal is None:
        configure(CONFIG.layout())
    assert _SessionLocal is not None
    return _SessionLocal


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional session for background workers and services."""
    db = session_factory()()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db() -> Iterator[Session]:
    """FastAPI dependency."""
    db = session_factory()()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables and seed defaults. Safe to call repeatedly."""
    from . import models  # noqa: F401  (register mappers)
    from .settings_store import seed_defaults

    Base.metadata.create_all(bind=engine())
    with session_scope() as db:
        seed_defaults(db)
