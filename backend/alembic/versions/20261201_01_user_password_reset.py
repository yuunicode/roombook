"""add password reset request and temporary password columns

Revision ID: 20261201_01
Revises: 20260426_03
Create Date: 2026-12-01 10:00:00.000000

"""

from collections.abc import Sequence

import alembic.op as op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20261201_01"
down_revision: str | Sequence[str] | None = "20260426_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("temp_password_hash", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("temp_password_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("temp_password_issued_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("password_reset_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "users",
        sa.Column("must_change_password", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "password_reset_requested_at")
    op.drop_column("users", "temp_password_issued_at")
    op.drop_column("users", "temp_password_expires_at")
    op.drop_column("users", "temp_password_hash")
