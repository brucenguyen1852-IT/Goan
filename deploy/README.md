# Triển khai staging / production

Mọi thứ trong thư mục này đã chạy được, **trừ bản thân máy chủ**. Có VPS là chạy đúng các lệnh
dưới đây, không phải nghĩ thêm gì.

## Cần chuẩn bị

| Thứ | Ghi chú |
|---|---|
| VPS Ubuntu 22.04+, tối thiểu 2 vCPU / 4GB | Docker + Docker Compose plugin |
| Tên miền trỏ A record về IP máy chủ | Caddy tự xin chứng chỉ Let's Encrypt, không cần làm gì thêm |
| Khoá age của người deploy | `make -C services/api secrets-init` trên máy đó |

## Dựng lần đầu

```bash
git clone <repo> goan && cd goan/deploy

# 1. Secret: giải mã bản đã mã hoá trong repo ra .env
cd ../services/api && make secrets-decrypt ENV=staging && cd ../../deploy

# 2. Tên miền
export GOAN_DOMAIN=staging.goan.vn

# 3. Lên
docker compose -f docker-compose.prod.yml up -d --build

# 4. Nạp danh mục quyền + tài khoản nội bộ đầu tiên
docker compose -f docker-compose.prod.yml exec api python -m scripts.seed_iam admin@goan.vn "Tên"
```

`api` tự chạy `alembic upgrade head` trước khi phục vụ, nên không có bước migrate riêng để quên.

Mỗi phòng một tài khoản (`tongdai@…`, `ketoan@…`, `nhansu@…`, `kinhdoanh@…`, `marketing@…`; Điều hành dùng tài khoản Boss). Mật khẩu và
mã QR hiện một lần, chạy lại thì bỏ qua tài khoản đã có:

```
ssh -t root@MAY_CHU docker exec -it goan-api-1 python -m scripts.seed_rooms
```

## Tên miền và địa chỉ phòng ban

Trên máy chủ đang dùng nginx làm cửa, mỗi tên phải có bản ghi A trỏ về máy chủ trước:

```bash
ssh -t root@MAY_CHU bash /opt/goan/deploy/set-domain.sh goan.dpdns.org console.goan.dpdns.org \
  tongdai.goan.dpdns.org ketoan.goan.dpdns.org nhansu.goan.dpdns.org kinhdoanh.goan.dpdns.org marketing.goan.dpdns.org
```

Tên thứ nhất là website. Mọi tên còn lại mở cùng một Console, chung chứng chỉ, và được ghi vào `CONSOLE_HOSTS` trong
`services/api/.env` để Console chuyển phòng mà không phải đăng nhập lại. Mỗi lần chạy phải gõ đủ mọi tên: tên bỏ bớt sẽ không
còn trong danh sách. Gọi hai tên như cũ vẫn chạy. Lỗi ở bước bật HTTPS hay chia địa chỉ thì script trả về cấu hình cũ.

## Kiểm chứng sau khi lên

```bash
curl https://$GOAN_DOMAIN/health     # {"status":"ok"}
curl https://$GOAN_DOMAIN/ready      # database ok, redis ok
docker compose -f docker-compose.prod.yml exec api make smoke   # 22/22
docker compose -f docker-compose.prod.yml exec api make audit   # 76/76
```

## Vì sao `beat` chạy riêng khỏi `worker`

Gộp chung rồi scale worker lên 2 là mỗi job định kỳ chạy hai lần. Với `daily_reconciliation` và
`process_escrow_refunds` thì đó là tiền thật bị chi hai lượt. Beat luôn đúng một bản.

## Sao lưu và khôi phục (P0-18)

Hai lớp, cần cả hai:

| Lớp | Cơ chế | Khôi phục về |
|---|---|---|
| Dump hằng ngày | `backup.sh` chạy trong service `backup` | Thời điểm chạy dump |
| WAL archiving | Postgres `archive_mode=on`, ghi vào volume `wal_archive` | **Bất kỳ thời điểm nào** giữa hai lần dump |

Chỉ có lớp 1 thì mọi chuyến phát sinh trong ngày là mất trắng — bảng `escrow_transactions` là
tiền của tài xế, mất nó là không chứng minh được mình còn nợ ai bao nhiêu.

