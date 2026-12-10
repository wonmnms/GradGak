"""add requirement unverified notes

Revision ID: e5f3c4d6a7b8
Revises: d4e2b3c5f6a7
Create Date: 2026-12-10 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5f3c4d6a7b8"
down_revision: str | Sequence[str] | None = "d4e2b3c5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "graduation_requirements", sa.Column("unverified_notes", sa.JSON(), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("graduation_requirements", "unverified_notes")
