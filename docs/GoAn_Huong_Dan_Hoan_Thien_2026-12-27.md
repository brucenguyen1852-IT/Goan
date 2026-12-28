# Hướng dẫn hoàn thiện GoAn: 15 việc, theo thứ tự làm

Ngày 27/12/2026. Mỗi việc ghi: bạn làm gì, gửi tôi gì, và biết xong bằng cách nào.

**Đừng gửi mật khẩu, khoá API hay ảnh CCCD vào khung chat.** Bạn tự dán chúng vào máy chủ theo cách ở mục 0.

## Thứ tự nên làm

| Đợt | Việc | Vì sao đứng ở đây |
|---|---|---|
| **A. Làm ngay, không cần giấy phép** | 1. Tên miền · 2. Gmail · 3. Mở cổng gọi 4G · 4. Chạy thử chuyến thật | Chỉ cần bạn và hai điện thoại |
| **B. Khởi động ngay vì phải chờ người khác** | 5. Pháp nhân và luật sư · 6. Bảo hiểm · 7. Chốt giá | Nhiều việc ở đợt C bị chặn nếu thiếu pháp nhân |
| **C. Khi có giấy đăng ký kinh doanh** | 8. eSMS · 9. Ngân hàng · 10. Chợ ứng dụng | Cần hồ sơ doanh nghiệp |
| **D. Khi đã có khách thật** | 11. Mã QR quán, gara · 12. ZaloPay · 13. Thẻ quà, hội viên · 14. VNeID và VAT tự động · 15. Partner Portal, website | Chưa cần để chạy 40 đơn đầu |

**Chưa nhận khách lạ trả tiền khi chưa xong 1, 4, 5, 6 và 7.** Trong lúc đó chỉ chạy với người quen, đọc rõ phần trách nhiệm, chụp đủ ảnh lúc nhận xe.

---

## 0. Cách điền khoá vào máy chủ (dùng cho mục 2, 5, 8, 9, 12, 13)

Mở Terminal trên máy Mac của bạn:

```bash
ssh -i ~/.ssh/goan_deploy root@103.167.88.194
```

Sao lưu rồi mở file cấu hình:

```bash
cp -p /opt/goan/services/api/.env /root/goan-env-$(date +%F-%H%M)
```

```bash
nano /opt/goan/services/api/.env
```

Sửa dòng đã có; chưa có thì thêm ở cuối file, mỗi biến một dòng, không cách quanh dấu `=`. Lưu: `Ctrl+O`, `Enter`, `Ctrl+X`. Áp dụng:

```bash
cd /opt/goan/deploy && docker compose -f docker-compose.prod.yml up -d api worker beat
```

Dùng đúng `up -d`; lệnh `restart` không đọc lại file này. **Không đổi** `NATIONAL_ID_ENCRYPTION_KEY`, `JWT_SECRET`, `POSTGRES_PASSWORD`: đổi khoá đầu là mất khả năng đọc CCCD đã lưu.

---

# Đợt A. Làm ngay

## 1. Tên miền và HTTPS

App đang gọi thẳng `http://103.167.88.194:8090`, nên mã đăng nhập và vị trí đi trên mạng mà không mã hoá. Đây là việc nên xong đầu tiên.

**Bạn làm**
1. Mua một tên miền ở nhà đăng ký được VNNIC công nhận. Ưu tiên `goan.vn`: tra DNS ngày 27/12/2026 thì chưa thấy ai dùng, cần nhà đăng ký xác nhận.
2. Đứng tên bằng pháp nhân nếu đã có, hoặc cá nhân bạn. Bật tự gia hạn.
3. Trong trang quản lý DNS, thêm hai bản ghi loại A, cùng trỏ về `103.167.88.194`: `api` và `console`.
4. Gửi tôi **tên miền** (chỉ tên, không gửi mật khẩu).

