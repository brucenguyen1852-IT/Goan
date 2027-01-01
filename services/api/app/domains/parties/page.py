from app.domains.partners import driver_points

HEADERS = driver_points._HEADERS

_STYLE = """.code{margin-top:28px;padding-left:16px;border-left:4px solid #F87121}
.code span,.code b{display:block}
.code b{color:#fff;font-size:30px;letter-spacing:.04em}
</style>"""


def _filled(title: str, body: str, place: str, last: str) -> str:
    first = driver_points._PAGE.index("<small>")
    end = driver_points._PAGE.index("</div></section>")
    base = driver_points._PAGE[:first] + f"<small>{last}</small>\n" + driver_points._PAGE[end:]
    return (
        base.replace("</style>", _STYLE)
        .replace("__TITLE__", title)
        .replace("__BODY__", body)
        .replace("__PLACE__", place)
    )


PAGE = _filled(
    "__NAME__",
    "__BODY__",
    '<p class="code"><span>Mã của tiệc</span><b>__CODE__</b></p>',
    "Chưa có app thì tải xong hãy mở lại trang này, hoặc gõ mã vào mục Ưu đãi. "
    "Bản iPhone đang được chuẩn bị.",
)
INVITE = "Chủ tiệc trả tới {cap} mỗi chuyến. Tài xế GoAn lái xe của bạn, đưa bạn về tận nhà."
SPENT = "Phần chủ tiệc mời đã dùng hết. Bạn vẫn đặt được tài xế trong app GoAn."
GONE = _filled(
    "Mã tiệc này không còn dùng được",
    "Bạn vẫn đặt được tài xế trong app GoAn.",
    "",
    "Bản iPhone đang được chuẩn bị.",
)
POSTER = (
    driver_points._POSTER.replace("__TITLE__", "Xe để GoAn lái")
    .replace("__BODY__", "Chủ tiệc trả tới __CAP__ mỗi chuyến.")
    .replace("Mở camera điện thoại, quét mã để đặt", "Quét mã, hoặc gõ mã __CODE__")
)
