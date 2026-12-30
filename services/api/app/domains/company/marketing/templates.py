import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import TimeBand
from app.core.exceptions import AppError
from app.domains.company.marketing.base import VIETNAM, link_url, now
from app.domains.company.models import MarketingLink
from app.domains.pricing import service as pricing
from app.domains.site.parts import dong, number

SLOT = re.compile(r"\{[^{}\s]{1,30}\}")
VOUCHER = "{ma}"
SLOTS = {
    "{link}": "Link đếm lượt mở của bài này",
    VOUCHER: "Mã voucher gắn với bài",
    "{gia_ngay_5km}": "Giá lái hộ 5 km ban ngày",
    "{gia_dem_5km}": "Giá lái hộ 5 km ban đêm",
    "{gia_dem_10km}": "Giá lái hộ 10 km ban đêm",
    "{gia_di_viec}": "Giá đưa xe đi việc",
    "{km_di_viec}": "Số km đã gồm khi đưa xe đi việc",
    "{phut_cho}": "Số phút chờ miễn phí",
    "{phi_cho}": "Phí chờ mỗi phút",
    "{km_phu_thu}": "Tài xế ở xa hơn số km này thì cộng phụ thu",
    "{phu_thu}": "Phụ thu khi tài xế ở xa",
}


@dataclass(frozen=True)
class Template:
    key: str
    channel: str
    title: str
    body: str
    note: str
    headline: str
    page: str = "/gioi-thieu"
    voucher: bool = False


