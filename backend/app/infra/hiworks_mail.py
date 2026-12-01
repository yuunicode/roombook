import logging

import httpx

from app.core.settings import HIWORKS_API_BASE_URL, HIWORKS_OFFICE_TOKEN, HIWORKS_SENDER_ID

logger = logging.getLogger(__name__)


class MailSendError(Exception):
    pass


def is_mail_configured() -> bool:
    return bool(HIWORKS_OFFICE_TOKEN and HIWORKS_SENDER_ID)


async def send_mail(to: str, subject: str, content: str) -> None:
    """Hiworks 오피스 API(webmail/sendMail)로 메일을 보낸다. 실패하면 MailSendError를 던진다."""
    if not is_mail_configured():
        raise MailSendError("HIWORKS_OFFICE_TOKEN / HIWORKS_SENDER_ID가 설정되지 않았습니다.")

    # sendMail은 multipart/form-data를 받는다. files=에 (None, 값)으로 넣어야 multipart로 전송된다.
    form = {
        "to": (None, to),
        "user_id": (None, HIWORKS_SENDER_ID),
        "subject": (None, subject),
        "content": (None, content),
        "save_sent_mail": (None, "N"),
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{HIWORKS_API_BASE_URL}/office/v2/webmail/sendMail",
                headers={"Authorization": f"Bearer {HIWORKS_OFFICE_TOKEN}"},
                files=form,
            )
    except httpx.HTTPError as error:
        raise MailSendError(f"Hiworks 메일 API 호출 실패: {error}") from error

    if response.status_code >= 400:
        logger.error("Hiworks sendMail failed: status=%s body=%s", response.status_code, response.text[:500])
        raise MailSendError(f"Hiworks 메일 발송 실패 (HTTP {response.status_code})")

    # 성공 응답 예: {"code": "SUC", "result": {"successList": [...], "dupList": [], "wrongList": []}}
    try:
        payload = response.json()
    except ValueError as error:
        raise MailSendError("Hiworks 메일 API 응답을 해석할 수 없습니다.") from error
    if not isinstance(payload, dict) or payload.get("code") != "SUC":
        logger.error("Hiworks sendMail rejected: body=%s", response.text[:500])
        raise MailSendError("Hiworks 메일 발송이 거부되었습니다.")
    result = payload.get("result")
    if isinstance(result, dict) and to in (result.get("wrongList") or []):
        raise MailSendError("Hiworks가 수신자 주소를 거부했습니다.")
