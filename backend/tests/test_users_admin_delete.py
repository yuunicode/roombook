from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> None:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200


def test_should_return_401_when_deleting_user_without_login(client: TestClient) -> None:
    response = client.delete("/api/users/2")
    assert response.status_code == 401


def test_should_return_403_when_non_admin_deletes_user(client: TestClient) -> None:
    _login(client, "user@ecminer.com", "ecminer2")
    response = client.delete("/api/users/1")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_should_return_400_when_admin_deletes_self(client: TestClient) -> None:
    _login(client, "admin@ecminer.com", "ecminer")
    response = client.delete("/api/users/1")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_ARGUMENT"


def test_should_return_409_when_demoting_last_admin(client: TestClient) -> None:
    _login(client, "admin@ecminer.com", "ecminer")
    response = client.patch("/api/users/1/admin", json={"is_admin": False})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_should_deactivate_user_when_admin_requests(client: TestClient) -> None:
    _login(client, "admin@ecminer.com", "ecminer")

    response = client.delete("/api/users/2")
    assert response.status_code == 200
    assert response.json() == {"ok": True}

    users_response = client.get("/api/users")
    assert users_response.status_code == 200
    user_ids = {item["id"] for item in users_response.json()}
    assert "2" not in user_ids

    relogin = client.post(
        "/api/auth/login",
        json={"email": "user@ecminer.com", "password": "ecminer2"},
    )
    assert relogin.status_code == 401

    _login(client, "admin@ecminer.com", "ecminer")
    search_response = client.get("/api/users/search", params={"q": "user@ecminer.com"})
    assert search_response.status_code == 200
    assert all(item["email"] != "user@ecminer.com" for item in search_response.json())


def test_should_edit_deactivate_and_reactivate_user_as_admin(client: TestClient) -> None:
    client.post("/api/auth/login", json={"email": "admin@ecminer.com", "password": "ecminer"})

    edited = client.patch("/api/users/2", json={"name": "새이름", "department": "컨설팅"})
    assert edited.status_code == 200
    assert edited.json()["name"] == "새이름"
    assert edited.json()["department"] == "컨설팅"

    assert client.delete("/api/users/2").status_code == 200
    managed = {item["id"]: item for item in client.get("/api/users/manage").json()}
    assert managed["2"]["is_active"] is False
    assert "2" not in {item["id"] for item in client.get("/api/users").json()}

    reactivated = client.post("/api/users/2/reactivate")
    assert reactivated.status_code == 200
    assert reactivated.json()["is_active"] is True


def test_should_reject_invalid_department_on_edit(client: TestClient) -> None:
    client.post("/api/auth/login", json={"email": "admin@ecminer.com", "password": "ecminer"})

    response = client.patch("/api/users/2", json={"department": "없는부서"})

    assert response.status_code == 400


def test_should_forbid_non_admin_user_management(client: TestClient) -> None:
    client.post("/api/auth/login", json={"email": "user@ecminer.com", "password": "ecminer2"})

    assert client.get("/api/users/manage").status_code == 403
    assert client.patch("/api/users/3", json={"name": "x"}).status_code == 403
    assert client.post("/api/users/3/reactivate").status_code == 403


def test_should_permanently_delete_user_without_reservations(client: TestClient) -> None:
    client.post("/api/auth/login", json={"email": "admin@ecminer.com", "password": "ecminer"})

    response = client.delete("/api/users/3/permanent")

    assert response.status_code == 200
    assert "3" not in {item["id"] for item in client.get("/api/users/manage").json()}


def test_should_refuse_permanent_delete_when_user_has_reservations(client: TestClient) -> None:
    client.post("/api/auth/login", json={"email": "admin@ecminer.com", "password": "ecminer"})
    created = client.post(
        "/api/reservations",
        json={
            "room_id": "A",
            "title": "회의",
            "start_at": "2026-03-01T10:00:00+09:00",
            "end_at": "2026-03-01T11:00:00+09:00",
            "attendees": ["user@ecminer.com"],
        },
    )
    assert created.status_code == 201

    response = client.delete("/api/users/2/permanent")

    assert response.status_code == 409
    assert "비활성화" in response.json()["error"]["message"]


def test_should_forbid_permanent_delete_for_self_and_non_admin(client: TestClient) -> None:
    client.post("/api/auth/login", json={"email": "admin@ecminer.com", "password": "ecminer"})
    assert client.delete("/api/users/1/permanent").status_code == 400

    client.post("/api/auth/login", json={"email": "user@ecminer.com", "password": "ecminer2"})
    assert client.delete("/api/users/3/permanent").status_code == 403
