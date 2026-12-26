"""Đăng ký tài xế: hồ sơ → xác minh video → làm thủ tục tại văn phòng → mã kích hoạt."""

import pytest

from app.config import settings
from app.core.constants import DriverApprovalStatus, UserRole
from app.core.security import create_access_token
from app.domains.onboarding import service as onboarding_service
from app.domains.users.models import DriverProfile, User
from tests.domains.test_iam import staff_headers

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 4096


@pytest.fixture(autouse=True)
def che_do_chat(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DRIVER_ACTIVATION_REQUIRED", True)
    monkeypatch.setattr(settings, "DRIVER_APPROVAL_REQUIRED", True)
    monkeypatch.chdir(tmp_path)  # ảnh giấy tờ lưu vào var/private/driver-docs của thư mục tạm


async def _driver(db) -> User:
    user = User(phone="0903000111", full_name="Ứng Viên", role=UserRole.DRIVER)
    db.add(user)
    await db.flush()
    db.add(DriverProfile(user_id=user.id, license_number=""))
    await db.commit()
    return user


def _auth(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role.value)}"}


VNEID = {
    "qr_valid": True,
    "national_id": "048090012345",
    "full_name": "NGUYỄN  VĂN TÀI",
    "date_of_birth": "1990-05-01",
    "license_number": "480123456780",
    "license_class": "C",
    "license_expires_on": "2035-01-01",
}


async def _office(api_client, app_id, h, staff) -> None:
    up = await api_client.post(
        "/api/v1/driver/drivers/me/office-portrait",
        files={"file": ("a.jpg", JPEG, "image/jpeg")},
        headers=h,
    )
    assert up.status_code == 200 and up.json()["office_portrait"] == "waiting", up.text
    base = f"/api/v1/ops/driver-applications/{app_id}"
    ok = await api_client.post(f"{base}/portrait/review", json={"match": True}, headers=staff)
    assert ok.status_code == 200, ok.text
    v = await api_client.post(f"{base}/vneid", json=VNEID, headers=staff)
    assert v.status_code == 200, v.text


async def _upload_docs(api_client, h) -> dict:
    docs = {}
    for kind in onboarding_service.DOC_KINDS:
        r = await api_client.post(
            "/api/v1/driver/drivers/me/documents",
            data={"kind": kind},
            files={"file": (f"{kind}.jpg", JPEG, "image/jpeg")},
            headers=h,
        )
        assert r.status_code == 201, r.text
        docs[kind] = r.json()["reference"]
    return docs


@pytest.mark.api
async def test_tron_quy_trinh_dang_ky_xac_minh_cap_ma_kich_hoat(db, api_client):
    user = await _driver(db)
    h = _auth(user)
    assert (await api_client.get("/api/v1/driver/drivers/me/application", headers=h)).json()[
        "status"
    ] == "none"
    docs = await _upload_docs(api_client, h)
    body = {
        "full_name": "Nguyễn Văn Tài",
        "email": "tai@example.com",
        "national_id": "048 090 012 345",
        "license_class": "b2",
        "license_number": "480123456789",
        "license_years": 6,
        "area": "Hải Châu",
        "docs": docs,
    }
    r = await api_client.post("/api/v1/driver/drivers/me/application", json=body, headers=h)
    assert r.status_code == 200, r.text and r.json()["status"] == "submitted"

    # Chưa kích hoạt: không bật nhận chuyến được, Console không duyệt thẳng được.
    staff = await staff_headers(db, api_client, roles=["super_admin"])
    assert (
        await api_client.post(f"/api/v1/ops/drivers/{user.id}/approve", json={}, headers=staff)
    ).status_code == 409

    apps = (
        await api_client.get("/api/v1/ops/driver-applications?status=submitted", headers=staff)
    ).json()
    app_id = apps[0]["id"]
    assert apps[0]["national_id"] == "048090012345" and apps[0]["docs"]["selfie"].startswith("http")
    doc_path = "/" + apps[0]["docs"]["id_front"].split("://", 1)[1].split("/", 1)[1]
    assert (await api_client.get(doc_path)).content == JPEG

    call = (
        await api_client.post(f"/api/v1/ops/driver-applications/{app_id}/video-call", headers=staff)
    ).json()
    assert call["video_room_url"].startswith("https://meet.jit.si/GoAn-XacMinh-")
    assert (await api_client.get("/api/v1/driver/drivers/me/application", headers=h)).json()[
        "video_call_url"
    ] == call["video_room_url"]

    # Chưa xác minh video thì chưa cấp mã.
    assert (
        await api_client.post(f"/api/v1/ops/driver-applications/{app_id}/issue-code", headers=staff)
    ).status_code == 409
    await api_client.post(
        f"/api/v1/ops/driver-applications/{app_id}/video-verified",
        json={"note": "Khớp CCCD"},
        headers=staff,
    )
    await api_client.post(
        f"/api/v1/ops/driver-applications/{app_id}/appointment",
        json={"at": "2026-12-20T02:00:00Z"},
        headers=staff,
    )
    # Thiếu mục kiểm tra bắt buộc thì không cấp mã.
    await api_client.post(
        f"/api/v1/ops/driver-applications/{app_id}/checklist",
        json={"items": {"id_original": True}},
        headers=staff,
    )
    missing = await api_client.post(
        f"/api/v1/ops/driver-applications/{app_id}/issue-code", headers=staff
    )
    assert missing.status_code == 409 and "GPLX" in missing.text
    await api_client.post(
        f"/api/v1/ops/driver-applications/{app_id}/checklist",
        json={"items": dict.fromkeys(onboarding_service.CHECKLIST_REQUIRED, True)},
        headers=staff,
    )
    # Đủ mục đánh dấu tay vẫn chưa đủ: còn chân dung tại văn phòng và VNeID.
    missing = await api_client.post(
        f"/api/v1/ops/driver-applications/{app_id}/issue-code", headers=staff
    )
    assert missing.status_code == 409 and "chân dung" in missing.text and "VNeID" in missing.text
    await _office(api_client, app_id, h, staff)
    code = (
        await api_client.post(f"/api/v1/ops/driver-applications/{app_id}/issue-code", headers=staff)
    ).json()["code"]
    assert len(code) == 8

    bad = await api_client.post(
        "/api/v1/driver/drivers/me/activate", json={"code": "ZZZZZZZZ"}, headers=h
    )
    assert bad.status_code == 400 and "Còn" in bad.text
    ok = await api_client.post(
        "/api/v1/driver/drivers/me/activate", json={"code": code.lower()}, headers=h
    )
    assert ok.json()["status"] == "activated"
    await db.refresh(user)
    from sqlalchemy import select

    profile = await db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))
    assert (
        profile.approval_status is DriverApprovalStatus.APPROVED
        and user.full_name == "Nguyễn Văn Tài"
        and user.national_id_verified
    )
    # Ảnh gốc để đối chiếu selfie là ảnh ở văn phòng, và tài xế không tự thay được.
    assert "office_portrait-" in (profile.ekyc_selfie_reference_url or "")
    assert profile.license_number == "480123456780"
    swap = await api_client.post(
        "/api/v1/driver/drivers/me/ekyc",
        json={"national_id_number": "048090012345", "selfie_reference_url": docs["selfie"]},
        headers=h,
    )
    assert swap.status_code == 409, swap.text
    # Mã chỉ dùng một lần
    other = await _driver_b(db)
    assert (
        await api_client.post(
            "/api/v1/driver/drivers/me/activate", json={"code": code}, headers=_auth(other)
        )
    ).status_code == 409


