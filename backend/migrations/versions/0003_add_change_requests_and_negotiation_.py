"""add change requests and negotiation problems

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-29 15:06:47.413346
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "itinerary_approvals",
        sa.Column(
            "rejected_activities",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "negotiation_rounds",
        sa.Column(
            "blockers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column("negotiation_rounds", sa.Column("problem", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("negotiation_rounds", "problem")
    op.drop_column("negotiation_rounds", "blockers")
    op.drop_column("itinerary_approvals", "rejected_activities")
