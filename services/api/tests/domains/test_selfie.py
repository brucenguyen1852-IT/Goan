"""Selfie xác minh trong ca (PRD-FRD-05): so mặt thật, gọi đúng lúc, và không tự khoá ai."""

import io
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi import UploadFile
from sqlalchemy import select
from starlette.datastructures import Headers

from app.config import settings
from app.core.constants import FraudReviewStatus, OnlineStatus, UserStatus
from app.core.exceptions import ConflictError, SelfieRequiredError
from app.domains.fraud import selfie
from app.domains.fraud.models import FraudIncident, FraudReviewQueue
from app.domains.onboarding import service as onboarding
from app.domains.users import service as users_service
from app.integrations import face
from app.integrations.face import FaceResult, LocalFaceMatcher, MockFaceMatcher
from tests.conftest import create_driver
from tests.domains.test_iam import staff_headers
from tests.fakes import FakeRedis

FACES = Path(__file__).parents[1] / "fixtures" / "faces"
JPG = (FACES / "nguoi_a_selfie.jpg").read_bytes()
KHOP = FaceResult(score=0.61)
LECH = FaceResult(score=0.12)


@pytest.fixture(autouse=True)
def kho_anh_rieng(tmp_path, monkeypatch):
    monkeypatch.setattr(onboarding, "DOC_ROOT", tmp_path)
    yield tmp_path
    face.set_face_matcher(None)


def may_cham(result: FaceResult) -> None:
    face.set_face_matcher(MockFaceMatcher(result))


def anh() -> UploadFile:
    return UploadFile(
        io.BytesIO(JPG), filename="s.jpg", headers=Headers({"content-type": "image/jpeg"})
    )


async def tai_xe(db, *, co_anh_goc: bool = True, goi: bool = True, **kw):
    user, profile = await create_driver(db, **kw)
    if co_anh_goc:
        folder = onboarding.DOC_ROOT / str(user.id)
        folder.mkdir(parents=True)
        (folder / "goc.jpg").write_bytes((FACES / "nguoi_a_goc.jpg").read_bytes())
        profile.ekyc_selfie_reference_url = f"private://driver-docs/{user.id}/goc.jpg"
    if goi:
        profile.selfie_requested_at = datetime.now(timezone.utc)
    await db.commit()
    return user, profile


def selfie_con_tren_dia(user) -> list[Path]:
    return list((onboarding.DOC_ROOT / str(user.id)).glob("selfie-check-*"))


async def hang_cho(db) -> list[FraudReviewQueue]:
    return list((await db.execute(select(FraudReviewQueue))).scalars().all())


# --- Bộ chấm thật -------------------------------------------------------------------


async def test_may_that_nhan_ra_dung_nguoi_va_tu_choi_nguoi_khac():
    """Đỏ khi mất file mô hình, thiếu OpenCV hoặc ngưỡng bị chỉnh tới mức ai cũng qua."""
    may = LocalFaceMatcher()
    dung = await may.compare(FACES / "nguoi_a_goc.jpg", FACES / "nguoi_a_selfie.jpg")
    sai = await may.compare(FACES / "nguoi_a_goc.jpg", FACES / "nguoi_b.jpg")
    assert dung.score is not None and dung.score > settings.FACE_MATCH_THRESHOLD + 0.1
    assert sai.score is not None and sai.score < settings.FACE_MATCH_THRESHOLD - 0.1


async def test_may_that_noi_ro_anh_nao_hong(tmp_path):
    may = LocalFaceMatcher()
    hong = tmp_path / "hong.jpg"
    hong.write_bytes(b"\xff\xd8\xff" + b"0" * 4000)
    goc = FACES / "nguoi_a_goc.jpg"
    assert await may.compare(goc, hong) == FaceResult(problem="unreadable", on="selfie")
    assert (await may.compare(hong, goc)).on == "reference"
    assert await may.check(FACES / "hai_nguoi.jpg") == "many_faces"
    assert await may.check(goc) is None


async def test_bo_cham_sap_thi_khong_thanh_khop(monkeypatch, tmp_path):
    """Lỗi hạ tầng mà ra "đạt" là lớp kiểm tra biến mất trong im lặng."""
    monkeypatch.setattr(face, "WORKER", tmp_path / "khong_co.py")
    r = await LocalFaceMatcher().compare(FACES / "nguoi_b.jpg", FACES / "nguoi_b.jpg")
    assert r.score is None and r.problem == face.UNAVAILABLE


