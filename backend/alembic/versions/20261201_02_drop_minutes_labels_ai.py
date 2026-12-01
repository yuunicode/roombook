"""drop minutes / labels / AI quota data and add reservation reminder flag

회의록, 회의록 Wiki, 라벨, AI 기능 제거에 따라 관련 테이블과 컬럼을 삭제한다.
삭제된 데이터는 downgrade로 복구되지 않는다(구조만 되돌림). 반드시 실행 전 pg_dump로 백업할 것.

Revision ID: 20261201_02
Revises: 20261201_01
Create Date: 2026-12-01 10:10:00.000000

"""

from collections.abc import Sequence

import alembic.op as op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20261201_02"
down_revision: str | Sequence[str] | None = "20261201_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DROPPED_RESERVATION_COLUMNS = ("label", "meeting_content", "meeting_result", "other_notes", "minutes_attachment")
_DROPPED_TABLES = ("minutes_locks", "minutes_live_states", "user_ai_quotas", "global_ai_quotas", "reservation_labels")


def upgrade() -> None:
    for table in _DROPPED_TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")
    for column in _DROPPED_RESERVATION_COLUMNS:
        op.execute(f"ALTER TABLE reservations DROP COLUMN IF EXISTS {column}")

    # 회의 30분 전 슬랙 알림을 중복 발송하지 않기 위한 표시
    op.add_column("reservations", sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("reservations", "reminder_sent_at")

    op.add_column("reservations", sa.Column("label", sa.String(length=100), nullable=False, server_default=""))
    op.alter_column("reservations", "label", server_default=None)
    op.add_column("reservations", sa.Column("meeting_content", sa.String(length=8000), nullable=True))
    op.add_column("reservations", sa.Column("meeting_result", sa.String(length=8000), nullable=True))
    op.add_column("reservations", sa.Column("other_notes", sa.String(length=8000), nullable=True))
    op.add_column("reservations", sa.Column("minutes_attachment", sa.String(length=1000), nullable=True))

    op.create_table(
        "reservation_labels",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("name"),
    )
    op.create_table(
        "minutes_locks",
        sa.Column("reservation_id", sa.String(length=50), nullable=False),
        sa.Column("holder_user_id", sa.String(length=50), nullable=False),
        sa.Column("holder_name", sa.String(length=100), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["reservation_id"], ["reservations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["holder_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("reservation_id"),
    )
    op.create_table(
        "minutes_live_states",
        sa.Column("reservation_id", sa.String(length=50), nullable=False),
        sa.Column("transcript_text", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("is_recording", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_by_user_id", sa.String(length=50), nullable=True),
        sa.Column("updated_by_name", sa.String(length=100), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["reservation_id"], ["reservations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("reservation_id"),
    )
    op.create_table(
        "user_ai_quotas",
        sa.Column("user_id", sa.String(length=50), nullable=False),
        sa.Column("monthly_limit_usd", sa.Numeric(10, 4), nullable=False, server_default=sa.text("1.0000")),
        sa.Column("used_usd", sa.Numeric(12, 6), nullable=False, server_default=sa.text("0.000000")),
        sa.Column("period_month", sa.String(length=7), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "global_ai_quotas",
        sa.Column("quota_key", sa.String(length=20), nullable=False),
        sa.Column("monthly_limit_usd", sa.Numeric(10, 4), nullable=False, server_default=sa.text("5.0000")),
        sa.Column("used_usd", sa.Numeric(12, 6), nullable=False, server_default=sa.text("0.000000")),
        sa.Column("period_month", sa.String(length=7), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("quota_key"),
    )
