"""Nội dung hợp đồng hợp tác lái hộ — BẢN MẪU, cần luật sư rà trước khi dùng chính thức.

Đổi nội dung thì PHẢI tăng `settings.DRIVER_CONTRACT_VERSION`: chữ ký gắn với đúng phiên bản và
mã băm nội dung lúc ký, tài xế cũ sẽ được yêu cầu ký lại bản mới trước khi nhận chuyến tiếp.
"""

import hashlib

from app.config import settings

TITLE = "Hợp đồng hợp tác cung cấp dịch vụ lái hộ"

SECTIONS: list[tuple[str, str]] = [
    (
        "1. Các bên",
        "Bên A: Nền tảng GoAn (đơn vị vận hành ứng dụng). Bên B: Tài xế đăng ký hợp tác, thông tin "
        "theo hồ sơ eKYC đã nộp trong ứng dụng. Hai bên hợp tác theo hình thức đối tác độc lập, "
        "không phát sinh quan hệ lao động.",
    ),
    (
        "2. Phạm vi",
        "Bên B nhận chuyến qua ứng dụng và lái xe của khách đưa khách cùng xe về điểm đến, hoặc nhận "
        "xe đưa đi đăng kiểm, bảo dưỡng, rửa, sạc rồi trả lại đúng chỗ đã nhận. Khi giữ xe không có "
        "khách đi cùng, Bên B không dùng xe vào việc khác, không giao xe cho người khác lái (trừ nhân "
        "viên nơi làm dịch vụ) và không phải ứng tiền trả thay khách. Chuyến "
        "chỉ bắt đầu khi khách quét đúng mã QR trên ứng dụng của Bên B; không có mã QR thì không "
        "tính cước và không được bảo hiểm chuyến.",
    ),
    (
        "3. Thu nhập và phí",
        f"Bên B nhận {int(settings.DRIVER_FARE_SHARE * 100)}% cước chuyến cộng 100% phụ thu đón xa và phí chờ. Nền tảng giữ phần còn lại, đã gồm "
        "bảo hiểm chuyến và phí cổng thanh toán. Tiền vào số dư chờ, chuyển sang khả dụng sau 24 "
        "giờ. Thưởng chương trình do nền tảng chi riêng, không trừ vào cước của khách.",
    ),
    (
        "4. Ký quỹ",
        "Bên B không phải nộp trước. Mỗi chuyến tự trích 15% phần thu nhập cho tới khi đủ "
        "3.000.000đ. Ký quỹ là tài sản của Bên B, chỉ dùng để bù thiệt hại hoặc khoản phạt đã được "
        "xác nhận, và được hoàn sau 45 ngày kể từ khi ngưng hợp tác.",
    ),
    (
        "5. Nghĩa vụ của tài xế",
        "Không sử dụng rượu bia, chất kích thích trước và trong khi làm việc. Có giấy phép lái xe "
        "phù hợp còn hiệu lực. Giữ gìn xe và tài sản của khách. Không thu của khách khoản nào ngoài "
        "số tiền ứng dụng báo. Không rủ khách, quán hoặc gara gặp qua GoAn huỷ chuyến hay đặt riêng "
        "ngoài ứng dụng; khách quen thì mời họ bấm gọi lại Bên B ngay trong ứng dụng. Đồng ý chụp ảnh chân dung ngẫu nhiên để xác minh đúng người đang làm việc.",
    ),
    (
        "6. Vi phạm và xử lý",
        "Vi phạm được ghi nhận kèm bằng chứng (lộ trình GPS, ảnh, tin nhắn, báo cáo của khách). "
        "Tuỳ mức độ: cảnh cáo, phạt trừ vào ký quỹ, hoặc khoá tài khoản; đủ 3 lần vi phạm đã xác "
        "nhận thì khoá. Kéo khách hoặc quán đi riêng đã xác nhận thì còn mất quyền được mời trước ở "
        f"nơi Bên B đưa mã QR trong {settings.PRIVATE_DEAL_SIDELINE_DAYS} ngày. Mọi quyết định phạt tiền do hai người khác nhau đề xuất và duyệt. Bên B "
        "được khiếu nại từng quyết định ngay trong ứng dụng.",
    ),
    (
        "7. Dữ liệu cá nhân",
        "Giấy tờ tuỳ thân được mã hoá và chỉ nhân sự có thẩm quyền được xem, mỗi lần xem đều được "
        "ghi nhật ký. Tên, ảnh chân dung thu nhỏ, số chuyến và điểm đánh giá của Bên B được cho khách của "
        "chuyến xem để nhận đúng người; ảnh ẩn đi sau khi chuyến kết thúc "
        f"{settings.DRIVER_PHOTO_HOURS_AFTER_TRIP} giờ. Vị trí của Bên B chỉ được thu thập khi đang bật nhận chuyến hoặc trong chuyến.",
    ),
    (
        "8. Chấm dứt",
        "Mỗi bên được chấm dứt hợp tác bất kỳ lúc nào bằng thông báo trong ứng dụng. Các chuyến "
        "đang chạy phải được hoàn tất; số dư và ký quỹ được thanh toán theo Điều 3 và Điều 4.",
    ),
    (
        "9. Hiệu lực",
        "Hợp đồng có hiệu lực khi Bên B ký điện tử trong ứng dụng. Chữ ký điện tử gồm họ tên, thời "
        "điểm ký, thiết bị và địa chỉ mạng, có giá trị như bản ký tay theo pháp luật về giao dịch "
        "điện tử.",
    ),
]


def current_version() -> str:
    return settings.DRIVER_CONTRACT_VERSION


def content_sha256() -> str:
    """Mã băm của đúng nội dung tài xế đã đọc — để sau này chứng minh được họ đã ký bản nào."""
    raw = current_version() + "\n" + TITLE + "\n" + "\n".join(f"{h}\n{b}" for h, b in SECTIONS)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
