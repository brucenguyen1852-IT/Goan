# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

GoAn — nền tảng lái hộ (marketplace 2 phía: khách có xe, tài xế lái hộ về nhà). Monorepo
pnpm + turbo: **một** backend duy nhất phục vụ mọi frontend. Website (`domains/site`) và cổng quán, gara (`partners/portal.py`) là trang HTML do backend trả.

| Thư mục | Vai trò |
|---|---|
| `services/api` | Backend FastAPI — **nguồn sự thật** của toàn hệ thống |
| `apps/rider-app` · `apps/driver-app` | App khách và app tài xế (Expo + expo-router) |
| `apps/ops-console` | Console vận hành nội bộ (React + Vite, đăng nhập 2FA, RBAC) |
| `packages/api-client` | Client TS sinh từ OpenAPI — contract giữa backend và mọi frontend |
| `packages/mobile` | Phần chung của hai app Expo: gọi API, phiên, i18n, sáng/tối, bản đồ, UI |
| `packages/realtime-client` | Client WebSocket dùng chung (nối lại lùi dần, xếp hàng khi đứt, chờ ack) |
| `packages/ui` | Thành phần web dùng chung + Storybook |
| `deploy/` | Docker Compose production, Caddy, sao lưu/khôi phục (đọc `deploy/README.md`) |
| `docs/` | PRD: kiến trúc, luồng thanh toán, phân định hệ thống + `docs/QA/`. Hiện trạng và quyết định đã chốt mới nhất: `docs/GoAn_Hien_Trang_2026-12-14.md`; kế hoạch chạy ít vốn: `docs/GoAn_Ke_Hoach_Khoi_Nghiep_It_Von_2026-12-26.md`; phòng ban và nhịp làm việc: `docs/GoAn_So_Do_Cong_Ty_2026-12-29.md` |

## Lệnh

Backend chạy trong `services/api` với venv đã kích hoạt (`source .venv/bin/activate`).

| Việc | Lệnh |
|---|---|
| Cổng chất lượng trước mỗi commit | `make -C services/api check` (ruff + mypy + quét secret) |
| Sửa lint tự động | `make -C services/api fmt` |
| Dev server | `make -C services/api dev` → http://localhost:8000/docs |
| Migration | `alembic upgrade head` · `alembic check` (model lệch migration là đỏ) |
| Sinh lại contract API | `make -C services/api openapi` rồi `pnpm --filter @goan/api-client generate` (gộp: `pnpm api:client`) |
| Smoke E2E (server thật) | `make -C services/api smoke` — 33 bước, một luồng nghiệp vụ |
| Nối chuyến, đăng kiểm, thưởng mã | `make -C services/api chain` — cần server đang chạy; chia phần: `python -m scripts.chain_e2e moi tron bo dua` |
| Tài xế gửi hồ sơ, hẹn văn phòng | `make -C services/api signup` — cần server đang chạy và đã chạy `scripts.seed_iam` một lần |
| Marketing: đo kênh, đăng bài, gửi khách | `make -C services/api marketing` — cần server đang chạy, dùng Facebook giả trên máy |
| Bản đồ trực tiếp, đổi tài xế, chuyển phòng | `make -C services/api fleet` — cần server chạy với `CONSOLE_HOSTS=a.goan.test,b.goan.test`, tự mở tiến trình thứ hai |
| Sổ kế toán: quỹ, công nợ, khoá sổ, đề xuất | `make -C services/api books` — cần Postgres, tự dựng cơ sở dữ liệu và máy chủ riêng rồi xoá |
| Chấm công, bảo hiểm, thuế, phiếu lương | `make -C services/api payroll` — cần Postgres, máy chủ riêng có đồng hồ chỉnh được |
| Thuê theo giờ, sạc qua đêm | `make -C services/api hourly` — cần server đang chạy |
| Gói tiệc: ngân sách, đặt cùng lúc, hoàn tiền | `make -C services/api party` — cần Postgres, tự dựng và tự dọn |
| Thẻ chuyến trên màn hình khoá | `make -C services/api livecard` — tự mở hai tiến trình API, FCM và Expo giả |
| Hộp thông báo của khách | `make -C services/api inbox` — cần Postgres |
| Nói một câu để đặt | `make -C services/api say` — cần server đang chạy |
| Hoá đơn điện tử với S-Invoice giả | `make -C services/api invoices` — cần Postgres, tự dựng và tự dọn |
| Rà soát ngang API | `make -C services/api audit` — mọi endpoint, mọi vai trò, cả trường hợp phải bị từ chối |
| Frontend | `pnpm build` · `pnpm typecheck` (turbo, từ thư mục gốc). `src/generated/` không commit nên clone mới phải chạy `pnpm --filter @goan/api-client generate` trước |
| Một app | `pnpm --filter @goan/ops-console dev` (tương tự `rider-app`, `driver-app`) |
| Secret (SOPS + age) | `make -C services/api secrets-edit ENV=staging` · `secrets-decrypt` ghi ra `.env` |

Dev nhanh không cần Postgres: đặt `DATABASE_URL=sqlite+aiosqlite:///./goan_dev.db` trong `.env`,
`redis-server --daemonize yes`, rồi `python -m scripts.init_db && python -m scripts.seed`.
Tài khoản khách + tài xế đã kích hoạt để thử trọn vòng: `python -m scripts.seed_test_accounts`;
tài khoản Console: `python -m scripts.seed_iam email@goan.vn "Tên"` (in mật khẩu và URI TOTP đúng
một lần). `init_db` không thêm cột vào bảng đã có, và `scripts/upgrade_dev_db.py` chỉ biết vài cột
liệt kê tay trong `NEW_COLUMNS`: SQLite dev cũ báo thiếu cột thì thêm vào đó hoặc dựng lại DB.
`smoke`/`audit` cần server đang chạy ở cửa sổ khác; `audit` cần thêm
`python -m scripts.create_admin 0900000000 "Quản trị viên"` lần đầu. Tài xế mẫu chưa ký hợp đồng nên server chạy thử phải đặt `DRIVER_CONTRACT_REQUIRED=false`.
`pnpm lint` hiện không phải cổng chất lượng: CI không chạy, repo chưa có cấu hình ESLint.

## Kiến trúc

**Vertical slice theo domain.** `app/domains/<tên>/` gồm `router.py` (HTTP) → `service.py`
(nghiệp vụ) → `models.py` (ORM) + `schemas.py` (Pydantic). Router không chứa logic; service
không biết HTTP. Domain hiện có: `auth`, `users`, `pricing`, `trips`, `matching`, `fraud`,
`escrow`, `payments`, `partners`, `notifications`, `audit`, `iam`, `approvals`, `ops`,
`chat`, `support`, `safety` (biên bản xe, SOS, link theo dõi), `onboarding`, `contracts`,
`promotions`, `incentives`, `places` (địa chỉ đã lưu), `geo` (tìm địa chỉ), `calls` (gọi trong app), `weather`, `loyalty` (hạng, thẻ quà,
hội viên của khách), `parties` (gói tiệc), `wallets` (liên kết ZaloPay), `company` (việc phòng ban, thu chi, lương, giấy tờ, tệp PDF, chào mời, marketing).

**Bề mặt API chia theo đối tượng**: `/api/v1/{rider,driver,ops,partner,public}/...`, dựng tự động
từ bảng `AUDIENCES` (tên hàm handler → nhóm) trong `app/api/__init__.py`; đường dẫn không tiền tố
vẫn chạy nhưng đã `deprecated`. Endpoint mới của khách/tài xế phải khai trong `AUDIENCES`; router
mới phải thêm vào **hai** chỗ: danh sách `api` và danh sách `build_audience_routers` trong
`app/main.py`. Router
Console (`/ops/...`) chỉ cần danh sách `api`.

**Thứ tự middleware trong `app/main.py` là ràng buộc, không phải sở thích.** Starlette chạy
ngược thứ tự `add_middleware`, nên chuỗi thực thi là
`Metrics → RequestId → RateLimit → Idempotency → Audit → router`. Đổi thứ tự add sẽ làm audit log mất
status code cuối hoặc rate-limit log mất `request_id`.

