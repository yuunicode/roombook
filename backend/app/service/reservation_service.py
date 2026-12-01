from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.reservation import (
    Reservation,
    add_reservation,
    find_owned_reservation_with_timetable_and_creator,
    find_reservation_conflict,
    find_reservation_with_timetable_and_creator,
    list_all_reservations_with_timetable_and_creator,
)
from app.infra.reservation_attendee import list_attendees_by_reservation_id, replace_reservation_attendees
from app.infra.room import Room, find_room_by_id
from app.infra.timetable import Timetable, add_timetable, find_timetable_by_room_and_time
from app.infra.user import User, find_user_by_id
from app.service.admin_service import is_admin_user
from app.service.auth_service import AuthUser
from app.service.domain import DomainError
from app.service.user_service import resolve_attendee_user_ids


@dataclass(frozen=True, slots=True)
class CreateReservationInput:
    room_id: str
    title: str
    purpose: str | None
    agenda_url: str | None
    start_at: datetime
    end_at: datetime
    description: str | None
    attendees: list[str] | None
    external_attendees: str | None
    agenda: str | None


@dataclass(frozen=True, slots=True)
class UpdateReservationInput:
    room_id: str | None
    title: str | None
    purpose: str | None
    agenda_url: str | None
    start_at: datetime | None
    end_at: datetime | None
    description: str | None
    attendees: list[str] | None
    external_attendees: str | None
    agenda: str | None


@dataclass(frozen=True, slots=True)
class AttendeeItem:
    id: str
    name: str
    email: str


@dataclass(frozen=True, slots=True)
class CreateReservationResult:
    id: str
    room_id: str
    room_name: str
    title: str
    purpose: str | None
    agenda_url: str | None
    start_at: datetime
    end_at: datetime
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ReservationDetailResult:
    id: str
    room_id: str
    room_name: str
    title: str
    purpose: str | None
    agenda_url: str | None
    start_at: datetime
    end_at: datetime
    description: str | None
    external_attendees: str | None
    agenda: str | None
    created_by_name: str
    created_by_email: str
    attendees: list[AttendeeItem]


async def create_reservation(
    payload: CreateReservationInput,
    auth_user_id: str,
    db: AsyncSession,
) -> CreateReservationResult | DomainError:
    owner = await find_user_by_id(db, auth_user_id)
    if owner is None:
        return DomainError(code="UNAUTHORIZED", message="로그인이 필요합니다.")

    room = await find_room_by_id(db, payload.room_id)
    if room is None:
        return DomainError(code="INVALID_ARGUMENT", message="존재하지 않는 회의 공간입니다.")

    if not _is_valid_datetime_range(payload.start_at, payload.end_at):
        return DomainError(code="INVALID_ARGUMENT", message="종료시간은 시작시간보다 커야 합니다.")

    attendee_user_ids = await resolve_attendee_user_ids(payload.attendees, db)
    if isinstance(attendee_user_ids, DomainError):
        return attendee_user_ids

    await _acquire_room_reservation_lock(db, payload.room_id)

    has_conflict = await find_reservation_conflict(
        db=db,
        room_id=payload.room_id,
        start_at=payload.start_at,
        end_at=payload.end_at,
    )
    if has_conflict:
        return DomainError(code="RESERVATION_CONFLICT", message="이미 해당 시간대에 예약이 존재합니다.")

    try:
        timetable = await _find_or_create_timetable(
            db=db,
            room_id=payload.room_id,
            start_at=payload.start_at,
            end_at=payload.end_at,
        )
        reservation = Reservation(
            id=_new_id("rsv"),
            timetable_id=timetable.id,
            user_id=auth_user_id,
            title=payload.title,
            purpose=payload.purpose,
            agenda_url=payload.agenda_url,
            description=payload.description,
            external_attendees=payload.external_attendees,
            agenda=payload.agenda,
        )
        add_reservation(db, reservation)
        await db.flush()
        await replace_reservation_attendees(db, reservation.id, attendee_user_ids)
        await db.commit()
        await db.refresh(reservation)
    except IntegrityError:
        await db.rollback()
        return DomainError(code="RESERVATION_CONFLICT", message="이미 해당 시간대에 예약이 존재합니다.")

    return CreateReservationResult(
        id=reservation.id,
        room_id=payload.room_id,
        room_name=room.name,
        title=reservation.title,
        purpose=reservation.purpose,
        agenda_url=reservation.agenda_url,
        start_at=payload.start_at,
        end_at=payload.end_at,
        created_at=reservation.created_at,
    )


