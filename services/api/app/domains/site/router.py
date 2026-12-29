import secrets
from html import escape
from typing import cast

import segno
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import HTMLResponse
from starlette.routing import Route

from app.config import settings
from app.domains.auth import email_login
from app.domains.onboarding.legal import _DOCS, UPDATED
from app.domains.site.layout import asset, base_url, contacts, home_url, page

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
    return page(title, f'<h1>{title}</h1><p class="quiet">Cập nhật {UPDATED}</p>{body}')


_HOME_CSS = """
.hero{position:relative;background:var(--night);color:#fff;overflow:hidden;height:min(680px,calc(100svh - 68px));min-height:560px}
.hero .sky{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:72% 100%}
.hero:before{content:"";position:absolute;z-index:1;inset:0 auto 22% 0;width:58%;background:linear-gradient(90deg,var(--night) 45%,transparent);-webkit-mask-image:linear-gradient(#000 45%,transparent);mask-image:linear-gradient(#000 45%,transparent)}
.hero .lane{position:absolute;left:0;bottom:8%;width:200%;height:17.2%;background-repeat:repeat-x;background-position:0 100%;background-size:auto 100%;animation:lane 60s linear infinite}
.hero .car{position:absolute;bottom:3.2%;left:max(24px,calc(50% - 60px));height:15%;width:auto}
@keyframes lane{to{transform:translateX(-50%)}}
.hero .wrap{position:relative;z-index:2;padding-top:clamp(44px,9vh,92px)}
.hero h1{font-size:clamp(42px,6.2vw,76px);line-height:1.04;letter-spacing:-.03em;margin:0 0 18px;max-width:9.5em}
.hero p{font-size:20px;color:#D6E7F6;max-width:31em;margin:0 0 26px}
.go{display:flex;flex-wrap:wrap;align-items:center;gap:14px 24px}
.warm{background:var(--road);color:#1C0D03}.warm:hover{background:#FF8A42}
.hero .go a:not(.button){color:#fff;font-weight:700;text-underline-offset:4px}
.kinds{display:grid;grid-template-columns:repeat(4,1fr);border-bottom:1px solid var(--line)}
.kinds div{padding:34px 28px 34px 0}.kinds div+div{padding-left:28px;border-left:1px solid var(--line)}
.kinds img{width:64px;height:64px;object-fit:contain;display:block;margin-bottom:12px}
.kinds h2{font-size:20px;margin:0 0 4px}.kinds p{margin:0;color:var(--soft);font-size:16px}
.big{font-size:clamp(30px,4vw,46px);line-height:1.1;letter-spacing:-.025em;margin:0 0 16px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:clamp(32px,7vw,96px);align-items:center;padding:clamp(56px,8vw,104px) 0 0}
.row p{color:var(--soft);font-size:18px;max-width:33em}
.row.flip>:first-child{order:2}
.phone{justify-self:center;width:min(320px,82%);border-radius:40px;border:9px solid #10243A;overflow:hidden;background:#10243A;aspect-ratio:390/760}
.phone img{display:block;width:100%;height:100%;object-fit:cover;object-position:top}
.stage{background:var(--wash);border-radius:28px;display:grid;place-items:center;padding:44px 0 0;overflow:hidden;height:520px;align-items:start}
.stage.warmbg{background:#FDE9DC}
.ticks{list-style:none;margin:0 0 24px;padding:0;display:grid;gap:12px;font-size:18px}
.ticks li{padding-left:34px;position:relative}
.ticks li:before{content:"";position:absolute;left:2px;top:6px;width:16px;height:9px;border:solid var(--blue);border-width:0 0 3.5px 3.5px;transform:rotate(-45deg)}
.safe{background:var(--deep);color:#fff;margin-top:clamp(64px,9vw,120px);padding:clamp(56px,7vw,88px) 0}
.safe .big{max-width:14em}
.safe dl{display:grid;grid-template-columns:repeat(2,1fr);gap:0 64px;margin:28px 0 0}
.safe dl div{padding:20px 0;border-top:1px solid #2C5C87}
.safe dt{font-weight:800;font-size:20px;margin-bottom:4px}.safe dd{margin:0;color:#CFE1F1}
.join{display:grid;grid-template-columns:1fr 1fr;gap:20px;padding:clamp(56px,8vw,104px) 0 0}
.join a{display:grid;grid-template-columns:1fr auto;gap:12px;align-items:center;border-radius:24px;padding:34px;text-decoration:none;color:var(--ink);background:var(--wash)}
.join a:last-child{background:#FDE9DC}
.join h2{margin:0 0 6px;font-size:26px}.join p{margin:0 0 14px;color:var(--soft)}
.join span{font-weight:700;color:var(--blue);text-decoration:underline;text-underline-offset:4px}
.join a:hover span{color:var(--deep)}
.join img{width:112px;height:112px;object-fit:contain}
.apps{padding:clamp(56px,8vw,104px) 0;scroll-margin-top:60px}
.apps .two{display:grid;grid-template-columns:1fr 1fr;gap:0 64px;margin-top:28px}
.app{display:grid;grid-template-columns:148px 1fr;gap:24px;align-items:center;padding:24px 0;border-top:1px solid var(--line)}
.app img{width:148px;height:148px;display:block}
.app h3{margin:0 0 4px;font-size:21px}.app p{margin:0 0 14px;color:var(--soft);font-size:16px}
.lead{background:var(--deep);color:#fff;overflow:hidden}
.lead .wrap{display:grid;grid-template-columns:1.1fr .9fr;gap:40px;align-items:center;min-height:480px}
.lead h1{font-size:clamp(38px,5.4vw,64px);line-height:1.06;letter-spacing:-.03em}
.lead p{font-size:19px;color:#D6E7F6;max-width:32em;margin-bottom:24px}
.lead .phone{align-self:end;border-bottom:0;border-radius:40px 40px 0 0;aspect-ratio:390/560;margin-top:52px}
.plate{justify-self:center;background:#fff;color:var(--ink);border-radius:20px;padding:22px 22px 18px;display:grid;justify-items:center;gap:8px;width:280px;font-size:18px}.plate img{width:236px;height:236px}
.steps{list-style:none;counter-reset:s;margin:28px 0 0;padding:0;display:grid;grid-template-columns:repeat(4,1fr);gap:28px}
.steps li{counter-increment:s;border-top:4px solid var(--road);padding-top:16px}
.steps li:before{content:counter(s) ".";font-weight:800;color:var(--soft);display:block}
.steps h3{margin:2px 0 4px;font-size:20px}.steps p{margin:0;color:var(--soft);font-size:16px}
.part{padding:clamp(56px,7vw,88px) 0 0}.part:last-child{padding-bottom:clamp(56px,7vw,88px)}
.facts{display:grid;grid-template-columns:repeat(2,1fr);gap:0 64px;margin:24px 0 0}
.facts div{border-top:1px solid var(--line);padding:18px 0}.facts dt{font-weight:800;font-size:19px}.facts dd{margin:2px 0 0;color:var(--soft)}
.faq details{border-bottom:1px solid var(--line)}
.faq summary{cursor:pointer;font-weight:700;font-size:18px;padding:16px 34px 16px 0;list-style:none;position:relative}
.faq summary::-webkit-details-marker{display:none}
.faq summary:after{content:"";position:absolute;right:6px;top:24px;width:9px;height:9px;border:solid var(--blue);border-width:0 2.5px 2.5px 0;transform:rotate(45deg)}
.faq details[open] summary:after{transform:rotate(225deg);top:28px}
.faq details p{color:var(--soft);max-width:44em}
@media (max-width:860px){
.hero:before{display:none}.hero{height:auto;min-height:0;padding-bottom:300px}.hero .sky{object-position:78% 100%;height:auto;top:auto;bottom:0;height:330px}
.hero .wrap{padding-top:36px}.hero p{font-size:18px}.hero .car{height:44px;bottom:12px;left:24px}.hero .lane{height:56px;bottom:26px}
.kinds{grid-template-columns:1fr 1fr}.kinds div,.kinds div+div{padding:22px 12px 22px 0;border-left:0}.kinds div:nth-child(even){padding-left:12px}
.row,.join,.apps .two,.lead .wrap,.safe dl,.facts{grid-template-columns:minmax(0,1fr)}.row.flip>:first-child{order:0}
.stage{height:440px}.lead .wrap{padding-top:36px;gap:20px}.lead .phone{margin-top:0;width:260px}.plate{width:220px;margin-bottom:32px;font-size:16px}.plate img{width:176px;height:176px}
.steps{grid-template-columns:1fr}.app{grid-template-columns:104px 1fr;gap:18px}.app img{width:104px;height:104px}.join a{padding:26px 22px}.join img{width:78px;height:78px}
}
@media (prefers-reduced-motion:reduce){.hero .lane{animation:none}}
"""


