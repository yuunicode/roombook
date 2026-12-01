# 프로젝트 온보딩 가이드

Roombook은 React 프런트엔드와 FastAPI 백엔드로 구성된 사내 회의실 예약 서비스입니다.
주요 기능은 회의실 예약(주간 전체 보기 타임테이블), 팀별 슬랙 알림, 비밀번호 분실 처리(Hiworks 메일), 관리자 사용자 관리입니다.

## 현재 구조

```text
src/
  api/          백엔드 API 호출
  components/   타임테이블, 예약 다이얼로그
  layouts/      상단 헤더(사용자 메뉴)
  pages/        TimetablePage(메인), AdminPage, Login/ForgotPassword/ChangePassword
  stores/       앱 전역 상태(appState)

backend/app/
  core/         설정(settings), 릴리즈 버전
  infra/        DB 모델·접근 함수, 외부 연동(hiworks_mail, slack)
  router/       HTTP 요청/응답, 인증 체크
  service/      도메인 규칙, 알림(notification_service), 주기 작업(background_jobs)
```

### 백엔드 레이어

- `router`: HTTP 요청/응답 모델과 인증 체크
- `service`: 유스케이스와 도메인 규칙
- `infra`: DB 세션, SQLAlchemy ORM 모델과 대상별 DB 접근 함수, 외부 API 어댑터
  - `user.py`, `reservation.py`처럼 ORM 모델과 그 대상의 DB 접근 함수가 한 모듈에 있다
  - `hiworks_mail.py`: Hiworks `webmail/sendMail` 호출
  - `slack.py`: 팀별 Incoming Webhook 호출

## 프런트엔드 개요

- Vite + React + TypeScript, 싱글 페이지(접속하면 바로 타임테이블)
- 화면
  - 로그인 / 비밀번호 분실 / 비밀번호 변경(임시 비밀번호 로그인 시 강제)
  - 주간 전체 보기 타임테이블(날짜마다 회의실별 칸, 내 회의 보라색 강조, 다음 회의 칩)과 예약 다이얼로그 (회의실, 제목, 내부·외부 참석자, 주요 안건)
  - 맨 위 안내 문구(관리자 패널에서 수정)
  - 관리자 패널(사용자 메뉴에서 진입): 안내 문구 수정, 사용자 등록·수정·비활성화·재활성화·영구 삭제, 관리자 지정, 머리글 클릭 정렬
- 내부 참석자 입력에서 `@연구소`, `@R&D센터`, `@컨설팅`을 입력하면 해당 부서 전원이 추가된다.
- 서버 버전(`/api/release`)이 번들 버전과 다르면 화면을 조용히 새로고침한다(버전은 화면에 표시하지 않음).

## 백엔드 핵심 기능

- 세션 쿠키 기반 로그인, 비밀번호 분실 시 Hiworks 메일로 임시 비밀번호 발급
- 회의실 목록, 주간/월간 타임테이블 조회
- 예약 생성/수정/삭제, 실시간 변경 이벤트(SSE)
- 예약 생성·변경·취소·시작 30분 전 팀별 슬랙 알림
- 회의 종료 후 365일 지난 예약 자동 삭제

## 로컬 실행

### Frontend

```bash
npm install
npm run dev
```

기본 주소: `http://localhost:5173` (`/api`는 vite 프록시로 backend에 연결)

### Backend

```bash
cd backend
uv sync --extra dev
uv run uvicorn app.main:app --reload --env-file .env
```

- 로컬 DB는 저장소 루트의 `docker-compose.yml`(PostgreSQL만)로 띄울 수 있다.
- Hiworks/Slack 값을 비워 두면 메일·슬랙 발송은 건너뛴다(메일 실패 요청은 관리자 패널에 쌓임).
- 테스트: `uv run pytest`, 린트: `uv run ruff check app tests alembic`, 타입: `uv run mypy app`

## 자주 보는 파일

- 메인 화면: `src/pages/TimetablePage.tsx`
- 예약 다이얼로그: `src/components/ReservationDialog.tsx`, `ReservationStatusDialog.tsx`
- 관리자 페이지: `src/pages/AdminPage.tsx`
- 백엔드 진입점(주기 작업 시작): `backend/app/main.py`
- 예약: `backend/app/router/reservation.py`, `backend/app/service/reservation_service.py`
- 알림/주기 작업: `backend/app/service/notification_service.py`, `backend/app/service/background_jobs.py`
- 인증/비밀번호: `backend/app/service/auth_service.py`

## 개발 메모

- 운영 배포는 [docs/deploy/README.md](../deploy/README.md) 기준이다(서버 한 대, `docker-compose.prod.yml`).
- backend는 1개만 실행한다. 주기 작업이 프로세스 안에서 돌기 때문에 여러 개면 알림이 중복된다.
- 사용자 삭제는 비활성화 방식이라 데이터 확인 시 `is_active`를 함께 봐야 한다.
- 현재 CORS 허용 오리진은 `http://localhost:5173` 단일 값이다(운영은 nginx 같은 오리진 프록시라 무관).
