"""Tệp ảnh chat trên đĩa máy chủ: tải lên và xem bằng URL ký hạn, không cần đăng nhập."""

import asyncio

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import FileResponse

from app.core.exceptions import ConflictError
from app.integrations.storage import local_storage

router = APIRouter(prefix="/public", tags=["public"])


@router.put(
    "/chat-file/{key:path}", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False
)
async def put_chat_file(
    key: str,
    request: Request,
    expires: int = Query(alias="X-Expires"),
    signature: str = Query(alias="X-Signature", max_length=64),
) -> None:
    storage = local_storage()
    limit = storage.check_put(key, expires, signature)
    data = bytearray()
    # Đọc từng khúc và dừng ngay khi quá cỡ: Content-Length là do client tự khai.
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise ConflictError(f"Ảnh vượt quá {limit // (1024 * 1024)}MB")
    await asyncio.to_thread(storage.write, key, bytes(data))


@router.get("/chat-file/{key:path}", include_in_schema=False)
async def get_chat_file(
    key: str,
    expires: int = Query(alias="X-Expires"),
    signature: str = Query(alias="X-Signature", max_length=64),
) -> FileResponse:
    path = local_storage().resolve(key, expires, signature)
    return FileResponse(
        path,
        headers={"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"},
    )
