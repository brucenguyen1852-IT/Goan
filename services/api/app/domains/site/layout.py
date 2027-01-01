import hashlib
from functools import lru_cache
from html import escape
from pathlib import Path

from fastapi import Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

from app.config import settings
from app.integrations import google_maps

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"


class SiteFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


MAP_SCRIPT = "gia.js"
MAP_HOST = " https://tiles.openfreemap.org"
GOOGLE_SCRIPTS = " https://maps.googleapis.com https://maps.gstatic.com"
GOOGLE_IMAGES = " https://*.googleapis.com https://*.gstatic.com https://*.google.com https://*.googleusercontent.com https://*.ggpht.com"


@lru_cache
def asset(name: str) -> str:
    digest = hashlib.sha256((STATIC_DIR / "site" / name).read_bytes()).hexdigest()[:10]
    return f"/static/site/{name}?v={digest}"


def base_url() -> str:
    return escape(settings.PUBLIC_BASE_URL.rstrip("/"), quote=True)


def home_url() -> str:
    return escape(settings.PUBLIC_BASE_URL.rstrip("/") + "/gioi-thieu", quote=True)


def _fonts() -> str:
    return "".join(
        f"@font-face{{font-family:'Be Vietnam Pro';font-weight:{w};font-display:swap;src:url({asset(f'chu-{w}.woff2')}) format('woff2')}}"
        for w in (400, 600, 700)
    )


