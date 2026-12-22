"""delivery address

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("address", sa.String(length=300), nullable=True))
    op.add_column(
        "order_confirmations",
        sa.Column("delivery_address", sa.String(length=300), nullable=True),
    )
    op.add_column("orders", sa.Column("delivery_address", sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "delivery_address")
    op.drop_column("order_confirmations", "delivery_address")
    op.drop_column("users", "address")
