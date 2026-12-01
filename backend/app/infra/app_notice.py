from datetime import datetime

from sqlalchemy import DateTime, String, Text, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base

NOTICE_KEY = "main"


class AppNotice(Base):
    """메인 화면 상단 안내 문구 (관리자가 수정). 현재는 key='main' 한 행만 쓴다."""

    __tablename__ = "app_notices"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    message: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    updated_by_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


async def find_notice(db: AsyncSession, key: str = NOTICE_KEY) -> AppNotice | None:
    row = await db.execute(select(AppNotice).where(AppNotice.key == key))
    return row.scalar_one_or_none()