CSS = """
:root{--blue:#1770B6;--deep:#0B3A63;--night:#0A1626;--road:#F87121;--ink:#10243A;--soft:#4D6175;--line:#D5E0EA;--wash:#EFF5FA}
*{box-sizing:border-box}
html{color-scheme:light;-webkit-text-size-adjust:100%;overflow-x:clip}
body{margin:0;background:#fff;color:var(--ink);font:400 17px/1.6 "Be Vietnam Pro",-apple-system,"Segoe UI",Roboto,sans-serif;overflow-x:clip}
img{max-width:100%}
.wrap{max-width:1200px;margin:0 auto;padding:0 24px}
.tin{display:block;background:var(--deep);color:#fff;padding:10px 24px;text-align:center;font-size:16px;line-height:1.45;text-decoration:none}.tin b{font-weight:700}.tin span{color:#D3E5F5;margin-left:10px}a.tin:hover{background:var(--blue)}
.top{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:20}
.top .wrap{display:flex;align-items:center;gap:28px;min-height:80px}
.top .home{display:flex;margin-right:12px}.top .home img{display:block;height:50px;width:auto}
.top .wide{display:flex;align-items:center;gap:4px;flex:1}
.top nav a,.drop>button{white-space:nowrap;color:var(--ink);background:none;text-decoration:none;font-weight:600;font-size:15.5px;line-height:1.5;padding:10px 12px;border-radius:8px}
.top nav a:hover,.drop:hover>button{background:var(--wash);color:var(--ink)}
.top nav [aria-current]{color:var(--blue)}
.top .drop{position:relative}
.drop>button:after{content:"";display:inline-block;width:7px;height:7px;border:solid currentColor;border-width:0 2px 2px 0;transform:translateY(-3px) rotate(45deg);margin-left:9px}
.drop>div{position:absolute;left:0;top:100%;visibility:hidden;opacity:0;transition:opacity .14s;background:#fff;border:1px solid var(--line);border-radius:12px;box-shadow:0 18px 40px rgba(7,26,48,.16);padding:8px;width:330px}
.drop:not(.shut):hover>div,.drop:not(.shut):focus-within>div{visibility:visible;opacity:1}
.top nav .drop>div a{display:block;white-space:normal;padding:11px 14px;line-height:1.35}.drop>div span{display:block;font-weight:400;font-size:15px;color:var(--soft)}
.top .get{margin-left:auto;background:var(--blue);color:#fff;font-weight:600;font-size:16px;text-decoration:none;padding:11px 22px;border-radius:10px;white-space:nowrap}
.top .get:hover{background:var(--deep)}
.top details{display:none}
main{display:block}
main.doc{max-width:768px;margin:0 auto;padding:44px 24px 72px}
h1{font-weight:700;font-size:clamp(32px,5vw,42px);line-height:1.15;letter-spacing:-.02em;margin:0 0 12px;text-wrap:balance}
h2{font-weight:700;font-size:24px;line-height:1.25;letter-spacing:-.01em;margin:40px 0 10px;text-wrap:balance}
h3{font-weight:700;font-size:18px;margin:24px 0 4px}
p{margin:0 0 14px}
a{color:var(--blue)}
.quiet{color:var(--soft);font-size:16px}
.button,button{display:inline-block;border:0;border-radius:10px;background:var(--blue);color:#fff;font:inherit;font-weight:600;padding:13px 24px;text-decoration:none;cursor:pointer}
.button:hover,button:hover{background:var(--deep)}
button[disabled]{opacity:.55;cursor:default}
:focus-visible{outline:3px solid var(--road);outline-offset:3px}
.note{border-left:4px solid var(--road);padding:4px 0 4px 16px}
.count{font-size:20px;margin:26px 0}.count b{font-size:26px}
.money{display:flex;flex-wrap:wrap;gap:18px 44px;margin:0 0 26px}.money dt{color:var(--soft);font-size:15px}.money dd{margin:0;font-weight:700;font-size:24px}
table{width:100%;border-collapse:collapse;margin:6px 0 24px}th,td{text-align:left;padding:9px 12px 9px 0;font-weight:400;white-space:nowrap}
td.bar{width:55%}td.bar i{display:block;height:12px;min-width:2px;border-radius:6px;background:var(--blue)}
form{margin:0 0 28px}
textarea{display:block;width:100%;min-height:104px;margin:6px 0 14px;padding:12px 14px;border:1.5px solid var(--soft);border-radius:12px;font:inherit;color:inherit}
.foot{background:var(--night);color:#B9CFE4;font-size:16px}
.foot .wrap{padding-top:52px;padding-bottom:40px;display:grid;grid-template-columns:1.5fr 1fr 1fr 1fr 1fr;gap:36px 32px}
.foot img{height:60px;width:auto;display:block;margin-bottom:16px}
.foot h2{font-size:16px;margin:0 0 10px;color:#fff;letter-spacing:0}
.foot a{color:#B9CFE4;text-decoration:none;display:block;padding:5px 0}.foot a:hover{color:#fff;text-decoration:underline}
.foot .legal{grid-column:1/-1;border-top:1px solid #1D3A58;padding-top:20px;margin:0;font-size:14.5px}.foot .legal a{display:inline;padding:0;text-decoration:underline}
@media (max-width:1020px){.top .wrap{gap:12px}.top .home{margin-right:0}.top nav a,.drop>button{padding:10px 8px}.foot .wrap{gap:36px 20px}.foot a{font-size:15px}}
@media (max-width:860px){
.wrap{padding:0 18px}
.top .wrap{min-height:64px;gap:10px}.top .home{margin-right:0}.top .home img{height:42px}
.top .wide{display:none}
.top details{display:block}
.top summary{list-style:none;cursor:pointer;font-weight:600;padding:9px 14px;border-radius:10px;background:var(--wash)}
.top summary::-webkit-details-marker{display:none}
.top details nav{position:absolute;left:0;right:0;top:100%;background:#fff;border-bottom:1px solid var(--line);padding:6px 18px 22px;box-shadow:0 14px 24px rgba(11,58,99,.12);max-height:calc(100svh - 64px);overflow:auto}
.top details h2{font-size:15px;color:var(--soft);margin:16px 0 2px;letter-spacing:0}
.top details nav a{display:block;padding:10px 0;font-size:18px}
.top .get{padding:9px 14px}
.foot .wrap{grid-template-columns:1fr 1fr;padding-top:40px}.foot .about{grid-column:1/-1}
}
@media (prefers-reduced-motion:reduce){.drop>div{transition:none}}
"""

