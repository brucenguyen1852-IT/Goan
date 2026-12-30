# Sơ đồ công ty GoAn và cách vận hành

Sáu phòng trong Console, sáu vai trò đăng nhập, ba người là chạy được. Một người giữ được nhiều vai trò; đông việc thì tách ra.

## Ba người chạy cả công ty

| Người | Vai trò trong Console | Lo việc |
|---|---|---|
| 1. Bạn | Boss | Giá, duyệt voucher, xác nhận trả lương, nghi gian lận, cấp tài khoản |
| 2. Vận hành | Tổng đài + Nhân sự | Hỗ trợ khách, SOS, chuyến, khách hàng, duyệt và chăm tài xế, giấy tờ |
| 3. Văn phòng | Kế toán + Kinh doanh | Thu chi, lương, công nợ, chào mời quán, voucher, link quảng bá, tin trên website |

Mỗi sáng cả ba mở **Hôm nay**: trang này gom việc đang chờ của đúng người đang đăng nhập. Tiền ra luôn qua hai người: voucher do Văn phòng tạo thì Boss duyệt, phiếu lương do Văn phòng lập thì Boss bấm đã trả.

## 1. Sáu phòng trong Console

Console chia sáu phòng, mỗi phòng một màu, một màn đầu và một địa chỉ riêng. Bấm tên phòng ở góc trái để sang phòng khác, không phải đăng nhập lại.
Mỗi người chỉ thấy phòng mà vai trò của mình được vào.

| Phòng | Địa chỉ | Việc chính | Mục trong phòng | Vai trò |
|---|---|---|---|---|
| Điều hành | console | Duyệt lương, voucher, tin gửi khách, đề xuất, rút ví ở một hộp Chờ bạn quyết | Lãi lỗ, Đề xuất, Nghi gian lận, Nhân viên và quyền, Nhật ký, Hệ thống | Boss |
| Tổng đài | tongdai | Bản đồ tài xế trực tiếp, SOS, hỗ trợ, đổi tài xế | Trực ca, Chuyến đi, Hỗ trợ, SOS, Khách hàng | Tổng đài |
| Kế toán | ketoan | Ghi phiếu, công nợ, lương, hoá đơn, khoá sổ tháng | Thu chi, Quỹ, Công nợ, Hoá đơn, Lương, Sổ sách, Đề xuất, Hoa hồng quán | Kế toán |
| Nhân sự | nhansu | Tuyển tài xế, chấm công, hồ sơ nhân viên, giấy tờ pháp chế | Duyệt tài xế, Tài xế, Nhân viên, Giấy tờ | Nhân sự (không thấy lương) |
| Kinh doanh | kinhdoanh | Chào mời quán, gara, công ty; bảng giá, voucher | Đang chào mời, Quán và gara, Bảng giá, Voucher, Banner quán | Kinh doanh |
| Marketing | marketing | Lịch đăng bài, tin gửi khách, đo hiệu quả | Lịch đăng, Gửi khách, Hiệu quả, Link và QR, Kênh | Marketing hoặc Kinh doanh |

Địa chỉ đầy đủ là tên ở cột hai cộng `.goan.dpdns.org`. Chưa thêm bản ghi tên miền thì mọi phòng vẫn mở được từ Console, đổi phòng ngay trong trang.

Cấp tài khoản: phòng **Điều hành**, mục **Nhân viên và quyền**, nút Thêm nhân viên. Hồ sơ nhân viên và tài khoản đăng nhập là hai việc riêng: người nghỉ việc thì đổi hồ sơ sang đã nghỉ **và** bấm "Cho nghỉ" ở tài khoản.

## 2. Bắt đầu trong ngày đầu tiên

1. Mở **Việc các phòng**, bấm thêm 20 việc mẫu. Đặt người làm và hạn cho từng việc.
2. Phòng Kế toán, mở **Quỹ**, thêm tài khoản ngân hàng của công ty. Rồi mở **Thu chi**, ghi vốn đã góp (loại Vốn góp) **trước**, sau đó mới ghi các khoản đã chi, để quỹ không bị âm.
3. Mở **Giấy tờ**, nhập mọi giấy có ngày hết hạn. GoAn gửi email nhắc trước 30, 14, 7, 3, 1 ngày và đúng ngày.
4. Mở **Đang chào mời**, thêm 5 gara gần bạn, đặt ngày gọi lại.

### Lưu chứng từ và giấy tờ

- Ghi xong một khoản thu chi, Console mở ngay ô đính kèm: thả hoá đơn PDF hoặc ảnh chụp vào. Mỗi khoản có số phiếu riêng (PT26-0001 là phiếu thu, PC26-0001 là phiếu chi).
- Giấy tờ công ty, nhân viên, tài xế và nơi chào mời đều có nút đính kèm. Tìm lại tất cả ở **Kho tệp**.
- Nút **In** ở từng dòng ra phiếu thu, phiếu chi, phiếu lương và báo cáo tháng có logo; chọn Lưu thành PDF trong hộp thoại in.
- Bản mềm chưa chắc thay được bản gốc: hoá đơn điện tử giữ cả file XML, giấy ký tay vẫn cất tủ. Hỏi kế toán về thời hạn lưu.
- Tệp không nằm trong bản sao lưu cơ sở dữ liệu. Chạy `deploy/pull-backup.sh` đều đặn để có bản thứ hai ngoài máy chủ.

