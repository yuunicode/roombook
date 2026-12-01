# ERD (Entity Relationship Diagram)

- Revision Date: 2026-12-01
- Version: v3 (alembic head `20261201_03`)

## 다이어그램

```mermaid
erDiagram
    USERS ||--o{ RESERVATIONS : creates
    USERS ||--o{ RESERVATION_ATTENDEES : attends
    TIMETABLES ||--|| RESERVATIONS : booked_as
    RESERVATIONS ||--o{ RESERVATION_ATTENDEES : has

    ROOMS {
        string id PK
        string name
        int capacity
        datetime updated_at
    }

    USERS {
        string id PK
        string name
        string email UK
        string department
        bool is_admin
        bool is_active
        string password_hash
        string temp_password_hash
        datetime temp_password_expires_at
        datetime temp_password_issued_at
        datetime password_reset_requested_at
        bool must_change_password
        datetime updated_at
    }

    TIMETABLES {
        string id PK
        string room_id
        datetime start_at
        datetime end_at
        datetime updated_at
    }

    RESERVATIONS {
        string id PK
        string timetable_id FK
        string user_id FK
        string title
        string purpose
        string agenda_url
        string description
        string external_attendees
        string agenda
        datetime reminder_sent_at
        datetime created_at
        datetime updated_at
    }

    APP_NOTICES {
        string key PK
        string message
        string updated_by_name
        datetime updated_at
    }

    RESERVATION_ATTENDEES {
        string reservation_id PK
        string user_id PK
        datetime created_at
    }
```

## 관계 메모

- `rooms`는 DB FK 없이 `timetables.room_id` 도메인 키로 참조된다.
- `reservations`는 `timetable_id` unique 제약으로 시간 슬롯과 1:1 연결된다.
- `reservation_attendees`는 예약-사용자 N:M 조인 테이블이다(내부 참석자만, 외부 참석자는 `reservations.external_attendees` 텍스트).
