import hashlib
import hmac
import logging
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import bcrypt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import (
    APP_PUBLIC_URL,
    PASSWORD_RESET_COOLDOWN_SECONDS,
    PASSWORD_RESET_TTL_MINUTES,
    SESSION_COOKIE_MAX_AGE_SECONDS,
    SESSION_SIGNING_SECRET,
)
from app.infra.hiworks_mail import MailSendError
from app.infra.user import User, find_user_by_email_ci, find_user_by_id

logger = logging.getLogger(__name__)

SendMail = Callable[[str, str, str], Awaitable[None]]

# 헷갈리는 문자(0/O, 1/l/I)를 뺀 임시 비밀번호 문자 집합
_TEMP_PASSWORD_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
_TEMP_PASSWORD_LENGTH = 10


@dataclass(frozen=True, slots=True)
class AuthUser:
    id: str
    name: str
    email: str
    is_admin: bool
    must_change_password: bool = False


def _to_auth_user(user: User) -> AuthUser:
    return AuthUser(
        id=user.id,
        name=user.name,
        email=user.email,
        is_admin=user.is_admin,
        must_change_password=user.must_change_password,
    )


async def authenticate_user(email: str, password: str, db: AsyncSession) -> AuthUser | None:
    # 이메일로 사용자를 찾고 기존 비밀번호 또는 유효한 임시 비밀번호가 일치하면 인증된 사용자 정보를 반환한다.
    user = await _find_user_by_email(db, email)
    if user is None:
        return None

    if verify_password(password, user.password_hash):
        # 본인이 기존 비밀번호로 로그인했다면 남아 있는 임시 비밀번호는 폐기한다.
        if user.temp_password_hash is not None or user.must_change_password:
            _clear_temp_password(user)
            await db.commit()
        return _to_auth_user(user)

    if _is_valid_temp_password(user, password):
        # 임시 비밀번호로 로그인하면 비밀번호 변경 전까지 변경 화면으로 보낸다.
        user.must_change_password = True
        await db.commit()
        return _to_auth_user(user)

    return None


def create_session_token(user_id: str) -> str:
    # user_id와 만료시각을 서명해 위변조를 막는 세션 토큰을 만든다.
    expires_at = _now_unix() + SESSION_COOKIE_MAX_AGE_SECONDS
    payload = f"{user_id}:{expires_at}"
    signature = _sign(payload)
    return f"{payload}:{signature}"


async def get_user_from_session_token(token: str, db: AsyncSession) -> AuthUser | None:
    # 세션 토큰을 검증하고 유효하면 사용자 정보를 반환한다.
    parsed_user_id = _verify_session_token(token)
    if parsed_user_id is None:
        return None

    user = await _find_user_by_id(db, parsed_user_id)
    if user is None:
        return None

    return _to_auth_user(user)


def _verify_session_token(token: str) -> str | None:
    # 토큰 구조/서명/만료시간을 확인하고 통과하면 user_id를 반환한다.
    parts = token.split(":")
    if len(parts) != 3:
        return None

    user_id, expires_at_str, signature = parts
    payload = f"{user_id}:{expires_at_str}"
    expected_signature = _sign(payload)

    if not hmac.compare_digest(signature, expected_signature):
        return None

    try:
        expires_at = int(expires_at_str)
    except ValueError:
        return None

    if expires_at < _now_unix():
        return None

    return user_id


