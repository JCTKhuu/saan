import enum
import uuid
from datetime import date

from sqlalchemy import Date, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from saan.db.base import Base, SoftDelete, TenantScoped, Timestamps, UUIDv7PK


class PolicyType(enum.StrEnum):
    car = "car"
    home = "home"
    contents = "contents"
    pet = "pet"
    travel = "travel"
    life = "life"
    gadget = "gadget"
    critical_illness = "critical_illness"
    income_protection = "income_protection"
    other = "other"


class Frequency(enum.StrEnum):
    monthly = "monthly"
    annual = "annual"


class PolicyStatus(enum.StrEnum):
    draft = "draft"
    active = "active"
    lapsed = "lapsed"


class Policy(UUIDv7PK, Timestamps, SoftDelete, TenantScoped, Base):
    __tablename__ = "policy"

    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("document.id", ondelete="SET NULL"), index=True, default=None
    )
    type: Mapped[PolicyType] = mapped_column(
        Enum(PolicyType, name="policy_type"), default=PolicyType.other
    )
    provider: Mapped[str] = mapped_column(String(200), default="")
    policy_number: Mapped[str] = mapped_column(String(100), default="")
    insured_item: Mapped[str] = mapped_column(String(300), default="")
    premium_pence: Mapped[int | None] = mapped_column(Integer, default=None)
    frequency: Mapped[Frequency] = mapped_column(
        Enum(Frequency, name="policy_frequency"), default=Frequency.annual
    )
    start_date: Mapped[date | None] = mapped_column(Date, default=None)
    renewal_date: Mapped[date | None] = mapped_column(Date, default=None)
    end_date: Mapped[date | None] = mapped_column(Date, default=None)
    excess_pence: Mapped[int | None] = mapped_column(Integer, default=None)
    status: Mapped[PolicyStatus] = mapped_column(
        Enum(PolicyStatus, name="policy_status"), default=PolicyStatus.draft
    )


class FieldCorrection(UUIDv7PK, Timestamps, SoftDelete, TenantScoped, Base):
    __tablename__ = "field_correction"

    policy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("policy.id", ondelete="CASCADE"), index=True
    )
    field: Mapped[str] = mapped_column(String(100))
    extracted_value: Mapped[str | None] = mapped_column(Text, default=None)
    corrected_value: Mapped[str | None] = mapped_column(Text, default=None)
    extractor_version: Mapped[str] = mapped_column(String(50))
