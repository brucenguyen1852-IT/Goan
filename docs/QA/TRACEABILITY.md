# Ma trận truy vết PRD → Test

> Mỗi yêu cầu trong PRD phải chỉ ra được **bài test nào chứng minh nó hoạt động**.
> Ô "Test" trống nghĩa là yêu cầu đó chưa được bảo vệ — không phải là nó không quan trọng.
>
> PRD ở đây gồm 3 tài liệu trong `docs/`: kiến trúc kỹ thuật, thiết kế luồng thanh toán,
> và phân định hệ thống.
>
> Cập nhật: 04/09/2026 · **392 test backend + 32 test frontend, độ phủ 84%** · 98/98 lời gọi API rà soát đạt · smoke 33/33

## Quy ước mã

- `PRD-<VÙNG>-<số>` — một yêu cầu kiểm chứng được, trích từ tài liệu.
- `QA-<VÙNG>-<số>` — một test case. Ghi trong docstring của test tương ứng.
- Vùng: `PAY` thanh toán · `SEC` bảo mật · `TRIP` chuyến đi · `FRD` gian lận · `ESC` ký quỹ ·
  `MATCH` ghép chuyến · `OPS` vận hành · `CHAT` hội thoại · `SUP` hỗ trợ khách hàng

---

## A. Định giá & Thanh toán

| PRD | Yêu cầu | Nguồn | Test | Trạng thái |
|---|---|---|---|---|
| PRD-PAY-01 | Cước = phí nền + đơn giá/km × km + đơn giá/phút × phút + phụ thu đón xa | Kiến trúc §3.4 | `test_pricing.py` | ✅ |
| PRD-PAY-02 | Áp cước tối thiểu theo khung giờ (100k/110k/120k) | Kiến trúc §3.4 | `test_pricing.py` | ✅ |
| PRD-PAY-03 | Khung giờ chốt theo giờ VN tại thời điểm đặt | Kiến trúc §3.4 | `test_pricing.py` | ✅ |
| PRD-PAY-04 | Phụ thu đón xa >5km = 20.000đ, **100% về tài xế**, không chia take-rate | Kiến trúc §3.4 | `test_pricing.py` | ✅ |
| PRD-PAY-05 | Chia: tài xế 80%, nền tảng giữ phần còn lại; hai phần cộng đúng bằng cước; chuyến đã đặt giữ mức cũ | Thanh toán §4 | `test_pricing.py`, `test_errands.py` | ✅ |
| PRD-ERR-01 | Đưa xe đi việc: giá trọn gói theo quãng đường đã báo, phí chờ về tài xế và có trần, đổi giá không chạm chuyến đã đặt | Kế hoạch ít vốn §3 | `test_errands.py` | ✅ |
| PRD-ERR-02 | Không kết thúc được chuyến khi chưa tới nơi làm việc; chỉ đúng tài xế, đúng chỗ mới báo được | Kế hoạch ít vốn §3 | `test_errands.py` | ✅ |
| PRD-PAY-06 | Mọi phép tính tiền dùng `Decimal`, làm tròn về VNĐ nguyên | Thanh toán §7 | `test_pricing.py` | ✅ |
| PRD-FARE-RND | Cước và số giảm theo % tròn nghìn đồng; hai phần chia vẫn cộng đúng bằng cước, phí chờ của tài xế không bị bớt | Yêu cầu 27/12/2026 | `test_pricing.py` QA-PRC-20 | ✅ |
| PRD-PAY-07 | Idempotency: gửi trùng không tạo hai giao dịch | Thanh toán §7 | `test_idempotency.py` QA-IDM-01…07 | ✅ |
| PRD-PAY-08 | Đối soát ngày: cước vs thanh toán, payout vs ví + ký quỹ | Thanh toán §9.1 | `test_payments.py` | ✅ |
| PRD-PAY-09 | **Ledger double-entry**, không sửa số dư trực tiếp | Thanh toán §4, §9.3 | — | ❌ **P5** |
| PRD-PAY-10 | State machine thanh toán đầy đủ (pre-auth → capture → settle → payout) | Thanh toán §3 | — | ❌ **P5** |
| PRD-PAY-11 | Retry capture 3 lần rồi chuyển `DEBT_PENDING` | Thanh toán §4 bước 3 | — | ❌ **P5** |
| PRD-PAY-12 | Nhánh tiền mặt + ghi nợ hoa hồng tài xế | Thanh toán §2.2 | — | ⛔ **Chờ quyết định** |
| PRD-PAY-13 | Phí huỷ trả cho tài xế bằng bút toán ví | Thanh toán §6 | `test_trip_lifecycle.py` QA-LIFE-14/24 | ✅ |
| PRD-PAY-14 | Webhook cổng thanh toán verify chữ ký, xử lý idempotent | Thanh toán §7 | — | ❌ **P5** |
| PRD-PAY-15 | Bảng giá hai phần: A trọn gói km đầu; B đơn giá km sau, quá mốc km nhân hệ số; nhân hệ số khung giờ | Yêu cầu set up giá 21/12/2026 | `test_fare_tables.py::test_phan_a_tron_goi…` | ✅ |
| PRD-PAY-16 | Giá 1 có thời hạn, được áp voucher; hết hạn tự về Giá 2; Giá 2 không áp voucher | Yêu cầu set up giá 21/12/2026 | `test_fare_tables.py::test_trong_gio_gia_1…`, `::test_gia_2_khong_ap_voucher…` | ✅ |
| PRD-PAY-17 | Chuyến đã đặt giữ đúng bảng giá lúc đặt, đổi bảng giá không làm đổi cước chuyến cũ | Yêu cầu set up giá 21/12/2026 | `test_fare_tables.py::test_chuyen_moi_tinh_theo_gia_2…` | ✅ |
| PRD-PAY-18 | Chưa xuất bản bảng giá hai phần thì giữ nguyên biểu giá cũ | Nâng cấp an toàn | `test_fare_tables.py::test_chua_xuat_ban…` | ✅ |
| PRD-PAY-19 | Voucher giá: giảm đúng phần chênh giữa Giá 1 và giá km đầu/km sau của voucher; điều kiện quãng đường tối thiểu | Yêu cầu set up giá 21/12/2026 | `test_fare_tables.py::test_voucher_gia_giam…` | ✅ |
| PRD-SEC-30 | Sửa giá: cần vai trò Quản lý giá **và** có tên trong danh sách chỉ định; Marketing không sửa được giá | Yêu cầu set up giá 21/12/2026 | `test_fare_tables.py::test_co_quyen_gia_nhung…`, `::test_marketing_khong…` | ✅ |
| PRD-SEC-31 | Voucher Marketing tạo phải được người sửa giá duyệt; không tự duyệt mã của mình | Yêu cầu set up giá 21/12/2026 | `test_fare_tables.py::test_marketing_tao_voucher…` | ✅ |
| PRD-SEC-32 | Tra mã voucher không lộ chủ sở hữu; chuyển nhượng chỉ chủ làm, có giới hạn, ghi lịch sử | Yêu cầu set up giá 21/12/2026 | `test_fare_tables.py::test_chuyen_voucher…`, `::test_nguoi_chua_dang_nhap…` | ✅ |
| PRD-PAY-20 | Thẻ quà tặng, gói hội viên: chỉ phát hành khi tiền về đủ và đúng một lần; mệnh giá ngoài danh mục bị từ chối | Yêu cầu mục Tài khoản 12/2026 | `test_rider_account.py::test_the_qua_chi_phat_hanh…`, `::test_menh_gia_la…` | ✅ |
| PRD-PAY-21 | Cước thật thấp hơn mệnh giá thì thẻ còn nguyên; gói hội viên hết lượt thì thôi, không chuyển nhượng | Yêu cầu mục Tài khoản 12/2026 | `test_rider_account.py::test_cuoc_that_thap_hon…`, `::test_goi_hoi_vien…` | ✅ |
| PRD-SEC-33 | Liên kết ZaloPay chỉ tin kết quả hỏi thẳng ZaloPay, không tin callback; không xem được đơn của người khác | Yêu cầu mục Tài khoản 12/2026 | `test_rider_account.py::test_lien_ket_zalopay…`, `::test_khong_xem_duoc_don…` | ✅ |
| PRD-SEC-34 | Đăng xuất các máy khác thu hồi phiên cũ, giữ máy đang dùng | Yêu cầu mục Tài khoản 12/2026 | `test_rider_account.py::test_dang_xuat_may_khac…` | ✅ |

