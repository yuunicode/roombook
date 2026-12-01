import asyncio
import dataclasses
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infra import slack
from app.infra.reservation import Reservation
from app.infra.timetable import Timetable
from app.main import app
from app.service.background_jobs import collect_due_reminders, purge_expired_reservations
from app.service.notification_service import ReservationNotice, format_notice

Posted = list[tuple[str, str]]


@pytest.fixture()
def posted(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Posted:
    messages: Posted = []

    async def fake_post(url: str, text: str) -> None:
        messages.append((url, text))

    monkeypatch.setattr(slack, "TEAM_WEBHOOKS", {"운영팀": "https://hooks/ops", "개발팀": "https://hooks/dev"})
    monkeypatch.setattr(slack, "post_webhook", fake_post)
    return messages


def _sessions() -> async_sessionmaker[AsyncSession]:
    return app.state.test_session_factory


def _create(client: TestClient, start: datetime, attendees: list[str] | None = None) -> str:
    client.post("/api/auth/login", json={"email": "admin@ecminer.com", "password": "ecminer"})
    response = client.post(
        "/api/reservations",
        json={
            "room_id": "A",
            "title": "주간회의",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
            "attendees": attendees,
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_should_post_to_teams_of_creator_and_attendees_on_create_update_cancel(
    client: TestClient, posted: Posted
) -> None:
    start = datetime(2026, 12, 3, 5, 0, tzinfo=UTC)  # KST 14:00
    reservation_id = _create(client, start, attendees=["user@ecminer.com"])

    assert sorted(url for url, _ in posted) == ["https://hooks/dev", "https://hooks/ops"]
    assert "[회의 예약]" in posted[0][1]
    assert "12/03(목) 14:00~15:00" in posted[0][1]
    posted.clear()

    # 참석자에서 빠진 사람의 팀(개발팀)에도 변경 알림이 간다.
    # SQLite는 저장된 시각의 tz를 잃으므로 시간도 함께 보낸다(Postgres에서는 불필요).
    updated = client.patch(
        f"/api/reservations/{reservation_id}",
        json={
            "attendees": [],
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert updated.status_code == 200, updated.text
    assert sorted(url for url, _ in posted) == ["https://hooks/dev", "https://hooks/ops"]
    assert all("[예약 변경]" in text for _, text in posted)
    posted.clear()

    client.delete(f"/api/reservations/{reservation_id}")
    assert [url for url, _ in posted] == ["https://hooks/ops"]
    assert "[예약 취소]" in posted[0][1]


def test_should_skip_teams_without_webhook(client: TestClient, posted: Posted) -> None:
    _create(client, datetime(2026, 12, 3, 5, 0, tzinfo=UTC), attendees=["outsider@ecminer.com"])

    assert [url for url, _ in posted] == ["https://hooks/ops"]


def test_should_collect_reminder_once_and_reset_after_time_change(client: TestClient) -> None:
    now = datetime.now(UTC)
    reservation_id = _create(client, now + timedelta(minutes=20))
    _create(client, now + timedelta(hours=3))

    async def collect() -> list[ReservationNotice]:
        async with _sessions()() as db:
            return await collect_due_reminders(db, now, reminder_minutes=30)

    assert [notice.title for notice in asyncio.run(collect())] == ["주간회의"]
    assert asyncio.run(collect()) == []

    new_start = now + timedelta(minutes=25)
    client.patch(
        f"/api/reservations/{reservation_id}",
        json={"start_at": new_start.isoformat(), "end_at": (new_start + timedelta(hours=1)).isoformat()},
    )
    assert len(asyncio.run(collect())) == 1


def test_should_format_reminder_message() -> None:
    notice = ReservationNotice(
        title="킥오프",
        room_name="회의실",
        start_at=datetime(2026, 12, 3, 5, 0, tzinfo=UTC),
        end_at=datetime(2026, 12, 3, 6, 0, tzinfo=UTC),
        creator_name="admin",
        creator_department="운영팀",
        attendees=(("일반사용자", "개발팀"),),
        external_attendees="고객사 A",
    )

    text = format_notice("reminder", notice, reminder_minutes=30)

    assert text.startswith(":alarm_clock: *[곧 시작]* 30분 뒤 회의가 시작됩니다. 킥오프")
    assert "• 참석자: 일반사용자" in text
    assert "• 외부 참석자: 고객사 A" in text


def test_should_purge_reservations_ended_more_than_retention_ago(client: TestClient) -> None:
    now = datetime.now(UTC)
    _create(client, now - timedelta(days=400), attendees=["user@ecminer.com"])
    kept_id = _create(client, now - timedelta(days=300))

    async def purge_and_count() -> tuple[int, list[str], int]:
        async with _sessions()() as db:
            deleted = await purge_expired_reservations(db, now, retention_days=365)
            remaining = list((await db.execute(select(Reservation.id))).scalars().all())
            timetables = (await db.execute(select(func.count()).select_from(Timetable))).scalar_one()
            return deleted, remaining, timetables

    deleted, remaining, timetables = asyncio.run(purge_and_count())
    assert deleted == 1
    assert remaining == [kept_id]
    assert timetables == 1


def test_should_parse_team_webhooks_with_korean_and_ampersand() -> None:
    raw = "R&D센터=https://hooks.slack.com/x; 컨설팅=https://hooks.slack.com/y;broken;=nourl"

    assert slack.parse_team_webhooks(raw) == {
        "R&D센터": "https://hooks.slack.com/x",
        "컨설팅": "https://hooks.slack.com/y",
    }


def test_should_not_post_when_notifications_disabled(
    client: TestClient, posted: Posted, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core import settings

    monkeypatch.setattr(settings, "SLACK_NOTIFICATIONS_ENABLED", False)
    _create(client, datetime(2026, 12, 3, 5, 0, tzinfo=UTC), attendees=["user@ecminer.com"])

    assert posted == []


def test_should_notify_only_teams_whose_members_all_attend(client: TestClient, posted: Posted) -> None:
    from app.infra.user import User

    async def add_dev_member() -> None:
        async with _sessions()() as db:
            db.add(User(id="4", name="개발2", email="dev2@ecminer.com", department="개발팀", password_hash="x"))
            await db.commit()

    asyncio.run(add_dev_member())
    start = datetime(2026, 12, 3, 5, 0, tzinfo=UTC)

    # 개발팀 2명 중 1명만 추가 → 개인 추가로 보고 개발팀 채널에는 보내지 않는다.
    _create(client, start, attendees=["user@ecminer.com"])
    assert [url for url, _ in posted] == ["https://hooks/ops"]
    posted.clear()

    # 개발팀 전원(@개발팀 태그와 같은 결과) → 개발팀 채널에도 보낸다.
    _create(client, start + timedelta(hours=2), attendees=["user@ecminer.com", "dev2@ecminer.com"])
    assert sorted(url for url, _ in posted) == ["https://hooks/dev", "https://hooks/ops"]


def test_should_collapse_fully_attending_teams_in_attendee_line() -> None:
    notice = ReservationNotice(
        title="전사 회의",
        room_name="회의실",
        start_at=datetime(2026, 12, 3, 5, 0, tzinfo=UTC),
        end_at=datetime(2026, 12, 3, 6, 0, tzinfo=UTC),
        creator_name="구지윤",
        creator_department="R&D센터",
        attendees=(("김형준", "R&D센터"), ("권경원", "컨설팅"), ("홍길동", "사업본부")),
        tagged_departments=frozenset({"R&D센터", "컨설팅"}),
    )

    text = format_notice("created", notice)

    assert "• 참석자: 연구소 전원, 컨설팅팀 전원, 홍길동" in text


def test_should_include_agenda_lines_with_limit() -> None:
    agenda = "\n".join(["- 진행 현황 공유", "* 다음 일정", "", "3", "4", "5", "6", "7"])
    notice = ReservationNotice(
        title="주간 회의",
        room_name="회의실",
        start_at=datetime(2026, 12, 3, 5, 0, tzinfo=UTC),
        end_at=datetime(2026, 12, 3, 6, 0, tzinfo=UTC),
        creator_name="구지윤",
        creator_department="R&D센터",
        attendees=(),
        agenda=agenda,
    )

    text = format_notice("created", notice)

    assert "• 주요 안건:\n    - 진행 현황 공유\n    - 다음 일정\n    - 3\n    - 4\n    - 5\n    … 외 2건" in text
    assert "주요 안건" not in format_notice("created", dataclasses.replace(notice, agenda=""))
