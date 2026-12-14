"""reminders

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-14

In-app reminders (Task 6). Owner decisions: five reminder types, optional
vehicle link that is unlinked (SET NULL) when the vehicle is deleted,
confirmed hard delete, remind_at stored as an absolute UTC instant.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def upgrade() -> None:
    op.create_table(
        "reminders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=True),
        sa.Column(
            "reminder_type",
            _enum(
                "reminder_type", "GENERAL", "MAINTENANCE", "FUEL_CHARGE", "APPOINTMENT", "DOCUMENT"
            ),
            nullable=False,
        ),
        sa.Column("remind_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            _enum("reminder_status", "PENDING", "COMPLETED", "CANCELLED"),
            server_default="PENDING",
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "(status = 'COMPLETED') = (completed_at IS NOT NULL)",
            name=op.f("ck_reminders_completed_at_iff_completed"),
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_reminders_owner_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_id"],
            ["vehicles.id"],
            name=op.f("fk_reminders_vehicle_id_vehicles"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminders")),
    )
    op.create_index(
        "ix_reminders_owner_status_remind_at", "reminders", ["owner_id", "status", "remind_at"]
    )
    op.create_index("ix_reminders_vehicle_id", "reminders", ["vehicle_id"])


def downgrade() -> None:
    op.drop_index("ix_reminders_vehicle_id", table_name="reminders")
    op.drop_index("ix_reminders_owner_status_remind_at", table_name="reminders")
    op.drop_table("reminders")