FACEBOOK, TIKTOK, GOOGLE = "facebook", "tiktok", "google"
TEMPLATES = (
    Template(
        "chuyen-ve-nha",
        FACEBOOK,
        "Một chuyến về nhà diễn ra thế nào",
        "Tối nay không muốn lái, mà để xe lại thì sáng mai mất thêm một chuyến quay lại lấy.\n\n"
        "Với GoAn, tài xế tới tận nơi và lái chính xe của bạn:\n"
        "1. Mở app, bấm Đưa tôi về nhà, xem giá trước.\n"
        "2. Tài xế tới, bạn thấy họ trên bản đồ.\n"
        "3. Quét mã đúng người, đúng xe rồi mới giao chìa khoá.\n"
        "4. Về tới nhà mới trả tiền.\n\n"
        "Tải app: {link}",
        "Dùng ảnh Cầu Rồng ban đêm hoặc ảnh tài xế thật đứng cạnh xe khách, đã xin phép người trong ảnh.",
        "Bạn và xe cùng về nhà",
    ),
    Template(
        "tuan-1-tiktok",
        TIKTOK,
        "Theo chân một chuyến về nhà",
        "Gọi người tới lái chính xe mình về, lần đầu thử xem sao. App GoAn, lái hộ ở Đà Nẵng.\n"
        "#laiho #danang #goan",
        "Quay dọc, 25 đến 35 giây. 1) Bấm Đưa tôi về nhà, cận màn hình giá. 2) Tài xế tới, quét mã. "
        "3) Ngồi ghế sau nhìn đường qua Cầu Rồng. 4) Xe vào đúng cổng nhà. Câu mở đầu nói ngay giây đầu: "
        "“Tối nay mình không lái, mà xe vẫn về tới nhà”. Không quay cảnh uống, không quay biển số người khác.",
        "Tối nay để GoAn lái",
    ),
    Template(
        "biet-gia-truoc",
        FACEBOOK,
        "Biết giá trước khi gọi",
        "Lái hộ 5 km ban đêm ở Đà Nẵng khoảng {gia_dem_5km}, 10 km khoảng {gia_dem_10km}. "
        "Đó là tiền cho cả bạn lẫn xe cùng về.\n\n"
        "Giá hiện trong app trước khi bạn đặt. Tài xế chờ {phut_cho} phút đầu không tính tiền, "
        "đường về của tài xế bạn không phải trả. Chỉ khi tài xế phải đi xa hơn {km_phu_thu} km để đón "
        "thì cộng {phu_thu}.\n\n"
        "Xem giá chuyến của bạn: {link}",
        "Giá trong bài tự lấy theo bảng giá đang chạy lúc đăng. Đừng gõ số tiền lên ảnh, đổi giá là ảnh sai.",
        "Xem giá trước, đặt sau",
        page="/bang-gia",
    ),
    Template(
        "di-dang-kiem",
        FACEBOOK,
        "Bận thì để tài xế đưa xe đi đăng kiểm",
        "Xe sắp hết hạn đăng kiểm mà cả tuần kín lịch?\n\n"
        "Tài xế GoAn tới lấy xe, đưa đi đăng kiểm, bảo dưỡng hay rửa xe rồi trả về tận chỗ. "
        "Từ {gia_di_viec} cho {km_di_viec} km đầu. Phí của trạm, của gara bạn trả riêng cho họ.\n\n"
        "Xem cách làm: {link}",
        "Ảnh nên chụp ở cổng trạm đăng kiểm hoặc gara, ban ngày, không lộ biển số.",
        "Xe đi đăng kiểm, bạn cứ đi làm",
        page="/dich-vu/dua-xe-di-viec",
    ),
    Template(
        "truoc-khi-cam-lai",
        TIKTOK,
        "Trước khi xe lăn bánh",
        "Giao xe cho người lạ thì ai cũng lo. Đây là những việc diễn ra trước khi xe GoAn lăn bánh.\n"
        "#laiho #danang #goan",
        "Quay dọc, 20 đến 30 giây. 1) Cận màn hình tên và ảnh tài xế trong app. 2) Tài xế chụp bốn "
        "góc xe. 3) Tài xế đưa mã, khách quét. 4) Khách gửi link theo dõi chuyến cho người nhà. "
        "Mỗi cảnh một dòng chữ ngắn.",
        "Bốn việc trước khi xe lăn bánh",
        page="/an-toan",
    ),
    Template(
        "google-lai-ho",
        GOOGLE,
        "Lái hộ tại Đà Nẵng",
        "GoAn là dịch vụ lái hộ ở Đà Nẵng: tài xế tới tận nơi, lái chính xe của bạn và đưa cả bạn lẫn xe về nhà. "
        "Xem giá trước trong app, theo dõi chuyến trên bản đồ, về tới nơi mới trả tiền. "
        "Lái hộ 5 km ban đêm khoảng {gia_dem_5km}.",
        "Bài trên Google không để số điện thoại trong nội dung. Chọn nút Tìm hiểu thêm rồi dán link của bài.",
        "Lái hộ tại Đà Nẵng",
    ),
    Template(
        "dat-cho-bo-me",
        FACEBOOK,
        "Gọi tài xế cho bố mẹ từ xa",
        "Bố đi tiệc ở Hải Châu, bạn đang ở Sài Gòn. Bạn vẫn gọi được tài xế cho bố.\n\n"
        "Đặt trên máy bạn, điền tên và số của bố. Bố không cần cài app, chỉ đọc mã 4 số cho tài xế. "
        "Bạn xem xe chạy tới đâu trên bản đồ, tới nhà thì app báo.\n\n"
        "Cách đặt hộ: {link}",
        "Ảnh hai thế hệ cạnh chiếc xe, hoặc màn hình đặt hộ trong app.",
        "Ở xa vẫn đưa bố mẹ về được",
        page="/dich-vu/dat-ho",
    ),
    Template(
        "nam-km-het-bao-nhieu",
        TIKTOK,
        "5 km hết bao nhiêu",
        "Đố bạn: gọi người lái xe mình về nhà 5 km ban đêm hết bao nhiêu? "
        "Đáp án khoảng {gia_dem_5km}, cho cả người lẫn xe.\n#laiho #danang #goan",
        "Quay dọc, 15 đến 25 giây. Hỏi 3 người ngoài phố đoán giá, rồi mở app xem giá thật. "
        "Xin phép trước khi quay mặt người ta. Giá đọc trong video phải khớp app đúng ngày quay.",
        "Đoán xem hết bao nhiêu",
        page="/bang-gia",
    ),
    Template(
        "hen-tu-chieu",
        FACEBOOK,
        "Tiệc tối nay, hẹn tài xế từ chiều",
        "Biết khoảng mấy giờ tan tiệc thì hẹn trước, tối khỏi loay hoay.\n\n"
        "Chọn điểm đón, điểm về và giờ. Gần tới giờ GoAn tìm tài xế, có người nhận thì app báo. "
        "Đổi ý thì huỷ trong app.\n\n"
        "Hẹn tài xế: {link}",
        "Đăng chiều thứ sáu là hợp nhất. Ảnh màn hình chọn giờ đón trong app.",
        "Hẹn từ chiều, tối về nhẹ đầu",
        page="/dich-vu/hen-gio",
    ),
    Template(
        "tim-tai-xe",
        FACEBOOK,
        "GoAn tìm tài xế ở Đà Nẵng",
        "Bạn có bằng lái ô tô, chạy buổi tối được, quen đường Đà Nẵng?\n\n"
        "GoAn cần tài xế lái hộ. Tự chọn giờ chạy, thấy tiền từng chuyến trước khi nhận. "
        "Gửi hồ sơ trên app, sau đó GoAn hẹn lên văn phòng gặp và đối chiếu giấy tờ.\n\n"
        "Xem điều kiện và mức nhận: {link}",
        "Đăng thêm vào các nhóm tài xế Đà Nẵng, mỗi nhóm một link riêng để biết nhóm nào có người.",
        "Tìm tài xế lái hộ buổi tối",
        page="/tai-xe",
    ),
    Template(
        "mot-toi-cua-tai-xe",
        TIKTOK,
        "Một buổi tối của tài xế GoAn",
        "8 giờ tối bật nhận chuyến, và đây là buổi tối của một tài xế lái hộ.\n"
        "#taixe #laiho #danang #goan",
        "Quay dọc, 30 đến 45 giây, theo một tài xế thật đã đồng ý. Giờ bắt đầu, chuyến đầu, lúc di chuyển "
        "giữa hai chuyến, số tiền nhận cuối buổi đúng như trong app. Không quay mặt khách.",
        "Một buổi tối của tài xế",
        page="/tai-xe",
    ),
    Template(
        "google-di-viec",
        GOOGLE,
        "Đưa xe đi đăng kiểm, bảo dưỡng tại Đà Nẵng",
        "Tài xế GoAn tới lấy xe, đưa đi đăng kiểm, bảo dưỡng hoặc rửa xe rồi trả về tận nơi. "
        "Từ {gia_di_viec} cho {km_di_viec} km đầu, xem giá trước trong app.",
        "Chọn nút Tìm hiểu thêm rồi dán link của bài. Ảnh ban ngày, rõ xe và nơi tới.",
        "Đưa xe đi đăng kiểm hộ",
        page="/dich-vu/dua-xe-di-viec",
    ),
    Template(
        "co-ma",
        FACEBOOK,
        "Có mã giảm cho chuyến lái hộ",
        "GoAn đang có mã {ma} cho chuyến lái hộ ở Đà Nẵng.\n\n"
        "Nhập mã lúc đặt chuyến, app trừ tiền ngay trên giá. Điều kiện và hạn dùng ghi trong mục Ưu đãi.\n\n"
        "Tải app: {link}",
        "Chỉ dùng khi voucher đang chạy. Tới giờ đăng mà voucher hết hạn thì GoAn không đăng bài này.",
        "Có mã cho chuyến về nhà",
        voucher=True,
    ),
    Template(
        "google-co-ma",
        GOOGLE,
        "Ưu đãi lái hộ tại Đà Nẵng",
        "Nhập mã {ma} khi đặt chuyến trong app GoAn để được giảm giá. Điều kiện và hạn dùng xem trong app.",
        "Trên Google chọn loại bài Ưu đãi, điền ngày bắt đầu và kết thúc đúng như voucher.",
        "Có mã giảm giá",
        voucher=True,
    ),
)
BY_KEY = {t.key: t for t in TEMPLATES}
WEEKLY = ((1, time(11, 30)), (3, time(19, 0)), (4, time(16, 30)))
STARTER = tuple(
    BY_KEY[key]
    for key in (
        "chuyen-ve-nha",
        "tuan-1-tiktok",
        "google-lai-ho",
        "biet-gia-truoc",
        "truoc-khi-cam-lai",
        "hen-tu-chieu",
        "di-dang-kiem",
        "nam-km-het-bao-nhieu",
        "google-di-viec",
        "dat-cho-bo-me",
        "mot-toi-cua-tai-xe",
        "tim-tai-xe",
    )
)


