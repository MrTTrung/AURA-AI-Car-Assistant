"""Import every model here so Alembic sees the full metadata."""

from app.database.base import Base
from app.models.action import ActionStatus, VehicleActionHistory
from app.models.reminder import Reminder, ReminderStatus, ReminderType
from app.models.user import User
from app.models.vehicle import FuelType, Vehicle

__all__ = [
    "ActionStatus",
    "Base",
    "FuelType",
    "Reminder",
    "ReminderStatus",
    "ReminderType",
    "User",
    "Vehicle",
    "VehicleActionHistory",
]
