from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> None:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200


def test_should_return_401_when_creating_user_without_login(client: TestClient) -> None:
    response = client.post(
        "/api/users",
        json={
            "id": "new-user",
            "name": "새 사용자",
            "department": "R&D센터",
        },
    )
    assert response.status_code == 401


def test_should_return_403_when_non_admin_creates_user(client: TestClient) -> None:
    _login(client, "user@ecminer.com", "ecminer2")
    response = client.post(
        "/api/users",
        json={
            "id": "new-user",
            "name": "새 사용자",
            "department": "R&D센터",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_should_create_user_when_admin_requests(client: TestClient) -> None:
    _login(client, "admin@ecminer.com", "ecminer")
    response = client.post(
        "/api/users",
        json={
            "id": "new-user",
            "name": "새 사용자",
            "department": "R&D센터",
        },
    )
    assert response.status_code == 201
    assert response.json() == {
        "id": "new-user",
        "name": "새 사용자",
        "email": "new-user@ecminer.com",
        "department": "R&D센터",
        "is_admin": False,
        # 테스트 환경에는 Hiworks 설정이 없어 메일 발송은 실패하지만 등록은 완료된다.
        "welcome_mail_sent": False,
    }

    relogin = client.post(
        "/api/auth/login",
        json={"email": "new-user@ecminer.com", "password": "ecminer"},
    )
    assert relogin.status_code == 200


def test_should_return_409_when_id_or_email_is_duplicated(client: TestClient) -> None:
    _login(client, "admin@ecminer.com", "ecminer")
    duplicated_id = client.post(
        "/api/users",
        json={
            "id": "1",
            "name": "중복 아이디",
            "department": "컨설팅",
        },
    )
    assert duplicated_id.status_code == 409
    assert duplicated_id.json()["error"]["code"] == "USER_ALREADY_EXISTS"

    duplicated_email = client.post(
        "/api/users",
        json={
            "id": "admin",
            "name": "중복 이메일",
            "department": "사업본부",
        },
    )
    assert duplicated_email.status_code == 409
    assert duplicated_email.json()["error"]["code"] == "USER_ALREADY_EXISTS"


def test_should_send_welcome_mail_after_registration(client: TestClient) -> None:
    from app.main import app
    from app.router.auth import get_mail_sender

    sent: list[tuple[str, str, str]] = []

    async def fake_send_mail(to: str, subject: str, content: str) -> None:
        sent.append((to, subject, content))

    app.dependency_overrides[get_mail_sender] = lambda: fake_send_mail
    _login(client, "admin@ecminer.com", "ecminer")

    response = client.post("/api/users", json={"id": "Welcome", "name": "환영", "department": "컨설팅"})

    assert response.status_code == 201
    assert response.json()["welcome_mail_sent"] is True
    assert [(to, subject) for to, subject, _ in sent] == [
        ("welcome@ecminer.com", "[Roombook] 회의실 예약 서비스에 합류하셨습니다")
    ]
    assert "초기 비밀번호: <b>ecminer</b>" in sent[0][2]


def test_should_keep_user_when_welcome_mail_fails(client: TestClient) -> None:
    from app.infra.hiworks_mail import MailSendError
    from app.main import app
    from app.router.auth import get_mail_sender

    async def failing_send_mail(to: str, subject: str, content: str) -> None:
        raise MailSendError("boom")

    app.dependency_overrides[get_mail_sender] = lambda: failing_send_mail
    _login(client, "admin@ecminer.com", "ecminer")

    response = client.post("/api/users", json={"id": "nomail", "name": "메일실패", "department": "컨설팅"})

    assert response.status_code == 201
    assert response.json()["welcome_mail_sent"] is False
    assert "nomail" in {item["id"] for item in client.get("/api/users").json()}
