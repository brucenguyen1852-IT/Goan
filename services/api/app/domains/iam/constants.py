from __future__ import annotations

WILDCARD = "*"

PERMISSIONS: dict[str, str] = {
    "iam:staff:read": "Xem danh sách nhân sự nội bộ",
    "iam:staff:write": "Tạo, sửa, vô hiệu hoá nhân sự nội bộ",
    "iam:role:read": "Xem vai trò và ma trận quyền",
    "audit:log:read": "Đọc nhật ký thao tác",
    "user:profile:read": "Xem hồ sơ khách/tài xế (dữ liệu đã che)",
    "user:account:erase": "Xoá tài khoản theo yêu cầu của khách hoặc tài xế (không khôi phục được)",
    "pii:phone:read": "Xem số điện thoại đầy đủ để gọi lại (có lý do, bị ghi log)",
    "pii:full:read": "Xem số điện thoại và CCCD đầy đủ (có lý do, bị ghi log)",
    "auth:otp:read": "Đọc mã đăng nhập khi hệ thống chưa tự gửi được",
    "safety:alert:handle": "Nhận và đóng cảnh báo SOS",
    "ops:fleet:read": "Xem bản đồ đội xe thời gian thực",
    "trip:trip:read_all": "Xem mọi chuyến",
    "trip:trip:assign": "Gán tài xế thủ công cho chuyến",
    "trip:trip:cancel": "Huỷ chuyến thay người dùng",
    "driver:profile:read": "Xem hồ sơ tài xế",
    "driver:profile:approve": "Duyệt / từ chối hồ sơ và eKYC",
    "driver:account:lock": "Khoá hoặc mở khoá tài khoản tài xế",
    "risk:queue:read": "Xem hàng đợi review gian lận và bằng chứng",
    "risk:penalty:propose": "Đề xuất phạt hoặc khoá (vai trò maker)",
    "risk:penalty:approve": "Duyệt đề xuất phạt hoặc khoá (vai trò checker)",
    "finance:reconciliation:read": "Xem báo cáo đối soát",
    "finance:wallet:read": "Xem ví và ký quỹ của tài xế",
    "finance:payout:create": "Tạo lệnh chi (maker)",
    "finance:payout:approve": "Duyệt lệnh chi (checker)",
    "finance:escrow_refund:approve": "Duyệt hoàn ký quỹ",
    "pricing:rule:write": "Sửa bảng giá và duyệt voucher (cần thêm tên trong danh sách người sửa giá)",
    "pricing:promo:write": "Tạo, sửa voucher và khuyến mãi (chạy sau khi người sửa giá duyệt)",
    "pricing:editor:manage": "Chỉ định ai được sửa giá",
    "partner:partner:read": "Xem hồ sơ đối tác",
    "partner:partner:write": "Tạo, sửa hồ sơ đối tác và hoa hồng",
    "partner:commission:read": "Xem hoa hồng và kỳ chi trả đối tác",
    "support:conversation:read_own": "Xem hội thoại được phân công",
    "support:conversation:read_all": "Xem mọi hội thoại",
    "support:ticket:write": "Tạo và xử lý ticket",
    "support:refund:approve": "Duyệt hoàn tiền trong hạn mức",
    "analytics:report:read": "Xem báo cáo KPI và unit economics",
}

BOSS = "super_admin"
CALL_CENTER = "call_center"
HR = "hr"

ROLES: dict[str, tuple[str, tuple[str, ...]]] = {
    BOSS: ("Boss", (WILDCARD,)),
    CALL_CENTER: (
        "Tổng đài",
        (
            "support:conversation:read_all",
            "support:ticket:write",
            "safety:alert:handle",
            "ops:fleet:read",
            "trip:trip:read_all",
            "trip:trip:assign",
            "trip:trip:cancel",
            "user:profile:read",
            "pii:phone:read",
            "auth:otp:read",
        ),
    ),
    HR: (
        "Nhân sự",
        (
            "driver:profile:read",
            "driver:profile:approve",
            "driver:account:lock",
            "support:ticket:write",
            "user:profile:read",
            "pii:phone:read",
            "pii:full:read",
        ),
    ),
}

LEGACY_ROLES = {
    "ops_manager": CALL_CENTER,
    "dispatcher": CALL_CENTER,
    "cs_agent": CALL_CENTER,
    "cs_lead": CALL_CENTER,
    "driver_ops": HR,
}
