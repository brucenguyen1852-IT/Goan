#!/usr/bin/env bash
# Bật SMS thật qua eSMS. Chạy trên máy chủ, cần gõ tay nên phải có màn hình:
#   ssh -t root@MAY_CHU bash /opt/goan/deploy/set-sms.sh
# Khoá gõ vào không hiện, không vào lịch sử lệnh. Gửi thử được rồi mới ghi vào .env.
set -euo pipefail
cd "$(dirname "$0")"
ENVF=../services/api/.env
DC=(docker compose -f docker-compose.prod.yml)
. ./apply-env.sh

read -rsp "ApiKey (dán rồi Enter, chữ không hiện): " SMS_API_KEY; echo
read -rsp "SecretKey (dán rồi Enter, chữ không hiện): " SMS_SECRET_KEY; echo
read -rp "Brandname [GOAN]: " SMS_BRANDNAME; SMS_BRANDNAME="${SMS_BRANDNAME:-GOAN}"
echo "Mẫu tin phải đúng từng chữ với mẫu đã duyệt, chỗ mã ghi {OTP}."
read -rp "Mẫu tin: " SMS_OTP_TEMPLATE
read -rp "Số điện thoại của bạn để nhận tin thử: " PHONE

[[ "$SMS_API_KEY" =~ ^[A-Za-z0-9]+$ && "$SMS_SECRET_KEY" =~ ^[A-Za-z0-9]+$ ]] || { echo "Khoá trống hoặc có ký tự lạ."; exit 1; }
[[ "$SMS_BRANDNAME" =~ ^[A-Za-z0-9._\ -]+$ ]] || { echo "Brandname có ký tự lạ."; exit 1; }
[[ "$SMS_OTP_TEMPLATE" == *"{OTP}"* ]] || { echo "Mẫu tin thiếu {OTP}."; exit 1; }
[[ "$SMS_OTP_TEMPLATE" != *[\'\"\$\#\\]* ]] || { echo "Mẫu tin không được có dấu nháy, \$, # hay \\."; exit 1; }
[[ "$PHONE" =~ ^[0-9+]+$ ]] || { echo "Số điện thoại chưa đúng."; exit 1; }

SMS_PROVIDER=esms
export SMS_PROVIDER SMS_API_KEY SMS_SECRET_KEY SMS_BRANDNAME SMS_OTP_TEMPLATE
try() {
  "${DC[@]}" exec -T -e SMS_PROVIDER -e SMS_API_KEY -e SMS_SECRET_KEY -e SMS_BRANDNAME -e SMS_OTP_TEMPLATE \
    api python -m scripts.check_sms "$@" </dev/null
}

echo "1/3 Hỏi thử eSMS, chưa gửi và chưa tốn tiền…"
try "$PHONE" || { echo "Chưa bật. Máy chủ giữ nguyên như cũ."; exit 1; }
echo "2/3 Gửi một tin thật tới $PHONE…"
try "$PHONE" --that || { echo "Chưa bật. Máy chủ giữ nguyên như cũ."; exit 1; }
read -rp "Điện thoại đã nhận được tin chưa? Gõ co để bật: " OK
[ "$OK" = "co" ] || { echo "Chưa bật. Máy chủ giữ nguyên như cũ."; exit 1; }

echo "3/3 Bật SMS và khởi động lại…"
grep -q '^SMS_PROVIDER=zalo$' "$ENVF" && SMS_PROVIDER=zalo
apply_env SMS_PROVIDER SMS_API_KEY SMS_SECRET_KEY SMS_BRANDNAME SMS_OTP_TEMPLATE
echo "Đã bật SMS thật. Nếu đang gửi qua Zalo thì SMS là đường dự phòng."
