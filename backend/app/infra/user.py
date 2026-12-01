from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    department: Mapped[str] = mapped_column(String(50), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # 메일로 발급한 임시 비밀번호. 기존 비밀번호와 함께 만료 전까지 유효하다.
    temp_password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    temp_password_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    temp_password_issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


def add_user(db: AsyncSession, user: User) -> None:
    db.add(user)


async def find_user_by_id(
    db: AsyncSession,
    user_id: str,
    *,
    include_inactive: bool = False,
) -> User | None:
    query = select(User).where(User.id == user_id)
    if not include_inactive:
        query = query.where(User.is_active.is_(True))
    row = await db.execute(query)
    return row.scalar_one_or_none()


async def find_user_by_email_ci(
    db: AsyncSession,
    email: str,
    *,
    include_inactive: bool = False,
) -> User | None:
    normalized_email = email.strip().lower()
    query = select(User).where(func.lower(User.email) == normalized_email)
    if not include_inactive:
        query = query.where(User.is_active.is_(True))
    row = await db.execute(query)
    return row.scalar_one_or_none()


async def search_users_by_query(db: AsyncSession, q: str, limit: int) -> list[tuple[str, str, str]]:
    pattern = f"%{q.strip().lower()}%"
    rows = await db.execute(
        select(User.id, User.name, User.email)
        .where(
            User.is_active.is_(True),
            (func.lower(User.name).like(pattern)) | (func.lower(User.email).like(pattern)),
        )
        .order_by(User.name.asc())
        .limit(limit)
    )
    return list(rows.tuples().all())


async def list_users(
    db: AsyncSession,
    *,
    include_inactive: bool = False,
) -> list[tuple[str, str, str, str, bool]]:
    query = select(User.id, User.name, User.email, User.department, User.is_admin)
    if not include_inactive:
        query = query.where(User.is_active.is_(True))
    rows = await db.execute(query.order_by(User.name.asc()))
    return list(rows.tuples().all())


async def resolve_user_ids_by_ids_or_emails(db: AsyncSession, identifiers: list[str]) -> dict[str, str]:
    if not identifiers:
        return {}

    rows = await db.execute(
        select(User.id, User.email).where(
            User.is_active.is_(True),
            (User.id.in_(identifiers)) | (User.email.in_(identifiers)),
        )
    )
    resolved: dict[str, str] = {}
    for user_id, email in rows.tuples().all():
        resolved[user_id] = user_id
        resolved[email] = user_id
    return resolved


async def count_active_admin_users(db: AsyncSession) -> int:
    row = await db.execute(
        select(func.count()).select_from(User).where(User.is_admin.is_(True), User.is_active.is_(True))
    )
    return int(row.scalar_one() or 0)


async def list_all_users_for_admin(db: AsyncSession) -> list[User]:
    rows = await db.execute(select(User).order_by(User.is_active.desc(), User.name.asc()))
    return list(rows.scalars().all())


async def count_user_reservation_links(db: AsyncSession, user_id: str) -> int:
    """사용자가 예약자이거나 참석자로 연결된 예약 수 (영구 삭제 가능 여부 판단용)."""
    from app.infra.reservation import Reservation
    from app.infra.reservation_attendee import ReservationAttendee

    created = await db.execute(select(func.count()).select_from(Reservation).where(Reservation.user_id == user_id))
    attending = await db.execute(
        select(func.count()).select_from(ReservationAttendee).where(ReservationAttendee.user_id == user_id)
    )
    return int(created.scalar_one() or 0) + int(attending.scalar_one() or 0)