@dataclass(frozen=True)
class CampaignTemplate:
    key: str
    name: str
    audience: str
    auto: bool
    title: str
    body: str


CAMPAIGNS = (
    CampaignTemplate(
        "auto-never",
        "Đăng ký 3 ngày chưa đi",
        "never",
        True,
        "Lần đầu gọi tài xế, chỉ cần một nút",
        "Lưu sẵn địa chỉ nhà trong app, lúc cần bấm Đưa tôi về nhà là thấy giá ngay.",
    ),
    CampaignTemplate(
        "auto-sleeping",
        "Im 30 ngày",
        "sleeping",
        True,
        "Lâu rồi chưa gặp bạn",
        "Cần người lái hộ hay đưa xe đi đăng kiểm thì mở GoAn, xem giá trước rồi hãy đặt.",
    ),
    CampaignTemplate(
        "auto-debut",
        "Xong chuyến đầu, mời rủ bạn",
        "debut",
        True,
        "Rủ một người bạn dùng GoAn",
        "Gửi mã mời của bạn cho họ. Bạn của bạn được giảm chuyến đầu, họ đi xong thì bạn có voucher. "
        "Điều kiện ghi trong mục Giới thiệu bạn bè.",
    ),
    CampaignTemplate(
        "weekend",
        "Cuối tuần có mã",
        "all",
        False,
        "Cuối tuần này có mã cho bạn",
        "Nhập mã {ma} lúc đặt chuyến, app trừ ngay trên giá. Hạn dùng ghi trong mục Ưu đãi.",
    ),
    CampaignTemplate(
        "inspection",
        "Xe sắp hạn đăng kiểm",
        "inspection",
        False,
        "Bận thì để tài xế đưa xe đi đăng kiểm",
        "Tài xế GoAn tới lấy xe, đưa đi đăng kiểm rồi trả về tận chỗ. Mở app, chọn Đưa xe đi việc.",
    ),
    CampaignTemplate(
        "frequent",
        "Cảm ơn khách đi nhiều",
        "frequent",
        False,
        "Cảm ơn bạn đã đi cùng GoAn",
        "Bạn đã về nhà cùng GoAn nhiều lần. Chuyến tới nhập mã {ma} lúc đặt, app trừ ngay trên giá.",
    ),
)


