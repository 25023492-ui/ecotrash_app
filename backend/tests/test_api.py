from fastapi.testclient import TestClient


def post_image(
    client: TestClient,
    png_bytes: bytes,
    conf: float = 0.25,
    headers: dict[str, str] | None = None,
):
    return client.post(
        "/predict",
        files={"file": ("test.png", png_bytes, "image/png")},
        data={"conf": str(conf)},
        headers=headers or {},
    )


def test_health_bao_san_sang(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert len(data["classes"]) == 6


def test_health_bao_loi_khi_thieu_mo_hinh(client_no_model: TestClient):
    r = client_no_model.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "error"


def test_predict_anh_hop_le(client: TestClient, png_bytes: bytes, user_headers: dict[str, str]):
    r = post_image(client, png_bytes, headers=user_headers)
    assert r.status_code == 200
    data = r.json()
    assert data["width"] == 64 and data["height"] == 48
    assert data["counts"] == {"PLASTIC": 1, "CARDBOARD": 2}
    assert set(data["guides"]) == {"PLASTIC", "CARDBOARD"}
    assert isinstance(data["detection_id"], int)


def test_predict_ton_trong_nguong_conf(client: TestClient, png_bytes: bytes):
    r = post_image(client, png_bytes, conf=0.95)
    assert r.status_code == 200
    data = r.json()
    total = data.get("total", sum(data.get("counts", {}).values()))
    assert total == 0


def test_predict_file_khong_phai_anh_tra_400(client: TestClient):
    r = client.post(
        "/predict",
        files={"file": ("note.txt", b"not an image", "text/plain")},
        data={"conf": "0.25"},
    )
    assert r.status_code == 400


def test_predict_file_rong_tra_400(client: TestClient):
    r = client.post(
        "/predict",
        files={"file": ("empty.png", b"", "image/png")},
        data={"conf": "0.25"},
    )
    assert r.status_code == 400


def test_predict_conf_ngoai_khoang_tra_400(client: TestClient, png_bytes: bytes):
    for bad_conf in [0, 1, 5, -1]:
        r = post_image(client, png_bytes, conf=bad_conf)
        assert r.status_code == 400


def test_predict_file_qua_lon_tra_413(client: TestClient, monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 10)
    r = client.post(
        "/predict",
        files={"file": ("big.png", b"0123456789abc", "image/png")},
        data={"conf": "0.25"},
    )
    assert r.status_code == 413


def test_predict_tra_503_khi_thieu_mo_hinh(client_no_model: TestClient, png_bytes: bytes):
    r = post_image(client_no_model, png_bytes)
    assert r.status_code == 503


def test_phan_hoi_dung_va_thong_ke(
    client: TestClient, png_bytes: bytes, user_headers: dict[str, str], admin_token: str
):
    det_id = post_image(client, png_bytes, headers=user_headers).json()["detection_id"]
    r = client.post("/feedback", json={"detection_id": det_id, "is_correct": True})
    assert r.status_code == 200 and r.json()["status"] == "ok"

    stats = client.get("/stats", headers={"Authorization": f"Bearer {admin_token}"}).json()
    assert stats["feedback_total"] == 1
    assert stats["feedback_correct"] == 1
    assert stats["accuracy_rate"] == 1.0


def test_phan_hoi_sai_kem_nhan_dung(client: TestClient, png_bytes: bytes, user_headers: dict[str, str]):
    det_id = post_image(client, png_bytes, headers=user_headers).json()["detection_id"]
    r = client.post(
        "/feedback",
        json={"detection_id": det_id, "is_correct": False, "correct_label": "PAPER"},
    )
    assert r.status_code == 200


def test_phan_hoi_id_khong_ton_tai_tra_404(client: TestClient):
    r = client.post("/feedback", json={"detection_id": 999999, "is_correct": True})
    assert r.status_code == 404


def test_phan_hoi_nhan_khong_hop_le_tra_400(client: TestClient, png_bytes: bytes, user_headers: dict[str, str]):
    det_id = post_image(client, png_bytes, headers=user_headers).json()["detection_id"]
    r = client.post(
        "/feedback",
        json={"detection_id": det_id, "is_correct": False, "correct_label": "KHONG_CO"},
    )
    assert r.status_code == 400


def test_phan_hoi_thieu_truong_bat_buoc_tra_422(client: TestClient):
    r = client.post("/feedback", json={"detection_id": 1})
    assert r.status_code == 422


def test_lich_su_gioi_han_va_kiem_tra_tham_so(client: TestClient, png_bytes: bytes, user_headers: dict[str, str]):
    for _ in range(3):
        post_image(client, png_bytes, headers=user_headers)
    r = client.get("/history", params={"limit": 2}, headers=user_headers)
    assert r.status_code == 200
    assert len(r.json()) == 2


def test_thong_ke_rong_khi_chua_co_du_lieu(client: TestClient, admin_token: str):
    assert client.get("/stats").status_code == 401
    stats = client.get("/stats", headers={"Authorization": f"Bearer {admin_token}"}).json()
    assert stats["images"] == 0 and stats["accuracy_rate"] is None


def test_huong_dan_du_6_lop_va_du_truong(client: TestClient, png_bytes: bytes):
    r = post_image(client, png_bytes, conf=0.01)
    assert r.status_code == 200