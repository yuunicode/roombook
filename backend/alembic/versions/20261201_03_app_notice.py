"""add app_notices table for the admin-editable main screen notice

Revision ID: 20261201_03
Revises: 20261201_02
Create Date: 2026-12-01 15:00:00.000000

"""

from collections.abc import Sequence

import alembic.op as op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20261201_03"
down_revision: str | Sequence[str] | None = "20261201_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_NOTICE = (
    "시간표를 드래그해서 바로 예약을 추가할 수 있습니다. "
    "내부 참석자에 @연구소, @컨설팅을 입력하면 해당 팀 전원이 참석자로 추가되며, 슬랙으로 알림이 갑니다."
)


def upgrade() -> None:
    notices = op.create_table(
        "app_notices",
        sa.Column("key", sa.String(length=50), nullable=False),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_by_name", sa.String(length=100), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.bulk_insert(notices, [{"key": "main", "message": DEFAULT_NOTICE}])


def downgrade() -> None:
    op.drop_table("app_notices")