**Tôi làm:** cấu hình nginx đang giữ cổng 80/443 trên máy chủ để nhận thêm GoAn mà không đụng website khác, xin chứng chỉ, đổi địa chỉ trong hai app và link theo dõi, build lại APK. Địa chỉ IP cũ vẫn giữ một thời gian để app cũ không chết.

**Xong khi:** mở `https://api.<tên miền>/health` thấy `"status":"ok"` và có ổ khoá.

## 2. Đăng nhập Gmail

Phần mềm đã xong. Bật được việc này là người dùng Gmail bất kỳ đăng nhập được, không cần chờ SMS.

**Bạn làm**
1. Tạo hộp thư riêng cho GoAn, không dùng Gmail cá nhân.
2. Vào Tài khoản Google → Bảo mật → bật **Xác minh 2 bước**.
3. Mở `myaccount.google.com/apppasswords`, đặt tên "GoAn", chép mật khẩu 16 ký tự.
4. Điền vào máy chủ theo mục 0:

```
SMTP_USER=hop-thu-cua-goan@gmail.com
SMTP_PASSWORD=16-ky-tu-viet-lien
```

**Xong khi:** hai app hiện nút Gmail và bạn nhận được mã 6 số. Hệ thống giới hạn 450 thư một ngày.

## 3. Gọi trong app qua 4G

**Bạn làm**
1. Không phải mở cổng nữa: ngày 27/12/2026 đã đo từ bên ngoài, `3478` và các cổng âm thanh `49160`, `49230`, `49300` đều thông.
2. Hai điện thoại **đều tắt Wi-Fi**, tốt nhất hai nhà mạng khác nhau. Đặt một chuyến rồi gọi cả hai chiều, mỗi cuộc 1 phút.

**Xong khi:** cả hai bên nghe rõ. Đổ chuông mà im tiếng thì gần như chắc là cổng UDP chưa mở; báo tôi giờ gọi để xem nhật ký.

## 4. APK mới và 5 tới 10 chuyến thật

**Tôi làm:** build APK. Bản này gọi qua địa chỉ IP nên thử được ngay; có tên miền sẽ build lại.

**Bạn làm:** một người giữ app khách, một người giữ app tài xế, có xe thật.

| Chuyến | Thử gì |
|---|---|
| 1 | Trọn vòng bình thường: đặt, nhận, quét mã, 4 ảnh nhận xe, chạy, tới nơi, trả tiền, vuốt hoàn thành |
| 2 | Tắt màn hình máy tài xế cả đường: khách có thấy xe chạy đúng không |
| 3 | Thoát hẳn app giữa chuyến rồi mở lại, cả hai máy |
| 4 | Bật chế độ máy bay 2 phút giữa đường |
| 5 | Khách huỷ, rồi tài xế huỷ |
| 6 | Kết thúc cách điểm đến trên 1 km, app phải hỏi lý do |
| 7 | Đưa xe đi việc: gara, chờ, quay về |
| 8 | Chat, gọi, SOS, link theo dõi gửi người nhà |
| 9 | Hẹn giờ trước 30 phút |
| 10 | Tài xế nhận chuyển khoản qua mã QR |

Mỗi chuyến ghi: giờ, loại máy, quãng đường app báo so với đồng hồ xe, pin tài xế tụt bao nhiêu, và ảnh màn hình khi có gì lạ. Trên Android phải chọn quyền vị trí **Luôn cho phép**, và tắt tối ưu pin cho app tài xế.

Đăng ký thêm một tài xế mới trong đợt này để thử bước chân dung và VNeID tại văn phòng.

**Xong khi:** 10 chuyến không kẹt chuyến nào, số tiền khớp giữa hai máy và Console.

---

# Đợt B. Khởi động ngay vì phải chờ

## 5. Pháp nhân, điều khoản, hợp đồng tài xế

Đây là **nút thắt lớn nhất**: SMS mang tên GoAn, cổng ZaloPay, nối VNeID và tài khoản tổ chức trên hai chợ đều hỏi giấy đăng ký kinh doanh.

