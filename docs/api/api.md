# API 명세서

- Revision Date: 2026-12-01
- Version: v3 (앱 1.1.0)

## 공통 사항

- Base URL: `/api`
- Content-Type: `application/json; charset=utf-8`
- Timezone: `Asia/Seoul`
- Datetime Format: ISO8601 with offset
- 인증 방식: `ROOMBOOK_SESSION` HttpOnly 쿠키 (유효기간 1년)

### 공통 에러 응답

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "사용자에게 표시할 메시지"
  }
}
```

### 자주 쓰는 에러 코드

| HTTP | Code | 설명 |
|------|------|------|
| 400 | `INVALID_ARGUMENT` | 요청 값 오류 |
| 400 | `INVALID_PASSWORD` | 현재(또는 임시) 비밀번호 오류 |
| 401 | `UNAUTHORIZED` | 로그인 필요 또는 세션 만료 |
| 403 | `FORBIDDEN` | 관리자 권한 또는 예약 수정 권한 부족 |
| 404 | `NOT_FOUND` | 리소스 없음 |
| 409 | `RESERVATION_CONFLICT` | 시간대 예약 충돌 |
| 409 | `USER_ALREADY_EXISTS` | 중복 사용자 |
| 409 | `CONFLICT` | 관리자 최소 1명 보장 등 충돌 |

### 권한 정책

- `/auth/login`, `/auth/password-reset`, `/release`를 제외한 모든 API는 로그인 쿠키가 필요하다.
- 예약 수정/삭제는 예약자, 내부 참석자, 관리자가 할 수 있다.
- 사용자 등록·수정·비활성화·재활성화, 관리자 권한 변경, 비밀번호 초기화 요청 조회·임시 비밀번호 발급은 관리자만 가능하다.

## 1. 인증 API

### `POST /auth/login`

Request body

```json
{
  "email": "admin@ecminer.com",
  "password": "ecminer"
}
```

Response `200 OK`

```json
{
  "user": {
    "id": "admin",
    "name": "관리자",
    "email": "admin@ecminer.com",
    "is_admin": true,
    "must_change_password": false
  }
}
```

- 로그인 성공 시 세션 쿠키를 발급한다.
- 기존 비밀번호 또는 만료 전 임시 비밀번호로 로그인할 수 있다.
  - 임시 비밀번호로 로그인하면 `must_change_password=true`가 되어 프런트가 비밀번호 변경 화면으로 보낸다.
  - 기존 비밀번호로 로그인하면 발급돼 있던 임시 비밀번호는 폐기된다.

### `GET /auth/me`

응답 본문은 `/auth/login`과 동일하다.

### `POST /auth/logout`

세션 쿠키 삭제. Response `204 No Content`

### `POST /auth/change-password`

Request body

```json
{
  "current_password": "기존 비밀번호 또는 임시 비밀번호",
  "new_password": "new-password"
}
```

- 응답 본문은 `/auth/me`와 동일하다. 성공하면 임시 비밀번호와 `must_change_password`가 정리된다.

### `POST /auth/password-reset`

비밀번호 분실 요청 (로그인 불필요).

Request body

```json
{ "email": "user@ecminer.com" }
```

Response `200 OK` — 계정 존재 여부, 메일 발송 성공 여부와 관계없이 항상 같다.

```json
{ "ok": true }
```

- 등록된 활성 계정이면 임시 비밀번호를 만들어 Hiworks 메일로 보낸다.
- 같은 계정은 `PASSWORD_RESET_COOLDOWN_SECONDS`(기본 300초) 안에 다시 요청해도 보내지 않는다.
- 메일 발송에 실패하면 관리자용 초기화 요청 목록(`GET /users/password-reset-requests`)에 남는다.

## 2. 사용자 API

### `GET /users`

활성 사용자 목록 (참석자 선택 등에 사용).

```json
[
  {
    "id": "admin",
    "name": "관리자",
    "email": "admin@ecminer.com",
    "department": "R&D센터",
    "is_admin": true
  }
]
```

### `GET /users/search`

이름 또는 이메일로 활성 사용자 검색.

| 이름 | 타입 | 필수 | 기본값 | 설명 |
|------|------|------|--------|------|
| q | string | Y | - | 검색어, 최소 1자 |
| limit | int | N | 10 | 1 이상 20 이하 |

### `GET /users/manage` (관리자)

비활성 사용자를 포함한 전체 목록.

```json
[
  {
    "id": "hjkim",
    "name": "김형준",
    "email": "hjkim@ecminer.com",
    "department": "R&D센터",
    "is_admin": false,
    "is_active": true
  }
]
```

### `POST /users` (관리자)

사용자 등록.

```json
{
  "id": "hjkim",
  "name": "김형준",
  "department": "R&D센터"
}
```

- 이메일은 `<id>@ecminer.com`, 초기 비밀번호는 `ecminer`.
- `department`는 `컨설팅`, `R&D센터`, `사업본부` 중 하나.

### `PATCH /users/{user_id}` (관리자)

이름/부서 수정. 두 필드 모두 optional.

```json
{
  "name": "김형준",
  "department": "컨설팅"
}
```

Response: `GET /users/manage`의 항목과 같은 형식.

### `PATCH /users/{user_id}/admin` (관리자)

관리자 권한 부여/해제. `{"is_admin": true}`

- 마지막 관리자 1명은 해제할 수 없다.

### `DELETE /users/{user_id}` (관리자)

사용자 비활성화. Response `{"ok": true}`

- 실제 삭제가 아니라 `is_active=false`, `is_admin=false`로 바꾼다. 로그인과 참석자 목록에서 빠진다.
- 본인 계정은 비활성화할 수 없다.

### `POST /users/{user_id}/reactivate` (관리자)

비활성 사용자를 다시 활성화. Response: `GET /users/manage`의 항목과 같은 형식.

### `GET /users/password-reset-requests` (관리자)

메일 발송에 실패해 관리자 처리가 필요한 비밀번호 초기화 요청 목록.

```json
[
  {
    "id": "hjkim",
    "name": "김형준",
    "email": "hjkim@ecminer.com",
    "department": "R&D센터",
    "requested_at": "2026-12-01T10:00:00+09:00"
  }
]
```

### `POST /users/{user_id}/temp-password` (관리자)

임시 비밀번호 발급. 요청 여부와 관계없이 누구에게나 발급할 수 있고, 해당 사용자의 요청은 목록에서 빠진다.

```json
{
  "user_id": "hjkim",
  "name": "김형준",
  "temp_password": "Ab3dEf7Ghk",
  "expires_at": "2026-12-02T10:00:00+09:00"
}
```

- 평문 임시 비밀번호는 이 응답에서만 볼 수 있다(DB에는 bcrypt 해시만 저장).

## 3. 회의실 API

### `GET /rooms`

```json
[
  { "id": "A", "name": "회의실", "capacity": 30 }
]
```

## 4. 타임테이블 API

### `GET /timetable`

`view` 값에 따라 주간 또는 월간 응답을 반환한다.

| 이름 | 타입 | 필수 | 기본값 | 설명 |
|------|------|------|--------|------|
| view | string | Y | - | `week` 또는 `month` |
| room_id | string | N | `A` | 회의실 ID |

`view=week` 추가 파라미터

| 이름 | 타입 | 필수 | 기본값 | 설명 |
|------|------|------|--------|------|
| anchor_date | date | Y | - | 기준 날짜 |
| start_at | HH:mm | N | `09:00` | 일일 그리드 시작 시각 |
| end_at | HH:mm | N | `18:00` | 일일 그리드 종료 시각 |

`view=month` 추가 파라미터

| 이름 | 타입 | 필수 | 기본값 | 설명 |
|------|------|------|--------|------|
| month | YYYY-MM | Y | - | 조회 월 |
| preview_limit | int | N | 3 | 일자별 미리보기 개수 |

## 5. 예약 API

### `POST /reservations`

```json
{
  "room_id": "A",
  "title": "주간 회의",
  "start_at": "2026-12-03T10:00:00+09:00",
  "end_at": "2026-12-03T11:00:00+09:00",
  "attendees": ["hjkim", "user@ecminer.com"],
  "external_attendees": "고객사 담당자",
  "agenda": "- 진행 현황\n- 다음 일정"
}
```

- `attendees`는 사용자 ID 또는 이메일 목록(내부 참석자).
- `purpose`, `agenda_url`, `description`도 받을 수 있지만 현재 화면에서는 쓰지 않는다.
- 생성 후, 팀원 전원이 참석자인 팀(=@팀 태그)의 슬랙 채널로 알림을 보낸다. 개인만 추가한 예약은 알리지 않는다.

Response `201 Created` — `id`, `room_id`, `room_name`, `title`, `start_at`, `end_at`, `created_at` 등

### `GET /reservations`

전체 예약 목록 (화면 초기 로딩용). 각 항목은 아래 상세 형식과 같다.

### `GET /reservations/{reservation_id}`

예약 상세 (예약자 본인 기준).

```json
{
  "id": "rsv_...",
  "room_id": "A",
  "room_name": "회의실",
  "title": "주간 회의",
  "start_at": "2026-12-03T10:00:00+09:00",
  "end_at": "2026-12-03T11:00:00+09:00",
  "external_attendees": "고객사 담당자",
  "agenda": "- 진행 현황\n- 다음 일정",
  "created_by": { "name": "관리자", "email": "admin@ecminer.com" },
  "attendees": [{ "id": "hjkim", "name": "김형준", "email": "hjkim@ecminer.com" }]
}
```

### `PATCH /reservations/{reservation_id}`

예약 수정. 필드는 생성 API와 같고 모두 optional.

- 회의실/시간 변경 시 충돌 검사를 다시 한다. 시간이 바뀌면 30분 전 알림도 다시 보낸다.
- 변경 후 슬랙 알림을 보낸다(참석자에서 빠진 사람의 팀 포함).

### `DELETE /reservations/{reservation_id}`

예약 취소. Response `204 No Content`. 취소 알림을 슬랙으로 보낸다.

### `GET /reservations/events`

예약 변경 실시간 알림 (Server-Sent Events). 이벤트 이름 `reservation`, 데이터 예:

```json
{ "action": "created", "reservation_id": "rsv_..." }
```

## 6. 안내 문구 API

### `GET /notice`

메인(예약) 화면 맨 위에 표시할 안내 문구. 빈 문자열이면 표시하지 않는다.

```json
{ "message": "시간표를 드래그해서 바로 예약을 추가할 수 있습니다. ...", "updated_by_name": "구지윤", "updated_at": "2026-12-01T14:00:00+09:00" }
```

### `PUT /notice` (관리자)

`{"message": "..."}` — 1000자 이하. 앞뒤 공백은 제거한다.

## 7. 릴리즈 API

### `GET /release`

로그인 불필요. 프런트는 이 값이 자기 번들 버전과 다르면 화면을 새로고침한다.

```json
{ "current_version": "1.1.0" }
```

## 8. 백엔드 주기 작업 (API 아님)

backend 프로세스 안에서 돈다. backend 컨테이너는 1개만 띄운다.

| 작업 | 주기 | 설명 |
|------|------|------|
| 회의 시작 전 알림 | 1분 | 시작 `SLACK_REMINDER_MINUTES`(기본 30)분 전인 예약을 팀 슬랙 채널에 한 번 알림 (`SLACK_NOTIFICATIONS_ENABLED=false`면 발송 안 함) |
| 오래된 예약 삭제 | 1시간 | 회의 종료 후 `RESERVATION_RETENTION_DAYS`(기본 365)일 지난 예약·참석자·시간표 삭제 |
