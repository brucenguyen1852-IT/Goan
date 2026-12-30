import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, PermissionDeniedError
from app.database import get_db
from app.deps import get_current_staff
from app.domains.approvals import service
from app.domains.approvals.constants import (
    COMPANY_KINDS,
    PERMISSION_PAIRS,
    ApprovalKind,
    ApprovalStatus,
)
from app.domains.approvals.models import ApprovalRequest
from app.domains.approvals.schemas import (
    ApprovalCreateRequest,
    ApprovalDecisionRequest,
    ApprovalOut,
)
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser


def _visible(staff: StaffUser) -> ColumnElement[bool]:
    kinds = [
        kind
        for kind, pair in PERMISSION_PAIRS.items()
        if any(code and iam_service.has_permission(staff, code) for code in pair)
    ]
    return or_(ApprovalRequest.kind.in_(kinds), ApprovalRequest.requested_by == staff.id)


async def _get(db: AsyncSession, staff: StaffUser, approval_id: uuid.UUID) -> ApprovalRequest:
    request = await service.get(db, approval_id)
    if not await db.scalar(
        select(ApprovalRequest.id).where(ApprovalRequest.id == approval_id, _visible(staff))
    ):
        raise PermissionDeniedError("Bạn không được xem đề xuất này")
    return request


router = APIRouter(prefix="/ops/approvals", tags=["ops-approvals"])


@router.post("", response_model=ApprovalOut, status_code=status.HTTP_201_CREATED)
async def create_approval(
    body: ApprovalCreateRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> ApprovalOut:
    if body.kind in COMPANY_KINDS:
        raise ConflictError("Tạo đề xuất này ở mục Đề xuất")
    request = await service.create(
        db,
        kind=body.kind,
        maker=staff,
        reason=body.reason,
        amount=body.amount,
        resource_type=body.resource_type,
        resource_id=body.resource_id,
        payload=body.payload,
    )
    return ApprovalOut.model_validate(request)


@router.get("", response_model=list[ApprovalOut])
async def list_approvals(
    status_filter: ApprovalStatus | None = Query(default=None, alias="status"),
    kind: ApprovalKind | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> list[ApprovalOut]:
    stmt = (
        select(ApprovalRequest)
        .where(_visible(staff))
        .order_by(ApprovalRequest.created_at.desc())
        .limit(limit)
    )
    if status_filter:
        stmt = stmt.where(ApprovalRequest.status == status_filter)
    if kind:
        stmt = stmt.where(ApprovalRequest.kind == kind)
    rows = (await db.execute(stmt)).scalars().all()
    return [ApprovalOut.model_validate(r) for r in rows]


@router.get("/{approval_id}", response_model=ApprovalOut)
async def get_approval(
    approval_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> ApprovalOut:
    return ApprovalOut.model_validate(await _get(db, staff, approval_id))


@router.post("/{approval_id}/approve", response_model=ApprovalOut)
async def approve_approval(
    approval_id: uuid.UUID,
    body: ApprovalDecisionRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> ApprovalOut:
    request = await _get(db, staff, approval_id)
    return ApprovalOut.model_validate(await service.approve(db, request, staff, body.note))


@router.post("/{approval_id}/reject", response_model=ApprovalOut)
async def reject_approval(
    approval_id: uuid.UUID,
    body: ApprovalDecisionRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> ApprovalOut:
    request = await _get(db, staff, approval_id)
    return ApprovalOut.model_validate(await service.reject(db, request, staff, body.note))


@router.post("/{approval_id}/cancel", response_model=ApprovalOut)
async def cancel_approval(
    approval_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> ApprovalOut:
    request = await _get(db, staff, approval_id)
    return ApprovalOut.model_validate(await service.cancel(db, request, staff))
