import enum
import uuid
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from saan.db.base import Base, SoftDelete, TenantScoped, Timestamps, UUIDv7PK


class DocumentStatus(enum.StrEnum):
    uploaded = "uploaded"
    processing = "processing"
    parsed = "parsed"
    failed = "failed"
    # Trailing underscore: "split" would shadow str.split on this StrEnum.
    split_ = "split"


class DocumentKind(enum.StrEnum):
    pdf = "pdf"
    image = "image"
    email = "email"
    email_body = "email_body"


class Document(UUIDv7PK, Timestamps, SoftDelete, TenantScoped, Base):
    __tablename__ = "document"
    __table_args__ = (
        Index(
            "uq_document_account_sha256",
            "account_id",
            "sha256",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    kind: Mapped[DocumentKind] = mapped_column(
        Enum(DocumentKind, name="document_kind"), default=DocumentKind.pdf
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True, default=None
    )
    preview_sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    body_text: Mapped[str | None] = mapped_column(Text, default=None)
    skipped_attachments: Mapped[int | None] = mapped_column(Integer, default=None)
    # Email parents: {"duplicates": [{"id", "filename", "kind"}]}.
    split_info: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int | None] = mapped_column(Integer, default=None)
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(
            DocumentStatus,
            name="document_status",
            values_callable=lambda e: [m.value for m in e],
        ),
        default=DocumentStatus.uploaded,
    )
    error: Mapped[str | None] = mapped_column(Text, default=None)


class Extraction(UUIDv7PK, Timestamps, SoftDelete, TenantScoped, Base):
    __tablename__ = "extraction"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    extractor_name: Mapped[str] = mapped_column(String(100))
    extractor_version: Mapped[str] = mapped_column(String(50))
    text_chars: Mapped[int] = mapped_column(Integer)
    used_ocr: Mapped[bool] = mapped_column(Boolean, default=False)


class ExtractedField(UUIDv7PK, Timestamps, SoftDelete, TenantScoped, Base):
    __tablename__ = "extracted_field"

    extraction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("extraction.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    value: Mapped[str | None] = mapped_column(Text, default=None)
    confidence: Mapped[float] = mapped_column(Float)
    page: Mapped[int | None] = mapped_column(Integer, default=None)
    snippet: Mapped[str | None] = mapped_column(Text, default=None)
