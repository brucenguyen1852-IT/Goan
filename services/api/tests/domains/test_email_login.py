"""Đăng nhập, đăng ký bằng Gmail (QA-AUTH-20 trở đi)."""

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.core.constants import UserRole
from app.domains.auth.email_login import canonical
from app.domains.users.models import User
from app.integrations import email as mailer
from tests.conftest import create_rider

pytestmark = pytest.mark.security
settings = get_settings()

SIGNUP = {"full_name": "Nguyễn An", "phone": "0912345678", "accept_terms": True}


@pytest.fixture(autouse=True)
def hop_thu(monkeypatch):
    sent: list[tuple[str, str]] = []

    async def fake_send(to: str, code: str) -> None:
        sent.append((to, code))

    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "SMTP_USER", "goan@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "mat-khau-thu")
    monkeypatch.setattr(mailer, "send_code", fake_send)
    return sent


async def _code(client, sent, email="an.nguyen@gmail.com") -> str:
    r = await client.post("/api/v1/public/auth/email/request", json={"email": email})
    assert r.status_code == 200, r.text
    assert r.json()["debug_otp"] is None  # production không bao giờ trả mã ra response
    return sent[-1][1]


async def _verify(client, code, email="an.nguyen@gmail.com", **extra):
    return await client.post(
        "/api/v1/public/auth/email/verify", json={"email": email, "otp": code, **extra}
    )


def _auth(resp) -> dict:
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_gop_cac_cach_viet_cua_mot_hop_thu_gmail():
    """Đỏ khi một hộp thư mở được nhiều tài khoản để lấy ưu đãi khách mới nhiều lần."""
    assert canonical("A.n.Nguyen+goan@GoogleMail.com") == "annguyen@gmail.com"


async def test_dang_ky_bang_gmail_khong_ton_them_ma(api_client, hop_thu, db):
    code = await _code(api_client, hop_thu)
    r = await _verify(api_client, code)
    assert r.json()["error"]["code"] == "signup_required"
    r = await _verify(api_client, code, **SIGNUP)
    assert r.status_code == 200, r.text
    user = (await db.execute(select(User).where(User.phone == "0912345678"))).scalar_one()
    assert user.login_email == "annguyen@gmail.com"
    assert user.phone_verified is False
    # Mã đã dùng thì không đăng nhập lại được.
    assert (await _verify(api_client, code)).status_code == 401
    # Lần sau vào thẳng, viết địa chỉ kiểu nào cũng là một người.
    code = await _code(api_client, hop_thu, "annguyen@gmail.com")
    assert (await _verify(api_client, code, "annguyen@gmail.com")).status_code == 200


async def test_khong_chiem_duoc_tai_khoan_dang_co_bang_cach_khai_so_cua_ho(api_client, hop_thu, db):
    """Đỏ khi khai số điện thoại của người khác lúc đăng ký Gmail mà vào được tài khoản của họ."""
    await create_rider(db, phone="0912345678")
    code = await _code(api_client, hop_thu)
    r = await _verify(api_client, code, **SIGNUP)
    assert r.status_code == 409
    user = (await db.execute(select(User).where(User.phone == "0912345678"))).scalar_one()
    assert user.login_email is None


async def test_do_so_dien_thoai_qua_dang_ky_bi_huy_ma(api_client, hop_thu, db):
    """Đỏ khi một mã Gmail dò được cả danh bạ xem số nào đang dùng GoAn."""
    await create_rider(db, phone="0912345678")
    code = await _code(api_client, hop_thu)
    codes = [(await _verify(api_client, code, **SIGNUP)).status_code for _ in range(6)]
    assert codes[0] == 409
    assert codes[-1] == 401


async def test_email_tu_go_trong_ho_so_khong_dang_nhap_duoc(api_client, hop_thu, db):
    """`users.email` chưa ai kiểm. Đỏ khi ai đó gõ email của mình vào hồ sơ thành chìa khoá đăng nhập."""
    rider = await create_rider(db)
    rider.email = "an.nguyen@gmail.com"
    await db.commit()
    code = await _code(api_client, hop_thu)
    assert (await _verify(api_client, code)).json()["error"]["code"] == "signup_required"


