import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


# here we define the possible roles in our app for data integrity 
class Role(str, enum.Enum):
    candidate = "candidate"
    employer = "employer"
    admin = "admin"
    interviewer = "interviewer"


class UserStatus(str, enum.Enum):
    active = "active"
    pending_verification = "pending_verification"
    suspended = "suspended"


class User(Base):
    #the table name will be users
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)

    # Optional display name captured at registration / Google sign-up
    full_name: Mapped[str | None] = mapped_column(String(80), nullable=True, default=None)

    # Nullable: Google OAuth wale users ka platform password nahi hota
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)

    role: Mapped[Role] = mapped_column(Enum(Role, name="user_role"))

    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus, name="user_status"), default=UserStatus.active
    )

    auth_provider: Mapped[str] = mapped_column(String(20), default="local")

    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)

    # Bumped on password reset / forced re-auth so old JWTs stop working.
    token_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0", default=0
    )

    # Set when an admin approves an employer/interviewer via /admin/users/{id}/approve.
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None