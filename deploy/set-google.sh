#!/usr/bin/env bash
# Bật Google Maps: tìm địa chỉ, tính đường, bản đồ trên website. Chạy trên máy chủ:
#   ssh -t root@MAY_CHU bash /opt/goan/deploy/set-google.sh
# Cần hai khoá KHÁC nhau, vì khoá website ai xem trang cũng thấy:
#   khoá máy chủ: giới hạn theo địa chỉ IP máy chủ
#   khoá website: giới hạn theo tên miền https://goan.dpdns.org/*
# Chưa có khoá website thì để trống: website giữ bản đồ cũ, hai app vẫn dùng Google.
# Quay về như cũ: sửa MAPS_PROVIDER=osrm trong services/api/.env rồi khởi động lại.
set -euo pipefail
cd "$(dirname "$0")"
ENVF=../services/api/.env
DC=(docker compose -f docker-compose.prod.yml)
. ./apply-env.sh

read -rsp "Khoá máy chủ (chữ không hiện): " GOOGLE_MAPS_KEY; echo
read -rsp "Khoá website (chữ không hiện, để trống nếu chưa có): " GOOGLE_MAPS_WEB_KEY; echo
[[ "$GOOGLE_MAPS_KEY" =~ ^[A-Za-z0-9_-]{30,}$ ]] || { echo "Khoá máy chủ trống hoặc có ký tự lạ."; exit 1; }
[[ "$GOOGLE_MAPS_WEB_KEY" =~ ^([A-Za-z0-9_-]{30,})?$ ]] || { echo "Khoá website có ký tự lạ."; exit 1; }
[ "$GOOGLE_MAPS_KEY" != "$GOOGLE_MAPS_WEB_KEY" ] || { echo "Hai khoá phải khác nhau: khoá website ai cũng xem được."; exit 1; }

get() { printf 'url = "https://maps.googleapis.com/maps/api/%s&key=%s"\n' "$1" "$2" | curl -s -m 15 -K - || true; }
BAD=0
ask() {
  local out
  out=$(get "$2" "$GOOGLE_MAPS_KEY")
  if grep -qE '"status" *: *"OK"' <<<"$out"; then echo "  ĐƯỢC      $1"; return; fi
  BAD=1
  echo "  CHƯA ĐƯỢC $1"
  grep -oE '"error_message" *: *"[^"]*"' <<<"$out" | head -1 | cut -c1-260 || true
}
echo "1/2 Hỏi thử Google bằng khoá máy chủ…"
ask "Tìm địa chỉ (Places API)" "place/autocomplete/json?input=100+Nguyen+Van+Linh+Da+Nang&components=country:vn"
ask "Đọc địa chỉ từ vị trí ghim (Geocoding API)" "geocode/json?latlng=16.0603,108.2097"
ask "Tính đường đi (Directions API)" "directions/json?origin=16.0801,108.2465&destination=16.0603,108.2097"
[ "$BAD" = 0 ] || { echo "Chưa bật. Dòng tiếng Anh ở trên là lý do Google báo. Máy chủ giữ nguyên như cũ."; exit 1; }

if [ -n "$GOOGLE_MAPS_WEB_KEY" ] && ! get "geocode/json?latlng=16.0603,108.2097" "$GOOGLE_MAPS_WEB_KEY" | grep -qi "referer"; then
  echo "Khoá website chưa giới hạn theo tên miền, người lạ lấy được sẽ dùng tiền của bạn."
  echo "Vào Google Cloud, mục Credentials, bấm vào khoá, chọn Websites, thêm https://goan.dpdns.org/* rồi chạy lại."
  exit 1
fi

echo "2/2 Bật Google Maps và khởi động lại…"
MAPS_PROVIDER=google
export MAPS_PROVIDER GOOGLE_MAPS_KEY GOOGLE_MAPS_WEB_KEY
apply_env MAPS_PROVIDER GOOGLE_MAPS_KEY GOOGLE_MAPS_WEB_KEY
echo "Đã bật Google Maps."
