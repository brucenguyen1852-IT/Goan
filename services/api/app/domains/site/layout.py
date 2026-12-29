import hashlib
from functools import lru_cache
from html import escape
from pathlib import Path

from fastapi import Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

from app.config import settings

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"


class SiteFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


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
        f"@font-face{{font-family:Nunito;font-weight:{w};font-display:swap;src:url({asset(f'nunito-{w}.woff')}) format('woff')}}"
        for w in (500, 700, 800)
    )


CSS = """
:root{--blue:#1770B6;--deep:#0B3A63;--night:#071A30;--road:#F87121;--ink:#10243A;--soft:#4D6175;--line:#D5E0EA;--wash:#EFF5FA}
*{box-sizing:border-box}
html{color-scheme:light;-webkit-text-size-adjust:100%;overflow-x:clip}
body{margin:0;background:#fff;color:var(--ink);font:500 17px/1.6 Nunito,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-x:clip}
img{max-width:100%}
.wrap{max-width:1200px;margin:0 auto;padding:0 24px}
.top{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:20}
.top .wrap{display:flex;align-items:center;gap:32px;min-height:68px}
.top .home{display:flex;margin-right:8px}.top .home img{display:block;height:26px;width:auto}
.top nav{display:flex;align-items:center;gap:4px;flex:1}
.top nav a{color:var(--ink);text-decoration:none;font-weight:700;font-size:16px;padding:10px 12px;border-radius:8px}
.top nav a:hover{background:var(--wash)}
.top nav a[aria-current]{color:var(--blue)}
.top nav a.get{margin-left:auto;background:var(--blue);color:#fff;padding:9px 18px;border-radius:12px}
.top nav a.get:hover{background:var(--deep)}
.top details{display:none;margin-left:auto}
main{display:block}
main.doc{max-width:768px;margin:0 auto;padding:44px 24px 72px}
h1{font-weight:800;font-size:clamp(32px,5vw,42px);line-height:1.15;letter-spacing:-.02em;margin:0 0 12px;text-wrap:balance}
h2{font-weight:800;font-size:24px;line-height:1.25;letter-spacing:-.01em;margin:40px 0 10px;text-wrap:balance}
h3{font-weight:800;font-size:18px;margin:24px 0 4px}
p{margin:0 0 14px}
a{color:var(--blue)}
.quiet{color:var(--soft);font-size:16px}
.button,button{display:inline-block;border:0;border-radius:14px;background:var(--blue);color:#fff;font:inherit;font-weight:700;padding:13px 22px;text-decoration:none;cursor:pointer}
.button:hover,button:hover{background:var(--deep)}
button[disabled]{opacity:.55;cursor:default}
:focus-visible{outline:3px solid var(--road);outline-offset:3px}
.note{border-left:4px solid var(--road);padding:4px 0 4px 16px}
.count{font-size:20px;margin:26px 0}.count b{font-size:26px}
.money{display:flex;flex-wrap:wrap;gap:18px 44px;margin:0 0 26px}.money dt{color:var(--soft);font-size:15px}.money dd{margin:0;font-weight:800;font-size:24px}
table{width:100%;border-collapse:collapse;margin:6px 0 24px}th,td{text-align:left;padding:9px 12px 9px 0;font-weight:500;white-space:nowrap}
td.bar{width:55%}td.bar i{display:block;height:12px;min-width:2px;border-radius:6px;background:var(--blue)}
form{margin:0 0 28px}
textarea{display:block;width:100%;min-height:104px;margin:6px 0 14px;padding:12px 14px;border:1.5px solid var(--soft);border-radius:12px;font:inherit;color:inherit}
.foot{background:var(--night);color:#B9CFE4;font-size:16px}
.foot .wrap{padding-top:52px;padding-bottom:40px;display:grid;grid-template-columns:1.6fr 1fr 1fr 1fr;gap:36px 32px}
.foot img{height:26px;width:auto;display:block;margin-bottom:14px}
.foot h2{font-size:16px;margin:0 0 10px;color:#fff;letter-spacing:0}
.foot a{color:#B9CFE4;text-decoration:none;display:block;padding:5px 0}.foot a:hover{color:#fff;text-decoration:underline}
.foot .legal{grid-column:1/-1;border-top:1px solid #1D3A58;padding-top:20px;margin:0;font-size:15px}
@media (max-width:860px){
.top .wrap{min-height:60px}
.top nav.wide{display:none}
.top details{display:block}
.top summary{list-style:none;cursor:pointer;font-weight:700;padding:10px 14px;border-radius:10px;background:var(--wash)}
.top summary::-webkit-details-marker{display:none}
.top details nav{position:absolute;left:0;right:0;top:100%;background:#fff;border-bottom:1px solid var(--line);display:grid;gap:0;padding:8px 12px 18px;box-shadow:0 14px 24px rgba(11,58,99,.12)}
.top details nav a{padding:13px 12px;font-size:18px}
.top details nav a.get{margin:8px 12px 0;text-align:center}
.foot .wrap{grid-template-columns:1fr 1fr;padding-top:40px}.foot .about{grid-column:1/-1}
}
"""

