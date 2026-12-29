"""create initial tables

Revision ID: 0001
Revises:
Create Date: 2026-12-29 11:16:39.966910
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Must run before any table uses the vector type.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "users",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "agent_profiles",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("travel_style", sa.String(length=50), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_agent_profiles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_profiles")),
        sa.UniqueConstraint("user_id", name=op.f("uq_agent_profiles_user_id")),
    )
    op.create_table(
        "groups",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_groups_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_groups")),
    )
    op.create_index(op.f("ix_groups_created_by"), "groups", ["created_by"], unique=False)
    op.create_table(
        "group_members",
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "owner", "member", name="role", native_enum=False, create_constraint=True, length=30
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name=op.f("fk_group_members_group_id_groups"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_group_members_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_group_members")),
        sa.UniqueConstraint("group_id", "user_id", name=op.f("uq_group_members_group_id_user_id")),
    )
    op.create_index(op.f("ix_group_members_user_id"), "group_members", ["user_id"], unique=False)
    op.create_table(
        "trips",
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("group_budget", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "planning",
                "negotiating",
                "awaiting_approval",
                "finalized",
                "failed",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            server_default="planning",
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("end_date >= start_date", name=op.f("ck_trips_dates_in_order")),
        sa.CheckConstraint("group_budget > 0", name=op.f("ck_trips_group_budget_positive")),
        sa.ForeignKeyConstraint(
            ["group_id"], ["groups.id"], name=op.f("fk_trips_group_id_groups"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trips")),
    )
    op.create_index(op.f("ix_trips_group_id"), "trips", ["group_id"], unique=False)
    op.create_table(
        "agent_memories",
        sa.Column("agent_profile_id", sa.Integer(), nullable=False),
        sa.Column("source_trip_id", sa.Integer(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column("is_shared", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["agent_profile_id"],
            ["agent_profiles.id"],
            name=op.f("fk_agent_memories_agent_profile_id_agent_profiles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_trip_id"],
            ["trips.id"],
            name=op.f("fk_agent_memories_source_trip_id_trips"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_memories")),
    )
    op.create_index(
        op.f("ix_agent_memories_agent_profile_id"),
        "agent_memories",
        ["agent_profile_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_agent_memories_source_trip_id"), "agent_memories", ["source_trip_id"], unique=False
    )
    op.create_table(
        "itinerary_versions",
        sa.Column("trip_id", sa.Integer(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "proposed",
                "superseded",
                "approved",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            server_default="proposed",
            nullable=False,
        ),
        sa.Column("group_score", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("total_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "group_score BETWEEN 0 AND 100", name=op.f("ck_itinerary_versions_group_score_range")
        ),
        sa.CheckConstraint(
            "total_cost >= 0", name=op.f("ck_itinerary_versions_total_cost_not_negative")
        ),
        sa.CheckConstraint(
            "version_number >= 1", name=op.f("ck_itinerary_versions_version_number_positive")
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_itinerary_versions_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_itinerary_versions")),
        sa.UniqueConstraint(
            "trip_id", "version_number", name=op.f("uq_itinerary_versions_trip_id_version_number")
        ),
    )
    op.create_table(
        "member_preferences",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("trip_id", sa.Integer(), nullable=True),
        sa.Column(
            "category",
            sa.Enum(
                "destination",
                "activity",
                "food",
                "pace",
                "other",
                name="category",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("value", sa.String(length=200), nullable=False),
        sa.Column(
            "sentiment",
            sa.Enum(
                "like",
                "dislike",
                name="sentiment",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("weight", sa.SmallInteger(), server_default="3", nullable=False),
        sa.Column("is_hard", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "weight BETWEEN 1 AND 5", name=op.f("ck_member_preferences_weight_range")
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_member_preferences_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_member_preferences_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_member_preferences")),
        sa.UniqueConstraint(
            "user_id",
            "trip_id",
            "category",
            "value",
            name=op.f("uq_member_preferences_user_id_trip_id_category_value"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        op.f("ix_member_preferences_trip_id"), "member_preferences", ["trip_id"], unique=False
    )
    op.create_table(
        "negotiation_rounds",
        sa.Column("trip_id", sa.Integer(), nullable=False),
        sa.Column("run_number", sa.Integer(), nullable=False),
        sa.Column("round_number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "in_progress",
                "consensus",
                "no_consensus",
                "failed",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            server_default="in_progress",
            nullable=False,
        ),
        sa.Column(
            "conflicts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("group_score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "group_score BETWEEN 0 AND 100", name=op.f("ck_negotiation_rounds_group_score_range")
        ),
        sa.CheckConstraint(
            "run_number >= 1 AND round_number >= 1",
            name=op.f("ck_negotiation_rounds_numbers_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_negotiation_rounds_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_negotiation_rounds")),
        sa.UniqueConstraint(
            "trip_id",
            "run_number",
            "round_number",
            name=op.f("uq_negotiation_rounds_trip_id_run_number_round_number"),
        ),
    )
    op.create_table(
        "trip_constraints",
        sa.Column("trip_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column(
            "type",
            sa.Enum(
                "budget",
                "dietary",
                "accessibility",
                "avoid",
                "other",
                name="type",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("numeric_value", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("text_value", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "type <> 'budget' OR (user_id IS NOT NULL AND numeric_value IS NOT NULL AND numeric_value > 0)",
            name=op.f("ck_trip_constraints_budget_is_complete"),
        ),
        sa.CheckConstraint(
            "type = 'budget' OR text_value IS NOT NULL",
            name=op.f("ck_trip_constraints_text_is_present"),
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_trip_constraints_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_trip_constraints_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trip_constraints")),
    )
    op.create_index(
        op.f("ix_trip_constraints_trip_id"), "trip_constraints", ["trip_id"], unique=False
    )
    op.create_index(
        op.f("ix_trip_constraints_user_id"), "trip_constraints", ["user_id"], unique=False
    )
    op.create_index(
        "uq_trip_constraints_one_budget",
        "trip_constraints",
        ["trip_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("type = 'budget'"),
    )
    op.create_table(
        "agent_proposals",
        sa.Column("round_id", sa.Integer(), nullable=False),
        sa.Column("agent_profile_id", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["agent_profile_id"],
            ["agent_profiles.id"],
            name=op.f("fk_agent_proposals_agent_profile_id_agent_profiles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["round_id"],
            ["negotiation_rounds.id"],
            name=op.f("fk_agent_proposals_round_id_negotiation_rounds"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_proposals")),
        sa.UniqueConstraint(
            "round_id",
            "agent_profile_id",
            name=op.f("uq_agent_proposals_round_id_agent_profile_id"),
        ),
    )
    op.create_index(
        op.f("ix_agent_proposals_agent_profile_id"),
        "agent_proposals",
        ["agent_profile_id"],
        unique=False,
    )
    op.create_table(
        "itinerary_approvals",
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "approved",
                "changes_requested",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column("satisfaction_score", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "satisfaction_score BETWEEN 0 AND 100",
            name=op.f("ck_itinerary_approvals_satisfaction_range"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_itinerary_approvals_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["itinerary_versions.id"],
            name=op.f("fk_itinerary_approvals_version_id_itinerary_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_itinerary_approvals")),
        sa.UniqueConstraint(
            "version_id", "user_id", name=op.f("uq_itinerary_approvals_version_id_user_id")
        ),
    )
    op.create_index(
        op.f("ix_itinerary_approvals_user_id"), "itinerary_approvals", ["user_id"], unique=False
    )
    op.create_table(
        "itinerary_items",
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("day_number", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("estimated_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.CheckConstraint("day_number >= 1", name=op.f("ck_itinerary_items_day_number_positive")),
        sa.CheckConstraint("end_time > start_time", name=op.f("ck_itinerary_items_times_in_order")),
        sa.CheckConstraint(
            "estimated_cost >= 0", name=op.f("ck_itinerary_items_estimated_cost_not_negative")
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["itinerary_versions.id"],
            name=op.f("fk_itinerary_items_version_id_itinerary_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_itinerary_items")),
    )
    op.create_index(
        op.f("ix_itinerary_items_version_id"), "itinerary_items", ["version_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_itinerary_items_version_id"), table_name="itinerary_items")
    op.drop_table("itinerary_items")
    op.drop_index(op.f("ix_itinerary_approvals_user_id"), table_name="itinerary_approvals")
    op.drop_table("itinerary_approvals")
    op.drop_index(op.f("ix_agent_proposals_agent_profile_id"), table_name="agent_proposals")
    op.drop_table("agent_proposals")
    op.drop_index(
        "uq_trip_constraints_one_budget",
        table_name="trip_constraints",
        postgresql_where=sa.text("type = 'budget'"),
    )
    op.drop_index(op.f("ix_trip_constraints_user_id"), table_name="trip_constraints")
    op.drop_index(op.f("ix_trip_constraints_trip_id"), table_name="trip_constraints")
    op.drop_table("trip_constraints")
    op.drop_table("negotiation_rounds")
    op.drop_index(op.f("ix_member_preferences_trip_id"), table_name="member_preferences")
    op.drop_table("member_preferences")
    op.drop_table("itinerary_versions")
    op.drop_index(op.f("ix_agent_memories_source_trip_id"), table_name="agent_memories")
    op.drop_index(op.f("ix_agent_memories_agent_profile_id"), table_name="agent_memories")
    op.drop_table("agent_memories")
    op.drop_index(op.f("ix_trips_group_id"), table_name="trips")
    op.drop_table("trips")
    op.drop_index(op.f("ix_group_members_user_id"), table_name="group_members")
    op.drop_table("group_members")
    op.drop_index(op.f("ix_groups_created_by"), table_name="groups")
    op.drop_table("groups")
    op.drop_table("agent_profiles")
    op.drop_table("users")
