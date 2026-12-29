from __future__ import annotations

import shutil
import time
from pathlib import Path

BACKUP_ROOT = Path("/backup")
DUMP_MAX_HOURS = 26
BASE_MAX_DAYS = 8
DISK_MIN_FREE = 0.12


def _age_hours(paths: list[Path]) -> float | None:
    if not paths:
        return None
    return (time.time() - max(p.stat().st_mtime for p in paths)) / 3600


def problems(root: Path = BACKUP_ROOT) -> list[str]:
    if not root.is_dir():
        return []
    found: list[str] = []
    dump = _age_hours(list(root.glob("goan-*.dump")))
    if dump is None or dump > DUMP_MAX_HOURS:
        found.append(
            "Chưa có bản sao lưu nào."
            if dump is None
            else f"Bản sao lưu mới nhất đã {dump:.0f} giờ trước, đáng lẽ mỗi ngày một bản."
        )
    base = _age_hours([p for p in root.glob("base/*Z") if p.is_dir()])
    if base is None or base > BASE_MAX_DAYS * 24:
        found.append("Bản nền hằng tuần chưa chụp được, không khôi phục về giữa ngày được.")
    disk = shutil.disk_usage(root)
    if disk.free / disk.total < DISK_MIN_FREE:
        found.append(
            f"Ổ đĩa máy chủ chỉ còn trống {disk.free / 1e9:.1f} GB "
            f"({disk.free * 100 // disk.total}%). Đầy là cả hệ thống dừng."
        )
    return found
