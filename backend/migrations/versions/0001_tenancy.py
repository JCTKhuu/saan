"""account, user, membership

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _ts() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "account",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        *_ts(),
    )
    op.create_table(
        "user",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("oidc_issuer", sa.String(500), nullable=False),
        sa.Column("oidc_subject", sa.String(500), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=True),
        *_ts(),
        sa.UniqueConstraint("oidc_issuer", "oidc_subject", name="uq_user_oidc"),
    )
    op.create_table(
        "membership",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "account_id", sa.Uuid(), sa.ForeignKey("account.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("role", sa.Enum("owner", "member", name="membership_role"), nullable=False),
        *_ts(),
        sa.UniqueConstraint("account_id", "user_id", name="uq_membership_pair"),
    )
    op.create_index("ix_membership_account_id", "membership", ["account_id"])
    op.create_index("ix_membership_user_id", "membership", ["user_id"])


def downgrade() -> None:
    op.drop_table("membership")
    op.drop_table("user")
    op.drop_table("account")
    sa.Enum(name="membership_role").drop(op.get_bind(), checkfirst=True)
