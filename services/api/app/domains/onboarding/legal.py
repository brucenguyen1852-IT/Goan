from typing import Literal

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.config import settings

router = APIRouter(prefix="/public/legal", tags=["public"])
info_router = APIRouter(prefix="/info", tags=["info"])
UPDATED = "01/2027"

_DOCS = {
    "terms": (
        "Điều khoản sử dụng GoAn",
        [
            (
                "Dịch vụ",
                "GoAn kết nối khách hàng cần người lái hộ xe ô tô với tài xế đối tác đã được GoAn xác minh. Tài xế lái chính xe của khách; GoAn không cung cấp xe.",
            ),
            (
                "Tài khoản",
                "Mỗi số điện thoại một tài khoản. Bạn chịu trách nhiệm giữ an toàn điện thoại và mã OTP. Thông tin đăng ký phải đúng sự thật.",
            ),
            (
                "Đặt chuyến và giá",
                "Giá ước tính hiện trước khi đặt. Giá cuối có thể thay đổi theo quãng đường thực tế, phí chờ quá thời gian miễn phí và phụ phí đã báo trước.",
            ),
            (
                "Bàn giao xe",
                "Trước chuyến, tài xế chụp ảnh tình trạng xe làm biên bản, khách xem được trong app. Khi nhận lại xe, khách kiểm tra xe và báo sự cố trong app trong vòng 24 giờ nếu có điểm chưa đúng.",
            ),
            (
                "Huỷ chuyến",
                "Huỷ sau khi tài xế đã nhận chuyến có thể chịu phí huỷ theo mức hiển thị trong app.",
            ),
            (
                "An toàn",
                "Nút SOS và chia sẻ hành trình có sẵn trong mọi chuyến. Lạm dụng SOS hoặc có hành vi đe doạ sẽ bị khoá tài khoản.",
            ),
            (
                "Tài xế đối tác",
                "Tài xế chỉ nhận chuyến sau khi hoàn tất xác minh tại văn phòng GoAn và ký hợp đồng hợp tác. Tài xế tuân thủ luật giao thông và không sử dụng rượu bia khi làm việc.",
            ),
            (
                "Thẻ quà tặng và gói hội viên",
                "Thẻ quà tặng dùng một lần cho một chuyến có cước từ mệnh giá thẻ trở lên và chuyển được cho người khác. Gói hội viên chỉ dùng cho tài khoản đã mua. Thời hạn và số lượt hiện trước khi mua.",
            ),
            ("Liên hệ", "Tổng đài và mục Hỗ trợ trong app."),
        ],
    ),
    "privacy": (
        "Chính sách bảo mật GoAn",
        [
            (
                "Dữ liệu thu thập",
                "Số điện thoại, họ tên, email (nếu cung cấp), dòng xe, biển số và hạn đăng kiểm (nếu cung cấp, để nhắc hạn), vị trí trong chuyến, lịch sử chuyến. Với tài xế: thêm ảnh và thông tin trên CCCD, GPLX (gồm ngày sinh, giới tính, nơi thường trú), ảnh chân dung, ảnh selfie xác minh trong ca.",
            ),
            (
                "Mục đích",
                "Ghép chuyến, tính giá, đảm bảo an toàn, giải quyết khiếu nại, đối soát thanh toán và tuân thủ pháp luật.",
            ),
            (
                "Bảo vệ",
                "Số CCCD được mã hoá khi lưu. App đọc chữ và mã QR trên giấy tờ ngay trên điện thoại, không gửi ảnh cho bên thứ ba. Ảnh giấy tờ lưu ở vùng riêng, chỉ nhân viên có quyền mới xem qua đường dẫn có thời hạn.",
            ),
            (
                "Cuộc gọi trong app",
                "Gọi giữa khách và tài xế, gọi video giữa nhân viên GoAn và tài xế đang nộp hồ sơ đều nối bằng hệ thống của GoAn, không qua nền tảng khác. GoAn không ghi âm, không ghi hình, chỉ lưu thời điểm và thời lượng cuộc gọi.",
            ),
            (
                "So khuôn mặt tài xế",
                "Selfie trong ca được so với ảnh chân dung ngay trên máy chủ GoAn, không gửi cho bên thứ ba. Khớp thì xoá ngay. Không khớp hoặc máy chưa so được thì nhân viên xem lại; ảnh chỉ được giữ khi đang chờ xem hoặc đã xác nhận có gian lận, tối đa 12 tháng sau khi xử lý.",
            ),
            (
                "Chia sẻ",
                "Tài xế và khách chỉ thấy tên và số điện thoại được che một phần của nhau trong chuyến. Để gửi mã xác minh, GoAn chuyển số điện thoại của bạn và mã đó cho Zalo hoặc nhà cung cấp tin nhắn SMS. GoAn không bán dữ liệu cá nhân.",
            ),
            (
                "Tin ưu đãi",
                "GoAn chỉ gửi tin ưu đãi qua thông báo hoặc email khi bạn tự bật ở mục Nhận ưu đãi trong app, nhiều nhất một tin mỗi tuần. Tắt được bất cứ lúc nào trong app hoặc bằng link cuối mỗi email. GoAn lưu thời điểm và câu chữ bạn đã đồng ý, và biết bạn có mở tin hay không. Hộp thông báo trong app là nơi để bạn tự vào xem nên khách nào cũng có, không cần bật.",
            ),
            (
                "Nói để đặt tài xế",
                "Khi bạn bấm micro để nói nơi muốn đến, điện thoại đổi lời nói thành chữ bằng dịch vụ nhận dạng của máy; tuỳ máy, âm thanh có thể được gửi tới Apple hoặc Google. GoAn không nhận và không lưu âm thanh, chỉ nhận câu chữ để điền sẵn màn đặt và không lưu câu đó.",
            ),
            (
                "Đo lượt xem",
                "GoAn đếm số lần một link quảng bá được mở và số lần bấm tải app, không gắn với người nào. Website không dùng mã theo dõi của Facebook, Google hay bên quảng cáo khác.",
            ),
            (
                "Liên kết ví điện tử",
                "Khi bạn liên kết ZaloPay, GoAn lưu mã uỷ quyền đã mã hoá và số điện thoại ví đã che. GoAn không biết mật khẩu hay số dư ví. Bạn huỷ liên kết được bất cứ lúc nào trong mục Thanh toán.",
            ),
            (
                "Quyền của bạn",
                "Bạn có thể yêu cầu xem, sửa hoặc xoá dữ liệu qua mục Hỗ trợ, hoặc xoá tài khoản ở trang /xoa-tai-khoan mà không cần cài app, trừ dữ liệu pháp luật yêu cầu lưu giữ.",
            ),
        ],
    ),
}