**Khử trùng request là hạ tầng, không phải việc của endpoint.** `core/idempotency.py` chặn ở
middleware theo danh sách `PROTECTED_SUFFIXES` / `PROTECTED_EXACT`. Thêm endpoint tạo tiền
hoặc bản ghi không hoàn tác được thì **phải** thêm vào danh sách đó, không tự viết lại cơ chế.
Khai bằng đường dẫn gốc (`/api/v1/trips`): `canonical_path()` đã quy bản có tiền tố nhóm
(`/api/v1/rider/trips`) về đó trước khi so.

**Mọi con số nghiệp vụ nằm ở `app/config.py`** (take-rate, tỷ lệ ký quỹ, ngưỡng gian lận,
phụ thu) và `app/domains/pricing/constants.py` (biểu giá mặc định). Không hardcode rải rác. Bảng giá
hai phần do Console xuất bản nằm ở DB (`pricing/tables.py`); sửa giá cần quyền `pricing:rule:write`
**và** có tên trong `pricing_editors`.

**Tiền luôn là `Decimal`, đi qua `core/money.vnd()`** (ROUND_HALF_UP về đồng nguyên). Không
dùng `float` ở bất kỳ đâu chạm tiền. Ra JSON, `Decimal` thành
**chuỗi**; frontend hiển thị bằng `formatVnd()`, không ép về `number`. Tổng cước khách trả và số giảm theo %
làm tròn tới `FARE_ROUND_TO` (nghìn đồng) trong `calculate_fare`; phần lẻ ghi ở `FareBreakdown.rounding`.

**Tiền đang chạy theo `PAYMENT_MODE=cash_to_driver`**: khách trả thẳng tài xế, ví tài xế ghi
`cash_collected` (trừ) và `trip_payout` (cộng), số âm là hoa hồng còn nợ GoAn; nợ quá
`DRIVER_CASH_DEBT_LIMIT` thì không bật nhận chuyến được. Nộp nợ qua VietQR, webhook ngân hàng tự
khớp (`payments/bank.py`). Nhánh `in_app` chờ cổng thanh toán thật. Khách chọn tiền mặt hay chuyển khoản lúc đặt (`trips.pay_with`): chỉ quyết định app hiện gì trước, không đổi cách ghi ví. Đụng tới chốt cước, huỷ chuyến
hay ví thì phải xét cả hai nhánh.

**Mức chia chốt theo từng chuyến.** Tài xế hưởng `DRIVER_FARE_SHARE`, nền tảng giữ phần còn lại (không có tỉ lệ thứ hai). Mức lúc đặt
lưu ở `trips.driver_share_rate`; mọi chỗ tính lại cước phải truyền số này và lấy biểu giá qua `pricing_service.rule_for_trip()`. Đổi mức chia thì tăng
`DRIVER_CONTRACT_VERSION` (tài xế phải ký lại).

**Đưa xe đi việc (`trips/errands.py`) là một chuyến có `service="errand"`**: điểm trả trùng điểm đón, chặng giữa ở `stop_*`, tính tiền theo quãng
đường đã báo chứ không theo GPS. Chỗ nào hiện "điểm đến" phải xét trường hợp này; hai app dùng `packages/mobile/src/errand.ts`.

**Thuê theo giờ (`trips/hourly.py`) là chuyến `service="hourly"`**: giá theo gói chốt lúc đặt ở `hourly_tariff`, không tính km; giờ chạy theo máy chủ, dừng ở `payment-due`. Đang thuê thì không mời nối chuyến, không báo mất tín hiệu.
App tài xế phải gửi `/matching/offers?hourly=true` mới được mời, được gán chuyến thuê giờ và sạc qua đêm (khoá Redis `hourly_ready`, 24 giờ; app hỏi mà không gửi là mất ngay). Phiếu theo dõi tiền trả trước mở với `follow_up=True`, không dùng `by_system` vì cờ đó nghĩa là ví đã trừ. Số tạm tính của gói giờ ở `packages/mobile/src/hire.ts`, `make hourly` chạy đúng hàm đó.

**Sạc qua đêm là errand có `errand_overnight`**: tài xế xác nhận đã nhận tiền (`prepaid_at`) rồi mới bắt đầu được, trả xe phải có 2 ảnh, huỷ sau khi trả tiền thì tự mở ticket. `key_spot` chỉ tài xế của chuyến thấy, không đưa vào push. Đổi phần này thì chạy `make hourly`.

**Nói để đặt** (`geo/say.py`, `apps/rider-app/src/Say.tsx`): luật viết tay, không gọi AI. Không chắc thì trả `unknown` hoặc `at_sure=false`, không đoán. Còn sót chữ chỉ giờ mà chưa hiểu thì `at_sure=false`; ngày âm lịch không bao giờ tự đổi. Quay về các thẻ là `newTrip()` xoá giờ hẹn và điểm đón đã nói. App chỉ điền sẵn, không bao giờ tự đặt; địa chỉ khách nói luôn qua `/search`. Câu khách nói không được vào log: đổi đường dẫn thì sửa `SKIP_PATHS`.
`HELD_BACK` trong `say_cases.py` là bộ đo, đừng sửa luật theo nó. Nhận giọng nói là thư viện native (`expo-speech-recognition`), APK cũ thì mở ô gõ chữ.

**Thẻ quà và gói hội viên là voucher, không phải ví.** Đơn (`rider_orders`) trả bằng chuyển khoản nội dung `GOAN MH…`,
webhook ngân hàng khớp rồi mới sinh mã. Bán hàng tắt tới khi đặt `RIDER_STORE_OPEN=true` và có tài khoản ngân hàng. ZaloPay
mới chỉ **liên kết** ví (cần `ZALOPAY_*`), chưa thu cước chuyến qua ví; trạng thái liên kết chỉ tin khi hỏi thẳng ZaloPay.

**Gói tiệc** (`domains/parties`) là voucher loại `party` có `budget`: giữ tiền lúc đặt, trừ số thật lúc chốt, trả lại khi huỷ hay không tìm thấy tài xế, luôn dưới khoá dòng `promotions`. Chưa nhận tiền thì không có mã. Tiền vào là `order_in`, hoàn là `order_refund`, chỉ kế toán ghi.
Mã tiệc chỉ dùng cho chuyến lái xe về, không dùng cho thuê theo giờ hay đưa xe đi việc. Khách dự tiệc không bao giờ thấy ngân sách. Tiền giảm của mã trả trước (gói tiệc, thẻ quà) không phải tiền GoAn bỏ ra: báo cáo nào cộng giảm giá phải dùng `loyalty.given_away()`. Khách có tối đa `PARTY_UNPAID_MAX` gói chưa trả; quá hạn chưa trả là `expired`. Đổi phần này thì chạy `make party` và `make books`.

**Thẻ chuyến trên màn hình khoá** (`trips/live_card.py`, `apps/rider-app/modules/trip-card`): số phút do máy chủ tính, app và thẻ dùng chung `eta_minutes`. Chuyến giữ chỗ chỉ có câu trung tính, không bao giờ có vị trí hay số phút. Thẻ không ghi tên, địa chỉ, biển số, số điện thoại.
Loại chuyến mới phải thêm vào `_scene()`. Máy khai `card` lúc đăng ký thông báo: `live` tự vẽ thẻ, `replace` thay tin cũ, trống là app cũ. Live Activity trên iPhone tắt tới khi có `APNS_*`. Đổi phần này thì chạy `make livecard`.

**Tài xế nhận chuyển khoản qua VietQR** (`payments/banks.py`, `driver_bank.py`): mã tự dựng, tiền đi thẳng từ khách tới tài xế, chỉ mở 12 giờ
sau chuyến. Rút tiền ví mở ticket cho kế toán chuyển tay. Mã QR tài xế đưa quán, gara là `Partner` có `created_by_driver_id`
(`partners/driver_points.py`, trang công khai `/t/q/{token}`); người tạo mã được mời trước một đợt.

**Kéo khách, quán đi riêng** (`fraud/private_deals.py`): chỉ bắt chỗ có dấu (tin nhắn của tài xế, chuyến huỷ sau khi gặp mà tài xế vẫn tới điểm đến,
khách hay quán báo), luôn vào hàng chờ người xem. Đã xác nhận thì mất quyền mời trước và thưởng của mã trong `PRIVATE_DEAL_SIDELINE_DAYS`. Giữ khách ở lại app
bằng "Gọi lại" (`trips.preferred_driver_id`, app gửi `rebook_trip_id`) và thưởng người đưa mã (`DRIVER_POINT_BONUS_RATE`, 3% cước, không bao giờ vượt phần GoAn còn giữ sau khuyến mãi, bảo hiểm và hoa hồng quán; đặt 0 là tắt).