## B. Ký quỹ

| PRD | Yêu cầu | Nguồn | Test | Trạng thái |
|---|---|---|---|---|
| PRD-ESC-01 | Trích 15% **của driver_payout**, không phải 15% tổng cước | Kiến trúc §3.5 | `test_escrow.py` | ✅ |
| PRD-ESC-02 | Không trích vượt định mức; đạt định mức thì chuyển `fulfilled` | Kiến trúc §3.5 | `test_escrow.py` | ✅ |
| PRD-ESC-03 | Tài xế **không** đóng tiền trước | Kiến trúc §3.5 | `test_escrow.py` | ✅ |
| PRD-ESC-04 | Phạt gian lận cho phép âm số dư (ghi công nợ, không chặn giao dịch) | Thanh toán §5 | `test_escrow.py` | ✅ |
| PRD-ESC-05 | Hoàn quỹ chỉ khi ngưng hợp tác, chi trả sau 45 ngày | Kiến trúc §3.5 | `test_escrow.py` | ✅ |
| PRD-ESC-06 | Đến hạn hoàn quỹ thì xét lại: đang chạy lại, bị giữ, còn nghi vấn hay quỹ âm thì không chi; chi rồi thì có phiếu cho kế toán | Rà soát ECC 27/12/2026 | `test_escrow.py` | ✅ |
| PRD-ESC-06 | Hoàn quỹ cần duyệt hai cấp (maker–checker) | Phân định §2.3 | — | ❌ **P1** |

## C. Chuyến đi & Ghép chuyến

