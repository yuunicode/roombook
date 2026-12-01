"""백엔드 프로세스 안에서 도는 주기 작업.

- 회의 시작 N분 전 슬랙 알림 (1분마다 확인)
- 회의 종료 후 보관 기간이 지난 예약 삭제 (1시간마다)

backend 컨테이너는 1개만 띄우는 구성을 전제로 한다(여러 개면 알림이 중복될 수 있음).
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.settings import RESERVATION_RETENTION_DAYS, SLACK_REMINDER_MINUTES
from app.infra.reservation import Reservation
from app.infra.reservation_attendee import ReservationAttendee
from app.infra.timetable import Timetable
from app.service.notification_service import (
    ReservationNotice,
    build_reservation_notice,
    send_reservation_notice,
)

logger = logging.getLogger(__name__)

REMINDER_INTERVAL_SECONDS = 60
RETENTION_INTERVAL_SECONDS = 60 * 60


async def collect_due_reminders(
    db: AsyncSession,
    now: datetime,
    reminder_minutes: int = SLACK_REMINDER_MINUTES,
) -> list[ReservationNotice]:
    """곧 시작하는(아직 알림 안 보낸) 예약을 찾아 발송 표시를 하고, 보낼 알림 목록을 돌려준다."""
    rows = await db.execute(
        select(Reservation.id)
        .join(Timetable, Timetable.id == Reservation.timetable_id)
        .where(
            Reservation.reminder_sent_at.is_(None),
            Timetable.start_at > now,
            Timetable.start_at <= now + timedelta(minutes=reminder_minutes),
        )
    )
    reservation_ids = list(rows.scalars().all())
    notices: list[ReservationNotice] = []
    for reservation_id in reservation_ids:
        notice = await build_reservation_notice(db, reservation_id)
        if notice is not None:
            notices.append(notice)
    if reservation_ids:
        await db.execute(update(Reservation).where(Reservation.id.in_(reservation_ids)).values(reminder_sent_at=now))
        await db.commit()
    return notices


async def purge_expired_reservations(
    db: AsyncSession,
    now: datetime,
    retention_days: int = RESERVATION_RETENTION_DAYS,
) -> int:
    """회의 종료 후 retention_days가 지난 예약(참석자 포함)과 시간표를 삭제하고 삭제한 예약 수를 돌려준다."""
    cutoff = now - timedelta(days=retention_days)
    expired_timetables = select(Timetable.id).where(Timetable.end_at < cutoff)
    expired_reservations = select(Reservation.id).where(Reservation.timetable_id.in_(expired_timetables))

    expired_ids = list((await db.execute(expired_reservations)).scalars().all())
    if expired_ids:
        await db.execute(delete(ReservationAttendee).where(ReservationAttendee.reservation_id.in_(expired_ids)))
        await db.execute(delete(Reservation).where(Reservation.id.in_(expired_ids)))
    # 예약이 다른 시간으로 옮겨가며 남은 시간표까지 함께 정리한다.
    await db.execute(
        delete(Timetable).where(
            Timetable.end_at < cutoff,
            Timetable.id.not_in(select(Reservation.timetable_id)),
        )
    )
    await db.commit()
    return len(expired_ids)


async def run_background_jobs(session_factory: async_sessionmaker[AsyncSession]) -> None:
    last_purge_at: datetime | None = None
    while True:
        now = datetime.now(UTC)
        try:
            async with session_factory() as db:
                notices = await collect_due_reminders(db, now)
            for notice in notices:
                await send_reservation_notice("reminder", notice, reminder_minutes=SLACK_REMINDER_MINUTES)
        except Exception:
            logger.exception("reminder job failed")

        if last_purge_at is None or now - last_purge_at >= timedelta(seconds=RETENTION_INTERVAL_SECONDS):
            try:
                async with session_factory() as db:
                    deleted = await purge_expired_reservations(db, now)
                if deleted:
                    logger.info("purged %s reservations older than %s days", deleted, RESERVATION_RETENTION_DAYS)
                last_purge_at = now
            except Exception:
                logger.exception("retention job failed")

        await asyncio.sleep(REMINDER_INTERVAL_SECONDS)
