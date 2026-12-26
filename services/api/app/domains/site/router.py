"""Trang công khai: giới thiệu GoAn, xoá tài khoản không cần cài app, và bản dễ nhớ của hai trang pháp lý.

Chỉ viết điều đang có thật. Bảo hiểm, tổng đài, bản iPhone chưa có thì trang không được hứa.
"""

import secrets
from html import escape

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.config import settings
from app.domains.auth import email_login
from app.domains.onboarding.legal import _DOCS, UPDATED
from app.domains.site.layout import page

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


# --- Giới thiệu -------------------------------------------------------------------------

_HOME_CSS = """
.hero{background:var(--deep);color:#fff;overflow:hidden}
.hero .wrap{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,.95fr);gap:24px;align-items:end;padding-top:44px}
.hero h1{font-size:clamp(40px,6.4vw,68px);line-height:1.04;letter-spacing:-.035em;margin:0 0 20px}
.hero p{color:#D5E6E4;font-size:19px;max-width:34em}
.hero .say{position:relative;z-index:1;padding-bottom:72px}
.hero .button{background:#fff;color:var(--deep);margin-top:10px}.hero .button:hover{background:#DDEBE9}
.hero svg.scene{display:block;width:100%;height:auto;overflow:visible}
.trip{position:relative;padding:64px 0 24px}
.trip ol{list-style:none;margin:0;padding:0;position:relative}
.trip ol:before{content:"";position:absolute;left:15px;top:14px;bottom:30px;width:8px;border-radius:4px;background:var(--road)}
.trip li{position:relative;padding:0 0 44px 64px;max-width:760px}
.trip li:before{content:"";position:absolute;left:5px;top:5px;width:28px;height:28px;border-radius:50%;background:#fff;border:8px solid var(--teal)}
.trip li:last-child:before{background:var(--road);border-color:var(--road)}
.trip h2{margin:0 0 6px;font-size:26px}
.trip p{margin:0;color:var(--soft);font-size:18px}
.band{background:var(--wash);padding:56px 0}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:48px}
.pair h2{margin-top:0;font-size:28px}
.pair ul{margin:0 0 20px;padding-left:20px}.pair li{margin:0 0 8px}
@media (max-width:760px){.hero .wrap,.pair{grid-template-columns:minmax(0,1fr)}.hero .say{padding-bottom:8px}.hero .wrap{padding-top:32px}}
"""

_SCENE = """<svg class="scene" viewBox="0 0 460 400" role="img" aria-label="Đường về nhà trong đêm: xe đang rời quán, ngôi nhà đã sáng đèn">
<circle cx="372" cy="62" r="26" fill="#F4E7C5"/><circle cx="384" cy="54" r="23" fill="#0A3335"/>
<g fill="#D5E6E4"><circle cx="62" cy="48" r="2"/><circle cx="150" cy="92" r="1.6"/><circle cx="236" cy="40" r="2"/><circle cx="298" cy="112" r="1.6"/><circle cx="430" cy="130" r="2"/></g>
<path d="M-1600 250 Q-300 262 0 214 Q110 160 230 196 T460 172 Q700 120 2000 190 V420 H-1600Z" fill="#0D4F4F"/>
<path d="M362 200 C362 262 196 232 196 306 S 250 372 250 460" fill="none" stroke="#082A2B" stroke-width="58" stroke-linecap="butt"/>
<path d="M362 200 C362 262 196 232 196 306 S 250 372 250 460" fill="none" stroke="#F97316" stroke-width="6" stroke-dasharray="20 14"/>
<g><path d="M318 158 l44 -36 44 36 v52 h-88z" fill="#EEF4F3"/><path d="M308 162 l54 -45 54 45" fill="none" stroke="#F97316" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/><rect x="352" y="176" width="20" height="34" fill="#0A3335"/><rect x="328" y="172" width="16" height="16" fill="#F6B04C"/><rect x="380" y="172" width="16" height="16" fill="#F6B04C"/></g>
<g transform="translate(150 262)"><rect x="0" y="22" width="92" height="28" rx="11" fill="#fff"/><path d="M16 24 Q22 2 38 2 H58 Q70 2 80 24Z" fill="#fff"/><path d="M25 22 Q29 9 39 9 H45 V22Z M50 9 H57 Q65 9 71 22 H50Z" fill="#0A3335"/><circle cx="22" cy="51" r="9.5" fill="#0A3335" stroke="#fff" stroke-width="4"/><circle cx="70" cy="51" r="9.5" fill="#0A3335" stroke="#fff" stroke-width="4"/><path d="M92 32 l58 -13 v34z" fill="#F6B04C" opacity=".38"/><rect x="86" y="28" width="6" height="8" rx="2" fill="#F6B04C"/></g>
</svg>"""


