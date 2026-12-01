import os
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://test:ecminer@localhost:5432/roombook")

SESSION_COOKIE_NAME = "ROOMBOOK_SESSION"
SESSION_COOKIE_MAX_AGE_SECONDS = 60 * 60 * 24 * 365  # 1 year
SESSION_COOKIE_PATH = "/"
_samesite_raw = os.getenv("SESSION_COOKIE_SAMESITE", "lax").lower()
if _samesite_raw == "strict":
    SESSION_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "strict"
elif _samesite_raw == "none":
    SESSION_COOKIE_SAMESITE = "none"
else:
    SESSION_COOKIE_SAMESITE = "lax"
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
SESSION_SIGNING_SECRET = os.getenv("SESSION_SIGNING_SECRET", "change-this-in-production")

# 임시 비밀번호(메일 발송/관리자 발급) 유효 시간(분). 기존 비밀번호도 계속 유효하다.
PASSWORD_RESET_TTL_MINUTES = int(os.getenv("PASSWORD_RESET_TTL_MINUTES", "1440"))
# 같은 계정의 재설정 메일 재요청 최소 간격(초)
PASSWORD_RESET_COOLDOWN_SECONDS = int(os.getenv("PASSWORD_RESET_COOLDOWN_SECONDS", "300"))

# 접속 주소 (메일/슬랙 메시지의 링크용). 예: http://roombook.example.local:9090
APP_PUBLIC_URL = os.getenv("APP_PUBLIC_URL", "").strip().rstrip("/")

# Hiworks 오피스 API (비밀번호 재설정 메일 발송)
HIWORKS_API_BASE_URL = os.getenv("HIWORKS_API_BASE_URL", "https://api.hiworks.com").strip().rstrip("/")
HIWORKS_OFFICE_TOKEN = os.getenv("HIWORKS_OFFICE_TOKEN", "").strip()
HIWORKS_SENDER_ID = os.getenv("HIWORKS_SENDER_ID", "").strip()

# 팀별 슬랙 Incoming Webhook. 형식: "부서명=https://hooks.slack.com/...;부서명=https://..."
SLACK_TEAM_WEBHOOKS = os.getenv("SLACK_TEAM_WEBHOOKS", "").strip()
# 웹훅 설정은 두고 슬랙 발송만 끄고 켜는 스위치
SLACK_NOTIFICATIONS_ENABLED = os.getenv("SLACK_NOTIFICATIONS_ENABLED", "true").lower() == "true"
SLACK_REMINDER_MINUTES = int(os.getenv("SLACK_REMINDER_MINUTES", "30"))

# 회의 종료 후 이 기간(일)이 지난 예약은 자동 삭제한다.
RESERVATION_RETENTION_DAYS = int(os.getenv("RESERVATION_RETENTION_DAYS", "365"))

# 알림/보관 주기 작업 실행 여부 (테스트에서는 끈다)
BACKGROUND_JOBS_ENABLED = os.getenv("BACKGROUND_JOBS_ENABLED", "true").lower() == "true"
