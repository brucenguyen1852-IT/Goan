"""Khách xem được mặt tài xế của chuyến mình (yêu cầu 27/12/2026), không ai khác xem được."""

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.config import settings
from app.core.constants import TripStatus
from app.core.security import encrypt_national_id
from app.domains.contracts import content
from app.domains.contracts.models import DriverContractSignature
from app.domains.onboarding import service as onboarding
from app.domains.onboarding.models import DriverApplication
from app.domains.trips import service as trips
from app.integrations import face
from app.integrations.face import LocalFaceMatcher
from tests.conftest import create_driver, create_rider, create_trip

FACES = Path(__file__).parents[1] / "fixtures" / "faces"
pytestmark = pytest.mark.security


@pytest.fixture(autouse=True)
def kho_anh_rieng(tmp_path, monkeypatch):
    monkeypatch.setattr(onboarding, "DOC_ROOT", tmp_path)
    yield
    face.set_face_matcher(None)


async def dung_chuyen(db, *, xac_nhan=True, ky=True, status=TripStatus.IN_PROGRESS):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver, status=status)
    folder = onboarding.DOC_ROOT / str(driver.id)
    folder.mkdir(parents=True)
    (folder / "office_portrait-goc.jpg").write_bytes((FACES / "nguoi_a_goc.jpg").read_bytes())
    db.add(
        DriverApplication(
            user_id=driver.id,
            full_name=driver.full_name,
            email="a@example.test",
            national_id_enc=encrypt_national_id("048090000111"),
            national_id_last4="0111",
            license_class="B2",
            license_number="1",
            license_years=5,
            area="Hải Châu",
            docs={},
            status="activated",
            office_portrait=f"private://driver-docs/{driver.id}/office_portrait-goc.jpg",
            office_portrait_confirmed_at=datetime.now(timezone.utc) if xac_nhan else None,
        )
    )
    if ky:
        db.add(
            DriverContractSignature(
                driver_id=driver.id,
                version=content.current_version(),
                content_sha256=content.content_sha256(),
                signer_name=driver.full_name,
                signed_at=datetime.now(timezone.utc),
            )
        )
    await db.commit()
    return trip, rider, driver


async def test_khach_chi_nhan_anh_nho_khong_nhan_anh_goc(db, api_client):
    """Đỏ khi lộ ảnh gốc: ảnh nét dùng để đối chiếu selfie, chụp lại màn hình là qua mặt được máy."""
    face.set_face_matcher(LocalFaceMatcher())
    trip, rider, _ = await dung_chuyen(db)
    url = (await trips.contact_card(db, trip, rider)).photo_url
    assert url and "/card-" in url
    path = url.removeprefix(settings.PUBLIC_BASE_URL.rstrip("/"))
    r = await api_client.get(path)
    assert r.status_code == 200 and len(r.content) < 40_000
    # Chữ ký chỉ mở đúng tấm nhỏ: đổi tên file sang ảnh gốc là bị chặn.
    assert (await api_client.get(path.replace("/card-", "/"))).status_code == 403


async def test_hoi_lai_thi_url_khong_doi_trong_khung_15_phut(db, monkeypatch):
    """Đỏ khi URL đổi mỗi lần hỏi: ảnh nhấp nháy và tải lại liên tục bằng 4G của khách."""
    trip, rider, _ = await dung_chuyen(db)
    monkeypatch.setattr(onboarding.time, "time", lambda: 1_800_000_100.0)
    first = (await trips.contact_card(db, trip, rider)).photo_url
    monkeypatch.setattr(onboarding.time, "time", lambda: 1_800_000_160.0)
    assert (await trips.contact_card(db, trip, rider)).photo_url == first
    exp = int(re.search(r"e=(\d+)", first or "").group(1))  # type: ignore[union-attr]
    assert exp - 1_800_000_160 >= 900


@pytest.mark.parametrize("thieu", [{"xac_nhan": False}, {"ky": False}])
async def test_chua_xac_nhan_hoac_chua_dong_y_thi_khong_co_anh(db, thieu):
    trip, rider, _ = await dung_chuyen(db, **thieu)
    assert (await trips.contact_card(db, trip, rider)).photo_url is None


async def test_het_han_khieu_nai_thi_an_anh(db):
    trip, rider, _ = await dung_chuyen(db, status=TripStatus.COMPLETED)
    limit = timedelta(hours=settings.DRIVER_PHOTO_HOURS_AFTER_TRIP)
    trip.completed_at = datetime.now(timezone.utc) - limit + timedelta(minutes=5)
    assert (await trips.contact_card(db, trip, rider)).photo_url
    trip.completed_at = datetime.now(timezone.utc) - limit - timedelta(minutes=5)
    assert (await trips.contact_card(db, trip, rider)).photo_url is None


async def test_tai_xe_khong_nhan_anh_cua_khach(db):
    trip, _, driver = await dung_chuyen(db)
    assert (await trips.contact_card(db, trip, driver)).photo_url is None


async def test_anh_khong_thay_mat_thi_app_ve_chu_tat(db):
    """Cắt hỏng không được làm hỏng cả thẻ liên hệ: khách vẫn phải gọi được tài xế."""
    face.set_face_matcher(LocalFaceMatcher())
    trip, rider, driver = await dung_chuyen(db)
    (onboarding.DOC_ROOT / str(driver.id) / "office_portrait-goc.jpg").write_bytes(b"hong")
    card = await trips.contact_card(db, trip, rider)
    assert card.photo_url is None and card.phone == driver.phone
    assert not list((onboarding.DOC_ROOT / str(driver.id)).glob("card-*"))