| PRD | Yêu cầu | Nguồn | Test | Trạng thái |
|---|---|---|---|---|
| PRD-TRIP-01 | `in_progress` **chỉ** đến được từ `qr_verified` (chống đơn ma) | Kiến trúc §3.3 | `test_trip_state_machine.py` | ✅ |
| PRD-TRIP-02 | Chuyển trạng thái sai bị từ chối | Kiến trúc §3.3 | `test_trip_state_machine.py` | ✅ |
| PRD-TRIP-03 | Chốt cước theo GPS thật, không theo ước tính | Thanh toán §4 bước 3 | `test_trips_flow.py` | ✅ |
| PRD-TRIP-04 | Kết thúc chuyến phải ở trong bán kính 300m điểm đến | Kiến trúc §3.3 | `test_trips_flow.py` | ✅ |
| PRD-TRIP-05 | Kết thúc chuyến idempotent | Thanh toán §7 | `test_trips_flow.py` | ✅ |
| PRD-TRIP-06 | Huỷ muộn thì tính phí huỷ | Thanh toán §6 | `test_trips_flow.py` | ✅ |
| PRD-MATCH-01 | Nới bán kính 5 → 8 → 12 km | Kiến trúc §3.3 | `test_matching.py` QA-MATCH-01…04 | ✅ |
| PRD-MATCH-02 | Hai tài xế cùng nhận: ai trước thắng (khoá phân tán) | Kiến trúc §3.3 | `test_matching.py` QA-MATCH-06…07 | ✅ |
| PRD-MATCH-03 | Hết giờ tìm (180 giây) không ai nhận → `no_driver_found` | Kiến trúc §3.3 | `test_matching.py` QA-MATCH-08…09, `test_matching_waves.py` QA-MATCH-23 | ✅ |
| PRD-MATCH-04 | Chỉ ghép tài xế đang rảnh, chưa quá ngưỡng cảnh cáo, tài khoản còn hoạt động | Kiến trúc §3.2 | `test_matching.py` QA-MATCH-05 | ✅ |
| PRD-MATCH-05 | Mời theo từng đợt 20 giây, bấm bỏ qua thì mời ngay người kế tiếp | Rà soát 25/12/2026 | `test_matching_waves.py` QA-MATCH-20…24, 30 | ✅ |
| PRD-MATCH-06 | Tài xế nhả chuyến trước khi tới nơi → tự tìm người khác, vẫn đếm là một lần huỷ | Rà soát 25/12/2026 | `test_matching_waves.py` QA-MATCH-25…28 | ✅ |
| PRD-MATCH-07 | App tài xế im lặng quá 30 phút → tự tắt nhận chuyến | Rà soát 25/12/2026 | `test_matching_waves.py` QA-MATCH-29 | ✅ |
| PRD-MATCH-08 | Khách xem tài xế đang rảnh trong 3 km; vị trí gần đúng, không dò ra được chỗ thật, không kèm danh tính | Yêu cầu 27/12/2026 | `test_drivers_on_map.py` | ✅ |
| PRD-MATCH-09 | Khách của chuyến xem ảnh nhỏ của tài xế; không lộ ảnh gốc, hết 24 giờ sau chuyến thì ẩn, tài xế chưa ký đồng ý thì không hiện | Yêu cầu 27/12/2026 | `test_driver_photo.py` | ✅ |
| PRD-MONEY-RACE | Thao tác đồng thời không nhân đôi tiền, không ghép trùng | Rà soát 25/12/2026 | `tests/postgres/test_tranh_chap.py` QA-RACE-01…06 (Postgres thật) | ✅ |
| PRD-SEC-23 | Token không vào log, số điện thoại ẩn sau chuyến, ảnh kiểm theo nội dung, khử trùng đặt chuyến | Rà soát 25/12/2026 | `test_hardening.py` QA-HARD-01…07 | ✅ |
| PRD-SEC-24 | Người ngoài cuộc không xem, không sửa được chuyến, hội thoại, cuộc gọi, ví của người khác; endpoint mới tự được quét | Rà soát ECC 27/12/2026 | `test_ownership.py` | ✅ |
| PRD-TRIP-07 | **`trip_events` — dấu vết đầy đủ vòng đời chuyến** | Kiến trúc §4 (bảng trip_events) | `test_trip_lifecycle.py` QA-LIFE-01…03, 22 | ✅ |
| PRD-TRIP-08 | Mốc **tài xế đã tới điểm đón**, tách khỏi lúc nhận chuyến | Kiến trúc §3.3 | `test_trip_lifecycle.py` QA-LIFE-04…07 | ✅ |
| PRD-TRIP-09 | **Đánh giá sau chuyến → trạng thái `rated`** | Kiến trúc §3.3 (state machine) | `test_trip_lifecycle.py` QA-LIFE-08…13 | ✅ |
| PRD-TRIP-10 | **Phí huỷ muộn được trả THẬT cho tài xế** | Thanh toán §6 | `test_trip_lifecycle.py` QA-LIFE-14/15/24 | ✅ |
| PRD-TRIP-11 | Tìm lại tài xế trên cùng chuyến sau `no_driver_found` | Kiến trúc §3.3 | `test_trip_lifecycle.py` QA-LIFE-16/17 | ✅ |
| PRD-TRIP-12 | **Điều phối viên gán tài xế thủ công / huỷ hộ**, bắt buộc ghi lý do | Phân định §2.3 (Live Ops) | `test_trip_lifecycle.py` QA-LIFE-18…21 | ✅ |
| PRD-TRIP-13 | Chuyến đã đánh giá vẫn nằm trong đối soát và thống kê chống gian lận | Phát hiện khi rà soát API | `test_trip_lifecycle.py` QA-LIFE-25…27 | ✅ |
| PRD-TRIP-14 | Kết thúc xa điểm đến phải nói lý do, chuyến vào hàng chờ xem lại và giữ tiền rút | Phát hiện khi chạy thử trọn chuyến | `test_trip_dead_ends.py` | ✅ |
| PRD-TRIP-15 | Mã QR đón khách lấy lại được từ máy chủ, chỉ tài xế của chuyến đọc được | Phát hiện khi chạy thử trọn chuyến | `test_trip_dead_ends.py` | ✅ |
| PRD-ONB-01 | Kích hoạt tài xế cần chân dung chụp tại văn phòng được nhân viên xác nhận, tài xế không tự thay ảnh gốc | Yêu cầu chủ dự án 27/12/2026 | `test_onboarding.py` | ✅ |
| PRD-ONB-02 | Giấy tờ đối chiếu qua VNeID, máy chủ so số CCCD và họ tên; một CCCD không mở hai tài khoản | Yêu cầu chủ dự án 27/12/2026 | `test_onboarding.py` | ✅ |
| PRD-PARTNER-QR | Console sửa, ngừng mã QR ở quán, gara; mã ngừng thì khách quét không dùng được; cần quyền đối tác | Yêu cầu chủ dự án 27/12/2026 | `test_driver_bank_and_points.py` | ✅ |