**Đăng nhập Gmail là mã 6 số qua email** (`auth/email_login.py`), không phải OAuth. `User.login_email` đã xác nhận bằng mã, khác `User.email`
tự gõ. Trang chào có nút Đăng ký và Đăng nhập, cùng đi qua `AuthFlow` (`packages/mobile/src/Auth.tsx`). Đăng ký
bằng Gmail: mã Gmail đúng thì máy chủ trả `signup_required` kèm vé (`details.ticket`, 30 phút), rồi `/auth/email/signup` đòi tên, số điện thoại và mã của số đó. Đăng ký bằng số: mã rồi tên, Gmail
liên kết sau. Đã có tài khoản ở app bên kia thì `details.known_name` cho app chào tên và mời thành GOANer; chỉ trả sau khi mã đúng. `/auth/methods` trả `sms=false` khi chưa gửi SMS thật: mã
của số nằm ở Console, app phải nói rõ. Mã tới số điện thoại đi theo `SMS_PROVIDER`: `zalo` (`integrations/zalo.py`, có đủ `SMS_*` của eSMS thì SMS là dự phòng), `esms` hoặc `log`;
refresh token Zalo chỉ dùng một lần nên khoá sống ở bảng `zalo_credentials`, không ở `.env`, và không dùng chung App ID với hệ thống khác. Bật bằng `deploy/set-zalo.sh`, `deploy/set-sms.sh`. Một số điện thoại có thể đứng tên một tài khoản khách và
một tài khoản tài xế (`uq_users_phone_role`), nên tra theo số phải kèm vai trò; ghép chuyến loại tài xế trùng số với khách. Tài khoản Gmail cũ (trước 28/12/2026) có thể còn `phone_verified=False`: chưa xác minh thì không đăng nhập bằng số ấy được.

**Kích hoạt tài xế cần chân dung tại văn phòng và VNeID** (`onboarding/service.py`, `missing_steps()`). VNeID đang là **đối chiếu tay**: nhân viên
quét mã định danh bằng VNeID của mình rồi gõ lại thông tin, máy chủ so với hồ sơ. Chưa nối API nào của Bộ Công an (cần hợp đồng), nên đừng ghi
"xác thực tự động" ở giao diện. Hồ sơ có hai nguồn giấy tờ (`docs_source`): `photo` chụp bản gốc, `vneid` là ảnh màn hình tài xế tự lấy từ VNeID, vẫn chưa phải bằng
chứng. Tài xế chưa duyệt bị giữ ở `/onboarding` ngay khi mở app (`(tabs)/_layout.tsx`, `src/gate.ts` nhớ lần cuối để mất mạng cũng không lọt vào trang nhận chuyến). Ảnh văn phòng là ảnh gốc cho selfie mỗi ca, tài xế đã kích hoạt không tự thay được.

**App tài xế tự đọc CCCD và bằng lái ngay trên máy** (`apps/driver-app/src/cards.ts`, khung chụp `DocCamera.tsx`): mã QR trên CCCD trước, không có thì đọc chữ bằng
module riêng `modules/card-text` (ML Kit trên Android, Vision trên iOS). Ảnh giấy tờ không được gửi cho bên thứ ba để đọc. APK cũ và Expo Go không có module thì chỉ đọc được QR, phần còn lại tài xế gõ. Đọc
được chữ không có nghĩa là giấy tờ thật: máy chủ chỉ so chéo (`warnings()` ở `onboarding/service.py`) để nhân viên xem kỹ, không tự từ chối ai, trừ bằng lái đã hết hạn. Nhân viên hẹn thẳng lên văn phòng từ hồ sơ mới, gọi video là
việc tuỳ chọn. Đổi cách đọc thẻ thì phải dựng APK mới; đổi luồng hồ sơ thì chạy `make signup`.

**Selfie trong ca so khuôn mặt trên chính máy chủ** (`fraud/selfie.py`, `integrations/face.py`): model chạy ở tiến trình con để trả lại RAM.
Chỉ gọi khi tài xế rảnh, không bao giờ giữa chuyến. Ba lần không khớp thì tạm dừng nhận chuyến chờ người xem, máy không tự khoá ai.
Mỗi lượt là hai ảnh: nhìn thẳng rồi quay đầu theo hướng máy chủ chọn (`/drivers/me/selfie-challenge`, dùng một lần), kèm mô hình phân biệt ảnh chụp lại (`FACE_LIVE_THRESHOLD`).
Không khớp mặt mới tạm dừng; nghi ảnh chụp lại hay quay ngược hướng thì chỉ vào hàng chờ. Số đo để chọn ngưỡng ở `integrations/face_models/README.md`.
Vì vậy **không bao giờ đưa ảnh chân dung gốc cho khách**: thẻ tài xế dùng ảnh nhỏ cắt riêng (`onboarding.public_photo_url`), chỉ khi tài xế đã ký bản hợp đồng hiện hành.

**Xoá tài khoản là gỡ danh tính, không xoá dòng** (`users/erasure.py`): bảng mới chứa thông tin nhận ra được người thì phải thêm vào `erase()`.
Trang `/xoa-tai-khoan` và app chỉ mở ticket tiêu đề "Yêu cầu xoá tài khoản"; Console nhận ra ticket bằng đúng tiêu đề đó.
Trang công khai mới ngoài `/t/` phải thêm đường dẫn vào `deploy/Caddyfile`, không thì địa chỉ không phải website trả về Console.

**Website và Console ở hai tên miền, chung một máy chủ.** `goan.dpdns.org` là website (`domains/site`, ảnh ở `app/static/site`), link gửi khách và API của hai app;
`console.goan.dpdns.org` là Console. Caddy chia theo `GOAN_WEB_HOST`, `/api/v1/ops/*` đóng ở tên miền website. Bật hoặc đổi bằng
`deploy/set-domain.sh <website> <console> [tên các phòng…]`; chưa chạy lệnh này thì mọi địa chỉ vẫn mở Console như trước. Chạy lại phải gõ đủ mọi tên.
Ảnh thật trên trang khai ở `PHOTOS` trong `parts.py` (nguồn và giấy phép từng ảnh ở `docs/brand/nguon/anh-website.md`), trang nào dùng ảnh thì gọi `credit()` để ghi tên người chụp; ảnh người chỉ là minh hoạ, đừng viết như thể đó là tài xế GoAn. Logo `logo.svg` ghép từ `docs/brand`, chữ là Be Vietnam Pro cắt gọn (`chu-*.woff2`). Các tệp `canh-*`, `hinh-*`, `nunito-*` cùng thư mục là của công cụ vẽ ảnh ở Console (`marketing/draw.ts`), website không dùng nhưng đừng xoá.
Trang ghép từ `parts.py`, các dịch vụ khai ở `services.py`, JS là file tĩnh (`app/static/site/*.js`, CSP chỉ cho `'self'`). Ô xem giá dùng `/public/site/places` (không cần đăng nhập, có giới hạn riêng)
và `/rider/pricing/*`; mọi con số trên trang lấy từ cấu hình hoặc bảng giá đang chạy, đừng gõ tay. Phiếu quán, gara lưu vào Đang chào mời ở Console và báo qua email. Bản đồ ở ô xem giá (`ban-do.js`) dùng MapLibre để sẵn ở `static/site/maplibre`; kiểu bản đồ `ban-do.json`
xuất từ `packages/mobile/src/mapBase.ts` bản sáng, đổi bên đó thì xuất lại. Trang nào cần bản đồ mới được nới CSP (`MAP_SCRIPT` ở `layout.py`).

**Console là một bản, sáu phòng** (`apps/ops-console/src/rooms.tsx`: Điều hành, Tổng đài, Kế toán, Nhân sự, Kinh doanh, Marketing). Trang nhìn chữ đầu của tên miền để biết phòng, chưa có tên miền thì đổi phòng ngay trong trang và nhớ
theo từng mục lịch sử (`history.state.room`). Phòng chỉ đổi giao diện và menu, không mở thêm quyền: trang mới phải khai trong `rooms.tsx` kèm quyền, đúng với `require_permission` ở máy chủ. Danh sách tên miền là `CONSOLE_HOSTS` (không kèm cổng). Sang phòng khác tên miền
đi bằng mã một lần 30 giây (`/ops/auth/handoff`, `/redeem`): xin mã phải có refresh token còn dùng được, đổi mã phải đúng tên miền, hai phòng chung một họ token nên đăng xuất một nơi là hết cả.
Mã nằm sau dấu `#` để không vào log. Không chia sẻ cookie với website.