def _sign(payload: str) -> str:
    # 서버 비밀키로 payload를 HMAC-SHA256 서명한다.
    return hmac.new(
        SESSION_SIGNING_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


async def change_password(
    user_id: str,
    current_password: str,
    new_password: str,
    db: AsyncSession,
) -> bool:
    """사용자의 비밀번호를 변경합니다. 성공 시 True를 반환합니다."""
    user = await _find_user_by_id(db, user_id)
    if user is None:
        return False

    # 현재 비밀번호 확인 (임시 비밀번호로도 변경 가능)
    if not verify_password(current_password, user.password_hash) and not _is_valid_temp_password(
        user, current_password
    ):
        return False

    # 새 비밀번호로 업데이트하고 임시 비밀번호 상태를 정리한다.
    user.password_hash = hash_password(new_password)
    _clear_temp_password(user)
    db.add(user)
    return True


async def request_password_reset(email: str, db: AsyncSession, send_mail: SendMail) -> None:
    """임시 비밀번호를 만들어 계정 이메일(Hiworks)로 보낸다.

    - 등록되지 않은 이메일이어도 같은 결과를 돌려 계정 존재 여부를 노출하지 않는다.
    - 기존 비밀번호는 그대로 유효하므로 타인이 요청해도 계정이 잠기지 않는다.
    - 메일 발송에 실패하면 관리자 패널의 '초기화 요청' 목록에 남겨 관리자가 직접 발급하게 한다.
    """
    user = await _find_user_by_email(db, email)
    if user is None:
        return

    now = datetime.now(UTC)
    issued_at = _as_utc(user.temp_password_issued_at)
    if issued_at is not None and now - issued_at < timedelta(seconds=PASSWORD_RESET_COOLDOWN_SECONDS):
        return  # 짧은 시간 안의 반복 요청은 무시 (메일 폭탄 방지)

    temp_password = _generate_temp_password()
    try:
        await send_mail(user.email, *_build_reset_mail(user.name, temp_password))
    except MailSendError as error:
        logger.error("password reset mail failed for user_id=%s: %s", user.id, error)
        user.password_reset_requested_at = now
        await db.commit()
        return

    _set_temp_password(user, temp_password, now)
    await db.commit()


def issue_temp_password(user: User) -> tuple[str, datetime]:
    """관리자 발급용. 임시 비밀번호를 설정하고 (평문, 만료시각)을 돌려준다. 커밋은 호출자가 한다."""
    temp_password = _generate_temp_password()
    expires_at = _set_temp_password(user, temp_password, datetime.now(UTC))
    return temp_password, expires_at


def _set_temp_password(user: User, temp_password: str, now: datetime) -> datetime:
    expires_at = now + timedelta(minutes=PASSWORD_RESET_TTL_MINUTES)
    user.temp_password_hash = hash_password(temp_password)
    user.temp_password_expires_at = expires_at
    user.temp_password_issued_at = now
    user.password_reset_requested_at = None
    return expires_at


def _build_reset_mail(name: str, temp_password: str) -> tuple[str, str]:
    hours = PASSWORD_RESET_TTL_MINUTES // 60
    ttl_text = f"{hours}시간" if PASSWORD_RESET_TTL_MINUTES % 60 == 0 else f"{PASSWORD_RESET_TTL_MINUTES}분"
    login_line = f'<p>접속 주소: <a href="{APP_PUBLIC_URL}">{APP_PUBLIC_URL}</a></p>' if APP_PUBLIC_URL else ""
    subject = "[Roombook] 임시 비밀번호 안내"
    content = (
        f"<p>{name}님, 회의실 예약(Roombook) 비밀번호 재설정 요청이 접수되었습니다.</p>"
        f"<p>임시 비밀번호: <b>{temp_password}</b></p>"
        f"<p>임시 비밀번호는 {ttl_text} 동안 유효합니다. 로그인하면 바로 새 비밀번호로 변경해 주세요.</p>"
        f"{login_line}"
        "<p>본인이 요청하지 않았다면 이 메일은 무시하셔도 됩니다. 기존 비밀번호는 그대로 사용할 수 있습니다.</p>"
    )
    return subject, content


def _generate_temp_password() -> str:
    return "".join(secrets.choice(_TEMP_PASSWORD_ALPHABET) for _ in range(_TEMP_PASSWORD_LENGTH))


def _is_valid_temp_password(user: User, password: str) -> bool:
    if user.temp_password_hash is None:
        return False
    expires_at = _as_utc(user.temp_password_expires_at)
    if expires_at is None or expires_at <= datetime.now(UTC):
        return False
    return verify_password(password, user.temp_password_hash)


def _clear_temp_password(user: User) -> None:
    user.temp_password_hash = None
    user.temp_password_expires_at = None
    user.must_change_password = False


def _as_utc(value: datetime | None) -> datetime | None:
    # SQLite(테스트)는 tz 정보 없이 돌려주므로 UTC로 간주한다.
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


async def _find_user_by_email(db: AsyncSession, email: str) -> User | None:
    # 이메일 정규화 후 users 테이블에서 사용자를 찾는다.
    return await find_user_by_email_ci(db, email)


async def _find_user_by_id(db: AsyncSession, user_id: str) -> User | None:
    # user_id로 users 테이블에서 사용자를 찾는다.
    return await find_user_by_id(db, user_id)


def _now_unix() -> int:
    # 현재 UTC 시각을 유닉스 타임스탬프로 반환한다.
    return int(datetime.now(UTC).timestamp())