## D. Chống gian lận

| PRD | Yêu cầu | Nguồn | Test | Trạng thái |
|---|---|---|---|---|
| PRD-FRD-01 | Đơn ma: kết thúc khi chưa quét QR → khoá tài khoản, giữ quỹ | Kiến trúc §3.6 | `test_fraud.py` | ✅ |
| PRD-FRD-02 | Chạy vòng: cước cap ở optimal × 1.5 | Kiến trúc §3.6 | `test_fraud.py` | ✅ |
| PRD-FRD-03 | Phạt chạy vòng = phần vượt × đơn giá/km × 2 | Kiến trúc §3.6 | `test_fraud.py` | ✅ |
| PRD-FRD-04 | Thanh toán ngoài app: chỉ **gắn cờ**, admin xác nhận mới xử lý | Kiến trúc §3.6 | `test_fraud.py` | ✅ |
| PRD-FRD-05 | Tráo tài xế: selfie ngẫu nhiên lúc rảnh, so mặt trên máy chủ; lệch 3 lần → dừng nhận chuyến, nhân viên xác nhận mới khoá | Kiến trúc §3.6 | `test_selfie.py` | ✅ |
| PRD-FRD-06 | QR động đổi mỗi phiên online | Kiến trúc §3.3 | `test_fraud.py` | ✅ |
| PRD-FRD-07 | Phát hiện số tài khoản/link ví trong tin nhắn chat | Phân định §7.6 | — | ❌ **P2** |

## E. Bảo mật & Quyền riêng tư

