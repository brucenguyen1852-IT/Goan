import asyncio
import io
import os
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone

import cv2
import httpx
import numpy as np
from sqlalchemy import select

from app import models_registry  # noqa: F401
from app.core.constants import UserRole
from app.core.security import create_access_token
from app.database import SessionFactory, engine
from app.domains.audit.models import AuditLog
from app.domains.iam import service as iam
from app.domains.onboarding.service import DOC_ROOT, get_for_user
from app.domains.users.models import User

BASE = os.environ.get("GOAN_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
results: list[bool] = []


def check(name: str, passed: bool, note: object = "") -> None:
    results.append(bool(passed))
    print(f"[{'OK  ' if passed else 'SAI '}] {name}  {'' if passed else note}")


def client(token: str, prefix: str) -> httpx.Client:
    return httpx.Client(
        base_url=f"{BASE}/api/v1{prefix}", headers={"Authorization": f"Bearer {token}"}, timeout=60
    )


async def driver() -> tuple[uuid.UUID, httpx.Client]:
    async with SessionFactory() as db:
        user = User(
            phone=f"09{secrets.randbelow(10**8):08d}",
            full_name="Tài xế thử",
            role=UserRole.DRIVER,
            phone_verified=True,
        )
        db.add(user)
        await db.commit()
        return user.id, client(create_access_token(str(user.id), "driver"), "/driver/drivers/me")


async def staff(role: str) -> httpx.Client:
    async with SessionFactory() as db:
        person, _ = await iam.create_staff(
            db,
            email=f"signup-{role}-{secrets.token_hex(4)}@goan.test",
            full_name=f"Nhân viên {role}",
            password=secrets.token_urlsafe(16),
            role_codes=[role],
        )
        await db.commit()
        await db.refresh(person)
        token = create_access_token(
            str(person.id), "staff", family=secrets.token_hex(8), stamp=iam.session_stamp(person)
        )
        return client(token, "/ops/driver-applications")


def photo() -> bytes:
    noise = np.random.default_rng().integers(0, 255, (400, 640, 3), dtype=np.uint8)
    return cv2.imencode(".jpg", noise)[1].tobytes()


def papers(me: httpx.Client, user_id: uuid.UUID) -> dict[str, str]:
    docs = {}
    for kind in ("id_front", "id_back", "license"):
        r = me.post(
            "/documents",
            data={"kind": kind},
            files={"file": ("a.jpg", io.BytesIO(photo()), "image/jpeg")},
        )
        docs[kind] = r.json().get("reference", "")
    name = f"selfie-{uuid.uuid4().hex}.jpg"
    (DOC_ROOT / str(user_id) / name).write_bytes(photo())
    return docs | {"selfie": f"private://driver-docs/{user_id}/{name}"}


async def main() -> None:
    today = datetime.now(timezone(timedelta(hours=7))).date()
    soon = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    user_id, me = await driver()
    hr, sales = await staff("hr"), await staff("sales")

    r = me.post(
        "/documents",
        data={"kind": "selfie"},
        files={"file": ("a.jpg", io.BytesIO(photo()), "image/jpeg")},
    )
    check(
        "Ảnh không có mặt người bị từ chối ngay lúc gửi",
        r.status_code == 400 and "khuôn mặt" in r.text,
        r.text,
    )
    check(
        "Ảnh bị từ chối thì không giữ lại trên máy chủ",
        not list((DOC_ROOT / str(user_id)).glob("selfie-*")),
    )
    docs = papers(me, user_id)
    check("Gửi được ảnh CCCD và bằng lái", all(docs.values()), docs)

    tail = f"{secrets.randbelow(10**6):06d}"
    full = {
        "full_name": "Nguyễn Văn Thử",
        "national_id": f"048090{tail}",
        "date_of_birth": "1990-08-05",
        "address": "K12/34 Lê Duẩn, Hải Châu, Đà Nẵng",
        "gender": "Nam",
        "national_id_issued_on": "2021-05-12",
        "license_class": "B2",
        "license_number": "480171234567",
        "license_years": 3,
        "license_issued_on": "2019-06-09",
        "license_expires_on": (today + timedelta(days=900)).isoformat(),
        "area": "Hải Châu",
        "docs": docs,
        "scan": {
            "fields": ["national_id", "full_name"],
            "license_name": "NGUYEN VAN THU",
            "license_birth": "1990-08-05",
        },
    }
    r = me.post(
        "/application", json=full | {"license_expires_on": (today - timedelta(days=1)).isoformat()}
    )
    check("Bằng lái hết hạn không gửi được", r.status_code == 400 and "hết hạn" in r.text, r.text)
    r = me.post("/application", json=full | {"docs": docs | {"selfie": docs["license"]}})
    check("Ảnh bằng lái không thay được ảnh chân dung", r.status_code == 400, r.text)
    r = me.post("/application", json=full | {"scan": {"license_name": "THỬ. ĐÃ XÁC MINH!"}})
    check("Tên đọc từ bằng lái chỉ nhận chữ cái", r.status_code == 422, r.status_code)
    r = me.post("/application", json=full | {"scan": {"fields": ["la"]}})
    check("Tên trường quét lạ bị từ chối", r.status_code == 422, r.status_code)
    r = me.post("/application", json=full)
    check(
        "Gửi hồ sơ đủ thông tin quét",
        r.status_code == 200 and r.json()["status"] == "submitted",
        r.text,
    )

    async with SessionFactory() as db:
        app_id = str((await get_for_user(db, user_id)).id)
    seen = hr.get(f"/{app_id}").json()
    same = (
        "date_of_birth",
        "address",
        "gender",
        "national_id_issued_on",
        "license_issued_on",
        "license_expires_on",
    )
    check(
        "Console thấy đủ thông tin trên CCCD và bằng lái",
        all(seen[k] == full[k] for k in same),
        seen,
    )
    check(
        "Console biết dòng nào máy đọc",
        seen["scanned"] == ["national_id", "full_name"],
        seen["scanned"],
    )
    check("Hồ sơ khớp thì không cảnh báo", seen["warnings"] == [], seen["warnings"])
    check("Kinh doanh không xem được hồ sơ", sales.get(f"/{app_id}").status_code == 403)
    check(
        "Kinh doanh không hẹn được",
        sales.post(f"/{app_id}/appointment", json={"at": soon}).status_code == 403,
    )

    r = hr.post(f"/{app_id}/issue-code")
    check("Chưa hẹn thì không cấp được mã", r.status_code == 409, r.text)
    r = hr.post(f"/{app_id}/appointment", json={"at": soon})
    check(
        "Hẹn thẳng lên văn phòng, không cần gọi video",
        r.status_code == 200 and r.json()["status"] == "appointment",
        r.text,
    )
    check("Tài xế thấy giờ hẹn", bool(me.get("/application").json()["appointment_at"]))
    r = hr.post(f"/{app_id}/issue-code")
    check(
        "Chưa kiểm tại văn phòng thì vẫn không cấp mã",
        r.status_code == 409 and "VNeID" in r.text and "chân dung" in r.text,
        r.text,
    )

    hr.post(f"/{app_id}/request-changes", json={"reason": "Ảnh bằng lái bị loá"})
    check(
        "Hồ sơ chờ bổ sung không hẹn được",
        hr.post(f"/{app_id}/appointment", json={"at": soon}).status_code == 409,
    )
    old_app = {
        k: full[k]
        for k in ("full_name", "license_class", "license_number", "license_years", "area")
    } | {"docs": {}}
    r = me.post("/application", json=old_app)
    seen = hr.get(f"/{app_id}").json()
    check(
        "App cũ gửi lại: giữ thông tin thẻ và hạn bằng",
        r.status_code == 200 and all(seen[k] == full[k] for k in same),
        seen,
    )
    check("Gửi lại vẫn còn dấu dòng máy đọc", seen["scanned"] == ["full_name", "national_id"], seen)

    hr.post(f"/{app_id}/request-changes", json={"reason": "Chụp lại bằng lái"})
    odd = {"fields": [], "license_name": "TRẦN VĂN KHÁC", "license_birth": "1991-01-01"}
    me.post("/application", json=full | {"scan": odd})
    hr.post(f"/{app_id}/request-changes", json={"reason": "Chụp lại CCCD mặt sau"})
    r = me.post(
        "/application",
        json=full | {"scan": {"fields": []}, "license_expires_on": today.isoformat()},
    )
    seen = hr.get(f"/{app_id}").json()
    check("Bằng lái hết hạn đúng hôm nay vẫn gửi được", r.status_code == 200, r.text)
    check("Gửi lại không làm mất cảnh báo bằng lái", len(seen["warnings"]) == 2, seen["warnings"])
    async with SessionFactory() as db:
        mine = await get_for_user(db, user_id)
        mine.license_expires_on = today - timedelta(days=1)
        mine.checklist = {"id_original": True, "license_original": True}
        mine.office_portrait_confirmed_at = datetime.now(timezone.utc)
        await db.commit()
    seen = hr.get(f"/{app_id}").json()
    check(
        "Bằng lái hết hạn trong lúc chờ được cảnh báo", len(seen["warnings"]) == 3, seen["warnings"]
    )

    hr.post(f"/{app_id}/request-changes", json={"reason": "Sai giấy tờ của người khác"})
    r = me.post(
        "/application",
        json=old_app
        | {
            "full_name": "Trần Thị Khác",
            "national_id": f"048085{tail}",
            "date_of_birth": "1990-08-05",
            "gender": "Nữ",
            "license_number": "480179999999",
            "scan": {"fields": [], "license_name": "NGUYỄN VĂN THỬ", "license_birth": "1991-01-01"},
        },
    )
    seen = hr.get(f"/{app_id}").json()
    check(
        "Đổi số giấy tờ thì không giữ thông tin cũ",
        seen["address"] is None and seen["license_expires_on"] is None,
        seen,
    )
    check("Bốn chỗ lệch đều được cảnh báo", len(seen["warnings"]) == 4, seen["warnings"])
    async with SessionFactory() as db:
        mine = await get_for_user(db, user_id)
        check(
            "Đổi giấy tờ thì phải kiểm lại từ đầu tại văn phòng",
            mine.checklist == {} and mine.office_portrait_confirmed_at is None,
            mine.checklist,
        )
        mine.license_number = f"048085{tail}"
        await db.commit()
    seen = hr.get(f"/{app_id}").json()
    check("Số bằng lái trùng số CCCD được cảnh báo", len(seen["warnings"]) == 5, seen["warnings"])

    hr.post(f"/{app_id}/reject", json={"reason": "Giấy tờ không đúng người"})
    check(
        "Hồ sơ bị từ chối không hẹn được",
        hr.post(f"/{app_id}/appointment", json={"at": soon}).status_code == 409,
    )
    await asyncio.sleep(1)
    async with SessionFactory() as db:
        logs = (await db.scalars(select(AuditLog).where(AuditLog.actor_id == user_id))).all()
        text = " ".join(str(log.payload) for log in logs)
    private = (full["national_id"], "480171234567", "1990-08-05", "Lê Duẩn", "NGUYEN VAN THU")
    check(
        "Nhật ký không ghi số giấy tờ, ngày sinh, chỗ ở",
        bool(logs) and not any(v in text for v in private),
        text[:300],
    )

    await engine.dispose()
    print(f"\n{sum(results)}/{len(results)} đạt")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