async def _driver_b(db) -> User:
    user = User(phone="0903000222", full_name="Người Khác", role=UserRole.DRIVER)
    db.add(user)
    await db.commit()
    return user


@pytest.mark.api
async def test_ho_so_thieu_anh_hoac_cccd_sai_bi_tu_choi(db, api_client):
    user = await _driver(db)
    h = _auth(user)
    body = {
        "full_name": "Nguyễn Văn Tài",
        "email": "tai@example.com",
        "national_id": "12345",
        "license_class": "B2",
        "license_number": "480123456789",
        "license_years": 6,
        "area": "Hải Châu",
        "docs": {},
    }
    assert (
        await api_client.post("/api/v1/driver/drivers/me/application", json=body, headers=h)
    ).status_code == 422
    body["national_id"] = "048090012345"
    r = await api_client.post("/api/v1/driver/drivers/me/application", json=body, headers=h)
    assert r.status_code == 400 and "Thiếu ảnh" in r.text


@pytest.mark.api
async def test_khach_moi_phai_dang_ky_va_ma_otp_khong_bi_dot(db, api_client, fake_redis):
    r = await api_client.post("/api/v1/public/auth/request-otp", json={"phone": "0966000099"})
    otp = r.json()["debug_otp"]
    first = await api_client.post(
        "/api/v1/public/auth/verify-otp", json={"phone": "0966000099", "otp": otp}
    )
    assert first.status_code == 400 and first.json()["error"]["code"] == "signup_required"
    ok = await api_client.post(
        "/api/v1/public/auth/verify-otp",
        json={
            "phone": "0966000099",
            "otp": otp,
            "full_name": "Lê Thị Khách",
            "email": "khach@example.com",
            "accept_terms": True,
        },
    )
    assert ok.status_code == 200
    me = (
        await api_client.get(
            "/api/v1/rider/users/me",
            headers={"Authorization": f"Bearer {ok.json()['access_token']}"},
        )
    ).json()
    assert me["email"] == "khach@example.com" and me["terms_accepted"] is True


@pytest.mark.api
async def test_trang_dieu_khoan_va_bao_mat(api_client):
    for doc, title in (("terms", "Điều khoản"), ("privacy", "Chính sách bảo mật")):
        r = await api_client.get(f"/api/v1/public/legal/{doc}")
        assert r.status_code == 200 and title in r.text