| PRD | Yêu cầu | Nguồn | Test | Trạng thái |
|---|---|---|---|---|
| PRD-SEC-01 | Access token ngắn hạn (15 phút) | Phân định §3.2 | `test_auth_tokens.py` | ✅ |
| PRD-SEC-02 | **Xoay vòng refresh token + phát hiện tái sử dụng → thu hồi cả họ** | Phân định §3.2 | `test_auth_tokens.py` QA-AUTH-01…09 | ✅ |
| PRD-SEC-03 | Hạn mức riêng cho endpoint tốn tiền (OTP) | Phân định §3.3 | `test_rate_limit_and_request_id.py` QA-RL-01…04 | ✅ |
| PRD-SEC-04 | Không ghi PII/OTP/token vào log hay audit | Phân định §7.6, NĐ13 | `test_audit.py` QA-AUD-01…04 | ✅ |
| PRD-SEC-05 | Mã hoá CCCD at-rest | Kiến trúc §8 | `test_security_crypto.py` QA-SEC-05a…e | ✅ |
| PRD-SEC-05b | Bật SMS thật thì gỡ tài khoản thử, trả lại số điện thoại | Vận hành | `test_seed_test_accounts.py` | ✅ |
| PRD-SEC-06 | Đăng xuất một thiết bị không đá thiết bị khác | Phân định §3.2 | `test_auth_tokens.py` QA-AUTH-05 | ✅ |
| PRD-SEC-07 | 2FA bắt buộc cho nhân sự nội bộ | Phân định §2.3 | — | ❌ **P1** |
| PRD-SEC-08 | Che PII mặc định, xem đầy đủ phải nhập lý do | Phân định §2.3 | `test_pii_masking.py` QA-PII-01…06 | ✅ |
| PRD-SEC-09 | Phân quyền `domain:action:scope` | Phân định §3.2 | `test_iam.py` QA-IAM-11/12 | ✅ |
| PRD-SEC-10 | Hạn mức OTP theo **số điện thoại**, không chỉ theo IP | Phát hiện khi rà soát API | `test_auth_tokens.py` QA-AUTH-13, `test_rate_limit_and_request_id.py` QA-RL-02/05 | ✅ |
| PRD-SEC-11 | **Đăng ký công khai không được tạo tài khoản quản trị** | Phát hiện khi rà soát API | `test_auth_tokens.py` QA-AUTH-10/11/12 | ✅ |
| PRD-SEC-12 | Chuẩn hoá + kiểm tra số điện thoại ở biên vào | Phát hiện khi rà soát API | `test_phone.py` QA-PHONE-01…03 | ✅ |
| PRD-SEC-13 | Dữ liệu đăng ký sai không được làm mất OTP đã gửi | Phát hiện khi rà soát API | `test_auth_tokens.py` QA-AUTH-14/15 | ✅ |
| PRD-SEC-14 | Đăng nhập nội bộ **bắt buộc 2FA (TOTP)**, phiên 8 giờ | Phân định §2.3, §3.2 | `test_iam.py` QA-IAM-05…08 | ✅ |
| PRD-SEC-15 | Khoá tài khoản nội bộ sau 5 lần sai; admin gỡ khoá được | Phân định §2.3 | `test_iam.py` QA-IAM-09/10 | ✅ |
| PRD-SEC-16 | Không dùng chung tài khoản; rời công ty là **vô hiệu hoá, không xoá** | Phân định §2.3 | `test_iam.py` QA-IAM-15 | ✅ |
| PRD-SEC-17 | Phân quyền `domain:action:scope`; thiếu quyền trả 403 kèm mã quyền còn thiếu | Phân định §3.2 | `test_iam.py` QA-IAM-11…14 | ✅ |
| PRD-SEC-18 | Token app và token nội bộ không dùng lẫn được cho nhau | Phân định §3.2 | `test_iam.py` QA-IAM-13/14 | ✅ |
| PRD-SEC-19 | Console che PII mặc định (SĐT, CCCD) | Phân định §2.3 | `test_pii_masking.py` QA-PII-01…03 | ✅ |
| PRD-SEC-21 | Nhớ thiết bị đã qua 2FA 30 ngày; mật khẩu không bao giờ được bỏ qua, gỡ được ngay khi mất máy | Phân định §2.3 | `test_trusted_devices.py` QA-DEV-01…08 | ✅ |
| PRD-SEC-20 | Xem PII đầy đủ phải có quyền riêng + nêu lý do, mỗi lần đều ghi log | Phân định §2.3 | `test_pii_masking.py` QA-PII-04…06 | ✅ |

## F. Vận hành & Quan sát

| PRD | Yêu cầu | Nguồn | Test | Trạng thái |
|---|---|---|---|---|
| PRD-OPS-01 | Mọi thao tác ghi để lại dấu vết: ai, IP, payload, thời điểm | Phân định §2.3 | `test_audit.py` QA-AUD-05…09 | ✅ |
| PRD-OPS-02 | Mỗi request có mã truy vết xuyên log và trả về client | Phân định §3.3 | `test_rate_limit_and_request_id.py` QA-OBS-01…03 | ✅ |
| PRD-OPS-03 | `/health` (liveness) tách khỏi `/ready` (readiness) | Phân định §3.3 | `test_rate_limit_and_request_id.py` QA-OBS-04 | ✅ |
| PRD-OPS-04 | Audit chỉ ghi thêm, không sửa không xoá | Phân định §2.3 | — | ⚠️ **Cần ràng buộc ở tầng DB** |
| PRD-OPS-05 | Maker–checker cho thao tác chạm tiền | Phân định §2.3 | `test_approvals.py` QA-APR-01…10 | ✅ |
| PRD-OPS-06 | Sentry bật theo cấu hình, không gửi kèm PII | Phân định §3.3 | — | ⚠️ **Thiếu test** |
| PRD-OPS-07 | Số liệu Prometheus ở `/metrics`, nhãn `path` là template route (không nổ cardinality), khoá được bằng token | Phân định §3.3 | `test_metrics.py` QA-MET-01…06 | ✅ |
| PRD-OPS-08 | Trace OpenTelemetry bật theo cấu hình; thiếu gói thì cảnh báo, không làm sập app | Phân định §3.3 | `test_metrics.py` QA-MET-07…08 | ✅ |
| PRD-OPS-09 | Đọc nhật ký thao tác có lọc theo người / đối tượng / thời gian, phân trang con trỏ | Phân định §2.3 | `test_iam.py` QA-IAM-17/18 | ✅ |
| PRD-OPS-10 | Thao tác của nhân sự nội bộ ghi vào `actor_staff_id`, không lẫn với người dùng app | Phân định §2.3 | `test_iam.py` QA-IAM-16 | ✅ |
| PRD-OPS-11 | Console thấy toàn bộ tài xế online và chuyến đang chạy, không kèm PII | Phân định §2.2 | `test_ops_console.py` QA-OPS-01…03 | ✅ |
| PRD-OPS-12 | Duyệt / từ chối hồ sơ tài xế có lý do, tài xế nhận thông báo; khoá tài khoản là xoá QR đang sống | Phân định §2.2 | `test_ops_console.py` QA-OPS-04…08 | ✅ |
| PRD-OPS-14 | Console nhận ảnh chụp đội xe qua WS, gom 3 giây/lần; hết người xem thì dừng hẳn | Phân định §2.2 | `test_ops_fleet_ws.py` QA-WS-01…10 | ✅ |
| PRD-OPS-15 | Sửa quyền của vai trò từ Console, không cần deploy; không ai sửa được `super_admin` | Phân định §3.2 | `test_trusted_devices.py` QA-ROLE-01…06 | ✅ |
| PRD-OPS-13 | Tra cứu chuyến có lọc + phân trang con trỏ, tua lại được lộ trình GPS | Phân định §2.2 | `test_ops_console.py` QA-OPS-09…11 | ✅ |

