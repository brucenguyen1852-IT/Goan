#!/bin/sh
# Sao lưu PostgreSQL hằng ngày (P0-18).
#
# Vì sao bắt buộc: bảng escrow_transactions là TIỀN CỦA TÀI XẾ. Mất nó không chỉ là mất dữ liệu
# mà là không chứng minh được mình còn nợ ai bao nhiêu — tranh chấp pháp lý, không phải sự cố
# kỹ thuật.
#
# Hai lớp:
#   1. Bản dump đầy đủ mỗi ngày (file này) — khôi phục về thời điểm chạy dump.
#   2. Bản nền hằng tuần + WAL liên tục (bật trong docker-compose.prod.yml) — khôi phục về BẤT KỲ
#      thời điểm nào. Chỉ có (1) thì mọi chuyến phát sinh trong ngày là mất trắng. Cách khôi phục:
#      xem mục "Khôi phục theo thời điểm" trong deploy/README.md.
#
# Chạy: backup.sh [thư-mục-đích]
set -eu

BACKUP_DIR="${1:-/backup}"
KEEP_DAYS="${GOAN_BACKUP_KEEP_DAYS:-30}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="$BACKUP_DIR/goan-$STAMP.dump"

: "${PGHOST:=postgres}"
: "${PGUSER:=goan}"
: "${PGDATABASE:=goan}"
export PGHOST PGUSER PGDATABASE

mkdir -p "$BACKUP_DIR"

# --- Bản nền cho PITR -------------------------------------------------------------------------
# WAL chỉ phát lại được TRÊN một bản nền (pg_basebackup), không phát lại được trên bản dump. Chỉ
# lưu WAL mà không có bản nền thì khôi phục theo thời điểm là lời hứa suông, còn ổ đĩa thì đầy dần.
WAL_DIR="${GOAN_WAL_DIR:-/wal_archive}"
BASE_DIR="$BACKUP_DIR/base"
SOCKET_DIR="${GOAN_PG_SOCKET_DIR:-/var/run/postgresql}"

base_backup() {
	mkdir -p "$BASE_DIR"
	rm -rf "$BASE_DIR"/*.tmp
	# Mỗi tuần một bản nền mới.
	if [ -n "$(find "$BASE_DIR" -mindepth 1 -maxdepth 1 -type d -mtime -7)" ]; then return 0; fi
	name="$BASE_DIR/$(date -u +%Y%m%dT%H%M%SZ)"
	# `set -e` không có tác dụng trong hàm được gọi kèm `||`, nên từng bước phải tự dừng khi hỏng.
	pg_basebackup -h "$SOCKET_DIR" -U "$PGUSER" -D "$name.tmp" -Ft -z -X fetch -c fast || return 1
	gzip -t "$name.tmp/base.tar.gz" || return 1
	mv "$name.tmp" "$name" || return 1
	# Giữ 2 bản nền gần nhất, rồi xoá WAL cũ hơn bản nền cũ nhất còn giữ.
	ls -1d "$BASE_DIR"/*Z | sort -r | tail -n +3 | while read -r old; do rm -rf "$old"; done
	oldest="$(ls -1d "$BASE_DIR"/*Z | sort | head -n 1)"
	first_wal="$(tar -xzOf "$oldest/base.tar.gz" backup_label | sed -n 's/^START WAL LOCATION.*file \([0-9A-F]*\)).*/\1/p')"
	if [ -n "$first_wal" ] && [ -d "$WAL_DIR" ]; then pg_archivecleanup -x .gz "$WAL_DIR" "$first_wal"; fi
	echo "Đã chụp bản nền: $name (WAL giữ từ $first_wal)"
}

# File WAL chưa nén là 16 MB, nén còn vài chục KB. Nén nốt những file lưu từ trước khi archive_command biết nén.
if [ -d "$WAL_DIR" ]; then
	find "$WAL_DIR" -maxdepth 1 -type f -name '[0-9A-F]*' ! -name '*.*' -mmin +5 -exec gzip -f {} + || echo "LỖI: chưa nén được WAL cũ" >&2
fi

if [ -S "$SOCKET_DIR/.s.PGSQL.5432" ]; then
	# Bản nền hỏng không được chặn bản dump hằng ngày bên dưới.
	(base_backup) || echo "LỖI: chưa chụp được bản nền PITR" >&2
fi

# --- Bản dump hằng ngày -------------------------------------------------------------------------
# Gọi mỗi giờ; đã có bản trong 23 giờ qua thì thôi. GOAN_BACKUP_FORCE=1 để chụp ngay.
if [ -z "${GOAN_BACKUP_FORCE:-}" ] && [ -n "$(find "$BACKUP_DIR" -maxdepth 1 -name 'goan-*.dump' -mmin -1380)" ]; then
	exit 0
fi

# Định dạng custom (-Fc): nén sẵn, và pg_restore chọn được từng bảng khi cần khôi phục một phần.
# Ghi ra tên tạm: ổ đầy giữa chừng thì bản dở không được tính là bản sao lưu của hôm nay.
rm -f "$BACKUP_DIR"/goan-*.dump.tmp
pg_dump -Fc -f "$FILE.tmp"

# Kiểm chứng ngay tại chỗ: một bản sao lưu chưa từng được đọc thử thì chưa phải bản sao lưu.
if ! pg_restore --list "$FILE.tmp" > /dev/null 2>&1; then
	echo "LỖI: bản dump vừa tạo không đọc được — $FILE" >&2
	rm -f "$FILE.tmp"
	exit 1
fi

SIZE=$(wc -c < "$FILE.tmp")
if [ "$SIZE" -lt 10000 ]; then
	echo "LỖI: bản dump chỉ $SIZE byte, gần như chắc chắn là hỏng" >&2
	rm -f "$FILE.tmp"
	exit 1
fi
mv "$FILE.tmp" "$FILE"

# Dọn bản cũ. Giữ 30 ngày: đủ để phát hiện một lỗi âm thầm làm hỏng dữ liệu từ mấy tuần trước.
find "$BACKUP_DIR" -name 'goan-*.dump' -mtime "+$KEEP_DAYS" -delete

echo "Đã sao lưu: $FILE ($SIZE byte). Còn giữ $(find "$BACKUP_DIR" -name 'goan-*.dump' | wc -l) bản."
