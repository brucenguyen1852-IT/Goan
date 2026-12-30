import hashlib
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Protocol, TypeVar

from fastapi import APIRouter, Depends, Form, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import ColumnElement, func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.images import sniff
from app.database import get_db
from app.deps import get_current_staff
from app.domains.approvals.constants import COMPANY_KINDS, ApprovalKind, ApprovalStatus
from app.domains.approvals.models import ApprovalRequest
from app.domains.company.ledger import assert_open
from app.domains.company.models import (
    CompanyDocument,
    CompanyEntry,
    CompanyFile,
    CompanyLead,
    Employee,
)
from app.domains.company.schemas import NO_NUL
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.users.erasure import ERASED_PHONE
from app.domains.users.models import DriverProfile, User

router = APIRouter(prefix="/ops/company/files", tags=["ops-company"])

ROOT = Path("var/private/company")
OwnerKind = Literal["document", "entry", "employee", "driver", "lead", "request"]
ACCESS: dict[str, tuple[str, str]] = {
    "document": ("company:document:read", "company:document:write"),
    "entry": ("company:ledger:read", "company:ledger:write"),
    "employee": ("company:payroll:read", "company:payroll:write"),
    "driver": ("driver:profile:approve", "driver:profile:approve"),
    "lead": ("company:lead:write", "company:lead:write"),
}
MEDIA = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_kind: str
    owner_id: uuid.UUID
    owner_label: str = ""
    name: str
    ext: str
    size: int
    created_at: datetime
    created_by_name: str | None = None


class _Counted(Protocol):
    id: uuid.UUID
    files: int


T = TypeVar("T", bound=_Counted)


def request_visible(staff: StaffUser) -> ColumnElement[bool]:
    seen = ApprovalRequest.requested_by == staff.id
    if iam_service.has_permission(staff, "company:request:approve"):
        seen |= true()
    elif iam_service.has_permission(staff, "company:ledger:read"):
        seen |= (ApprovalRequest.kind != ApprovalKind.LEAVE) & (
            ApprovalRequest.status == ApprovalStatus.APPROVED
        )
    return ApprovalRequest.kind.in_(COMPANY_KINDS) & seen


async def _assert_request(
    db: AsyncSession, staff: StaffUser, request_id: uuid.UUID, write: bool
) -> None:
    where = request_visible(staff)
    if write:
        where &= (ApprovalRequest.requested_by == staff.id) & (
            ApprovalRequest.status == ApprovalStatus.PENDING
        )
    if not await db.scalar(
        select(ApprovalRequest.id).where(ApprovalRequest.id == request_id, where)
    ):
        raise NotFoundError("Không tìm thấy đề xuất, hoặc đề xuất đã được quyết định")


def may_read(staff: StaffUser, kind: str) -> bool:
    return iam_service.has_permission(staff, ACCESS[kind][0])


def _path(row: CompanyFile) -> Path:
    return ROOT / row.owner_kind / f"{row.id.hex}.{row.ext}"