## G. Chat & Hỗ trợ

| PRD | Yêu cầu | Nguồn | Test | Trạng thái |
|---|---|---|---|---|
| PRD-CHAT-01 | Ba loại hội thoại: `trip`, `support`, `internal`; mỗi chuyến đúng một hội thoại | Phân định §7.1 | `test_chat.py` QA-CHAT-01 | ✅ |
| PRD-CHAT-02 | **CSKH tham gia hội thoại 3 bên, hai bên đều thấy thông báo** | Phân định §7.1 | `test_chat.py` QA-CHAT-05, QA-CHAT-06 | ✅ |
| PRD-CHAT-03 | Khử trùng tin nhắn theo `client_msg_id` | Phân định §7.3 | `test_chat.py` QA-CHAT-02 | ✅ |
| PRD-CHAT-04 | Mất kết nối rồi nối lại: đồng bộ đủ tin đã lỡ | Phân định §5 | `test_chat.py` QA-CHAT-03 | ✅ |
| PRD-CHAT-05 | Chat `trip` tự đóng sau 24 giờ | Phân định §7.1 | `test_chat.py` QA-CHAT-04 | ✅ |
| PRD-CHAT-06 | SLA: `urgent` phản hồi đầu ≤ 2 phút, quá hạn tự escalate | Phân định §7.5 | `test_support.py` QA-SUP-02, QA-SUP-10 | ✅ |
| PRD-CHAT-07 | Rủ thanh toán ngoài app bị **đánh dấu** để rà soát, nhưng tin vẫn gửi đi | Phân định §7.4 | `test_chat.py` QA-CHAT-07 | ✅ |
| PRD-CHAT-12 | Chat luôn mở ở tin mới nhất; người gửi biết bên kia đã xem; tin của CSKH tới app ngay | Yêu cầu 12/2026 | `test_chat_photos.py` QA-CHAT-20…23 | ✅ |
| PRD-CHAT-13 | Nhắn vào yêu cầu hỗ trợ đã đóng thì mở lại, không rơi mất | Yêu cầu 12/2026 | `test_chat_photos.py` QA-CHAT-24 | ✅ |
| PRD-CHAT-14 | Ảnh chat: URL ký hạn, không tráo được sau khi gửi, giới hạn dung lượng đo thật, xoá khi hết hạn lưu | Phân định §7.6 | `test_chat_photos.py` QA-CHAT-25…27 | ✅ |
| PRD-CALL-01 | Gọi trong app chỉ giữa khách và tài xế của chuyến đang chạy, không ghi âm, có chống quấy rối | Yêu cầu 12/2026 | `test_calls.py` QA-CALL-01…10 | ✅ |
| PRD-WX-01 | Thời tiết theo khu vực, không gửi vị trí chính xác của khách ra ngoài | Yêu cầu 12/2026 | `test_weather.py` QA-WX-01…05 | ✅ |
| PRD-CHAT-08 | "Đang gõ" đi qua WS, không lưu DB, và chỉ tới thành viên hội thoại | Phân định §7.2 | `test_chat_ws.py` QA-CHAT-08, QA-CHAT-09 | ✅ |
| PRD-CHAT-09 | Token hết hạn giữa lúc đang kết nối: báo `auth.expired` rồi đóng | Phân định §5 | `test_chat_ws.py` QA-CHAT-10 | ✅ |
| PRD-CHAT-10 | Hội thoại không tồn tại và hội thoại của người khác trả **cùng một** lỗi | Phân định §7.6 | `test_chat.py` QA-CHAT-11 | ✅ |
| PRD-CHAT-11 | Ảnh chỉ đọc được qua URL ký hạn 15 phút, không có URL cố định | Phân định §7.4 | `test_chat_media.py` QA-MEDIA-01, QA-MEDIA-05 | ✅ |
| PRD-CHAT-12 | Ảnh quá 5MB hoặc sai định dạng bị chặn **lúc xin URL** | Phân định §7.4 | `test_chat_media.py` QA-MEDIA-02, QA-MEDIA-07 | ✅ |
| PRD-CHAT-13 | Không gắn được ảnh của người khác, của hội thoại khác, hoặc gắn hai lần | Phân định §7.4 | `test_chat_media.py` QA-MEDIA-03, QA-MEDIA-04 | ✅ |
| PRD-CHAT-14 | Người nhận offline nhận push sau 5 giây, nếu tới lúc đó vẫn chưa đọc | Phân định §7.3 | `test_chat_media.py` QA-MEDIA-11, QA-MEDIA-13 | ✅ |
| PRD-CHAT-15 | Nội dung tin **không** đi vào payload push (màn hình khoá) | Phân định §7.6 | `test_chat_media.py` QA-MEDIA-12 | ✅ |
| PRD-CHAT-16 | Token thiết bị chết bị gỡ; token đổi chủ khi máy đổi tài khoản | Phân định §7.3 | `test_chat_media.py` QA-MEDIA-09, QA-MEDIA-10 | ✅ |
| PRD-CHAT-17 | Chat `trip` giữ 12 tháng, chat `support` 24 tháng, sau đó ẩn danh hoá | Phân định §7.6 | `test_chat_media.py` QA-MEDIA-14, QA-MEDIA-15 | ✅ |

