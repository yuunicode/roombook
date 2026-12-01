"""예약 생성/변경/취소/시작 전 알림을 팀별 슬랙 워크스페이스로 보낸다.

@연구소/@컨설팅처럼 팀 단위로 초대한 예약만 알린다. 해당 부서의 활성 사용자 전원이
예약자 또는 내부 참석자에 들어 있으면 그 팀을 '태그된 팀'으로 보고, 팀마다 등록된
Incoming Webhook으로 한 번씩 게시한다. 개인만 추가한 예약은 알리지 않는다.
슬랙 계정 이메일이 사내 이메일과 다를 수 있어 개인 @멘션은 하지 않는다.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import settings
from app.core.settings import APP_PUBLIC_URL
from app.infra import slack
from app.infra.reservation import Reservation
from app.infra.reservation_attendee import ReservationAttendee
from app.infra.room import Room
from app.infra.timetable import Timetable
from app.infra.user import User

NoticeEvent = Literal["created", "updated", "canceled", "reminder"]
PostWebhook = Callable[[str, str], Awaitable[None]]

KST = timezone(timedelta(hours=9))  # 한국은 서머타임이 없어 고정 오프셋으로 충분하다.
_WEEKDAYS = "월화수목금토일"
_EVENT_HEADERS: dict[NoticeEvent, str] = {
    "created": ":calendar: *[회의 예약]*",
    "updated": ":pencil2: *[예약 변경]*",
    "canceled": ":x: *[예약 취소]*",
    "reminder": ":alarm_clock: *[곧 시작]*",
}


@dataclass(frozen=True, slots=True)
class ReservationNotice:
    title: str
    room_name: str
    start_at: datetime
    end_at: datetime
    creator_name: str
    creator_department: str
    attendees: tuple[tuple[str, str], ...]  # (이름, 부서)
    external_attendees: str = ""
    agenda: str = ""
    # 팀원 전원이 참석해 '팀 태그'로 본 부서
    tagged_departments: frozenset[str] = field(default_factory=frozenset)
    # 변경 전에 태그돼 있던 팀처럼, 추가로 알려야 하는 부서
    extra_departments: frozenset[str] = field(default_factory=frozenset)

    def departments(self) -> set[str]:
        return {team for team in (*self.tagged_departments, *self.extra_departments) if team}


async def build_reservation_notice(db: AsyncSession, reservation_id: str) -> ReservationNotice | None:
    row = await db.execute(
        select(Reservation, Timetable, User, Room)
        .join(Timetable, Timetable.id == Reservation.timetable_id)
        .join(User, User.id == Reservation.user_id)
        .outerjoin(Room, Room.id == Timetable.room_id)
        .where(Reservation.id == reservation_id)
    )
    item = row.tuples().first()
    if item is None:
        return None
    reservation, timetable, creator, room = item

    attendee_rows = (
        (
            await db.execute(
                select(User.id, User.name, User.department)
                .join(ReservationAttendee, ReservationAttendee.user_id == User.id)
                .where(ReservationAttendee.reservation_id == reservation_id)
                .order_by(User.name.asc())
            )
        )
        .tuples()
        .all()
    )
    participant_ids = {creator.id, *(user_id for user_id, _, _ in attendee_rows)}
    return ReservationNotice(
        title=reservation.title,
        room_name=room.name if room is not None else timetable.room_id,
        start_at=timetable.start_at,
        end_at=timetable.end_at,
        creator_name=creator.name,
        creator_department=creator.department,
        attendees=tuple((name, department) for _, name, department in attendee_rows),
        external_attendees=reservation.external_attendees or "",
        agenda=reservation.agenda or "",
        tagged_departments=await _find_fully_attending_departments(db, participant_ids),
    )


async def _find_fully_attending_departments(db: AsyncSession, participant_ids: set[str]) -> frozenset[str]:
    """활성 사용자 전원이 participant_ids에 들어 있는 부서를 돌려준다."""
    rows = await db.execute(
        select(
            User.department,
            func.count(User.id),
            func.count(User.id).filter(User.id.in_(participant_ids)),
        )
        .where(User.is_active.is_(True))
        .group_by(User.department)
    )
    return frozenset(
        department for department, total, attending in rows.tuples().all() if department and total == attending
    )


def format_notice(event: NoticeEvent, notice: ReservationNotice, *, reminder_minutes: int = 30) -> str:
    start = _to_kst(notice.start_at)
    end = _to_kst(notice.end_at)
    when = f"{start:%m/%d}({_WEEKDAYS[start.weekday()]}) {start:%H:%M}~{end:%H:%M}"
    header = _EVENT_HEADERS[event]
    if event == "reminder":
        header = f"{header} {reminder_minutes}분 뒤 회의가 시작됩니다."

    attendee_names = _format_attendees(notice)
    lines = [
        f"{header} {notice.title}",
        f"• 일시: {when}",
        f"• 장소: {notice.room_name}",
        f"• 예약자: {notice.creator_name}",
        f"• 참석자: {attendee_names}",
    ]
    if notice.external_attendees.strip():
        lines.append(f"• 외부 참석자: {notice.external_attendees.strip()}")
    agenda_lines = _format_agenda(notice.agenda)
    if agenda_lines:
        lines.append("• 주요 안건:")
        lines.extend(f"    {line}" for line in agenda_lines)
    if APP_PUBLIC_URL:
        lines.append(f"<{APP_PUBLIC_URL}|Roombook에서 보기>")
    return "\n".join(lines)


async def send_reservation_notice(
    event: NoticeEvent,
    notice: ReservationNotice,
    *,
    webhooks: dict[str, str] | None = None,
    post: PostWebhook | None = None,
    reminder_minutes: int = 30,
) -> list[str]:
    """관련 팀 웹훅으로 알림을 보내고, 보낸 팀 목록을 돌려준다. 알림이 꺼져 있으면 아무것도 보내지 않는다."""
    if not settings.SLACK_NOTIFICATIONS_ENABLED:
        return []
    team_webhooks = slack.TEAM_WEBHOOKS if webhooks is None else webhooks
    targets = sorted(team for team in notice.departments() if team in team_webhooks)
    if not targets:
        return []
    text = format_notice(event, notice, reminder_minutes=reminder_minutes)
    sender = post or slack.post_webhook
    await asyncio.gather(*(sender(team_webhooks[team], text) for team in targets))
    return targets


def with_extra_departments(notice: ReservationNotice, departments: Iterable[str]) -> ReservationNotice:
    return ReservationNotice(
        title=notice.title,
        room_name=notice.room_name,
        start_at=notice.start_at,
        end_at=notice.end_at,
        creator_name=notice.creator_name,
        creator_department=notice.creator_department,
        attendees=notice.attendees,
        external_attendees=notice.external_attendees,
        agenda=notice.agenda,
        tagged_departments=notice.tagged_departments,
        extra_departments=frozenset(departments),
    )


_AGENDA_MAX_LINES = 5
_AGENDA_MAX_LINE_LENGTH = 80


def _format_agenda(agenda: str) -> list[str]:
    """주요 안건을 '- 항목' 줄 목록으로 만든다. 너무 길면 앞부분만 보여준다."""
    items = [line.strip().lstrip("-*•").strip() for line in agenda.splitlines()]
    items = [item for item in items if item]
    lines = [
        f"- {item[:_AGENDA_MAX_LINE_LENGTH]}{'…' if len(item) > _AGENDA_MAX_LINE_LENGTH else ''}"
        for item in items[:_AGENDA_MAX_LINES]
    ]
    if len(items) > _AGENDA_MAX_LINES:
        lines.append(f"… 외 {len(items) - _AGENDA_MAX_LINES}건")
    return lines


# 팀 전원이 참석하면 이름을 나열하지 않고 팀 단위로 적는다.
_TEAM_ALL_LABELS = {"R&D센터": "연구소 전원", "컨설팅": "컨설팅팀 전원"}


def _format_attendees(notice: ReservationNotice) -> str:
    teams = sorted(notice.tagged_departments)
    team_labels = [_TEAM_ALL_LABELS.get(team, f"{team} 전원") for team in teams]
    individuals = [name for name, department in notice.attendees if department not in notice.tagged_departments]
    return ", ".join([*team_labels, *individuals]) or "없음"


def _to_kst(value: datetime) -> datetime:
    if value.tzinfo is None:  # SQLite(테스트)는 tz 없이 돌려주므로 UTC로 간주
        value = value.replace(tzinfo=UTC)
    return value.astimezone(KST)
