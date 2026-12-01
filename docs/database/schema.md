# Database Schema

- Revision Date: 2026-12-01
- Version: v4 (alembic head `20261201_03`)

## 개요

- `rooms`
- `users`
- `timetables`
- `reservations`
- `reservation_attendees`
- `app_notices`

`20261201_02` 마이그레이션에서 회의록·라벨·AI 관련 테이블(`minutes_locks`, `minutes_live_states`, `reservation_labels`, `user_ai_quotas`, `global_ai_quotas`)과 `reservations`의 `label`, `meeting_content`, `meeting_result`, `other_notes`, `minutes_attachment` 컬럼을 삭제했다.

## 테이블 상세

### `rooms`

| 컬럼 | 타입 | 제약조건 | 설명 |
|------|------|----------|------|
| id | VARCHAR(50) | PK | 회의 공간 ID (`A`, `B`) |
| name | VARCHAR(100) | NOT NULL | 화면 표시 이름 |
| capacity | INTEGER | NOT NULL | 수용 인원 |
| updated_at | TIMESTAMPTZ | DEFAULT NOW(), NOT NULL | 수정 시각 |

### `users`

| 컬럼 | 타입 | 제약조건 | 설명 |
|------|------|----------|------|
| id | VARCHAR(50) | PK | 사용자 ID (= 하이웍스 메일 아이디) |
| name | VARCHAR(100) | NOT NULL | 사용자 이름 |
| email | VARCHAR(255) | UNIQUE, NOT NULL | 로그인 이메일 (`<id>@ecminer.com`) |
| department | VARCHAR(50) | NOT NULL | 부서 (`컨설팅`, `R&D센터`, `사업본부`) — 슬랙 알림 팀 구분에도 사용 |
| is_admin | BOOLEAN | NOT NULL, DEFAULT FALSE | 관리자 여부 |
| is_active | BOOLEAN | NOT NULL, DEFAULT TRUE | 활성 여부 (비활성화 = soft delete) |
| password_hash | VARCHAR(255) | NOT NULL | bcrypt 해시 비밀번호 |
| temp_password_hash | VARCHAR(255) | NULL | 임시 비밀번호 bcrypt 해시 |
| temp_password_expires_at | TIMESTAMPTZ | NULL | 임시 비밀번호 만료 시각 |
| temp_password_issued_at | TIMESTAMPTZ | NULL | 임시 비밀번호 발급 시각 (재요청 간격 제한) |
| password_reset_requested_at | TIMESTAMPTZ | NULL | (미사용) 예전 관리자 발급 흐름의 흔적. 값을 쓰지 않음 |
| must_change_password | BOOLEAN | NOT NULL, DEFAULT FALSE | 임시 비밀번호로 로그인해 변경이 필요한 상태 |
| updated_at | TIMESTAMPTZ | DEFAULT NOW(), NOT NULL | 수정 시각 |

### `timetables`

| 컬럼 | 타입 | 제약조건 | 설명 |
|------|------|----------|------|
| id | VARCHAR(50) | PK | 슬롯 ID |
| room_id | VARCHAR(50) | NOT NULL | 회의실 ID (FK 아님, 도메인 키) |
| start_at | TIMESTAMPTZ | NOT NULL | 시작 시각 |
| end_at | TIMESTAMPTZ | NOT NULL | 종료 시각 |
| updated_at | TIMESTAMPTZ | DEFAULT NOW(), NOT NULL | 수정 시각 |

- `uq_timetables_room_time`: UNIQUE (`room_id`, `start_at`, `end_at`)
- `ck_timetables_end_after_start`: CHECK (`end_at > start_at`)

### `reservations`

| 컬럼 | 타입 | 제약조건 | 설명 |
|------|------|----------|------|
| id | VARCHAR(50) | PK | 예약 ID |
| timetable_id | VARCHAR(50) | FK → timetables (CASCADE), UNIQUE, NOT NULL | 시간 슬롯 |
| user_id | VARCHAR(50) | FK → users (RESTRICT), NOT NULL | 예약자 |
| title | VARCHAR(200) | NOT NULL | 회의 제목 |
| purpose | VARCHAR(500) | NULL | 회의 목적 (화면 미사용) |
| agenda_url | VARCHAR(1000) | NULL | 관련 링크 (화면 미사용) |
| description | VARCHAR(1000) | NULL | 설명 (화면 미사용) |
| external_attendees | VARCHAR(1000) | NULL | 외부 참석자 |
| agenda | VARCHAR(4000) | NULL | 주요 안건 |
| reminder_sent_at | TIMESTAMPTZ | NULL | 시작 전 슬랙 알림 발송 시각 (시간 변경 시 초기화) |
| created_at | TIMESTAMPTZ | DEFAULT NOW(), NOT NULL | 생성 시각 |
| updated_at | TIMESTAMPTZ | DEFAULT NOW(), NOT NULL | 수정 시각 |

### `reservation_attendees`

| 컬럼 | 타입 | 제약조건 | 설명 |
|------|------|----------|------|
| reservation_id | VARCHAR(50) | PK, FK → reservations (CASCADE) | 예약 ID |
| user_id | VARCHAR(50) | PK, FK → users (RESTRICT) | 내부 참석자 |
| created_at | TIMESTAMPTZ | DEFAULT NOW(), NOT NULL | 등록 시각 |

### `app_notices`

| 컬럼 | 타입 | 제약조건 | 설명 |
|------|------|----------|------|
| key | VARCHAR(50) | PK | 현재는 `main` 한 행만 사용 |
| message | TEXT | NOT NULL, DEFAULT '' | 메인 화면 상단 안내 문구 (관리자 수정) |
| updated_by_name | VARCHAR(100) | NULL | 마지막 수정 관리자 이름 |
| updated_at | TIMESTAMPTZ | DEFAULT NOW(), NOT NULL | 수정 시각 |

## 데이터 정책

- 사용자 삭제는 hard delete가 아니라 `users.is_active=false` 비활성화다(예약 기록의 FK 보존).
- 회의 종료(`timetables.end_at`) 후 `RESERVATION_RETENTION_DAYS`(기본 365)일이 지난 예약은 backend 주기 작업이 참석자·시간표와 함께 삭제한다.
- 임시 비밀번호는 평문을 저장하지 않는다. 기존 비밀번호(`password_hash`)는 임시 비밀번호 발급과 무관하게 유지된다.
