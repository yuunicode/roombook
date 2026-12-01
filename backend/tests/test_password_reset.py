import pytest
from fastapi.testclient import TestClient

from app.infra.hiworks_mail import MailSendError
from app.main import app
from app.router.auth import get_mail_sender

Mail = tuple[str, str, str]


@pytest.fixture()
def sent_mails(client: TestClient) -> list[Mail]:
    mails: list[Mail] = []

    async def fake_send_mail(to: str, subject: str, content: str) -> None:
        mails.append((to, subject, content))

    app.dependency_overrides[get_mail_sender] = lambda: fake_send_mail
    return mails


@pytest.fixture()
def failing_mail(client: TestClient) -> None:
    async def failing_send_mail(to: str, subject: str, content: str) -> None:
        raise MailSendError("boom")

    app.dependency_overrides[get_mail_sender] = lambda: failing_send_mail


def _temp_password_from(mail: Mail) -> str:
    return mail[2].split("<b>", 1)[1].split("</b>", 1)[0]


def _login(client: TestClient, email: str, password: str):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _logout(client: TestClient) -> None:
    client.post("/api/auth/logout")
    client.cookies.clear()


def test_should_mail_temp_password_and_force_change_on_login(client: TestClient, sent_mails: list[Mail]) -> None:
    response = client.post("/api/auth/password-reset", json={"email": "USER@ecminer.com"})

    assert response.json() == {"ok": True}
    assert [mail[0] for mail in sent_mails] == ["user@ecminer.com"]
    temp_password = _temp_password_from(sent_mails[0])

    login = _login(client, "user@ecminer.com", temp_password)
    assert login.status_code == 200
    assert login.json()["user"]["must_change_password"] is True
    assert client.get("/api/auth/me").json()["user"]["must_change_password"] is True

    changed = client.post(
        "/api/auth/change-password",
        json={"current_password": temp_password, "new_password": "new-password-1"},
    )
    assert changed.status_code == 200
    assert changed.json()["user"]["must_change_password"] is False

    assert _login(client, "user@ecminer.com", temp_password).status_code == 401
    assert _login(client, "user@ecminer.com", "ecminer2").status_code == 401
    assert _login(client, "user@ecminer.com", "new-password-1").status_code == 200


def test_should_keep_existing_password_valid_and_drop_temp_on_normal_login(
    client: TestClient, sent_mails: list[Mail]
) -> None:
    client.post("/api/auth/password-reset", json={"email": "user@ecminer.com"})
    temp_password = _temp_password_from(sent_mails[0])

    login = _login(client, "user@ecminer.com", "ecminer2")
    assert login.json()["user"]["must_change_password"] is False
    assert _login(client, "user@ecminer.com", temp_password).status_code == 401


def test_should_not_resend_within_cooldown(client: TestClient, sent_mails: list[Mail]) -> None:
    client.post("/api/auth/password-reset", json={"email": "user@ecminer.com"})
    client.post("/api/auth/password-reset", json={"email": "user@ecminer.com"})

    assert len(sent_mails) == 1


def test_should_accept_unknown_email_silently(client: TestClient, sent_mails: list[Mail]) -> None:
    response = client.post("/api/auth/password-reset", json={"email": "nobody@ecminer.com"})

    assert response.json() == {"ok": True}
    assert sent_mails == []


def test_should_queue_request_for_admin_when_mail_fails(client: TestClient, failing_mail: None) -> None:
    response = client.post("/api/auth/password-reset", json={"email": "user@ecminer.com"})
    assert response.json() == {"ok": True}

    _login(client, "admin@ecminer.com", "ecminer")
    requests = client.get("/api/users/password-reset-requests").json()
    assert [item["email"] for item in requests] == ["user@ecminer.com"]

    issued = client.post("/api/users/2/temp-password")
    assert issued.status_code == 200
    assert client.get("/api/users/password-reset-requests").json() == []
    _logout(client)

    login = _login(client, "user@ecminer.com", issued.json()["temp_password"])
    assert login.json()["user"]["must_change_password"] is True


def test_should_forbid_non_admin_from_reset_admin_endpoints(client: TestClient) -> None:
    _login(client, "user@ecminer.com", "ecminer2")

    assert client.get("/api/users/password-reset-requests").status_code == 403
    assert client.post("/api/users/3/temp-password").status_code == 403