`backup.sh` tự kiểm bản dump vừa tạo bằng `pg_restore --list` và chặn file quá nhỏ: một bản sao
lưu chưa từng được đọc thử thì chưa phải bản sao lưu.

### Diễn tập khôi phục — mỗi quý một lần

```bash
docker compose -f docker-compose.prod.yml exec backup \
  sh /usr/local/bin/restore.sh /backup/goan-<ngày>.dump goan_restore_test
```

Script in ra số dòng của 5 bảng quan trọng nhất. So số dư ký quỹ trong bản khôi phục với báo
cáo đối soát cùng ngày; lệch là bản sao lưu có vấn đề, và biết sớm ba tháng còn hơn biết lúc
cần dùng thật.

Bài này **đã chạy thật** trong quá trình phát triển: sao lưu rồi khôi phục sang cơ sở dữ liệu
khác, đủ 7 người dùng, 7 chuyến, 5 bút toán ký quỹ, 5 giao dịch ví và 114 dòng audit.

Mỗi sáng 8 giờ worker kiểm bản dump mới nhất, bản nền mới nhất và chỗ trống ổ đĩa (`core/watch.py`); có gì sai thì gửi email
về `ALERT_EMAIL`. Khôi phục về một thời điểm bất kỳ: xem mục PITR bên dưới.

## Cập nhật phiên bản

```bash
git pull && docker compose -f docker-compose.prod.yml up -d --build api worker beat
```

Migration chạy tự động khi `api` khởi động. Migration nào cũng phải `downgrade` được (quy ước
trong CLAUDE.md), nên quay lui là đổi lại tag rồi dựng lại.

## Quay lui khi bản mới hỏng

1. GitHub → Actions → **Deploy** → Run workflow, dán mã commit của bản chạy tốt gần nhất vào ô `ref`.
2. Bản hỏng **có thêm migration** thì phải hạ DB trước khi chạy bước 1. Mã cũ không biết migration mới nên `api` sẽ không
   khởi động được. Trên máy chủ, sao lưu rồi hạ về đúng migration của bản cũ:

```bash
cd /opt/goan/deploy
docker compose -f docker-compose.prod.yml exec -T postgres pg_dump -U goan -Fc goan > backup/truoc-khi-quay-lui.dump
docker compose -f docker-compose.prod.yml exec api alembic downgrade <mã migration của bản cũ>
```

`downgrade` xoá cột và bảng mới thêm cùng dữ liệu trong đó, nên bản dump ở trên là bắt buộc. App trên điện thoại không
quay lui theo: chạy lại workflow Mobile từ commit cũ nếu bản app cũng hỏng.

## Khôi phục theo thời điểm (PITR)

Dùng khi cần đưa dữ liệu về đúng trước lúc xảy ra sự cố (xoá nhầm, chạy nhầm lệnh).
`backup/base/<mốc>/base.tar.gz` là bản nền hằng tuần, volume `wal_archive` là nhật ký thay đổi.

1. Dừng dịch vụ ghi: `docker compose -f docker-compose.prod.yml stop api worker beat postgres`.
2. Giải nén bản nền **cũ hơn** thời điểm cần về vào một thư mục dữ liệu MỚI (đừng đè `pgdata`).
3. Tạo file rỗng `recovery.signal` trong đó và thêm vào `postgresql.auto.conf`:
   `restore_command = 'gunzip -c /wal_archive/%f.gz > %p'`,
   `recovery_target_time = '2026-12-25 21:30:00+07'`, `recovery_target_action = 'promote'`.
4. Khởi động một Postgres tạm trên thư mục đó, kiểm tra số liệu, rồi mới đổi sang dùng.

## Chép bản sao lưu ra ngoài máy chủ

Các bản sao lưu ở trên nằm **cùng máy chủ** với dữ liệu, và không có ảnh giấy tờ, biên bản xe, hai file `.env`
(trong đó có khoá giải mã số CCCD). `pull-backup.sh` gộp tất cả, mã hoá rồi chép về máy đang chạy lệnh.
**Chưa bật** (27/12/2026): chưa có khoá, chưa chạy lần nào với dữ liệu thật, chưa có lịch.