async def get_reservation_detail(
    reservation_id: str,
    auth_user_id: str,
    db: AsyncSession,
) -> ReservationDetailResult | DomainError:
    item = await find_owned_reservation_with_timetable_and_creator(db, reservation_id, auth_user_id)
    if item is None:
        return DomainError(code="NOT_FOUND", message="예약을 찾을 수 없습니다.")

    reservation, timetable, creator, room = item
    return await _to_reservation_detail_result(reservation, timetable, creator, room, db)


async def list_reservations(db: AsyncSession) -> list[ReservationDetailResult]:
    rows = await list_all_reservations_with_timetable_and_creator(db)
    return [
        await _to_reservation_detail_result(reservation, timetable, creator, room, db)
        for reservation, timetable, creator, room in rows
    ]


async def update_reservation(
    reservation_id: str,
    payload: UpdateReservationInput,
    auth_user: AuthUser,
    db: AsyncSession,
) -> ReservationDetailResult | DomainError:
    item = await find_reservation_with_timetable_and_creator(db, reservation_id)
    if item is None:
        return DomainError(code="NOT_FOUND", message="예약을 찾을 수 없습니다.")
    reservation, current_timetable, creator, room = item
    permission_error = await _ensure_reservation_edit_permission(reservation.id, reservation.user_id, auth_user, db)
    if permission_error is not None:
        return permission_error
    return await _update_reservation_internal(reservation, current_timetable, creator, room, payload, db)


async def delete_reservation(
    reservation_id: str,
    auth_user: AuthUser,
    db: AsyncSession,
) -> None | DomainError:
    item = await find_reservation_with_timetable_and_creator(db, reservation_id)
    if item is None:
        return DomainError(code="NOT_FOUND", message="예약을 찾을 수 없습니다.")
    reservation, _, _, _ = item
    permission_error = await _ensure_reservation_delete_permission(reservation.id, reservation.user_id, auth_user, db)
    if permission_error is not None:
        return permission_error

    await db.delete(reservation)
    await db.commit()
    return None


async def _update_reservation_internal(
    reservation: Reservation,
    current_timetable: Timetable,
    creator: User,
    current_room: Room | None,
    payload: UpdateReservationInput,
    db: AsyncSession,
) -> ReservationDetailResult | DomainError:
    next_room_id = payload.room_id if payload.room_id is not None else current_timetable.room_id
    next_room = current_room
    if next_room_id != current_timetable.room_id:
        next_room = await find_room_by_id(db, next_room_id)
        if next_room is None:
            return DomainError(code="INVALID_ARGUMENT", message="존재하지 않는 회의실입니다.")

    next_title = payload.title if payload.title is not None else reservation.title
    next_purpose = payload.purpose if payload.purpose is not None else reservation.purpose
    next_agenda_url = payload.agenda_url if payload.agenda_url is not None else reservation.agenda_url
    next_description = payload.description if payload.description is not None else reservation.description
    next_start_at = payload.start_at if payload.start_at is not None else current_timetable.start_at
    next_end_at = payload.end_at if payload.end_at is not None else current_timetable.end_at
    next_external_attendees = (
        payload.external_attendees if payload.external_attendees is not None else reservation.external_attendees
    )
    next_agenda = payload.agenda if payload.agenda is not None else reservation.agenda

    attendee_user_ids: list[str] | None = None
    if payload.attendees is not None:
        resolved_attendees = await resolve_attendee_user_ids(payload.attendees, db)
        if isinstance(resolved_attendees, DomainError):
            return resolved_attendees
        attendee_user_ids = resolved_attendees

    if not _is_valid_datetime_range(next_start_at, next_end_at):
        return DomainError(code="INVALID_ARGUMENT", message="종료시간은 시작시간보다 커야 합니다.")

    await _acquire_room_reservation_lock(db, next_room_id)

    has_conflict = await find_reservation_conflict(
        db=db,
        room_id=next_room_id,
        start_at=next_start_at,
        end_at=next_end_at,
        exclude_reservation_id=reservation.id,
    )
    if has_conflict:
        return DomainError(code="RESERVATION_CONFLICT", message="이미 해당 시간대에 예약이 존재합니다.")

    try:
        target_timetable = await _find_or_create_timetable(
            db=db,
            room_id=next_room_id,
            start_at=next_start_at,
            end_at=next_end_at,
        )

        reservation.title = next_title
        reservation.purpose = next_purpose
        reservation.agenda_url = next_agenda_url
        reservation.description = next_description
        if target_timetable.id != reservation.timetable_id:
            reservation.reminder_sent_at = None  # 시간이 바뀌면 시작 전 알림을 다시 보낸다.
        reservation.timetable_id = target_timetable.id
        reservation.external_attendees = next_external_attendees
        reservation.agenda = next_agenda
        if attendee_user_ids is not None:
            await replace_reservation_attendees(db, reservation.id, attendee_user_ids)
        await db.commit()
        await db.refresh(reservation)
    except IntegrityError:
        await db.rollback()
        return DomainError(code="RESERVATION_CONFLICT", message="이미 해당 시간대에 예약이 존재합니다.")

    attendee_rows = await list_attendees_by_reservation_id(db, reservation.id)
    attendees = [AttendeeItem(id=user_id, name=name, email=email) for user_id, name, email in attendee_rows]
    return ReservationDetailResult(
        id=reservation.id,
        room_id=next_room_id,
        room_name=next_room.name if next_room is not None else next_room_id,
        title=reservation.title,
        purpose=reservation.purpose,
        agenda_url=reservation.agenda_url,
        start_at=next_start_at,
        end_at=next_end_at,
        description=reservation.description,
        external_attendees=reservation.external_attendees,
        agenda=reservation.agenda,
        created_by_name=creator.name,
        created_by_email=creator.email,
        attendees=attendees,
    )