**Bạn làm**
1. Hỏi kế toán hoặc luật sư nên lập hộ kinh doanh hay công ty. Tôi nghiêng về **công ty TNHH một thành viên**, vì mỗi chuyến là một rủi ro tai nạn và công ty tách tài sản riêng của bạn ra; Apple cũng không nhận tên thương mại hay chi nhánh khi đăng ký dạng tổ chức.
2. Hẹn luật sư một buổi, mang ba thứ: điều khoản trong app, chính sách dữ liệu cá nhân, hợp đồng tài xế.
3. Hỏi bằng văn bản các câu sau:
   - Dịch vụ lái hộ chưa có quy định riêng. GoAn nên đăng ký mã ngành nào, và hợp đồng với khách là loại gì?
   - Tài xế là đối tác hay người lao động theo cách GoAn đang vận hành?
   - Luật Thương mại điện tử 2025 (hiệu lực 1/7/2026) có coi GoAn là nền tảng trung gian không? Phải đăng ký hay thông báo gì?
   - Khách trả thẳng tài xế thì GoAn có phải khấu trừ, nộp thay thuế cho tài xế không? (Nghị định 117/2025, 68/2026, 252/2026)
   - GoAn giữ CCCD, ảnh mặt, vị trí: cần hồ sơ gì về dữ liệu cá nhân?
   - Khoản ký quỹ của tài xế phải giữ và ghi sổ thế nào?
   - Trầy xước, mất đồ, phạt nguội: ai đền, căn cứ nào?
4. Điền vào máy chủ:

```
COMPANY_NAME=
COMPANY_TAX_CODE=
COMPANY_ADDRESS=
COMPANY_EMAIL=
COMPANY_HOTLINE=
```

**Gửi tôi:** bản luật sư đã sửa. Tôi đưa vào app và tăng phiên bản hợp đồng để tài xế ký lại.

## 6. Bảo hiểm thật cho chuyến lái hộ

GoAn đang trích 6% mỗi cước làm dự phòng, **chưa có hợp đồng nào**. Bảo hiểm bắt buộc của chủ xe chỉ trả cho bên thứ ba và hành khách, không trả tiền sửa chính chiếc xe.

**Bạn làm:** gửi cùng một email cho ít nhất 3 hãng hoặc một công ty môi giới bảo hiểm. Dán nguyên đoạn này:

> Chúng tôi vận hành ứng dụng lái hộ tại Đà Nẵng: tài xế đối tác lái xe ô tô **của khách**. Có hai trường hợp: (1) chủ xe ngồi trên xe, có thể đã uống rượu bia; (2) tài xế lái một mình đưa xe đi đăng kiểm, bảo dưỡng.
> Xin báo giá theo chuyến hoặc theo tháng cho: hư hỏng xe của khách; trách nhiệm với bên thứ ba vượt mức bắt buộc; tai nạn tài xế và người trên xe.
> Xin trả lời bằng văn bản: mức miễn thường, mức trả tối đa, các trường hợp loại trừ, có trả khi chủ xe đã có bảo hiểm vật chất không, cần dữ liệu gì cho mỗi chuyến, thời hạn báo sự cố.

**So sánh theo:** loại trừ trước, mức trả tối đa sau, giá cuối cùng. Với cước 150.000đ, 6% là 9.000đ. Báo giá cao hơn số đó thì phải tính lại giá ở mục 7.

**Gửi tôi:** hãng đã chọn, mức trả và phí mỗi chuyến. Tôi đưa vào app và báo cáo. Trước khi có hợp đồng, app không được ghi "có bảo hiểm".

## 7. Chốt giá và mức chia 80%

Mỗi cước 150.000đ: tài xế 120.000đ, GoAn 30.000đ, trừ 9.000đ dự phòng bảo hiểm còn **21.000đ trước thuế**.

**Bạn làm**
1. Gọi hoặc mở app 3 bên lái hộ đang chạy ở Đà Nẵng, ghi giá cho cùng 5 quãng đường: 3, 5, 8, 12, 20 km, lúc 21 giờ và 0 giờ.
2. Hỏi 5 tài xế: với giá đó, nhận 80% thì có chạy không.
3. Điền số bảo hiểm thật vào phép tính trên.