def _qr(url: str) -> str:
    return segno.make(url, error="m", micro=False).svg_data_uri(scale=4, border=2, dark="#10243A")


def _apps() -> str:
    rows = "".join(
        f"""<div class="app"><img src="{_qr(url)}" alt="Mã QR tải {name}"><div><h3>{name}</h3><p>{text}</p><a class="button" href="{escape(url, quote=True)}">Tải cho Android</a></div></div>"""
        for name, text, url in (
            (
                "App khách",
                "Đặt tài xế, theo dõi chuyến, gọi và nhắn tin.",
                settings.APP_RIDER_ANDROID_URL,
            ),
            ("App tài xế", "Đăng ký, nhận chuyến, xem thu nhập.", settings.APP_DRIVER_ANDROID_URL),
        )
    )
    return f"""<section class="apps" id="tai-app"><div class="wrap"><h2 class="big">Tải app GoAn</h2>
<p class="quiet">Đang xem trên máy tính thì đưa camera điện thoại vào mã. Bản cho iPhone đang hoàn thiện.</p><div class="two">{rows}</div></div></section>"""


def _phone(name: str, alt: str) -> str:
    return f'<div class="phone"><img src="{asset(name)}" alt="{alt}" loading="lazy" width="390" height="844"></div>'


@page_router.get("/", response_class=HTMLResponse, include_in_schema=False)
@page_router.get("/gioi-thieu", response_class=HTMLResponse, include_in_schema=False)
async def home_page() -> HTMLResponse:
    kinds = "".join(
        f'<div><img src="{asset(f"hinh-{i}.webp")}" alt="" width="64" height="64"><h2>{t}</h2><p>{p}</p></div>'
        for i, t, p in (
            ("home", "Lái hộ về nhà", "Tài xế lái xe của bạn, đưa cả bạn lẫn xe về."),
            ("calendar", "Hẹn giờ", "Biết trước mấy giờ tan tiệc thì hẹn tài xế từ sớm."),
            ("users", "Đặt hộ", "Gọi tài xế cho bố, cho sếp, cho bạn đang ở quán."),
            ("car", "Đưa xe đi việc", "Rửa xe, bảo dưỡng, đăng kiểm rồi trả xe tận nhà."),
        )
    )
    body = f"""
<section class="hero"><img class="sky" src="{asset("canh-bg.webp")}" alt="Cầu Rồng Đà Nẵng về đêm" width="2460" height="1056" fetchpriority="high">
<div class="lane" style="background-image:url({asset("canh-near.webp")})"></div><img class="car" src="{asset("canh-car.webp")}" alt="" width="666" height="156">
<div class="wrap"><h1>Uống rồi thì để GoAn lái</h1>
<p>Tài xế tới tận quán, cầm lái chính chiếc xe của bạn, đưa cả bạn lẫn xe về nhà. Sáng mai khỏi quay lại lấy xe.</p>
<div class="go"><a class="button warm" href="#tai-app">Tải app đặt tài xế</a><a href="/tai-xe">Lái cùng GoAn</a></div></div></section>
<div class="wrap"><section class="kinds" aria-label="Dịch vụ">{kinds}</section>
<section class="row"><div><h2 class="big">Thấy giá rồi mới đặt</h2><p>Chọn điểm đón và điểm về, app hiện giá ngay. Lưu địa chỉ nhà một lần, lần sau chỉ cần một chạm.</p>
<ul class="ticks"><li>Trả tiền mặt hoặc chuyển khoản khi về tới nơi</li><li>Xem trước từng khoản trong giá</li><li>Áp mã ưu đãi ngay lúc đặt</li></ul></div>
<div class="stage">{_phone("app-gia.webp", "Màn hình đặt tài xế, hiện giá trước khi đặt")}</div></section>
<section class="row flip"><div><h2 class="big">Biết tài xế đang ở đâu, xe đang tới đâu</h2><p>Theo dõi trên bản đồ từ lúc tài xế nhận chuyến tới khi về nhà. Gọi và nhắn tin ngay trong app.</p>
<ul class="ticks"><li>Gửi link chuyến cho người nhà, họ mở bằng trình duyệt</li><li>Có gì không ổn thì nhắn hỗ trợ ngay trong chuyến</li></ul></div>
<div class="stage warmbg">{_phone("app-chuyen.webp", "Màn hình theo dõi chuyến đang chạy")}</div></section></div>
<section class="safe"><div class="wrap"><h2 class="big">Giao chìa khoá cho người lạ thì phải kỹ</h2>
<dl><div><dt>Tài xế gặp trực tiếp mới được chạy</dt><dd>Lên văn phòng đối chiếu CCCD, bằng lái bản gốc, VNeID và lái thử.</dd></div>
<div><dt>Đúng người mới bắt đầu được</dt><dd>Gặp nhau thì quét mã. Mã không khớp với chuyến thì chuyến không chạy.</dd></div>
<div><dt>Chụp xe trước khi đi</dt><dd>Ảnh tình trạng xe lưu trong app. Nhận lại xe thấy khác thì báo trong {settings.HANDOVER_DISPUTE_WINDOW_HOURS} giờ.</dd></div>
<div><dt>Nút SOS trong mọi chuyến</dt><dd>Bấm là tổng đài GoAn thấy vị trí của bạn ngay.</dd></div></dl></div></section>
<div class="wrap"><section class="join">
<a href="/tai-xe"><div><h2>Có bằng lái ô tô?</h2><p>Chạy buổi tối, tự chọn khoảng cách nhận khách.</p><span>Xem cách đăng ký</span></div><img src="{asset("hinh-steering.webp")}" alt="" width="112" height="112"></a>
<a href="/doi-tac"><div><h2>Có quán, có gara?</h2><p>Dán một mã QR để khách quét là gọi được tài xế.</p><span>Xem cách hợp tác</span></div><img src="{_qr(home_url())}" alt="" width="112" height="112"></a></section></div>
{_apps()}"""
    return page(
        "GoAn, lái hộ đưa bạn và xe về nhà",
        body,
        description="Tài xế GoAn tới tận nơi ở Đà Nẵng, lái chính xe của bạn đưa bạn về nhà. Thấy giá trước khi đặt.",
        css=_HOME_CSS,
        wide=True,
        here="/",
    )


