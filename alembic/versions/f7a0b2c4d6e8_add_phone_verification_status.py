"""add phone verification status

Revision ID: f7a0b2c4d6e8
Revises: e6f8a0b2c4d6
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f7a0b2c4d6e8"
down_revision: Union[str, Sequence[str], None] = "e6f8a0b2c4d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "phone_verified",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "phone_verified")
