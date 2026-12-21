"""Where a user account comes from (local, LDAP or an OAuth provider).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("source", sa.String(16), nullable=False, server_default="local"),
    )


def downgrade() -> None:
    op.drop_column("users", "source")
