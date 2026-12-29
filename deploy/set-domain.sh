#!/usr/bin/env bash
# Gắn tên miền và HTTPS cho GoAn. Chạy trên máy chủ, sau khi tên miền đã có bản ghi A trỏ về máy chủ:
#   ssh -t root@MAY_CHU bash /opt/goan/deploy/set-domain.sh goan.dpdns.org
# Chỉ thêm một file nginx riêng của GoAn; lỗi ở bước nào thì gỡ file đó ra, website khác giữ nguyên.
set -euo pipefail
cd "$(dirname "$0")"
ENVF=../services/api/.env
DC=(docker compose -f docker-compose.prod.yml)
. ./apply-env.sh

DOMAIN="${1:-}"
[[ "$DOMAIN" =~ ^[a-z0-9.-]+\.[a-z]+$ ]] || { echo "Gọi kèm tên miền, ví dụ: set-domain.sh goan.dpdns.org"; exit 1; }
CONF=/etc/nginx/conf.d/goan.conf
IP="$(ip -4 route get 1.1.1.1 | grep -oP 'src \K\S+')"
SEEN="$(getent ahostsv4 "$DOMAIN" | awk '{print $1}' | sort -u | paste -sd' ' || true)"
[ "$SEEN" = "$IP" ] || { echo "Tên miền đang trỏ về '${SEEN:-chưa đâu cả}', cần trỏ về $IP. Thêm bản ghi A rồi chạy lại."; exit 1; }

OLD=""
if [ -f "$CONF" ]; then OLD="$(mktemp)"; cp "$CONF" "$OLD"; fi
undo() {
  if [ -n "$OLD" ]; then cp "$OLD" "$CONF"; else rm -f "$CONF"; fi
  nginx -t -q && systemctl reload nginx
  echo "Chưa bật được. Đã trả nginx về như cũ."
}
trap undo ERR

mkdir -p /var/www/goan-acme
if [ ! -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ]; then
  echo "1/3 Xin chứng chỉ HTTPS…"
  sed -e "s/__DOMAIN__/$DOMAIN/g" -e '/listen 443/,$d' nginx-goan.conf | sed '$d' | sed '$d' > "$CONF"
  nginx -t -q
  systemctl reload nginx
  certbot certonly --webroot -w /var/www/goan-acme -d "$DOMAIN" --non-interactive --deploy-hook "systemctl reload nginx"
fi
echo "2/3 Bật HTTPS…"
sed "s/__DOMAIN__/$DOMAIN/g" nginx-goan.conf > "$CONF"
nginx -t -q
systemctl reload nginx
sleep 1
curl -fsS --retry 5 --retry-delay 2 --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/ready"; echo
trap - ERR

echo "3/3 Đổi link theo dõi, link mã QR sang tên miền…"
export PUBLIC_BASE_URL="https://$DOMAIN"
apply_env PUBLIC_BASE_URL
echo "Xong: https://$DOMAIN"
