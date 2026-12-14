"""vehicle action history

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14

Audit trail for simulated vehicle control actions. FKs are RESTRICT so that
history is never removed by an implicit cascade.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def upgrade() -> None:
    op.create_table(
        "vehicle_action_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("parameters", _JSON, nullable=False),
        sa.Column(
            "adapter_type",
            _enum("adapter_type", "SIMULATOR", "ANDROID", "OBD2", "OEM"),
            nullable=False,
        ),
        sa.Column(
            "status",
            _enum("action_status", "PENDING", "SUCCESS", "FAILED", "REJECTED"),
            nullable=False,
        ),
        sa.Column("result", _JSON, nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(status = 'PENDING') = (completed_at IS NULL)",
            name=op.f("ck_vehicle_action_history_completed_iff_not_pending"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_vehicle_action_history_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_id"],
            ["vehicles.id"],
            name=op.f("fk_vehicle_action_history_vehicle_id_vehicles"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicle_action_history")),
    )
    op.create_index(
        "ix_vehicle_action_history_vehicle_created",
        "vehicle_action_history",
        ["vehicle_id", "created_at"],
    )
    op.create_index(
        "ix_vehicle_action_history_user_created",
        "vehicle_action_history",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_vehicle_action_history_pending",
        "vehicle_action_history",
        ["created_at"],
        postgresql_where=sa.text("status = 'PENDING'"),
        sqlite_where=sa.text("status = 'PENDING'"),
    )


def downgrade() -> None:
    op.drop_index("ix_vehicle_action_history_pending", table_name="vehicle_action_history")
    op.drop_index("ix_vehicle_action_history_user_created", table_name="vehicle_action_history")
    op.drop_index("ix_vehicle_action_history_vehicle_created", table_name="vehicle_action_history")
    op.drop_table("vehicle_action_history")
