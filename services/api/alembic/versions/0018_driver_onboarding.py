"""Đăng ký – xác minh – kích hoạt tài xế; email và điều khoản của người dùng

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email", sa.String(length=255), nullable=True))
    op.add_column(
        "users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "driver_applications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("national_id_enc", sa.String(length=255), nullable=False),
        sa.Column("national_id_last4", sa.String(length=4), nullable=False),
        sa.Column("date_of_birth", sa.String(length=10), nullable=True),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("license_class", sa.String(length=10), nullable=False),
        sa.Column("license_number", sa.String(length=50), nullable=False),
        sa.Column("license_years", sa.Integer(), nullable=False),
        sa.Column("area", sa.String(length=80), nullable=False),
        sa.Column("docs", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="submitted"),
        sa.Column("staff_note", sa.Text(), nullable=True),
        sa.Column("video_room_url", sa.String(length=255), nullable=True),
        sa.Column("video_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("video_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("video_verified_by", sa.Uuid(), nullable=True),
        sa.Column("appointment_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checklist", sa.JSON(), nullable=False),
        sa.Column("checklist_by", sa.Uuid(), nullable=True),
        sa.Column("activation_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_driver_applications_status", "driver_applications", ["status", "created_at"]
    )
    op.create_table(
        "driver_activation_codes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "application_id",
            sa.Uuid(),
            sa.ForeignKey("driver_applications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("issued_by", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_driver_activation_codes_application_id", "driver_activation_codes", ["application_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_driver_activation_codes_application_id", table_name="driver_activation_codes")
    op.drop_table("driver_activation_codes")
    op.drop_index("ix_driver_applications_status", table_name="driver_applications")
    op.drop_table("driver_applications")
    op.drop_column("users", "terms_accepted_at")
    op.drop_column("users", "email")
