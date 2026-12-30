#!/usr/bin/env bash
# Nối trang Facebook để Console tự đăng bài đúng giờ hẹn. Chạy trên máy chủ:
#   ssh -t root@MAY_CHU bash /opt/goan/deploy/set-facebook.sh
# Cách lấy ba thứ dưới đây: mục "Nối trang Facebook" trong deploy/README.md.
# App Secret chỉ dùng một lần để đổi khoá, không lưu lại. Khoá của trang được mã hoá trong DB.
set -euo pipefail
cd "$(dirname "$0")"
DC=(docker compose -f docker-compose.prod.yml)

read -rp "App ID: " FACEBOOK_APP_ID
read -rsp "App Secret (chữ không hiện): " SECRET; echo
read -rsp "Mã truy cập người dùng (chữ không hiện): " TOKEN; echo

[[ "$FACEBOOK_APP_ID" =~ ^[0-9]+$ ]] || { echo "App ID chỉ gồm chữ số."; exit 1; }
[[ "$SECRET" =~ ^[A-Za-z0-9]+$ ]] || { echo "App Secret trống hoặc có ký tự lạ."; exit 1; }
[[ "$TOKEN" =~ ^[A-Za-z0-9_-]+$ ]] || { echo "Mã truy cập trống hoặc có ký tự lạ."; exit 1; }

export FACEBOOK_APP_ID
connect() {
  printf '%s\n%s\n' "$SECRET" "$TOKEN" |
    "${DC[@]}" exec -T -e FACEBOOK_APP_ID api python -m scripts.check_facebook "$@"
}

CODE=0
connect || CODE=$?
if [ "$CODE" = 2 ]; then
  read -rp "Gõ dãy số của trang muốn nối: " PAGE
  [[ "$PAGE" =~ ^[0-9]+$ ]] || { echo "Mã trang chỉ gồm chữ số."; exit 1; }
  CODE=0
  connect "$PAGE" || CODE=$?
fi
[ "$CODE" = 0 ] || { echo "Chưa nối. Máy chủ giữ nguyên như cũ."; exit 1; }
echo "Xong. Vào Console, Marketing, Lịch đăng bài, hẹn một bài thử rồi mở trang bằng tài khoản khác để xem."
