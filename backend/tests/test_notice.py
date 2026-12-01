from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> None:
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def test_should_return_empty_notice_by_default_and_require_login(client: TestClient) -> None:
    assert client.get("/api/notice").status_code == 401

    _login(client, "user@ecminer.com", "ecminer2")
    assert client.get("/api/notice").json()["message"] == ""


def test_should_let_admin_update_notice(client: TestClient) -> None:
    _login(client, "admin@ecminer.com", "ecminer")

    updated = client.put("/api/notice", json={"message": "  드래그해서 예약하세요  "})
    assert updated.status_code == 200
    assert updated.json()["message"] == "드래그해서 예약하세요"
    assert updated.json()["updated_by_name"] == "admin"
    assert client.get("/api/notice").json()["message"] == "드래그해서 예약하세요"


def test_should_forbid_non_admin_notice_update(client: TestClient) -> None:
    _login(client, "user@ecminer.com", "ecminer2")

    assert client.put("/api/notice", json={"message": "x"}).status_code == 403
