"""Push notification (FCM / APNs) — interface chuẩn + bản mock cho MVP (P2-13).

Push là kênh DUY NHẤT tới được người dùng khi app đã đóng, nên nó quyết định "tin nhắn tới
máy trong 5 giây" có thật hay không. Ba ràng buộc:

1. **Lỗi push không được làm hỏng việc đã xong.** Tin nhắn đã ghi vào DB rồi; FCM chết thì
   người dùng nhận muộn, chứ không được mất tin.
2. **Token chết phải bị gỡ.** Cài lại app là token cũ vô hiệu vĩnh viễn; giữ lại thì mỗi tin
   nhắn tốn thêm một lời gọi mạng chắc chắn thất bại, nhân với số người dùng cũ.
3. **Không nhét nội dung nhạy cảm vào payload.** Thông báo hiện trên màn hình khoá, người
   ngồi cạnh cũng đọc được.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.core.logging import log_event

logger = logging.getLogger("goan.push")


@dataclass
class PushResult:
    delivered: int
    invalid_tokens: list[str] = field(default_factory=list)


class PushProvider(ABC):
    @abstractmethod
    async def send(
        self, tokens: list[str], *, title: str, body: str, data: dict[str, str] | None = None
    ) -> PushResult: ...


class MockPushProvider(PushProvider):
    """Bản dev/test: ghi log và nhớ lại những gì đã gửi.

    Quy ước test: token bắt đầu bằng `invalid-` được coi là token chết, để luồng gỡ token
    hỏng có đường chạy thật chứ không chỉ là mã chưa bao giờ được thực thi.
    """

    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(
        self, tokens: list[str], *, title: str, body: str, data: dict[str, str] | None = None
    ) -> PushResult:
        hong = [t for t in tokens if t.startswith("invalid-")]
        song = [t for t in tokens if t not in hong]
        self.sent.append({"tokens": song, "title": title, "body": body, "data": data or {}})
        log_event(logger, "push_sent", count=len(song), title=title)
        return PushResult(delivered=len(song), invalid_tokens=hong)


class ExpoPushProvider(PushProvider):
    """Expo Push Service: một API cho cả Android (qua FCM) và iOS (qua APNs).

    App gửi lên token dạng `ExponentPushToken[...]`. Expo chuyển tiếp sang FCM/APNs bằng khoá
    đã tải lên expo.dev (Android: khoá tài khoản dịch vụ FCM V1 của dự án Firebase).
    Token báo `DeviceNotRegistered` là app đã gỡ — trả về để gỡ khỏi DB.
    """

    URL = "https://exp.host/--/api/v2/push/send"

    async def send(
        self, tokens: list[str], *, title: str, body: str, data: dict[str, str] | None = None
    ) -> PushResult:
        import httpx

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
                "sound": "default",
                "priority": "high",
                "channelId": "trip",
            }
            for t in valid
        ]
        delivered = 0
        async with httpx.AsyncClient(timeout=8) as client:
            for i in range(0, len(messages), 100):
                chunk = messages[i : i + 100]
                resp = await client.post(self.URL, json=chunk, headers=headers)
                tickets = (resp.json() or {}).get("data", []) if resp.status_code == 200 else []
                for msg, ticket in zip(chunk, tickets, strict=False):
                    if ticket.get("status") == "ok":
                        delivered += 1
                    elif (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
                        bad.append(str(msg["to"]))
        log_event(logger, "push_sent", count=delivered, title=title, provider="expo")
        return PushResult(delivered=delivered, invalid_tokens=bad)


class FcmPushProvider(PushProvider):
    """Gửi thẳng qua Firebase Cloud Messaging HTTP v1 bằng tài khoản dịch vụ của dự án Firebase.

    App Android đăng ký token FCM gốc (không qua Expo), nên khoá bí mật chỉ nằm trên máy chủ
    GoAn — không phải tải lên bên thứ ba nào. Token dạng ExponentPushToken (iPhone/Expo Go)
    vẫn được chuyển cho ExpoPushProvider.
    """

    SCOPE = "https://www.googleapis.com/auth/firebase.messaging"

    def __init__(self, service_account: dict) -> None:
        self.sa = service_account
        self.project = service_account["project_id"]
        self._token: str | None = None
        self._token_exp = 0.0
        self._expo = ExpoPushProvider()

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
        self, tokens: list[str], *, title: str, body: str, data: dict[str, str] | None = None
    ) -> PushResult:
        import httpx

        expo_tokens = [t for t in tokens if t.startswith(("ExponentPushToken[", "ExpoPushToken["))]
        fcm_tokens = [t for t in tokens if t not in expo_tokens]
        delivered, bad = 0, []
        if expo_tokens:
            r = await self._expo.send(expo_tokens, title=title, body=body, data=data)
            delivered += r.delivered
            bad += r.invalid_tokens
        if fcm_tokens:
            url = f"https://fcm.googleapis.com/v1/projects/{self.project}/messages:send"
            async with httpx.AsyncClient(timeout=8) as client:
                access = await self._access_token(client)
                for t in fcm_tokens:
                    msg = {
                        "message": {
                            "token": t,
                            "notification": {"title": title, "body": body},
                            "data": {k: str(v) for k, v in (data or {}).items()},
                            "android": {
                                "priority": "high",
                                "notification": {"channel_id": "trip", "sound": "default"},
                            },
                        }
                    }
                    resp = await client.post(
                        url, json=msg, headers={"Authorization": f"Bearer {access}"}
                    )
                    if resp.status_code == 200:
                        delivered += 1
                    elif resp.status_code in (400, 404) and (
                        "UNREGISTERED" in resp.text or "INVALID_ARGUMENT" in resp.text
                    ):
                        bad.append(t)
                    else:
                        logger.warning(
                            "fcm_failed status=%s body=%s", resp.status_code, resp.text[:200]
                        )
        log_event(logger, "push_sent", count=delivered, title=title, provider="fcm")
        return PushResult(delivered=delivered, invalid_tokens=bad)


def _default_provider() -> PushProvider:
    import base64
    import json

    from app.config import settings

    if settings.FCM_SERVICE_ACCOUNT_B64:
        try:
            sa = json.loads(base64.b64decode(settings.FCM_SERVICE_ACCOUNT_B64))
            return FcmPushProvider(sa)
        except Exception:  # pragma: no cover - cấu hình hỏng thì rơi về Expo/mock
            logger.exception("FCM_SERVICE_ACCOUNT_B64 không đọc được")
    return ExpoPushProvider() if settings.PUSH_PROVIDER == "expo" else MockPushProvider()


_provider: PushProvider = _default_provider()


def get_push() -> PushProvider:
    return _provider


def set_push(provider: PushProvider) -> None:
    """Điểm thay thế khi lắp FCM thật, và là chỗ test cắm bản giả vào."""
    global _provider
    _provider = provider
