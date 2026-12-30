#!/usr/bin/env bash
# Gắn tên miền và HTTPS cho GoAn. Chạy trên máy chủ, sau khi mỗi tên miền đã có bản ghi A trỏ về máy chủ:
#   ssh -t root@MAY_CHU bash /opt/goan/deploy/set-domain.sh goan.dpdns.org console.goan.dpdns.org
# Tên thứ nhất là website và link gửi khách. Tên thứ hai là Console; bỏ trống thì Console vẫn mở ở tên thứ nhất.
# Các tên sau nữa cũng là Console, mỗi phòng ban một địa chỉ. Chạy lại thì phải gõ đủ mọi tên.
# Chỉ thêm một file nginx riêng của GoAn; lỗi ở bước nào thì trả về như cũ, website khác giữ nguyên.
set -euo pipefail
cd "$(dirname "$0")"
ENVF=../services/api/.env
DC=(docker compose -f docker-compose.prod.yml)
. ./apply-env.sh

DOMAIN="${1:-}"
CONSOLES="${*:2}"
NAMES="$DOMAIN${CONSOLES:+ $CONSOLES}"
CONF=/etc/nginx/conf.d/goan.conf
CERT="/etc/letsencrypt/live/$DOMAIN/fullchain.pem"
IP="$(ip -4 route get 1.1.1.1 | grep -oP 'src \K\S+')"
[ -n "$DOMAIN" ] && [ -z "$(printf '%s\n' $NAMES | sort | uniq -d)" ] || { echo "Gọi kèm tên miền, ví dụ: set-domain.sh goan.dpdns.org console.goan.dpdns.org"; exit 1; }
for d in $NAMES; do
  [[ "$d" =~ ^[a-z0-9.-]+\.[a-z]+$ ]] || { echo "Tên miền '$d' không đúng dạng."; exit 1; }
  SEEN="$(getent ahostsv4 "$d" | awk '{print $1}' | sort -u | paste -sd' ' || true)"
  [ "$SEEN" = "$IP" ] || { echo "$d đang trỏ về '${SEEN:-chưa đâu cả}', cần trỏ về $IP. Thêm bản ghi A rồi chạy lại."; exit 1; }
done

OLD=""
if [ -f "$CONF" ]; then OLD="$(mktemp)"; cp "$CONF" "$OLD"; fi
OLD_ENV="$(mktemp)"
cp .env "$OLD_ENV"
undo() {
  trap - ERR EXIT
  if [ -n "$OLD" ]; then cp "$OLD" "$CONF"; else rm -f "$CONF"; fi
  nginx -t -q && systemctl reload nginx
  if ! cmp -s "$OLD_ENV" .env; then cp "$OLD_ENV" .env; "${DC[@]}" up -d --no-build --no-deps caddy </dev/null; fi
  echo "Chưa bật được. Đã trả mọi thứ về như cũ."
  exit 1
}
trap undo ERR

render() { sed -e "s/__DOMAIN__/$DOMAIN/g" -e "s/__NAMES__/$NAMES/g" nginx-goan.conf; }
covered() { local d; for d in $NAMES; do openssl x509 -in "$CERT" -noout -checkhost "$d" 2>/dev/null | grep -q 'does match' || return 1; done; }

mkdir -p /var/www/goan-acme
if ! covered; then
  echo "1/4 Xin chứng chỉ HTTPS…"
  if [ -f "$CERT" ]; then render > "$CONF"; else render | sed '/listen 443/,$d' | sed '$d' | sed '$d' > "$CONF"; fi
  nginx -t -q
  systemctl reload nginx
  ARGS=()
  for d in $NAMES; do ARGS+=(-d "$d"); done
  certbot certonly --webroot -w /var/www/goan-acme --cert-name "$DOMAIN" --expand "${ARGS[@]}" --non-interactive --deploy-hook "systemctl reload nginx"
fi
echo "2/4 Bật HTTPS…"
render > "$CONF"
nginx -t -q
systemctl reload nginx

echo "3/4 Chia website và Console…"
WANT="${CONSOLES:+$DOMAIN}"
grep -v '^GOAN_WEB_HOST=' "$OLD_ENV" > .env || true
[ -z "$WANT" ] || echo "GOAN_WEB_HOST=$WANT" >> .env
"${DC[@]}" up -d --no-build --no-deps caddy </dev/null
get() { curl -sS --max-time 20 --retry 8 --retry-delay 2 --retry-connrefused --resolve "$1:443:127.0.0.1" "${@:3}" "https://$1$2"; }
has() { local body; body="$(get "$1" "$2" -f)"; [[ "$body" == *"$3"* ]]; }
ok() { local code; code="$(get "$1" "${3:-/api/v1/ops/auth/me}" -o /dev/null -w '%{http_code}')"; [ "$code" = "$2" ]; }
has "$DOMAIN" /ready '"ready":true' || undo
if [ -n "$CONSOLES" ]; then
  has "$DOMAIN" / 'id="tai-app"' || undo
  ok "$DOMAIN" 404 || undo
  ok "$DOMAIN" 302 /gioi-thieu || undo
  for c in $CONSOLES; do
    has "$c" / 'id="root"' || undo
    ok "$c" 401 || undo
  done
fi
trap - ERR

CHANGED=()
if ! grep -q "^PUBLIC_BASE_URL=https://$DOMAIN\$" "$ENVF"; then
  export PUBLIC_BASE_URL="https://$DOMAIN"
  CHANGED+=(PUBLIC_BASE_URL)
fi
HOSTS="${CONSOLES// /,}"
if [ "$(sed -n 's/^CONSOLE_HOSTS=//p' "$ENVF" | tail -1)" != "$HOSTS" ]; then
  export CONSOLE_HOSTS="$HOSTS"
  CHANGED+=(CONSOLE_HOSTS)
fi
if [ "${#CHANGED[@]}" -eq 0 ]; then
  echo "4/4 Link gửi khách và danh sách địa chỉ Console đã đúng."
else
  echo "4/4 Đổi link theo dõi, link mã QR, danh sách địa chỉ Console…"
  trap undo EXIT
  apply_env "${CHANGED[@]}"
  trap - EXIT
fi
echo "Xong. Website: https://$DOMAIN"
for c in $CONSOLES; do echo "Console: https://$c"; done
