"""require Facebook reauthentication for new accounts

Revision ID: g8b0c2d4e6f0
Revises: f7a0b2c4d6e8
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "g8b0c2d4e6f0"
down_revision: Union[str, Sequence[str], None] = "f7a0b2c4d6e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "facebook_setup_required",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "facebook_setup_required")
