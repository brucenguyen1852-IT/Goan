# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

GoAn — nền tảng lái hộ (marketplace 2 phía: khách có xe, tài xế lái hộ về nhà). Monorepo
pnpm + turbo: **một** backend duy nhất phục vụ mọi frontend. Website (`domains/site`) và cổng quán, gara (`partners/portal.py`) là trang HTML do backend trả.

| Thư mục | Vai trò |
|---|---|
| `services/api` | Backend FastAPI — **nguồn sự thật** của toàn hệ thống |
| `apps/customer-web` | Web MVP cho khách (React + Vite + Zustand + axios) |
| `apps/rider-app` · `apps/driver-app` | App khách và app tài xế (Expo + expo-router) |
| `apps/ops-console` | Console vận hành nội bộ (React + Vite, đăng nhập 2FA, RBAC) |
| `packages/api-client` | Client TS sinh từ OpenAPI — contract giữa backend và mọi frontend |
| `packages/mobile` | Phần chung của hai app Expo: gọi API, phiên, i18n, sáng/tối, bản đồ, UI |
| `packages/realtime-client` | Client WebSocket dùng chung (nối lại lùi dần, xếp hàng khi đứt, chờ ack) |
| `packages/ui` | Thành phần web dùng chung + Storybook |
| `deploy/` | Docker Compose production, Caddy, sao lưu/khôi phục (đọc `deploy/README.md`) |
| `docs/` | PRD: kiến trúc, luồng thanh toán, phân định hệ thống + `docs/QA/`. Hiện trạng và quyết định đã chốt mới nhất: `docs/GoAn_Hien_Trang_2026-12-14.md`; kế hoạch chạy ít vốn: `docs/GoAn_Ke_Hoach_Khoi_Nghiep_It_Von_2026-12-26.md` |

## Lệnh

Backend chạy trong `services/api` với venv đã kích hoạt (`source .venv/bin/activate`).

| Việc | Lệnh |
|---|---|
| Cổng chất lượng trước mỗi commit | `make -C services/api check` (ruff + mypy + pytest) |
| Test | `make -C services/api test` · một file: `pytest tests/domains/test_pricing.py` · một test: `pytest tests/domains/test_pricing.py::test_ten_test` |
| Test theo nhóm | `pytest -m unit` · `-m money` · `-m security` · `-m "not api"` |
| Độ phủ | `make -C services/api cov` (CI chặn dưới 75%) |
| Sửa lint tự động | `make -C services/api fmt` |
| Dev server | `make -C services/api dev` → http://localhost:8000/docs |
| Migration | `alembic upgrade head` · `alembic check` (model lệch migration là đỏ) |
| Sinh lại contract API | `make -C services/api openapi` rồi `pnpm --filter @goan/api-client generate` (gộp: `pnpm api:client`) |
| Smoke E2E (server thật) | `make -C services/api smoke` — 33 bước, một luồng nghiệp vụ |
| Rà soát ngang API | `make -C services/api audit` — mọi endpoint, mọi vai trò, cả trường hợp phải bị từ chối |
| Frontend | `pnpm build` · `pnpm typecheck` · `pnpm test` (turbo, từ thư mục gốc). `src/generated/` không commit nên clone mới phải chạy `pnpm --filter @goan/api-client generate` trước |
| Một app | `pnpm --filter @goan/ops-console dev` (tương tự `customer-web`, `rider-app`, `driver-app`) |
| Một file test frontend | `pnpm --filter @goan/ops-console exec vitest run src/test/console.test.tsx` (vitest chỉ có ở `ops-console` và `realtime-client`) |
| Secret (SOPS + age) | `make -C services/api secrets-edit ENV=staging` · `secrets-decrypt` ghi ra `.env` |

Dev nhanh không cần Postgres: đặt `DATABASE_URL=sqlite+aiosqlite:///./goan_dev.db` trong `.env`,
`redis-server --daemonize yes`, rồi `python -m scripts.init_db && python -m scripts.seed`.
Tài khoản khách + tài xế đã kích hoạt để thử trọn vòng: `python -m scripts.seed_test_accounts`;
tài khoản Console: `python -m scripts.seed_iam email@goan.vn "Tên"` (in mật khẩu và URI TOTP đúng
một lần). `init_db` không thêm cột vào bảng đã có, và `scripts/upgrade_dev_db.py` chỉ biết vài cột
liệt kê tay trong `NEW_COLUMNS`: SQLite dev cũ báo thiếu cột thì thêm vào đó hoặc dựng lại DB.
`smoke`/`audit` cần server đang chạy ở cửa sổ khác; `audit` cần thêm
`python -m scripts.create_admin 0900000000 "Quản trị viên"` lần đầu.
`pnpm typecheck` bỏ qua `customer-web` (không có script này, lỗi kiểu chỉ lộ khi `build`), và
`pnpm lint` hiện không phải cổng chất lượng: CI không chạy, repo chưa có cấu hình ESLint. `pytest` **không** cần
Postgres/Redis (SQLite in-memory + `tests/fakes.FakeRedis`).

