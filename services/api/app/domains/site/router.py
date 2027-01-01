import secrets
from collections.abc import Iterable
from datetime import datetime, timezone
from decimal import Decimal
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.routing import Route

from app.config import settings
from app.core import alerts
from app.core.constants import TimeBand
from app.database import get_db
from app.domains.auth import email_login
from app.domains.onboarding.legal import _DOCS, UPDATED
from app.domains.pricing import service as pricing
from app.domains.pricing.constants import NORMAL_BAND_END_HOUR, NORMAL_BAND_START_HOUR, FareRule
from app.domains.site import parts
from app.domains.site.api import KINDS
from app.domains.site.layout import base_url, contacts, home_url, page
from app.domains.site.services import BY_SLUG, SERVICES, Service
from app.domains.site.style import SITE_CSS
from app.domains.trips import hourly

page_router = APIRouter(tags=["public"])


@page_router.get("/dieu-khoan", response_class=HTMLResponse, include_in_schema=False)
async def terms_page() -> HTMLResponse:
    return _legal("terms")


@page_router.get("/bao-mat", response_class=HTMLResponse, include_in_schema=False)
async def privacy_page() -> HTMLResponse:
    return _legal("privacy")


def _legal(doc: str) -> HTMLResponse:
    title, sections = _DOCS[doc]
    body = "".join(f"<h2>{h}</h2><p>{p}</p>" for h, p in sections)
    return page(
        title,
        f'<h1>{title}</h1><p class="quiet">Cập nhật {UPDATED}</p>{body}',
        description=f"{title} của GoAn, dịch vụ lái hộ tại Đà Nẵng.",
        here="/dieu-khoan" if doc == "terms" else "/bao-mat",
    )


_FAQ = (
    (
        "Khách đi xe",
        (
            (
                "GoAn khác taxi chỗ nào?",
                "Tài xế GoAn lái chính xe của bạn. Bạn về tới nhà và xe cũng về tới nhà.",
            ),
            (
                "Giá tính thế nào?",
                'Theo quãng đường, có cộng thêm vào ban đêm và lúc cao điểm. Xem <a href="/bang-gia">bảng giá</a>, hoặc nhập địa chỉ để thấy giá chuyến của bạn.',
            ),
            ("Trả tiền bằng cách nào?", "Tiền mặt hoặc chuyển khoản cho tài xế khi tới nơi."),
            (
                "Xe có vết xước mới thì sao?",
                "Mở chuyến trong app rồi báo trong {hours} giờ. GoAn đối chiếu với ảnh chụp lúc nhận xe.",
            ),
            (
                "Có chuyện cần báo về một chuyến?",
                "Vào mục Hỗ trợ trong app, chọn chuyến đó rồi nhắn cho GoAn.",
            ),
        ),
    ),
    (
        "Tài xế",
        (
            (
                "Đăng ký mất bao lâu?",
                "Chụp giấy tờ trong app khoảng 10 phút. Sau đó GoAn hẹn bạn lên văn phòng một lần.",
            ),
            ("GoAn giữ bao nhiêu mỗi chuyến?", "{fee}% cước. Bạn nhận {share}%."),
            (
                "Hồ sơ bị yêu cầu bổ sung thì làm gì?",
                "Mở app tài xế, màn hình đầu tiên ghi rõ cần sửa giấy tờ nào. Chụp lại rồi gửi.",
            ),
            (
                "Không đăng nhập được?",
                "Đăng nhập bằng cách còn lại, số điện thoại hoặc Gmail đã liên kết. Vẫn không được thì liên hệ GoAn.",
            ),
        ),
    ),
)


def _filled(rows: tuple[tuple[str, str], ...]) -> list[tuple[str, str]]:
    hours = settings.HANDOVER_DISPUTE_WINDOW_HOURS
    fee = parts.number(100 - settings.DRIVER_FARE_SHARE * 100)
    return [(q, a.format(hours=hours, share=_share(), fee=fee)) for q, a in rows]


def _faq_section(rows: tuple[tuple[str, str], ...], title: str = "Hay được hỏi") -> str:
    return f"""<section class="part qa"><div><h2 class="big">{title}</h2><p class="quiet">Còn thắc mắc thì xem <a href="/ho-tro">trang hỗ trợ</a>.</p></div>
<div class="faq">{parts.questions(rows)}</div></section>{parts.questions_for_google(rows)}"""


def _others(items: Iterable[Service], kind: str = "") -> str:
    rows = "".join(
        f'<li><a href="/dich-vu/{s.slug}">{parts.photo(s.photo, "", "(max-width:1020px) 40vw, 380px")}<div><h3>{s.name}</h3><p>{s.line}</p></div></a></li>'
        for s in items
    )
    return f'<ul class="{kind}">{rows}</ul>'


