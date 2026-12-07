"""Cấu hình chung cho kiểm thử.

Dùng một mô hình YOLO GIẢ (không cần best.pt, không cần GPU) để kiểm thử tự động phần
phần mềm: API, cơ sở dữ liệu, xử lý ảnh, xử lý lỗi. Chất lượng THẬT của mô hình
(mAP, ảnh thật) được đánh giá riêng bằng bộ ảnh kiểm thử, không nằm trong các test này.
"""
import io
import sys
import types

import pytest
from fastapi.testclient import TestClient
from PIL import Image


class _Value:
    def __init__(self, value):
        self.value = value

    def item(self):
        return self.value

    def tolist(self):
        return self.value


class _Box:
    def __init__(self, cls_id, conf, xyxy):
        self.cls = [_Value(cls_id)]
        self.conf = [_Value(conf)]
        self.xyxy = [_Value(xyxy)]


class _Result:
    names = {0: "BIODEGRADABLE", 1: "CARDBOARD", 2: "GLASS", 3: "METAL", 4: "PAPER", 5: "PLASTIC"}

    def __init__(self, conf):
        all_boxes = [(5, 0.80, [10, 10, 100, 100]), (1, 0.40, [5, 5, 50, 60]), (1, 0.30, [1, 2, 3, 4])]
        self.boxes = [_Box(c, s, xy) for c, s, xy in all_boxes if s >= conf]


class FakeYOLO:
    def __init__(self, path):
        self.names = _Result.names

    def predict(self, source, imgsz, conf, verbose):
        return [_Result(conf)]


def _install_fake_ultralytics():
    module = types.ModuleType("ultralytics")
    module.YOLO = FakeYOLO
    sys.modules["ultralytics"] = module


_install_fake_ultralytics()  # phải chạy TRƯỚC khi import backend


def make_png(width=64, height=48) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (200, 200, 200)).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def png_bytes():
    return make_png()


@pytest.fixture
def fake_weights(tmp_path):
    path = tmp_path / "best.pt"
    path.write_bytes(b"fake-weights")
    return path


@pytest.fixture
def client(tmp_path, monkeypatch, fake_weights):
    import backend.main as main

    monkeypatch.setattr(main, "DEFAULT_WEIGHTS", fake_weights)
    monkeypatch.setenv("ECOSORT_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("ECOSORT_ADMIN_PASS", "admin123")  # chỉ dùng trong test
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture
def client_no_model(tmp_path, monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main, "DEFAULT_WEIGHTS", tmp_path / "khong_ton_tai.pt")
    monkeypatch.setenv("ECOSORT_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("ECOSORT_ADMIN_PASS", "admin123")  # chỉ dùng trong test
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture
def admin_token(client: TestClient) -> str:
    res = client.post("/auth/login", json={"identifier": "admin", "password": "admin123"})
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.fixture
def user_headers(client: TestClient) -> dict[str, str]:
    client.post(
        "/auth/register",
        json={"username": "api_user", "email": "api_user@example.com", "password": "password123"},
    )
    res = client.post("/auth/login", json={"identifier": "api_user", "password": "password123"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}
