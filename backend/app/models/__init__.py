"""Import every model here so Alembic sees the full metadata."""

from app.database.base import Base
from app.models.user import User
from app.models.vehicle import FuelType, Vehicle

__all__ = ["Base", "FuelType", "User", "Vehicle"]