**Khung Console** (`App.tsx`, `components/Head.tsx`, `index.css`): cột trái có logo lớn, tên phòng, menu theo nhóm khai ở `rooms.tsx`; đổi phòng nằm trong bảng tài khoản ở góc dưới trái. Mỗi trang đặt dòng tóm tắt và nút bằng `<Head note>`, tối đa một nút `primary`, đứng cuối;
nội dung nằm trong `Card`, bộ lọc ở hàng `.tools` đầu thẻ, giải thích ngắn ở `.foot`, chỗ trống dùng `Empty` kèm việc nên làm tiếp. `Table` của `@goan/ui` tự xếp thành thẻ dưới 700 điểm, nhãn từng ô lấy từ `head`; cột chỉ có nút thì để tên trống. Đường API mới ghi dữ liệu thì thêm tên tiếng Việt vào `WHAT` ở `AuditPage.tsx`.

**Bản đồ trực tiếp ở Tổng đài** (`src/live/`, `ops/live.py`, `ops/fleet.py`, `websocket/ops_fleet.py`): MapLibre dùng chung với website, đã bỏ Leaflet. Cả hai đường GPS vào (`update_location`, `record_gps_ping`) đều gọi `live.push_fix()`, qua Redis `ops:fleet` tới mọi tiến trình; ảnh chụp cả đội
gửi lại mỗi `OPS_FLEET_PUSH_SECONDS`. `position_at` là giờ của điểm GPS, `signal_at` là lần cuối nghe thấy máy. Quá `OPS_FLEET_SIGNAL_LOST_SECONDS` mới coi là mất tín hiệu, và không bao giờ khi `trip.parked` (đang chờ khách hoặc chờ xong việc) vì app nền trên Android im khi xe đứng yên.
Tài xế rời ca, bị khoá hay xoá tài khoản thì phải gọi `live.forget()`. App gửi `sent_at` cùng `recorded_at` để máy chủ bù đồng hồ lệch, đừng so thẳng giờ trên máy với giờ máy chủ. Nút Đổi tài xế (`release_by_ops`) chỉ dùng trước khi tài xế tới điểm đón và không tính là tài xế huỷ.

**Tiền về không tự khớp nằm ở Console, mục Công nợ tài xế** (`/ops/finance/loose-transfers`): gắn lại đúng mã hoặc ghi đã trả khách.

**Tín hiệu gian lận không tự phạt.** Toạ độ và thời gian do app gửi là dữ liệu không đáng tin, phải
đối chiếu với dấu vết máy chủ; nghi ngờ thì vào `FraudReviewQueue` chờ người xác nhận, trong lúc đó
giữ thưởng/rút tiền (`fraud/guards.py`).

**Vòng đời chuyến là bảng transition** (`domains/trips/state_machine.py`), không phải if-else.
Ràng buộc chống đơn ma: `in_progress` chỉ đến được từ `qr_verified`. Thêm trạng thái thì sửa
bảng, và kiểm lại `SETTLED_TRIP_STATUSES` / `TERMINAL_TRIP_STATUSES` trong `core/constants.py`
— đã từng có lỗi thật: thêm `rated` làm chuyến được đánh giá biến mất khỏi báo cáo đối soát.

**Tới nơi thì thu tiền rồi mới kết thúc.** Tài xế bấm "Đã tới nơi" (`POST /trips/{id}/payment-due`), máy chủ chốt quãng đường và số tiền vào `trips.settlement`; `amount_due`
hiện ở cả hai app và `complete` tính đúng số đó. Tài xế xác nhận đã thu rồi vuốt `SwipeBar`. "Chưa tới, chạy tiếp" là `DELETE` cùng đường dẫn. Ảnh xe chỉ bắt buộc lúc nhận xe, lúc trả thì không.

**Chuyến không được kẹt giữa đường.** Kết thúc cách điểm đến quá `TRIP_COMPLETE_RADIUS_M` trả lỗi `far_from_dropoff`; app hỏi lý do rồi
gửi lại kèm `far_reason`, chuyến vào hàng chờ xem lại. Mã QR lúc đón lấy từ `GET /driver/trips/{id}/meet-code`, không tin mã nhớ trên máy. Mỗi mã chỉ dùng cho một chuyến, quét đúng là bỏ.
Thứ tự lúc đón: tới nơi, xác nhận mã (khách quét, hoặc tài xế nhập mã 4 số của chuyến đặt hộ), chụp ảnh xe, thu tiền nếu là sạc qua đêm. Giờ xác nhận nằm ở `trips.qr_verified_at` trong lúc chuyến vẫn là `driver_arriving`, phí chờ dừng ở đó; bước sau phải gọi `assert_met()`. Đủ mọi bước thì `start_when_ready()` tự cho chuyến chạy, giờ thuê tính từ `started_at`, còn quãng đường đếm từ `qr_verified_at` để lái đi trước khi gửi ảnh vẫn tính đủ cước.
Nút theo bước ở app tài xế phải gửi vị trí mới bằng `reportSpot()` trước, vì điểm GPS cuối trên máy chủ có thể đã cũ.

**Thêm ORM model thì phải import vào `app/models_registry.py`.** Alembic autogenerate và
`Base.metadata.create_all` (`init_db`) chỉ thấy model qua file này.

**Lỗi trả về theo một khuôn duy nhất.** Ném `AppError` con cháu (`NotFoundError`,
`PermissionDeniedError`, `ConflictError`, `FraudRejectedError`…) từ `core/exceptions.py`;
handler chuyển thành `{"error": {"code", "message", "details"}}` với thông điệp tiếng Việt.
Đừng `raise HTTPException` trực tiếp.

**Endpoint có `{id}` thì phải kiểm quyền sở hữu.** Không có test nào quét giúp: endpoint trả dữ liệu theo id mà quên
so với người đang gọi là lộ chuyến, tin nhắn hay ví của người khác.

**Phân quyền qua dependency**, không kiểm trong thân hàm: `get_current_rider` /
`get_current_driver` / `get_current_admin` / `get_driver_profile` trong `app/deps.py`.

**Real-time**: `app/websocket/` — một endpoint `/ws?token=`, `connection_manager` fan-out qua
Redis pub/sub (nhiều instance). Vị trí tài xế nằm ở Redis GEO nên matching chạy được cả khi
DB là SQLite (dev). Job nền ở `app/workers/tasks.py` (Celery beat: nhả ví, hết hạn matching,
đối soát ngày, quét tín hiệu ngoài app, chi hoàn ký quỹ, phát chuyến hẹn giờ, leo thang ticket).
Tìm tài xế theo đợt không nằm ở Celery mà ở vòng quét vài giây trong tiến trình API
(`matching/sweeper.py`, khoá Redis để nhiều bản không quét trùng); Celery chỉ là lưới đỡ.
Beat chỉ được chạy **một** bản, tách khỏi worker: hai bản là tiền hoàn ký quỹ bị chi hai lần.

**Tìm địa chỉ là kho riêng trên máy chủ** (`geo/index.py`, `/geo/search`, `/geo/reverse`), dựng từ OpenStreetMap và Overture Maps bằng `python -m scripts.build_places` (cần `pip install duckdb`) ra
`app/data/places.tsv.gz`; nên dựng lại vài tháng một lần. Dòng có loại mở đầu bằng `~` là từ Overture, vị trí chỉ gần đúng: chỉ dùng để gợi ý (`near`), không bao giờ thành `exact`. `level`: `exact` có đúng số nhà, `near` suy từ nhà bên cạnh, `street` chỉ chắc tên đường. Không phải
`exact`, hoặc là điểm đón, địa chỉ lưu, thì app phải mở `PointPicker` cho người dùng đặt ghim. Khung dưới của `PointPicker` giữ chiều cao cố định, đổi là bản đồ trượt khỏi mũi ghim.

