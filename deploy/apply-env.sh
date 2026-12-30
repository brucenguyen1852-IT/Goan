# Hàm dùng chung cho set-sms.sh và set-zalo.sh: ghi các biến đang export vào .env rồi khởi động lại,
# lỗi thì trả cấu hình cũ. Gọi: apply_env TEN_BIEN…
apply_env() {
  umask 077
  local bak tmp k
  bak="/root/goan-env-$(date +%F-%H%M%S)"
  cp "$ENVF" "$bak"
  tmp="$(mktemp "$ENVF.XXXXXX")"
  cp "$ENVF" "$tmp"
  for k in "$@"; do
    grep -v "^$k=" "$tmp" > "$tmp.new" || true
    printf '%s=%s\n' "$k" "${!k}" >> "$tmp.new"
    mv "$tmp.new" "$tmp"
  done
  mv "$tmp" "$ENVF"
  unset "$@"
  if ! "${DC[@]}" up -d --no-build --no-deps --wait api worker beat </dev/null; then
    echo "Khởi động lại bị lỗi, đang trả về cấu hình cũ…"
    cp "$bak" "$ENVF"
    "${DC[@]}" up -d --no-build --no-deps --wait api worker beat </dev/null || echo "Vẫn chưa chạy lại được, báo người kỹ thuật ngay."
    exit 1
  fi
  "${DC[@]}" exec -T api python -m scripts.seed_test_accounts </dev/null || echo "Cấu hình đã nhận, nhưng chưa tạo lại được tài khoản thử."
  echo "Bản cấu hình cũ ở $bak."
}