```bash
deploy/pull-backup.sh khoa     # một lần, tự đặt mật khẩu; quên mật khẩu là mất hết các bản
deploy/pull-backup.sh chep     # chép một bản, giữ 30 bản mới nhất
deploy/pull-backup.sh mo ~/GoAn-sao-luu/goan-<ngày>.tgz.enc /tmp/xem-thu
```

Đổi nơi cất bằng `GOAN_BACKUP_DEST`, ví dụ thư mục đồng bộ của một dịch vụ đám mây: file đã mã hoá trước khi ghi.
Bản dump mới nhất quá 36 giờ thì lệnh báo lỗi, vì lúc đó sao lưu hằng ngày trên máy chủ đã ngừng.
Bung ra rồi thì khôi phục cơ sở dữ liệu bằng `restore.sh` như trên.

## Đăng nhập bằng Gmail

GoAn gửi mã 6 số từ một hộp thư Gmail. Bật xác minh 2 bước cho hộp thư đó, tạo **mật khẩu ứng dụng**
(không phải mật khẩu Gmail), rồi thêm vào `services/api/.env` trên máy chủ:

```
SMTP_USER=hop-thu-cua-goan@gmail.com
SMTP_PASSWORD=mat-khau-ung-dung-16-ky-tu
```

Khởi động lại `api`. Trống hai biến này thì hai app tự ẩn nút Gmail. Gmail miễn phí giới hạn khoảng 500 thư
một ngày nên `EMAIL_MAX_PER_DAY` đặt 450.

## Nối trang Facebook

Nối xong thì Console tự đăng bài đúng giờ hẹn và lấy lượt xem, lượt thích về. Chưa nối thì vẫn soạn, chép và đăng tay được.
Làm bằng tài khoản Facebook đang là quản trị viên của trang.

1. Mở `developers.facebook.com`, đăng ký nhà phát triển, bấm **Tạo ứng dụng**, chọn việc cần làm là quản lý mọi thứ trên Trang.
2. Trong **Cài đặt ứng dụng, Thông tin cơ bản**: thêm biểu tượng (`apps/rider-app/assets/icon.png`), địa chỉ chính sách quyền riêng tư
   `https://<website>/bao-mat`, địa chỉ hướng dẫn xoá dữ liệu `https://<website>/xoa-tai-khoan`. Chép **App ID** và **App Secret**.
3. Chuyển ứng dụng sang **Hoạt động (Live)**. Còn ở chế độ phát triển thì bài đăng lên chỉ người có vai trò trong ứng dụng thấy.
4. Mở **Công cụ, Trình khám phá API Đồ thị**, chọn đúng ứng dụng, thêm các quyền `pages_show_list`, `pages_manage_posts`,
   `pages_read_engagement`, `pages_manage_metadata`, `read_insights`, bấm **Tạo mã truy cập** và cho phép ở đúng trang GoAn.
5. Chạy lệnh dưới trên máy chủ rồi dán ba thứ vào. Mã ở bước 4 chỉ sống khoảng một giờ nên làm liền tay.

```
ssh -t root@MAY_CHU bash /opt/goan/deploy/set-facebook.sh
```

App Secret chỉ dùng để đổi khoá, không lưu lại. Khoá của trang nằm trong DB, đã mã hoá, không hiện ở Console.
Đổi mật khẩu Facebook hoặc mất quyền quản trị trang thì khoá chết; mục Kênh báo và bài hẹn chuyển sang đăng tay cho tới khi chạy lại lệnh.

Đăng một bài thử, rồi xem trang bằng tài khoản **không** có vai trò gì trong ứng dụng. Không thấy bài thì ứng dụng chưa ở chế độ Live,
hoặc Meta đòi duyệt quyền `pages_manage_posts` cho ứng dụng này; khi đó cứ đăng tay cho tới khi duyệt xong.

## Hoá đơn điện tử (S-Invoice của Viettel)

Nối xong thì Kế toán xuất hoá đơn ngay ở Console. Hoá đơn gửi đi là hoá đơn thật, không huỷ được, chỉ điều chỉnh hoặc thay thế.

