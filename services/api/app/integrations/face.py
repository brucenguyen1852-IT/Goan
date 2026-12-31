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
    score: float | None = None
    same: float | None = None
    live: float | None = None
    right_way: bool = True
    problem: str | None = None
    on: str | None = None


class FaceMatcher(Protocol):
    async def compare(self, reference: Path, selfie: Path, side: Path, turn: str) -> FaceResult: ...

    async def check(self, photo: Path) -> str | None: ...

    async def thumbnail(self, photo: Path, target: Path) -> bool: ...


class LocalFaceMatcher:
    def __init__(self) -> None:
        self._one_at_a_time = asyncio.Semaphore(1)

    async def _run(self, *args: Path | str) -> dict:
        async with self._one_at_a_time:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-I",
                str(WORKER),
                *(str(a.resolve()) if isinstance(a, Path) else a for a in args),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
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

    async def compare(self, reference: Path, selfie: Path, side: Path, turn: str) -> FaceResult:
        try:
            return FaceResult(**await self._run(reference, selfie, side, turn))
        except Exception as exc:
            logger.error("face_compare_failed: %s", type(exc).__name__)
            alerts.report(exc, "so khuôn mặt selfie")
            return FaceResult(problem=UNAVAILABLE)

    async def check(self, photo: Path) -> str | None:
        try:
            return (await self._run("--portrait", photo)).get("problem")
        except Exception as exc:
            logger.error("face_check_failed: %s", type(exc).__name__)
            alerts.report(exc, "kiểm tra ảnh chân dung")
            return UNAVAILABLE

    async def thumbnail(self, photo: Path, target: Path) -> bool:
        part = target.with_name(f"{uuid.uuid4().hex}.jpg")
        try:
            if not (await self._run("--thumb", photo, part)).get("ok"):
                return False
            part.replace(target)
            return True
        except Exception as exc:
            logger.error("face_thumbnail_failed: %s", type(exc).__name__)
            alerts.report(exc, "cắt ảnh tài xế cho khách xem")
            return False
        finally:
            part.unlink(missing_ok=True)


async def shrink_photo(photo: Path, longest: int) -> bool:
    part = photo.with_name(f"{uuid.uuid4().hex}{photo.suffix}")
    try:
        if not (await _local._run("--shrink", photo, part, str(longest))).get("ok"):
            return False
        part.replace(photo)
        return True
    except Exception as exc:
        logger.error("photo_shrink_failed: %s", type(exc).__name__)
        return False
    finally:
        part.unlink(missing_ok=True)


class MockFaceMatcher:
    def __init__(self, result: FaceResult | None = None, problem: str | None = None) -> None:
        self.result = result or FaceResult(score=0.9, same=0.9, live=0.99)
        self.problem = problem

    async def compare(self, reference: Path, selfie: Path, side: Path, turn: str) -> FaceResult:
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