**Google Maps là lớp trên, kho riêng và OSRM là dự phòng** (`integrations/google_maps.py`, bật bằng `deploy/set-google.sh`). Dùng API trên `maps.googleapis.com` (khoá của dự án không mở được bản New).
`/geo/suggest` trả gợi ý có `place_id` nhưng **không có toạ độ**; chọn rồi mới gọi `/geo/place` với cùng `session` (tách ra là Google tính tiền từng chữ gõ). Mỗi loại lượt gọi có trần theo ngày ở
`GOOGLE_DAILY_CAPS`, website được một phần tư; hết trần hoặc Google lỗi thì tự về nguồn cũ. Nối không được thì tự nối lại một lần; lỗi mạng phải đủ ba lần trong 10 phút mới gửi thư, Google từ chối (khoá sai, hết hạn mức) thì báo ngay. Khoá nằm trong địa chỉ gọi, nên `httpx` không được ghi log mức INFO. Website chỉ dùng Google khi có `GOOGLE_MAPS_WEB_KEY`
(bản đồ `ban-do-google.js`, CSP nới ở `layout.py`). APK dùng Google khi secret GitHub `GOOGLE_MAPS_ANDROID_KEY` có lúc build (`app.config.js` cộng thêm 10 vào `versionCode`, `maps.native.tsx` so số này với 10 vì APK cũ không có khoá mở bản đồ Google là sập).

**Quán nhậu hot ở trang chủ app khách, dưới hàng dịch vụ** (`places/venues.py`, bảng `venue_banners`) sửa ở Console, mục Banner quán, tối đa `VENUE_BANNERS_MAX` quán. `app/data/hot_venues.json` chỉ là danh sách ban đầu do migration
nạp một lần. Ảnh GoAn tải lên (`var/venue-photos`) được dùng trước; chưa có thì hỏi ảnh Google theo `google_place_id`: thẻ nhỏ ở trang chủ không ghi tên người chụp, nhưng chạm vào phải mở trang quán (`app/venue/[id].tsx`) có ảnh lớn kèm tên người chụp và chữ Google Maps (điều kiện của Google, đừng bỏ); không lưu ảnh lẫn link ảnh (Google trả `no-cache`), và có trần `photo` trong `GOOGLE_DAILY_CAPS` vì mỗi ảnh là hai lượt
gọi tính tiền. Không chép số sao hay lời khen của Google. Giới thiệu quán và món ăn, không quảng cáo rượu bia; quán trả tiền thì bật `sponsored` để app ghi chữ Quảng cáo.

**Banner trang chủ app khách** (`company/marketing/banners.py`, `apps/rider-app/src/HomeBanners.tsx`) sửa ở Console, phòng Marketing, mục Banner app, tối đa `HOME_BANNERS_MAX` kể cả banner đang ẩn. Máy tự vẽ từ màu và hình có sẵn, hoặc một ảnh phủ kín (1080×450, chữ nằm sẵn trong ảnh). Chỉ nút bấm được (`show_button` tắt thì banner chỉ treo), nút mở màn trong `Screen` hoặc `link` https Marketing tự dán. Màu khai hai nơi, `LOOK` ở app và ở `BannersTab.tsx`: sửa thì sửa cả hai. Câu mẫu có bản tiếng Anh ở `i18n.en.ts`, câu Marketing tự gõ thì không.

**Chat và hỗ trợ có bốn ràng buộc không được đụng vào.** (1) Khử trùng theo
`(conversation_id, client_msg_id)` — ràng buộc UNIQUE ở DB, kèm nhánh bắt `IntegrityError`;
mất sóng rồi bấm gửi lại là chuyện hằng ngày. (2) `Message.created_at` sinh ở **Python**, không
dùng `func.now()`: trên Postgres `now()` trả về thời điểm bắt đầu transaction nên mọi tin trong
cùng transaction có cùng mốc và thứ tự loạn. (3) Rời hội thoại ghi `left_at`, **không xoá dòng**
— khiếu nại đến sau vài tuần và câu hỏi đầu tiên luôn là "lúc đó ai đang ở trong cuộc". (4) Rủ
thanh toán ngoài app bị **gắn cờ chứ không chặn**: chặn nhầm là đẩy hai bên sang Zalo và mất
luôn dấu vết. SLA đo **phản hồi đầu tiên** và ghi đúng một lần; ghi đè mỗi lần trả lời sẽ biến
nó thành "phản hồi cuối" — một con số luôn đẹp và vô nghĩa.

**Gửi tin phải đi qua `chat/delivery.py`** (WebSocket + push). Console từng chỉ ghi DB nên người hỏi
không bao giờ thấy câu trả lời. `list_messages` không có mốc thì trả trang **mới nhất**.

**Gọi trong app** (`domains/calls` + `packages/mobile/src/Call*.tsx`): WebRTC chạy trong WebView ẩn,
máy chủ chỉ chuyển lời chào nối qua HTTP, WebSocket chỉ báo "có thay đổi, hỏi lại". Trạng thái ở Redis,
không ghi âm. Gọi qua 4G cần coturn (`turn` trong `deploy/`) và các cổng UDP mở ở nhà cung cấp máy chủ.
Nhân viên gọi video cho tài xế đang nộp hồ sơ cũng đi đường này (`video_to_driver()`, Console `components/VideoCall.tsx`, `/ops/calls/*`), không qua nền tảng ngoài. App cũ
không biết gọi video nên chỉ đổ chuông khi app hỏi `/calls/incoming?video=true`. Console được dùng camera, micro nhờ `Permissions-Policy` riêng trong `deploy/Caddyfile`; website thì không.

**Ảnh và push đụng tới dữ liệu cá nhân sau khi cuộc trò chuyện kết thúc.** Ảnh không có URL cố
định: mỗi lần xem sinh một URL ký hạn 15 phút (ảnh chat: `integrations/storage.py`; biên bản xe và giấy tờ tài xế nằm
trên đĩa ở `var/private/`, xem `safety/service.py` và `onboarding/service.py`), khoá lưu trữ do
server sinh chứ không nhận từ client. Nội dung tin **không** đi vào payload push — thông báo
hiện trên màn hình khoá. Hạn lưu trữ 12 tháng (chat chuyến) / 24 tháng (chat hỗ trợ), quá hạn
thì **ẩn danh hoá chứ không xoá dòng**: xoá là mất luôn khả năng trả lời "hai người này có từng
nhắn tin cho nhau không".

**Hai thế giới tài khoản tách hẳn nhau.** Khách/tài xế ở `users` (đăng nhập OTP theo SĐT);
nhân sự nội bộ ở `staff_users` (email + mật khẩu + TOTP). Token nội bộ mang `role="staff"` và
`sub` trỏ vào `staff_users`, nên không token nào dùng lẫn được. Endpoint Console dùng
`Depends(require_permission("domain:action:scope"))` — **đừng** kiểm tra tên vai trò trong code
nghiệp vụ. Có sáu vai trò: Boss (`super_admin`, `*`), Tổng đài (`call_center`), Nhân sự (`hr`), Kế toán (`accountant`), Kinh doanh (`sales`, vào được cả Marketing), Marketing (`marketing`), khai ở
`iam/constants.py`; mỗi lần triển khai `scripts.seed_iam` làm DB khớp với file đó, nên sửa quyền là sửa file. Audit của nhân sự ghi
vào `actor_staff_id` (khác khoá ngoại với `actor_id`); trường mật khẩu hay mã mới phải thêm vào `SENSITIVE_FIELDS`.

**Quản lý công ty** (`domains/company`, `/ops/company/*`): sổ thu chi chỉ ghi khoản hệ thống không tự biết; hoa hồng chuyến, voucher, hoa hồng quán,
thưởng tài xế do `report()` tự cộng, ghi tay nữa là tính hai lần. Dòng sổ không sửa được, chỉ huỷ rồi ghi lại. Trả phiếu lương (chỉ Boss) tự sinh dòng `salary`,
huỷ dòng đó thì phiếu về chưa trả. Phòng ban gắn với quyền ở `company/constants.py`, không gắn với
tên vai trò. Nhân sự giữ hồ sơ nhân viên nhưng không thấy lương. Giấy tờ sắp hết hạn nhắc qua email mỗi sáng (`remind_company_papers`).
Số phiếu (`PT26-0001`, `PC26-0001`) cấp trong `next_voucher_no()` dưới khoá advisory, theo năm của ngày ghi sổ. Phiếu in và báo cáo có logo do trình duyệt in ra PDF (`components/Print.tsx`).

