"""add signup profile, verification and trial fields

Revision ID: e6f8a0b2c4d6
Revises: d4f6a8c0e2b3
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e6f8a0b2c4d6"
down_revision: Union[str, Sequence[str], None] = "d4f6a8c0e2b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("first_name", sa.String(length=100)))
    op.add_column("users", sa.Column("last_name", sa.String(length=100)))
    op.add_column("users", sa.Column("phone", sa.String(length=16)))
    op.add_column("users", sa.Column("password_hash", sa.String(length=255)))
    op.add_column("users", sa.Column("location_latitude", sa.Float()))
    op.add_column("users", sa.Column("location_longitude", sa.Float()))
    op.add_column("users", sa.Column("trial_started_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("trial_ends_at", sa.DateTime(timezone=True)))
    op.create_unique_constraint("uq_users_phone", "users", ["phone"])
    op.create_table(
        "pending_signups",
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=16), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("location_latitude", sa.Float(), nullable=False),
        sa.Column("location_longitude", sa.Float(), nullable=False),
        sa.Column("email_otp_hash", sa.String(length=64)),
        sa.Column("phone_otp_hash", sa.String(length=64)),
        sa.Column(
            "email_verified",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "phone_verified",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "failed_email_attempts",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "failed_phone_attempts",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("email"),
        sa.UniqueConstraint("phone", name="uq_pending_signups_phone"),
    )


def downgrade() -> None:
    op.drop_table("pending_signups")
    op.drop_constraint("uq_users_phone", "users", type_="unique")
    op.drop_column("users", "trial_ends_at")
    op.drop_column("users", "trial_started_at")
    op.drop_column("users", "location_longitude")
    op.drop_column("users", "location_latitude")
    op.drop_column("users", "password_hash")
    op.drop_column("users", "phone")
    op.drop_column("users", "last_name")
    op.drop_column("users", "first_name")