async def _at_office(
    db, api_client, *, phone="0903000333", cccd="048090012345", status="appointment"
):
    """Hồ sơ đang ở bước văn phòng, bỏ qua các bước trước."""
    from app.core.security import encrypt_national_id
    from app.domains.onboarding.models import DriverApplication

    user = User(phone=phone, full_name="Ứng Viên", role=UserRole.DRIVER)
    db.add(user)
    await db.flush()
    app = DriverApplication(
        user_id=user.id,
        full_name="Trần Thị Hòa",
        email="a@example.com",
        national_id_enc=encrypt_national_id(cccd),
        national_id_last4=cccd[-4:],
        license_class="B2",
        license_number="480123456789",
        license_years=5,
        area="Hải Châu",
        docs={},
        status=status,
        checklist=dict.fromkeys(onboarding_service.CHECKLIST_REQUIRED, True),
    )
    db.add(app)
    await db.commit()
    return user, app


@pytest.mark.security
async def test_vneid_khong_khop_thi_khong_qua_duoc(db, api_client):
    """Máy chủ so, không phải nhân viên tự tích: gõ lệch số CCCD hay tên là dừng lại."""
    _, app = await _at_office(db, api_client)
    staff = await staff_headers(db, api_client, roles=["super_admin"])
    url = f"/api/v1/ops/driver-applications/{app.id}/vneid"
    good = {**VNEID, "full_name": "TRẦN THỊ HOÀ"}
    for change, word in (
        ({"national_id": "048090012346"}, "số CCCD"),
        ({"full_name": "Trần Thị Hồng"}, "họ tên"),
        ({"license_expires_on": "2020-01-01"}, "hết hạn"),
    ):
        r = await api_client.post(url, json={**good, **change}, headers=staff)
        assert r.status_code == 409 and word in r.text, r.text
    # Chưa quét mã định danh thì ảnh chụp màn hình VNeID cũng qua được.
    r = await api_client.post(url, json={**good, "qr_valid": False}, headers=staff)
    assert r.status_code == 422
    await db.refresh(app)
    assert app.vneid_verified_at is None

    r = await api_client.post(url, json={**good, "license_expires_on": None}, headers=staff)
    assert r.status_code == 200 and r.json()["license_class"] == "C", r.text


@pytest.mark.security
async def test_mot_cccd_khong_mo_duoc_hai_tai_khoan(db, api_client):
    """Tài xế bị khoá đăng ký lại bằng số điện thoại khác với cùng CCCD."""
    await _at_office(db, api_client, phone="0903000444", status="activated")
    _, app = await _at_office(db, api_client)
    staff = await staff_headers(db, api_client, roles=["super_admin"])
    r = await api_client.post(
        f"/api/v1/ops/driver-applications/{app.id}/vneid",
        json={**VNEID, "full_name": "Trần Thị Hòa"},
        headers=staff,
    )
    assert r.status_code == 409 and "tài khoản tài xế khác" in r.text


@pytest.mark.security
async def test_anh_chan_dung_moi_phai_xac_nhan_lai(db, api_client):
    """Xác nhận xong rồi thay ảnh người khác: xác nhận cũ không được dính sang ảnh mới."""
    user, app = await _at_office(db, api_client)
    staff = await staff_headers(db, api_client, roles=["super_admin"])
    base = f"/api/v1/ops/driver-applications/{app.id}"
    review = {"json": {"match": True}, "headers": staff}
    assert (await api_client.post(f"{base}/portrait/review", **review)).status_code == 409
    photo = {"file": ("a.jpg", JPEG, "image/jpeg")}
    await api_client.post(f"{base}/portrait", files=photo, headers=staff)
    done = (await api_client.post(f"{base}/portrait/review", **review)).json()
    assert done["office_portrait_confirmed_at"] and done["missing_steps"] == [
        "Đối chiếu giấy tờ qua VNeID"
    ]
    mine = "/api/v1/driver/drivers/me/office-portrait"
    again = await api_client.post(mine, files=photo, headers=_auth(user))
    assert again.json()["office_portrait"] == "waiting"
    no = await api_client.post(f"{base}/portrait/review", json={"match": False}, headers=staff)
    assert no.json()["office_portrait_url"] is None

    # Chưa tới bước văn phòng thì chưa chụp: ảnh ở nhà không phải ảnh tại văn phòng.
    app.status = "submitted"
    await db.commit()
    assert (await api_client.post(mine, files=photo, headers=_auth(user))).status_code == 409


async def test_ma_cu_khong_kich_hoat_duoc_ho_so_da_sua(db, api_client):
    user, app = await _at_office(db, api_client)
    staff = await staff_headers(db, api_client, roles=["super_admin"])
    app.office_portrait = "private://driver-docs/x/office_portrait-1.jpg"
    app.office_portrait_confirmed_at = app.vneid_verified_at = app.created_at
    await db.commit()
    base = f"/api/v1/ops/driver-applications/{app.id}"
    code = (await api_client.post(f"{base}/issue-code", headers=staff)).json()["code"]
    app.vneid_verified_at = None  # như khi tài xế gửi lại hồ sơ
    await db.commit()
    r = await api_client.post(
        "/api/v1/driver/drivers/me/activate", json={"code": code}, headers=_auth(user)
    )
    assert r.status_code == 409 and "mã mới" in r.text
