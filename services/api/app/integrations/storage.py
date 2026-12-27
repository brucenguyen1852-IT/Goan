from __future__ import annotations

import hashlib
import hmac
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.images import require_image


@dataclass
class PresignedUpload:
    storage_key: str
    upload_url: str
    expires_at: datetime
    max_bytes: int


class StorageProvider(ABC):
    @abstractmethod
    def build_key(self, *, conversation_id: uuid.UUID, content_type: str) -> str: ...

    @abstractmethod
    def presigned_put(self, key: str, *, content_type: str, max_bytes: int) -> PresignedUpload: ...

    @abstractmethod
    def presigned_get(self, key: str) -> str: ...

    def exists(self, key: str) -> bool:
        return True

    def delete(self, key: str) -> None:
        return None


def _sign(payload: str) -> str:
    return hmac.new(
        get_settings().JWT_SECRET.encode(), payload.encode(), hashlib.sha256
    ).hexdigest()[:32]


class MockStorageProvider(StorageProvider):
    def __init__(self, base_url: str = "https://storage.local/goan") -> None:
        self.base_url = base_url.rstrip("/")

    def build_key(self, *, conversation_id: uuid.UUID, content_type: str) -> str:
        ngay = datetime.now(timezone.utc).strftime("%Y/%m/%d")
        duoi = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(
            content_type, "bin"
        )
        return f"chat/{ngay}/{conversation_id}/{uuid.uuid4().hex}.{duoi}"

    def presigned_put(self, key: str, *, content_type: str, max_bytes: int) -> PresignedUpload:
        settings = get_settings()
        het_han = datetime.now(timezone.utc) + timedelta(
            seconds=settings.ATTACHMENT_URL_TTL_SECONDS
        )
        moc = int(het_han.timestamp())
        chu_ky = _sign(f"PUT:{key}:{moc}:{content_type}:{max_bytes}")
        return PresignedUpload(
            storage_key=key,
            upload_url=f"{self.base_url}/{key}?X-Expires={moc}&X-Signature={chu_ky}",
            expires_at=het_han,
            max_bytes=max_bytes,
        )

    def presigned_get(self, key: str) -> str:
        settings = get_settings()
        moc = int(
            (
                datetime.now(timezone.utc) + timedelta(seconds=settings.ATTACHMENT_URL_TTL_SECONDS)
            ).timestamp()
        )
        return f"{self.base_url}/{key}?X-Expires={moc}&X-Signature={_sign(f'GET:{key}:{moc}')}"


class LocalStorageProvider(MockStorageProvider):
    ROOT = Path("var/private")

    def __init__(self) -> None:
        settings = get_settings()
        base = settings.PUBLIC_BASE_URL.rstrip("/")
        super().__init__(f"{base}{settings.API_V1_PREFIX}/public/chat-file")

    def presigned_put(self, key: str, *, content_type: str, max_bytes: int) -> PresignedUpload:
        out = super().presigned_put(key, content_type=content_type, max_bytes=max_bytes)
        moc = int(out.expires_at.timestamp())
        out.upload_url = (
            f"{self.base_url}/{key}?X-Expires={moc}&X-Signature={_sign(f'PUT:{key}:{moc}')}"
        )
        return out

    def _path(self, key: str) -> Path:
        path = (self.ROOT / key).resolve()
        if not path.is_relative_to((self.ROOT / "chat").resolve()):
            raise NotFoundError("Không tìm thấy ảnh")
        return path

    @staticmethod
    def _check(verb: str, key: str, expires: int, signature: str) -> None:
        good = hmac.compare_digest(signature.encode(), _sign(f"{verb}:{key}:{expires}").encode())
        if not good or expires < datetime.now(timezone.utc).timestamp():
            raise PermissionDeniedError("Đường dẫn ảnh đã hết hạn")

    def check_put(self, key: str, expires: int, signature: str) -> int:
        self._check("PUT", key, expires, signature)
        return get_settings().ATTACHMENT_MAX_BYTES

    def write(self, key: str, data: bytes) -> None:
        require_image(data)
        path = self._path(key)
        if path.exists():
            if path.read_bytes() == data:
                return
            raise ConflictError("Ảnh này đã tải lên rồi")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def resolve(self, key: str, expires: int, signature: str) -> Path:
        self._check("GET", key, expires, signature)
        path = self._path(key)
        if not path.is_file():
            raise NotFoundError("Không tìm thấy ảnh")
        return path

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


_provider: StorageProvider | None = None


def local_storage() -> LocalStorageProvider:
    return LocalStorageProvider()


def get_storage() -> StorageProvider:
    if _provider is not None:
        return _provider
    return (
        LocalStorageProvider()
        if get_settings().STORAGE_PROVIDER == "local"
        else MockStorageProvider()
    )
