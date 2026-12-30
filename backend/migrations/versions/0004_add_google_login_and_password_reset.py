"""add google login and password reset

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-30 21:50:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=True)
    op.add_column("users", sa.Column("google_id", sa.String(255), nullable=True))
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("session_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column(
        "users", sa.Column("reset_requested_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_unique_constraint(op.f("uq_users_google_id"), "users", ["google_id"])
    op.create_check_constraint(
        op.f("ck_users_can_log_in"), "users", "password_hash IS NOT NULL OR google_id IS NOT NULL"
    )


def downgrade() -> None:
    # Members who only use Google get a password that never matches, instead of being deleted.
    op.execute("UPDATE users SET password_hash = '!' WHERE password_hash IS NULL")
    op.drop_constraint(op.f("ck_users_can_log_in"), "users", type_="check")
    op.drop_constraint(op.f("uq_users_google_id"), "users", type_="unique")
    op.drop_column("users", "reset_requested_at")
    op.drop_column("users", "session_version")
    op.drop_column("users", "email_verified")
    op.drop_column("users", "google_id")
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=False)
