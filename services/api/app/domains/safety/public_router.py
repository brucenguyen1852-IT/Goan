"""Bề mặt không đăng nhập: ảnh biên bản (URL ký hạn) và trang theo dõi chuyến cho người nhà."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.domains.safety import service

router = APIRouter(prefix="/public", tags=["public"])
page_router = APIRouter(tags=["public"])


@router.get("/handover-photo/{trip_id}/{name}", include_in_schema=False)
async def handover_photo(
    trip_id: str, name: str, e: int = Query(...), s: str = Query(..., max_length=64)
) -> FileResponse:
    path = service.resolve_photo(f"handover/{trip_id}/{name}", e, s)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=600"})


@router.get("/track/{token}")
async def public_track(token: str, db: AsyncSession = Depends(get_db)) -> dict:
    return await service.public_track(db, token)


@page_router.get("/t/{token}", response_class=HTMLResponse, include_in_schema=False)
async def track_page(token: str) -> HTMLResponse:
    # Token chỉ được nhúng dưới dạng chuỗi JSON đã escape — không chèn thẳng vào HTML.
    import json

    safe = json.dumps(token[:40]).replace("<", "\\u003c")
    return HTMLResponse(
        TRACK_HTML.replace("__TOKEN__", safe),
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
    )


TRACK_HTML = """<!doctype html>
<html lang="vi"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>Theo dõi chuyến GoAn</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css">
<style>
:root{--navy:#0B3663;--green:#27A243;--ink:#14202e;--mute:#5b6878;--line:#e3e8ee}
*{box-sizing:border-box}html,body{margin:0;height:100%;font-family:-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink)}
#map{position:fixed;inset:0;background:#eef1f4}
.sheet{position:fixed;left:0;right:0;bottom:0;background:#fff;border-radius:16px 16px 0 0;box-shadow:0 -2px 18px rgba(11,54,99,.12);padding:18px 20px 22px;max-width:560px;margin:0 auto}
.brand{display:flex;align-items:center;gap:8px;font-weight:700;color:var(--navy);font-size:15px}
.dot{width:9px;height:9px;border-radius:50%;background:var(--green)}
.dot.off{background:#a9b3bf}
h1{font-size:20px;margin:10px 0 2px}
.sub{color:var(--mute);font-size:14px;margin:0 0 14px}
.row{display:flex;gap:12px;padding:10px 0;border-top:1px solid var(--line);font-size:14px}
.row b{display:block;font-weight:600;color:var(--mute);font-size:12px;margin-bottom:2px}
.err{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;padding:24px;text-align:center;background:#fff;font-size:16px;color:var(--mute)}
.call{display:block;margin-top:14px;text-align:center;padding:12px;border-radius:10px;border:1px solid #d33;color:#c62828;text-decoration:none;font-weight:600}
</style></head><body>
<div id="map"></div>
<div class="sheet" id="sheet" hidden>
  <div class="brand"><span class="dot" id="live"></span>GoAn · Lái hộ</div>
  <h1 id="status">Đang tải…</h1>
  <p class="sub" id="driver"></p>
  <div class="row"><div><b>Điểm đón</b><span id="pickup"></span></div></div>
  <div class="row"><div><b>Điểm đến</b><span id="dropoff"></span></div></div>
  <div class="row"><div><b>Cập nhật</b><span id="updated">—</span></div></div>
  <a class="call" href="tel:113">Khẩn cấp: gọi 113</a>
</div>
<div class="err" id="err" hidden></div>
<script src="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const TOKEN = __TOKEN__;
const map = L.map("map", {zoomControl:false}).setView([16.0544,108.2022], 13);
L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {maxZoom:16, attribution:"© Esri, OpenStreetMap"}).addTo(map);
const pin = (c) => L.circleMarker([0,0], {radius:8, color:"#fff", weight:3, fillColor:c, fillOpacity:1});
const pk = pin("#0B3663"), dp = pin("#14202e"), car = pin("#27A243").setRadius(10);
let fitted = false;
const $ = (id) => document.getElementById(id);
async function tick(){
  try{
    const r = await fetch("/api/v1/public/track/" + encodeURIComponent(TOKEN), {cache:"no-store"});
    if(!r.ok){ $("err").textContent = r.status === 404 ? "Link theo dõi không còn hiệu lực." : "Không tải được chuyến. Thử lại sau."; $("err").hidden=false; $("sheet").hidden=true; return; }
    const t = await r.json();
    $("sheet").hidden=false; $("err").hidden=true;
    $("status").textContent = t.status_label;
    $("driver").textContent = t.driver ? (t.driver.name + (t.driver.rating ? " · " + Number(t.driver.rating).toFixed(1) + "★" : "")) : "Chưa có tài xế";
    $("pickup").textContent = t.pickup.address || "—";
    $("dropoff").textContent = t.dropoff.address || "—";
    $("live").className = "dot" + (t.live ? "" : " off");
    const pts = [];
    pk.setLatLng([t.pickup.lat,t.pickup.lng]).addTo(map); pts.push([t.pickup.lat,t.pickup.lng]);
    if(t.dropoff.lat!=null){ dp.setLatLng([t.dropoff.lat,t.dropoff.lng]).addTo(map); pts.push([t.dropoff.lat,t.dropoff.lng]); }
    if(t.position){ car.setLatLng([t.position.lat,t.position.lng]).addTo(map); pts.push([t.position.lat,t.position.lng]);
      $("updated").textContent = t.position.at ? new Date(t.position.at).toLocaleTimeString("vi-VN") : "vừa xong"; }
    else { map.removeLayer(car); $("updated").textContent = t.live ? "Chờ tín hiệu định vị" : "Chuyến không còn diễn ra"; }
    if(!fitted && pts.length){ map.fitBounds(pts, {paddingTopLeft:[40,40], paddingBottomRight:[40,300], maxZoom:15}); fitted = true; }
    if(t.live) setTimeout(tick, 8000);
  }catch(e){ setTimeout(tick, 15000); }
}
tick();
</script></body></html>"""
