"""Lỗi nhập liệu trả về theo đúng khuôn chung và đọc được bằng tiếng Việt."""

import pytest

pytestmark = pytest.mark.api


async def test_thieu_truong_thi_bao_tieng_viet_va_khong_chep_lai_noi_dung(api_client):
    """Đỏ khi người dùng lại thấy "Field required", hoặc phản hồi chép lại thứ họ vừa gõ."""
    res = await api_client.post("/api/v1/auth/verify-otp", json={"phone": "0912345678"})
    assert res.status_code == 422
    body = res.json()
    assert body["error"]["code"] == "validation_error"
    assert "kiểm tra lại" in body["error"]["message"]
    assert "0912345678" not in res.text


async def test_cau_bao_loi_tu_viet_thi_giu_nguyen(api_client):
    """Validator của mình đã nói rõ sai ở đâu thì đừng thay bằng câu chung chung."""
    res = await api_client.post("/api/v1/auth/request-otp", json={"phone": "123"})
    assert res.status_code == 422
    message = res.json()["error"]["message"]
    assert not message.startswith("Value error") and "điện thoại" in message.lower()
