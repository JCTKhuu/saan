"""policy.end_date; premium_pence nullable

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("policy", sa.Column("end_date", sa.Date(), nullable=True))
    op.alter_column("policy", "premium_pence", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    op.execute("UPDATE policy SET premium_pence = 0 WHERE premium_pence IS NULL")
    op.alter_column("policy", "premium_pence", existing_type=sa.Integer(), nullable=False)
    op.drop_column("policy", "end_date")