## Kiến trúc

**Vertical slice theo domain.** `app/domains/<tên>/` gồm `router.py` (HTTP) → `service.py`
(nghiệp vụ) → `models.py` (ORM) + `schemas.py` (Pydantic). Router không chứa logic; service
không biết HTTP. Domain hiện có: `auth`, `users`, `pricing`, `trips`, `matching`, `fraud`,
`escrow`, `payments`, `partners`, `notifications`, `audit`, `iam`, `approvals`, `ops`,
`chat`, `support`, `safety` (biên bản xe, SOS, link theo dõi), `onboarding`, `contracts`,
`promotions`, `incentives`, `places`, `calls` (gọi trong app), `weather`, `loyalty` (hạng, thẻ quà,
hội viên của khách), `wallets` (liên kết ZaloPay).

**Bề mặt API chia theo đối tượng**: `/api/v1/{rider,driver,ops,partner,public}/...`, dựng tự động
từ bảng `AUDIENCES` (tên hàm handler → nhóm) trong `app/api/__init__.py`; đường dẫn không tiền tố
vẫn chạy nhưng đã `deprecated`. Endpoint mới của khách/tài xế phải khai trong `AUDIENCES`; router
mới phải thêm vào **ba** chỗ: danh sách `api` và danh sách `build_audience_routers` trong
`app/main.py`, cùng `DOMAIN_ROUTERS` ở `tests/core/test_api_audiences.py`. Quên chỗ thứ ba thì test
"mọi endpoint đều thuộc một nhóm" không soi tới router đó. Router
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
dùng `float` ở bất kỳ đâu chạm tiền — có test riêng chặn việc này. Ra JSON, `Decimal` thành
**chuỗi**; frontend hiển thị bằng `formatVnd()`, không ép về `number`. Tổng cước khách trả và số giảm theo %
làm tròn tới `FARE_ROUND_TO` (nghìn đồng) trong `calculate_fare`; phần lẻ ghi ở `FareBreakdown.rounding`.

**Tiền đang chạy theo `PAYMENT_MODE=cash_to_driver`**: khách trả thẳng tài xế, ví tài xế ghi
`cash_collected` (trừ) và `trip_payout` (cộng), số âm là hoa hồng còn nợ GoAn; nợ quá
`DRIVER_CASH_DEBT_LIMIT` thì không bật nhận chuyến được. Nộp nợ qua VietQR, webhook ngân hàng tự
khớp (`payments/bank.py`). Nhánh `in_app` chờ cổng thanh toán thật. Đụng tới chốt cước, huỷ chuyến
hay ví thì phải xét cả hai nhánh.

**Mức chia chốt theo từng chuyến.** Tài xế hưởng `DRIVER_FARE_SHARE`, nền tảng giữ phần còn lại (không có tỉ lệ thứ hai). Mức lúc đặt
lưu ở `trips.driver_share_rate`; mọi chỗ tính lại cước phải truyền số này và lấy biểu giá qua `pricing_service.rule_for_trip()`. Đổi mức chia thì tăng
`DRIVER_CONTRACT_VERSION` (tài xế phải ký lại).

**Đưa xe đi việc (`trips/errands.py`) là một chuyến có `service="errand"`**: điểm trả trùng điểm đón, chặng giữa ở `stop_*`, tính tiền theo quãng
đường đã báo chứ không theo GPS. Chỗ nào hiện "điểm đến" phải xét trường hợp này; hai app dùng `packages/mobile/src/errand.ts`.

**Thẻ quà và gói hội viên là voucher, không phải ví.** Đơn (`rider_orders`) trả bằng chuyển khoản nội dung `GOAN MH…`,
webhook ngân hàng khớp rồi mới sinh mã. Bán hàng tắt tới khi đặt `RIDER_STORE_OPEN=true` và có tài khoản ngân hàng. ZaloPay
mới chỉ **liên kết** ví (cần `ZALOPAY_*`), chưa thu cước chuyến qua ví; trạng thái liên kết chỉ tin khi hỏi thẳng ZaloPay.

