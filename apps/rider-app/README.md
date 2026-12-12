# GoAn — app khách (Expo)

App React Native cho khách đặt tài xế lái hộ. Gọi API thật qua `/api/v1/rider/...`
(đăng nhập qua `/api/v1/public/...`), dùng chung `@goan/mobile` với app tài xế.

## Chạy

```bash
pnpm install                                   # từ thư mục gốc monorepo
cp .env.example .env                           # hoặc đặt biến bên dưới
EXPO_PUBLIC_API_URL=http://<ip-máy-chạy-api>:8000 pnpm --filter @goan/rider-app dev
```

Bản đồ Android cần `GOOGLE_MAPS_API_KEY`. Camera (quét QR) và vị trí chạy trên máy thật hoặc
development build; Expo Go chạy được mọi màn trừ bản đồ Google trên Android.

## Màn hình

| Nhóm | Màn | Endpoint |
|---|---|---|
| Đăng nhập | welcome, phone, otp | `POST /public/auth/request-otp`, `verify-otp` |
| Đặt xe | trang chủ, tìm điểm đến, báo giá | `POST /rider/pricing/estimate`, `POST /rider/trips` (kèm idempotency_key) |
| Chuyến | theo dõi (tìm tài xế → đang đến → đã đến → đang chạy → hoàn tất), huỷ, tìm lại | `GET /rider/trips/{id}`, WebSocket `/ws`, `cancel`, `retry-matching` |
| Bắt đầu chuyến | quét QR tài xế (camera hoặc nhập mã) | `POST /rider/trips/{id}/verify-qr` |
| Sau chuyến | đánh giá, báo cáo sự cố, lịch sử, diễn biến chuyến | `rate`, `GET /rider/trips`, `events` |
| An toàn | chia sẻ hành trình, SOS (ticket khẩn + SMS người thân) | `POST /rider/support/tickets` |
| Hỗ trợ | nhắn CSKH, khiếu nại, chat | `/rider/support/tickets`, `/rider/chat/...` |
| Đối tác | quét QR bàn quán, deep link `goan://partner/<token>` | `GET /public/partners/qr/{token}` |
| Tài khoản | xe của tôi (biển số, hộp số), người liên hệ khẩn cấp, đăng xuất | `GET /rider/users/me`, `POST /public/auth/logout` |

## Việc backend còn thiếu cho bản thương mại

- **Xe của khách**: `TripCreate` chưa có trường `vehicle` (dòng xe, biển số, hộp số). App đang
  lưu trên máy; khi thêm trường thì gửi kèm ở `app/quote.tsx`.
- **Thông tin tài xế trong chuyến**: `TripOut` chỉ có `driver_id`, chưa có tên, ảnh, đánh giá
  để khách đối chiếu khi tài xế tới.
- **Cập nhật hồ sơ**: chưa có `PATCH /users/me` (đổi tên, ảnh đại diện).
- **Tìm địa chỉ**: đang dùng geocoder của hệ điều hành; nên thay bằng Goong/Mapbox Places.
- **Thanh toán**: chưa có endpoint liên kết thẻ/ví phía khách.
