#!/usr/bin/env bash
# Chạy TRÊN MÁY CHỦ (Ubuntu/Debian), quyền root, từ /opt/goan/deploy.
# Gọi bởi GitHub Actions (.github/workflows/deploy.yml); chạy lại bao nhiêu lần cũng được:
# lần đầu cài Docker + tạo secret, các lần sau chỉ build lại và khởi động lại.
#   GOAN_SITE=goan.vn bash server-setup.sh     # có tên miền -> HTTPS tự động
#   GOAN_SITE=:80     bash server-setup.sh     # chưa có tên miền -> HTTP theo IP
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(cd .. && pwd)"
ENVF="$ROOT/services/api/.env"
SITE="${GOAN_SITE:-:80}"

say() { printf '\n== %s\n' "$*"; }

say "Kiểm tra Docker"
if ! command -v docker >/dev/null 2>&1; then
  apt-get update -y >/dev/null
  apt-get install -y ca-certificates curl openssl >/dev/null
  curl -fsSL https://get.docker.com | sh
fi
docker compose version >/dev/null

say "Tường lửa"
# Chỉ THÊM luật mở cổng khi tường lửa đã bật sẵn. Không tự bật tường lửa: máy chủ này còn chạy
# các dịch vụ khác, bật lên có thể chặn mất cổng của chúng.
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  ufw allow OpenSSH >/dev/null || ufw allow 22/tcp >/dev/null
  ufw allow 80/tcp >/dev/null
  ufw allow 443/tcp >/dev/null
  echo "ufw đang bật — đã mở 22, 80, 443"
else
  echo "ufw không bật — giữ nguyên"
fi

if [ ! -f "$ENVF" ]; then
  say "Tạo secret lần đầu (giữ nguyên ở các lần triển khai sau)"
  PGPW="$(openssl rand -hex 24)"
  umask 077
  cat > "$ENVF" <<ENV
APP_NAME=GoAn Backend
ENV=production
DEBUG=false
API_V1_PREFIX=/api/v1
LOCAL_TZ=Asia/Ho_Chi_Minh
JWT_SECRET=$(openssl rand -hex 32)
NATIONAL_ID_ENCRYPTION_KEY=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$PGPW
PGPASSWORD=$PGPW
DATABASE_URL=postgresql+asyncpg://goan:$PGPW@postgres:5432/goan
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2
MAPS_PROVIDER=osrm
# SMS OTP: "log" = chưa gửi SMS thật, mã ghi trong log máy chủ (chạy thử nội bộ).
# Có tài khoản eSMS + Brandname thì đổi thành esms và điền 3 dòng dưới.
SMS_PROVIDER=log
SMS_API_KEY=
SMS_SECRET_KEY=
SMS_BRANDNAME=
ENV
  chmod 600 "$ENVF"
fi

# Dọn file rác do máy Mac chèn vào gói (._xxx) — alembic đọc nhầm chúng thành migration.
find "$ROOT" -name '._*' -delete 2>/dev/null || true
find "$ROOT" -name '.DS_Store' -delete 2>/dev/null || true

# Cổng 80/443 đã có chương trình khác (vd nginx đang phục vụ các website khác) thì KHÔNG
# tranh cổng: GoAn chạy ở cổng riêng, các website cũ giữ nguyên.
HTTP_BIND=80; HTTPS_BIND=443
if ss -ltnp 2>/dev/null | grep -E ':(80|443)\s' | grep -vq docker-proxy; then
  # Chọn cổng còn trống (bỏ qua cổng chính GoAn đang giữ từ lần trước).
  docker compose -f docker-compose.prod.yml stop caddy >/dev/null 2>&1 || true
  PREV="$(grep -s '^GOAN_HTTP_BIND=' .env | cut -d= -f2)"
  HTTP_BIND=""
  for p in ${GOAN_PORT:-} $PREV 8088 8090 8188 8288 8388 9080 9180; do
    [ -z "$p" ] && continue
    if ! ss -ltnH "( sport = :$p )" 2>/dev/null | grep -q .; then HTTP_BIND="$p"; break; fi
  done
  [ -z "$HTTP_BIND" ] && { echo "Không tìm được cổng trống cho GoAn"; exit 1; }
  HTTPS_BIND="127.0.0.1:18443"
  SITE=":80"
  echo "Cổng 80/443 đang được dùng bởi: $(ss -ltnp | grep -E ':(80|443)\s' | grep -oE 'users:\(\("[^"]+' | sort -u | sed 's/users:((\"//' | tr '\n' ' ')"
  echo "=> GoAn chạy ở cổng $HTTP_BIND, không đụng tới các website hiện có."
  command -v ufw >/dev/null 2>&1 && ufw allow "$HTTP_BIND"/tcp >/dev/null || true
fi

# Cài đặt thêm qua các bản cập nhật: chỉ THÊM dòng còn thiếu, không đổi giá trị đã có.
grep -q '^PUSH_PROVIDER=' "$ENVF" || echo 'PUSH_PROVIDER=expo' >> "$ENVF"
grep -q '^PAYMENT_MODE=' "$ENVF" || echo 'PAYMENT_MODE=cash_to_driver' >> "$ENVF"

say "Địa chỉ phục vụ: $SITE (cổng ngoài $HTTP_BIND)"
printf 'GOAN_SITE=%s\nGOAN_HTTP_BIND=%s\nGOAN_HTTPS_BIND=%s\n' "$SITE" "$HTTP_BIND" "$HTTPS_BIND" > .env

say "Build và khởi động (lần đầu mất 3–6 phút)"
docker compose -f docker-compose.prod.yml up -d --build --remove-orphans
# Caddyfile gắn kiểu bind mount theo file: giải nén ghi đè tạo file mới nên container vẫn thấy bản cũ — khởi động lại caddy để gắn lại.
docker compose -f docker-compose.prod.yml restart caddy >/dev/null 2>&1 || true

say "Chờ backend sẵn sàng"
for i in $(seq 1 60); do
  if docker compose -f docker-compose.prod.yml exec -T api python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3).status==200 else 1)" 2>/dev/null; then
    echo "Backend OK"; break
  fi
  sleep 3
  [ "$i" = 60 ] && { echo "Backend chưa lên, xem: docker compose -f docker-compose.prod.yml logs api"; exit 1; }
done

ACC="$ROOT/tai-khoan-console.txt"
if [ ! -s "$ACC" ]; then
  say "Tạo tài khoản quản trị Console đầu tiên"
  umask 077
  docker compose -f docker-compose.prod.yml exec -T api python -m scripts.seed_iam admin@goan.vn "Quản trị viên" 2>/dev/null | grep -v "bcrypt\|Traceback\|File \|AttributeError\|version = \|\^" > "$ACC" || true
  cat "$ACC"
else
  say "Tài khoản quản trị đã tạo từ lần trước (xem $ACC trên máy chủ)"
fi

# Mỗi lần triển khai để lại một image cũ. Chỉ dọn image của GoAn, không đụng website khác.
docker image prune -f --filter "label=com.docker.compose.project=goan" >/dev/null 2>&1 || true

say "Trạng thái"
docker compose -f docker-compose.prod.yml ps --format 'table {{.Service}}\t{{.Status}}'
