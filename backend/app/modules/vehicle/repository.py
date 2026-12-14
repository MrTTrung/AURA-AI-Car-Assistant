"""Data access for vehicles. Every query is scoped to an owner id."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Vehicle


def get_owned(session: Session, owner_id: uuid.UUID, vehicle_id: uuid.UUID) -> Vehicle | None:
    stmt = select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.owner_id == owner_id)
    return session.scalars(stmt).one_or_none()


def list_owned(
    session: Session, owner_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[Vehicle], int]:
    total = session.scalar(
        select(func.count()).select_from(Vehicle).where(Vehicle.owner_id == owner_id)
    )
    stmt = (
        select(Vehicle)
        .where(Vehicle.owner_id == owner_id)
        .order_by(Vehicle.created_at.desc(), Vehicle.id)
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(stmt)), int(total or 0)