BRIDGE = (
    ' Ảnh Cầu Rồng: Supanut Arunoprayote, <a href="https://commons.wikimedia.org/wiki/File:Da_Nang_Dragon_Bridge_(II).jpg" rel="noopener">Wikimedia</a>, '
    '<a href="https://creativecommons.org/licenses/by/4.0/deed.vi" rel="license noopener">CC BY 4.0</a>, đã cắt khung; ảnh chia sẻ có thêm chữ và logo.'
)
MENU: tuple[tuple[str, tuple[tuple[str, str, str], ...]], ...] = (
    (
        "Dịch vụ",
        (
            ("/dich-vu/lai-ho", "Lái hộ về nhà", "Bạn và xe cùng về"),
            ("/dich-vu/hen-gio", "Hẹn giờ", "Đặt trước cho tối nay, ngày mai"),
            ("/dich-vu/dat-ho", "Đặt hộ", "Gọi tài xế cho người thân"),
            ("/dich-vu/thue-theo-gio", "Thuê theo giờ", "Tài xế đi cùng cả buổi"),
            ("/dich-vu/dua-xe-di-viec", "Đưa xe đi việc", "Đăng kiểm, bảo dưỡng, rửa xe"),
            ("/dich-vu/goi-tiec", "Gói tiệc", "Trả trước chuyến về cho khách"),
        ),
    ),
    ("", (("/bang-gia", "Bảng giá", ""), ("/an-toan", "An toàn", ""))),
    (
        "Trở thành đối tác",
        (
            ("/tai-xe", "Tài xế", "Lái cùng GoAn, tự chọn giờ chạy"),
            ("/doi-tac", "Quán và gara", "Nhận mã QR để khách gọi tài xế"),
        ),
    ),
    ("", (("/ho-tro", "Hỗ trợ", ""),)),
)


def _company() -> str:
    parts = [settings.COMPANY_NAME or "GoAn"]
    if settings.COMPANY_TAX_CODE:
        parts.append(f"Mã số thuế {settings.COMPANY_TAX_CODE}")
    if settings.COMPANY_ADDRESS:
        parts.append(settings.COMPANY_ADDRESS)
    return ". ".join(escape(p) for p in parts) + "."


def contacts() -> str:
    out = ""
    if settings.COMPANY_HOTLINE:
        number = escape(settings.COMPANY_HOTLINE, quote=True)
        out += f'<a href="tel:{number.replace(" ", "")}">Gọi {number}</a>'
    if settings.COMPANY_EMAIL:
        mail = escape(settings.COMPANY_EMAIL, quote=True)
        out += f'<a href="mailto:{mail}">{mail}</a>'
    return out


def _link(path: str, name: str, line: str, here: str) -> str:
    current = " aria-current=page" if path == here else ""
    return f'<a href="{path}"{current}>{name}{f"<span>{line}</span>" if line else ""}</a>'


def _wide(here: str) -> str:
    out = ""
    for group, links in MENU:
        items = "".join(_link(*item, here) for item in links)
        inside = " aria-current=true" if any(path == here for path, _, _ in links) else ""
        out += (
            f'<div class="drop"><button type="button"{inside}>{group}</button><div>{items}</div></div>'
            if group
            else items
        )
    return out


def _narrow(here: str) -> str:
    return "".join(
        (f"<h2>{group}</h2>" if group else "")
        + "".join(_link(path, name, "", here) for path, name, _ in links)
        for group, links in MENU
    )


