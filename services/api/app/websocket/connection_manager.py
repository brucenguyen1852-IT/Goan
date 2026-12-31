import asyncio
import json
import logging
import uuid
from collections import defaultdict
from typing import Any

from fastapi import WebSocket
from redis.asyncio.client import PubSub

from app.core.logging import log_event
from app.redis_client import USER_EVENTS_CHANNEL, get_redis

logger = logging.getLogger("goan.ws")


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._listener_task: asyncio.Task | None = None
        self._closing: asyncio.Task | None = None
        self._pubsub: PubSub | None = None
        self._lock = asyncio.Lock()
        self._origin = uuid.uuid4().hex

    async def connect(self, user_id: uuid.UUID | str, websocket: WebSocket) -> None:
        key = str(user_id)
        async with self._lock:
            await self._subscribe(key)
            try:
                await websocket.accept()
            except BaseException:
                if key not in self._connections and self._pubsub is not None:
                    await self._pubsub.unsubscribe(USER_EVENTS_CHANNEL.format(user_id=key))
                raise
            self._connections[key].add(websocket)
        log_event(logger, "ws_connected", user_id=key)

    async def disconnect(self, user_id: uuid.UUID | str, websocket: WebSocket) -> None:
        key = str(user_id)
        async with self._lock:
            self._connections[key].discard(websocket)
            if not self._connections[key]:
                self._connections.pop(key, None)
                if self._pubsub is not None:
                    await self._pubsub.unsubscribe(USER_EVENTS_CHANNEL.format(user_id=key))
        log_event(logger, "ws_disconnected", user_id=key)

    async def _subscribe(self, key: str) -> None:
        if self._pubsub is None:
            self._pubsub = get_redis().pubsub()
        await self._pubsub.subscribe(USER_EVENTS_CHANNEL.format(user_id=key))
        if self._listener_task is None or self._listener_task.done():
            self._listener_task = asyncio.create_task(self._listen())

    async def _listen(self) -> None:
        assert self._pubsub is not None
        while True:
            try:
                async for message in self._pubsub.listen():
                    if message.get("type") != "message":
                        continue
                    user_id = message["channel"].split(":")[1]
                    try:
                        payload = json.loads(message["data"])
                    except (TypeError, ValueError):
                        continue
                    if payload.pop("_origin", None) == self._origin:
                        continue
                    await self._send_local(user_id, payload)
                if self._connections:
                    raise ConnectionError("pubsub closed")
                return
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("ws_listener_down", exc_info=True)
                await asyncio.sleep(2)
                await self._resubscribe()

    async def _resubscribe(self) -> None:
        async with self._lock:
            channels = [USER_EVENTS_CHANNEL.format(user_id=k) for k in self._connections]
            pubsub = get_redis().pubsub()
            try:
                if channels:
                    await pubsub.subscribe(*channels)
            except Exception as exc:
                logger.warning("ws_resubscribe_failed kind=%s", type(exc).__name__)
                return
            self._pubsub = pubsub
            sockets = [ws for group in self._connections.values() for ws in group]
        self._closing = asyncio.create_task(self._close_all(sockets))

    async def _close_all(self, sockets: list[WebSocket]) -> None:
        await asyncio.gather(*(ws.close(code=1012) for ws in sockets), return_exceptions=True)

    async def _send_local(self, user_id: str, payload: dict[str, Any]) -> int:
        sent = 0
        for ws in list(self._connections.get(user_id, ())):
            try:
                await ws.send_json(payload)
                sent += 1
            except Exception:
                self._connections.get(user_id, set()).discard(ws)
        return sent

    async def send_to_user(self, user_id: uuid.UUID | str, payload: dict[str, Any]) -> None:
        key = str(user_id)
        await self._send_local(key, payload)
        await get_redis().publish(
            USER_EVENTS_CHANNEL.format(user_id=key),
            json.dumps({**payload, "_origin": self._origin}, default=str),
        )

    async def broadcast(self, user_ids: list[uuid.UUID | str], payload: dict[str, Any]) -> None:
        await asyncio.gather(*(self.send_to_user(uid, payload) for uid in user_ids))

    async def shutdown(self) -> None:
        if self._listener_task is not None:
            self._listener_task.cancel()
        if self._pubsub is not None:
            await self._pubsub.close()


manager = ConnectionManager()
