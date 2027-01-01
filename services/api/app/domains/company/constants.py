INCOME = "income"
EXPENSE = "expense"
SALARY = "salary"

CATEGORIES: dict[str, tuple[str, str]] = {
    "capital": (INCOME, "Vốn góp"),
    "loan": (INCOME, "Tiền vay"),
    "other_income": (INCOME, "Thu khác"),
    SALARY: (EXPENSE, "Lương thực trả"),
    "payroll_tax": (EXPENSE, "Bảo hiểm xã hội và thuế của lương"),
    "vat_tax": (EXPENSE, "Nộp thuế GTGT"),
    "cit_tax": (EXPENSE, "Nộp thuế thu nhập doanh nghiệp"),
    "tax": (EXPENSE, "Thuế, phí khác"),
    "insurance": (EXPENSE, "Bảo hiểm xe và chuyến"),
    "incident": (EXPENSE, "Đền bù sự cố"),
    "tech": (EXPENSE, "Máy chủ, tin nhắn, phần mềm"),
    "marketing": (EXPENSE, "Quảng cáo, in ấn"),
    "office": (EXPENSE, "Văn phòng, điện thoại"),
    "legal": (EXPENSE, "Luật sư, kế toán thuê ngoài"),
    "loan_interest": (EXPENSE, "Lãi tiền vay"),
    "loan_repay": (EXPENSE, "Trả nợ gốc tiền vay"),
    "capital_out": (EXPENSE, "Trả lại vốn góp"),
    "other_expense": (EXPENSE, "Chi khác"),
    "transfer_in": (INCOME, "Nhận từ quỹ khác"),
    "transfer_out": (EXPENSE, "Chuyển sang quỹ khác"),
    "bank_in": (INCOME, "Tiền về tài khoản"),
    "bank_refund": (EXPENSE, "Trả lại tiền chuyển nhầm"),
    "debt_cash_in": (INCOME, "Tài xế nộp công nợ"),
    "order_in": (INCOME, "Khách trả tiền gói tiệc"),
    "order_refund": (EXPENSE, "Hoàn tiền gói tiệc"),
    "driver_payout": (EXPENSE, "Trả tiền ví cho tài xế"),
    "escrow_refund": (EXPENSE, "Hoàn ký quỹ cho tài xế"),
    "partner_paid": (EXPENSE, "Trả hoa hồng cho quán"),
}
SYSTEM_ONLY = frozenset(
    {
        "transfer_in",
        "transfer_out",
        "bank_in",
        "bank_refund",
        "debt_cash_in",
        "order_in",
        "order_refund",
        "driver_payout",
        "escrow_refund",
        "partner_paid",
    }
)
NOT_PROFIT = SYSTEM_ONLY | {"capital", "loan", "loan_repay", "capital_out", "vat_tax", "cit_tax"}
BILLABLE = frozenset(CATEGORIES) - NOT_PROFIT - {SALARY}

FLOW_LABELS: dict[str, tuple[str, str]] = {
    "commission": (INCOME, "Hoa hồng từ chuyến"),
    "orders": (INCOME, "Bán thẻ quà, hội viên, gói tiệc"),
    "penalties": (INCOME, "Phạt trừ vào ký quỹ tài xế"),
    "discounts": (EXPENSE, "Voucher, gói tiệc trả thay khách"),
    "partner_commission": (EXPENSE, "Hoa hồng cho quán"),
    "driver_bonus": (EXPENSE, "Thưởng tài xế"),
}

COST_GROUPS: dict[str, tuple[str, tuple[str, ...]]] = {
    "a": ("Chi phí nguyên vật liệu, nhiên liệu, năng lượng, hàng hoá", ()),
    "b": ("Chi phí tiền lương, phụ cấp, bảo hiểm bắt buộc", (SALARY, "payroll_tax")),
    "c": ("Chi phí khấu hao tài sản cố định", ()),
    "d": (
        "Chi phí dịch vụ mua ngoài",
        (
            "driver_share",
            "driver_bonus",
            "partner_commission",
            "insurance",
            "tech",
            "marketing",
            "office",
            "legal",
        ),
    ),
    "đ": ("Chi phí trả lãi tiền vay", ("loan_interest",)),
    "e": ("Chi phí khác", ("incident", "tax", "other_expense")),
}

FUND_SEEDS: tuple[tuple[str, str, bool], ...] = (
    ("Tiền mặt", "cash", True),
    ("Tài khoản công ty", "bank", True),
    ("Tài khoản giữ ký quỹ", "escrow", False),
    ("Tiền tạm ứng", "advance", False),
)

DEPARTMENTS: dict[str, tuple[str, str]] = {
    "management": ("Điều hành", "iam:staff:write"),
    "accounting": ("Kế toán", "company:ledger:write"),
    "people": ("Nhân sự", "driver:profile:approve"),
    "legal": ("Pháp chế, hành chính", "company:document:write"),
    "sales": ("Kinh doanh", "company:lead:write"),
    "marketing": ("Marketing", "company:marketing:write"),
    "call_center": ("Tổng đài", "support:conversation:read_all"),
    "tech": ("Kỹ thuật", "iam:staff:write"),
}

DOCUMENT_REMIND_DAYS = (30, 14, 7, 3, 1, 0)

