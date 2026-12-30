# Sơ đồ công ty GoAn và cách vận hành

Tám phòng ban, năm vai trò đăng nhập, ba người là chạy được. Một người giữ được nhiều vai trò; đông việc thì tách ra.

## Ba người chạy cả công ty

| Người | Vai trò trong Console | Lo việc |
|---|---|---|
| 1. Bạn | Boss | Giá, duyệt voucher, xác nhận trả lương, nghi gian lận, cấp tài khoản |
| 2. Vận hành | Tổng đài + Nhân sự | Hỗ trợ khách, SOS, chuyến, khách hàng, duyệt và chăm tài xế, giấy tờ |
| 3. Văn phòng | Kế toán + Kinh doanh | Thu chi, lương, công nợ, chào mời quán, voucher, link quảng bá, tin trên website |

Mỗi sáng cả ba mở **Hôm nay**: trang này gom việc đang chờ của đúng người đang đăng nhập. Tiền ra luôn qua hai người: voucher do Văn phòng tạo thì Boss duyệt, phiếu lương do Văn phòng lập thì Boss bấm đã trả.

## 1. Phòng ban và chỗ làm việc trong Console

| Phòng ban | Việc chính | Mục trong Console | Vai trò đăng nhập |
|---|---|---|---|
| Điều hành | Duyệt giá, voucher, trả lương, nghi gian lận | Tất cả | Boss |
| Tổng đài | Hỗ trợ khách, SOS, gán tài xế, hồ sơ khách | Trực ca, Danh sách khách | Tổng đài |
| Nhân sự | Duyệt tài xế, hồ sơ nhân viên | Tài xế, Nhân viên và lương | Nhân sự (không thấy lương) |
| Pháp chế, hành chính | Hợp đồng, giấy phép, bảo hiểm và hạn của từng giấy | Giấy tờ công ty | Nhân sự |
| Kế toán | Thu chi, lãi lỗ, bảng lương, công nợ tài xế | Thu chi, Nhân viên và lương, Công nợ tài xế | Kế toán |
| Kinh doanh | Chào mời quán, gara, công ty | Đang chào mời, Mã QR quán, gara | Kinh doanh |
| Marketing | Lịch đăng bài, voucher, link quảng bá, tin gửi khách, tin trên website và app | Marketing, Voucher (tin gửi khách và voucher phải Boss duyệt) | Kinh doanh |
| Kỹ thuật | Máy chủ, app, khoá kết nối | Hệ thống, Nhật ký thao tác | Boss |

Cấp tài khoản: **Quản trị → Nhân viên và quyền → Thêm nhân viên**. Hồ sơ nhân viên và tài khoản đăng nhập là hai việc riêng: người nghỉ việc thì đổi hồ sơ sang đã nghỉ **và** bấm "Cho nghỉ" ở tài khoản.

## 2. Bắt đầu trong ngày đầu tiên

1. Mở **Việc theo phòng ban**, bấm thêm 20 việc mẫu. Đặt người làm và hạn cho từng việc.
2. Mở **Thu chi, lãi lỗ**, ghi số vốn đã bỏ vào (loại Vốn góp) và các khoản đã chi.
3. Mở **Giấy tờ công ty**, nhập mọi giấy có ngày hết hạn. GoAn gửi email nhắc trước 30, 14, 7, 3, 1 ngày và đúng ngày.
4. Mở **Đang chào mời**, thêm 5 gara gần bạn, đặt ngày gọi lại.

### Lưu chứng từ và giấy tờ

- Ghi xong một khoản thu chi, Console mở ngay ô đính kèm: thả hoá đơn PDF hoặc ảnh chụp vào. Mỗi khoản có số phiếu riêng (PT26-0001 là phiếu thu, PC26-0001 là phiếu chi).
- Giấy tờ công ty, nhân viên, tài xế và nơi chào mời đều có nút đính kèm. Tìm lại tất cả ở **Kho tệp PDF**.
- Nút **In** ở từng dòng ra phiếu thu, phiếu chi, phiếu lương và báo cáo tháng có logo; chọn Lưu thành PDF trong hộp thoại in.
- Bản mềm chưa chắc thay được bản gốc: hoá đơn điện tử giữ cả file XML, giấy ký tay vẫn cất tủ. Hỏi kế toán về thời hạn lưu.
- Tệp không nằm trong bản sao lưu cơ sở dữ liệu. Chạy `deploy/pull-backup.sh` đều đặn để có bản thứ hai ngoài máy chủ.

### Marketing

