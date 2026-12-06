import io
from pathlib import Path

import pytest
from PIL import Image

from backend.detector import EcoSortDetector, default_guide

GUIDES_PATH = Path(__file__).resolve().parent.parent / "huong_dan.json"


@pytest.fixture
def detector(fake_weights):
    return EcoSortDetector(weights_path=fake_weights, guides_path=GUIDES_PATH)


def test_thieu_file_mo_hinh_bao_loi(tmp_path):
    with pytest.raises(FileNotFoundError):
        EcoSortDetector(weights_path=tmp_path / "khong_co.pt")


def test_ten_lop_va_huong_dan_duoc_nap(detector):
    assert len(detector.class_names) == 6
    assert len(detector.guides) == 6


def test_load_image_nhan_bytes_pil_va_duong_dan(tmp_path, png_bytes):
    path = tmp_path / "a.png"
    path.write_bytes(png_bytes)
    for source in (png_bytes, Image.open(io.BytesIO(png_bytes)), path):
        img = EcoSortDetector.load_image(source)
        assert img.mode == "RGB" and img.size == (64, 48)


def test_load_image_sua_huong_xoay_exif():
    img = Image.new("RGB", (60, 30))
    exif = Image.Exif()
    exif[0x0112] = 6  # xoay 90 độ
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    assert EcoSortDetector.load_image(buf.getvalue()).size == (30, 60)


def test_load_image_bao_loi_khi_khong_phai_anh():
    with pytest.raises(OSError):
        EcoSortDetector.load_image(b"day khong phai anh")


def test_detect_tra_du_khoa_va_dem_dung(detector, png_bytes):
    res = detector.detect(png_bytes, conf=0.25)
    assert {"width", "height", "inference_ms", "detections", "counts"} <= set(res)
    assert res["counts"] == {"PLASTIC": 1, "CARDBOARD": 2}
    assert len(res["detections"]) == 3


def test_nguong_conf_cao_loai_bot_khung(detector, png_bytes):
    assert detector.detect(png_bytes, conf=0.5)["counts"] == {"PLASTIC": 1}


def test_predict_bytes_gan_huong_dan_tieng_viet(detector, png_bytes):
    res = detector.predict_bytes(png_bytes, conf=0.25)
    assert set(res["guides"]) == {"PLASTIC", "CARDBOARD"}
    assert res["guides"]["PLASTIC"]["ten_tieng_viet"] == "Nhựa"


def test_loai_chua_co_huong_dan_dung_ban_du_phong(fake_weights, png_bytes):
    det = EcoSortDetector(weights_path=fake_weights, guides_path=None)
    res = det.predict_bytes(png_bytes, conf=0.25)
    assert res["guides"]["PLASTIC"] == default_guide("PLASTIC")


def test_draw_giu_nguyen_kich_thuoc_anh(detector, png_bytes):
    dets = detector.detect(png_bytes)["detections"]
    dets.append({"label": "METAL", "confidence": 0.9, "bbox": [0.0, 0.0, 64.0, 48.0]})  # sát mép ảnh
    out = detector.draw(png_bytes, dets)
    assert out.size == (64, 48)


def test_warmup_chay_khong_loi(detector):
    detector.warmup()
