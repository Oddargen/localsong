"""WebSocket feed for job progress and library events."""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..events import BUS

logger = logging.getLogger(__name__)
router = APIRouter(tags=["events"])

HEARTBEAT_SECONDS = 20


def _origin_allowed(origin: str | None) -> bool:
    if not origin:
        return True
    return origin.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]"))


@router.websocket("/ws")
async def events_socket(websocket: WebSocket) -> None:
    if not _origin_allowed(websocket.headers.get("origin")):
        await websocket.close(code=1008)
        return

    await websocket.accept()
    queue = BUS.subscribe()
    logger.debug("WebSocket client connected (%d total)", BUS.subscriber_count)
    try:
        await websocket.send_text(
            json.dumps({"event": "connected", "payload": {"subscribers": BUS.subscriber_count}})
        )
        while True:
            try:
                message = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
                await websocket.send_text(message)
            except asyncio.TimeoutError:
                await websocket.send_text(json.dumps({"event": "heartbeat", "payload": {}}))
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - a dropped socket is not an error
        logger.debug("WebSocket closed", exc_info=True)
    finally:
        BUS.unsubscribe(queue)
