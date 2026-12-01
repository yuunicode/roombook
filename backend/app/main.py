import asyncio
import contextlib
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core import settings
from app.core.release import get_current_version
from app.infra.db import SessionLocal
from app.router.auth import router as auth_router
from app.router.notice import router as notice_router
from app.router.release import router as release_router
from app.router.reservation import router as reservation_router
from app.router.rooms import router as rooms_router
from app.router.timetable import router as timetable_router
from app.router.users import router as users_router
from app.service.background_jobs import run_background_jobs


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # 회의 시작 전 슬랙 알림, 오래된 예약 정리 작업을 백그라운드로 돌린다.
    task = asyncio.create_task(run_background_jobs(SessionLocal)) if settings.BACKGROUND_JOBS_ENABLED else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


app = FastAPI(
    title="Roombook API",
    description="회의실 예약 시스템 API",
    version=get_current_version(),
    lifespan=lifespan,
)

# 프론트와 백엔드의 오리진이 다르기때문에
# 프론트가 백엔드 API에 접근할 수 있도록 CORS 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # 여기서오는 브라우저만 허용
    allow_credentials=True,  # 쿠키/인증정보 포함 허용
    allow_methods=["*"],  # HTTP 메서드 전부 허용 (GET, POST, etc)
    allow_headers=["*"],  # 요청헤더 전부 허용 (Authorization, Content-Type, etc)
)

app.include_router(auth_router)
app.include_router(notice_router)
app.include_router(release_router)
app.include_router(rooms_router)
app.include_router(timetable_router)
app.include_router(reservation_router)
app.include_router(users_router)
