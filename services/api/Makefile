.PHONY: install dev lint fmt type check migrate seed openapi smoke audit chain signup marketing inbox fleet livecard books payroll invoices hourly say party \
	secrets-init secrets-new secrets-edit secrets-decrypt secrets-add-key secrets-check

install:
	pip install -r requirements.txt

dev:
	uvicorn app.main:app --reload --port 8000

lint:
	ruff check app scripts alembic
	ruff format --check app scripts alembic

fmt:
	ruff check --fix app scripts alembic
	ruff format app scripts alembic

type:
	mypy app

check: lint type secrets-check

migrate:
	alembic upgrade head

seed:
	python -m scripts.seed

openapi:
	python scripts/export_openapi.py ../../packages/api-client/openapi.json

# Smoke test end-to-end trên server đang chạy. QA chạy trước mỗi release.
smoke:
	python -m scripts.smoke_e2e

# Nối chuyến, nhắc đăng kiểm, thưởng mã, báo mã người đi. Cần server đang chạy.
chain:
	python -m scripts.chain_e2e

hourly:
	python -m scripts.hourly_e2e

# Tài xế gửi hồ sơ quét từ giấy tờ, Console xem và hẹn lên văn phòng. Cần server đang chạy.
signup:
	python -m scripts.driver_signup_e2e

# Nói để đặt: bộ câu thử, lượt câu để dành, quyền riêng tư của /geo/say. Cần server đang chạy.
say:
	python -m scripts.say_e2e

# Marketing: đo theo kênh, đăng Facebook (máy chủ giả), xin đồng ý, gửi khách. Cần server đang chạy.
marketing:
	python -m scripts.marketing_e2e

# Hộp thông báo của app khách: ai nhận, ai không, gỡ tin, hết hạn, số liệu, 1.000 khách. Cần server đang chạy với Postgres.
inbox:
	python -m scripts.inbox_e2e

# Bản đồ trực tiếp, đổi tài xế, chuyển phòng Console. Cần server đang chạy với CONSOLE_HOSTS; tự mở tiến trình thứ hai.
fleet:
	python -m scripts.fleet_e2e

livecard:  ## Thẻ chuyến trên màn hình khoá: tự mở hai tiến trình API, FCM và Expo giả
	python -m scripts.live_card_e2e

# Sổ sách: dựng bốn năm công ty qua API, so với số tính tay và SQL thô, khoá sổ, sao kê, đề xuất. Tự dựng cơ sở dữ liệu và máy chủ riêng rồi dọn.
books:
	python -m scripts.books_e2e

# Chấm công và lương: từng nấc thuế, trần, sàn, nghỉ phép, khoá tháng, so với số tính tay. Tự dựng cơ sở dữ liệu và máy chủ có đồng hồ chỉnh được.
payroll:
	python -m scripts.payroll_e2e

invoices:
	python -m scripts.invoice_e2e

# Gói tiệc: 30 khách đặt cùng lúc, chốt cước cao thấp, huỷ, tìm lại, hoàn tiền, sổ quỹ. Cần Postgres, tự dựng cơ sở dữ liệu và máy chủ riêng rồi dọn.
party:
	python -m scripts.party_e2e

# Quét ngang toàn bộ bề mặt API: mọi endpoint, mọi vai trò, cả trường hợp phải bị từ chối.
audit:
	python -m scripts.api_audit
	python -m scripts.company_audit

# --- Quản lý secret: SOPS + age (P0-11) -----------------------------------------------
# File .enc nằm trong repo và được review như mã. Khoá riêng KHÔNG bao giờ vào repo.
SOPS ?= sops
AGE_KEY_FILE ?= $(HOME)/.config/goan/age.key
ENV ?= staging

# Chặn secret lọt vào repo. Chạy trong `make check` và trong CI.
secrets-check:
	python scripts/check_secrets.py

# Lần đầu: sinh khoá cho máy này và ghi khoá công khai vào .sops.yaml.
secrets-init:
	@mkdir -p $(dir $(AGE_KEY_FILE))
	@test -f $(AGE_KEY_FILE) || age-keygen -o $(AGE_KEY_FILE)
	@chmod 600 $(AGE_KEY_FILE)
	@python scripts/sops_keys.py add "$$(age-keygen -y $(AGE_KEY_FILE))"
	@echo "Khoá riêng: $(AGE_KEY_FILE) — KHÔNG commit, KHÔNG gửi qua chat."
	@echo "Khoá công khai đã ghi vào .sops.yaml. Commit .sops.yaml rồi nhờ người trong đội mã hoá lại các file .enc."

# Thêm người vào đội: make secrets-add-key PUB=age1...
secrets-add-key:
	@test -n "$(PUB)" || (echo "Thiếu PUB=age1..." && exit 1)
	@python scripts/sops_keys.py add "$(PUB)"
	@echo "Đã thêm. Chạy lại secrets-edit cho từng môi trường để mã hoá lại bằng danh sách khoá mới."

# Tạo file secret cho một môi trường mới, bắt đầu từ .env.example.
secrets-new:
	@test ! -f .env.$(ENV).enc || (echo ".env.$(ENV).enc đã tồn tại" && exit 1)
	cp .env.example .env.$(ENV).enc
	SOPS_AGE_KEY_FILE=$(AGE_KEY_FILE) $(SOPS) --config ../../.sops.yaml \
		--input-type dotenv --output-type dotenv -e -i .env.$(ENV).enc
	@echo "Đã tạo .env.$(ENV).enc. Sửa giá trị thật bằng: make secrets-edit ENV=$(ENV)"

# Sửa secret: mở editor với nội dung đã giải mã, lưu xong tự mã hoá lại.
secrets-edit:
	SOPS_AGE_KEY_FILE=$(AGE_KEY_FILE) $(SOPS) --config ../../.sops.yaml \
		--input-type dotenv --output-type dotenv .env.$(ENV).enc

# Ghi ra .env dùng được để chạy. File này đã gitignore.
secrets-decrypt:
	SOPS_AGE_KEY_FILE=$(AGE_KEY_FILE) $(SOPS) --config ../../.sops.yaml \
		--input-type dotenv --output-type dotenv -d .env.$(ENV).enc > .env
	@echo "Đã ghi .env từ .env.$(ENV).enc"