@page_router.get("/", response_class=HTMLResponse, include_in_schema=False)
@page_router.get("/gioi-thieu", response_class=HTMLResponse, include_in_schema=False)
async def home_page() -> HTMLResponse:
    first, *others = SERVICES
    body = f"""
{
        parts.hero(
            "Uống rồi thì để GoAn lái",
            "Tài xế tới tận quán, lái chính chiếc xe của bạn, đưa cả bạn lẫn xe về nhà.",
            "cau-rong",
            "Cầu Rồng Đà Nẵng sáng đèn vàng về đêm",
            parts.booker(),
            "tall",
        )
    }
<div class="wrap"><section class="part"><h2 class="big">Bạn cần tài xế cho việc gì?</h2><div class="svc">
<a class="main" href="/dich-vu/{first.slug}">{
        parts.photo(first.photo, first.photo_alt, "(max-width:1020px) 100vw, 640px")
    }<h3>{first.name}</h3><p>{first.line} Sáng mai khỏi quay lại lấy xe.</p></a>
{_others(others)}</div></section>
<section class="part trip"><div class="pic">{
        parts.photo("chia-khoa", "Giao chìa khoá xe cho tài xế", "(max-width:860px) 100vw, 460px")
    }</div>
<div><h2 class="big">Một chuyến về nhà</h2>{parts.steps(first.how, "steps down")}</div></section>
<section class="row flip"><div><h2 class="big">Thấy xe trên bản đồ suốt đường về</h2><p>Theo dõi từ lúc tài xế nhận chuyến tới khi về nhà. Gọi và nhắn tin ngay trong app.</p>
{
        parts.ticks(
            (
                "Gửi link chuyến cho người nhà, họ mở bằng trình duyệt",
                "Có gì không ổn thì nhắn hỗ trợ ngay trong chuyến",
                "Lần sau gọi lại đúng tài xế bạn ưng",
            )
        )
    }</div>
<div class="stage">{
        parts.photo("song-han", "Sông Hàn và Cầu Rồng buổi sáng", "(max-width:860px) 100vw, 560px")
    }{parts.phone("app-chuyen.webp", "Màn hình theo dõi chuyến đang chạy")}</div></section></div>
<section class="band">{
        parts.photo("tai-xe", "Một tài xế đang lái xe", "(max-width:860px) 100vw, 90vw")
    }<div class="wrap"><div><h2 class="big">Giao chìa khoá cho người lạ thì phải kỹ</h2>{
        parts.facts(_safety_short(), "facts one")
    }
<a class="onward" href="/an-toan">Xem đủ các bước kiểm tra</a></div></div></section>
<div class="wrap"><section class="join">
<a href="/tai-xe">{
        parts.photo("tay-lai", "", "(max-width:860px) 100vw, 560px")
    }<div><h2>Có bằng lái ô tô?</h2><p>Nhận {
        _share()
    }% cước, tự chọn giờ chạy và khoảng cách đón khách.</p><span class="onward">Tính thử thu nhập</span></div></a>
<a href="/doi-tac">{
        parts.photo("quan", "", "(max-width:860px) 100vw, 560px")
    }<div><h2>Có quán, có gara?</h2><p>Dán một mã QR, khách quét là gọi được tài xế tới đúng chỗ.</p><span class="onward">Để lại số, GoAn gọi lại</span></div></a></section>
{_faq_section(tuple(_filled(_FAQ[0][1]))[:4])}</div>
{parts.apps()}{parts.business()}"""
    return page(
        "GoAn, lái hộ đưa bạn và xe về nhà",
        body,
        description="Tài xế GoAn tới tận nơi ở Đà Nẵng, lái chính xe của bạn đưa bạn về nhà. Xem giá ngay trên trang.",
        css=SITE_CSS,
        src="gia.js",
        wide=True,
        apps_here=True,
        here="/",
        credit=parts.credit(*parts.PHOTOS),
    )


def _first_step(s: Service) -> str:
    if s.kind == "party":
        return '<div class="go"><a class="button warm" href="/doi-tac?loai=congty#dang-ky">Để lại số, GoAn gọi lại</a><a href="#tai-app">Đặt trong app</a></div>'
    if s.kind != "hourly":
        return parts.booker(s.kind, s.slug == "hen-gio")
    rows = "".join(
        f"<dt>{minutes // 60} giờ</dt><dd>{parts.dong(price)}</dd>"
        for minutes, price in settings.HOURLY_PACKAGES.items()
    )
    return f"""<section class="book hire" id="xem-gia"><h2>Giá ban ngày</h2><dl>{rows}</dl>
<p>Bắt đầu sau {NORMAL_BAND_END_HOUR} giờ hoặc ngày lễ thì cao hơn, xem <a href="/bang-gia#thue-theo-gio">bảng giá</a>.</p><a class="button warm" href="#tai-app">Tải app để đặt</a></section>"""


@page_router.get("/dich-vu/{slug}", response_class=HTMLResponse, include_in_schema=False)
async def service_page(slug: str) -> HTMLResponse:
    s = BY_SLUG.get(slug)
    if s is None:
        raise HTTPException(404)
    body = f"""
{parts.hero(s.headline, s.lead, s.photo, s.photo_alt, _first_step(s))}
<div class="wrap"><section class="part"><h2 class="big">Diễn ra thế nào</h2>{
        parts.steps(s.how)
    }</section>
<section class="row"><div><h2 class="big">{s.good}</h2>{parts.facts(s.facts, "facts one")}</div>
<div class="stage{" low" if s.low else ""}">{
        parts.photo(s.back, "", "(max-width:860px) 100vw, 560px")
    }{parts.phone(s.image, s.alt)}</div></section>
{_faq_section(s.faq)}
<section class="part"><h2 class="big">Dịch vụ khác</h2>{
        _others((o for o in SERVICES if o is not s), "three")
    }</section></div>
{parts.apps()}"""
    return page(
        f"{s.title} | GoAn",
        body,
        description=s.lead if s.kind == "party" else f"{s.lead} Xem giá trước ngay trên trang.",
        css=SITE_CSS,
        src="gia.js" if s.kind in ("ride", "errand") else "",
        wide=True,
        apps_here=True,
        here=f"/dich-vu/{s.slug}",
        credit=parts.credit(
            *(o.photo for o in SERVICES),
            *(() if s.back in {o.photo for o in SERVICES} | {"cau-rong"} else (s.back,)),
        ),
    )


