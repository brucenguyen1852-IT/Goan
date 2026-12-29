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
DOCS_NEEDED = {"photo": DOC_KINDS, "vneid": ("id_front", "license", "selfie")}
DOC_LABEL = {
    "id_front": "CCCD mặt trước",
    "id_back": "CCCD mặt sau",
    "license": "Giấy phép lái xe",
    "selfie": "Ảnh chân dung",
}
LICENSE_CLASSES = ("B1", "B2", "B", "C1", "C", "D", "E", "FB2", "FC")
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
    "video_verified": "Đã gọi video, chờ hẹn lên văn phòng",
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
    "not_straight": "Mặt đang quay sang một bên. Nhìn thẳng vào máy rồi chụp lại",
    "blurry": "Ảnh bị nhoè. Giữ máy yên rồi chụp lại",
    "unreadable": "Không đọc được ảnh này. Chụp lại dạng JPG",
}
DOC_TYPES = ("image/jpeg", "image/png", "image/webp", "image/heic")
DOC_MAX_BYTES = 8 * 1024 * 1024
DOC_MAX_PER_KIND = 15
OFFICE_STATUSES = ("video_verified", "appointment")
BOOKABLE_STATUSES = ("submitted", *OFFICE_STATUSES)
CARD_FIELDS = ("date_of_birth", "address", "gender", "national_id_issued_on")
LICENSE_FIELDS = ("license_issued_on", "license_expires_on")


def assert_room(user_id: uuid.UUID, kind: str) -> None:
    if len(list((DOC_ROOT / str(user_id)).glob(f"{kind}-{'?' * 32}.*"))) >= DOC_MAX_PER_KIND:
        raise AppError("Bạn đã gửi ảnh này quá nhiều lần. Liên hệ GoAn để được giúp")


async def save_doc(user_id: uuid.UUID, kind: str, file: UploadFile) -> tuple[str, int]:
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


async def save_portrait(user_id: uuid.UUID, kind: str, file: UploadFile) -> tuple[str, int]:
    from app.integrations.face import UNAVAILABLE, get_face_matcher

    ref, size = await save_doc(user_id, kind, file)
    path = DOC_ROOT / str(user_id) / ref.rsplit("/", 1)[-1]
    problem = await get_face_matcher().check(path)
    if problem is not None and problem != UNAVAILABLE:
        path.unlink(missing_ok=True)
        raise AppError(PORTRAIT_PROBLEM.get(problem, PORTRAIT_PROBLEM["no_face"]))
    return ref, size


def _today() -> date:
    return datetime.now(timezone(timedelta(hours=7))).date()


def _hash_code(code: str) -> str:
    return hmac.new(
        settings.JWT_SECRET.encode(), f"activation:{code.upper()}".encode(), hashlib.sha256
    ).hexdigest()


def _sign_doc(ref: str, exp: int) -> str:
    return hmac.new(
        settings.JWT_SECRET.encode(), f"doc:{ref}:{exp}".encode(), hashlib.sha256
    ).hexdigest()[:32]


def doc_url(ref: str, exp: int | None = None) -> str:
    rel = ref.removeprefix("private://driver-docs/")
    exp = exp or int(time.time()) + 900
    return f"{settings.PUBLIC_BASE_URL.rstrip('/')}{settings.API_V1_PREFIX}/public/driver-doc/{rel}?e={exp}&s={_sign_doc(rel, exp)}"


def resolve_doc(rel: str, exp: int, sig: str) -> Path:
    if exp < int(time.time()) or not hmac.compare_digest(
        sig.encode(), _sign_doc(rel, exp).encode()
    ):
        raise PermissionDeniedError("Đường dẫn đã hết hạn")
    parts = rel.split("/")
    if len(parts) != 2 or ".." in rel:
        raise NotFoundError("Không tìm thấy ảnh")
    path = DOC_ROOT / parts[0] / parts[1]
    if not path.is_file():
        raise NotFoundError("Không tìm thấy ảnh")
    return path