1. Mua gói S-Invoice, đăng ký sử dụng hoá đơn với cơ quan thuế và lập mẫu, ký hiệu trên trang của Viettel. Cách tính thuế GTGT theo
   tỷ lệ dùng hoá đơn bán hàng (mẫu số 2), theo khấu trừ dùng hoá đơn GTGT (mẫu số 1).
2. Xin Viettel tài khoản gọi API và mở địa chỉ IP của máy chủ này. IP chưa mở thì đăng nhập bị từ chối dù đúng mật khẩu.
3. Chữ ký số phải là loại ký trên máy chủ (HSM hoặc ký từ xa đã gắn vào S-Invoice). USB token cắm ở máy kế toán không ký được từ máy chủ.
4. Ở Console, xác nhận cách tính thuế của năm nay, rồi chạy lệnh dưới. Lệnh chỉ đăng nhập và xem mẫu, không lập hoá đơn nào.

```
ssh -t root@MAY_CHU bash /opt/goan/deploy/set-einvoice.sh
```

Gửi mà mất mạng, hoặc S-Invoice đã nhận nhưng chưa trả số, thì hoá đơn ghi **chưa rõ**: bấm Kiểm tra, đừng lập cái khác. S-Invoice thường
cấp số sau 30 tới 90 giây. Hỏi mà không thấy trong 15 phút từ lúc gửi xong thì Console mới cho gửi lại y nguyên hoặc xoá. Hỏi mãi không ra thì Boss mở
trang S-Invoice xem tận nơi rồi chốt tay ở Console: có hoá đơn thì ghi số, không có thì phải đủ 15 phút từ lúc gửi, kèm lý do. Gõ nhầm số thì Boss mở Chi tiết, bấm Sửa số đã gõ tay.

**Hoá đơn thật đầu tiên phải mở PDF so từng dòng**: tên, mã số thuế, đơn giá, thuế, tổng tiền. Hoá đơn bán hàng theo cách trực tiếp
(mẫu số 2, gửi `taxPercentage` là -2) chưa thử được với máy chủ thật của Viettel. Hoá đơn điều chỉnh, thay thế đầu tiên cũng vậy.

Sang năm mới ký hiệu đổi theo năm (C27… thành C28…) thì chạy lại lệnh. Tắt: đặt `EINVOICE_PROVIDER=off` rồi khởi động lại `api`.

## Chịu tải

Mỗi điện thoại mở app giữ một kết nối, qua nginx thành hai. nginx mặc định cho 768 nên khoảng 300 tới 350 máy là hết chỗ, và các website khác trên cùng máy chủ
cũng bị từ chối. Trước khi mở cho đông người, sửa `/etc/nginx/nginx.conf` rồi `nginx -t && systemctl reload nginx`:

```
worker_rlimit_nofile 16384;
events { worker_connections 8192; }
```

Đổi số tiến trình API: đặt `GOAN_API_WORKERS=4` trong `deploy/.env` (các lần triển khai sau giữ nguyên). Mỗi tiến trình tốn khoảng 400 MB bộ nhớ và
tối đa `DB_POOL_SIZE` (15) kết nối Postgres; tổng phải dưới 100. Máy 2 nhân 2 GB thì giữ 2 tiến trình.

## Cuộc gọi trong app (coturn)

Tiếng và hình (gọi video từ Console tới app tài xế) đi thẳng giữa hai máy; khi nhà mạng chặn nối thẳng (thường gặp ở 4G) thì đi vòng qua
`turn`. `server-setup.sh` tự sinh `TURN_SECRET`, viết `deploy/turnserver.conf` và bật dịch vụ này.

Cần mở ở **tường lửa của nhà cung cấp máy chủ** (script chỉ lo được `ufw`): `3478` UDP và TCP,
`49160-49300` UDP. Chưa mở thì cuộc gọi qua Wi-Fi vẫn chạy, qua 4G có thể đổ chuông mà không nghe được.

Kiểm tra: `docker compose -f docker-compose.prod.yml --profile turn ps turn`, rồi gọi thử giữa hai máy
đều tắt Wi-Fi.