@page_router.get("/tai-xe", response_class=HTMLResponse, include_in_schema=False)
async def driver_page() -> HTMLResponse:
    share = f"{settings.DRIVER_FARE_SHARE * 100:.0f}"
    app = escape(settings.APP_DRIVER_ANDROID_URL, quote=True)
    wait = f"{int(settings.WAIT_FEE_PER_MINUTE):,}".replace(",", ".")
    body = f"""
<section class="lead"><div class="wrap"><div><h1>Bạn nhận {share}% cước mỗi chuyến</h1>
<p>Lái xe của khách về nhà họ. Bạn bật app lúc nào rảnh, nghỉ lúc nào cũng được.</p>
<div class="go"><a class="button warm" href="{app}">Tải app tài xế cho Android</a></div></div>{_phone("app-taixe.webp", "Màn hình nhận chuyến của tài xế")}</div></section>
<div class="wrap"><section class="part"><h2 class="big">Từ đăng ký tới chuyến đầu tiên</h2><ol class="steps">
<li><h3>Đăng ký trong app</h3><p>Bằng số điện thoại hoặc Gmail. Chụp CCCD, bằng lái hoặc lấy ảnh từ VNeID.</p></li>
<li><h3>GoAn gọi video</h3><p>Nhân viên xem giấy tờ và gọi bạn vài phút.</p></li>
<li><h3>Lên văn phòng một lần</h3><p>Mang giấy tờ gốc, đối chiếu VNeID, chụp chân dung, lái thử, ký hợp đồng.</p></li>
<li><h3>Nhập mã rồi chạy</h3><p>Nhận mã kích hoạt tại chỗ, nhập vào app là nhận được chuyến.</p></li></ol></section>
<section class="part"><h2 class="big">Bạn được gì khi chạy</h2><dl class="facts">
<div><dt>Tiền tới tay ngay</dt><dd>Khách trả thẳng cho bạn bằng tiền mặt hoặc chuyển khoản VietQR.</dd></div>
<div><dt>Tự chọn khoảng cách</dt><dd>Chỉ nhận khách gần, hoặc bật Về nhà để nhận chuyến cùng hướng.</dd></div>
<div><dt>Chờ lâu có tính tiền</dt><dd>Khách để bạn chờ quá {settings.WAIT_FREE_MINUTES} phút thì trả thêm {wait}đ mỗi phút.</dd></div>
<div><dt>Khách quen của bạn</dt><dd>Đặt mã QR ở quán quen. Khách quét mã đó thì bạn được mời trước.</dd></div>
<div><dt>Có người trực khi cần</dt><dd>Nhắn hỗ trợ hoặc bấm SOS ngay trong chuyến.</dd></div>
<div><dt>Xem được từng đồng</dt><dd>App ghi cước, phần của bạn và phần GoAn giữ ở mỗi chuyến.</dd></div></dl></section>
<section class="part"><h2 class="big">Cần có gì</h2><ul class="ticks"><li>Bằng lái ô tô còn hạn, từ hạng B</li><li>CCCD gắn chip và VNeID mức 2</li><li>Điện thoại Android có định vị</li><li>Một buổi lên văn phòng GoAn ở Đà Nẵng</li></ul>
<a class="button" href="{app}">Tải app tài xế cho Android</a></section></div>"""
    return page(
        "Lái cùng GoAn, nhận chuyến lái hộ ở Đà Nẵng",
        body,
        description=f"Tài xế GoAn hưởng {share}% cước, khách trả thẳng cho bạn. Đăng ký trong app, lên văn phòng một lần.",
        css=_HOME_CSS,
        wide=True,
        here="/tai-xe",
    )