class LegalSection(BaseModel):
    title: str
    body: str


class LegalOut(BaseModel):
    title: str
    updated: str
    sections: list[LegalSection]


class CompanyOut(BaseModel):
    """Trường nào trống là công ty chưa khai trên máy chủ, app bỏ qua dòng đó."""

    name: str
    tax_code: str
    address: str
    email: str
    hotline: str
    driver_app_android_url: str


@info_router.get("/legal/{doc}", response_model=LegalOut)
async def legal_content(doc: Literal["terms", "privacy"]) -> LegalOut:
    """Cùng nội dung với trang web, dạng chữ để app tự trình bày (theo sáng/tối)."""
    title, sections = _DOCS[doc]
    return LegalOut(
        title=title,
        updated=UPDATED,
        sections=[LegalSection(title=h, body=p) for h, p in sections],
    )


@info_router.get("/company", response_model=CompanyOut)
async def company_info() -> CompanyOut:
    return CompanyOut(
        name=settings.COMPANY_NAME,
        tax_code=settings.COMPANY_TAX_CODE,
        address=settings.COMPANY_ADDRESS,
        email=settings.COMPANY_EMAIL,
        hotline=settings.COMPANY_HOTLINE,
        driver_app_android_url=settings.APP_DRIVER_ANDROID_URL,
    )


@router.get("/{doc}", response_class=HTMLResponse, include_in_schema=False)
async def legal_page(doc: str) -> HTMLResponse:
    title, sections = _DOCS.get(doc, _DOCS["terms"])
    body = "".join(f"<h2>{h}</h2><p>{p}</p>" for h, p in sections)
    return HTMLResponse(
        f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>body{{font:16px/1.6 -apple-system,Inter,system-ui,sans-serif;color:#1C1C1C;max-width:680px;margin:0 auto;padding:24px 20px 48px}}
h1{{font-size:24px;margin:8px 0 4px}}h2{{font-size:17px;margin:24px 0 4px}}p{{margin:0;color:#374151}}.m{{color:#6B7280;font-size:14px}}</style></head>
<body><h1>{title}</h1><p class="m">Cập nhật {UPDATED}</p>{body}</body></html>""",
        headers={"Cache-Control": "public, max-age=3600"},
    )
