from html import escape

from fastapi.responses import HTMLResponse

from app.config import settings

MARK = """<svg viewBox="110 40 290 290" width="40" height="40" aria-hidden="true"><path d="M 295 185 L 308 185 C 322 185, 331 190, 336 200 L 372 300 L 236 300 A 94 94 0 0 0 329.6 214 C 329.6 196, 316 185, 295 185 Z" fill="#F87121"/><path d="M 308 187 C 327 189, 336 199, 336 218 C 336 248, 322 278, 291 297" fill="none" stroke="#FFFFFF" stroke-width="4.5" stroke-dasharray="14 8"/><path d="M 244 185 L 296 185 C 316 185, 329.6 196, 329.6 214 A 94 94 0 1 1 246.5 112.59 L 252 125.5 L 257.5 114.49 A 94 94 0 0 1 305.85 143.1 L 279.84 166.5 A 59 59 0 1 0 294.3 215 L 244 215 Q 240 215 240 211 L 240 189 Q 240 185 244 185 Z" fill="#FFFFFF"/><circle cx="235" cy="255" r="30.5" fill="none" stroke="#FFFFFF" stroke-width="7"/><path fill-rule="evenodd" d="M 207.4 250 Q 219 245.4 227 248.3 Q 235 244 243 248.3 Q 251 245.4 262.6 250 A 28 28 0 1 1 207.4 250 Z M 209.2 258.8 Q 219.4 258.6 223.6 264 Q 215.6 262.8 209.2 258.8 Z M 260.8 258.8 Q 250.6 258.6 246.4 264 Q 254.4 262.8 260.8 258.8 Z M 229.2 255 a 5.8 5.8 0 1 0 11.6 0 a 5.8 5.8 0 1 0 -11.6 0 Z" fill="#FFFFFF"/><path d="M 252 121 C 246 111, 237 96, 233.34 88.66 A 22 22 0 1 1 270.66 88.66 C 267 96, 258 111, 252 121 Z M 252 68 A 9 9 0 1 0 252 86 A 9 9 0 1 0 252 68 Z" fill="#F87121" fill-rule="evenodd"/></svg>"""

CSS = """
:root{--blue:#1770B6;--deep:#0B3A63;--road:#F87121;--ink:#10243A;--soft:#4D6175;--line:#D5E0EA;--wash:#EFF5FA}
*{box-sizing:border-box}
html{color-scheme:light;-webkit-text-size-adjust:100%}
body{margin:0;background:#fff;color:var(--ink);font:17px/1.6 Nunito,-apple-system,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:1040px;margin:0 auto;padding:0 24px}
.top{background:var(--deep);color:#fff}
.top .wrap{display:flex;align-items:center;gap:10px;min-height:68px}
.top a{color:#fff;text-decoration:none}
.top .home{display:flex;align-items:center;gap:8px;font-weight:800;font-size:22px;letter-spacing:-.02em}
main{display:block}
main.doc{max-width:720px;margin:0 auto;padding:36px 24px 64px}
h1{font-size:clamp(30px,5vw,40px);line-height:1.15;letter-spacing:-.02em;margin:0 0 10px;text-wrap:balance}
h2{font-size:23px;line-height:1.25;letter-spacing:-.01em;margin:40px 0 10px;text-wrap:balance}
h3{font-size:18px;margin:24px 0 4px}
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
table{width:100%;border-collapse:collapse;margin:6px 0 24px}th,td{text-align:left;padding:9px 12px 9px 0;font-weight:400;white-space:nowrap}
td.bar{width:55%}td.bar i{display:block;height:12px;min-width:2px;border-radius:6px;background:var(--blue)}
form{margin:0 0 28px}
textarea{display:block;width:100%;min-height:104px;margin:6px 0 14px;padding:12px 14px;border:1.5px solid var(--soft);border-radius:12px;font:inherit;color:inherit}
.foot{background:var(--deep);color:#C9DDEF;font-size:15px}
.foot .wrap{padding-top:30px;padding-bottom:36px;display:flex;flex-wrap:wrap;gap:10px 28px}
.foot a{color:#fff}.foot p{flex-basis:100%;margin:0}
"""


def _company() -> str:
    parts = [settings.COMPANY_NAME or "GoAn"]
    if settings.COMPANY_TAX_CODE:
        parts.append(f"Mã số thuế {settings.COMPANY_TAX_CODE}")
    if settings.COMPANY_ADDRESS:
        parts.append(settings.COMPANY_ADDRESS)
    return ". ".join(escape(p) for p in parts) + "."


def _contacts() -> str:
    out = ""
    if settings.COMPANY_HOTLINE:
        number = escape(settings.COMPANY_HOTLINE, quote=True)
        out += f'<a href="tel:{number.replace(" ", "")}">Gọi {number}</a>'
    if settings.COMPANY_EMAIL:
        mail = escape(settings.COMPANY_EMAIL, quote=True)
        out += f'<a href="mailto:{mail}">{mail}</a>'
    return out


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
) -> HTMLResponse:
    head = f'<meta name="description" content="{escape(description, quote=True)}">'
    if private:
        head = '<meta name="robots" content="noindex">'
    main = f"<main>{body}</main>" if wide else f'<main class="doc">{body}</main>'
    html = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{head}<title>{escape(title)}</title><style>{CSS}{css}</style></head><body>
<header class="top"><div class="wrap"><a class="home" href="/gioi-thieu">{MARK}GoAn</a></div></header>
{main}
<footer class="foot"><div class="wrap"><a href="/gioi-thieu">Giới thiệu</a><a href="/dieu-khoan">Điều khoản sử dụng</a><a href="/bao-mat">Chính sách bảo mật</a><a href="/xoa-tai-khoan">Xoá tài khoản</a>{_contacts()}<p>{_company()}</p></div></footer>
{f'<script nonce="{nonce}">{script}</script>' if script else ""}</body></html>"""
    scripts = f"script-src 'nonce-{nonce}'; connect-src 'self'; " if script else ""
    allowed = "'self'" if form else "'none'"
    return HTMLResponse(
        html,
        status_code=status,
        headers={
            "Cache-Control": "no-store" if private or script else "public, max-age=600",
            "Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; {scripts}"
            f"form-action {allowed}; base-uri 'none'; frame-ancestors 'none'",
            **({"X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"} if private else {}),
        },
    )
