from datetime import datetime

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import SESSION_COOKIE_NAME
from app.infra.db import get_db_session
from app.service.auth_service import AuthUser, get_user_from_session_token
from app.service.domain import DomainError
from app.service.notice_service import NoticeResult, get_notice, update_notice

router = APIRouter(prefix="/api/notice", tags=["notice"])


class NoticeResponse(BaseModel):
    message: str
    updated_by_name: str | None = None
    updated_at: datetime | None = None


class UpdateNoticeRequest(BaseModel):
    message: str


@router.get("", response_model=NoticeResponse)
async def get_notice_api(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> NoticeResponse | JSONResponse:
    if await _require_auth_user(request, db) is None:
        return _error_response(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "로그인이 필요합니다.")
    return _to_response(await get_notice(db))


@router.put("", response_model=NoticeResponse)
async def update_notice_api(
    payload: UpdateNoticeRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> NoticeResponse | JSONResponse:
    auth_user = await _require_auth_user(request, db)
    if auth_user is None:
        return _error_response(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "로그인이 필요합니다.")
    result = await update_notice(payload.message, auth_user, db)
    if isinstance(result, DomainError):
        code = status.HTTP_403_FORBIDDEN if result.code == "FORBIDDEN" else status.HTTP_400_BAD_REQUEST
        return _error_response(code, result.code, result.message)
    return _to_response(result)


def _to_response(result: NoticeResult) -> NoticeResponse:
    return NoticeResponse(
        message=result.message,
        updated_by_name=result.updated_by_name,
        updated_at=result.updated_at,
    )


async def _require_auth_user(request: Request, db: AsyncSession) -> AuthUser | None:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token is None:
        return None
    return await get_user_from_session_token(token, db)


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": {"code": code, "message": message}})
