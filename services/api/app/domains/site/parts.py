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


def phone(name: str, alt: str) -> str:
    return f'<div class="phone"><img src="{asset(name)}" alt="{alt}" loading="lazy" width="390" height="844"></div>'


def ticks(items: tuple[str, ...]) -> str:
    return '<ul class="ticks">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def steps(items: tuple[tuple[str, str], ...]) -> str:
    return (
        '<ol class="steps">'
        + "".join(f"<li><h3>{t}</h3><p>{p}</p></li>" for t, p in items)
        + "</ol>"
    )


def facts(items: tuple[tuple[str, str], ...]) -> str:
    return (
        '<dl class="facts">'
        + "".join(f"<div><dt>{t}</dt><dd>{p}</dd></div>" for t, p in items)
        + "</dl>"
    )


def questions(rows: tuple[tuple[str, str], ...]) -> str:
    return "".join(f"<details><summary>{q}</summary><p>{a}</p></details>" for q, a in rows)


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


def booker(kind: str = "ride") -> str:
    def place(key: str, label: str, hint: str) -> str:
        return (
            f'<div class="f"><label for="b-{key}" data-i="{key}-label">{label}</label>'
            f'<input id="b-{key}" data-i="{key}" type="text" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-controls="b-{key}-list" autocomplete="off" spellcheck="false" maxlength="160" placeholder="{hint}">'
            f'<div class="list" data-i="{key}-list" hidden><ul id="b-{key}-list" role="listbox" aria-label="Địa chỉ gợi ý"></ul><p></p></div></div>'
        )

    ride = kind == "ride"
    key = settings.GOOGLE_MAPS_WEB_KEY if google_maps.web_enabled() else ""
    return f"""<section class="book" id="xem-gia" aria-label="Xem giá trước" data-kind="{kind}" data-open="{settings.ERRAND_START_HOUR}" data-close="{settings.ERRAND_END_HOUR}" data-ride-note="{ride_note()}" data-errand-note="{errand_note()}" data-key="{escape(key)}" data-map="{asset("ban-do-google.js" if key else "ban-do.js")}" data-lib="{asset("maplibre/maplibre-gl.js")}" data-worker="{asset("maplibre/maplibre-gl-worker.js")}" data-style="{asset("ban-do.json")}">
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
        f"""<div class="app"><img src="{qr(url)}" alt="Mã QR tải {name}" width="148" height="148"><div><h3>{name}</h3><p>{text}</p><a class="button" href="{escape(url, quote=True)}">Tải cho Android</a></div></div>"""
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
