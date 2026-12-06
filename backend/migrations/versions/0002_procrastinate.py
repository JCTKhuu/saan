"""procrastinate job queue schema

Downgrade below 0002 is unsupported.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import context, op
from procrastinate.schema import SchemaManager
from sqlalchemy.util import await_only

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema_sql = SchemaManager.get_schema()
    if context.is_offline_mode():
        # Escape colons so SQLAlchemy text() doesn't treat them as bind params.
        op.execute(sa.text(schema_sql.replace(":", "\\:")))
    else:
        # asyncpg execute() without args uses the simple protocol, so multi-statement SQL
        # runs on Alembic's own connection and shares its transaction.
        raw = op.get_bind().connection.driver_connection
        await_only(raw.execute(schema_sql))  # type: ignore[union-attr]


def downgrade() -> None:
    raise NotImplementedError("Downgrade below 0002 is unsupported (procrastinate schema)")
