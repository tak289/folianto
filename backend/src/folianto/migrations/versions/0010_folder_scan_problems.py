"""Problems of the last scan per library folder.

Revision ID: 0010
Revises: 0009
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("library_folders", sa.Column("scan_problem", sa.Text))
    op.add_column(
        "library_folders",
        sa.Column("scan_needs_confirmation", sa.Boolean, nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("library_folders", "scan_needs_confirmation")
    op.drop_column("library_folders", "scan_problem")
