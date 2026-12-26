"""Báo lỗi máy chủ qua email: phải tới, không dồn dập, và không lộ dữ liệu người dùng."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.core import alerts
from app.integrations import email as mailer


@pytest.fixture
def hop_thu(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_USER", "may@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "x")
    monkeypatch.setattr(settings, "REDIS_URL", "redis://127.0.0.1:1/0")  # Redis chết
    monkeypatch.setattr(alerts, "_local_seen", {})
    thu: list = []
    monkeypatch.setattr(mailer, "_send", thu.append)
    return thu


def _no(message: str) -> Exception:
    try:
        raise ValueError(message)
    except ValueError as exc:
        return exc


@pytest.mark.security
def test_thu_khong_mang_noi_dung_loi(hop_thu):
    """Lỗi database hay nhắc lại đúng số điện thoại vừa ghi."""
    assert alerts.report_sync(_no("phone=0901234567 đã tồn tại"), "POST /api/v1/trips")
    noi_dung = hop_thu[0].get_content()
    assert "0901234567" not in noi_dung and "0901234567" not in hop_thu[0]["Subject"]
    assert "ValueError" in noi_dung and "POST /api/v1/trips" in noi_dung
    assert hop_thu[0]["To"] == "may@gmail.com"


def test_redis_chet_van_bao_va_cung_mot_loi_chi_gui_mot_thu(hop_thu):
    exc = _no("a")
    ket_qua = [alerts.report_sync(exc, "job nền X") for _ in range(50)]
    assert ket_qua.count(True) == 1 and len(hop_thu) == 1
    assert alerts.report_sync(exc, "job nền Y")  # chỗ khác là lỗi khác


def test_gui_thu_hong_thi_im_lang(hop_thu, monkeypatch):
    def hong(_):
        raise OSError("mất mạng")

    monkeypatch.setattr(mailer, "_send", hong)
    assert alerts.report_sync(_no("a"), "x") is False


def test_chua_cau_hinh_thu_thi_khong_lam_gi(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_USER", "")
    assert alerts.report_sync(_no("a"), "x") is False


async def test_loi_khong_luong_truoc_tra_khuon_chuan_va_bao(monkeypatch):
    """App đọc `error.message`; trả chữ trần thì người dùng thấy màn hình trống không lý do."""
    from app.main import app

    bao: list = []
    monkeypatch.setattr(alerts, "report", lambda exc, where, rid=None: bao.append((where, rid)))

    async def no():
        raise RuntimeError("bí mật 0901234567")

    app.add_api_route("/_test/no/{ma}", no)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t"
        ) as c:
            r = await c.get("/_test/no/0901234567")
    finally:
        app.router.routes.pop()
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error" and "bí mật" not in r.text
    [(where, rid)] = bao
    assert where == "GET /_test/no/{ma}" and rid == r.json()["error"]["details"]["request_id"]
