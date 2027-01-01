from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.logging import log_event

logger = logging.getLogger("goan.push")


class PushNotReady(Exception):
    pass


async def _post(
    client: httpx.AsyncClient, url: str, *, first: bool, json: Any, headers: dict[str, str]
) -> httpx.Response:
    try:
        return await client.post(url, json=json, headers=headers)
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        if first:
            raise PushNotReady("Chưa nối được dịch vụ gửi thông báo") from exc
        raise


@dataclass
class PushResult:
    delivered: int
    invalid_tokens: list[str] = field(default_factory=list)
    unsure: bool = False


@dataclass(frozen=True)
class PushStyle:
    tag: str | None = None
    silent: bool = False
    card: bool = False
    collapse: bool = False
    ttl: int | None = None


PLAIN = PushStyle()


def _quiet(data: dict[str, str] | None) -> bool:
    return (data or {}).get("quiet") == "1"


def _channel(data: dict[str, str] | None, style: PushStyle = PLAIN) -> str:
    if style.silent:
        return "trip-live"
    if _quiet(data):
        return "quiet"
    return "offers" if (data or {}).get("type") == "offer" else "trip"


class PushProvider(ABC):
    @abstractmethod
    async def send(
        self,
        tokens: list[str],
        *,
        title: str,
        body: str,
        data: dict[str, str] | None = None,
        style: PushStyle = PLAIN,
    ) -> PushResult: ...


class MockPushProvider(PushProvider):
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(
        self,
        tokens: list[str],
        *,
        title: str,
        body: str,
        data: dict[str, str] | None = None,
        style: PushStyle = PLAIN,
    ) -> PushResult:
        hong = [t for t in tokens if t.startswith("invalid-")]
        song = [t for t in tokens if t not in hong]
        self.sent.append(
            {"tokens": song, "title": title, "body": body, "data": data or {}, "style": style}
        )
        log_event(logger, "push_sent", count=len(song), title=title)
        return PushResult(delivered=len(song), invalid_tokens=hong)