**Tài xế nhận chuyển khoản qua VietQR** (`payments/banks.py`, `driver_bank.py`): mã tự dựng, tiền đi thẳng từ khách tới tài xế, chỉ mở 12 giờ
sau chuyến. Rút tiền ví mở ticket cho kế toán chuyển tay. Mã QR tài xế đưa quán, gara là `Partner` có `created_by_driver_id`
(`partners/driver_points.py`, trang công khai `/t/q/{token}`); người tạo mã được mời trước một đợt.

**Kéo khách, quán đi riêng** (`fraud/private_deals.py`): chỉ bắt chỗ có dấu (tin nhắn của tài xế, chuyến huỷ sau khi gặp mà tài xế vẫn tới điểm đến,
khách hay quán báo), luôn vào hàng chờ người xem. Đã xác nhận thì mất quyền mời trước và thưởng của mã trong `PRIVATE_DEAL_SIDELINE_DAYS`. Giữ khách ở lại app
bằng "Gọi lại" (`trips.preferred_driver_id`, app gửi `rebook_trip_id`) và thưởng người đưa mã (`DRIVER_POINT_BONUS_RATE`, mặc định 0 = tắt).

**Đăng nhập Gmail là mã 6 số qua email** (`auth/email_login.py`), không phải OAuth. `User.login_email` đã xác nhận bằng mã, khác `User.email`
tự gõ. Số điện thoại khai lúc đó có `phone_verified=False`: chưa xác minh thì không đăng nhập bằng số ấy được.

**Kích hoạt tài xế cần chân dung tại văn phòng và VNeID** (`onboarding/service.py`, `missing_steps()`). VNeID đang là **đối chiếu tay**: nhân viên
quét mã định danh bằng VNeID của mình rồi gõ lại thông tin, máy chủ so với hồ sơ. Chưa nối API nào của Bộ Công an (cần hợp đồng), nên đừng ghi
"xác thực tự động" ở giao diện. Ảnh văn phòng là ảnh gốc cho selfie mỗi ca, tài xế đã kích hoạt không tự thay được.

**Selfie trong ca so khuôn mặt trên chính máy chủ** (`fraud/selfie.py`, `integrations/face.py`): model chạy ở tiến trình con để trả lại RAM.
Chỉ gọi khi tài xế rảnh, không bao giờ giữa chuyến. Ba lần không khớp thì tạm dừng nhận chuyến chờ người xem, máy không tự khoá ai.
Chưa phát hiện được ảnh chụp lại từ màn hình.
Vì vậy **không bao giờ đưa ảnh chân dung gốc cho khách**: thẻ tài xế dùng ảnh nhỏ cắt riêng (`onboarding.public_photo_url`), chỉ khi tài xế đã ký bản hợp đồng hiện hành.

**Xoá tài khoản là gỡ danh tính, không xoá dòng** (`users/erasure.py`): bảng mới chứa thông tin nhận ra được người thì phải thêm vào `erase()`.
Trang `/xoa-tai-khoan` và app chỉ mở ticket tiêu đề "Yêu cầu xoá tài khoản"; Console nhận ra ticket bằng đúng tiêu đề đó.
Trang công khai mới ngoài `/t/` phải thêm đường dẫn vào `deploy/Caddyfile`, không thì Caddy trả về Console.

**Tiền về không tự khớp nằm ở Console, mục Công nợ tài xế** (`/ops/finance/loose-transfers`): gắn lại đúng mã hoặc ghi đã trả khách.

**Tín hiệu gian lận không tự phạt.** Toạ độ và thời gian do app gửi là dữ liệu không đáng tin, phải
đối chiếu với dấu vết máy chủ; nghi ngờ thì vào `FraudReviewQueue` chờ người xác nhận, trong lúc đó
giữ thưởng/rút tiền (`fraud/guards.py`).

**Vòng đời chuyến là bảng transition** (`domains/trips/state_machine.py`), không phải if-else.
Ràng buộc chống đơn ma: `in_progress` chỉ đến được từ `qr_verified`. Thêm trạng thái thì sửa
bảng, và kiểm lại `SETTLED_TRIP_STATUSES` / `TERMINAL_TRIP_STATUSES` trong `core/constants.py`
— đã từng có lỗi thật: thêm `rated` làm chuyến được đánh giá biến mất khỏi báo cáo đối soát.

