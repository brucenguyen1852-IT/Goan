# Hiện trạng GoAn — 14/12/2026

Đối chiếu `GoAn_Project_Tracker.xlsx` (bản 03/09) và tài liệu thiết kế với code thực tế. Tracker đã được
cập nhật 28 dòng theo bảng này.

## Đang chạy thật

| Thành phần | Địa chỉ / trạng thái |
|---|---|
| Máy chủ | VPS 103.167.88.194, Docker Compose: api, worker, beat, postgres (PITR), redis, caddy, backup |
| Console quản trị | http://103.167.88.194:8090 — Tổng quan, Bản đồ đội xe, Chuyến, Tài xế, Gian lận, Chờ duyệt, CSKH, Mã đăng nhập, Công nợ tài xế, Khuyến mãi, Nhân sự, Vai trò, Hệ thống, Nhật ký |
| App Android | APK khách + tài xế build qua EAS (tài khoản Expo bruce-nguyen), bản đồ MapLibre không cần khoá |
| iPhone | Thử qua Expo Go (chưa có Apple Developer) |

## Quyết định đã chốt (14/12)

1. **Thanh toán giai đoạn đầu: khách trả thẳng tài xế** (tiền mặt/chuyển khoản). `PAYMENT_MODE=cash_to_driver`.
   - Tài xế giữ toàn bộ tiền; ví tài xế ghi `cash_collected` (trừ) và `trip_payout` (cộng) → số âm = hoa hồng còn nợ.
   - Nợ quá `DRIVER_CASH_DEBT_LIMIT` (500.000đ) thì không bật nhận chuyến được.
   - Console → Tài chính → Công nợ tài xế: ghi nhận tài xế nộp tiền (`debt_settlement`).
   - Không thu được phí huỷ khi khách trả tiền mặt (tắt).
2. **Tài xế phải được Duyệt trên Console mới nhận chuyến** (`DRIVER_APPROVAL_REQUIRED=true`). Đây là lớp
   kiểm tra người thật duy nhất vì eKYC đang là giả lập.
3. **Thông báo đẩy qua Expo Push** (`PUSH_PROVIDER=expo`): lời mời chuyến cho tài xế, đã có tài xế / tài xế
   huỷ cho khách. Android cần file `google-services.json` của dự án Firebase + khoá FCM V1 tải lên expo.dev.

## Sửa trong đợt rà soát này

- Tài xế chưa được duyệt vẫn bật nhận chuyến được → đã chặn.
- App báo khách "GoAn không nhận tiền mặt, trừ vào phương thức đã liên kết" trong khi chưa có cổng thanh
  toán nào → đổi theo luồng trả thẳng tài xế, ở màn đặt xe, tài khoản, kết thúc chuyến, lịch sử.
- Màn giao dịch ví tài xế hiện dấu "+" cho cả khoản rút tiền và trích ký quỹ → hiện đúng dấu.
- Tracker 03/09 ghi gần như toàn bộ hạng mục app (P3, P4) "Chưa bắt đầu" → cập nhật theo code.

## Còn thiếu — cần làm trước khi mở rộng cho khách thật

| Mức | Việc | Ghi chú |
|---|---|---|
| Cao | SMS OTP thật | Đã có kết nối eSMS; chờ đăng ký Brandname. Tạm thời đọc mã trong Console |
| Cao | Tên miền + HTTPS | Android đang được mở cho HTTP; App Store bắt buộc HTTPS |
| Cao | Firebase cho push Android | Code xong, chờ file cấu hình |
| Cao | Chính sách bảo mật + điều khoản sử dụng (P6-11) | Bắt buộc để lên store, Nghị định 13/2023 |
| Cao | Hợp đồng tài xế: luật sư rà soát | Nội dung hiện là bản mẫu |
| Trung bình | eKYC thật (VNPT/FPT.AI) và so khớp selfie thật (P3-04, P3-11) | Đang giả lập, bù bằng duyệt tay |
| Trung bình | Cổng thanh toán VNPay (P5-10), sổ kép (P5-01…03), chi trả theo kỳ (P5-04) | Sau giai đoạn tiền mặt |
| Trung bình | Khoản 4% chưa hạch toán (P5-07): 58% tài xế + 38% nền tảng = 96% | **Đã xử lý 26/12/2026:** tài xế 80%, nền tảng giữ phần còn lại, cộng đủ 100% |
| Trung bình | Chia sẻ hành trình bằng link công khai (P4-07) | SOS đã có |
| Trung bình | Bản đồ tính đường: OSRM công cộng | Có giới hạn lượt gọi, cần tự dựng khi đông |
| Thấp | Partner Portal, website, CMS (P6) | |
| Thấp | Load test, pentest, runbook (P7) | |

## Bổ sung 14/12 chiều: an toàn và tranh chấp

| Tính năng | App tài xế | App khách | Console | Quy tắc máy chủ |
|---|---|---|---|---|
| Biên bản giao/nhận xe | Chụp 4 góc bắt buộc + đồng hồ km, nội thất; nhập km, mức xăng, đồ trong xe | Xem ảnh; xác nhận hoặc khiếu nại (khiếu nại tự mở phiếu hỗ trợ) | Chuyến đi → "Biên bản xe" | Không có biên bản nhận xe thì không bắt đầu; không có biên bản trả xe thì không kết thúc. Ảnh lưu riêng tư, xem bằng link ký hạn 15 phút. Khách có 24 giờ để khiếu nại biên bản trả xe |
| Đặt hộ người khác | Thấy tên + số người đi, gọi được; nhập mã 4 số để bắt đầu | Chọn "Đặt cho người khác", thấy mã nhận xe | — | Người đi nhận SMS có mã + link theo dõi. Sai mã 5 lần thì khoá và đưa vào hàng chờ kiểm soát |
| Phí chờ | Đồng hồ chờ tại điểm đón | Thấy đã chờ bao lâu, phí hiện tại | — | Miễn phí 10 phút, sau đó 2.000đ/phút, trần 60 phút. 100% về tài xế. Chốt lúc chuyến bắt đầu |
| SOS | Có (mới) | Có (đã nối về máy chủ) | Mục "Cảnh báo SOS", dải đỏ trên cùng + tiếng báo, nhận xử lý → đóng kèm ghi chú | Tạo cảnh báo + phiếu khẩn; SMS người liên hệ khẩn cấp kèm vị trí và link theo dõi; bấm lặp không tạo trùng |
| Link theo dõi chuyến | — | Nút "Chia sẻ" gửi link | Mở từ cảnh báo SOS | `/t/<mã>`: bản đồ trực tiếp, không lộ số điện thoại, hết hạn 30 phút sau chuyến |

Cấu hình nằm trong `services/api/app/config.py` (HANDOVER_*, WAIT_*, PASSENGER_PIN_MAX_ATTEMPTS, SHARE_LINK_GRACE_MINUTES, PUBLIC_BASE_URL). Migration `0016_safety_handover`. Kiểm thử: `tests/domains/test_safety.py` (15 bài), toàn bộ 483 bài đạt.

Lưu ý: SMS ở chế độ `log` (chưa có Brandname) chỉ ghi vào log máy chủ — người đi chưa thật sự nhận tin. Người đặt vẫn thấy mã trong app và đọc cho người đi qua điện thoại.