async def test_chu_so_that_khong_bi_dua_vao_tai_khoan_khai_nham_so(api_client, hop_thu, fake_redis):
    code = await _code(api_client, hop_thu)
    await _verify(api_client, code, **SIGNUP)
    await fake_redis.set("otp:0912345678", "654321")
    await api_client.post("/api/v1/public/auth/request-otp", json={"phone": "0912345678"})
    otp = await fake_redis.get("otp:0912345678")
    r = await api_client.post(
        "/api/v1/public/auth/verify-otp", json={"phone": "0912345678", "otp": otp}
    )
    assert r.status_code == 403
    assert "Gmail" in r.json()["error"]["message"]


async def test_xac_minh_so_roi_thi_dang_nhap_bang_so_duoc(api_client, hop_thu, fake_redis):
    code = await _code(api_client, hop_thu)
    head = _auth(await _verify(api_client, code, **SIGNUP))
    # Chưa xác minh số thì không được bỏ Gmail: bỏ là mất lối vào duy nhất.
    assert (
        await api_client.delete("/api/v1/users/me/login-email", headers=head)
    ).status_code == 409
    await api_client.post("/api/v1/public/auth/request-otp", json={"phone": "0912345678"})
    otp = await fake_redis.get("otp:0912345678")
    r = await api_client.post(
        "/api/v1/rider/users/me/verify-phone",
        json={"phone": "0912345678", "otp": otp},
        headers=head,
    )
    assert r.status_code == 200 and r.json()["phone_verified"] is True
    r = await api_client.delete("/api/v1/rider/users/me/login-email", headers=head)
    assert r.status_code == 200 and r.json()["login_email"] is None


async def test_lien_ket_gmail_da_thuoc_nguoi_khac_bi_tu_choi(api_client, hop_thu, db):
    from app.core.security import create_access_token

    code = await _code(api_client, hop_thu)
    await _verify(api_client, code, **SIGNUP)
    other = await create_rider(db, phone="0900000009")
    head = {"Authorization": f"Bearer {create_access_token(str(other.id), 'rider')}"}
    code = await _code(api_client, hop_thu)
    r = await api_client.put(
        "/api/v1/users/me/login-email",
        json={"email": "an.nguyen@gmail.com", "otp": code},
        headers=head,
    )
    assert r.status_code == 409


async def test_sai_ma_nam_lan_thi_ma_bi_huy(api_client, hop_thu):
    code = await _code(api_client, hop_thu)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert (await _verify(api_client, wrong)).status_code == 401
    assert (await _verify(api_client, code, **SIGNUP)).status_code == 401


async def test_khong_dang_ky_duoc_quan_tri_vien_bang_gmail(api_client, hop_thu):
    code = await _code(api_client, hop_thu)
    r = await _verify(api_client, code, role="admin", **SIGNUP)
    assert r.status_code == 403


async def test_mot_gmail_vao_duoc_ca_hai_app_ma_khong_lan_tai_khoan(api_client, hop_thu, db):
    code = await _code(api_client, hop_thu)
    await _verify(api_client, code, **SIGNUP)
    code = await _code(api_client, hop_thu)
    r = await _verify(api_client, code, role="driver", **{**SIGNUP, "phone": "0912345679"})
    assert r.status_code == 200, r.text
    rows = (
        await db.execute(select(User).where(User.login_email == "annguyen@gmail.com"))
    ).scalars()
    assert {u.role for u in rows} == {UserRole.RIDER, UserRole.DRIVER}


async def test_chua_cau_hinh_hop_thu_thi_app_khong_hien_nut(api_client, monkeypatch):
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    r = await api_client.get("/api/v1/public/auth/methods")
    assert r.json() == {"phone": True, "email": False}
    r = await api_client.post("/api/v1/public/auth/email/request", json={"email": "a@gmail.com"})
    assert r.status_code == 400


async def test_het_luot_gui_trong_ngay_thi_dung_truoc_khi_gmail_khoa(api_client, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_MAX_PER_DAY", 1)
    for i, want in enumerate((200, 429)):
        r = await api_client.post(
            "/api/v1/public/auth/email/request", json={"email": f"nguoi{i}@gmail.com"}
        )
        assert r.status_code == want


async def test_ma_va_dia_chi_khong_vao_log(api_client, hop_thu, caplog):
    caplog.set_level("DEBUG")
    code = await _code(api_client, hop_thu)
    await _verify(api_client, "000000" if code != "000000" else "111111")
    ours = " ".join(str(r.__dict__) for r in caplog.records if r.name.startswith("goan"))
    assert "otp_issued" in ours
    assert code not in ours
    assert "an.nguyen" not in ours and "annguyen" not in ours