**Chuyến không được kẹt giữa đường.** Kết thúc cách điểm đến quá `TRIP_COMPLETE_RADIUS_M` trả lỗi `far_from_dropoff`; app hỏi lý do rồi
gửi lại kèm `far_reason`, chuyến vào hàng chờ xem lại. Mã QR lúc đón lấy từ `GET /driver/trips/{id}/meet-code`, không tin mã nhớ trên máy.
Nút theo bước ở app tài xế phải gửi vị trí mới bằng `reportSpot()` trước, vì điểm GPS cuối trên máy chủ có thể đã cũ.

**Thêm ORM model thì phải import vào `app/models_registry.py`.** Alembic autogenerate và
`Base.metadata.create_all` (test, `init_db`) chỉ thấy model qua file này.

**Lỗi trả về theo một khuôn duy nhất.** Ném `AppError` con cháu (`NotFoundError`,
`PermissionDeniedError`, `ConflictError`, `FraudRejectedError`…) từ `core/exceptions.py`;
handler chuyển thành `{"error": {"code", "message", "details"}}` với thông điệp tiếng Việt.
Đừng `raise HTTPException` trực tiếp.

**Endpoint có `{id}` thì phải kiểm quyền sở hữu.** `tests/core/test_ownership.py` tự quét mọi endpoint của khách và tài xế bằng tài khoản
người ngoài; thêm endpoint cần thân request thì khai mẫu hợp lệ trong `BODIES`, không thì test đỏ vì 422.

**Phân quyền qua dependency**, không kiểm trong thân hàm: `get_current_rider` /
`get_current_driver` / `get_current_admin` / `get_driver_profile` trong `app/deps.py`.

**Real-time**: `app/websocket/` — một endpoint `/ws?token=`, `connection_manager` fan-out qua
Redis pub/sub (nhiều instance). Vị trí tài xế nằm ở Redis GEO nên matching chạy được cả khi
DB là SQLite (dev). Job nền ở `app/workers/tasks.py` (Celery beat: nhả ví, hết hạn matching,
đối soát ngày, quét tín hiệu ngoài app, chi hoàn ký quỹ, phát chuyến hẹn giờ, leo thang ticket).
Tìm tài xế theo đợt không nằm ở Celery mà ở vòng quét vài giây trong tiến trình API
(`matching/sweeper.py`, khoá Redis để nhiều bản không quét trùng); Celery chỉ là lưới đỡ.
Beat chỉ được chạy **một** bản, tách khỏi worker: hai bản là tiền hoàn ký quỹ bị chi hai lần.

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
nghiệp vụ, vai trò chỉ là tập hợp quyền lưu ở DB và sửa được từ Console. Audit của nhân sự ghi
vào `actor_staff_id` (khác khoá ngoại với `actor_id`).

**Báo lỗi** (`core/alerts.py`): lỗi không lường trước ở API, job nền và vòng quét gửi email về `ALERT_EMAIL` (trống thì về `SMTP_USER`).
Thư chỉ có loại lỗi, chỗ lỗi, mã tra cứu; không được thêm nội dung lỗi vì hay chứa số điện thoại.

**Gói Python ghim cả `starlette`** (`fastapi` 0.136.x cho phép bản vá): từ FastAPI 0.137 `include_router` giữ router lồng nhau, làm hỏng nhãn
`/metrics` và vòng đánh dấu `deprecated` ở `app/main.py`. Workflow "An ninh gói" quét lỗ hổng hằng tuần, danh sách bỏ qua kèm lý do nằm trong đó.

**Quan sát hệ thống**: `/metrics` (Prometheus) nằm ngoài OpenAPI và ngoài cùng chuỗi middleware.
Nhãn `path` **phải** là template route — `core/metrics.route_label()` lo việc đó, đường dẫn lạ gom
vào `unmatched`; đừng gắn nhãn bằng `request.url.path`. Sentry và OpenTelemetry bật theo biến môi
trường, gói cài riêng từ `requirements-observability.txt`, thiếu gói thì cảnh báo chứ không sập.

**Contract frontend–backend sinh tự động.** Backend đổi API → chạy `make -C services/api openapi`
→ commit `packages/api-client/openapi.json` (`src/generated/` thì **không** commit). CI có job
riêng so bản sinh mới với bản đã commit, lệch là đỏ. Lý do: `apps/customer-web` từng tự đặt tên
endpoint và lệch hoàn toàn khỏi backend (`/auth/otp/request` vs `/auth/request-otp`) mà không ai
biết cho tới lúc chạy thật. Lưu ý: `apps/customer-web` **hiện vẫn gọi axios thủ công**
(`src/api/*.ts`) chứ chưa chuyển sang `@goan/api-client` — app mới thì dùng package, sửa app cũ
thì đừng thêm đường dẫn viết tay.

