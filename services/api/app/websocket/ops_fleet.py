from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from typing import Any

from fastapi import WebSocket

from app.config import settings
from app.core.logging import log_event
from app.database import SessionFactory
from app.domains.ops import fleet
from app.redis_client import FLEET_CHANNEL, get_redis
from app.websocket.events import ServerEvent

logger = logging.getLogger("goan.ws.ops")

QUEUE_SIZE = 500
SEND_TIMEOUT_SECONDS = 10
SUBSCRIBE_WAIT_SECONDS = 2


async def _snapshot_message() -> dict[str, Any]:
    async with SessionFactory() as db:
        data = await fleet.snapshot(db, get_redis())
    return {"type": ServerEvent.OPS_FLEET_UPDATE.value, "data": data.model_dump(mode="json")}


def _offer(queue: asyncio.Queue, message: dict[str, Any]) -> None:
    if queue.full():
        queue.get_nowait()
    queue.put_nowait(message)


class OpsFleetBroadcaster:
    def __init__(self) -> None:
        self._viewers: dict[WebSocket, tuple[asyncio.Queue, asyncio.Task]] = {}
        self._feeds: list[asyncio.Task] = []
        self._ready = asyncio.Event()
        self._lock = asyncio.Lock()

    async def subscribe(self, websocket: WebSocket, staff_id: uuid.UUID | str) -> None:
        queue: asyncio.Queue = asyncio.Queue(QUEUE_SIZE)
        async with self._lock:
            self._viewers[websocket] = (queue, asyncio.create_task(self._write(websocket, queue)))
            if not self._feeds:
                self._ready = asyncio.Event()
                self._feeds = [
                    asyncio.create_task(self._listen()),
                    asyncio.create_task(self._beat()),
                ]
        log_event(
            logger, "ops_fleet_subscribed", staff_id=str(staff_id), viewers=len(self._viewers)
        )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._ready.wait(), SUBSCRIBE_WAIT_SECONDS)
        try:
            _offer(queue, await _snapshot_message())
        except Exception:
            logger.warning("Lỗi khi đẩy trạng thái đội xe", exc_info=True)

    async def unsubscribe(self, websocket: WebSocket) -> None:
        done: list[asyncio.Task] = []
        async with self._lock:
            if viewer := self._viewers.pop(websocket, None):
                done.append(viewer[1])
            if not self._viewers:
                done += self._feeds
                self._feeds = []
            for task in done:
                task.cancel()
        await asyncio.gather(*done, return_exceptions=True)

    async def shutdown(self) -> None:
        for websocket in list(self._viewers):
            await self.unsubscribe(websocket)

    def _fan(self, message: dict[str, Any]) -> None:
        for queue, _ in self._viewers.values():
            _offer(queue, message)

    async def _write(self, websocket: WebSocket, queue: asyncio.Queue) -> None:
        try:
            while True:
                message = await queue.get()
                await asyncio.wait_for(websocket.send_json(message), SEND_TIMEOUT_SECONDS)
        except Exception:
            self._viewers.pop(websocket, None)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(websocket.close(code=1011), SEND_TIMEOUT_SECONDS)

    async def _listen(self) -> None:
        while True:
            try:
                async with get_redis().pubsub() as pubsub:
                    await pubsub.subscribe(FLEET_CHANNEL)
                    async for message in pubsub.listen():
                        if message["type"] == "subscribe":
                            self._ready.set()
                        elif message["type"] == "message":
                            self._fan(
                                {
                                    "type": ServerEvent.OPS_DRIVER_MOVED.value,
                                    "data": json.loads(message["data"]),
                                }
                            )
            except Exception:
                logger.warning("ops_fleet_listener_down", exc_info=True)
            await asyncio.sleep(1)

    async def _beat(self) -> None:
        while True:
            await asyncio.sleep(settings.OPS_FLEET_PUSH_SECONDS)
            try:
                self._fan(await _snapshot_message())
            except Exception:
                logger.warning("Lỗi khi đẩy trạng thái đội xe", exc_info=True)


broadcaster = OpsFleetBroadcaster()