# --- Kết quả chấm -------------------------------------------------------------------


async def test_khop_thi_hen_lan_sau_va_xoa_anh(db):
    user, profile = await tai_xe(db)
    may_cham(KHOP)
    out = await selfie.submit(db, FakeRedis(), profile, anh())
    assert out.status == "passed"
    assert profile.selfie_requested_at is None and profile.next_selfie_check_at is not None
    assert selfie_con_tren_dia(user) == []
    assert await hang_cho(db) == []


@pytest.mark.security
async def test_lech_du_so_lan_thi_dung_ca_cho_nguoi_xem_chu_khong_khoa(db):
    """Ảnh nhoè cũng tụt điểm: tự khoá là khoá nhầm người thật."""
    user, profile = await tai_xe(db, escrow_balance=Decimal("2000000"))
    may_cham(LECH)
    redis = FakeRedis()
    con_lai = []
    for _ in range(settings.SELFIE_MAX_ATTEMPTS):
        out = await selfie.submit(db, redis, profile, anh())
        con_lai.append((out.status, out.attempts_left))
    assert con_lai == [("retry", 2), ("retry", 1), ("review", None)]
    assert user.status is UserStatus.ACTIVE and profile.fraud_strikes == 0
    assert profile.online_status is OnlineStatus.OFFLINE
    [muc] = await hang_cho(db)
    assert muc.details["hold_payout"] is True and muc.details["match_score"] == 0.12
    assert len(selfie_con_tren_dia(user)) == 1  # chỉ giữ tấm cuối cho người xem
    with pytest.raises(ConflictError, match="đang xem lại"):
        await users_service.go_online(db, redis, profile, 16.06, 108.22)
    with pytest.raises(ConflictError):
        await selfie.submit(db, redis, profile, anh())


async def test_anh_khong_ro_mat_khong_tinh_la_mot_lan_lech(db):
    user, profile = await tai_xe(db)
    may_cham(FaceResult(problem="no_face", on="selfie"))
    for _ in range(5):
        out = await selfie.submit(db, FakeRedis(), profile, anh())
        assert (out.status, out.reason) == ("retry", "no_face")
    assert profile.selfie_attempts == 0 and profile.selfie_requested_at is not None
    assert selfie_con_tren_dia(user) == []


@pytest.mark.security
@pytest.mark.parametrize(
    ("co_goc", "ket_qua"),
    [
        (False, KHOP),
        (True, FaceResult(problem=face.UNAVAILABLE)),
        (True, FaceResult(problem="no_face", on="reference")),
    ],
)
async def test_may_khong_cham_duoc_thi_van_phai_co_nguoi_xem(db, co_goc, ket_qua):
    """Lỗi phía GoAn không được chặn tài xế, cũng không được lặng lẽ coi là đạt."""
    user, profile = await tai_xe(db, co_anh_goc=co_goc)
    may_cham(ket_qua)
    for lan in (1, 2):
        profile.selfie_requested_at = datetime.now(timezone.utc)
        out = await selfie.submit(db, FakeRedis(), profile, anh())
        assert out.status == "manual"
        [muc] = await hang_cho(db)
        assert muc.details["occurrences"] == lan and muc.details["hold_payout"] is False
    assert profile.online_status is OnlineStatus.ONLINE
    assert len(selfie_con_tren_dia(user)) == 1


@pytest.mark.security
async def test_anh_goc_tro_sang_thu_muc_nguoi_khac_thi_khong_dung(db):
    """Khai ảnh của người khác làm ảnh gốc là vượt được mọi lần kiểm tra."""
    khac, _ = await tai_xe(db)
    user, profile = await tai_xe(db, phone="0900000009", co_anh_goc=False)
    may_cham(KHOP)
    for ref in (
        f"private://driver-docs/{khac.id}/goc.jpg",
        f"private://driver-docs/{user.id}/../{khac.id}/goc.jpg",
    ):
        profile.ekyc_selfie_reference_url = ref
        profile.selfie_requested_at = datetime.now(timezone.utc)
        assert (await selfie.submit(db, FakeRedis(), profile, anh())).status == "manual"


