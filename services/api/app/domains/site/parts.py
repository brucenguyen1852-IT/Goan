import json
from collections.abc import Iterable
from html import escape

import segno

from app.config import settings
from app.core.money import vnd
from app.domains.site.layout import asset
from app.integrations import google_maps


def dong(value: object) -> str:
    return f"{int(vnd(value)):,}".replace(",", ".") + "đ"  # type: ignore[arg-type]


def number(value: object) -> str:
    return f"{float(str(value)):g}".replace(".", ",")


def qr(url: str) -> str:
    return segno.make(url, error="m", micro=False).svg_data_uri(scale=4, border=2, dark="#10243A")


PHOTOS = {
    "cau-rong": (2200, 1238, "Supanut Arunoprayote", "center 60%"),
    "ghe-sau": (1600, 1200, "Alan Kayyanickal", "center 45%"),
    "chia-khoa": (1200, 1800, "Mehmet Talha Onuk", "center 52%"),
    "tai-xe": (1600, 1067, "Adrian Ordonez", "40% center"),
    "den-long": (1200, 1600, "Prakhar P", "center 55%"),
    "gara": (1600, 1067, "Bharat Vishawakarma", "70% center"),
    "song-han": (1600, 1200, "Long Vu", "center 60%"),
    "dat-ho": (1200, 1500, "Levon Vardanyan", "center 40%"),
    "tay-lai": (1600, 1214, "Braulio Corona", "center 40%"),
    "quan": (1600, 900, "Diego Mattevi", "center"),
}


def credit(*names: str) -> str:
    others = ", ".join(PHOTOS[n][2] for n in names if n != "cau-rong")
    return f"Người và xe trong ảnh chỉ để minh hoạ. Ảnh từ Unsplash: {others}." if others else ""


def photo(name: str, alt: str = "", sizes: str = "100vw", first: bool = False) -> str:
    width, height, _, focus = PHOTOS[name]
    big, mid, small = (asset(f"anh-{name}{size}.webp") for size in ("", "-vua", "-nho"))
    load = 'fetchpriority="high"' if first else 'loading="lazy"'
    return f'<img class="shot" src="{small}" srcset="{small} 760w, {mid} 1180w, {big} {width}w" sizes="{sizes}" alt="{alt}" width="{width}" height="{height}" style="object-position:{focus}" {load}>'


def hero(title: str, text: str, name: str, alt: str, inside: str = "", kind: str = "") -> str:
    return f"""<section class="hero {kind}">{photo(name, alt, "(max-width:860px) 100vw, 72vw", True)}<div class="wrap"><h1>{title}</h1><p>{text}</p>{inside}</div></section>"""


def phone(name: str, alt: str) -> str:
    return f'<div class="phone"><img src="{asset(name)}" alt="{alt}" loading="lazy" width="390" height="844"></div>'


def ticks(items: tuple[str, ...]) -> str:
    return '<ul class="ticks">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def steps(items: tuple[tuple[str, str], ...], kind: str = "steps") -> str:
    return (
        f'<ol class="{kind}">'
        + "".join(f"<li><h3>{t}</h3><p>{p}</p></li>" for t, p in items)
        + "</ol>"
    )


def facts(items: tuple[tuple[str, str], ...], kind: str = "facts") -> str:
    return (
        f'<dl class="{kind}">'
        + "".join(f"<div><dt>{t}</dt><dd>{p}</dd></div>" for t, p in items)
        + "</dl>"
    )


def for_google(kind: str, **data: object) -> str:
    text = json.dumps({"@context": "https://schema.org", "@type": kind, **data}, ensure_ascii=False)
    safe = text.replace("<", "\\u003c")
    return f'<script type="application/ld+json">{safe}</script>'


def questions(rows: Iterable[tuple[str, str]]) -> str:
    return "".join(f"<details><summary>{q}</summary><p>{a}</p></details>" for q, a in rows)


def questions_for_google(rows: Iterable[tuple[str, str]]) -> str:
    return for_google(
        "FAQPage",
        mainEntity=[
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in rows
        ],
    )


def business() -> str:
    base = settings.PUBLIC_BASE_URL.rstrip("/")
    known = {
        "legalName": settings.COMPANY_NAME,
        "telephone": settings.COMPANY_HOTLINE,
        "email": settings.COMPANY_EMAIL,
        "address": settings.COMPANY_ADDRESS,
    }
    return for_google(
        "LocalBusiness",
        name="GoAn",
        description="Dịch vụ lái hộ ở Đà Nẵng: tài xế lái chính xe của bạn, đưa cả bạn lẫn xe về nhà.",
        url=f"{base}/",
        logo=f"{base}{asset('bieu-tuong.png')}",
        image=f"{base}{asset('chia-se.jpg')}",
        areaServed={"@type": "City", "name": "Đà Nẵng"},
        currenciesAccepted="VND",
        **{k: v for k, v in known.items() if v},
    )


