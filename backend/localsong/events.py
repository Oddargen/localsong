"""Thread-safe event bus bridging generation workers to websocket clients.

Workers run in plain threads, FastAPI's socket handlers run on the event loop.
`publish` therefore schedules delivery onto the loop; `subscribe` returns an
asyncio.Queue the websocket router can await.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import AsyncIterator
from typing import Any

logger = logging.getLogger(__name__)


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()
        self._history: list[dict[str, Any]] = []

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=512)
        with self._lock:
            self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers.discard(queue)

    def publish(self, event: str, payload: dict[str, Any] | None = None) -> None:
        message = {"event": event, "payload": payload or {}}
        with self._lock:
            self._history.append(message)
            self._history = self._history[-50:]
            queues = list(self._subscribers)
        if not queues:
            return
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._deliver, queues, message)
        except RuntimeError:  # loop shut down between checks
            logger.debug("Dropping event %s: event loop closed", event)

    @staticmethod
    def _deliver(queues: list[asyncio.Queue[dict[str, Any]]], message: dict[str, Any]) -> None:
        for queue in queues:
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                pass

    async def stream(self) -> AsyncIterator[str]:
        queue = self.subscribe()
        try:
            while True:
                message = await queue.get()
                yield json.dumps(message, default=str)
        finally:
            self.unsubscribe(queue)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)


BUS = EventBus()
