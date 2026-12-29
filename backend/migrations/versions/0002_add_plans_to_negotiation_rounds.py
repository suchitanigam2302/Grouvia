"""add plans to negotiation rounds

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-29 12:21:20.962128
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "negotiation_rounds",
        sa.Column(
            "plans",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("negotiation_rounds", "plans")
