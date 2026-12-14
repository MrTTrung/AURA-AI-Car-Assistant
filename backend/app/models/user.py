import uuid

from sqlalchemy import String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    """Account owning personal data and vehicles.

    Authentication fields are intentionally absent: the auth method is an open
    decision (CLAUDE.md §17.7) and will be added by a later migration.
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default="Asia/Ho_Chi_Minh"
    )
    preferred_language: Mapped[str] = mapped_column(String(10), nullable=False, server_default="vi")

    vehicles: Mapped[list["Vehicle"]] = relationship(back_populates="owner")  # noqa: F821