### Chấm công và lương

1. Nhân sự mở hồ sơ từng người ở mục **Nhân viên**: loại hợp đồng, ngày bắt đầu, số người phụ thuộc, tài khoản Console. Kế toán đặt mức lương.
2. Mỗi tuần Nhân sự bấm vào ô ngày để chấm công. Đơn nghỉ được Boss duyệt thì tự vào bảng công.
3. Hết tháng, Kế toán bấm **Tính lương cả tháng**. Máy tính bảo hiểm, thuế thu nhập, kinh phí công đoàn theo mức của tháng đó; sửa tay số nào thì phiếu ghi rõ số đó do người gõ.
4. Boss chuyển khoản ở ngân hàng rồi bấm **Đã chuyển lương**. Phiếu chi tự vào sổ.
5. Mỗi người tự xem công, phiếu lương, gửi đơn nghỉ ở ảnh đại diện góc phải, mục **Hồ sơ của tôi**.

Tăng lương hay đổi hợp đồng thì sửa ở thẻ Hồ sơ và chọn áp dụng từ tháng nào, các tháng trước vẫn tính theo mức cũ. Đổi giữa tháng thì chọn tháng sau rồi gõ phần chênh của tháng này vào phụ cấp. Người đã nghỉ việc mà trả lương sau ngày nghỉ thì máy khấu trừ thuế 10%. Máy chỉ có mức bảo hiểm và thuế tới hết năm 2027, sang năm 2028 phải cập nhật.

### Hoá đơn điện tử

Phần này tắt cho tới khi có mã số thuế, gói S-Invoice, chữ ký số và cách tính thuế đã chốt. Bật bằng `deploy/set-einvoice.sh`, các bước ở `deploy/README.md`.
Hoá đơn đã gửi thì luật không cho huỷ, chỉ điều chỉnh hoặc thay thế. Dòng báo **Chưa rõ kết quả** thì bấm Kiểm tra, đừng lập hoá đơn khác.
Hoá đơn thật đầu tiên phải mở PDF so từng dòng.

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
| Mỗi ngày | Kế toán | Ghi khoản thu chi phát sinh, xem Công nợ, gắn tiền về chưa khớp |
| Mỗi tuần | Kinh doanh | Gọi lại các nơi tới hẹn ở Đang chào mời |
| Mỗi tuần | Kinh doanh | Hẹn ba bài cho tuần sau. Xem Hiệu quả: kênh nào ra chuyến đầu, tốn bao nhiêu một khách; dồn sức cho kênh rẻ nhất |
| Mỗi tuần | Nhân sự | Chấm công cả tuần |
| Mỗi tuần | Boss | Xem Việc các phòng: việc nào quá hạn, vì sao |
| Đầu tháng | Kế toán | Lập phiếu lương tháng trước, so vài phiếu với kế toán dịch vụ |
| Đầu tháng | Boss | Chuyển khoản lương, rồi bấm Đã chuyển lương. Xem lãi lỗ tháng |
| Đầu tháng | Kế toán | Đối chiếu số dư quỹ, khoá sổ tháng trước, tải sổ và báo cáo Excel gửi kế toán dịch vụ |

Hoa hồng chuyến, voucher, hoa hồng quán, thưởng tài xế, tài xế nộp nợ và rút ví **hệ thống tự ghi**. Đừng ghi tay lại, sẽ tính hai lần.
Ghi sai thì huỷ dòng đó rồi ghi dòng mới; sổ không cho sửa để sau này còn tra được. Tháng đã khoá thì ghi phiếu điều chỉnh hôm nay, chỉ Boss mở lại được tháng cũ.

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
- Nộp bảo hiểm xã hội, nộp thuế và tờ khai: máy chỉ tính số, người nộp trên cổng nhà nước.
- Chuyển tiền: Console chỉ ghi nhận, tiền thật bạn chuyển ở ngân hàng.
- Cổng thanh toán và đối chiếu CCCD tự động vẫn là bản giả lập.
- Phát hành hoá đơn phải qua nhà cung cấp và chữ ký số của công ty.
- Sổ và báo cáo theo Thông tư 58/2026 do máy lập từ phiếu; người ký và chịu trách nhiệm vẫn là bạn hoặc kế toán. Chưa xác nhận cách tính thuế thì sổ ghi rõ là bản xem trước. Câu hỏi cần đưa cho kế toán ở `docs/GoAn_Cau_Hoi_Ke_Toan_2026-12-30.md`.
- Kế toán kép, kho hàng, tài sản cố định, tính giá thành: không có trong Console.

Việc mẫu "Góp đủ vốn điều lệ trong 90 ngày" cần kế toán xác nhận lại trước khi dựa vào.

## Nguồn

- Hồ sơ bảo hiểm xã hội trong 30 ngày: https://ebh.vn/tin-tuc/doanh-nghiep-moi-khai-bao-bhxh-dien-tu-nhu-the-nao-cho-dung
- Luật Bảo vệ dữ liệu cá nhân 2025: https://luatvietnam.vn/dan-su/luat-bao-ve-du-lieu-ca-nhan-2025-co-hieu-luc-khi-nao-568-103652-article.html và https://kpmg.com/vn/vi/home/phan-tich-chuyen-sau/2025/06/vietnam-new-personal-data-protection-law.html
