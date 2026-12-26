"""Ngân hàng nhận chuyển khoản nhanh Napas 247 và chuỗi mã VietQR.

Mã VietQR là chuỗi văn bản theo chuẩn EMVCo, tự dựng được: không phải gửi số tài khoản và tên tài xế
sang trang tạo ảnh của bên thứ ba, và không mất mã khi trang đó hỏng.
"""

import io
from decimal import Decimal

import segno

# BIN -> tên hiển thị, xếp theo mức phổ biến. Nguồn: danh sách công khai của VietQR.
BANKS: dict[str, str] = {
    "970436": "Vietcombank",
    "970422": "MB Bank",
    "970407": "Techcombank",
    "970415": "VietinBank",
    "970418": "BIDV",
    "970405": "Agribank",
    "970416": "ACB",
    "970432": "VPBank",
    "970423": "TPBank",
    "970403": "Sacombank",
    "970437": "HDBank",
    "970441": "VIB",
    "970443": "SHB",
    "970448": "OCB",
    "970426": "MSB",
    "970431": "Eximbank",
    "970440": "SeABank",
    "970449": "LPBank",
    "970428": "Nam A Bank",
    "970409": "Bac A Bank",
    "970425": "ABBANK",
    "970412": "PVcomBank",
    "970454": "Ngân hàng Bản Việt",
    "970429": "SCB",
    "970419": "NCB",
    "970427": "VietABank",
    "970433": "VietBank",
    "970438": "BaoViet Bank",
    "970452": "KienlongBank",
    "970430": "PGBank",
    "970400": "Saigonbank",
    "970446": "Co-opBank",
    "970414": "MBV",
    "970424": "Shinhan Bank",
    "970457": "Woori Bank",
    "422589": "CIMB",
    "546034": "CAKE",
    "546035": "Ubank",
    "963388": "Timo",
}


def _field(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def crc16(data: str) -> str:
    """CRC-16/CCITT-FALSE, đúng thuật toán chuẩn EMVCo yêu cầu."""
    crc = 0xFFFF
    for byte in data.encode("ascii"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def vietqr_payload(bank_bin: str, account_no: str, amount: Decimal, note: str) -> str:
    beneficiary = _field("00", bank_bin) + _field("01", account_no)
    account = _field("00", "A000000727") + _field("01", beneficiary) + _field("02", "QRIBFTTA")
    body = (
        _field("00", "01")
        + _field("01", "12")  # mã dùng một lần, có sẵn số tiền
        + _field("38", account)
        + _field("53", "704")
        + _field("54", str(int(amount)))
        + _field("58", "VN")
        + _field("62", _field("08", note))
        + "6304"
    )
    return body + crc16(body)


def qr_png_data_uri(text: str) -> str:
    return segno.make(text, error="m", micro=False).png_data_uri(scale=8, border=3)


def qr_svg(text: str, *, scale: int = 8) -> str:
    out = io.BytesIO()
    segno.make(text, error="q", micro=False).save(
        out, kind="svg", scale=scale, border=2, xmldecl=False, svgns=True, omitsize=True
    )
    return out.getvalue().decode()