@page_router.get("/doi-tac", response_class=HTMLResponse, include_in_schema=False)
async def partner_page() -> HTMLResponse:
    call = contacts()
    ask = (
        f'<p>Gọi hoặc viết cho GoAn để nhận mã.</p><div class="go">{call}</div>'
        if call
        else "<p>Nhắn GoAn trong app khách, mục Hỗ trợ, ghi tên và địa chỉ quán. Tài xế GoAn cũng tạo được mã ngay tại quán.</p>"
    )
    body = f"""
<section class="lead"><div class="wrap"><div><h1>Khách uống xong có người lái về</h1>
<p>Dán một mã QR ở quầy hoặc trên bàn. Khách quét là gọi được tài xế tới đúng địa chỉ quán, không phải gõ.</p></div>
<div class="plate"><img src="{_qr(home_url())}" alt="Mã QR mở trang GoAn" width="220" height="220"><b>Quét để có người lái về</b></div></div></section>
<div class="wrap"><section class="part"><h2 class="big">Bắt đầu trong một buổi</h2><ol class="steps">
<li><h3>Nhận mã</h3><p>GoAn tạo mã riêng cho quán hoặc gara của bạn.</p></li>
<li><h3>Dán ở chỗ dễ thấy</h3><p>Quầy thu ngân, bàn, cửa ra bãi xe.</p></li>
<li><h3>Khách quét</h3><p>App mở sẵn điểm đón là quán của bạn.</p></li>
<li><h3>Xem số liệu</h3><p>Bạn có một link riêng để xem lượt quét và số chuyến.</p></li></ol></section>
<section class="part"><h2 class="big">Hợp với ai</h2><dl class="facts">
<div><dt>Quán nhậu, nhà hàng, tiệc cưới</dt><dd>Khách ngồi thêm mà không lo đường về, bãi xe không giữ xe qua đêm.</dd></div>
<div><dt>Gara, rửa xe, đăng kiểm</dt><dd>Khách bận thì tài xế GoAn lấy xe tận nhà mang tới và chở về.</dd></div></dl></section>
<section class="part"><h2 class="big">Muốn có mã cho quán</h2>{ask}</section></div>"""
    return page(
        "GoAn cho quán và gara",
        body,
        description="Dán mã QR GoAn ở quán hoặc gara để khách gọi tài xế lái hộ chỉ bằng một lần quét.",
        css=_HOME_CSS,
        wide=True,
        here="/doi-tac",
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
                "Theo quãng đường, có cộng thêm vào giờ khuya và giờ cao điểm. App hiện đủ từng khoản trước khi bạn đặt.",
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
                "Gửi giấy tờ trong app khoảng 10 phút. Sau đó GoAn gọi video và hẹn bạn lên văn phòng một lần.",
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


@page_router.get("/ho-tro", response_class=HTMLResponse, include_in_schema=False)
async def help_page() -> HTMLResponse:
    share = settings.DRIVER_FARE_SHARE * 100
    fill = {
        "hours": settings.HANDOVER_DISPUTE_WINDOW_HOURS,
        "share": f"{share:.0f}",
        "fee": f"{100 - share:.0f}",
    }
    groups = "".join(
        f"<h2>{name}</h2>"
        + "".join(
            f"<details><summary>{q}</summary><p>{a.format(**fill)}</p></details>" for q, a in rows
        )
        for name, rows in _FAQ
    )
    call = contacts()
    reach = f'<div class="go">{call}</div>' if call else ""
    body = f"""<h1>Cần giúp gì?</h1>
<p>Đang trong chuyến hoặc có việc về một chuyến cụ thể thì nhắn trong app, mục Hỗ trợ. GoAn thấy ngay chuyến bạn đang nói tới.</p>{reach}
<p class="note">Có nguy hiểm trước mắt: gọi 113 trước, rồi bấm SOS trong app.</p>
<div class="faq">{groups}</div>
<h2>Việc khác</h2><p><a href="/xoa-tai-khoan">Xoá tài khoản</a>, <a href="/dieu-khoan">điều khoản sử dụng</a>, <a href="/bao-mat">chính sách bảo mật</a>.</p>"""
    return page(
        "Hỗ trợ GoAn",
        body,
        description="Câu hỏi thường gặp của khách và tài xế GoAn, cách liên hệ khi cần giúp.",
        css=_HOME_CSS,
        here="/ho-tro",
    )


@page_router.get("/sitemap.xml", include_in_schema=False)
async def sitemap() -> Response:
    base = base_url()
    urls = "".join(
        f"<url><loc>{base}{p}</loc></url>"
        for p in (
            "/",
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
