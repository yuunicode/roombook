from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import (
    SESSION_COOKIE_MAX_AGE_SECONDS,
    SESSION_COOKIE_NAME,
    SESSION_COOKIE_PATH,
    SESSION_COOKIE_SAMESITE,
    SESSION_COOKIE_SECURE,
)
from app.infra.db import get_db_session
from app.infra.hiworks_mail import send_mail
from app.service.auth_service import (
    AuthUser,
    SendMail,
    authenticate_user,
    change_password,
    create_session_token,
    get_user_from_session_token,
    request_password_reset,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetResponse(BaseModel):
    ok: bool


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    is_admin: bool
    must_change_password: bool = False


class AuthResponse(BaseModel):
    user: UserResponse


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


@router.post(
    "/login",
    response_model=AuthResponse,
    responses={401: {"model": ErrorResponse}},
)
async def login(
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
) -> AuthResponse | JSONResponse:
    # 이메일/비밀번호를 검증하고 성공 시 1년 만료 세션 쿠키를 발급한다.
    user = await authenticate_user(payload.email, payload.password, db)
    if user is None:
        return _unauthorized_response("이메일 또는 비밀번호가 올바르지 않습니다.")

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=create_session_token(user.id),
        max_age=SESSION_COOKIE_MAX_AGE_SECONDS,
        httponly=True,
        secure=SESSION_COOKIE_SECURE,
        samesite=SESSION_COOKIE_SAMESITE,
        path=SESSION_COOKIE_PATH,
    )
    return AuthResponse(user=_to_user_response(user))


@router.get(
    "/me",
    response_model=AuthResponse,
    responses={401: {"model": ErrorResponse}},
)
async def get_me(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> AuthResponse | JSONResponse:
    # 세션 쿠키를 읽어 현재 로그인 사용자를 반환한다.
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token is None:
        return _unauthorized_response("로그인이 필요합니다.")

    user = await get_user_from_session_token(token, db)
    if user is None:
        return _unauthorized_response("로그인이 필요합니다.")

    return AuthResponse(user=_to_user_response(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout() -> Response:
    cleared_response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cleared_response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        secure=SESSION_COOKIE_SECURE,
        httponly=True,
        samesite=SESSION_COOKIE_SAMESITE,
        path=SESSION_COOKIE_PATH,
    )
    return cleared_response


def _to_user_response(user: AuthUser) -> UserResponse:
    # 서비스 모델을 API 응답 모델로 변환한다.
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        is_admin=user.is_admin,
        must_change_password=user.must_change_password,
    )


def get_mail_sender() -> SendMail:
    # 테스트에서 메일 발송을 대체할 수 있도록 의존성으로 주입한다.
    return send_mail


@router.post("/password-reset", response_model=PasswordResetResponse)
async def password_reset(
    payload: PasswordResetRequest,
    db: AsyncSession = Depends(get_db_session),
    mail_sender: SendMail = Depends(get_mail_sender),
) -> PasswordResetResponse:
    # 임시 비밀번호를 메일로 보낸다. 계정 존재 여부/발송 성공 여부와 관계없이 같은 응답을 준다.
    await request_password_reset(payload.email, db, send_mail=mail_sender)
    return PasswordResetResponse(ok=True)


def _unauthorized_response(message: str) -> JSONResponse:
    # 인증 실패 시 공통 401 에러 응답 포맷을 생성한다.
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={
            "error": {
                "code": "UNAUTHORIZED",
                "message": message,
            }
        },
    )


@router.post(
    "/change-password",
    response_model=AuthResponse,
    responses={
        401: {"model": ErrorResponse},
        400: {"model": ErrorResponse},
    },
)
async def change_password_endpoint(
    payload: ChangePasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> AuthResponse | JSONResponse:
    # 로그인 사용자의 비밀번호를 변경한다.
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token is None:
        return _unauthorized_response("로그인이 필요합니다.")

    user = await get_user_from_session_token(token, db)
    if user is None:
        return _unauthorized_response("로그인이 필요합니다.")

    # 비밀번호 변경
    success = await change_password(
        user.id,
        payload.current_password,
        payload.new_password,
        db,
    )

    if not success:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "error": {
                    "code": "INVALID_PASSWORD",
                    "message": "현재 비밀번호가 올바르지 않습니다.",
                }
            },
        )

    await db.commit()
    refreshed_user = await get_user_from_session_token(token, db)
    return AuthResponse(user=_to_user_response(refreshed_user or user))