def _share() -> str:
    return parts.number(settings.DRIVER_FARE_SHARE * 100)


def _minutes(km: int) -> int:
    return int(Decimal(km) / pricing.AVG_CITY_SPEED_KMH * 60)


def _tariff_rows(rules: list[tuple[TimeBand, FareRule]]) -> list[tuple[str, list[str]]]:
    t = rules[0][1].tariff
    if t is None:
        return [
            ("Cước mở", [parts.dong(r.base_fee) for _, r in rules]),
            ("Mỗi km", [parts.dong(r.per_km) for _, r in rules]),
            ("Mỗi phút chạy", [parts.dong(r.per_minute) for _, r in rules]),
            ("Thấp nhất một chuyến", [parts.dong(r.min_fare) for _, r in rules]),
        ]
    factors = [pricing.band_factor(band) for band, _ in rules]
    rows = [
        (f"{parts.number(t.a_km)} km đầu", [parts.dong(t.a_price * f) for f in factors]),
        ("Mỗi km tiếp theo", [parts.dong(t.b_price_per_km * f) for f in factors]),
    ]
    if t.b_until_km is not None and t.b_factor != 1:
        rows.append(
            (
                f"Mỗi km sau {parts.number(t.b_until_km)} km",
                [parts.dong(t.b_price_per_km * t.b_factor * f) for f in factors],
            )
        )
    return rows


def _sheet(caption: str, head: str, rows: list[tuple[str, list[str]]]) -> str:
    lines = "".join(
        f'<tr><th scope="row">{name}</th>{"".join(f"<td>{v}</td>" for v in values)}</tr>'
        for name, values in rows
    )
    return f'<div class="sheet" tabindex="0" role="region" aria-label="{caption}"><table><thead><tr><th scope="col">{caption}</th>{head}</tr></thead><tbody>{lines}</tbody></table></div>'