**Kế toán theo Thông tư 58/2026** (`company/{ledger,funds,bills,periods,statements,requests,books}.py`): sổ đơn cho doanh nghiệp siêu nhỏ, không có Nợ/Có. Mỗi phiếu thuộc một quỹ; tiền hệ thống biết (thu nợ tài xế, webhook
ngân hàng, trả hoa hồng quán, rút ví) tự thành phiếu có `source`, ghi tay nữa là tính hai lần. Mọi đường ghi sổ gọi `lock_ledger()` **trước** khi khoá dòng nào khác, không thì hai người cùng bấm là khoá chéo. Tháng đã khoá (`assert_open`) không ghi, không huỷ,
không xoá chứng từ; sửa bằng phiếu hoặc hoá đơn điều chỉnh âm ghi hôm nay (`adjusts_id`), chỉ Boss mở lại. Cách tính thuế khai theo năm, chưa có người chốt thì sổ in ra ghi rõ là bản xem trước. Báo cáo B01 tự tính `gap`: khác 0 là có tiền đi mà không có phiếu, tìm cho ra chứ đừng thêm dòng bù.
Thêm một đường tiền mới thì phải có phiếu và có trong `make books`. **Đề xuất** (`requests.py`) dùng lại `domains/approvals`: ai cũng gửi được từ ảnh đại diện, chỉ Boss duyệt, không ai duyệt đề xuất của mình; tạm ứng là chuyển tiền sang quỹ Tiền tạm ứng, chi bằng phiếu của quỹ đó.

**Chấm công và lương** (`company/{attendance,payroll_rules,payroll}.py`): mỗi ô công là `worked` phần đi làm, phần còn lại là `leave`; duyệt đơn nghỉ tự ghi ô. Mức bảo hiểm, thuế nằm ở `payroll_rules.RATES` theo khoảng ngày:
năm mới phải thêm mức có văn bản, tháng ngoài bảng thì máy không tính và người gõ đủ bốn số. Số người gõ có tên trong `payslips.manual` và không bao giờ bị tính lại. Phiếu chưa trả mà công hay hồ sơ đã đổi (`stale`) thì không trả được, lập lại trước;
tháng đã trả thì khoá công. Mọi đường ghi công và phiếu gọi `lock_ledger()` trước. Hợp đồng, lương, tuần làm việc đổi theo tháng: hồ sơ giữ mức mới nhất, mức cũ nằm ở `past_terms`, nên mọi chỗ tính cho một tháng phải lấy qua `terms_at(person, period)`, không đọc thẳng hồ sơ. Gửi `terms_from` mà không đổi mức là dời lần đổi gần nhất sang tháng đó. Trả sau `left_on` thì thuế là 10% một lần, vì vậy số trên phiếu phụ thuộc ngày trả (`pay_on`, lưu trong `calc`). Nhân sự không thấy lương thì cũng không được dò ra: gửi trường lương là 403 dù số đúng hay sai. `/ops/company/me` chỉ trả dữ liệu của chính người gọi. Đổi phần này thì chạy `make payroll`.

**Hoá đơn điện tử** (`company/invoices.py`, `integrations/einvoice.py`): API S-Invoice, tắt tới khi chạy `deploy/set-einvoice.sh`. Hoá đơn đã xuất thì luật không cho huỷ, chỉ điều chỉnh hoặc thay thế (Nghị định 254/2026, Thông tư 91/2026), đừng thêm nút huỷ. Dòng chuyển `sending` và commit **trước** khi gọi; `transaction_uuid` không bao giờ đổi;
không rõ kết quả thì thành `unsure` chờ người bấm Kiểm tra, **không bao giờ tự gửi lại**; gửi lại thì hỏi lần trước đã. Chỉ lời từ chối có mã nghiệp vụ, lỗi trước lúc gửi, hoặc tra ra rỗng sau 15 phút từ lúc gửi xong mới là `failed`; loại tra ra rỗng còn cờ `maybe_sent`: gửi lại y nguyên được, sửa thì không, xoá thì hỏi lại ngay lúc xoá.
S-Invoice nhận mà chưa trả số (`accepted`) thì máy không bao giờ kết luận là hỏng. Hỏi không ra thì Boss xem trang S-Invoice rồi chốt tay (`/settle`, quyền `company:invoice:settle`): máy hỏi S-Invoice lần nữa trước khi ghi, chốt là không có phải đủ 15 phút, số gõ tay (`settled_at`) sửa lại được, S-Invoice cấp trùng số đó cho tờ khác thì tờ gõ tay về `unsure`. `maybe_sent` chỉ mất khi hoá đơn đã xuất, lần gửi lại bị từ chối không xoá cờ của lần trước. Một khoản phải thu chỉ có một hoá đơn gốc còn sống. Sửa và gửi phải kèm `seen` bằng `version` đang xem. Thuế từng dòng chốt lúc soạn, nằm trong `lines[].vat`. Chưa chốt cách tính thuế của năm thì không gửi được. Chưa chạy thật với S-Invoice lần nào: hoá đơn đầu tiên phải mở PDF so từng dòng.

**Kho tệp công ty** (`company/files.py`): PDF, ảnh gắn vào khoản thu chi, giấy tờ, nhân viên, tài xế hoặc nơi chào mời; quyền theo loại ở `ACCESS`, tệp của đề xuất chỉ người gửi thêm bớt được khi còn chờ duyệt, hồ sơ nhân viên đòi quyền xem lương
vì hợp đồng ghi lương. Tệp nằm ở `var/private/company`, không có trong bản dump DB, chỉ `deploy/pull-backup.sh` mới chép. Loại hồ sơ mới của người dùng thì thêm vào `erase()`.

**Marketing** (gói `company/marketing/`, Console chia năm thẻ ở `pages/marketing/`): link `/t/l/{code}` và nút tải `/t/a/{rider|driver}` đếm theo ngày vào `marketing_hits` rồi chuyển tới một trang trong
danh sách `Page` hoặc tệp APK (không bao giờ ra ngoài). Mã link nằm ở `sessionStorage` của website (`khung.js`), không gắn với người nào, không cài mã theo dõi của bên ngoài. Kênh có khách là do khách tự nói (`users.heard_from`,
chỉ hỏi tài khoản mới 14 ngày), tiền là khoản sổ loại `marketing` có `channel`. Tin `CompanyNotice` hiện ở đầu website và đầu hộp thông báo của app khách. Phiếu quán, gara trên website thành `CompanyLead` nguồn `site`.

**Hộp thông báo** (`marketing/inbox.py`, chuông ở góc trên trang chủ app khách): tin đã duyệt vào hộp của mọi khách trong nhóm, không cần đồng ý; thông báo và email vẫn theo luật ở Gửi khách và chỉ tới người có tin trong hộp. `_fill()` chốt danh sách một lần trong cùng giao dịch với `inbox_at`, tin tự động thì thêm người mới mỗi lượt.
Dừng hay gỡ là ẩn ngay. Quá `INBOX_DAYS` thì xoá dòng, số liệu cộng vào `*_past`. Nút trong tin chỉ mở màn trong `Screen`, không bao giờ link ngoài. Đổi phần này thì chạy `make inbox` và `make marketing`, cả hai cần Postgres.

**Bài đăng** (`marketing/posts.py`, `integrations/facebook.py`): chỉ Facebook là máy tự đăng; TikTok và Google phải đăng tay vì hai bên đó đòi duyệt ứng dụng. Mỗi bài có link đếm riêng, ô `{gia_…}` chỉ điền lúc xem và lúc đăng
nên giá luôn đúng. Bài chuyển `publishing` và commit **trước** khi gọi Facebook; không rõ kết quả thì thành `unsure` chờ người xem, **không bao giờ tự đăng lại**; chỉ lỗi 4xx có mã rõ ràng mới là `failed`. Khoá đi trong header `Authorization`, không nằm ở địa chỉ gọi. Khoá trang nằm mã hoá ở `marketing_channels`, nối bằng `deploy/set-facebook.sh`.