> PRD-CHAT-07 không có trong bản PRD gốc: nó là ràng buộc rút ra khi làm P2-04. Chặn tin là
> đẩy hai bên sang Zalo, và lúc đó không còn gì để rà soát nữa — cờ mà không chặn mới giữ
> được dấu vết.

## H. Hỗ trợ khách hàng (Support Desk)

| PRD | Yêu cầu | Nguồn | Test | Trạng thái |
|---|---|---|---|---|
| PRD-SUP-01 | Mức ưu tiên do LOẠI vấn đề quyết định, khách không tự hạ được | Phân định §7.5 | `test_support.py` QA-SUP-01 | ✅ |
| PRD-SUP-02 | Ticket có mã ngắn đọc được qua điện thoại, kèm hội thoại `support` | Phân định §7.2 | `test_support.py` QA-SUP-03 | ✅ |
| PRD-SUP-03 | Phân phối tự động theo `agent_presence`: đúng đội, còn slot | Phân định §7.5 | `test_support.py` QA-SUP-04, QA-SUP-05 | ✅ |
| PRD-SUP-04 | Ưu tiên agent đã xử lý ticket cũ của chính khách này | Phân định §7.5 | `test_support.py` QA-SUP-06 | ✅ |
| PRD-SUP-05 | SLA đo phản hồi **đầu tiên**, ghi đúng một lần | Phân định §7.5 | `test_support.py` QA-SUP-07 | ✅ |
| PRD-SUP-06 | Mỗi bước leo thang / chuyển tay ghi `ticket_events` kèm lý do | Phân định §7.5 | `test_support.py` QA-SUP-08 | ✅ |
| PRD-SUP-07 | Reopen đếm được, không mở ticket mới thay thế | Phân định §7.5 | `test_support.py` QA-SUP-09 | ✅ |
| PRD-SUP-08 | Agent `offline` quá 10 phút thì ticket tự về hàng đợi | Phân định §7.5 | `test_support.py` QA-SUP-11 | ✅ |
| PRD-SUP-09 | Hàng đợi sắp theo hạn SLA, không theo giờ tạo | Phân định §7.5 | `test_support.py` QA-SUP-12 | ✅ |
| PRD-SUP-10 | Mẫu trả lời theo đội, gọi bằng gõ tắt `/hoantien` | Phân định §7.5 | `test_support.py` QA-SUP-13 | ✅ |
| PRD-SUP-11 | `read_own` không mở được ticket và chat của người khác | Phân định §2.3 | `test_support.py` QA-SUP-14, QA-SUP-16, QA-SUP-17 | ✅ |
| PRD-SUP-12 | CSKH vào hội thoại 3 bên từ Console, hai bên đều thấy | Phân định §7.4 | `test_support.py` QA-SUP-18 | ✅ |
| PRD-SUP-13 | Giờ ngoài ca: chỉ trực `urgent`, phần còn lại xếp hàng ca sau | Phân định §7.5 | — | ❌ |
| PRD-SUP-15 | Agent xử lý trọn một ticket **không rời màn hình** | Phân định §2.2 | `support-desk.test.tsx` | ✅ |
| PRD-SUP-16 | Một thao tác "gửi trả lời" đóng luôn đồng hồ SLA | Phân định §7.5 | `test_support.py` QA-SUP-22 · `support-desk.test.tsx` | ✅ |
| PRD-SUP-17 | Bảng SLA: chỉ số chưa có số liệu hiện "—", không phải 0 | Phân định §7.5 | `test_support.py` QA-SUP-19…21 · `support-desk.test.tsx` | ✅ |
| PRD-SUP-18 | Client realtime nối lại lùi dần, xếp hàng khi đứt, chờ ack | Phân định §5 | `packages/realtime-client` `client.test.ts` | ✅ |
| PRD-SUP-19 | Kịch bản trọn vòng: 3 bên, mất mạng, gửi trùng, ảnh, push — **không mất tin, không trùng tin** | DoD P2-21 | `test_chat_scenarios.py` QA-E2E-01…10 · `make smoke` bước 11-12 | ✅ |
| PRD-SUP-14 | CSAT sau khi đóng ticket | Phân định §7.5 | — | ❌ |