@page_router.get("/gioi-thieu", response_class=HTMLResponse, include_in_schema=False)
async def home_page() -> HTMLResponse:
    rider = escape(settings.APP_RIDER_ANDROID_URL, quote=True)
    driver = escape(settings.APP_DRIVER_ANDROID_URL, quote=True)
    share = f"{settings.DRIVER_FARE_SHARE * 100:.0f}"
    body = f"""
<section class="hero"><div class="wrap"><div class="say">
<h1>Uống rồi thì để GoAn lái</h1>
<p>Tài xế GoAn tới tận nơi, cầm lái chính chiếc xe của bạn và đưa cả bạn lẫn xe về nhà. Sáng mai khỏi quay lại quán lấy xe.</p>
<p><a class="button" href="{rider}">Tải app cho Android</a></p></div>
{_SCENE}</div></section>
<section class="trip"><div class="wrap"><ol>
<li><h2>Bạn đặt, thấy giá trước</h2><p>Chọn điểm đón, điểm về. App hiện giá trước khi bạn bấm đặt.</p></li>
<li><h2>Tài xế tới nơi bạn đang ngồi</h2><p>Bạn theo dõi tài xế trên bản đồ. Gặp nhau thì quét mã, đúng người đã nhận chuyến mới bắt đầu được.</p></li>
<li><h2>Chụp xe rồi mới đi</h2><p>Tài xế chụp tình trạng xe lúc nhận và lúc trả. Bạn có 24 giờ để khiếu nại nếu thấy khác.</p></li>
<li><h2>Người nhà xem được đường về</h2><p>Gửi link chuyến cho vợ, chồng hay bạn bè. Họ mở bằng trình duyệt, không cần cài app. Nút SOS có trong mọi chuyến.</p></li>
<li><h2>Xe về tới nhà cùng bạn</h2><p>Trả tiền mặt hoặc chuyển khoản cho tài xế, chấm sao, vào nhà ngủ.</p></li>
</ol></div></section>
<section class="band"><div class="wrap pair">
<div><h2>Bận thì để GoAn đưa xe đi việc</h2><p>Rửa xe, bảo dưỡng, đăng kiểm: tài xế tới lấy xe, đưa đi làm xong rồi trả tận nhà. Giá trọn gói hiện trước khi đặt.</p></div>
<div><h2>Lái cùng GoAn</h2><p>Bạn hưởng {share}% cước mỗi chuyến và tự chọn khoảng cách nhận khách.</p>
<ul><li>Có bằng lái ô tô còn hạn</li><li>Lên văn phòng một lần: đối chiếu giấy tờ gốc, VNeID, lái thử</li><li>Nhận mã kích hoạt là chạy được</li></ul>
<p><a class="button" href="{driver}">Tải app tài xế cho Android</a></p></div>
</div></section>"""
    return page(
        "GoAn, lái hộ đưa bạn và xe về nhà",
        body,
        description="Tài xế GoAn tới tận nơi, lái chính xe của bạn đưa bạn về nhà. Thấy giá trước khi đặt.",
        css=_HOME_CSS,
        wide=True,
    )


# --- Xoá tài khoản ------------------------------------------------------------------------

_DELETE_CSS = """
form{margin:22px 0;padding:24px;background:var(--wash);border-radius:18px}
fieldset{border:0;margin:0 0 18px;padding:0}legend,label.f{font-weight:700;padding:0;display:block;margin-bottom:6px}
.pick{display:flex;flex-wrap:wrap;gap:8px 24px}.pick label{display:flex;gap:8px;align-items:center;min-height:36px}
input[type=radio]{width:20px;height:20px;accent-color:var(--teal);margin:0}
input.t{width:100%;max-width:380px;font:inherit;padding:12px 14px;border:1.5px solid #8FA6A3;border-radius:12px;background:#fff;color:var(--ink);margin-bottom:16px}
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
    """Google Play và App Store đòi một trang xoá tài khoản mở được khi đã gỡ app."""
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
        else "<p>Tài khoản chỉ đăng ký bằng số điện thoại thì gửi yêu cầu trong app. Trang này chưa gửi được mã qua tin nhắn.</p>"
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
