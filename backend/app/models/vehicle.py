import uuid
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.adapters.vehicle.base import AdapterType, ConnectionState
from app.database.base import Base, TimestampMixin


class FuelType(StrEnum):
    GASOLINE = "GASOLINE"
    DIESEL = "DIESEL"
    HYBRID = "HYBRID"
    PHEV = "PHEV"
    EV = "EV"
    OTHER = "OTHER"


def _enum(cls: type[StrEnum], name: str) -> Enum:
    # Portable VARCHAR + CHECK constraint (easier to evolve than native PG enums).
    return Enum(cls, name=name, native_enum=False, create_constraint=True, length=20)


class Vehicle(TimestampMixin, Base):
    """Vehicle profile owned by a user.

    License plate is intentionally not stored yet (sensitive data; protection
    approach pending). ``connection_status`` is the last known adapter state.
    """

    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint("year IS NULL OR (year BETWEEN 1900 AND 2100)", name="year_range"),
        CheckConstraint(
            "tank_capacity_l IS NULL OR tank_capacity_l > 0", name="tank_capacity_positive"
        ),
        CheckConstraint(
            "battery_capacity_kwh IS NULL OR battery_capacity_kwh > 0",
            name="battery_capacity_positive",
        ),
        # At most one active vehicle per owner.
        Index(
            "uq_vehicles_owner_active",
            "owner_id",
            unique=True,
            postgresql_where=text("is_active"),
            sqlite_where=text("is_active"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    make: Mapped[str | None] = mapped_column(String(60))
    model: Mapped[str | None] = mapped_column(String(60))
    year: Mapped[int | None] = mapped_column(SmallInteger)
    fuel_type: Mapped[FuelType] = mapped_column(_enum(FuelType, "fuel_type"), nullable=False)
    tank_capacity_l: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    battery_capacity_kwh: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    adapter_type: Mapped[AdapterType] = mapped_column(
        _enum(AdapterType, "adapter_type"), nullable=False
    )
    connection_status: Mapped[ConnectionState] = mapped_column(
        _enum(ConnectionState, "connection_status"),
        nullable=False,
        server_default=ConnectionState.DISCONNECTED.value,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    owner: Mapped["User"] = relationship(back_populates="vehicles")  # noqa: F821