**Gửi khách** (`marketing/campaigns.py`, `consent.py`): chỉ gửi người đã tự bật (`users.offers_push`, `offers_email`), mặc định tắt. Mỗi lần bật, tắt ghi một dòng `marketing_consents` với **đúng câu chữ máy chủ đã trả cho app**,
nên app không được viết lại câu đó và đổi câu ở `WORDING` phải nhờ luật sư xem. Kinh doanh soạn và trình (`company:marketing:write`), chỉ Boss duyệt (`company:marketing:send`), duyệt kèm `seen` để không duyệt nhầm bản đã sửa.
Dòng `marketing_sends` ghi trước khi gửi (UNIQUE chiến dịch và khách): mất một tin còn hơn gửi hai lần. Chỉ gỡ dòng đó khi chắc chắn tin chưa đi (`EmailError.unsent` là lỗi trước lúc gửi, `push_outcome()` trả `down`); còn lại coi như có thể đã tới. Thư hỏng, hoặc ba khách liền không nhận được thông báo, thì phần đó nghỉ 30 phút để không đốt lượt của người sau; địa chỉ sai (`bad_address`) hay một máy lỗi riêng thì không. Đừng gỡ máy khách khi Firebase báo sai dự án: đó là khoá của mình sai. Xem lại đồng ý ngay trước mỗi thư. Trần: một tin mỗi khách trong `MARKETING_GAP_DAYS`, 8 tới 21 giờ, email `[QC]` kèm link ngừng nhận và dừng ở nửa `EMAIL_MAX_PER_DAY` để mã đăng nhập không hết lượt.
Thông báo ưu đãi đi kênh Android `offers`, không dùng chung kênh `trip`. Link đánh giá Google mời **mọi khách** như nhau, không lọc theo số sao, không tặng quà. Mẫu câu không nhắc uống rượu bia. Việc nền chạy mỗi phút, mỗi lượt tối đa 20 giây vì worker chỉ có một luồng.
Đổi phần này thì chạy `make marketing` (Facebook giả, không gửi thư thật).
Danh sách khách và khoá khách ở `users/customers.py`.

**Hỗ trợ chia theo bộ phận** (`support/service.py`): `cs` là Tổng đài, `driver_ops` là Nhân sự, `finance` và `risk` là Boss. Nhân sự chỉ thấy phiếu
`driver_ops` và phiếu giao cho mình, `_visible()` áp cho cả tin nhắn và ảnh. Ghi chú nội bộ là `TicketEvent` loại `note`, không phải tin nhắn. Đóng phiếu thì
nhân viên rời cuộc trò chuyện, khách nhắn tiếp thì phiếu tự mở lại.

**Báo lỗi** (`core/alerts.py`): lỗi không lường trước ở API, job nền và vòng quét gửi email về `ALERT_EMAIL` (trống thì về `SMTP_USER`).
Thư chỉ có loại lỗi, chỗ lỗi, mã tra cứu; không được thêm nội dung lỗi vì hay chứa số điện thoại.

SOS cũng gửi email về đó. `core/watch.py` chạy 8 giờ sáng: bản sao lưu quá cũ hoặc ổ đĩa sắp đầy thì báo. WAL phải nén (`archive_command` ở
`docker-compose.prod.yml`), để thô là đầy ổ 30 GB trong vài ngày.

**Nối chuyến** (`matching/service.py`, `chain_base` tới `sweep_queued`): tài xế còn dưới `CHAIN_REMAINING_KM` là trả khách thì được mời chuyến có điểm đón gần nơi trả. Lúc bấm nhận nới tới `CHAIN_ACCEPT_KM` vì GPS xê dịch, không bỏ hẳn giới hạn. Chuyến giữ chỗ là
`driver_arriving` có `after_trip_id` (`Trip.queued`): mọi bước của nó phải gọi `assert_not_queued()`, và **không bao giờ trả vị trí tài xế** cho khách của nó vì tài xế đang chở người khác. Chuyến trước
xong hoặc bị huỷ thì `wake_next()` cho chuyến sau chạy, vòng quét là lưới đỡ; chờ quá `CHAIN_MAX_WAIT_MINUTES` thì tự tìm người khác, không tính tài xế huỷ. Đổi trạng thái tài xế khi chuyến kết thúc phải qua
`free_driver()`. Chỉ mời app gửi `/matching/offers?chain=true`: app cũ mở lời mời giữa chuyến là văng khỏi màn chuyến. App tài xế chỉ ghi GPS cho một chuyến, đừng gọi `startTripGps` cho chuyến giữ chỗ.

**Nhắc hạn đăng kiểm** (`users/reminders.py`): khách tự nhập ngày ở Xe của tôi, nhắc trước 30, 7, 1 ngày; thông báo trước, không tới mới gửi `login_email`, trần `INSPECTION_EMAILS_PER_DAY` và vẫn trừ vào
`EMAIL_MAX_PER_DAY` để mã đăng nhập không hết lượt. Xoá ngày là thôi nhắc. Mã cho người được đặt hộ cũng đi qua thông báo trước, không tới mới nhắn SMS; tin SOS thì luôn là SMS.

**Khoá dòng theo thứ tự chuyến rồi mới tới hồ sơ tài xế.** Chỗ nào đổi `online_status` hay đẩy chuyến sang `matching` phải khoá rồi đọc lại trạng thái
(`lock_driver_profile`, `lock_trip`), không tin đối tượng đã nạp từ trước: từng có tài xế giữ hai chuyến và chuyến đã huỷ sống lại.

**Phiếu rút tiền và hoàn ký quỹ tạo với `by_system=True`.** Console dựa vào cờ này để nói ví đã trừ; phiếu người dùng tự gõ tiêu đề giống hệt thì không có cờ.

**Gói Python ghim cả `starlette`** (`fastapi` 0.136.x cho phép bản vá): từ FastAPI 0.137 `include_router` giữ router lồng nhau, làm hỏng nhãn
`/metrics` và vòng đánh dấu `deprecated` ở `app/main.py`. Workflow "An ninh gói" quét lỗ hổng hằng tuần, danh sách bỏ qua kèm lý do nằm trong đó.

**Quan sát hệ thống**: `/metrics` (Prometheus) nằm ngoài OpenAPI và ngoài cùng chuỗi middleware.
Nhãn `path` **phải** là template route — `core/metrics.route_label()` lo việc đó, đường dẫn lạ gom
vào `unmatched`; đừng gắn nhãn bằng `request.url.path`. Sentry và OpenTelemetry bật theo biến môi
trường, gói cài riêng từ `requirements-observability.txt`, thiếu gói thì cảnh báo chứ không sập.

**Chịu tải** (mục tiêu 300 tài xế, 1.000 khách cùng mở app): app hỏi máy chủ thưa khi WebSocket sống, nhanh như cũ khi đứt, qua `pollDue()` ở `packages/mobile/src/realtime.ts`; vòng hỏi mới phải dùng hàm này, và mọi thay đổi trạng thái phải
có sự kiện WebSocket, thiếu là người dùng thấy trễ 20 giây. Danh sách thì gom truy vấn, không hỏi từng dòng. Middleware là ASGI thuần, hai lớp còn `BaseHTTPMiddleware` (audit, khử trùng) tự bỏ qua request không liên quan. Vị trí gửi thành công không ghi audit, có giới hạn lượt riêng
(`TELEMETRY_RULE`). `DB_POOL_SIZE` nhân số tiến trình API phải dưới `max_connections` của Postgres. Ảnh nhận xe thu nhỏ ở việc nền sau một phút. Số đo và cấu hình máy chủ cần có: mục Chịu tải trong `deploy/README.md`.

**Contract frontend–backend sinh tự động.** Backend đổi API → chạy `make -C services/api openapi`
→ commit `packages/api-client/openapi.json` (`src/generated/` thì **không** commit). CI có job
riêng so bản sinh mới với bản đã commit, lệch là đỏ. Lý do: web khách cũ (đã xoá) từng tự đặt tên
endpoint và lệch hoàn toàn khỏi backend (`/auth/otp/request` vs `/auth/request-otp`) mà không ai
biết cho tới lúc chạy thật.

**Refresh token xoay vòng**: mỗi lần refresh vô hiệu token cũ, dùng lại token đã tiêu là bị thu
hồi cả phiên. Client chỉ được có đúng một lần refresh chạy tại một thời điểm — xem biến
`refreshing` trong `packages/mobile/src/api.ts`, đừng bỏ.

**Hai app Expo dùng chung `packages/mobile`, và nó có vài luật riêng:**

- Gọi API qua `createApi(audience)` với đường dẫn không tiền tố; hàm này tự gắn `/rider` hoặc
  `/driver` và lo refresh token. Kiểu dữ liệu ở `src/types.ts` **chép tay** theo `openapi.json`,
  nên backend đổi schema thì phải sửa file này, `api:client` không làm giúp.
