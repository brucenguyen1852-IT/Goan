"""So khuôn mặt selfie với ảnh gốc, chạy ngay trên máy chủ (YuNet + SFace của OpenCV).

Mỗi lần chấm là một tiến trình con rồi tắt: mô hình chiếm khoảng 90 MB, máy chủ chỉ có 2 GB mà vài
chục phút mới chấm một lần. Ảnh do người dùng gửi có làm sập bộ giải mã thì API cũng không sập theo.
"""

import asyncio
import json
import logging
import os
import shutil
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.config import settings
from app.core import alerts

logger = logging.getLogger("goan.face")

WORKER = Path(__file__).with_name("face_worker.py")
TIMEOUT_SECONDS = 25
UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class FaceResult:
    """Có `score` thì so được. Không có thì `problem` nói vì sao, `on` nói ảnh nào hỏng."""

    score: float | None = None
    problem: str | None = None
    on: str | None = None


class FaceMatcher(Protocol):
    async def compare(self, reference: Path, selfie: Path) -> FaceResult: ...

    async def check(self, photo: Path) -> str | None:
        """Lý do ảnh không dùng làm ảnh gốc được, hoặc None nếu dùng được."""
        ...

    async def thumbnail(self, photo: Path, target: Path) -> bool:
        """Cắt ảnh vuông nhỏ quanh khuôn mặt vào `target`. False nếu không cắt được."""
        ...


class LocalFaceMatcher:
    def __init__(self) -> None:
        self._one_at_a_time = asyncio.Semaphore(1)

    async def _run(self, *photos: Path, mode: tuple[str, ...] = ()) -> dict:
        async with self._one_at_a_time:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-I",
                str(WORKER),
                *mode,
                *(str(p.resolve()) for p in photos),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                # Ảnh nén nhỏ mà bung ra hàng tỉ điểm ảnh sẽ ăn hết RAM máy chủ.
                env={**os.environ, "OPENCV_IO_MAX_IMAGE_PIXELS": "60000000"},
            )
            try:
                out, _ = await asyncio.wait_for(process.communicate(), TIMEOUT_SECONDS)
            except BaseException:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                raise
        if process.returncode != 0:
            raise RuntimeError(f"face worker exit {process.returncode}")
        return json.loads(out)

    async def compare(self, reference: Path, selfie: Path) -> FaceResult:
        try:
            r = await self._run(reference, selfie)
        except Exception as exc:
            logger.error("face_compare_failed: %s", type(exc).__name__)
            alerts.report(exc, "so khuôn mặt selfie")
            return FaceResult(problem=UNAVAILABLE)
        return FaceResult(score=r.get("score"), problem=r.get("problem"), on=r.get("on"))

    async def check(self, photo: Path) -> str | None:
        try:
            return (await self._run(photo)).get("problem")
        except Exception as exc:
            logger.error("face_check_failed: %s", type(exc).__name__)
            alerts.report(exc, "kiểm tra ảnh chân dung")
            return UNAVAILABLE

    async def thumbnail(self, photo: Path, target: Path) -> bool:
        # Ghi ra tên tạm rồi đổi tên: đang ghi dở mà có người mở thì họ thấy ảnh hỏng.
        part = target.with_name(f"{uuid.uuid4().hex}.jpg")
        try:
            if not (await self._run(photo, part, mode=("--thumb",))).get("ok"):
                return False
            part.replace(target)
            return True
        except Exception as exc:
            logger.error("face_thumbnail_failed: %s", type(exc).__name__)
            alerts.report(exc, "cắt ảnh tài xế cho khách xem")
            return False
        finally:
            part.unlink(missing_ok=True)


class MockFaceMatcher:
    """Cho test và dev không cài OpenCV. Luôn khớp, trừ khi test đặt `result`."""

    def __init__(self, result: FaceResult | None = None, problem: str | None = None) -> None:
        self.result = result or FaceResult(score=0.9)
        self.problem = problem

    async def compare(self, reference: Path, selfie: Path) -> FaceResult:
        return self.result

    async def check(self, photo: Path) -> str | None:
        return self.problem

    async def thumbnail(self, photo: Path, target: Path) -> bool:
        await asyncio.to_thread(shutil.copyfile, photo, target)
        return True


_local = LocalFaceMatcher()
_override: FaceMatcher | None = None


def get_face_matcher() -> FaceMatcher:
    if _override is not None:
        return _override
    return MockFaceMatcher() if settings.FACE_PROVIDER == "mock" else _local


def set_face_matcher(matcher: FaceMatcher | None) -> None:
    global _override
    _override = matcher
