"""Shared FastAPI dependencies.

The layout, model manager and generation queue are created once in the app
lifespan and reached through `request.app.state`, so a test can build an app with
its own storage root without touching globals.
"""

from __future__ import annotations

from fastapi import Request

from .generation.queue import GenerationQueue
from .manager import ModelManager
from .paths import Layout


def get_layout(request: Request) -> Layout:
    return request.app.state.layout


def get_manager(request: Request) -> ModelManager:
    return request.app.state.manager


def get_jobs(request: Request) -> GenerationQueue:
    return request.app.state.queue


def get_downloads(request: Request):
    return request.app.state.downloads


def get_installer(request: Request):
    return request.app.state.installer
