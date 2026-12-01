import logging

import httpx

from app.core.settings import SLACK_TEAM_WEBHOOKS

logger = logging.getLogger(__name__)


def parse_team_webhooks(raw: str) -> dict[str, str]:
    """'부서명=URL;부서명=URL' 형식을 {부서명: URL}로 바꾼다."""
    webhooks: dict[str, str] = {}
    for entry in raw.split(";"):
        department, sep, url = entry.partition("=")
        if sep and department.strip() and url.strip():
            webhooks[department.strip()] = url.strip()
    return webhooks


TEAM_WEBHOOKS = parse_team_webhooks(SLACK_TEAM_WEBHOOKS)


async def post_webhook(url: str, text: str) -> None:
    """슬랙 Incoming Webhook으로 메시지를 보낸다. 실패해도 예외를 올리지 않고 로그만 남긴다."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, json={"text": text})
        if response.status_code >= 400:
            logger.error("Slack webhook failed: status=%s body=%s", response.status_code, response.text[:300])
    except httpx.HTTPError as error:
        logger.error("Slack webhook error: %s", error)