def page(
    title: str,
    body: str,
    *,
    description: str = "",
    css: str = "",
    script: str = "",
    nonce: str = "",
    src: str = "",
    apps_here: bool = False,
    wide: bool = False,
    status: int = 200,
    private: bool = False,
    form: bool = False,
    here: str = "",
    credit: str = "",
) -> HTMLResponse:
    base = base_url()
    head = f'<meta name="description" content="{escape(description, quote=True)}">'
    if here:
        head += (
            f'<link rel="canonical" href="{base}{here}"><meta property="og:title" content="{escape(title, quote=True)}">'
            f'<meta property="og:description" content="{escape(description, quote=True)}"><meta property="og:type" content="website">'
            f'<meta property="og:url" content="{base}{here}"><meta property="og:image" content="{base}{asset("chia-se.jpg")}"><meta property="og:locale" content="vi_VN">'
        )
    if private:
        head = '<meta name="robots" content="noindex">'
    main = f"<main>{body}</main>" if wide else f'<main class="doc">{body}</main>'
    html = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{head}<meta name="theme-color" content="#ffffff"><link rel="icon" href="{asset("bieu-tuong.png")}"><title>{escape(title)}</title><style>{_fonts()}{CSS}{css}</style></head><body>
<header class="top"><div class="wrap"><a class="home" href="{home_url()}"><img src="{asset("logo.svg")}" alt="GoAn" width="131" height="50"></a>
<nav class="wide" aria-label="Menu chính">{_wide(here)}</nav><a class="get" href="{"" if apps_here else home_url()}#tai-app">Tải app</a><details><summary>Menu</summary><nav aria-label="Menu">{_narrow(here)}</nav></details></div></header>
{main}
<footer class="foot"><div class="wrap"><div class="about"><img src="{asset("logo-trang.svg")}" alt="GoAn" width="158" height="60"><p>Lái hộ ở Đà Nẵng. Bạn và xe cùng về nhà.</p>{contacts()}</div>
<div><h2>Dịch vụ</h2>{"".join(_link(p, n, "", "") for p, n, _ in MENU[0][1])}</div>
<div><h2>Đi cùng GoAn</h2><a href="/bang-gia">Bảng giá</a><a href="/an-toan">An toàn</a><a href="/tai-xe">Tài xế</a><a href="/doi-tac">Quán và gara</a></div>
<div><h2>Trợ giúp</h2><a href="/ho-tro">Câu hỏi thường gặp</a><a href="/xoa-tai-khoan">Xoá tài khoản</a></div>
<div><h2>Pháp lý</h2><a href="/dieu-khoan">Điều khoản sử dụng</a><a href="/bao-mat">Chính sách bảo mật</a></div>
<p class="legal">{_company()} {"Bản đồ: Google. " if google_maps.web_enabled() else ""}Nguồn địa chỉ và bản đồ: OpenStreetMap, OpenMapTiles, OpenFreeMap, Esri, HERE. Địa điểm: Overture Maps.{f" {credit}" if credit else ""}{BRIDGE if here else ""}</p></div></footer>
<script src="{asset("khung.js")}"></script>{f'<script nonce="{nonce}">{script}</script>' if script else ""}{f'<script src="{asset(src)}"></script>' if src else ""}</body></html>"""
    once = f" 'nonce-{nonce}'" if script else ""
    maps = src == MAP_SCRIPT
    google = maps and google_maps.web_enabled()
    host = GOOGLE_IMAGES if google else MAP_HOST
    scripts = f"script-src 'self'{once}{GOOGLE_SCRIPTS if google else ''}; "
    scripts += f"connect-src 'self'{host if maps else ''}; "
    if maps:
        scripts += "worker-src 'self' blob:; "
    images = f"'self' data: blob:{GOOGLE_IMAGES if google else ''}" if maps else "'self' data:"
    styles = " https://fonts.googleapis.com" if google else ""
    fonts = " https://fonts.gstatic.com" if google else ""
    allowed = "'self'" if form else "'none'"
    return HTMLResponse(
        html,
        status_code=status,
        headers={
            "Cache-Control": "no-store" if private or script else "public, max-age=600",
            "Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'{styles}; img-src {images}; font-src 'self'{fonts}; {scripts}"
            f"form-action {allowed}; base-uri 'none'; frame-ancestors 'none'",
            **({"X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"} if private else {}),
        },
    )
