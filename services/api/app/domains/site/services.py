from dataclasses import dataclass

from app.config import settings
from app.domains.site import parts


@dataclass(frozen=True)
class Service:
    slug: str
    name: str
    line: str
    headline: str
    lead: str
    image: str
    alt: str
    title: str
    how: tuple[tuple[str, str], ...]
    good: str
    facts: tuple[tuple[str, str], ...]
    faq: tuple[tuple[str, str], ...]
    kind: str = "ride"
    photo: str = "ghe-sau"
    photo_alt: str = ""
    back: str = "song-han"
    low: bool = False


HOURS = f"{settings.ERRAND_START_HOUR} giờ đến {settings.ERRAND_END_HOUR} giờ"

SERVICES = (
    Service(
        slug="lai-ho",
        photo="ghe-sau",
        photo_alt="Nhìn từ ghế sau, tài xế đang lái xe trong phố đêm mưa",
        name="Lái hộ về nhà",
        line="Tài xế lái xe của bạn, đưa cả bạn lẫn xe về.",
        headline="Bạn ngồi ghế sau, xe vẫn về tới nhà",
        lead="Uống rồi, mệt quá hay không quen đường đêm: gọi một tài xế tới lái chính chiếc xe của bạn về.",
        image="app-nha.webp",
        alt="Trang chủ app khách với nút Đưa tôi về nhà",
        title="Lái hộ về nhà ở Đà Nẵng",
        how=(
            ("Bấm Đưa tôi về nhà", "App nhớ địa chỉ nhà và hiện giá trước."),
            ("Tài xế tới quán", "Bạn thấy họ trên bản đồ, gọi hoặc nhắn ngay trong app."),
            ("Quét mã, giao chìa khoá", "Đúng mã mới bắt đầu. Tài xế chụp xe trước khi đi."),
            ("Về nhà rồi trả tiền", "Tiền mặt hoặc chuyển khoản cho tài xế."),
        ),
        good="Hợp khi nào",
        facts=(
            ("Sau bữa nhậu", "Có rượu bia thì không lái, mà sáng mai vẫn có xe đi làm."),
            ("Đi tiệc cả nhà", "Cả nhà ngồi chung xe mình, khỏi chia hai chiếc taxi."),
            ("Mệt sau ngày dài", "Bạn chợp mắt ở ghế sau, tài xế lo đường về."),
            ("Không quen đường đêm", "Tài xế có bản đồ, bạn chỉ cần ghim đúng cổng nhà."),
        ),
        faq=(
            (
                "Xe số sàn có được không?",
                "Được. Khi thêm xe trong app, bạn chọn số sàn hay số tự động để tài xế biết trước.",
            ),
            ("Tài xế về bằng cách nào?", "Tài xế tự lo. Bạn không trả thêm khoản nào cho việc đó."),
        ),
    ),
    Service(
        slug="hen-gio",
        photo="den-long",
        back="cau-rong",
        photo_alt="Quán ăn treo đèn lồng về đêm",
        name="Hẹn giờ",
        line="Biết mấy giờ tan tiệc thì hẹn tài xế từ sớm.",
        headline="Tiệc tối nay, hẹn tài xế từ chiều",
        lead=f"Chọn giờ đón trong hôm nay hoặc ngày mai, sớm nhất là {settings.SCHEDULE_MIN_LEAD_MINUTES} phút nữa. Gần tới giờ, GoAn tìm tài xế cho bạn.",
        image="app-hen.webp",
        alt="Màn hình chọn giờ đón 22:00 và giá chuyến",
        title="Hẹn giờ tài xế lái hộ ở Đà Nẵng",
        how=(
            ("Chọn điểm đón, điểm về", "Giống như đặt đi ngay."),
            ("Chọn ngày và giờ", "Giá hiện theo đúng giờ bạn hẹn."),
            (
                "GoAn tìm tài xế",
                f"Bắt đầu tìm trước giờ hẹn khoảng {settings.SCHEDULE_DISPATCH_LEAD_MINUTES} phút, có người nhận thì app báo.",
            ),
            ("Tài xế tới đón", "Mọi thứ còn lại như một chuyến thường."),
        ),
        good="Nên biết trước",
        facts=(
            ("Đổi ý thì huỷ", "Mở chuyến trong mục Hoạt động rồi bấm huỷ."),
            ("Giá theo giờ đón", "Hẹn sau 21 giờ thì tính giá ban đêm."),
            (
                "Đông khách thì sao",
                "Chưa có ai nhận, app báo để bạn tìm tiếp hoặc đổi giờ. GoAn không hứa chắc khi chưa có tài xế nhận.",
            ),
            (
                f"Chờ {settings.WAIT_FREE_MINUTES} phút miễn phí",
                f"Tiệc tan trễ hơn thì tính {parts.dong(settings.WAIT_FEE_PER_MINUTE)} mỗi phút chờ.",
            ),
        ),
        faq=(
            ("Hẹn cho ngày mai được không?", "Được, chọn Ngày mai rồi chọn giờ đón."),
            ("Có phải trả trước không?", "Không. Bạn trả tài xế khi về tới nơi."),
        ),
    ),
    Service(
        slug="dat-ho",
        low=True,
        photo="dat-ho",
        back="quan",
        photo_alt="Tài xế lái xe qua phố đêm, nhìn từ ghế sau",
        name="Đặt hộ",
        line="Gọi tài xế cho bố, cho sếp, cho bạn đang ở quán.",
        headline="Gọi tài xế cho người khác, bạn theo dõi từ xa",
        lead="Người đi không cần cài app. Họ chỉ cần đọc mã 4 số cho tài xế là chuyến bắt đầu.",
        image="app-ho.webp",
        alt="Màn hình điền tên và số điện thoại người đi",
        title="Đặt tài xế lái hộ cho người thân",
        how=(
            ("Đặt chuyến như thường", "Điểm đón là chỗ người đi đang ngồi."),
            ("Điền tên và số của họ", "Bấm vào dòng Người đi, đổi từ bạn sang người đó."),
            ("Đưa mã cho họ", "Người đi đọc mã 4 số khi gặp tài xế."),
            ("Xem chuyến trên máy bạn", "Tới nhà thì app báo cho bạn."),
        ),
        good="Hợp khi nào",
        facts=(
            ("Bố mẹ đi tiệc", "Bạn ở xa vẫn biết xe đang tới đâu."),
            ("Đưa khách của công ty", "Thư ký đặt, khách chỉ việc lên xe."),
            ("Bạn bè quá chén", "Đặt giúp ngay lúc họ không tự bấm được."),
            ("Link theo dõi", "Gửi cho ai trong nhà cũng mở được bằng trình duyệt."),
        ),
        faq=(
            (
                "Ai trả tiền?",
                "Người đi trả tài xế khi tới nơi, hoặc bạn chuyển khoản theo mã QR trong app.",
            ),
            ("Người đi không có điện thoại thông minh?", "Vẫn được. Bạn gọi đọc mã 4 số cho họ."),
        ),
    ),
    Service(
        slug="dua-xe-di-viec",
        photo="gara",
        back="tai-xe",
        photo_alt="Thợ đang làm xe trong gara",
        kind="errand",
        name="Đưa xe đi việc",
        line="Rửa xe, bảo dưỡng, đăng kiểm rồi trả xe tận nhà.",
        headline="Xe đi đăng kiểm, bạn vẫn ngồi làm việc",
        lead="Tài xế tới lấy xe, đưa đi đăng kiểm, bảo dưỡng, rửa hoặc sạc, rồi trả về đúng chỗ đã lấy.",
        image="app-viec.webp",
        alt="Màn hình chọn việc và giá trọn gói 150.000đ",
        title="Đưa xe đi đăng kiểm, bảo dưỡng ở Đà Nẵng",
        how=(
            ("Chọn việc và nơi làm", "Gara quen của bạn hoặc trạm gần nhất."),
            ("Tài xế tới lấy xe", "Chụp tình trạng xe, bạn giao chìa khoá và giấy tờ cần dùng."),
            ("Theo dõi trong app", "Xe đang ở đâu, xong chưa, đều thấy trên bản đồ."),
            ("Nhận lại xe rồi trả tiền", "Trả tài xế khi xe đã về."),
        ),
        good="Giá trọn gói",
        facts=(
            (
                f"{parts.dong(settings.ERRAND_BASE_PRICE)} cho {parts.number(settings.ERRAND_INCLUDED_KM)} km",
                f"Tính cả đi và về. Xa hơn thì {parts.dong(settings.ERRAND_PRICE_PER_KM)} mỗi km.",
            ),
            (
                f"Gồm {settings.ERRAND_FREE_WAIT_MINUTES} phút chờ",
                f"Lâu hơn thì {parts.dong(settings.ERRAND_WAIT_FEE_PER_MINUTE)} mỗi phút, tính nhiều nhất {settings.ERRAND_WAIT_MAX_BILLABLE_MINUTES} phút.",
            ),
            (f"Từ {HOURS}", "Theo giờ mở cửa của gara và trạm đăng kiểm."),
            ("Phí của gara, trạm", "Bạn trả thẳng cho họ, GoAn không thu hộ."),
        ),
        faq=(
            (
                "Cần đưa giấy tờ gì khi đi đăng kiểm?",
                "Đăng ký xe và giấy đăng kiểm cũ. Trạm đòi thêm gì thì tài xế báo cho bạn.",
            ),
            (
                "Tài xế có đợi tới khi xong không?",
                f"Có, trong {settings.ERRAND_FREE_WAIT_MINUTES} phút đầu không tính tiền.",
            ),
        ),
    ),
)
BY_SLUG = {s.slug: s for s in SERVICES}
