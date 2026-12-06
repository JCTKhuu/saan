import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from saan.db.base import Base, Timestamps, UUIDv7PK


class Role(enum.StrEnum):
    owner = "owner"
    member = "member"


class Account(UUIDv7PK, Timestamps, Base):
    __tablename__ = "account"

    name: Mapped[str] = mapped_column(String(200))


class User(UUIDv7PK, Timestamps, Base):
    __tablename__ = "user"
    __table_args__ = (UniqueConstraint("oidc_issuer", "oidc_subject", name="uq_user_oidc"),)

    oidc_issuer: Mapped[str] = mapped_column(String(500))
    oidc_subject: Mapped[str] = mapped_column(String(500))
    email: Mapped[str] = mapped_column(String(320))
    display_name: Mapped[str | None] = mapped_column(String(200), default=None)


class Membership(UUIDv7PK, Timestamps, Base):
    __tablename__ = "membership"
    __table_args__ = (UniqueConstraint("account_id", "user_id", name="uq_membership_pair"),)

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[Role] = mapped_column(Enum(Role, name="membership_role"), default=Role.member)