async def test_chua_toi_luot_thi_khong_nhan_anh(db):
    _, profile = await tai_xe(db, goi=False)
    with pytest.raises(ConflictError, match="chưa tới lượt"):
        await selfie.submit(db, FakeRedis(), profile, anh())


# --- Gọi đúng lúc -------------------------------------------------------------------


async def test_toi_gio_thi_goi_mot_lan_qua_han_thi_tat_ca(db):
    _, profile = await tai_xe(db, goi=False)
    redis = FakeRedis()
    profile.next_selfie_check_at = datetime.now(timezone.utc) + timedelta(minutes=5)
    await db.commit()
    assert await selfie.sweep(db, redis) == 0

    profile.next_selfie_check_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db.commit()
    assert await selfie.sweep(db, redis) == 1
    assert profile.selfie_requested_at is not None
    assert await selfie.sweep(db, redis) == 0  # chưa hết hạn: không gọi dồn

    profile.selfie_requested_at -= timedelta(minutes=settings.SELFIE_RESPONSE_MINUTES + 1)
    await db.commit()
    assert await selfie.sweep(db, redis) == 1
    assert profile.online_status is OnlineStatus.OFFLINE
    with pytest.raises(SelfieRequiredError):
        await users_service.go_online(db, redis, profile, 16.06, 108.22)


@pytest.mark.security
async def test_dang_cho_khach_thi_khong_goi_selfie(db):
    """Tài xế đang cầm lái: không gọi, và tính giờ lại sau khi trả khách."""
    _, profile = await tai_xe(db)
    profile.online_status = OnlineStatus.ON_TRIP
    profile.selfie_requested_at -= timedelta(hours=1)
    profile.next_selfie_check_at = datetime.now(timezone.utc) - timedelta(hours=1)
    await db.commit()
    assert await selfie.sweep(db, FakeRedis()) == 0
    assert profile.online_status is OnlineStatus.ON_TRIP and profile.selfie_requested_at is None

    profile.online_status = OnlineStatus.ONLINE
    await db.commit()
    assert await selfie.sweep(db, FakeRedis()) == 1
    assert profile.online_status is OnlineStatus.ONLINE  # được đủ thời gian để chụp


@pytest.mark.security
async def test_lech_giua_chuyen_thi_tat_ca_ngay_khi_tra_khach_xong(db):
    _, profile = await tai_xe(db)
    profile.online_status = OnlineStatus.ON_TRIP
    profile.selfie_attempts = settings.SELFIE_MAX_ATTEMPTS - 1
    await db.commit()
    may_cham(LECH)
    assert (await selfie.submit(db, FakeRedis(), profile, anh())).status == "review"
    assert profile.online_status is OnlineStatus.ON_TRIP  # không bỏ khách giữa đường
    profile.online_status = OnlineStatus.ONLINE
    await db.commit()
    await selfie.sweep(db, FakeRedis())
    assert profile.online_status is OnlineStatus.OFFLINE


@pytest.mark.security
async def test_tat_roi_bat_lai_khong_ne_duoc_selfie(db):
    _, profile = await tai_xe(db, goi=False, online=False)
    redis = FakeRedis()
    moc = datetime.now(timezone.utc) - timedelta(hours=8)
    profile.next_selfie_check_at = moc
    await db.commit()
    await users_service.go_online(db, redis, profile, 16.06, 108.22)
    assert selfie.is_due(profile)


# --- API và Console -----------------------------------------------------------------


async def _vu_dang_cho(db):
    user, profile = await tai_xe(db, escrow_balance=Decimal("2000000"))
    profile.selfie_attempts = settings.SELFIE_MAX_ATTEMPTS - 1
    await db.commit()
    may_cham(LECH)
    await selfie.submit(db, FakeRedis(), profile, anh())
    [muc] = await hang_cho(db)
    return user, profile, muc