async def _to_reservation_detail_result(
    reservation: Reservation,
    timetable: Timetable,
    creator: User,
    room: Room | None,
    db: AsyncSession,
) -> ReservationDetailResult:
    attendee_rows = await list_attendees_by_reservation_id(db, reservation.id)
    attendees = [AttendeeItem(id=user_id, name=name, email=email) for user_id, name, email in attendee_rows]
    return ReservationDetailResult(
        id=reservation.id,
        room_id=timetable.room_id,
        room_name=room.name if room is not None else timetable.room_id,
        title=reservation.title,
        purpose=reservation.purpose,
        agenda_url=reservation.agenda_url,
        start_at=timetable.start_at,
        end_at=timetable.end_at,
        description=reservation.description,
        external_attendees=reservation.external_attendees,
        agenda=reservation.agenda,
        created_by_name=creator.name,
        created_by_email=creator.email,
        attendees=attendees,
    )


async def _ensure_reservation_edit_permission(
    reservation_id: str,
    creator_user_id: str,
    auth_user: AuthUser,
    db: AsyncSession,
) -> DomainError | None:
    return await _ensure_reservation_manager(
        reservation_id,
        creator_user_id,
        auth_user,
        db,
        message="예약자 또는 내부 참석자만 예약을 수정할 수 있습니다.",
    )


async def _ensure_reservation_delete_permission(
    reservation_id: str,
    creator_user_id: str,
    auth_user: AuthUser,
    db: AsyncSession,
) -> DomainError | None:
    return await _ensure_reservation_manager(
        reservation_id,
        creator_user_id,
        auth_user,
        db,
        message="예약자 또는 내부 참석자만 예약을 취소할 수 있습니다.",
    )


async def _ensure_reservation_manager(
    reservation_id: str,
    creator_user_id: str,
    auth_user: AuthUser,
    db: AsyncSession,
    *,
    message: str,
) -> DomainError | None:
    if is_admin_user(auth_user):
        return None

    if creator_user_id == auth_user.id:
        return None

    attendee_rows = await list_attendees_by_reservation_id(db, reservation_id)
    if any(user_id == auth_user.id for user_id, _, _ in attendee_rows):
        return None

    return DomainError(code="FORBIDDEN", message=message)


async def _find_or_create_timetable(
    db: AsyncSession,
    room_id: str,
    start_at: datetime,
    end_at: datetime,
) -> Timetable:
    timetable = await find_timetable_by_room_and_time(db, room_id, start_at, end_at)
    if timetable is not None:
        return timetable

    timetable = Timetable(
        id=_new_id("ttb"),
        room_id=room_id,
        start_at=start_at,
        end_at=end_at,
    )
    add_timetable(db, timetable)
    await db.flush()
    return timetable


def _is_valid_datetime_range(start_at: datetime, end_at: datetime) -> bool:
    if start_at.tzinfo is None or end_at.tzinfo is None:
        return False
    return end_at > start_at


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


async def _acquire_room_reservation_lock(db: AsyncSession, room_id: str) -> None:
    bind = db.get_bind()
    if bind.dialect.name != "postgresql":
        return
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key)::bigint)"),
        {"lock_key": f"reservation-room:{room_id}"},
    )
