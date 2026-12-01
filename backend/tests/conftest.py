import asyncio
from collections.abc import AsyncGenerator, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core import settings
from app.infra import (  # noqa: F401
    app_notice,
    reservation,
    reservation_attendee,
    room,
    timetable,
    user,
)
from app.infra.db import Base, get_db_session
from app.infra.room import Room
from app.infra.user import User
from app.main import app
from app.service.auth_service import hash_password


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(settings, "BACKGROUND_JOBS_ENABLED", False)
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_local = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def setup_db() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        async with session_local() as session:
            session.add_all(
                [
                    Room(id="A", name="회의실", capacity=30),
                    Room(id="B", name="회의테이블", capacity=6),
                    User(
                        id="1",
                        name="admin",
                        email="admin@ecminer.com",
                        department="운영팀",
                        is_admin=True,
                        password_hash=hash_password("ecminer"),
                    ),
                    User(
                        id="2",
                        name="일반사용자",
                        email="user@ecminer.com",
                        department="개발팀",
                        is_admin=False,
                        password_hash=hash_password("ecminer2"),
                    ),
                    User(
                        id="3",
                        name="외부사용자",
                        email="outsider@ecminer.com",
                        department="영업팀",
                        is_admin=False,
                        password_hash=hash_password("ecminer3"),
                    ),
                ]
            )
            await session.commit()

    async def override_get_db_session() -> AsyncGenerator[AsyncSession, None]:
        async with session_local() as session:
            yield session

    asyncio.run(setup_db())
    app.dependency_overrides[get_db_session] = override_get_db_session
    app.state.test_session_factory = session_local

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    asyncio.run(engine.dispose())
