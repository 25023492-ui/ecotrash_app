from fastapi.testclient import TestClient


def _auth_headers(client: TestClient, identifier: str, password: str) -> dict[str, str]:
    res = client.post("/auth/login", json={"identifier": identifier, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_register_login_and_me(client: TestClient):
    reg = client.post(
        "/auth/register",
        json={"username": "user_demo", "email": "demo@example.com", "password": "password123"},
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["user"]["username"] == "user_demo"
    assert reg_data["user"]["role"] == "user"
    assert reg_data["access_token"]

    dup = client.post(
        "/auth/register",
        json={"username": "user_demo", "email": "demo2@example.com", "password": "password123"},
    )
    assert dup.status_code == 400

    wrong_pw = client.post("/auth/login", json={"identifier": "user_demo", "password": "wrong_password"})
    assert wrong_pw.status_code == 401

    headers = _auth_headers(client, "demo@example.com", "password123")
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "user_demo"
    assert me.json()["role"] == "user"


def test_user_history_scoped_and_deleted_by_user(client: TestClient, png_bytes: bytes):
    client.post(
        "/auth/register",
        json={"username": "alice", "email": "alice@example.com", "password": "password123"},
    )
    alice_headers = _auth_headers(client, "alice", "password123")

    guest_pred = client.post(
        "/predict",
        files={"file": ("guest.png", png_bytes, "image/png")},
        data={"conf": "0.25"},
    )
    assert guest_pred.status_code == 200
    assert guest_pred.json()["detection_id"] is None

    alice_pred1 = client.post(
        "/predict",
        files={"file": ("alice1.png", png_bytes, "image/png")},
        data={"conf": "0.25"},
        headers=alice_headers,
    )
    alice_pred2 = client.post(
        "/predict",
        files={"file": ("alice2.png", png_bytes, "image/png")},
        data={"conf": "0.25"},
        headers=alice_headers,
    )
    assert alice_pred1.status_code == 200
    assert alice_pred2.status_code == 200
    id1 = alice_pred1.json()["detection_id"]
    id2 = alice_pred2.json()["detection_id"]
    assert isinstance(id1, int) and isinstance(id2, int)

    hist = client.get("/history", headers=alice_headers)
    assert hist.status_code == 200
    assert [item["id"] for item in hist.json()] == [id2, id1]

    del_one = client.delete(f"/history/{id1}", headers=alice_headers)
    assert del_one.status_code == 200
    hist_after_one = client.get("/history", headers=alice_headers).json()
    assert [item["id"] for item in hist_after_one] == [id2]

    clear_all = client.delete("/history", headers=alice_headers)
    assert clear_all.status_code == 200
    assert clear_all.json()["deleted_count"] == 1
    assert client.get("/history", headers=alice_headers).json() == []


def test_delete_my_account_removes_history(client: TestClient, png_bytes: bytes):
    client.post(
        "/auth/register",
        json={"username": "temp_user", "email": "temp@example.com", "password": "password123"},
    )
    headers = _auth_headers(client, "temp_user", "password123")
    client.post(
        "/predict",
        files={"file": ("item.png", png_bytes, "image/png")},
        data={"conf": "0.25"},
        headers=headers,
    )
    assert len(client.get("/history", headers=headers).json()) == 1

    deleted = client.delete("/users/me", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/auth/me", headers=headers).status_code == 404
    assert client.get("/history", headers=headers).json() == []


def test_admin_rbac_users_history_and_delete_user(client: TestClient, admin_token: str, png_bytes: bytes):
    assert client.get("/admin/users").status_code == 401

    client.post(
        "/auth/register",
        json={"username": "bob", "email": "bob@example.com", "password": "password123"},
    )
    bob_headers = _auth_headers(client, "bob", "password123")
    assert client.get("/admin/users", headers=bob_headers).status_code == 403

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    users_res = client.get("/admin/users", headers=admin_headers)
    assert users_res.status_code == 200
    users_by_name = {u["username"]: u for u in users_res.json()}
    assert "admin" in users_by_name and "bob" in users_by_name

    # Admin không thể tự xóa chính mình
    assert client.delete(f"/admin/users/{users_by_name['admin']['id']}", headers=admin_headers).status_code == 400

    # Bob tạo lịch sử, admin xóa lịch sử của Bob rồi xóa tài khoản Bob
    pred = client.post(
        "/predict",
        files={"file": ("bob.png", png_bytes, "image/png")},
        data={"conf": "0.25"},
        headers=bob_headers,
    )
    assert pred.status_code == 200
    det_id = pred.json()["detection_id"]
    assert client.delete(f"/history/{det_id}", headers=admin_headers).status_code == 200

    del_bob = client.delete(f"/admin/users/{users_by_name['bob']['id']}", headers=admin_headers)
    assert del_bob.status_code == 200
    assert del_bob.status_code == 200
    assert client.delete(f"/admin/users/{users_by_name['bob']['id']}", headers=admin_headers).status_code == 404