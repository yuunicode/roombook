from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.app_notice import NOTICE_KEY, AppNotice, find_notice
from app.service.admin_service import is_admin_user
from app.service.auth_service import AuthUser
from app.service.domain import DomainError

MAX_NOTICE_LENGTH = 1000


@dataclass(frozen=True, slots=True)
class NoticeResult:
    message: str
    updated_by_name: str | None
    updated_at: datetime | None


async def get_notice(db: AsyncSession) -> NoticeResult:
    notice = await find_notice(db)
    if notice is None:
        return NoticeResult(message="", updated_by_name=None, updated_at=None)
    return NoticeResult(message=notice.message, updated_by_name=notice.updated_by_name, updated_at=notice.updated_at)


async def update_notice(message: str, auth_user: AuthUser, db: AsyncSession) -> NoticeResult | DomainError:
    if not is_admin_user(auth_user):
        return DomainError(code="FORBIDDEN", message="관리자만 안내 문구를 수정할 수 있습니다.")
    normalized = message.strip()
    if len(normalized) > MAX_NOTICE_LENGTH:
        return DomainError(code="INVALID_ARGUMENT", message=f"안내 문구는 {MAX_NOTICE_LENGTH}자 이하여야 합니다.")

    notice = await find_notice(db)
    if notice is None:
        notice = AppNotice(key=NOTICE_KEY)
        db.add(notice)
    notice.message = normalized
    notice.updated_by_name = auth_user.name
    await db.commit()
    await db.refresh(notice)
    return NoticeResult(message=notice.message, updated_by_name=notice.updated_by_name, updated_at=notice.updated_at)