**Đề xuất của tôi:** giữ 80/20 trong tháng chạy thử; đổi giữa chừng là tài xế phải ký lại hợp đồng. Chỉ chỉnh giá cước, và chỉ sau khi có 40 đơn.

**Gửi tôi:** "duyệt giá" hoặc bảng giá bạn muốn. Bạn cũng tự sửa được ở Console → Bảng giá.

**Đã so giá (27/12/2026), khung 21 giờ tới nửa đêm:**

| Quãng đường | GoAn hiện tại | GoAn đề xuất | taixelaiho.com | LMD | Nam Bình |
|---|---|---|---|---|---|
| 3 km | 110.000đ | **144.000đ** | 150.000đ | 154.000–286.000đ | 150.000đ |
| 5 km | 157.200đ | **144.000đ** | 150.000–200.000đ | 154.000–286.000đ | 150.000đ |
| 8 km | 233.400đ | **194.400đ** | 200.000đ | 154.000–286.000đ | 150.000đ |
| 12 km | 335.400đ | **261.600đ** | 180.000đ | 286.000–418.000đ | không ghi |
| 20 km | 538.800đ | **396.000đ** | 300.000đ | 286.000–418.000đ | không ghi |

Giá LMD đã cộng phụ thu 10% sau 21 giờ; Nam Bình thu phụ phí sau 22 giờ theo thoả thuận. Giá là giá đăng trên web, chưa gọi hỏi.
**Quyết định 27/12/2026: giữ giá cũ.** Phương án để dành khi cần đổi: Giá 2, phần A 5 km 120.000đ, phần B 14.000đ mỗi km. Hệ số đêm 1,2 giữ nguyên (hệ thống tự nhân).
Nguồn: [taixelaiho.com](https://taixelaiho.com/), [LMD Đà Nẵng](https://www.lmd.vn/bai-viet/gia-dich-vu-lai-xe-ho-da-nang-moi-nhat-2025), [Nam Bình](https://chothuexenambinh.com/lai-xe-ho-da-nang/).

---

# Đợt C. Khi có giấy đăng ký kinh doanh

## 8. SMS gửi mã tới số bất kỳ

Hiện mã đăng nhập chỉ hiện trong Console, mục "Mã đăng nhập". Có Gmail rồi thì việc này bớt gấp.

**Bạn làm**
1. Tạo tài khoản ở `esms.vn`, lấy **ApiKey** và **SecretKey**.
2. Đăng ký Brandname `GOAN`, loại **chăm sóc khách hàng**. Hồ sơ thường gồm giấy đăng ký kinh doanh sao y không quá 6 tháng; tên khác tên công ty thì phải chứng minh quyền dùng. Hỏi thẳng eSMS về phí và thời gian duyệt.
3. Đăng ký mẫu tin, chép đúng từng chữ:

> {code} la ma xac thuc GoAn cua ban. Ma co hieu luc 5 phut. Khong chia se ma nay cho bat ky ai.

4. **Nhắn tôi trước khi bật.** Hai tài khoản thử `0901000111` và `0902000111` có thể là số của người thật. Bật SMS xong phải chạy ngay lệnh gỡ (`python -m scripts.seed_test_accounts` trong `api`); mỗi lần cập nhật máy chủ cũng tự gỡ. Sau đó muốn thử thì dùng số của chính bạn.
5. Bật bằng lệnh dưới, chạy trên máy Mac. Lệnh hỏi khoá, Brandname, mẫu tin, gửi thử tới số của bạn, nhận được tin mới bật:

```bash
ssh -t -i ~/.ssh/goan_deploy root@103.167.88.194 bash /opt/goan/deploy/set-sms.sh
```

Mẫu tin gõ đúng từng chữ như mẫu đã duyệt, chỗ mã ghi `{OTP}`. Trần chi phí: 300 tin một ngày (`SMS_MAX_PER_DAY`), 20 tin một giờ cho mỗi địa chỉ mạng (`SMS_MAX_PER_IP_HOUR`).

**Xong khi:** số Viettel, Mobifone, Vinaphone đều nhận được mã.

### Gửi mã qua Zalo (đường chính, SMS làm dự phòng)

Mã vào thẳng Zalo của khách, nhà mạng nào cũng nhận được. Số không có Zalo thì tự chuyển sang SMS nếu đã bật mục trên.

1. Ở `developers.zalo.me`, tạo **ứng dụng riêng cho GoAn**, kích hoạt, liên kết với OA và ZBS Account. Đừng dùng chung App ID với hệ thống khác: khoá gia hạn chỉ dùng được một lần, hai bên sẽ làm nhau mất kết nối.
2. Mẫu tin OTP phải được duyệt, tham số tên `otp`, và app mới được quyền dùng mẫu đó.
3. Công cụ → API Explorer, chọn ứng dụng GoAn, loại OA Access Token, bấm Cho phép, chép **Refresh Token**.
4. Chạy trên máy Mac, nhận được mã trong Zalo mới gõ `co`:

```bash
ssh -t -i ~/.ssh/goan_deploy root@103.167.88.194 bash /opt/goan/deploy/set-zalo.sh
```

## 9. Tài khoản ngân hàng và tự khớp tiền tài xế nộp

Làm sau mục 1: khoá webhook không nên đi qua đường chưa mã hoá.

**Bạn làm**
1. Mở tài khoản **riêng cho GoAn**, đứng tên pháp nhân. Mở thêm một tài khoản chỉ để giữ ký quỹ của tài xế, đừng tiêu khoản đó.
2. Tạo tài khoản SePay, liên kết ngân hàng. Gói miễn phí được các bài viết ghi 50 giao dịch một tháng; xem lại ở `sepay.vn/bang-gia.html`.
3. Tự tạo khoá, chạy trên máy Mac và giữ kín:

```bash
openssl rand -hex 32
```

4. Điền vào máy chủ. `BANK_BIN` là mã 6 số của ngân hàng, ví dụ Vietcombank `970436`:

```
BANK_BIN=
BANK_ACCOUNT_NO=
BANK_ACCOUNT_NAME=
BANK_WEBHOOK_KEY=
```

5. Trong SePay tạo webhook: sự kiện **tiền vào**, xác thực kiểu **API Key** với đúng khoá trên, địa chỉ:
   `https://api.<tên miền>/api/v1/public/bank-webhook`

**Xong khi:** tài xế thử nộp 10.000đ bằng mã QR trong app, công nợ giảm trong ít phút. Chuyển sai nội dung thì tiền vẫn được ghi nhận nhưng chờ kế toán khớp tay.

## 10. App Store và Google Play

| | Google Play | App Store |
|---|---|---|
| Phí | 25 USD, một lần | 99 USD mỗi năm |
| Tài khoản cá nhân | Phải có **12 người thử liên tục 14 ngày** trước khi mở công khai | Được, tên bạn hiện trên chợ |
| Tài khoản tổ chức | Cần số D-U-N-S; theo nhiều bài viết thì không phải qua bước 12 người | Cần số D-U-N-S |

**Bạn làm**
1. Có công ty thì xin số **D-U-N-S** ngay. Apple ghi tối đa 5 ngày làm việc để nhận số, thêm tối đa 2 ngày để Apple nhận thông tin.
2. Đăng ký **tài khoản tổ chức** ở cả hai nơi, bằng email của công ty.
3. Chuẩn bị: mô tả ngắn, email và số hỗ trợ, một tài khoản thử cho người duyệt.
4. Mời tôi vào bằng cách tự đăng nhập trên máy bạn khi tới bước tải lên; đừng gửi mật khẩu.

**Tôi làm:** bản cài cho hai chợ, ảnh chụp màn hình, trang chính sách và trang xoá tài khoản mở được từ trình duyệt, phần giải trình vì sao app tài xế cần vị trí khi chạy nền, tắt kết nối không mã hoá. Phần này cần mục 1 và 5 xong trước.

**Đưa Android lên trước.** iPhone tạm dùng Expo Go để thử.

---

# Đợt D. Khi đã có khách thật

## 11. Console quản lý mã QR quán và gara

**Đã làm:** Console → Kinh doanh → Mã QR quán, gara. Xem lượt quét, số chuyến, ai đưa mã; sửa tên và địa chỉ sai; ngừng hoặc bật lại; mở tờ in.

**Bạn:** đừng in số lượng lớn trước khi xong mục 1. Địa chỉ nằm trong mã, đổi tên miền là phải in lại.

## 12. Thu cước qua ZaloPay

Hiện chỉ liên kết ví, chưa trừ tiền chuyến.

**Bạn làm**
1. Đăng ký đối tác tại `mc.zalopay.vn` bằng hồ sơ công ty. Nói rõ cần **cổng thanh toán tích hợp** và **thanh toán tự động từ ví đã liên kết**, không phải mã QR tại quầy.
2. Hỏi: phí mỗi giao dịch, bao lâu tiền về, hoàn tiền thế nào, có chia tiền cho tài xế được không.
3. Khi có khoá thử nghiệm, điền `ZALOPAY_APP_ID`, `ZALOPAY_KEY1`, `ZALOPAY_KEY2`. Khoá thật thì đổi thêm `ZALOPAY_BASE_URL=https://openapi.zalopay.vn`.

**Tôi làm sau đó:** thu tiền khi kết thúc chuyến, hoàn tiền, đối soát. Khi tiền đi qua GoAn, nghĩa vụ thuế và cách trả tài xế thay đổi, nên hỏi kế toán trước.

**Khuyên:** tháng đầu giữ tiền mặt và chuyển khoản thẳng cho tài xế, không mất phí cổng.

## 13. Thẻ quà và gói hội viên

Phần mềm đã có và đang tắt. Cần mục 5, 7 và 9 xong trước, vì bán thẻ là nhận tiền trước của khách.

**Bạn làm:** hỏi kế toán cách ghi doanh thu và hoá đơn khi bán thẻ, chốt chính sách hoàn tiền, rồi điền `BANK_BIN`, `BANK_ACCOUNT_NO`, `BANK_ACCOUNT_NAME`, `BANK_WEBHOOK_KEY` và đặt `RIDER_STORE_OPEN=true`. Thiếu một trong các dòng này (trừ tên chủ tài khoản) thì app vẫn không bán. Khách gõ sai mã hoặc chuyển thiếu thì khoản đó hiện ở Console, mục Công nợ tài xế. Tự mua thử một thẻ rẻ nhất trước khi báo khách.

## 14. Xác minh giấy tờ và hoá đơn VAT tự động

Làm tay vẫn chạy được ở quy mô vài chục tài xế. Chỉ nối khi làm tay thành quá tải.

- **Giấy tờ:** liên hệ VNPT eKYC hoặc FPT.IDCheck trước, rồi mới tới Trung tâm RAR của Bộ Công an. Hỏi: có xác minh **GPLX** không, giá mỗi lượt, phí tối thiểu tháng, có môi trường thử không.
- **Hoá đơn:** chọn nhà cung cấp hoá đơn điện tử mà kế toán đang dùng, hỏi có API không và giá mỗi hoá đơn.

**Gửi tôi:** tài liệu API và tài khoản thử. Khoá thì điền thẳng vào máy chủ.

## 15. Website và Partner Portal

- **Website đã có:** `/gioi-thieu`, `/xoa-tai-khoan`, `/dieu-khoan`, `/bao-mat`. Chân trang tự hiện tên công ty, mã số thuế, hotline khi điền các dòng `COMPANY_*`. Còn thiếu tên miền và HTTPS (mục 1): hai chợ ứng dụng sẽ hỏi link này.
- **Cổng cho quán, gara đã có:** Console, mục Mã QR quán, gara, bấm **Link cho quán** rồi gửi link cho chủ quán. Mức hoa hồng của từng quán sửa ở nút **Sửa**; chuyển tiền cho quán xong thì bấm **Đã chuyển tiền**.

## Bảng theo dõi

| # | Việc | Người làm bước kế tiếp | Bước kế tiếp |
|---|---|---|---|
| 1 | Tên miền, HTTPS | Bạn | Mua, trỏ `api` và `console`, gửi tên |
| 2 | Gmail | Đã bật | Thử nhận mã trên điện thoại |
| 3 | Gọi 4G | Bạn | Cổng đã thông; gọi thử hai máy tắt Wi-Fi |
| 4 | Chuyến thật | Tôi, rồi bạn | APK, rồi 10 chuyến |
| 5 | Pháp nhân, luật sư | Bạn | Hẹn một buổi |
| 6 | Bảo hiểm | Bạn | Gửi email 3 hãng |
| 7 | Giá | Đã chốt | Giữ giá cũ tới khi có 40 đơn |
| 8 | eSMS | Bạn (chờ 5) | Đăng ký Brandname |
| 9 | Ngân hàng | Bạn (chờ 1, 5) | Mở tài khoản riêng |
| 10 | Chợ ứng dụng | Bạn (chờ 5) | Xin D-U-N-S |
| 11 | Console mã QR | Xong | In sau khi có tên miền |
| 12 | ZaloPay | Bạn (chờ 5) | Đăng ký đối tác |
| 13 | Thẻ quà | Bạn (chờ 5, 7, 9) | Hỏi kế toán |
| 14 | VNeID, VAT | Để sau | |
| 15 | Website | Bạn (chờ 1, 5) | Tên miền và thông tin công ty |

## Nguồn đã tra, 27/12/2026

- [Google: 12 người thử, 14 ngày](https://support.google.com/googleplay/android-developer/answer/14151465)
- [Apple: số D-U-N-S](https://developer.apple.com/support/D-U-N-S/) · [Apple: đăng ký](https://developer.apple.com/programs/enroll/)
- [eSMS: lấy ApiKey](https://developers.esms.vn/readme/lay-thong-tin-apikey-va-secretkey) · [Hồ sơ Brandname](https://advertisingvietnam.com/article/doanh-nghiep-can-biet-checklist-ho-so-dang-ky-sms-brandname-va-zalo-zbs)
- [SePay: webhook](https://developer.sepay.vn/en/sepay-webhooks/tao-webhook) · [SePay: bảng giá](https://sepay.vn/bang-gia.html)
- [ZaloPay: cổng thanh toán](https://docs.zalopay.vn/docs/guides/payment-acceptance/payment-gateway/intro) · [ZaloPay Merchant: hồ sơ](https://fptshop.com.vn/tin-tuc/danh-gia/zalopay-merchant-200893)
- [Hợp đồng lái hộ qua ứng dụng](https://danchuphapluat.vn/hop-dong-dich-vu-lai-xe-ho-qua-ung-dung-tren-dien-thoai-di-dong-8475-8475.html) · [Ai bồi thường khi lái hộ gây tai nạn](https://congly.vn/chu-xe-uong-ruou-thue-nguoi-lai-ho-khi-co-tai-nan-ai-boi-thuong-470440.html)
- [Luật Thương mại điện tử 2025](https://thuvienphapluat.vn/van-ban/Thuong-mai/Luat-Thuong-mai-dien-tu-2025-so-122-2025-QH15-662035.aspx) · [Nghị định 117/2025 về thuế nền tảng số](https://luatminhkhue.vn/van-ban/nghi-dinh-117-2025-nd-cp.aspx)

Chưa tìm được số chính thức: phí và thời gian duyệt Brandname, phí ZaloPay, giá bảo hiểm lái hộ, mã ngành lái hộ. Phải hỏi trực tiếp.