def ride_note() -> str:
    return (
        "Đây là giá dự tính, tới nơi tính lại theo chuyến chạy thật. "
        f"Tài xế phải đi xa hơn {number(settings.PICKUP_FREE_RADIUS_KM)} km để đón thì cộng {dong(settings.PICKUP_SURCHARGE_AMOUNT)}. "
        f"Chờ quá {settings.WAIT_FREE_MINUTES} phút thì {dong(settings.WAIT_FEE_PER_MINUTE)} mỗi phút."
    )


def errand_note() -> str:
    return (
        f"Đã gồm {settings.ERRAND_FREE_WAIT_MINUTES} phút chờ tại nơi làm việc, quá thì {dong(settings.ERRAND_WAIT_FEE_PER_MINUTE)} mỗi phút. "
        "Phí của gara, trạm bạn trả riêng cho họ."
    )


def booker(kind: str = "ride", later: bool = False) -> str:
    def place(key: str, label: str, hint: str) -> str:
        return (
            f'<div class="f"><label for="b-{key}" data-i="{key}-label">{label}</label>'
            f'<input id="b-{key}" data-i="{key}" type="text" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-controls="b-{key}-list" autocomplete="off" spellcheck="false" maxlength="160" placeholder="{hint}">'
            f'<div class="list" data-i="{key}-list" hidden><ul id="b-{key}-list" role="listbox" aria-label="Địa chỉ gợi ý"></ul><p></p></div></div>'
        )

    ride = kind == "ride"
    key = settings.GOOGLE_MAPS_WEB_KEY if google_maps.web_enabled() else ""
    return f"""<section class="book" id="xem-gia" aria-label="Xem giá trước" data-kind="{kind}"{" data-later=1" if later else ""} data-open="{settings.ERRAND_START_HOUR}" data-close="{settings.ERRAND_END_HOUR}" data-ride-note="{ride_note()}" data-errand-note="{errand_note()}" data-key="{escape(key)}" data-map="{asset("ban-do-google.js" if key else "ban-do.js")}" data-lib="{asset("maplibre/maplibre-gl.js")}" data-worker="{asset("maplibre/maplibre-gl-worker.js")}" data-style="{asset("ban-do.json")}">
<div class="kind"><button type="button" value="ride" aria-pressed="{str(ride).lower()}">Lái hộ về nhà</button><button type="button" value="errand" aria-pressed="{str(not ride).lower()}">Đưa xe đi việc</button></div>
<form method="post">{place("from", "Đón ở đâu", "Tên quán hoặc địa chỉ")}{place("to", "Về đâu", "Địa chỉ nhà bạn")}
<div class="f"><label for="b-when">Lúc nào</label><select id="b-when" data-i="when"><option value="">Đi ngay</option></select></div><button>Xem giá</button></form>
<p class="say" data-i="say" role="status" aria-live="polite"></p>
<div class="map" data-i="map" hidden><div data-i="canvas"></div><p data-i="hint" aria-live="polite"></p></div>
<div class="price" data-i="price" hidden><div class="sum" aria-live="polite"><b data-i="sum"></b><span data-i="trip"></span></div>
<div><dl data-i="lines"></dl><p data-i="band"></p></div><div class="go"><a class="button warm" href="#tai-app">Tải app để đặt</a></div></div>
<noscript><p class="say">Trình duyệt đang tắt JavaScript nên chưa xem giá ở đây được. Mở app GoAn để xem.</p></noscript></section>"""


def apps() -> str:
    rows = "".join(
        f"""<div class="app"><img src="{qr(settings.PUBLIC_BASE_URL.rstrip("/") + url)}" alt="Mã QR tải {name}" width="148" height="148"><div><h3>{name}</h3><p>{text}</p><a class="button" href="{url}">Tải cho Android</a></div></div>"""
        for name, text, url in (
            ("App khách", "Đặt tài xế, theo dõi chuyến, gọi và nhắn tin.", "/t/a/rider"),
            ("App tài xế", "Đăng ký, nhận chuyến, xem thu nhập.", "/t/a/driver"),
        )
    )
    return f"""<section class="apps" id="tai-app"><div class="wrap"><h2 class="big">Tải app GoAn</h2>
<p><span class="far">Đang xem trên máy tính thì đưa camera điện thoại vào mã. </span>Bản cho iPhone đang hoàn thiện.</p><div class="two">{rows}</div></div></section>"""