@pytest.mark.security
async def test_nhan_vien_thay_hai_anh_va_bo_qua_thi_chay_lai_duoc(db, api_client):
    user, profile, muc = await _vu_dang_cho(db)
    h = await staff_headers(db, api_client, roles=["risk_analyst"])
    [dong] = (await api_client.get("/api/v1/ops/risk/queue", headers=h)).json()
    assert [p["label"] for p in dong["photos"]] == ["Ảnh gốc tại văn phòng", "Selfie vừa chụp"]
    assert not {"selfie", "reference"} & set(dong["evidence"])
    for p in dong["photos"]:
        path = p["url"].split("/api/v1", 1)[1]
        assert (await api_client.get(f"/api/v1{path}")).status_code == 200
        assert (await api_client.get(f"/api/v1{path[:-3]}abc")).status_code == 403

    quan_ly = await staff_headers(db, api_client, roles=["super_admin"], email="b@goan.vn")
    r = await api_client.post(
        f"/api/v1/ops/risk/queue/{muc.id}/decide",
        json={"confirmed": False, "note": "Đúng người, ảnh bị nhoè"},
        headers=quan_ly,
    )
    assert r.status_code == 200, r.text
    assert r.json()["photos"] == [] and selfie_con_tren_dia(user) == []
    await db.refresh(profile)
    assert user.status is UserStatus.ACTIVE
    assert await users_service.go_online(db, FakeRedis(), profile, 16.06, 108.22)


@pytest.mark.security
@pytest.mark.money
async def test_xac_nhan_trao_nguoi_thi_khoa_ngay_va_giu_ky_quy(db, api_client):
    user, profile, muc = await _vu_dang_cho(db)
    h = await staff_headers(db, api_client, roles=["super_admin"])
    r = await api_client.post(
        f"/api/v1/ops/risk/queue/{muc.id}/decide",
        json={"confirmed": True, "note": "Hai người khác nhau"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    await db.refresh(user)
    await db.refresh(profile)
    assert user.status is UserStatus.BANNED
    assert profile.escrow_balance == Decimal("2000000")
    assert (await db.execute(select(FraudIncident))).scalar_one().severity.value == "account_locked"
    assert len(selfie_con_tren_dia(user)) == 1  # bằng chứng còn đó khi khiếu nại

    assert await selfie.purge_evidence(db) == 0
    await db.refresh(muc)
    muc.reviewed_at = datetime.now(timezone.utc) - timedelta(days=settings.SELFIE_EVIDENCE_DAYS + 1)
    await db.commit()
    assert await selfie.purge_evidence(db) == 1
    assert selfie_con_tren_dia(user) == [] and muc.status is FraudReviewStatus.CONFIRMED


@pytest.mark.api
async def test_api_chi_nhan_anh_va_khong_lo_diem(db, api_client):
    """Trả điểm về máy là cho người thử ảnh giả một cái thước đo."""
    from app.core.security import create_access_token

    user, _ = await tai_xe(db)
    h = {"Authorization": f"Bearer {create_access_token(str(user.id), 'driver')}"}
    may_cham(LECH)
    me = await api_client.get("/api/v1/driver/drivers/me", headers=h)
    assert me.json()["selfie_required"] is True
    url = "/api/v1/driver/drivers/me/selfie-check"
    assert (await api_client.post(url, json={"selfie_url": "x"}, headers=h)).status_code == 422
    html = {"file": ("s.jpg", b"<html>" * 400, "image/jpeg")}
    assert (await api_client.post(url, files=html, headers=h)).status_code == 400
    r = await api_client.post(url, files={"file": ("s.jpg", JPG, "image/jpeg")}, headers=h)
    assert r.json() == {"status": "retry", "reason": "mismatch", "attempts_left": 2}


async def test_chan_dung_van_phong_khong_ro_mat_thi_chup_lai(db):
    """Ảnh gốc hỏng mà lọt qua thì mọi lần selfie sau đều phải chấm tay."""
    from types import SimpleNamespace

    from app.core.exceptions import AppError

    uid = uuid.uuid4()
    app = SimpleNamespace(user_id=uid, status="appointment", office_portrait=None)
    face.set_face_matcher(MockFaceMatcher(problem="many_faces"))
    with pytest.raises(AppError, match="hơn một người"):
        await onboarding.set_portrait(db, app, anh())  # type: ignore[arg-type]
    assert app.office_portrait is None
    assert list((onboarding.DOC_ROOT / str(uid)).iterdir()) == []