async def counts(db: AsyncSession, kind: str, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    found = await db.execute(
        select(CompanyFile.owner_id, func.count())
        .where(
            CompanyFile.owner_kind == kind,
            CompanyFile.owner_id.in_(ids),
            CompanyFile.removed_at.is_(None),
        )
        .group_by(CompanyFile.owner_id)
    )
    return dict(found.tuples().all())


async def fill(db: AsyncSession, kind: str, items: list[T]) -> list[T]:
    found = await counts(db, kind, [x.id for x in items])
    for item in items:
        item.files = found.get(item.id, 0)
    return items


async def _labels(db: AsyncSession, kind: str, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if kind == "entry":
        entries = await db.execute(
            select(CompanyEntry.id, CompanyEntry.voucher_no, CompanyEntry.description).where(
                CompanyEntry.id.in_(ids)
            )
        )
        return {i: f"{no}, {text}" for i, no, text in entries.tuples()}
    key, title = {
        "document": (CompanyDocument.id, CompanyDocument.title),
        "employee": (Employee.id, Employee.full_name),
        "driver": (User.id, User.full_name),
        "lead": (CompanyLead.id, CompanyLead.name),
        "request": (ApprovalRequest.id, ApprovalRequest.reason),
    }[kind]
    rows = await db.execute(select(key, title).where(key.in_(ids)))
    return dict(rows.tuples().all())


async def _out(db: AsyncSession, rows: list[CompanyFile]) -> list[FileOut]:
    names = await iam_service.names(db, [r.created_by for r in rows])
    labels: dict[uuid.UUID, str] = {}
    for kind in {r.owner_kind for r in rows}:
        labels |= await _labels(db, kind, {r.owner_id for r in rows if r.owner_kind == kind})
    out = []
    for r in rows:
        item = FileOut.model_validate(r)
        item.owner_label = labels.get(r.owner_id, "")
        item.created_by_name = names.get(r.created_by) if r.created_by else None
        out.append(item)
    return out


async def drop_all(db: AsyncSession, kind: str, owner_id: uuid.UUID) -> list[Path]:
    rows = await db.scalars(
        select(CompanyFile).where(CompanyFile.owner_kind == kind, CompanyFile.owner_id == owner_id)
    )
    paths = []
    for row in list(rows):
        paths.append(_path(row))
        await db.delete(row)
    return paths


@router.get("", response_model=list[FileOut])
async def list_files(
    owner_kind: OwnerKind | None = None,
    owner_id: uuid.UUID | None = None,
    q: str = Query(default="", max_length=80, pattern=NO_NUL),
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> list[FileOut]:
    """Kho tệp. Chỉ trả tệp thuộc phần việc người đang xem được quyền đọc."""
    if owner_kind and owner_kind != "request":
        iam_service.assert_permission(staff, ACCESS[owner_kind][0])
    kinds = [k for k in ACCESS if may_read(staff, k)]
    mine = select(ApprovalRequest.id).where(request_visible(staff))
    stmt = select(CompanyFile).where(
        CompanyFile.removed_at.is_(None),
        CompanyFile.owner_kind.in_(kinds)
        | ((CompanyFile.owner_kind == "request") & CompanyFile.owner_id.in_(mine)),
    )
    if owner_kind:
        stmt = stmt.where(CompanyFile.owner_kind == owner_kind)
    if owner_id:
        stmt = stmt.where(CompanyFile.owner_id == owner_id)
    if q.strip():
        stmt = stmt.where(CompanyFile.name.icontains(q.strip(), autoescape=True))
    rows = await db.scalars(stmt.order_by(CompanyFile.created_at.desc()).limit(limit))
    return await _out(db, list(rows))


async def _owner_exists(db: AsyncSession, kind: str, owner_id: uuid.UUID) -> bool:
    if kind == "driver":
        return (
            await db.scalar(
                select(DriverProfile.id)
                .join(User, User.id == DriverProfile.user_id)
                .where(User.id == owner_id, User.phone.not_like(f"{ERASED_PHONE}%"))
            )
        ) is not None
    return bool(await _labels(db, kind, {owner_id}))


@router.post("", response_model=FileOut, status_code=201)
async def upload_file(
    file: UploadFile,
    owner_kind: OwnerKind = Form(),
    owner_id: uuid.UUID = Form(),
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> FileOut:
    """Đính kèm bản PDF hoặc ảnh chụp vào một khoản thu chi, giấy tờ, nhân viên, tài xế, nơi chào mời hay đề xuất."""
    if owner_kind == "request":
        await _assert_request(db, staff, owner_id, True)
    else:
        iam_service.assert_permission(staff, ACCESS[owner_kind][1])
    data = await file.read(settings.COMPANY_FILE_MAX_BYTES + 1)
    if len(data) > settings.COMPANY_FILE_MAX_BYTES:
        raise AppError(
            f"Tệp lớn hơn {settings.COMPANY_FILE_MAX_BYTES // (1024 * 1024)} MB. Nén lại rồi gửi"
        )
    ext = "pdf" if data[:5] == b"%PDF-" else sniff(data)
    if ext not in MEDIA:
        raise AppError("Chỉ nhận tệp PDF hoặc ảnh JPG, PNG, WEBP")
    if not await _owner_exists(db, owner_kind, owner_id):
        raise NotFoundError("Không tìm thấy hồ sơ để đính kèm")
    digest = hashlib.sha256(data).hexdigest()
    stem = Path((file.filename or "").replace("\\", "/")).stem
    stem = re.sub(r"[\x00-\x1f\x7f<>:\"/|?*]", "", stem).strip(" .")[:150] or "tep"
    row = CompanyFile(
        id=uuid.uuid4(),
        owner_kind=owner_kind,
        owner_id=owner_id,
        name=f"{stem}.{ext}",
        ext=ext,
        size=len(data),
        sha256=digest,
        created_by=staff.id,
    )
    path = _path(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    db.add(row)
    try:
        await db.commit()
    except IntegrityError as exc:
        path.unlink(missing_ok=True)
        raise ConflictError("Tệp này đã đính kèm rồi") from exc
    except Exception:
        path.unlink(missing_ok=True)
        raise
    await db.refresh(row)
    return (await _out(db, [row]))[0]


async def _get(db: AsyncSession, staff: StaffUser, file_id: uuid.UUID, write: bool) -> CompanyFile:
    row = await db.get(CompanyFile, file_id)
    if row is None or row.removed_at is not None:
        raise NotFoundError("Không tìm thấy tệp này")
    if row.owner_kind == "request":
        await _assert_request(db, staff, row.owner_id, write)
    else:
        iam_service.assert_permission(staff, ACCESS[row.owner_kind][write])
    return row


@router.get("/{file_id}/content", response_class=FileResponse)
async def file_content(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> FileResponse:
    row = await _get(db, staff, file_id, False)
    path = _path(row)
    if not path.is_file():
        raise NotFoundError("Tệp không còn trên máy chủ. Lấy lại từ bản sao lưu")
    return FileResponse(
        path,
        media_type=MEDIA[row.ext],
        filename=row.name,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
        },
    )


@router.delete("/{file_id}", status_code=204, response_model=None)
async def remove_file(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> None:
    """Xoá tệp gửi nhầm, trừ chứng từ của tháng đã khoá. Tên tệp, người xoá và giờ xoá vẫn được giữ lại."""
    row = await _get(db, staff, file_id, True)
    if row.owner_kind == "entry":
        await assert_open(db, (await db.get_one(CompanyEntry, row.owner_id)).occurred_on)
    row.removed_at, row.removed_by = datetime.now(timezone.utc), staff.id
    await db.commit()
    _path(row).unlink(missing_ok=True)
