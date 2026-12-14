import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.vehicle.base import AdapterType
from app.database.base import Base

# JSONB on PostgreSQL, generic JSON elsewhere (tests use SQLite).
JsonType = JSON().with_variant(JSONB(), "postgresql")


class ActionStatus(StrEnum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    REJECTED = "REJECTED"


class VehicleActionHistory(Base):
    """Audit trail of vehicle control requests.

    - ``parameters``/``result`` hold only sanitized, non-secret data.
    - FKs are RESTRICT: history is never removed by an implicit cascade. Vehicle
      deletion removes its history explicitly in the service (documented policy).
    - ``completed_at`` is NULL exactly while the status is PENDING (CHECK).
    """

    __tablename__ = "vehicle_action_history"
    __table_args__ = (
        CheckConstraint(
            "(status = 'PENDING') = (completed_at IS NULL)", name="completed_iff_not_pending"
        ),
        Index("ix_vehicle_action_history_vehicle_created", "vehicle_id", "created_at"),
        Index("ix_vehicle_action_history_user_created", "user_id", "created_at"),
        # Small partial index used to detect stuck PENDING records.
        Index(
            "ix_vehicle_action_history_pending",
            "created_at",
            postgresql_where=text("status = 'PENDING'"),
            sqlite_where=text("status = 'PENDING'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False)
    adapter_type: Mapped[AdapterType] = mapped_column(
        Enum(
            AdapterType, name="adapter_type", native_enum=False, create_constraint=True, length=20
        ),
        nullable=False,
    )
    status: Mapped[ActionStatus] = mapped_column(
        Enum(
            ActionStatus, name="action_status", native_enum=False, create_constraint=True, length=20
        ),
        nullable=False,
    )
    result: Mapped[dict[str, Any] | None] = mapped_column(JsonType)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