async def public_photo_url(db: AsyncSession, driver_id: uuid.UUID) -> str | None:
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
    exp = (int(time.time()) // 900 + 2) * 900
    return doc_url(f"private://driver-docs/{driver_id}/{card.name}", exp)


async def get_for_user(db: AsyncSession, user_id) -> DriverApplication | None:
    return await db.scalar(select(DriverApplication).where(DriverApplication.user_id == user_id))


async def submit(db: AsyncSession, user: User, data: dict) -> DriverApplication:
    app = await get_for_user(db, user.id)
    if app is not None and app.status not in ("needs_changes",):
        raise ConflictError("Hồ sơ đã gửi, đang chờ GoAn xử lý")
    source = data["docs_source"]
    kept = app.docs if app is not None and app.docs_source == source else {}
    docs = {**kept, **{k: v for k, v in data["docs"].items() if v}}
    for kind in DOCS_NEEDED[source]:
        ref = docs.get(kind) or ""
        if not ref.startswith(f"private://driver-docs/{user.id}/{kind}-"):
            raise AppError(f"Thiếu ảnh: {DOC_LABEL[kind]}")
        if not (DOC_ROOT / str(user.id) / ref.rsplit("/", 1)[-1]).is_file():
            raise AppError(f"Ảnh {DOC_LABEL[kind]} không hợp lệ, chụp lại")
    old_nid = national_id_full(app) if app is not None else None
    nid = data.get("national_id") or old_nid
    if not nid:
        raise AppError("Thiếu số CCCD")
    number = data["license_number"].upper()
    expires = data.get("license_expires_on")
    if expires is not None and expires < _today():
        raise AppError("Giấy phép lái xe đã hết hạn. Gia hạn xong rồi gửi lại hồ sơ")
    card = {k: data.get(k) for k in CARD_FIELDS}
    paper = {k: data.get(k) for k in LICENSE_FIELDS}
    if app is not None and nid == old_nid:
        card = {k: v or getattr(app, k) for k, v in card.items()}
    if app is not None and number == app.license_number:
        paper = {k: v or getattr(app, k) for k, v in paper.items()}
    fields = {
        "full_name": data["full_name"].strip(),
        "email": (data.get("email") or user.email or "").lower(),
        "national_id_enc": encrypt_national_id(nid),
        "national_id_last4": nid[-4:],
        **card,
        **paper,
        "license_class": data["license_class"],
        "license_number": number,
        "license_years": data["license_years"],
        "area": data["area"],
        "docs": {k: docs[k] for k in DOCS_NEEDED[source]},
        "docs_source": source,
        "status": "submitted",
        "staff_note": None,
        "vneid_verified_at": None,
        "vneid_verified_by": None,
    }
    scan = dict(data.get("scan") or {"fields": []})
    if app is not None and app.scan:
        old = {k: getattr(app, k, None) for k in app.scan["fields"]} | {"national_id": old_nid}
        new = fields | {"national_id": nid}
        photo = {k: "license" if k.startswith("license_") else "id_front" for k in old}
        same = {k for k in app.scan["fields"] if new[k] == old[k]}
        same = {k for k in same if docs.get(photo[k]) == app.docs.get(photo[k])}
        scan["fields"] = sorted({*scan["fields"], *same})
        if number == app.license_number:
            for k in ("license_name", "license_birth"):
                scan[k] = scan.get(k) or app.scan.get(k)
    fields["scan"] = scan
    if app is not None and (nid, number) != (old_nid, app.license_number):
        fields |= {
            "checklist": {},
            "office_portrait": None,
            "office_portrait_at": None,
            "office_portrait_confirmed_at": None,
            "office_portrait_confirmed_by": None,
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
    user.email = app.email or user.email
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


def missing_steps(app: DriverApplication) -> list[str]:
    missing = [CHECKLIST[k] for k in CHECKLIST_REQUIRED if not app.checklist.get(k)]
    if app.office_portrait_confirmed_at is None:
        missing.append("Ảnh chân dung chụp tại văn phòng")
    if app.vneid_verified_at is None:
        missing.append("Đối chiếu giấy tờ qua VNeID")
    return missing


def warnings(app: DriverApplication) -> list[str]:
    nid = national_id_full(app)
    found = []
    if app.date_of_birth and nid[4:6] != app.date_of_birth[2:4]:
        found.append("Năm sinh không khớp với số CCCD")
    if app.gender and int(nid[3]) % 2 != (app.gender == "Nữ"):
        found.append("Giới tính không khớp với số CCCD")
    scan = app.scan or {}
    name, born = scan.get("license_name"), scan.get("license_birth")
    if name and _plain(name) != _plain(app.full_name):
        found.append(f'Tên máy đọc trên bằng lái là "{name}", khác tên trong hồ sơ')
    if born and app.date_of_birth and born != app.date_of_birth:
        found.append("Ngày sinh máy đọc trên bằng lái khác ngày sinh trong hồ sơ")
    if app.license_number == nid:
        found.append("Số bằng lái trùng số CCCD, có thể chụp nhầm thẻ")
    if app.license_expires_on is not None and app.license_expires_on < _today():
        found.append("Bằng lái đã hết hạn")
    return found


def _assert_at_office(app: DriverApplication) -> None:
    if app.status not in OFFICE_STATUSES:
        raise ConflictError("Hồ sơ chưa tới bước làm thủ tục tại văn phòng")


async def set_portrait(db: AsyncSession, app: DriverApplication, file: UploadFile) -> None:
    _assert_at_office(app)
    ref, _ = await save_portrait(app.user_id, PORTRAIT_KIND, file)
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
    if license_expires_on is not None and license_expires_on < _today():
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
        raise ConflictError("Cần hẹn lịch lên văn phòng trước khi cấp mã")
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
