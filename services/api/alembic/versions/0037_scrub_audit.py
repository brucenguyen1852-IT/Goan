"""Xoá số giấy tờ và khoá link riêng khỏi nhật ký, đóng ca trực bị mở trùng

Revision ID: 0037
Revises: 0036
"""

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "UPDATE audit_logs SET payload = jsonb_set(payload, '{national_id_number}', '\"***\"') "
            "WHERE jsonb_typeof(payload) = 'object' "
            "AND jsonb_exists(payload, 'national_id_number')"
        )
        op.execute(
            "UPDATE audit_logs SET "
            "path = regexp_replace(path, '(/t/(doi-tac/|q/)?)[^/?]+', '\\1***'), "
            "action = regexp_replace(action, '(/t/(doi-tac/|q/)?)[^/?]+', '\\1***') "
            "WHERE path LIKE '/t/%'"
        )
    op.execute(
        "UPDATE driver_online_sessions SET ended_at = (SELECT min(newer.started_at) "
        "FROM driver_online_sessions newer "
        "WHERE newer.driver_id = driver_online_sessions.driver_id "
        "AND newer.started_at > driver_online_sessions.started_at) WHERE ended_at IS NULL"
    )


def downgrade() -> None:
    pass