class ExpoPushProvider(PushProvider):
    URL = "https://exp.host/--/api/v2/push/send"

    async def send(
        self,
        tokens: list[str],
        *,
        title: str,
        body: str,
        data: dict[str, str] | None = None,
        style: PushStyle = PLAIN,
    ) -> PushResult:
        from app.config import settings

        valid = [
            t
            for t in tokens
            if t.startswith("ExponentPushToken[") or t.startswith("ExpoPushToken[")
        ]
        bad = [t for t in tokens if t not in valid]
        if not valid:
            return PushResult(delivered=0, invalid_tokens=bad)
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if settings.EXPO_PUSH_ACCESS_TOKEN:
            headers["Authorization"] = f"Bearer {settings.EXPO_PUSH_ACCESS_TOKEN}"
        messages = [
            {
                "to": t,
                "title": title,
                "body": body,
                "data": data or {},
                "priority": "normal" if _quiet(data) else "high",
                "channelId": _channel(data, style),
                "sound": None if style.silent or _quiet(data) else "default",
                **({"interruptionLevel": "passive"} if style.silent else {}),
                **({"tag": style.tag, "collapseId": style.tag} if style.tag else {}),
                **({"ttl": style.ttl} if style.ttl else {}),
            }
            for t in valid
        ]
        delivered = 0
        async with httpx.AsyncClient(timeout=8) as client:
            for i in range(0, len(messages), 100):
                chunk = messages[i : i + 100]
                resp = await _post(client, self.URL, first=i == 0, json=chunk, headers=headers)
                tickets = (resp.json() or {}).get("data", []) if resp.status_code == 200 else []
                for msg, ticket in zip(chunk, tickets, strict=False):
                    if ticket.get("status") == "ok":
                        delivered += 1
                    elif (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
                        bad.append(str(msg["to"]))
        log_event(logger, "push_sent", count=delivered, title=title, provider="expo")
        return PushResult(delivered=delivered, invalid_tokens=bad)


class FcmPushProvider(PushProvider):
    HOST = "https://fcm.googleapis.com"
    SCOPE = "https://www.googleapis.com/auth/firebase.messaging"

    def __init__(self, service_account: dict) -> None:
        self.sa = service_account
        self.project = service_account["project_id"]
        self._token: str | None = None
        self._token_exp = 0.0
        self._expo = ExpoPushProvider()

    @staticmethod
    def _message(
        title: str, body: str, data: dict[str, str] | None, style: PushStyle
    ) -> dict[str, Any]:
        extra = {k: str(v) for k, v in (data or {}).items()}
        android: dict[str, Any] = {"priority": "normal" if _quiet(data) else "high"}
        if style.ttl:
            android["ttl"] = f"{style.ttl}s"
        if style.card:
            if style.collapse:
                android["collapse_key"] = "trip_live"
            return {"data": extra, "android": android}
        shown: dict[str, Any] = {"channel_id": _channel(data, style)}
        if not style.silent and not _quiet(data):
            shown["sound"] = "default"
        if style.tag:
            shown["tag"] = extra["tag"] = style.tag
        return {
            "notification": {"title": title, "body": body},
            "data": extra,
            "android": {**android, "notification": shown},
        }

    async def _access_token(self, client) -> str:
        import time

        from jose import jwt

        if self._token and time.time() < self._token_exp - 60:
            return self._token
        now = int(time.time())
        assertion = jwt.encode(
            {
                "iss": self.sa["client_email"],
                "scope": self.SCOPE,
                "aud": self.sa["token_uri"],
                "iat": now,
                "exp": now + 3600,
            },
            self.sa["private_key"],
            algorithm="RS256",
        )
        resp = await client.post(
            self.sa["token_uri"],
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
        )
        resp.raise_for_status()
        body = resp.json()
        self._token = body["access_token"]
        self._token_exp = time.time() + int(body.get("expires_in", 3600))
        return self._token

    async def send(
        self,
        tokens: list[str],
        *,
        title: str,
        body: str,
        data: dict[str, str] | None = None,
        style: PushStyle = PLAIN,
    ) -> PushResult:
        expo_tokens = [t for t in tokens if t.startswith(("ExponentPushToken[", "ExpoPushToken["))]
        fcm_tokens = [t for t in tokens if t not in expo_tokens]
        delivered, bad, unsure = 0, [], False
        if expo_tokens:
            r = await self._expo.send(expo_tokens, title=title, body=body, data=data, style=style)
            delivered += r.delivered
            bad += r.invalid_tokens
        if fcm_tokens:
            url = f"{self.HOST}/v1/projects/{self.project}/messages:send"
            async with httpx.AsyncClient(timeout=8) as client:
                try:
                    access = await self._access_token(client)
                except Exception as exc:
                    if expo_tokens:
                        raise
                    raise PushNotReady("Chưa lấy được khoá gửi thông báo") from exc
                for i, t in enumerate(fcm_tokens):
                    msg = {"message": {"token": t, **self._message(title, body, data, style)}}
                    resp = await _post(
                        client,
                        url,
                        first=i == 0 and not expo_tokens,
                        json=msg,
                        headers={"Authorization": f"Bearer {access}"},
                    )
                    if resp.status_code == 200:
                        delivered += 1
                    elif resp.status_code in (400, 404) and (
                        "UNREGISTERED" in resp.text or "INVALID_ARGUMENT" in resp.text
                    ):
                        bad.append(t)
                    else:
                        unsure = unsure or resp.status_code in (500, 502, 504)
                        logger.warning(
                            "fcm_failed status=%s body=%s", resp.status_code, resp.text[:200]
                        )
        log_event(logger, "push_sent", count=delivered, title=title, provider="fcm")
        return PushResult(delivered=delivered, invalid_tokens=bad, unsure=unsure)


def _default_provider() -> PushProvider:
    import base64
    import json

    from app.config import settings

    if settings.FCM_SERVICE_ACCOUNT_B64:
        try:
            sa = json.loads(base64.b64decode(settings.FCM_SERVICE_ACCOUNT_B64))
            return FcmPushProvider(sa)
        except Exception:
            logger.exception("FCM_SERVICE_ACCOUNT_B64 không đọc được")
    return ExpoPushProvider() if settings.PUSH_PROVIDER == "expo" else MockPushProvider()


_provider: PushProvider = _default_provider()


def get_push() -> PushProvider:
    return _provider
