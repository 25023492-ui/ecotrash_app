import json
from pathlib import Path

import pytest

GUIDES_PATH = Path(__file__).resolve().parent.parent / "huong_dan.json"
CLASSES = ["BIODEGRADABLE", "CARDBOARD", "GLASS", "METAL", "PAPER", "PLASTIC"]


def post_image(client, content, conf="0.25", name="a.png", mime="image/png"):
    return client.post("/predict", files={"file": (name, content, mime)}, data={"conf": conf})


# ---------- /health ----------
def test_health_bao_san_sang(client):
    data = client.get("/health").json()
    assert data["status"] == "ok"
    assert data["classes"] == CLASSES
    assert data["guides_loaded"] == 6
    assert data["database_ready"] is True


def test_health_bao_loi_khi_thieu_mo_hinh(client_no_model):
    data = client_no_model.get("/health").json()
    assert data["status"] == "error"
    assert data["classes"] == []


# ---------- /predict ----------
def test_predict_anh_hop_le(client, png_bytes):
    r = post_image(client, png_bytes)
    assert r.status_code == 200
    data = r.json()
    assert data["width"] == 64 and data["height"] == 48
    assert data["counts"] == {"PLASTIC": 1, "CARDBOARD": 2}
    assert set(data["guides"]) == {"PLASTIC", "CARDBOARD"}
    assert isinstance(data["detection_id"], int)
    assert len(data["detections"]) == 3


def test_predict_ton_trong_nguong_conf(client, png_bytes):
    assert post_image(client, png_bytes, conf="0.5").json()["counts"] == {"PLASTIC": 1}


def test_predict_file_khong_phai_anh_tra_400(client):
    r = post_image(client, b"khong phai anh", name="a.txt", mime="text/plain")
    assert r.status_code == 400


def test_predict_file_rong_tra_400(client):
    assert post_image(client, b"").status_code == 400


@pytest.mark.parametrize("conf", ["0", "1", "5", "-1"])
def test_predict_conf_ngoai_khoang_tra_400(client, png_bytes, conf):
    assert post_image(client, png_bytes, conf=conf).status_code == 400


def test_predict_file_qua_lon_tra_413(client):
    r = post_image(client, b"x" * (10 * 1024 * 1024 + 10))
    assert r.status_code == 413


def test_predict_tra_503_khi_thieu_mo_hinh(client_no_model, png_bytes):
    assert post_image(client_no_model, png_bytes).status_code == 503


# ---------- /feedback, /stats, /history ----------
def test_phan_hoi_dung_va_thong_ke(client, png_bytes):
    det_id = post_image(client, png_bytes).json()["detection_id"]
    r = client.post("/feedback", json={"detection_id": det_id, "is_correct": True})
    assert r.status_code == 200 and r.json()["status"] == "ok"
    stats = client.get("/stats").json()
    assert stats["images"] == 1
    assert stats["by_class"] == {"PLASTIC": 1, "CARDBOARD": 2}
    assert stats["feedback_total"] == 1 and stats["accuracy_rate"] == 1.0


def test_phan_hoi_sai_kem_nhan_dung(client, png_bytes):
    det_id = post_image(client, png_bytes).json()["detection_id"]
    r = client.post("/feedback", json={"detection_id": det_id, "is_correct": False, "correct_label": "PAPER"})
    assert r.status_code == 200
    assert client.get("/stats").json()["accuracy_rate"] == 0.0


def test_phan_hoi_id_khong_ton_tai_tra_404(client):
    r = client.post("/feedback", json={"detection_id": 999, "is_correct": True})
    assert r.status_code == 404


def test_phan_hoi_nhan_khong_hop_le_tra_400(client, png_bytes):
    det_id = post_image(client, png_bytes).json()["detection_id"]
    r = client.post("/feedback", json={"detection_id": det_id, "is_correct": False, "correct_label": "KHONG_CO"})
    assert r.status_code == 400


def test_phan_hoi_thieu_truong_bat_buoc_tra_422(client):
    assert client.post("/feedback", json={"is_correct": True}).status_code == 422


def test_lich_su_gioi_han_va_kiem_tra_tham_so(client, png_bytes):
    for _ in range(3):
        post_image(client, png_bytes)
    assert len(client.get("/history", params={"limit": 2}).json()) == 2
    assert client.get("/history", params={"limit": 0}).status_code == 422


def test_thong_ke_rong_khi_chua_co_du_lieu(client):
    stats = client.get("/stats").json()
    assert stats["images"] == 0 and stats["accuracy_rate"] is None


# ---------- dữ liệu hướng dẫn ----------
def test_huong_dan_du_6_lop_va_du_truong():
    guides = json.loads(GUIDES_PATH.read_text(encoding="utf-8"))
    assert sorted(guides) == sorted(CLASSES)
    for label, guide in guides.items():
        for field in ("ten_tieng_viet", "nhom_thung", "huong_dan", "tai_che"):
            assert guide.get(field), f"{label} thiếu trường {field}"
