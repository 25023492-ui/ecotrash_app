"""Kiểm thử các lỗi bảo mật cần chặn trước khi triển khai công khai."""
from fastapi.testclient import TestClient


def _register(client, username="nannan", email="nan@gmail.com", password="matkhau1"):
    return client.post("/auth/register", json={"username": username, "email": email, "password": password})


def test_quen_mat_khau_khong_lo_ma_mac_dinh(client):
    _register(client)
    data = client.post("/auth/forgot-password", json={"email": "nan@gmail.com"}).json()
    assert "reset_token" not in data


def test_quen_mat_khau_tra_ma_khi_bat_che_do_thu_nghiem(client, monkeypatch):
    monkeypatch.setenv("ECOSORT_DEBUG_RESET", "1")
    _register(client)
    data = client.post("/auth/forgot-password", json={"email": "nan@gmail.com"}).json()
    assert data.get("reset_token")
    ok = client.post("/auth/reset-password", json={"token": data["reset_token"], "new_password": "matkhau2"})
    assert ok.status_code == 200
    assert client.post("/auth/login", json={"identifier": "nannan", "password": "matkhau2"}).status_code == 200


def test_kiem_tra_email_khong_ton_tai_khong_tiet_lo(client):
    a = client.post("/auth/forgot-password", json={"email": "khong@ton-tai.com"})
    _register(client)
    b = client.post("/auth/forgot-password", json={"email": "nan@gmail.com"})
    assert a.status_code == b.status_code == 200
    assert a.json() == b.json()


def test_khong_con_admin_mat_khau_mac_dinh(tmp_path, monkeypatch, fake_weights):
    import backend.main as main

    monkeypatch.setattr(main, "DEFAULT_WEIGHTS", fake_weights)
    monkeypatch.setenv("ECOSORT_DB_PATH", str(tmp_path / "khong_admin_pass.db"))
    monkeypatch.delenv("ECOSORT_ADMIN_PASS", raising=False)
    with TestClient(main.app) as c:
        r = c.post("/auth/login", json={"identifier": "admin", "password": "admin123"})
        assert r.status_code == 401


def test_khong_ha_quyen_admin_cuoi_cung(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    me = client.get("/auth/me", headers=headers).json()
    r = client.patch(f"/admin/users/{me['id']}/role", headers=headers, json={"role": "user"})
    assert r.status_code == 400


def test_khong_co_route_khai_bao_trung():
    import backend.main as main

    keys = [(r.path, m) for r in main.app.routes if hasattr(r, "methods") for m in r.methods]
    assert len(keys) == len(set(keys)), "Có route bị khai báo trùng (bản sau không bao giờ chạy)"


def test_token_gia_mao_bi_tu_choi(client):
    r = client.get("/stats", headers={"Authorization": "Bearer abc.def"})
    assert r.status_code == 401


def test_nguoi_dung_thuong_khong_vao_duoc_trang_quan_tri(client):
    token = _register(client).json()["access_token"]
    r = client.get("/admin/users", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403