**Refresh token xoay vòng**: mỗi lần refresh vô hiệu token cũ, dùng lại token đã tiêu là bị thu
hồi cả phiên. Client chỉ được có đúng một lần refresh chạy tại một thời điểm — xem biến
`refreshing` trong `apps/customer-web/src/api/client.ts`, đừng bỏ.

**Hai app Expo dùng chung `packages/mobile`, và nó có vài luật riêng:**

- Gọi API qua `createApi(audience)` với đường dẫn không tiền tố; hàm này tự gắn `/rider` hoặc
  `/driver` và lo refresh token. Kiểu dữ liệu ở `src/types.ts` **chép tay** theo `openapi.json`,
  nên backend đổi schema thì phải sửa file này, `api:client` không làm giúp.
- Chữ trên giao diện bọc `tr("câu tiếng Việt")`, câu gốc là khoá; bản dịch thêm vào `i18n.en.ts`,
  thiếu thì app hiện tiếng Việt chứ không báo lỗi. Hằng số cấp module chứa chữ hoặc màu phải bọc
  `lz(() => …)`, không thì không đổi theo ngôn ngữ và sáng/tối.
- Biểu tượng chỉ lấy từ `Icon.tsx`: bản gốc vectơ ở `assets/icons/svg`, app dùng PNG kết xuất từ đó (`-mono` cho nút
  nền màu, `-on` cho mục đang chọn, `-lg` cho cỡ lớn). Hình lớn dùng `Illo.tsx`, cảnh và mảnh ghép ở `Scenery.tsx`, hình
  trên bản đồ ở `MapKit.tsx`, chung màu `ART`. Chỉ biểu tượng nhỏ có nét viền xanh đen; cảnh lớn là mảng phẳng không viền. Không vẽ mắt, má hồng,
  miệng cười lên bất cứ hình nào. Không cài thêm bộ icon ngoài.
- Màu thương hiệu lấy từ logo: xanh cổ vịt sâu `#0D4F4F` (`primary`, `brand`) và cam tươi `#F97316` (`accent`: tuyến đường, điểm
  đến, tiến độ). Không đặt chữ trắng lên cam (tương phản 2,8:1). Chữ đặt lên `primary` dùng `onPrimary`: ban ngày nút cổ vịt chữ
  trắng, ban đêm nút cam chữ đậm; nền đậm (`brand`, `danger`) dùng `onColor`. Xanh lá (`positive`) chỉ mang nghĩa tốt, xong, đang
  bật; không làm nút. Bộ logo vectơ (sáng, tối, phẳng để in, biểu tượng app) ở `docs/brand`.
- Chế độ tối là đêm cổ vịt với nút cam, không dùng nền đen với nút xanh lá (trùng Grab). Đổi nền tối thì đổi cả `DARK` trong
  `mapBase.ts`. Icon có mảng xanh đen cần thêm bản `-dk`, `Icon.tsx` tự chọn.
- Nền trời trang chủ (`sky.ts` + `RoadScene.tsx`) vẽ theo giờ mọc/lặn thật và thời tiết từ `/weather`;
  không có mạng thì chỉ theo giờ. Lời nhắc theo trời ở `weatherCare()`, chỉ nói khi có số liệu thật. Chữ trên nền lấy `sky.ink`, đừng đặt màu cứng.
- Vòng lặp `Animated.loop` một nhịp phải bọc `spin()` (`RoadScene.tsx`), không thì trên web chạy một vòng rồi đứng.
- Thư viện native mới phải `require` trễ có bắt lỗi: APK cũ nhận bản JS mới mà thiếu thư viện là sập.
- Store dùng `create` của `@goan/mobile`, không dùng `zustand` (bản ESM làm app trắng trang trên web).
- Bản đồ cứ import `react-native-maps`; `metro.config.js` của từng app tráo sang `maps.native.tsx`
  (MapLibre) hoặc `maps.web.tsx`. Hai file metro giống hệt nhau, sửa thì sửa cả hai.
- Chạy web: Metro chuyển tiếp `/api/` sang cổng 8000 vì backend chưa bật CORS. Máy thật cần
  `EXPO_PUBLIC_API_URL`; GPS nền của app tài xế cần development build, không chạy trong Expo Go.

