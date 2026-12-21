"""dataset fields

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("restaurants", sa.Column("price_band", sa.Integer(), nullable=True))
    op.add_column("dishes", sa.Column("spice_level", sa.Integer(), nullable=True))
    op.add_column("dishes", sa.Column("rating", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("dishes", "rating")
    op.drop_column("dishes", "spice_level")
    op.drop_column("restaurants", "price_band")
