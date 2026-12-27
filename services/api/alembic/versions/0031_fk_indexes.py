"""Chỉ mục cho khoá ngoại hay tra cứu

Postgres không tự tạo chỉ mục cho khoá ngoại: tìm giao dịch theo chuyến hay mục nghi vấn theo tài xế
đều đọc cả bảng, bảng càng lớn càng chậm.

Revision ID: 0031
Revises: 0030
"""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

COLUMNS = [
    ("bank_transfers", "driver_id"),
    ("bank_transfers", "order_id"),
    ("driver_online_sessions", "driver_id"),
    ("escrow_transactions", "trip_id"),
    ("fraud_incidents", "trip_id"),
    ("fraud_review_queue", "driver_id"),
    ("incentive_awards", "trip_id"),
    ("incentive_awards", "wallet_transaction_id"),
    ("marketing_subsidies", "trip_id"),
    ("marketing_subsidies", "zone_id"),
    ("messages", "sender_user_id"),
    ("partner_commissions", "partner_id"),
    ("partner_commissions", "trip_id"),
    ("payments", "rider_id"),
    ("promotions", "owner_user_id"),
    ("referral_rewards", "reward_promotion_id"),
    ("referral_rewards", "trip_id"),
    ("rider_orders", "promotion_id"),
    ("safety_alerts", "raised_by"),
    ("safety_alerts", "trip_id"),
    ("satellite_zones", "partner_id"),
    ("support_tickets", "conversation_id"),
    ("trip_ratings", "rider_id"),
    ("trips", "fare_table_id"),
    ("trips", "preferred_driver_id"),
    ("trips", "restaurant_partner_id"),
    ("voucher_transfers", "from_user_id"),
    ("voucher_transfers", "to_user_id"),
    ("wallet_transactions", "trip_id"),
]


def upgrade() -> None:
    for table, column in COLUMNS:
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table, column in reversed(COLUMNS):
        op.drop_index(f"ix_{table}_{column}", table_name=table)
