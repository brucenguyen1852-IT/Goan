# GoAn Driver — app tài xế (Expo)

App React Native cho tài xế lái hộ. Gọi API thật qua `/api/v1/driver/...`.

## Chạy

```bash
pnpm install
EXPO_PUBLIC_API_URL=http://<ip-máy-chạy-api>:8000 \
EXPO_PUBLIC_UPLOAD_PRESIGN_URL=<dịch-vụ-presign-ảnh> \
pnpm --filter @goan/driver-app dev
```

GPS nền dùng `expo-task-manager` + foreground service, nên cần **development build**
(`expo run:android` / `expo run:ios`), không chạy trong Expo Go.

## Màn hình

| Nhóm | Màn | Endpoint |
|---|---|---|
| Đăng ký | otp (kèm họ tên, số GPLX khi đăng ký mới), hồ sơ CCCD/GPLX/chân dung | `verify-otp` role=driver, `POST /driver/drivers/me/ekyc` |
| Ca làm | bật/tắt nhận chuyến, mã QR của phiên, bản đồ nhiệt | `online`, `offline`, `location`, `GET /driver/matching/heatmap` |
| Nhận chuyến | lời mời qua WebSocket, đếm ngược 20 giây, nhận hoặc bỏ qua | `trip_offer`, `POST /driver/matching/trips/{id}/accept` |
| Chạy chuyến | chỉ đường, đã đến, hiện QR cho khách quét, GPS nền 3 giây, kết thúc trong 300 m, huỷ có lý do | `arrived`, `gps-ping`, `complete`, `cancel` |
| Chống gian lận | selfie ngẫu nhiên khi server yêu cầu | `selfie_check_required`, `POST /driver/drivers/me/selfie-check` |
| Thu nhập | ví khả dụng / chờ 24 giờ, giao dịch, rút tiền, ký quỹ, yêu cầu hoàn | `wallet`, `wallet/transactions`, `withdraw`, `escrow`, `request-refund` |
| Lịch sử | chuyến đã chạy | `GET /driver/trips` (đã mở cho tài xế trong lần sửa này) |
| Hỗ trợ | khiếu nại quyết định phạt, chat CSKH | `/driver/support/tickets`, `/driver/chat/...` |

## Việc backend còn thiếu cho bản thương mại

- **Tải ảnh hồ sơ**: chưa có presign cho ảnh eKYC/selfie (chỉ có presign ảnh chat). Đề xuất
  `POST /driver/uploads {content_type, size_bytes, purpose}` → `{upload_url, public_url}`.
- **Trạng thái duyệt hồ sơ**: `DriverProfileOut` chưa có `approval_status` và lý do từ chối,
  nên app chỉ biết khi bật nhận chuyến bị từ chối.
- **Lời mời chuyến**: payload `trip_offer` chưa có thu nhập dự kiến của tài xế và quãng đường.