---

## Tổng kết độ bao phủ yêu cầu

| Vùng | Tổng | Đã có test | Thiếu test | Chưa làm |
|---|---:|---:|---:|---:|
| Thanh toán | 14 | 9 | 0 | 5 |
| Ký quỹ | 6 | 5 | 0 | 1 |
| Chuyến & Ghép | 17 | 17 | 0 | 0 |
| Chống gian lận | 7 | 6 | 0 | 1 |
| Bảo mật | 13 | 10 | 0 | 3 |
| Vận hành | 6 | 3 | 2 | 1 |
| Chat | 17 | 17 | 0 | 0 |
| Hỗ trợ | 19 | 17 | 0 | 2 |
| **Tổng** | **99** | **86 (87%)** | **2** | **11** |

**Hai yêu cầu còn thiếu test** — code đã có nhưng chưa chứng minh được:

| Mã | Vì sao chưa có | Kế hoạch |
|---|---|---|
| PRD-OPS-04 | "Chỉ ghi thêm, không sửa không xoá" phải chặn ở tầng DB (thu hồi quyền UPDATE/DELETE trên `audit_logs`), không phải ở tầng ứng dụng | Làm cùng lúc với dựng staging (P0) |
| PRD-OPS-06 | Cần cài `sentry-sdk` và một máy chủ thu nhận giả để kiểm chứng "không gửi kèm PII" | Làm khi bật Sentry thật trên staging (P0) |

**Mười một yêu cầu "chưa làm" nằm ở P2, P5** — đã có trong Backlog, không phải nợ kỹ thuật.

| PRD-ARCH-01 | Bề mặt API tách theo 5 nhóm đối tượng, đường dẫn cũ vẫn chạy (deprecated) | Phân định §3.1 | `test_api_audiences.py` QA-API-01…06 | ✅ |

| PRD-SEC-22 | Không có secret dạng chữ thường trong repo; có cổng chặn tự động | Phân định §3.3 | `scripts/check_secrets.py` chạy trong `make check` + CI | ✅ |

| Bổ sung 27/12/2026 | Điều phải đúng | Test |
|---|---|---|
| Đăng nhập Gmail | Khai số của người khác không vào được tài khoản họ; sai mã 5 lần thì huỷ mã; email tự gõ trong hồ sơ không dùng để đăng nhập; mã không vào log | `test_email_login.py` |
| Mã VietQR trả cước | Đúng tài khoản, đúng số khách phải trả sau giảm giá; người ngoài và chuyến cũ không xem được số tài khoản | `test_driver_bank_and_points.py` |
| Rút tiền | Cần tài khoản ngân hàng, kèm ticket cho kế toán | `test_driver_bank_and_points.py` |
| Mã QR tài xế đưa quán, gara | Chỉ người tạo xoá được; người đưa mã được mời trước; mã gara chỉ tính cho chuyến đưa xe đi việc | `test_driver_bank_and_points.py` |
| Chuyến đang chạy | Tài xế mở lại app thấy đúng chuyến | `test_driver_bank_and_points.py` |
| Báo lỗi qua email | Thư không mang nội dung lỗi; một lỗi mỗi giờ một thư; Redis chết vẫn báo | `test_alerts.py` |
| Xoá tài khoản | Gỡ sạch danh tính, giữ chuyến và tiền; còn nợ, còn ký quỹ hay còn chuyến thì không xoá; chỉ quản trị hệ thống làm được | `test_erasure.py` |
| Cổng cho quán, gara | Link băm trong DB, cấp lại là link cũ chết; không lộ khách; đúng số hoa hồng | `test_site.py` |
| Tiền về không tự khớp | Gắn mã đúng một lần; chuyển thiếu thì không phát hành thẻ | `test_loose_transfers.py` |
| Trả hoa hồng cho quán | Chỉ đánh dấu đúng số vừa xem | `test_loose_transfers.py` |
| Kéo khách, quán đi riêng | Chỉ khách của chuyến và quán có link báo được; dấu hiệu nặng đến sau vẫn giữ được tiền | `test_private_deals.py` |
| Gọi lại tài xế quen | Chỉ gọi được người từng chở mình; họ không nhận thì chuyến đi tiếp cho người khác | `test_private_deals.py` |
| Thưởng người đưa mã | Mặc định tắt; trích từ phần GoAn, không vượt số GoAn thực giữ; đã vi phạm thì không trả | `test_private_deals.py` |

## Việc còn nợ sau P1 (backend)

| Hạng mục | Vì sao chưa làm | Khi nào làm |
|---|---|---|
| Chặn tài xế chưa được duyệt lên ca | Bật ngay bây giờ sẽ chặn cả tài xế tự đăng ký qua OTP, trong khi app tài xế chưa có màn hình 'đang chờ duyệt' | Cùng P3, khi app tài xế có luồng onboarding |
| Bật branch protection cho `main` | Cần thao tác trên giao diện GitHub, không nằm trong repo | Chủ dự án bật khi thuận tiện |