async def values(db: AsyncSession) -> dict[str, str]:
    at = now()

    async def fare(km: int, band: TimeBand) -> str:
        return dong(
            pricing.calculate_fare(
                distance_km=Decimal(km),
                duration_minutes=int(Decimal(km) / pricing.AVG_CITY_SPEED_KMH * 60),
                time_band=band,
                rule=await pricing.get_fare_rule(db, band, at=at),
            ).final_fare
        )

    return {
        "{gia_ngay_5km}": await fare(5, TimeBand.NORMAL),
        "{gia_dem_5km}": await fare(5, TimeBand.NIGHT),
        "{gia_dem_10km}": await fare(10, TimeBand.NIGHT),
        "{gia_di_viec}": dong(settings.ERRAND_BASE_PRICE),
        "{km_di_viec}": number(settings.ERRAND_INCLUDED_KM),
        "{phut_cho}": str(settings.WAIT_FREE_MINUTES),
        "{phi_cho}": dong(settings.WAIT_FEE_PER_MINUTE),
        "{km_phu_thu}": number(settings.PICKUP_FREE_RADIUS_KM),
        "{phu_thu}": dong(settings.PICKUP_SURCHARGE_AMOUNT),
    }


def assert_slots(body: str, promo_code: str | None, slots: Iterable[str] = tuple(SLOTS)) -> None:
    unknown = sorted({s for s in SLOT.findall(body) if s not in slots})
    if unknown:
        raise AppError(f"Không có ô tự điền {unknown[0]}. Ô dùng được: {', '.join(slots)}")
    if VOUCHER in body and not promo_code:
        raise AppError("Có ô mã voucher thì phải chọn voucher")


def fill(body: str, filled: dict[str, str], link: MarketingLink) -> str:
    known = filled | {"{link}": link_url(link.code), VOUCHER: link.promo_code or VOUCHER}
    return SLOT.sub(lambda m: known.get(m.group(), m.group()), body)


def starter_times(today: date) -> list[datetime]:
    monday = today + timedelta(days=7 - today.weekday())
    return [
        datetime.combine(monday + timedelta(weeks=week, days=day), at, timezone.utc) - VIETNAM
        for week in range(4)
        for day, at in WEEKLY
    ]