STARTER_TASKS: tuple[tuple[str, str, str, str], ...] = (
    (
        "legal-form",
        "legal",
        "Hỏi luật sư: hộ kinh doanh hay công ty, đăng ký mã ngành nào",
        "Dịch vụ lái hộ chưa có quy định riêng. Mang theo điều khoản trong app, chính sách dữ liệu và hợp đồng tài xế.",
    ),
    (
        "register",
        "legal",
        "Nộp hồ sơ đăng ký doanh nghiệp",
        "Nhận giấy đăng ký và mã số thuế. Ghi vào mục Giấy tờ công ty, rồi điền các dòng COMPANY_ trên máy chủ.",
    ),
    (
        "capital",
        "accounting",
        "Góp đủ vốn điều lệ",
        "Luật Doanh nghiệp 2020 cho 90 ngày từ ngày cấp giấy đăng ký. Chuyển vào tài khoản công ty và ghi vào Thu chi, loại Vốn góp.",
    ),
    (
        "bank",
        "accounting",
        "Mở hai tài khoản ngân hàng đứng tên công ty",
        "Một tài khoản thu chi, một tài khoản chỉ giữ ký quỹ của tài xế. Ký quỹ không phải tiền của công ty.",
    ),
    (
        "accountant",
        "accounting",
        "Thuê kế toán dịch vụ",
        "Giao: khai thuế, chữ ký số, hoá đơn điện tử, sổ sách. Hỏi luôn GoAn có phải khấu trừ thuế thay tài xế không.",
    ),
    (
        "insurance",
        "legal",
        "Xin báo giá bảo hiểm của ít nhất 3 hãng",
        "Hỏi bằng văn bản: xe của khách, bên thứ ba, tài xế, và lúc tài xế lái một mình. Chưa ký thì không được nói là có bảo hiểm.",
    ),
    (
        "contracts",
        "legal",
        "Luật sư duyệt hợp đồng tài xế và điều khoản",
        "Hỏi rõ tài xế là đối tác hay người lao động, và ai đền khi trầy xước, mất đồ, phạt nguội.",
    ),
    (
        "ecommerce",
        "legal",
        "Hỏi nghĩa vụ theo Luật Thương mại điện tử 2025",
        "GoAn có phải nền tảng trung gian không, phải đăng ký hay thông báo gì.",
    ),
    (
        "privacy",
        "legal",
        "Hỏi hồ sơ bảo vệ dữ liệu cá nhân",
        "GoAn giữ CCCD, ảnh mặt và vị trí. Luật 91/2025 cho doanh nghiệp nhỏ hoãn một số việc nhưng có ngoại lệ với dữ liệu nhạy cảm: hỏi luật sư GoAn thuộc bên nào.",
    ),
    (
        "social-insurance",
        "people",
        "Hỏi kế toán về bảo hiểm xã hội",
        "Có người lao động đầu tiên thì hồ sơ nộp trong 30 ngày. Hỏi thêm giám đốc không nhận lương có phải đóng không.",
    ),
    (
        "first-hire",
        "people",
        "Ký hợp đồng lao động trước ngày đi làm",
        "Chỉ tuyển khi việc thật sự quá tải. Ghi hồ sơ ở mục Nhân viên và lương, rồi mới cấp tài khoản Console.",
    ),
    (
        "drivers",
        "people",
        "Tuyển 10 tài xế quen biết",
        "Gặp mặt từng người, kiểm tra bằng lái, làm đủ bước kích hoạt tại văn phòng.",
    ),
    (
        "test-trips",
        "call_center",
        "Chạy 10 chuyến thử với xe thật",
        "Theo bảng 10 chuyến trong tài liệu hướng dẫn hoàn thiện. Số tiền phải khớp giữa hai máy và Console.",
    ),
    (
        "shift",
        "call_center",
        "Xếp lịch trực SOS và hỗ trợ",
        "Mỗi giờ có tài xế chạy phải có một người nghe máy. Ghi tên và số người trực dự phòng.",
    ),
    (
        "garages",
        "sales",
        "Chào mời 5 gara",
        "Thêm vào mục Đang chào mời, đặt ngày gọi lại cho từng nơi.",
    ),
    (
        "restaurants",
        "sales",
        "Chào mời 3 quán gần nhau",
        "Gần nhau để một tài xế phủ được. Tháng đầu chưa hứa phần trăm.",
    ),
    (
        "first-customers",
        "marketing",
        "Nhắn riêng 30 người quen có ô tô",
        "Hỏi hạn đăng kiểm và đặt lịch luôn, không gửi link suông.",
    ),
    (
        "otp",
        "tech",
        "Bật gửi mã đăng nhập qua Zalo hoặc SMS",
        "Cần giấy đăng ký doanh nghiệp. Làm theo mục 8 trong tài liệu hướng dẫn hoàn thiện.",
    ),
    (
        "stores",
        "tech",
        "Đưa app lên Google Play và App Store",
        "Đăng ký tài khoản tổ chức, cần số D-U-N-S.",
    ),
    (
        "go-live",
        "management",
        "Quyết định nhận khách lạ",
        "Chỉ nhận khi đã xong: pháp nhân, hợp đồng, bảo hiểm, chạy thử và lịch trực.",
    ),
)
