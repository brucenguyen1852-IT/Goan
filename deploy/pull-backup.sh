#!/bin/bash
# Chép bản sao lưu ra KHỎI máy chủ, mã hoá trước khi chạm ổ đĩa. Chạy trên máy nhận (Mac hoặc Linux).
#
# Vì sao: backup.sh để bản dump cùng máy với dữ liệu, hỏng ổ là mất cả hai. Ngoài ra ảnh giấy tờ, biên
# bản xe (volume apivar) và hai file .env không nằm trong bản dump; thiếu .env thì mất khoá giải mã số CCCD,
# có bản dump cũng không đọc lại được.
#
# Mã hoá bằng khoá công khai nên chạy hằng ngày không cần mật khẩu. Mở ra thì cần file khoá VÀ mật khẩu.
#
#   pull-backup.sh khoa          tạo khoá, chỉ một lần, tự gõ mật khẩu
#   pull-backup.sh chep          chép một bản về
#   pull-backup.sh mo <file> <thư-mục-mới>   giải mã và bung ra
set -euo pipefail
umask 077

HOST="${GOAN_BACKUP_HOST:-root@103.167.88.194}"
KEY="${GOAN_BACKUP_SSH_KEY:-$HOME/.ssh/goan_deploy}"
DEST="${GOAN_BACKUP_DEST:-$HOME/GoAn-sao-luu}"
KEEP="${GOAN_BACKUP_KEEP:-30}"
MAX_AGE_HOURS="${GOAN_BACKUP_MAX_AGE_HOURS:-36}"
CERT="$DEST/khoa-cong-khai.pem"
PRIV="$DEST/khoa-rieng.pem"

remote() { ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=20 "$HOST" "$@"; }
die() { echo "LỖI: $*" >&2; exit 1; }

make_key() {
	mkdir -p "$DEST"
	[ ! -e "$PRIV" ] || die "đã có khoá ở $PRIV. Tạo khoá mới thì các bản cũ không mở được nữa."
	echo "Đặt mật khẩu cho khoá (gõ hai lần). Cất ngay vào nơi giữ mật khẩu: quên là không mở được bản nào."
	openssl req -x509 -newkey rsa:3072 -days 36500 -subj "/CN=GoAn backup" -keyout "$PRIV.tmp" -out "$CERT.tmp"
	mv "$PRIV.tmp" "$PRIV"
	mv "$CERT.tmp" "$CERT"
	echo "Xong. Chép thêm $PRIV sang một nơi khác; file này vô dụng nếu không có mật khẩu."
}

pull() {
	[ -s "$CERT" ] || die "chưa có khoá, chạy: $0 khoa"
	local out size
	out="$DEST/goan-$(date -u +%Y%m%dT%H%M%SZ).tgz.enc"
	tmp="$out.tmp"
	trap 'rm -f "${tmp:-}"' EXIT
	# Đường ống đứt giữa chừng thì pipefail làm cả lệnh hỏng, file .tmp bị xoá, bản cũ còn nguyên.
	remote "MAX_AGE_HOURS=$MAX_AGE_HOURS sh -s" <<'REMOTE' | openssl cms -encrypt -binary -stream -aes256 -outform DER -out "$tmp" "$CERT" ||
set -eu
ROOT="${GOAN_ROOT:-/opt/goan}"
dump="$(ls -1 "$ROOT"/deploy/backup/goan-*.dump | sort | tail -n 1)"
[ -n "$(find "$dump" -mmin "-$((MAX_AGE_HOURS * 60))")" ] || { echo "bản dump mới nhất đã quá $MAX_AGE_HOURS giờ: $dump" >&2; exit 3; }
files="$(docker volume inspect -f '{{.Mountpoint}}' goan_apivar)"
[ -d "$files" ]
for f in "$ROOT/deploy/.env" "$ROOT/services/api/.env"; do [ -s "$f" ] || { echo "thiếu $f" >&2; exit 4; }; done
# tar trả 1 khi có file đổi lúc đang đọc (ảnh vừa tải lên): vẫn dùng được. Từ 2 trở lên là hỏng.
rc=0
tar -czf - -C / "${dump#/}" "${files#/}" "${ROOT#/}/deploy/.env" "${ROOT#/}/services/api/.env" || rc=$?
[ "$rc" -le 1 ]
REMOTE
		die "không chép được từ máy chủ"
	size="$(wc -c <"$tmp" | tr -d ' ')"
	[ "$size" -gt 20000 ] || die "bản chép về quá nhỏ ($size byte)"
	mv "$tmp" "$out"
	# Chỉ dọn sau khi bản mới đã xong; giữ $KEEP bản mới nhất.
	ls -1 "$DEST"/goan-*.tgz.enc | sort -r | tail -n "+$((KEEP + 1))" | while read -r old; do rm -f "$old"; done
	echo "Đã chép $out ($size byte)"
}

open_backup() {
	local file="${1:?thiếu tên file}" dir="${2:?thiếu thư mục đích}"
	[ ! -e "$dir" ] || die "$dir đã tồn tại, chọn thư mục mới"
	mkdir -p "$dir"
	openssl cms -decrypt -binary -inform DER -in "$file" -inkey "$PRIV" -recip "$CERT" | tar -xzf - -C "$dir" ||
		{ rm -rf "$dir"; die "không mở được (sai mật khẩu, sai khoá, hoặc file hỏng)"; }
	echo "Đã bung vào $dir. Đây là dữ liệu thật, dùng xong nhớ xoá."
}

case "${1:-}" in
khoa) make_key ;;
chep) pull ;;
mo) open_backup "${2:-}" "${3:-}" ;;
*) sed -n '2,13p' "$0"; exit 2 ;;
esac