**Tích hợp ngoài chọn bằng biến môi trường, mặc định ở `config.py` là bản giả lập**: `MAPS_PROVIDER`
(`haversine` | `osrm`), `SMS_PROVIDER` (`log` | `esms`), `PUSH_PROVIDER` (`mock` | `expo`), `WEATHER_PROVIDER` (`met_no` | `off`; giấy phép
buộc ghi nguồn trong app và khai `WEATHER_CONTACT`). Vẫn chỉ có
mock: cổng thanh toán (`domains/payments/gateway.py`), eKYC (`integrations/ekyc.py`) — vì thế bước
duyệt tay và mã kích hoạt cấp tại văn phòng là lớp kiểm tra tài xế thật duy nhất — và hoá đơn VAT.
`DEBUG=true` thì response trả `debug_otp`; `ENV` ngoài dev mà còn `DEBUG` hoặc khoá mặc định thì app
từ chối khởi động (`assert_production_safe`).

## Kiểm thử

`tests/conftest.py` cho hai lối vào: fixture `db` (SQLite in-memory, dựng lại từng test) để test
service, và fixture `api_client` chạy qua **đúng chuỗi middleware thật** để bắt lỗi tầng
middleware mà test gọi thẳng hàm không thấy. Factory sẵn: `create_rider`, `create_driver`,
`create_trip`.

Fixture autouse trong `conftest.py` **tắt** nhiều ràng buộc đang bật ở production:
`PAYMENT_MODE="in_app"`, `DRIVER_APPROVAL_REQUIRED`, `DRIVER_ACTIVATION_REQUIRED`,
`DRIVER_CONTRACT_REQUIRED`, `HANDOVER_REQUIRED`, `TRIP_COMPLETE_REQUIRE_POSITION`. Test cho hành vi
thật phải tự bật lại bằng `monkeypatch`, nếu không test xanh mà chưa chạm tới luồng đang chạy.

SQLite bỏ qua `FOR UPDATE`, nên gỡ nhầm khoá dòng thì chỉ `tests/postgres/` mới đỏ. Nhóm này tự bỏ
qua nếu không đặt `TEST_POSTGRES_URL` (Postgres đã chạy migration); CI luôn chạy.

`--strict-markers` đang bật. Marker: `unit`, `integration`, `api`, `security`, `money`, `prd`.
Nhóm `money` **không bao giờ được đỏ** — đỏ là chặn merge ngay.

Quy ước viết test (đầy đủ ở `docs/QA/TEST_STRATEGY.md`):

- Tên test bằng tiếng Việt, mô tả **hành vi**: `test_dung_lai_token_cu_thi_thu_hoi_ca_ho`.
- Mỗi test phải trả lời được **"nó đỏ khi nào?"**. Không trả lời được thì test vô nghĩa.
- Docstring ghi **vì sao**, không ghi cái gì. Ghi mã `QA-<VÙNG>-<số>` nếu có ánh xạ PRD.
- Đường đi sai được ưu tiên ngang đường đi đúng.
- Không mock service của chính mình; chỉ mock cổng thanh toán / eKYC / SMS.

## Quy ước làm việc

- **Làm thẳng trên `main`.** Chủ dự án yêu cầu commit xong là push luôn, không mở nhánh phụ và
  không chờ merge request (03/09/2026). Ngoại lệ: khi phiên làm việc được chỉ định một nhánh cụ
  thể thì theo nhánh đó.
- **Push lên `main` là triển khai production**: CI xanh thì `deploy.yml` tự cập nhật máy chủ, và
  `api` tự chạy `alembic upgrade head` khi khởi động. App Expo không đi theo: chạy tay workflow Mobile.
- Trước mỗi commit: `make -C services/api check` phải xanh.
- Đổi schema DB → có migration trong `services/api/alembic/versions/`, và `downgrade` chạy được.
- Đổi API → chạy lại `openapi` và commit `openapi.json`.
- Chạm tiền hoặc quyền → có test mang marker `money` hoặc `security`, và cập nhật
  `docs/QA/TRACEABILITY.md`.
- Không ghi PII (SĐT, CCCD, token) vào log — audit log và JSON log tự che, xem `redact()` ở `domains/audit/service.py` và `SENSITIVE_KEYS` ở `core/logging.py`.
- Trước phát hành: `make smoke` rồi `make audit`. Vai trò và quyền chặn release: `docs/QA/QA_ROLE.md`.
- Commit message, comment, docstring, tên test và thông điệp lỗi viết bằng tiếng Việt.