NAV = (
    ("/", "Khách đi xe"),
    ("/tai-xe", "Tài xế"),
    ("/doi-tac", "Quán và gara"),
    ("/ho-tro", "Hỗ trợ"),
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


def _nav(here: str) -> str:
    links = "".join(
        f'<a href="{home_url() if path == "/" else path}"{" aria-current=page" if path == here else ""}>{name}</a>'
        for path, name in NAV
    )
    get = "" if here == "/" else home_url()
    return f'{links}<a class="get" href="{get}#tai-app">Tải app</a>'


def page(
    title: str,
    body: str,
    *,
    description: str = "",
    css: str = "",
    script: str = "",
    nonce: str = "",
    wide: bool = False,
    status: int = 200,
    private: bool = False,
    form: bool = False,
    here: str = "",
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
<header class="top"><div class="wrap"><a class="home" href="{home_url()}"><img src="{asset("chu-goan.png")}" alt="GoAn" width="92" height="26"></a>
<nav class="wide" aria-label="Menu chính">{_nav(here)}</nav><details><summary>Menu</summary><nav aria-label="Menu">{_nav(here)}</nav></details></div></header>
{main}
<footer class="foot"><div class="wrap"><div class="about"><img src="{asset("chu-goan-trang.png")}" alt="GoAn" width="92" height="26"><p>Lái hộ ở Đà Nẵng. Bạn và xe cùng về nhà.</p>{contacts()}</div>
<div><h2>Dịch vụ</h2><a href="{home_url()}">Lái hộ về nhà</a><a href="/tai-xe">Lái cùng GoAn</a><a href="/doi-tac">Quán và gara</a></div>
<div><h2>Trợ giúp</h2><a href="/ho-tro">Câu hỏi thường gặp</a><a href="/xoa-tai-khoan">Xoá tài khoản</a></div>
<div><h2>Pháp lý</h2><a href="/dieu-khoan">Điều khoản sử dụng</a><a href="/bao-mat">Chính sách bảo mật</a></div>
<p class="legal">{_company()} Bản đồ trong hình: Esri, HERE, OpenStreetMap.</p></div></footer>
{f'<script nonce="{nonce}">{script}</script>' if script else ""}</body></html>"""
    scripts = f"script-src 'nonce-{nonce}'; connect-src 'self'; " if script else ""
    allowed = "'self'" if form else "'none'"
    return HTMLResponse(
        html,
        status_code=status,
        headers={
            "Cache-Control": "no-store" if private or script else "public, max-age=600",
            "Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; font-src 'self'; {scripts}"
            f"form-action {allowed}; base-uri 'none'; frame-ancestors 'none'",
            **({"X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"} if private else {}),
        },
    )