- Mỗi bài đăng, mỗi loại tờ rơi tạo một link riêng ở **Marketing** để biết chỗ nào có người xem. Tải mã QR về để in.
- Quán, gara điền phiếu trên website thì tự vào **Đang chào mời**, hẹn gọi ngay trong ngày.
- "Tiền để có một khách mới" chỉ đúng khi bạn ghi đủ tiền quảng cáo vào sổ thu chi.
- Khoản quảng cáo ghi sổ thì chọn **kênh**, bảng Hiệu quả mới ra được tiền cho một khách theo từng kênh.
- **Lịch đăng bài**: bấm "Nạp lịch mẫu 4 tuần" lấy 12 bản nháp, sửa lại cho hợp rồi hẹn giờ. Facebook nối rồi thì tự đăng; TikTok, Google thì chép lời, đăng tay, dán link bài lại.
- **Gửi khách**: Kinh doanh soạn, Boss đọc và duyệt. Chỉ tới người đã tự bật nhận ưu đãi trong app, mỗi người một tin một tuần.
- Trả lời mọi đánh giá trên Google trong ngày. Không tặng quà để xin đánh giá, không chỉ mời người chấm cao: Google phạt cả hai.

## 3. Nhịp làm việc

| Khi nào | Ai | Làm gì |
|---|---|---|
| Mỗi ngày | Tổng đài | Trả lời hết phiếu hỗ trợ, xem SOS, bản đồ tài xế |
| Mỗi ngày | Kế toán | Ghi khoản thu chi phát sinh, xem Công nợ tài xế |
| Mỗi tuần | Kinh doanh | Gọi lại các nơi tới hẹn ở Đang chào mời |
| Mỗi tuần | Kinh doanh | Hẹn ba bài cho tuần sau. Xem Hiệu quả: kênh nào ra chuyến đầu, tốn bao nhiêu một khách; dồn sức cho kênh rẻ nhất |
| Mỗi tuần | Boss | Xem Việc theo phòng ban: việc nào quá hạn, vì sao |
| Cuối tháng | Kế toán | Lập phiếu lương, gõ số bảo hiểm và thuế theo kế toán dịch vụ |
| Cuối tháng | Boss | Chuyển khoản lương, rồi bấm đã trả. Xem lãi lỗ tháng |
| Đầu tháng | Kế toán | Tải file thu chi gửi kế toán dịch vụ |

Hoa hồng chuyến, voucher, hoa hồng quán và thưởng tài xế **hệ thống tự cộng**. Đừng ghi tay lại, sẽ tính hai lần.
Ghi sai thì huỷ dòng đó rồi ghi dòng mới; sổ không cho sửa để sau này còn tra được.

## 4. Tuyển ai trước

| Thứ tự | Tuyển khi | Vai trò |
|---|---|---|
| 1. Kế toán dịch vụ, tính theo tháng | Ngay khi có giấy đăng ký | Kế toán, hoặc chỉ gửi file |
| 2. Người trực tổng đài ca tối | Bạn không nghe máy kịp vào giờ cao điểm | Tổng đài |
| 3. Người duyệt và chăm tài xế | Hồ sơ tài xế chờ quá 2 ngày | Nhân sự |
| 4. Người đi chào mời | Chuyến đều mỗi ngày và cần thêm quán, gara | Kinh doanh |

Lương 10 triệu một tháng cần thêm khoảng 476 chuyến 150.000đ (mỗi chuyến để lại 21.000đ trước thuế, xem kế hoạch ít vốn).

## 5. Phần mềm không làm thay được

- Đăng ký doanh nghiệp, mã ngành, thuế: luật sư và kế toán.
- Hợp đồng bảo hiểm cho xe của khách. Số "dự phòng bảo hiểm" ở trang lãi lỗ chỉ là số nhắc bạn để dành.
- Mẫu hợp đồng lao động và hợp đồng tài xế: luật sư đọc trước khi ký.
- Tính bảo hiểm xã hội và thuế thu nhập: máy chỉ lưu số kế toán gõ vào.
- Chuyển tiền: Console chỉ ghi nhận, tiền thật bạn chuyển ở ngân hàng.
- Cổng thanh toán, đối chiếu CCCD tự động và hoá đơn VAT vẫn là bản giả lập.
- Báo cáo tài chính và tờ khai thuế: báo cáo in từ Console chỉ dùng nội bộ.
- Đơn nghỉ phép và chấm công: ngày công gõ tay trên phiếu lương.

Việc mẫu "Góp đủ vốn điều lệ trong 90 ngày" cần kế toán xác nhận lại trước khi dựa vào.

## Nguồn

- Hồ sơ bảo hiểm xã hội trong 30 ngày: https://ebh.vn/tin-tuc/doanh-nghiep-moi-khai-bao-bhxh-dien-tu-nhu-the-nao-cho-dung
- Luật Bảo vệ dữ liệu cá nhân 2025: https://luatvietnam.vn/dan-su/luat-bao-ve-du-lieu-ca-nhan-2025-co-hieu-luc-khi-nao-568-103652-article.html và https://kpmg.com/vn/vi/home/phan-tich-chuyen-sau/2025/06/vietnam-new-personal-data-protection-law.html
