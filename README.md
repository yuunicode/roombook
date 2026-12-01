# Meeting Room Reservation (FastAPI + React)

회의실 예약을 **타임테이블 중심 UI**로 빠르게 처리하는 사내용 웹앱입니다.
접속하면 회의실과 회의테이블의 이번 주 예약을 한 화면(주간 전체 보기)에서 볼 수 있습니다.
인증은 **회사 도메인 이메일 + 비밀번호** 기반이며, 로그인 후에는 우측 상단에 **사용자 이름**이 표시되고, 사용자 메뉴에서 관리자 패널·비밀번호 변경·로그아웃을 할 수 있습니다.

---

## 주요 기능

### 타임테이블 UI (싱글 페이지)
- 접속하면 바로 **주간 전체 보기** 하나만 표시: 월~금, 날짜마다 회의실/회의테이블 칸으로 나눔(블럭에는 제목만). 월간 보기와 회의실별 보기는 없음
- 시간표를 **드래그**하면 그 칸의 회의실로 예약 생성 창이 열림. 상단 **[+ 예약]** 버튼으로도 열 수 있음(회의실은 창에서 선택)
- 내 회의(예약자·참석자)는 **보라색 블럭**, 다른 사람 회의는 회색
- 상단 **다음 회의** 칩에 가장 가까운 내 회의와 남은 시간 표시, **내 일정** 버튼으로 7일 안의 내 회의 목록 확인
- 맨 위 **안내 문구**는 관리자 패널에서 수정. 관리자 패널은 사용자 메뉴에서 진입

### 예약
- 예약 생성/조회/수정/삭제
- 동시성 충돌 시 **409 RESERVATION_CONFLICT** 반환 → 프론트에서 재조회로 UI 갱신
- 예약 카드에는 회의 제목, 참석자, **주요 안건**만 저장 (회의록 기능 없음)
- `@연구소`/`@컨설팅`처럼 팀 전원을 초대한 예약은 생성·변경·취소, 회의 30분 전에 그 팀 슬랙 채널로 알림 (`SLACK_NOTIFICATIONS_ENABLED`로 on/off)
- 회의 종료 후 1년(365일)이 지난 예약은 자동 삭제

### 인증 (이메일/비밀번호)
- 우측 상단 [로그인] 클릭 → 이메일/비밀번호 입력
- 인증 성공 시 **세션 쿠키(HttpOnly)** 발급
- 세션 쿠키 유지 기간: **1년**
- 이후 사이트 접속 시 [로그인] 대신 **사용자 이름 표시**
- 사용자 메뉴에서 **로그아웃 가능**
- **비밀번호 분실**: 로그인 화면에서 요청 → Hiworks 메일로 임시 비밀번호 발송 → 임시 비밀번호로 로그인 시 비밀번호 변경 강제

### 참석자 태그(연동)
- 예약 생성/수정 시 참석자를 **태그/자동완성**으로 선택
- `@연구소`, `@R&D센터`, `@컨설팅`처럼 **@팀명**을 입력하면 해당 부서 전원을 한 번에 추가

### 관리자 패널
- 사용자 등록, 수정(이름·부서), 비활성화/재활성화, 관리자 지정
- 사용자 표 머리글(ID·이름·이메일·부서·권한·상태)을 눌러 정렬, 잘못 등록한 계정 영구 삭제(예약 기록이 없을 때)

---

## 기술 스택

### Backend
- **FastAPI** + SQLAlchemy 2.0 (async)
- Session Cookie Auth (HttpOnly)
- DB: PostgreSQL
- Migration: Alembic

### Frontend
- React (Vite + TypeScript)
- 주간 캘린더(react-big-calendar, 회의실별 칸 나눔)
- API 통신: fetch

### Deployment
- 운영 서버 한 대에서 PostgreSQL + backend + frontend를 docker compose로 운영

## 현재 배포 기준

- `v*` 태그를 push하면 GitHub Actions가 backend/frontend 이미지를 빌드해 GHCR(`ghcr.io/yuunicode/roombook-*`)에 올린다.
- 운영 서버는 빌드 없이 `docker-compose.prod.yml` + `.env.prod`만으로 이미지를 받아 `postgres + backend + frontend`를 실행한다.
- DB 포트는 외부에 공개하지 않고, 사용자는 `http://<서버주소>:9090`으로 접속한다.
- backend는 시작 시 마이그레이션과 사용자 시드를 자동 실행하고,
  회의 30분 전 슬랙 알림과 1년(365일) 지난 예약 삭제를 주기적으로 처리한다.
- Hiworks(비밀번호 분실 메일), Slack(팀별 예약 알림) 호출을 위해 아웃바운드 인터넷 연결이 필요하다.

```bash
# 릴리즈 (개발 PC)
git tag v1.1.1 && git push origin v1.1.1

# 배포 (서버)
docker compose --env-file .env.prod -f docker-compose.prod.yml pull
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d
```

기존 운영(71번 PC)에서 DB를 옮기는 절차, 백업/업데이트, 알림 설정은
[docs/deploy/README.md](./docs/deploy/README.md)를 참고한다.

---

## API 규약

### 공통

#### Base
- Base URL: `/api`
- Content-Type: `application/json; charset=utf-8`

#### Timezone / Format
- Timezone: `Asia/Seoul`
- Date: `YYYY-MM-DD`
- Datetime: ISO8601 with offset (예: `2026-01-27T09:00:00+09:00`)

#### 공통 에러 응답 포맷

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "사용자에게 표시할 메시지"
  }
}
```

전체 API 명세는 [docs/api/api.md](./docs/api/api.md), DB 구조는 [docs/database/schema.md](./docs/database/schema.md)를 참고한다.

### 공통 에러 코드

| HTTP Status | Code | Description |
|-------------|------|-------------|
| 400 | `INVALID_REQUEST` | 요청 형식이 잘못됨 |
| 401 | `UNAUTHORIZED` | 인증 필요 |
| 403 | `FORBIDDEN` | 권한 없음 |
| 404 | `NOT_FOUND` | 리소스를 찾을 수 없음 |
| 409 | `RESERVATION_CONFLICT` | 예약 시간 충돌 |
| 500 | `INTERNAL_ERROR` | 서버 내부 오류 |

---

## 개발 환경 설정

### 환경 변수 파일 분리

```bash
cp .env.example .env
cp backend/.env.example backend/.env
```

### PostgreSQL (Docker)

```bash
docker compose --env-file .env up -d postgres   # 로컬 개발용 DB (docker-compose.yml)
docker compose --env-file .env ps
```

### Backend

```bash
cd backend
uv sync --extra dev
uv run uvicorn app.main:app --reload --env-file .env --host 0.0.0.0 --port 9191
```

### Frontend

```bash
npm install
npm run dev
```

### Pre-commit Hooks

커밋 전 자동으로 린트/포맷 검사가 실행됩니다.

- **Frontend**: ESLint + Prettier (via lint-staged)
- **Backend**: Ruff + mypy