@page_router.get("/bang-gia", response_class=HTMLResponse, include_in_schema=False)
async def price_page(db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    now = datetime.now(timezone.utc)
    bands = (TimeBand.NORMAL, TimeBand.NIGHT, TimeBand.PEAK)
    rules = [(b, await pricing.get_fare_rule(db, b, at=now)) for b in bands]
    head = f"""<th scope="col">Ban ngày<span>{NORMAL_BAND_START_HOUR} giờ tới {NORMAL_BAND_END_HOUR} giờ</span></th>
<th scope="col">Ban đêm<span>{NORMAL_BAND_END_HOUR} giờ tới {NORMAL_BAND_START_HOUR} giờ sáng</span></th><th scope="col">Cao điểm<span>Ngày lễ, lúc đông khách</span></th>"""
    samples = [
        (
            f"{km}&nbsp;km",
            [
                parts.dong(
                    pricing.calculate_fare(
                        distance_km=Decimal(km),
                        duration_minutes=_minutes(km),
                        time_band=band,
                        rule=rule,
                    ).final_fare
                )
                for band, rule in rules
            ],
        )
        for km in (3, 5, 8, 12, 20)
    ]
    hires = [
        (f"{m // 60}&nbsp;giờ", [parts.dong(hourly.tariff_for(m, band)["price"]) for band in bands])
        for m in settings.HOURLY_PACKAGES
    ]
    promo = (
        '<p class="note">Đang có giá ưu đãi. Bảng dưới là giá ưu đãi.</p>'
        if rules[0][1].table_kind == "promo"
        else ""
    )
    body = f"""
{
        parts.hero(
            "Biết giá trước khi gọi tài xế",
            "Nhập điểm đón và điểm về để xem giá chuyến của bạn, hoặc xem bảng giá đầy đủ bên dưới.",
            "cau-rong",
            "Cầu Rồng Đà Nẵng về đêm",
            parts.booker(),
        )
    }
<div class="wrap"><section class="part"><h2 class="big">Lái hộ về nhà</h2><p>Giá tính theo quãng đường và giờ đón. App hiện giá dự tính trước khi đặt, tới nơi thì tính theo chuyến chạy thật.</p>{
        promo
    }
{_sheet("Cách tính", head, _tariff_rows(rules))}</section>
<section class="part"><h2 class="big">Ví dụ cho dễ hình dung</h2>{
        _sheet("Quãng đường", head, samples)
    }
<p class="quiet">Thời gian chạy ước tính theo tốc độ trong phố. Đã làm tròn tới nghìn đồng.</p></section>
<section class="part" id="thue-theo-gio"><h2 class="big">Thuê theo giờ</h2><p>Trọn gói theo giờ, không tính km. Quá giờ thì {
        parts.dong(settings.HOURLY_OVERTIME_PER_MINUTE)
    } mỗi phút.</p>{_sheet("Gói", head, hires)}</section>
<section class="part"><h2 class="big">Đưa xe đi việc</h2>{
        parts.facts(BY_SLUG["dua-xe-di-viec"].facts)
    }</section>
<section class="part"><h2 class="big">Khi nào phải trả thêm</h2>{
        parts.facts(
            (
                (
                    "Tài xế tới từ xa",
                    f"Phải đi hơn {parts.number(settings.PICKUP_FREE_RADIUS_KM)} km để đón bạn thì cộng {parts.dong(settings.PICKUP_SURCHARGE_AMOUNT)}. Khoản này trả hết cho tài xế.",
                ),
                (
                    "Để tài xế chờ",
                    f"{settings.WAIT_FREE_MINUTES} phút đầu miễn phí, sau đó {parts.dong(settings.WAIT_FEE_PER_MINUTE)} mỗi phút, tính nhiều nhất {settings.WAIT_MAX_BILLABLE_MINUTES} phút.",
                ),
                (
                    "Đường đi khác lúc đặt",
                    "Đổi điểm đến, đi vòng hay kẹt xe lâu thì tiền tính lại theo chuyến chạy thật. App ghi rõ số tiền trước khi bạn trả.",
                ),
                (
                    "Bị đòi thêm ngoài app",
                    "Đường về của tài xế không tính cho bạn. Ai đòi thêm khoản không có trong app thì báo GoAn.",
                ),
            )
        )
    }</section></div>
{parts.apps()}"""
    return page(
        "Bảng giá lái hộ ở Đà Nẵng | GoAn",
        body,
        description="Giá lái hộ GoAn theo km, ban ngày, ban đêm và cao điểm. Nhập địa chỉ để xem giá chuyến của bạn.",
        css=SITE_CSS,
        src="gia.js",
        wide=True,
        apps_here=True,
        here="/bang-gia",
    )


def _safety_short() -> tuple[tuple[str, str], ...]:
    return (
        (
            "Tài xế gặp trực tiếp mới được chạy",
            "Lên văn phòng đối chiếu CCCD, bằng lái bản gốc, VNeID và lái thử.",
        ),
        (
            "Đúng người mới bắt đầu được",
            "Gặp nhau thì quét mã. Mã không khớp với chuyến thì chuyến không chạy.",
        ),
        (
            "Chụp xe trước khi đi",
            f"Ảnh tình trạng xe lưu trong app. Nhận lại xe thấy khác thì báo trong {settings.HANDOVER_DISPUTE_WINDOW_HOURS} giờ.",
        ),
        ("Nút SOS trong mọi chuyến", "Bấm là tổng đài GoAn thấy vị trí của bạn ngay."),
    )


@page_router.get("/an-toan", response_class=HTMLResponse, include_in_schema=False)
async def safety_page() -> HTMLResponse:
    hours = settings.HANDOVER_DISPUTE_WINDOW_HOURS
    body = f"""
{
        parts.hero(
            "Giao chìa khoá cho người lạ thì phải kỹ",
            "Từ lúc tài xế nộp hồ sơ tới khi xe nằm trong nhà bạn, bước nào cũng có người hoặc máy kiểm lại.",
            "chia-khoa",
            "Giao chìa khoá xe cho tài xế",
            kind="day",
        )
    }
<div class="wrap"><section class="part"><h2 class="big">Trước khi một tài xế được nhận chuyến</h2>{
        parts.steps(
            (
                ("Xem giấy tờ", "CCCD và bằng lái còn hạn, xem từng ảnh trước khi hẹn gặp."),
                (
                    "Đối chiếu bản gốc",
                    "Mang giấy tờ thật và VNeID tới văn phòng, nhân viên so từng mục.",
                ),
                ("Chụp chân dung, lái thử", "Ảnh chụp tại chỗ để so khuôn mặt về sau."),
                ("Ký hợp đồng", "Ký xong mới có mã kích hoạt tài khoản."),
            )
        )
    }</section>
<section class="part"><h2 class="big">Trong chuyến của bạn</h2>{
        parts.facts(
            (
                *_safety_short()[1:3],
                (
                    "Kiểm khuôn mặt trong ca",
                    "Lúc rảnh, tài xế được yêu cầu chụp mặt bất chợt. Không khớp với ảnh ở văn phòng nhiều lần thì phải dừng nhận chuyến chờ GoAn xem.",
                ),
                (
                    "Người nhà cùng theo dõi",
                    "Gửi link chuyến qua Zalo hay tin nhắn, mở bằng trình duyệt là thấy xe đang ở đâu.",
                ),
                (
                    "Gọi và nhắn trong app",
                    "Trao đổi với tài xế ngay trong chuyến. Tin nhắn được lưu lại để GoAn xem khi có chuyện.",
                ),
                (
                    "Nút SOS",
                    "Bấm là tổng đài GoAn thấy vị trí của bạn ngay. Nguy hiểm trước mắt thì gọi 113 trước.",
                ),
            )
        )
    }</section>
<section class="part"><h2 class="big">Nếu có chuyện</h2>{
        parts.steps(
            (
                ("Mở lại chuyến", "Trong app, mục Hoạt động, chọn đúng chuyến đó."),
                (f"Báo trong {hours} giờ", "Vết xước mới, đồ để quên, thái độ của tài xế."),
                ("GoAn đối chiếu", "Ảnh chụp xe lúc nhận, đường đi, tin nhắn."),
                ("Trả lời bạn", "Nhân viên nhắn lại trong mục Hỗ trợ."),
            )
        )
    }</section>
<section class="row end"><div><h2 class="big">Bạn cũng giúp được</h2>{
        parts.ticks(
            (
                "Chỉ giao chìa khoá khi app đã báo quét mã đúng",
                "Cất đồ quý trước khi giao xe",
                "Đừng nhận lời đi riêng ngoài app: không có mã, không có ảnh xe, không ai xem lại được",
            )
        )
    }<a class="button" href="{home_url()}#tai-app">Tải app GoAn</a></div><div class="stage">{
        parts.photo("song-han", "", "(max-width:860px) 100vw, 560px")
    }{parts.phone("app-chuyen.webp", "Chuyến đang chạy hiện trên bản đồ")}</div></section></div>"""
    return page(
        "An toàn khi gọi tài xế lái hộ | GoAn",
        body,
        description="GoAn kiểm tài xế thế nào, chuyến của bạn được bảo vệ ra sao và làm gì khi có sự cố.",
        css=SITE_CSS,
        wide=True,
        here="/an-toan",
        credit=parts.credit("chia-khoa", "song-han"),
    )


@page_router.get("/tai-xe", response_class=HTMLResponse, include_in_schema=False)
async def driver_page(db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    share = _share()
    app = "/t/a/driver"
    rule = await pricing.get_fare_rule(db, TimeBand.NIGHT, at=datetime.now(timezone.utc))
    options = "".join(
        f'<option value="{int(pay)}"{" selected" if km == 5 else ""}>Khoảng {km} km</option>'
        for km in (3, 5, 8)
        for pay in (
            pricing.calculate_fare(
                distance_km=Decimal(km),
                duration_minutes=_minutes(km),
                time_band=TimeBand.NIGHT,
                rule=rule,
            ).driver_payout,
        )
    )
    body = f"""
{
        parts.hero(
            f"Bạn nhận {share}% cước mỗi chuyến",
            "Lái xe của khách về nhà họ. Bạn bật app lúc nào rảnh, nghỉ lúc nào cũng được.",
            "tai-xe",
            "Một tài xế đang lái xe",
            f'<div class="go"><a class="button warm" href="{app}">Tải app tài xế cho Android</a></div>',
        )
    }
<div class="wrap"><section class="part"><h2 class="big">Tính thử một tháng</h2><div class="calc"><div class="in">
<div><label for="trips">Số chuyến mỗi buổi<output id="trips-out" for="trips">3 chuyến</output></label><input type="range" id="trips" name="trips" min="1" max="5" value="3"></div>
<div><label for="nights">Số buổi mỗi tuần<output id="nights-out" for="nights">5 buổi</output></label><input type="range" id="nights" name="nights" min="1" max="7" value="5"></div>
<div class="f"><label for="km">Mỗi chuyến dài</label><select id="km" name="km">{
        options
    }</select></div></div>
<div class="out" aria-live="polite"><p>Phần của bạn khoảng</p><b data-i="month"></b><p>Mỗi chuyến <span data-i="trip"></span>, theo giá ban đêm. Đây là phép tính từ bảng giá, không phải cam kết thu nhập. Chưa trừ thuế và tiền đi lại, và có hôm ít khách hơn.</p><noscript><p>Bật JavaScript để tính thử.</p></noscript></div></div></section>
<section class="part"><h2 class="big">Từ đăng ký tới chuyến đầu tiên</h2>{
        parts.steps(
            (
                (
                    "Đăng ký trong app",
                    "Bằng số điện thoại hoặc Gmail. Chụp CCCD, bằng lái hoặc lấy ảnh từ VNeID.",
                ),
                ("GoAn hẹn lịch", "Nhân viên xem giấy tờ rồi báo giờ hẹn trong app."),
                (
                    "Lên văn phòng một lần",
                    "Mang giấy tờ gốc, đối chiếu VNeID, chụp chân dung, lái thử, ký hợp đồng.",
                ),
                (
                    "Nhập mã rồi chạy",
                    "Nhận mã kích hoạt tại chỗ, nhập vào app là nhận được chuyến.",
                ),
            )
        )
    }</section>
<section class="row"><div><h2 class="big">Bạn được gì khi chạy</h2>{
        parts.facts(
            (
                (
                    "Tiền tới tay ngay",
                    "Khách trả thẳng cho bạn bằng tiền mặt hoặc chuyển khoản VietQR.",
                ),
                (
                    "Tự chọn khoảng cách",
                    "Chỉ nhận khách gần, hoặc bật Về nhà để nhận chuyến cùng hướng.",
                ),
                (
                    "Chờ lâu có tính tiền",
                    f"Khách để bạn chờ quá {settings.WAIT_FREE_MINUTES} phút thì trả thêm {parts.dong(settings.WAIT_FEE_PER_MINUTE)} mỗi phút.",
                ),
                (
                    "Khách quen của bạn",
                    "Đặt mã QR ở quán quen. Khách quét mã đó thì bạn được mời trước.",
                ),
                ("Có người trực khi cần", "Nhắn hỗ trợ hoặc bấm SOS ngay trong chuyến."),
                ("Xem được từng đồng", "App ghi cước, phần của bạn và phần GoAn giữ ở mỗi chuyến."),
            ),
            "facts one",
        )
    }</div><div class="stage">{parts.photo("song-han", "", "(max-width:860px) 100vw, 560px")}{
        parts.phone("app-taixe.webp", "Màn hình nhận chuyến của tài xế")
    }</div></section>
<section class="row flip"><div><h2 class="big">Cần có gì</h2>{
        parts.ticks(
            (
                "Bằng lái ô tô còn hạn, từ hạng B",
                "CCCD gắn chip và VNeID mức 2",
                "Điện thoại Android có định vị",
                "Một buổi lên văn phòng GoAn ở Đà Nẵng",
            )
        )
    }<a class="button" href="{app}">Tải app tài xế cho Android</a></div><div class="pic">{
        parts.photo("tay-lai", "", "(max-width:860px) 100vw, 560px")
    }</div></section>
{
        _faq_section(tuple(_filled(_FAQ[1][1]))).replace('class="part qa"', 'class="part qa end"')
    }</div>"""
    return page(
        "Lái cùng GoAn, nhận chuyến lái hộ ở Đà Nẵng",
        body,
        description=f"Tài xế GoAn hưởng {share}% cước, khách trả thẳng cho bạn. Đăng ký trong app, lên văn phòng một lần.",
        css=SITE_CSS,
        src="thu-nhap.js",
        wide=True,
        here="/tai-xe",
        credit=parts.credit("tai-xe", "song-han", "tay-lai"),
    )


def _partner_form(chosen: str) -> str:
    options = "".join(
        f'<option value="{k}"{" selected" if k == chosen else ""}>{v}</option>'
        for k, v in KINDS.items()
    )
    call = contacts()
    reach = f'<div class="go">{call}</div>' if call else ""
    if not alerts.enabled():
        return f"""<section class="part end" id="dang-ky"><h2 class="big">Muốn có mã cho quán</h2>
<p>Nhắn GoAn trong app khách, mục Hỗ trợ, ghi tên và địa chỉ quán. Tài xế GoAn cũng tạo được mã ngay tại quán.</p>{reach}</section>"""
    return f"""<section class="ask end" id="dang-ky"><div><h2 class="big">Để lại số, GoAn gọi lại</h2>
<p>GoAn gọi để hẹn ngày mang mã tới và chỉ cách xem số liệu. Không mất phí.</p>{reach}</div>
<form method="post"><div class="f full"><label for="p-venue">Tên quán, gara hoặc công ty</label><input id="p-venue" name="venue" required minlength="2" maxlength="120" autocomplete="organization"></div>
<div class="f"><label for="p-kind">Loại hình</label><select id="p-kind" name="kind">{options}</select></div>
<div class="f"><label for="p-phone">Số điện thoại</label><input id="p-phone" name="phone" type="tel" inputmode="tel" required maxlength="20" autocomplete="tel"></div>
<div class="f full"><label for="p-address">Địa chỉ</label><input id="p-address" name="address" required minlength="4" maxlength="200" autocomplete="street-address"></div>
<div class="f full"><label for="p-contact">Tên người liên hệ</label><input id="p-contact" name="contact" required minlength="2" maxlength="80" autocomplete="name"></div>
<div class="f full"><label for="p-note">Ghi chú (không bắt buộc)</label><textarea id="p-note" name="note" maxlength="400"></textarea></div>
<div class="full"><button>Gửi cho GoAn</button><noscript><p>Trình duyệt đang tắt JavaScript nên chưa gửi được. Nhắn GoAn trong app, mục Hỗ trợ.</p></noscript></div><p class="say full" role="status" aria-live="polite"></p>
<p class="quiet full">GoAn chỉ dùng thông tin này để liên hệ với bạn. Xem <a href="/bao-mat">chính sách bảo mật</a>.</p></form></section>"""


@page_router.get("/doi-tac", response_class=HTMLResponse, include_in_schema=False)
async def partner_page(loai: str = "") -> HTMLResponse:
    body = f"""
{
        parts.hero(
            "Khách uống xong có người lái về",
            "Dán một mã QR ở quầy hoặc trên bàn. Khách quét là gọi được tài xế tới đúng địa chỉ quán, không phải gõ.",
            "quan",
            "Khách ăn tối ngoài trời bên sông",
            f'<div class="go"><a class="button warm" href="#dang-ky">Nhận mã cho quán</a></div><div class="plate"><img src="{parts.qr(home_url())}" alt="Mã QR mở trang GoAn" width="132" height="132"><b>Quét để có người lái về</b></div>',
        )
    }
<div class="wrap"><section class="part"><h2 class="big">Hợp với ai</h2>{
        parts.facts(
            (
                (
                    "Quán nhậu, nhà hàng",
                    "Khách ngồi thêm mà không lo đường về, bãi xe không giữ xe qua đêm.",
                ),
                (
                    "Tiệc cưới, sự kiện",
                    "Để mã ở bàn đón khách. Cả trăm người tan tiệc vẫn có chỗ gọi tài xế.",
                ),
                ("Khách sạn", "Lễ tân đặt hộ cho khách, khách chỉ cần đọc mã 4 số."),
                (
                    "Gara, rửa xe, đăng kiểm",
                    "Khách bận thì tài xế GoAn lấy xe tận nhà mang tới và chở về.",
                ),
            )
        )
    }</section>
<section class="part"><h2 class="big">Bắt đầu trong một buổi</h2>{
        parts.steps(
            (
                ("Nhận mã", "GoAn tạo mã riêng cho quán hoặc gara của bạn."),
                ("Dán ở chỗ dễ thấy", "Quầy thu ngân, bàn, cửa ra bãi xe."),
                ("Khách quét", "App mở sẵn điểm đón là quán của bạn."),
                ("Xem số liệu", "Bạn có một link riêng để xem lượt quét và số chuyến."),
            )
        )
    }</section>{_partner_form(loai)}</div>"""
    return page(
        "GoAn cho quán và gara",
        body,
        description="Dán mã QR GoAn ở quán hoặc gara để khách gọi tài xế lái hộ chỉ bằng một lần quét.",
        css=SITE_CSS,
        src="doi-tac.js" if alerts.enabled() else "",
        wide=True,
        here="/doi-tac",
        credit=parts.credit("quan"),
    )


@page_router.get("/ho-tro", response_class=HTMLResponse, include_in_schema=False)
async def help_page() -> HTMLResponse:
    groups = "".join(
        f'<section class="part qa"><div><h2 class="big">{name}</h2></div><div class="faq">{parts.questions(_filled(rows))}</div></section>'
        for name, rows in _FAQ
    ) + parts.questions_for_google(q for _, rows in _FAQ for q in _filled(rows))
    call = contacts()
    reach = f'<div class="go">{call}</div>' if call else ""
    body = f"""<section class="hero slim"><div class="wrap"><h1>Cần giúp gì?</h1>
<p>Đang trong chuyến hoặc có việc về một chuyến cụ thể thì nhắn trong app, mục Hỗ trợ. GoAn thấy ngay chuyến bạn đang nói tới.</p>{reach}</div></section>
<div class="wrap"><p class="note lift">Có nguy hiểm trước mắt: gọi <a href="tel:113">113</a> trước, rồi bấm SOS trong app.</p>{groups}
<section class="part end"><h2 class="big">Việc khác</h2><ul class="ticks plain"><li><a href="/bang-gia">Xem bảng giá</a></li><li><a href="/an-toan">GoAn kiểm tài xế thế nào</a></li><li><a href="/xoa-tai-khoan">Xoá tài khoản</a></li><li><a href="/dieu-khoan">Điều khoản sử dụng</a></li><li><a href="/bao-mat">Chính sách bảo mật</a></li></ul></section></div>"""
    return page(
        "Hỗ trợ GoAn",
        body,
        description="Câu hỏi thường gặp của khách và tài xế GoAn, cách liên hệ khi cần giúp.",
        css=SITE_CSS,
        wide=True,
        here="/ho-tro",
    )


@page_router.get("/sitemap.xml", include_in_schema=False)
async def sitemap() -> Response:
    base = base_url()
    urls = "".join(
        f"<url><loc>{base}{p}</loc></url>"
        for p in (
            "/",
            *(f"/dich-vu/{s.slug}" for s in SERVICES),
            "/bang-gia",
            "/an-toan",
            "/tai-xe",
            "/doi-tac",
            "/ho-tro",
            "/dieu-khoan",
            "/bao-mat",
            "/xoa-tai-khoan",
        )
    )
    return Response(
        f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
        media_type="application/xml",
    )


_DELETE_CSS = """
form{margin:22px 0;padding:24px;background:var(--wash);border-radius:18px}
fieldset{border:0;margin:0 0 18px;padding:0}legend,label.f{font-weight:700;padding:0;display:block;margin-bottom:6px}
.pick{display:flex;flex-wrap:wrap;gap:8px 24px}.pick label{display:flex;gap:8px;align-items:center;min-height:36px}
input[type=radio]{width:20px;height:20px;accent-color:var(--blue);margin:0}
input.t{width:100%;max-width:380px;font:inherit;padding:12px 14px;border:1.5px solid #7D93A8;border-radius:12px;background:#fff;color:var(--ink);margin-bottom:16px}
#say{margin:14px 0 0;font-weight:700}#say.bad{color:#B3261E}[hidden]{display:none!important}
"""

_DELETE_JS = """
const $=(i)=>document.getElementById(i),f=$("f"),say=(t,bad)=>{$("say").textContent=t;$("say").className=bad?"bad":""};
const call=async(path,body,token,key)=>{const h={"Content-Type":"application/json"};if(token)h.Authorization="Bearer "+token;if(key)h["Idempotency-Key"]=key;
let r;try{r=await fetch("/api/v1"+path,{method:"POST",headers:h,body:JSON.stringify(body)})}catch{throw new Error("Mất kết nối. Kiểm tra mạng rồi bấm lại.")}
if(r.status===204)return null;const j=await r.json().catch(()=>({}));if(!r.ok){const e=new Error((j.error&&j.error.message)||"Thông tin chưa đúng, kiểm tra lại.");e.code=j.error&&j.error.code;throw e}return j};
const role=()=>f.elements.role.value,by=()=>f.elements.by?f.elements.by.value:"email";
const contact=()=>by()==="phone"?{phone:$("who").value.trim()}:{email:$("who").value.trim()};
const paint=()=>{const p=by()==="phone";$("wl").textContent=p?"Số điện thoại đã đăng ký":"Gmail đã đăng ký";$("who").type=p?"tel":"email";$("who").autocomplete=p?"tel":"email"};
f.addEventListener("change",(e)=>{if(e.target.name==="by"){$("who").value="";paint()}});paint();
let sent=false,tokens=null;const key=crypto.randomUUID?crypto.randomUUID():String(Date.now())+Math.random();
f.addEventListener("submit",async(e)=>{e.preventDefault();const b=$("go");b.disabled=true;say("Đang gửi…");
try{if(!sent){await call(by()==="phone"?"/public/auth/request-otp":"/public/auth/email/request",contact());sent=true;$("two").hidden=false;$("one").disabled=true;$("code").required=true;$("code").focus();b.textContent="Gửi yêu cầu xoá";say(by()==="phone"?"Đã gửi mã vào tin nhắn. Nhập mã để tiếp tục.":"Đã gửi mã vào Gmail. Nhập mã để tiếp tục.")}
else{const r=role();if(!tokens)tokens=await call(by()==="phone"?"/public/auth/verify-otp":"/public/auth/email/verify",{...contact(),otp:$("code").value.trim(),role:r});
const t=await call("/"+r+"/support/tickets",{subject:"Yêu cầu xoá tài khoản",category:"other",priority:"normal",body:(r==="driver"?"Tài xế":"Khách")+" yêu cầu xoá tài khoản và dữ liệu cá nhân từ trang web."},tokens.access_token,key);
call("/public/auth/logout",{refresh_token:tokens.refresh_token}).catch(()=>{});
$("two").hidden=true;b.hidden=true;$("one").hidden=true;say("Đã nhận yêu cầu "+t.code+". GoAn sẽ liên hệ xác nhận trước khi xoá.")}}
catch(x){say(x.code==="signup_required"?"Mã đúng, nhưng không có tài khoản "+(role()==="driver"?"tài xế":"khách")+" nào dùng thông tin này.":x.message,true)}
finally{b.disabled=false}});
$("again").addEventListener("click",()=>{sent=false;tokens=null;$("one").disabled=false;$("two").hidden=true;$("code").value="";$("code").required=false;$("go").textContent="Gửi mã cho tôi";say("");$("who").focus()});
"""


@page_router.get("/xoa-tai-khoan", response_class=HTMLResponse, include_in_schema=False)
async def delete_account_page() -> HTMLResponse:
    by_sms = settings.DEBUG or settings.SMS_PROVIDER != "log"
    by_email = email_login.enabled()
    ways = "".join(
        f'<label><input type="radio" name="by" value="{v}"{" checked" if i == 0 else ""}>{t}</label>'
        for i, (v, t) in enumerate(
            [
                (v, t)
                for v, t, on in (("email", "Gmail", by_email), ("phone", "Số điện thoại", by_sms))
                if on
            ]
        )
    )
    in_app = "<p>Trong app: mở Tài khoản, vào Đăng nhập và bảo mật, bấm Yêu cầu xoá tài khoản.</p>"
    form = f"""<form id="f"><fieldset id="one"><fieldset><legend>Tài khoản cần xoá</legend><div class="pick">
<label><input type="radio" name="role" value="rider" checked>Khách đặt xe</label><label><input type="radio" name="role" value="driver">Tài xế</label></div></fieldset>
<fieldset><legend>Bạn đăng nhập bằng</legend><div class="pick">{ways}</div></fieldset>
<label class="f" id="wl" for="who">Gmail đã đăng ký</label><input class="t" id="who" type="email" required maxlength="254"></fieldset>
<div id="two" hidden><label class="f" for="code">Mã 6 số</label><input class="t" id="code" inputmode="numeric" autocomplete="one-time-code" maxlength="8"><p><a href="#f" id="again">Đổi thông tin hoặc gửi lại mã</a></p></div>
<button id="go">Gửi mã cho tôi</button><p id="say" role="status" aria-live="polite"></p></form>"""
    phone_only = (
        ""
        if by_sms
        else "<p>Tài khoản chỉ đăng ký bằng số điện thoại thì gửi yêu cầu trong app. Trang này chưa gửi được mã tới số điện thoại.</p>"
    )
    body = f"""<h1>Xoá tài khoản GoAn</h1>
<p>Dùng trang này khi bạn đã gỡ app khách hoặc app tài xế GoAn. Chúng tôi gửi một mã để chắc chắn bạn là chủ tài khoản.</p>
{form if ways else ""}{phone_only}
<h2>Khi còn app trên máy</h2>{in_app}
<h2>Những gì bị xoá</h2><p>Họ tên, số điện thoại, Gmail, ảnh đại diện, thông tin xe, người liên hệ khẩn cấp, địa điểm đã lưu, ví đã liên kết. Với tài xế: thêm giấy tờ, ảnh chân dung, số CCCD, tài khoản ngân hàng. Voucher, thẻ quà và hạng thành viên cũng mất. Xoá rồi thì không khôi phục được.</p>
<h2>Những gì còn giữ</h2><p>Lịch sử chuyến, thanh toán và hợp đồng tài xế đã ký, vì pháp luật về kế toán và hợp đồng yêu cầu lưu giữ. Hồ sơ chuyến và thanh toán không còn gắn tên hay số điện thoại của bạn. Tin nhắn trong chuyến được ẩn danh sau 12 tháng, tin nhắn với hỗ trợ sau 24 tháng.</p>
<h2>Trước khi xoá</h2><p>GoAn liên hệ xác nhận với bạn. Chuyến đang chạy phải kết thúc. Tài xế cần nộp hết hoa hồng còn nợ và nhận lại tiền trong ví, tiền ký quỹ.</p>"""
    return page(
        "Xoá tài khoản GoAn",
        body,
        description="Yêu cầu xoá tài khoản và dữ liệu cá nhân trên GoAn, không cần cài app.",
        css=_DELETE_CSS,
        script=_DELETE_JS if ways else "",
        here="/xoa-tai-khoan",
        nonce=secrets.token_urlsafe(16),
    )


for _route in page_router.routes:
    cast(Route, _route).methods.add("HEAD")  # type: ignore[union-attr]


async def not_found_page(request: Request, exc: Exception) -> Response:
    status = getattr(exc, "status_code", 404)
    path = request.url.path
    wants_page = "text/html" in request.headers.get("accept", "")
    if status != 404 or path.startswith(("/api/", "/ws", "/static/")) or not wants_page:
        return await http_exception_handler(request, cast(HTTPException, exc))
    return page(
        "Không có trang này",
        f'<h1>Không có trang này</h1><p>Địa chỉ có thể đã đổi hoặc gõ thiếu.</p><p><a class="button" href="{home_url()}">Về trang chủ GoAn</a></p>',
        status=404,
        private=True,
    )
