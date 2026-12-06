"""document kind, parent, preview, body text, split status

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_KINDS = ("pdf", "image", "email", "email_body")
_NEW_TYPES = ("critical_illness", "income_protection")
_OLD_TYPES = ("car", "home", "contents", "pet", "travel", "life", "gadget", "other")
_OLD_STATUSES = ("uploaded", "processing", "parsed", "failed")


def upgrade() -> None:
    # ADD VALUE can't run inside a transaction on older Postgres.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'split'")
        for value in _NEW_TYPES:
            op.execute(f"ALTER TYPE policy_type ADD VALUE IF NOT EXISTS '{value}'")
    kind = postgresql.ENUM(*_KINDS, name="document_kind", create_type=False)
    kind.create(op.get_bind(), checkfirst=True)
    op.add_column("document", sa.Column("kind", kind, nullable=False, server_default="pdf"))
    op.alter_column("document", "kind", server_default=None)
    op.add_column(
        "document",
        sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("document.id", ondelete="CASCADE")),
    )
    op.create_index("ix_document_parent_id", "document", ["parent_id"])
    op.add_column("document", sa.Column("preview_sha256", sa.String(64), nullable=True))
    op.add_column("document", sa.Column("body_text", sa.Text(), nullable=True))
    op.add_column("document", sa.Column("skipped_attachments", sa.Integer(), nullable=True))
    op.add_column("document", sa.Column("split_info", postgresql.JSONB(), nullable=True))
    op.execute("UPDATE document SET preview_sha256 = sha256")


def downgrade() -> None:
    """Drops M2 columns. Email and image documents can't exist in the M1 schema, so they are
    deleted (with extractions/fields via FK cascade) and their policies soft-deleted;
    surviving attachment children are detached from the removed parents first."""
    unsupported = "SELECT id FROM document WHERE kind IN ('email', 'email_body', 'image')"
    op.execute(
        f"UPDATE policy SET deleted_at = now() "
        f"WHERE deleted_at IS NULL AND document_id IN ({unsupported})"
    )
    op.execute("UPDATE document SET parent_id = NULL WHERE parent_id IS NOT NULL")
    op.execute("DELETE FROM document WHERE kind IN ('email', 'email_body', 'image')")
    op.drop_column("document", "split_info")
    op.drop_column("document", "skipped_attachments")
    op.drop_column("document", "body_text")
    op.drop_column("document", "preview_sha256")
    op.drop_index("ix_document_parent_id", table_name="document")
    op.drop_column("document", "parent_id")
    op.drop_column("document", "kind")
    op.execute("DROP TYPE document_kind")
    # Postgres can't drop an enum value: swap in a type without 'split'.
    op.execute("UPDATE document SET status = 'parsed' WHERE status = 'split'")
    op.execute("ALTER TYPE document_status RENAME TO document_status_old")
    sa.Enum(*_OLD_STATUSES, name="document_status").create(op.get_bind())
    op.execute(
        "ALTER TABLE document ALTER COLUMN status TYPE document_status "
        "USING status::text::document_status"
    )
    op.execute("DROP TYPE document_status_old")
    op.execute(
        "UPDATE policy SET type = 'other' "
        "WHERE type::text IN ('critical_illness', 'income_protection')"
    )
    op.execute("ALTER TYPE policy_type RENAME TO policy_type_old")
    sa.Enum(*_OLD_TYPES, name="policy_type").create(op.get_bind())
    op.execute(
        "ALTER TABLE policy ALTER COLUMN type TYPE policy_type USING type::text::policy_type"
    )
    op.execute("DROP TYPE policy_type_old")
