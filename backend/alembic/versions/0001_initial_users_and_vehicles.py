"""initial users and vehicles

Revision ID: 0001
Revises:
Create Date: 2026-12-14

Minimal foundation schema. Further BA tables (conversations, reminders,
favorite_places, ...) are added by later migrations with their modules.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column(
            "timezone", sa.String(length=64), server_default="Asia/Ho_Chi_Minh", nullable=False
        ),
        sa.Column("preferred_language", sa.String(length=10), server_default="vi", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_table(
        "vehicles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("make", sa.String(length=60), nullable=True),
        sa.Column("model", sa.String(length=60), nullable=True),
        sa.Column("year", sa.SmallInteger(), nullable=True),
        sa.Column(
            "fuel_type",
            _enum("fuel_type", "GASOLINE", "DIESEL", "HYBRID", "PHEV", "EV", "OTHER"),
            nullable=False,
        ),
        sa.Column("tank_capacity_l", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("battery_capacity_kwh", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column(
            "adapter_type",
            _enum("adapter_type", "SIMULATOR", "ANDROID", "OBD2", "OEM"),
            nullable=False,
        ),
        sa.Column(
            "connection_status",
            _enum("connection_status", "CONNECTED", "DISCONNECTED", "ERROR"),
            server_default="DISCONNECTED",
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "battery_capacity_kwh IS NULL OR battery_capacity_kwh > 0",
            name=op.f("ck_vehicles_battery_capacity_positive"),
        ),
        sa.CheckConstraint(
            "tank_capacity_l IS NULL OR tank_capacity_l > 0",
            name=op.f("ck_vehicles_tank_capacity_positive"),
        ),
        sa.CheckConstraint(
            "year IS NULL OR (year BETWEEN 1900 AND 2100)", name=op.f("ck_vehicles_year_range")
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_vehicles_owner_id_users"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicles")),
    )
    op.create_index(op.f("ix_vehicles_owner_id"), "vehicles", ["owner_id"], unique=False)
    op.create_index(
        "uq_vehicles_owner_active",
        "vehicles",
        ["owner_id"],
        unique=True,
        postgresql_where=sa.text("is_active"),
        sqlite_where=sa.text("is_active"),
    )


def downgrade() -> None:
    op.drop_index("uq_vehicles_owner_active", table_name="vehicles")
    op.drop_index(op.f("ix_vehicles_owner_id"), table_name="vehicles")
    op.drop_table("vehicles")
    op.drop_table("users")