- App khách ít chữ: không viết chú thích giải thích dưới từng dòng, mỗi việc chỉ có một lối vào trên một màn, thẻ không viền. Tiêu đề trang đi vào `<Screen back title>`, cùng hàng với nút quay lại. Nguồn dữ liệu (OpenStreetMap, MET Norway) ghi ở Điều khoản và chính sách.
- Chữ trên giao diện bọc `tr("câu tiếng Việt")`, câu gốc là khoá; bản dịch thêm vào `i18n.en.ts`,
  thiếu thì app hiện tiếng Việt chứ không báo lỗi. Hằng số cấp module chứa chữ hoặc màu phải bọc
  `lz(() => …)`, không thì không đổi theo ngôn ngữ và sáng/tối.
- Biểu tượng chỉ lấy từ `Icon.tsx`, GoAn tự vẽ cả hai bộ. Dưới 26 điểm là nét mảnh một màu (`assets/icons`, bản gốc `assets/icons/svg`: khung 24, nét 1,75, đầu tròn), mặc định theo màu chữ, chỉ vài hình
  trong `TONE_OF` có màu mang nghĩa (đỏ là nguy cấp, xanh lá là xong, vàng là sao). Từ 26 điểm trở lên, không truyền `color` hay `mono`, thì tự đổi sang đồ vật 3D (`assets/icons/3d`), không đặt trong vòng tròn hay ô nền màu. Icon đứng chung một nhóm phải cùng kiểu: thiếu một
  bản 3D thì cả nhóm dùng `mono` (dòng "Sắp có" bị mờ thì được để nét mảnh). Tab đang mở dùng bản đặc (`filled`). Hình 3D vẽ rộng hơn khung 22% (nét mảnh 12%) để bù viền trống, nên chừa chỗ. Hình trên bản đồ ở `MapKit.tsx`, mảnh ghép ở `Scenery.tsx`.
  Sửa nét: sửa SVG rồi chạy `net-manh.py`. Sửa hoặc thêm đồ vật 3D: `do-vat.js` rồi `dung.py <tên>`, cả hai ở `docs/brand/nguon/icon` (cần `playwright`, `numpy`, `pillow` và biến `CHROME` trỏ tới Chromium có GPU). Thêm hình mới thì khai ở `LINES`, `OBJECTS`.
- Màn mở app (`LogoIntro.tsx`): chưa đăng nhập thì logo thu nhỏ bay về đúng chỗ logo ở màn chào (`introTarget`), nền hai màn cùng `INTRO_DARK`; đã đăng nhập thì mờ dần.
- Cảnh Cầu Rồng (`RoadScene.tsx`) ghép từ các lớp ảnh ở `assets/scene` (ngày, chiều, đêm) chạy bằng `Animated`; mã vẽ gốc của cảnh ở
  `docs/brand/nguon`. Dải cây chạy lặp đúng 390 điểm, đổi hình phải giữ bước lặp.
- Cỡ chữ chỉ dùng 12, 13, 14, 15, 17, 20, 25, 30, 40. Viền ô nhập, radio, checkbox dùng `disabled`, chữ gợi ý dùng `hint` (đủ 3:1 và 4,5:1). Nút khẩn cấp là `variant="alarm"`.
- Màu thương hiệu lấy từ logo: xanh dương `#1770B6` (`primary`; mảng nền lớn dùng `brand` đậm hơn một chút để chữ dễ đọc) và cam
  `#F87121` (`accent`: tuyến đường, điểm đến, tiến độ). Không đặt chữ trắng lên cam (tương phản 2,9:1). Chữ đặt lên `primary` dùng `onPrimary`: ban ngày nút xanh chữ
  trắng, ban đêm nút cam chữ đậm; nền đậm (`brand`, `danger`) dùng `onColor`. Xanh lá (`positive`) chỉ mang nghĩa tốt, xong, đang
  bật; không làm nút. Bộ logo vectơ (sáng, tối, phẳng để in, biểu tượng app) ở `docs/brand`.
- Chế độ tối là đêm xanh dương đậm với nút cam, không dùng nền đen với nút xanh lá (trùng Grab). Đổi nền tối thì đổi cả `DARK` trong
  `mapBase.ts`. Màu icon ban đêm là phần tử thứ hai trong `TONES`.
- Nền trời trang chủ (`sky.ts` + `RoadScene.tsx`) vẽ theo giờ mọc/lặn thật và thời tiết từ `/weather`;
  không có mạng thì chỉ theo giờ. Câu chào, câu nhắc nằm ở `cute.ts` (kèm bản tiếng Anh, không qua `i18n.en.ts`), `mine()` chọn theo tài khoản và ngày; `weatherCare()` chỉ nói khi có số liệu thời tiết thật, và với khách thì chỉ khi thời tiết xấu. Báo lỗi, tiền và an toàn giữ lời rõ ràng. Chữ trên nền lấy `sky.ink`, đừng đặt màu cứng.
- Vòng lặp `Animated.loop` một nhịp phải bọc `spin()` (`RoadScene.tsx`), không thì trên web chạy một vòng rồi đứng.
- Thư viện native mới phải `require` trễ có bắt lỗi: APK cũ nhận bản JS mới mà thiếu thư viện là sập.
- Store dùng `create` của `@goan/mobile`, không dùng `zustand` (bản ESM làm app trắng trang trên web).
- Bản đồ cứ import `react-native-maps`; `metro.config.js` của từng app tráo sang `maps.native.tsx`
  (MapLibre) hoặc `maps.web.tsx`. Hai file metro giống hệt nhau, sửa thì sửa cả hai.
- Chạy web: Metro chuyển tiếp `/api/` sang cổng 8000 vì backend chưa bật CORS. Máy thật cần
  `EXPO_PUBLIC_API_URL`; GPS nền của app tài xế cần development build, không chạy trong Expo Go.

**Tích hợp ngoài chọn bằng biến môi trường, mặc định ở `config.py` là bản giả lập**: `MAPS_PROVIDER`
(`haversine` | `osrm` | `google`), `SMS_PROVIDER` (`log` | `esms` | `zalo`), `PUSH_PROVIDER` (`mock` | `expo`), `WEATHER_PROVIDER` (`met_no` | `off`; giấy phép
buộc ghi nguồn trong app và khai `WEATHER_CONTACT`). Vẫn chỉ có
mock: cổng thanh toán (`domains/payments/gateway.py`), eKYC (`integrations/ekyc.py`) — vì thế bước
duyệt tay và mã kích hoạt cấp tại văn phòng là lớp kiểm tra tài xế thật duy nhất — và hoá đơn VAT.
`DEBUG=true` thì response trả `debug_otp`; `ENV` ngoài dev mà còn `DEBUG` hoặc khoá mặc định thì app
từ chối khởi động (`assert_production_safe`).

## Kiểm thử

Bộ test tự động đã được gỡ khỏi repo theo yêu cầu chủ dự án (28/12/2026), lấy lại được từ commit `ea27940`. CI chỉ còn lint, kiểu,
migration, contract API và build, nên lỗi nghiệp vụ không bị chặn trước khi triển khai: đổi luồng chuyến, tiền hay quyền thì **phải** chạy
`make smoke` và `make audit` trên máy trước khi push. Tài liệu trong `docs/QA/` viết cho thời còn test.

## Quy ước làm việc

- **Làm thẳng trên `main`.** Chủ dự án yêu cầu commit xong là push luôn, không mở nhánh phụ và
  không chờ merge request (03/09/2026). Ngoại lệ: khi phiên làm việc được chỉ định một nhánh cụ
  thể thì theo nhánh đó.
- **Push lên `main` là triển khai production**: CI xanh thì `deploy.yml` tự cập nhật máy chủ, và
  `api` tự chạy `alembic upgrade head` khi khởi động. App Expo không đi theo: chạy tay workflow Mobile.
- Trước mỗi commit: `make -C services/api check` phải xanh.
- Đổi schema DB → có migration trong `services/api/alembic/versions/`, và `downgrade` chạy được.
- Đổi API → chạy lại `openapi` và commit `openapi.json`.
- Không ghi PII (SĐT, CCCD, token) vào log — audit log và JSON log tự che, xem `redact()` ở `domains/audit/service.py` và `SENSITIVE_KEYS` ở `core/logging.py`.
- Trước phát hành: `make smoke` rồi `make audit`. Vai trò và quyền chặn release: `docs/QA/QA_ROLE.md`.
- Commit message và thông điệp lỗi viết bằng tiếng Việt. Không viết comment trong code (chủ dự án yêu cầu); docstring chỉ giữ ở handler
  API vì nó thành mô tả trong OpenAPI.
