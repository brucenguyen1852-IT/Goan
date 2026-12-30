#!/usr/bin/env bash
# Bật hoá đơn điện tử S-Invoice. Chạy trên máy chủ, cần gõ tay nên phải có màn hình:
#   ssh -t root@MAY_CHU bash /opt/goan/deploy/set-einvoice.sh
# Mật khẩu gõ vào không hiện, không vào lịch sử lệnh. Chỉ đăng nhập và xem mẫu, không lập hoá đơn nào.
set -euo pipefail
cd "$(dirname "$0")"
ENVF=../services/api/.env
DC=(docker compose -f docker-compose.prod.yml)
. ./apply-env.sh

NAMES=(EINVOICE_PROVIDER EINVOICE_USERNAME EINVOICE_PASSWORD EINVOICE_TEMPLATE EINVOICE_SERIES)
EINVOICE_PROVIDER=sinvoice
read -rp "Tên đăng nhập S-Invoice: " EINVOICE_USERNAME
IFS= read -rsp "Mật khẩu (dán rồi Enter, chữ không hiện): " EINVOICE_PASSWORD; echo
read -rp "Mẫu số, ví dụ 2/001: " EINVOICE_TEMPLATE
read -rp "Ký hiệu, ví dụ C27TGA: " EINVOICE_SERIES

ask() {
  grep -Eq "^$1=[\"']?[^\"'[:space:]]" "$ENVF" && return
  read -rp "$2: " "$1"
  NAMES+=("$1")
}
ask COMPANY_NAME "Tên công ty, đúng như giấy đăng ký"
ask COMPANY_TAX_CODE "Mã số thuế công ty"
ask COMPANY_ADDRESS "Địa chỉ công ty, đúng như giấy đăng ký"

for k in "${NAMES[@]}"; do
  [ -n "${!k}" ] || { echo "$k còn trống."; exit 1; }
  [[ "${!k}" != *[\'\\]* ]] || { echo "$k không được có dấu nháy đơn hay \\."; exit 1; }
done
[[ "$EINVOICE_TEMPLATE" =~ ^[12]/[0-9]+$ ]] || { echo "Mẫu số phải như 2/001."; exit 1; }
[[ "$EINVOICE_SERIES" =~ ^[CK][0-9]{2}[A-Z][A-Z0-9]{2}$ ]] || { echo "Ký hiệu phải như C27TGA."; exit 1; }
[[ "${COMPANY_TAX_CODE-0000000000}" =~ ^[0-9]{10}(-[0-9]{3})?$ ]] || { echo "Mã số thuế công ty chưa đúng."; exit 1; }

export "${NAMES[@]}"
PASS=()
for k in "${NAMES[@]}"; do PASS+=(-e "$k"); done
echo "1/2 Đăng nhập S-Invoice và tìm mẫu, chưa lập hoá đơn nào…"
"${DC[@]}" exec -T "${PASS[@]}" api python -m scripts.check_einvoice </dev/null ||
  { echo "Chưa bật. Máy chủ giữ nguyên như cũ."; exit 1; }

echo "2/2 Bật hoá đơn điện tử và khởi động lại…"
for k in "${NAMES[@]}"; do printf -v "$k" "'%s'" "${!k}"; done
apply_env "${NAMES[@]}"
echo "Đã bật. Hoá đơn thật đầu tiên phải mở PDF so từng dòng với Console."
