"""add category count methods

Revision ID: c3f1a2b4d5e6
Revises: 509461c7a1a9
Create Date: 2026-12-10 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3f1a2b4d5e6"
down_revision: str | Sequence[str] | None = "509461c7a1a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "requirement_categories", sa.Column("label", sa.String(length=100), nullable=True)
    )
    op.add_column(
        "requirement_categories", sa.Column("count_method", sa.String(length=30), nullable=True)
    )
    op.add_column("requirement_categories", sa.Column("classifications", sa.JSON(), nullable=True))
    op.add_column(
        "requirement_categories", sa.Column("allowed_course_credits", sa.JSON(), nullable=True)
    )
    op.add_column(
        "requirement_categories", sa.Column("pool_code", sa.String(length=50), nullable=True)
    )
    op.add_column(
        "requirement_categories", sa.Column("pool_label", sa.String(length=100), nullable=True)
    )
    op.create_check_constraint(
        "ck_requirement_category_count_method",
        "requirement_categories",
        "count_method IN ('classification', 'course_list')",
    )
    op.add_column(
        "requirement_category_courses",
        sa.Column("relation", sa.String(length=10), server_default="include", nullable=False),
    )
    op.add_column(
        "requirement_category_courses",
        sa.Column("counted_credits", sa.Numeric(precision=5, scale=2), nullable=True),
    )
    op.create_check_constraint(
        "ck_requirement_category_course_relation",
        "requirement_category_courses",
        "relation IN ('include', 'exclude')",
    )
    op.create_check_constraint(
        "ck_requirement_category_course_counted_credits",
        "requirement_category_courses",
        "counted_credits IS NULL OR counted_credits >= 0",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "ck_requirement_category_course_counted_credits",
        "requirement_category_courses",
        type_="check",
    )
    op.drop_constraint(
        "ck_requirement_category_course_relation", "requirement_category_courses", type_="check"
    )
    op.drop_column("requirement_category_courses", "counted_credits")
    op.drop_column("requirement_category_courses", "relation")
    op.drop_constraint(
        "ck_requirement_category_count_method", "requirement_categories", type_="check"
    )
    op.drop_column("requirement_categories", "pool_label")
    op.drop_column("requirement_categories", "pool_code")
    op.drop_column("requirement_categories", "allowed_course_credits")
    op.drop_column("requirement_categories", "classifications")
    op.drop_column("requirement_categories", "count_method")
    op.drop_column("requirement_categories", "label")
