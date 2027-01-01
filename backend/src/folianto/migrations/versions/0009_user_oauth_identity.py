"""The identity at the OAuth provider that belongs to a user.

Revision ID: 0009
Revises: 0008
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("oauth_login", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("users", sa.Column("oauth_identity", sa.Text(), nullable=True))
    op.create_unique_constraint("uq_users_oauth_identity", "users", ["oauth_identity"])


def downgrade() -> None:
    op.drop_constraint("uq_users_oauth_identity", "users")
    op.drop_column("users", "oauth_identity")
    op.drop_column("users", "oauth_login")
