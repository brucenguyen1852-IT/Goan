#!/usr/bin/env bash
# Gửi mã đăng nhập qua Zalo OA (ZBS Template Message). Chạy trên máy chủ:
#   ssh -t root@MAY_CHU bash /opt/goan/deploy/set-zalo.sh
# Refresh token của Zalo chỉ dùng được MỘT lần: chạy xong là GoAn giữ khoá mới, khoá cũ hết dùng.
# Hệ thống khác đang chạy cùng App ID sẽ mất kết nối, nên GoAn cần App ID riêng.
set -euo pipefail
cd "$(dirname "$0")"
ENVF=../services/api/.env
DC=(docker compose -f docker-compose.prod.yml)
. ./apply-env.sh

read -rp "App ID: " ZALO_APP_ID
read -rsp "Secret Key của app (chữ không hiện): " ZALO_APP_SECRET; echo
read -rsp "Refresh Token (chữ không hiện, để trống nếu lần trước đã lưu): " REFRESH; echo
read -rp "Mã mẫu tin OTP: " ZALO_OTP_TEMPLATE_ID
read -rp "Số điện thoại có Zalo để nhận tin thử: " PHONE

[[ "$ZALO_APP_ID" =~ ^[0-9]+$ ]] || { echo "App ID chỉ gồm chữ số."; exit 1; }
[[ "$ZALO_APP_SECRET" =~ ^[A-Za-z0-9_-]+$ ]] || { echo "Secret Key trống hoặc có ký tự lạ."; exit 1; }
[[ "$REFRESH" =~ ^[A-Za-z0-9_.-]*$ ]] || { echo "Refresh Token có ký tự lạ."; exit 1; }
[[ "$ZALO_OTP_TEMPLATE_ID" =~ ^[A-Za-z0-9]+$ ]] || { echo "Mã mẫu tin chưa đúng."; exit 1; }
[[ "$PHONE" =~ ^[0-9+]+$ ]] || { echo "Số điện thoại chưa đúng."; exit 1; }

SMS_PROVIDER=zalo
export SMS_PROVIDER ZALO_APP_ID ZALO_APP_SECRET ZALO_OTP_TEMPLATE_ID
try() {
  "${DC[@]}" exec -T -e SMS_PROVIDER -e ZALO_APP_ID -e ZALO_APP_SECRET -e ZALO_OTP_TEMPLATE_ID \
    api python -m scripts.check_zalo "$@"
}

if [ -n "$REFRESH" ]; then
  echo "1/3 Xin khoá mới từ Zalo…"
  try save <<<"$REFRESH" || { echo "Chưa bật. Máy chủ giữ nguyên như cũ."; exit 1; }
fi
echo "2/3 Gửi một tin thật tới Zalo của $PHONE…"
try send "$PHONE" </dev/null || { echo "Chưa bật. Khoá Zalo đã lưu, lần sau để trống Refresh Token."; exit 1; }
read -rp "Zalo đã nhận được mã chưa? Gõ co để bật: " OK
[ "$OK" = "co" ] || { echo "Chưa bật. Khoá Zalo đã lưu, lần sau để trống Refresh Token."; exit 1; }

echo "3/3 Bật gửi mã qua Zalo và khởi động lại…"
apply_env SMS_PROVIDER ZALO_APP_ID ZALO_APP_SECRET ZALO_OTP_TEMPLATE_ID
echo "Đã bật gửi mã qua Zalo."
