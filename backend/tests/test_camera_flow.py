from fastapi.testclient import TestClient


def test_camera_frame_prediction_and_history(client: TestClient, png_bytes: bytes):
    client.post(
        "/auth/register",
        json={"username": "cam_user", "email": "cam@example.com", "password": "password123"},
    )
    login = client.post("/auth/login", json={"identifier": "cam_user", "password": "password123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    res = client.post(
        "/predict",
        files={"file": ("camera_capture.png", png_bytes, "image/png")},
        data={"conf": "0.25"},
        headers=headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert "boxes" in body or "detections" in body or "counts" in body
    assert body.get("detection_id") is not None

    history = client.get("/history", headers=headers)
    assert history.status_code == 200
    assert len(history.json()) >= 1


def test_camera_empty_frame_rejected(client: TestClient):
    res = client.post(
        "/predict",
        files={"file": ("empty_frame.png", b"", "image/png")},
        data={"conf": "0.25"},
    )
    assert res.status_code == 400