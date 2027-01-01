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
_packs = [str(m // 60) for m in settings.HOURLY_PACKAGES]
PACKS = f"{', '.join(_packs[:-1])} hoặc {_packs[-1]} giờ"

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
        slug="thue-theo-gio",
        photo="song-han",
        back="tay-lai",
        photo_alt="Sông Hàn và Cầu Rồng buổi sáng",
        kind="hourly",
        name="Thuê theo giờ",
        line="Cần tài xế cả buổi để đi Hội An, đi khám hay gặp khách.",
        headline="Xe của bạn, tài xế đi theo cả buổi",
        lead=f"Chọn gói {PACKS}. Tài xế lái xe của bạn, đi những đâu và dừng mấy chỗ là tuỳ bạn.",
        image="app-gio.webp",
        alt="Màn hình chọn gói giờ và giá từng gói",
        title="Thuê tài xế lái xe theo giờ ở Đà Nẵng",
        how=(
            ("Chọn gói giờ", "Giá hiện trước khi đặt, không tính theo km."),
            ("Tài xế tới chỗ bạn", "Quét mã, chụp xe rồi mới bắt đầu tính giờ."),
            (
                "Đi đâu tuỳ bạn",
                f"App hiện giờ còn lại và báo trước {settings.HOURLY_NOTICE_MINUTES} phút khi sắp hết gói.",
            ),
            ("Về rồi trả tiền", "Tiền mặt hoặc chuyển khoản cho tài xế."),
        ),
        good="Nên biết trước",
        facts=(
            (
                "Đi quá giờ",
                f"{parts.dong(settings.HOURLY_OVERTIME_PER_MINUTE)} mỗi phút, tính nhiều nhất {settings.HOURLY_OVERTIME_MAX_MINUTES // 60} giờ.",
            ),
            (
                "Để tài xế chờ lúc đón",
                f"{settings.WAIT_FREE_MINUTES} phút đầu miễn phí, sau đó {parts.dong(settings.WAIT_FEE_PER_MINUTE)} mỗi phút.",
            ),
            ("Xăng, phí đường, gửi xe", "Bạn tự trả, không nằm trong giá gói."),
            (
                "Kết thúc ở đâu",
                f"Chỗ đã đón, hoặc nơi khác trong vòng {parts.number(settings.HOURLY_END_RADIUS_KM)} km.",
            ),
            (
                "Ban đêm và ngày lễ",
                "Giá tính theo giờ bắt đầu. App hiện số cuối cùng trước khi đặt.",
            ),
        ),
        faq=(
            (
                "Đi Huế về trong ngày được không?",
                "Được, miễn là kết thúc quanh điểm đón. Gói dài nhất hợp với chuyến đi về trong ngày.",
            ),
            (
                "Hết gói mà chưa xong việc thì sao?",
                "Cứ đi tiếp. Phần quá giờ tính theo phút, hai bên đều thấy trong app.",
            ),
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
            (
                f"Sạc qua đêm {parts.dong(settings.OVERNIGHT_BASE_PRICE)}",
                f"Nhận xe từ {settings.OVERNIGHT_START_HOUR} giờ tới {settings.OVERNIGHT_END_HOUR} giờ sáng, gồm {parts.number(settings.OVERNIGHT_INCLUDED_KM)} km và không tính tiền chờ. Trả tiền lúc giao chìa khoá.",
            ),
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
    Service(
        slug="goi-tiec",
        photo="quan",
        back="den-long",
        photo_alt="Khách ăn tối ngoài trời bên sông",
        kind="party",
        name="Gói tiệc",
        line="Bạn trả trước một khoản, khách dự tiệc có người lái về.",
        headline="Tan tiệc, khách nào cũng có người lái về",
        lead="Bạn đặt ngân sách và mức trả cho mỗi chuyến. Khách quét mã là gọi được tài xế, tiền trừ vào ngân sách của bạn.",
        image="app-tiec.webp",
        alt="Màn hình đặt ngân sách cho buổi tiệc",
        title="Tài xế đưa khách dự tiệc về nhà ở Đà Nẵng",
        how=(
            (
                "Đặt ngân sách",
                f"Từ {parts.dong(settings.PARTY_BUDGET_MIN)}, kèm mức trả nhiều nhất cho mỗi chuyến.",
            ),
            ("Nhận mã của buổi tiệc", "Để ở bàn đón khách hoặc gửi vào nhóm chat."),
            ("Khách quét mã", "Vượt mức bạn trả thì khách trả thêm phần đó cho tài xế."),
            ("Xem đã dùng bao nhiêu", "App hiện số chuyến và số tiền còn lại."),
        ),
        good="Nên biết trước",
        facts=(
            ("Dùng bao nhiêu trừ bấy nhiêu", "Trừ theo chuyến chạy thật, không theo số khách mời."),
            (
                f"Dùng được {settings.PARTY_VALID_DAYS} ngày sau tiệc",
                f"Mã mở trước giờ tiệc {settings.PARTY_OPEN_HOURS_BEFORE} tiếng.",
            ),
            (
                f"Mỗi khách {settings.PARTY_TRIPS_PER_GUEST} chuyến",
                "Để một người không dùng hết phần của người khác.",
            ),
            ("Khách không thấy ngân sách", "Họ chỉ thấy phần được trả cho chuyến của mình."),
        ),
        faq=(
            (
                "Công ty đặt thì làm thế nào?",
                "Để lại số điện thoại, GoAn gọi lại hỏi ngày, số khách rồi gửi thông tin chuyển khoản.",
            ),
            (
                "Khách chưa có app thì sao?",
                "Mã QR mở một trang có nút tải app và sẵn mã của buổi tiệc.",
            ),
        ),
    ),
)
BY_SLUG = {s.slug: s for s in SERVICES}
