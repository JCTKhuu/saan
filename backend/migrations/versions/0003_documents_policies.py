"""document, extraction, extracted_field, policy, field_correction

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_ENUMS = {
    "document_status": ("uploaded", "processing", "parsed", "failed"),
    "policy_type": ("car", "home", "contents", "pet", "travel", "life", "gadget", "other"),
    "policy_frequency": ("monthly", "annual"),
    "policy_status": ("draft", "active", "lapsed"),
}


def _enum(name: str) -> sa.Enum:
    return sa.Enum(*_ENUMS[name], name=name)


def _base() -> list[sa.Column]:
    """id, tenant FK (indexed), timestamps, soft delete."""
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "account_id", sa.Uuid(), sa.ForeignKey("account.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def _fk(column: str, target: str, ondelete: str, nullable: bool = False) -> sa.Column:
    return sa.Column(column, sa.Uuid(), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "document",
        *_base(),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("status", _enum("document_status"), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
    )
    op.create_index("ix_document_account_id", "document", ["account_id"])
    op.create_index(
        "uq_document_account_sha256",
        "document",
        ["account_id", "sha256"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "extraction",
        *_base(),
        _fk("document_id", "document.id", "CASCADE"),
        sa.Column("extractor_name", sa.String(100), nullable=False),
        sa.Column("extractor_version", sa.String(50), nullable=False),
        sa.Column("text_chars", sa.Integer(), nullable=False),
        sa.Column("used_ocr", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_extraction_account_id", "extraction", ["account_id"])
    op.create_index("ix_extraction_document_id", "extraction", ["document_id"])

    op.create_table(
        "extracted_field",
        *_base(),
        _fk("extraction_id", "extraction.id", "CASCADE"),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("snippet", sa.Text(), nullable=True),
    )
    op.create_index("ix_extracted_field_account_id", "extracted_field", ["account_id"])
    op.create_index("ix_extracted_field_extraction_id", "extracted_field", ["extraction_id"])

    op.create_table(
        "policy",
        *_base(),
        _fk("document_id", "document.id", "SET NULL", nullable=True),
        sa.Column("type", _enum("policy_type"), nullable=False),
        sa.Column("provider", sa.String(200), nullable=False),
        sa.Column("policy_number", sa.String(100), nullable=False),
        sa.Column("insured_item", sa.String(300), nullable=False),
        sa.Column("premium_pence", sa.Integer(), nullable=False),
        sa.Column("frequency", _enum("policy_frequency"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("renewal_date", sa.Date(), nullable=True),
        sa.Column("excess_pence", sa.Integer(), nullable=True),
        sa.Column("status", _enum("policy_status"), nullable=False),
    )
    op.create_index("ix_policy_account_id", "policy", ["account_id"])
    op.create_index("ix_policy_document_id", "policy", ["document_id"])

    op.create_table(
        "field_correction",
        *_base(),
        _fk("policy_id", "policy.id", "CASCADE"),
        sa.Column("field", sa.String(100), nullable=False),
        sa.Column("extracted_value", sa.Text(), nullable=True),
        sa.Column("corrected_value", sa.Text(), nullable=True),
        sa.Column("extractor_version", sa.String(50), nullable=False),
    )
    op.create_index("ix_field_correction_account_id", "field_correction", ["account_id"])
    op.create_index("ix_field_correction_policy_id", "field_correction", ["policy_id"])


def downgrade() -> None:
    for table in ("field_correction", "policy", "extracted_field", "extraction", "document"):
        op.drop_table(table)
    bind = op.get_bind()
    for name in _ENUMS:
        sa.Enum(name=name).drop(bind, checkfirst=True)
