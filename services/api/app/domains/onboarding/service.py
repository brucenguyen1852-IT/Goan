"""Quy trình đăng ký – xác minh – kích hoạt tài xế."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
import unicodedata
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import DriverApprovalStatus
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.images import require_image
from app.core.security import decrypt_national_id, encrypt_national_id
from app.domains.onboarding.models import DriverActivationCode, DriverApplication
from app.domains.users.models import DriverProfile, User

DOC_KINDS = ("id_front", "id_back", "license", "selfie")
DOC_LABEL = {
    "id_front": "CCCD mặt trước",
    "id_back": "CCCD mặt sau",
    "license": "Giấy phép lái xe",
    "selfie": "Ảnh chân dung",
}
LICENSE_CLASSES = ("B1", "B2", "B", "C1", "C", "D", "E", "FB2", "FC")
# Việc nhân viên kiểm tại văn phòng. Thiếu một mục bắt buộc thì không cấp được mã.
CHECKLIST = {
    "id_original": "Đã đối chiếu CCCD bản gốc",
    "license_original": "Đã đối chiếu GPLX bản gốc",
    "contract_signed": "Đã ký hợp đồng hợp tác",
    "driving_test": "Đã lái thử đạt",
    "uniform_given": "Đã nhận đồng phục (không bắt buộc)",
}
CHECKLIST_REQUIRED = (
    "id_original",
    "license_original",
    "contract_signed",
    "driving_test",
)
STATUS_LABEL = {
    "submitted": "Chờ GoAn xem hồ sơ",
    "needs_changes": "Cần bổ sung",
    "video_verified": "Đã xác minh video, chờ hẹn lên văn phòng",
    "appointment": "Đã hẹn lên văn phòng",
    "activated": "Đã kích hoạt",
    "rejected": "Không được duyệt",
}
DOC_ROOT = Path("var/private/driver-docs")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


PORTRAIT_KIND = "office_portrait"
PORTRAIT_PROBLEM = {
    "no_face": "Không thấy rõ khuôn mặt. Nhìn thẳng, bỏ khẩu trang và kính râm rồi chụp lại",
    "many_faces": "Trong ảnh có hơn một người. Chụp lại chỉ một mình tài xế",
    "too_small": "Đứng quá xa. Đưa máy lại gần rồi chụp lại",
    "too_dark": "Ảnh quá tối. Ra chỗ sáng hơn rồi chụp lại",
    "unreadable": "Không đọc được ảnh này. Chụp lại dạng JPG",
}
DOC_TYPES = ("image/jpeg", "image/png", "image/webp", "image/heic")
DOC_MAX_BYTES = 8 * 1024 * 1024
OFFICE_STATUSES = ("video_verified", "appointment")


async def save_doc(user_id: uuid.UUID, kind: str, file: UploadFile) -> tuple[str, int]:
    """Cất ảnh giấy tờ vào thư mục riêng không phục vụ công khai, trả (mã tham chiếu, số byte)."""
    if (file.content_type or "").lower() not in DOC_TYPES:
        raise AppError("Chỉ nhận ảnh JPG, PNG, WEBP hoặc HEIC")
    data = await file.read(DOC_MAX_BYTES + 1)
    if len(data) > DOC_MAX_BYTES:
        raise AppError("Ảnh quá 8 MB, chụp lại với độ phân giải thấp hơn")
    if len(data) < 1024:
        raise AppError("Ảnh trống hoặc hỏng, chụp lại")
    name = f"{kind}-{uuid.uuid4().hex}.{require_image(data)}"
    folder = DOC_ROOT / str(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return f"private://driver-docs/{user_id}/{name}", len(data)


def _hash_code(code: str) -> str:
    return hmac.new(
        settings.JWT_SECRET.encode(), f"activation:{code.upper()}".encode(), hashlib.sha256
    ).hexdigest()


def _sign_doc(ref: str, exp: int) -> str:
    return hmac.new(
        settings.JWT_SECRET.encode(), f"doc:{ref}:{exp}".encode(), hashlib.sha256
    ).hexdigest()[:32]


def doc_url(ref: str, exp: int | None = None) -> str:
    """URL ký hạn 15 phút để xem ảnh giấy tờ (riêng tư)."""
    rel = ref.removeprefix("private://driver-docs/")
    exp = exp or int(time.time()) + 900
    return f"{settings.PUBLIC_BASE_URL.rstrip('/')}{settings.API_V1_PREFIX}/public/driver-doc/{rel}?e={exp}&s={_sign_doc(rel, exp)}"


def resolve_doc(rel: str, exp: int, sig: str) -> Path:
    if exp < int(time.time()) or not hmac.compare_digest(sig, _sign_doc(rel, exp)):
        raise PermissionDeniedError("Đường dẫn đã hết hạn")
    parts = rel.split("/")
    if len(parts) != 2 or ".." in rel:
        raise NotFoundError("Không tìm thấy ảnh")
    path = DOC_ROOT / parts[0] / parts[1]
    if not path.is_file():
        raise NotFoundError("Không tìm thấy ảnh")
    return path


async def public_photo_url(db: AsyncSession, driver_id: uuid.UUID) -> str | None:
    """Ảnh nhỏ để khách của chuyến nhận mặt tài xế, cắt từ chân dung đã xác nhận ở văn phòng.

    Không bao giờ đưa ảnh gốc: đó là ảnh đối chiếu selfie mỗi ca, bản nét lọt ra là có thể chụp lại
    để qua mặt. Tài xế chưa ký bản hợp đồng đồng ý cho khách xem ảnh thì không có ảnh.
    """
    from app.domains.contracts import service as contracts
    from app.integrations.face import get_face_matcher

    app = await get_for_user(db, driver_id)
    if app is None or not app.office_portrait or app.office_portrait_confirmed_at is None:
        return None
    if not await contracts.has_signed_current(db, driver_id):
        return None
    source = DOC_ROOT / str(driver_id) / app.office_portrait.rsplit("/", 1)[-1]
    card = source.with_name(f"card-{source.stem}.jpg")
    if not card.is_file() and (
        not source.is_file() or not await get_face_matcher().thumbnail(source, card)
    ):
        return None
    # Hạn làm tròn theo khung 15 phút: app hỏi lại liên tục mà URL đổi từng giây thì ảnh nhấp nháy.
    exp = (int(time.time()) // 900 + 2) * 900
    return doc_url(f"private://driver-docs/{driver_id}/{card.name}", exp)


async def get_for_user(db: AsyncSession, user_id) -> DriverApplication | None:
    return await db.scalar(select(DriverApplication).where(DriverApplication.user_id == user_id))


async def submit(db: AsyncSession, user: User, data: dict) -> DriverApplication:
    """Gửi (hoặc gửi lại khi được yêu cầu bổ sung) hồ sơ đăng ký."""
    app = await get_for_user(db, user.id)
    if app is not None and app.status not in ("needs_changes",):
        raise ConflictError("Hồ sơ đã gửi, đang chờ GoAn xử lý")
    docs = data["docs"]
    for kind in DOC_KINDS:
        ref = docs.get(kind) or ""
        if not ref.startswith(f"private://driver-docs/{user.id}/"):
            raise AppError(f"Thiếu ảnh: {DOC_LABEL[kind]}")
        if not (DOC_ROOT / str(user.id) / ref.rsplit("/", 1)[-1]).is_file():
            raise AppError(f"Ảnh {DOC_LABEL[kind]} không hợp lệ, chụp lại")
    nid = data["national_id"]
    fields = {
        "full_name": data["full_name"].strip(),
        "email": data["email"].lower(),
        "national_id_enc": encrypt_national_id(nid),
        "national_id_last4": nid[-4:],
        "date_of_birth": data.get("date_of_birth"),
        "address": data.get("address"),
        "license_class": data["license_class"],
        "license_number": data["license_number"].upper(),
        "license_years": data["license_years"],
        "area": data["area"],
        "docs": {k: docs[k] for k in DOC_KINDS},
        "status": "submitted",
        "staff_note": None,
        # Thông tin vừa đổi thì lần đối chiếu cũ không còn nói gì về hồ sơ này.
        "vneid_verified_at": None,
        "vneid_verified_by": None,
        "license_expires_on": None,
    }
    if app is None:
        app = DriverApplication(user_id=user.id, **fields)
        db.add(app)
    else:
        for k, v in fields.items():
            setattr(app, k, v)
    await db.commit()
    await db.refresh(app)
    return app


async def activate(db: AsyncSession, user: User, code: str) -> DriverApplication:
    app = await get_for_user(db, user.id)
    if app is None:
        raise ConflictError("Chưa có hồ sơ đăng ký")
    if app.status == "activated":
        return app
    if app.status not in OFFICE_STATUSES:
        raise ConflictError("Hồ sơ chưa tới bước kích hoạt. Mã chỉ được cấp tại văn phòng GoAn")
    if missing_steps(app):
        # Mã cấp trước khi hồ sơ bị yêu cầu sửa lại không được mở khoá hồ sơ đã sửa.
        raise ConflictError("Chưa hoàn tất kiểm tra tại văn phòng. Nhờ nhân viên cấp mã mới")
    if app.activation_attempts >= settings.ACTIVATION_MAX_ATTEMPTS:
        raise ConflictError("Nhập sai mã quá nhiều lần. Liên hệ văn phòng GoAn để được cấp mã mới")
    now = datetime.now(timezone.utc)
    row = await db.scalar(
        select(DriverActivationCode).where(
            DriverActivationCode.application_id == app.id,
            DriverActivationCode.code_hash == _hash_code(code.strip()),
            DriverActivationCode.used_at.is_(None),
            DriverActivationCode.revoked_at.is_(None),
        )
    )
    if row is None or row.expires_at.replace(tzinfo=row.expires_at.tzinfo or timezone.utc) < now:
        app.activation_attempts += 1
        await db.commit()
        left = settings.ACTIVATION_MAX_ATTEMPTS - app.activation_attempts
        raise AppError(f"Mã không đúng hoặc đã hết hạn. Còn {max(left, 0)} lần thử")
    row.used_at = now
    app.status = "activated"
    app.activated_at = now
    user.full_name = app.full_name
    user.email = app.email
    user.national_id_number = app.national_id_enc
    user.national_id_verified = True
    profile = await db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))
    if profile is None:
        profile = DriverProfile(user_id=user.id, license_number=app.license_number)
        db.add(profile)
    profile.license_number = app.license_number
    profile.license_years_experience = app.license_years
    profile.ekyc_selfie_reference_url = app.office_portrait
    profile.approval_status = DriverApprovalStatus.APPROVED
    profile.approved_at = now
    profile.approved_by = row.issued_by
    profile.approval_note = "Kích hoạt bằng mã cấp tại văn phòng"
    await db.commit()
    await db.refresh(app)
    return app


# --- Thủ tục tại văn phòng: chân dung và VNeID ----------------------------------------


def missing_steps(app: DriverApplication) -> list[str]:
    """Việc bắt buộc còn thiếu trước khi được kích hoạt."""
    missing = [CHECKLIST[k] for k in CHECKLIST_REQUIRED if not app.checklist.get(k)]
    if app.office_portrait_confirmed_at is None:
        missing.append("Ảnh chân dung chụp tại văn phòng")
    if app.vneid_verified_at is None:
        missing.append("Đối chiếu giấy tờ qua VNeID")
    return missing


def _assert_at_office(app: DriverApplication) -> None:
    if app.status not in OFFICE_STATUSES:
        raise ConflictError("Hồ sơ chưa tới bước làm thủ tục tại văn phòng")


async def set_portrait(db: AsyncSession, app: DriverApplication, file: UploadFile) -> None:
    """Ảnh mới luôn phải được nhân viên xác nhận lại, kể cả khi ảnh trước đã xác nhận."""
    from app.integrations.face import UNAVAILABLE, get_face_matcher

    _assert_at_office(app)
    ref, _ = await save_doc(app.user_id, PORTRAIT_KIND, file)
    path = DOC_ROOT / str(app.user_id) / ref.rsplit("/", 1)[-1]
    # Ảnh này là gốc cho mọi lần selfie về sau: không rõ mặt thì phải chụp lại ngay tại văn phòng.
    problem = await get_face_matcher().check(path)
    if problem is not None and problem != UNAVAILABLE:
        path.unlink(missing_ok=True)
        raise AppError(PORTRAIT_PROBLEM.get(problem, PORTRAIT_PROBLEM["no_face"]))
    app.office_portrait = ref
    app.office_portrait_at = datetime.now(timezone.utc)
    app.office_portrait_confirmed_at = None
    app.office_portrait_confirmed_by = None
    await db.commit()


async def review_portrait(
    db: AsyncSession, app: DriverApplication, staff_id: uuid.UUID, match: bool
) -> None:
    _assert_at_office(app)
    if app.office_portrait is None:
        raise ConflictError("Chưa có ảnh chân dung chụp tại văn phòng")
    if match:
        app.office_portrait_confirmed_at = datetime.now(timezone.utc)
        app.office_portrait_confirmed_by = staff_id
    else:
        app.office_portrait = None
        app.office_portrait_at = None
        app.office_portrait_confirmed_at = None
        app.office_portrait_confirmed_by = None
    await db.commit()


def _plain(name: str) -> str:
    """So tên không phân biệt hoa thường, dấu và khoảng trắng: "HOÀ" và "Hòa" là một người."""
    text = unicodedata.normalize("NFD", name.casefold().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


async def verify_vneid(
    db: AsyncSession,
    app: DriverApplication,
    staff_id: uuid.UUID,
    *,
    national_id: str,
    full_name: str,
    date_of_birth: date,
    license_number: str,
    license_class: str,
    license_expires_on: date | None,
) -> None:
    """Ghi kết quả đối chiếu với VNeID đang mở trên máy tài xế.

    Nhân viên gõ lại số CCCD và tên ĐỌC TỪ VNeID, máy chủ mới là bên so khớp: chỉ có ô "đã khớp"
    thì bấm nhầm hay bấm cho xong cũng qua. Hai mục này lệch là không đúng người. Ngày sinh và bằng
    lái thì lấy theo VNeID, vì tài xế hay gõ nhầm và nguồn đó đáng tin hơn.
    """
    _assert_at_office(app)
    wrong = []
    if not hmac.compare_digest(national_id, decrypt_national_id(app.national_id_enc)):
        wrong.append("số CCCD")
    if _plain(full_name) != _plain(app.full_name):
        wrong.append("họ tên")
    if wrong:
        raise ConflictError(
            f"VNeID không khớp hồ sơ: {', '.join(wrong)}. Kiểm tra lại, hoặc yêu cầu tài xế sửa hồ sơ"
        )
    today = datetime.now(timezone(timedelta(hours=7))).date()
    if license_expires_on is not None and license_expires_on < today:
        raise ConflictError("Giấy phép lái xe đã hết hạn")
    same_tail = await db.scalars(
        select(DriverApplication).where(
            DriverApplication.national_id_last4 == app.national_id_last4,
            DriverApplication.id != app.id,
            DriverApplication.status == "activated",
        )
    )
    if any(decrypt_national_id(o.national_id_enc) == national_id for o in same_tail):
        raise ConflictError("CCCD này đã thuộc một tài khoản tài xế khác đang hoạt động")
    app.date_of_birth = date_of_birth.isoformat()
    app.license_number = license_number.strip().upper()
    app.license_class = license_class
    app.license_expires_on = license_expires_on
    app.vneid_verified_at = datetime.now(timezone.utc)
    app.vneid_verified_by = staff_id
    await db.commit()


async def issue_code(db: AsyncSession, app: DriverApplication, staff_id) -> str:
    if app.status not in OFFICE_STATUSES:
        raise ConflictError("Cần xác minh video trước khi cấp mã")
    missing = missing_steps(app)
    if missing:
        raise ConflictError("Chưa hoàn tất kiểm tra tại văn phòng: " + "; ".join(missing))
    now = datetime.now(timezone.utc)
    for old in await db.scalars(
        select(DriverActivationCode).where(
            DriverActivationCode.application_id == app.id,
            DriverActivationCode.used_at.is_(None),
            DriverActivationCode.revoked_at.is_(None),
        )
    ):
        old.revoked_at = now
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    db.add(
        DriverActivationCode(
            application_id=app.id,
            code_hash=_hash_code(code),
            issued_by=staff_id,
            expires_at=now + timedelta(hours=settings.ACTIVATION_CODE_TTL_HOURS),
        )
    )
    app.activation_attempts = 0
    await db.commit()
    return code


def national_id_full(app: DriverApplication) -> str:
    return decrypt_national_id(app.national_id_enc)
