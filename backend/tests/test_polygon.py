"""Kiểm thử phần đa giác (mô hình segmentation): trích xuất mask và vẽ lên ảnh."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.detector import EcoSortDetector

GUIDES_PATH = Path(__file__).resolve().parent.parent / "huong_dan.json"
NAMES = {0: "BIODEGRADABLE", 1: "CARDBOARD", 2: "GLASS", 3: "METAL", 4: "PAPER", 5: "PLASTIC"}


class _V:
    def __init__(self, v):
        self.v = v

    def item(self):
        return self.v

    def tolist(self):
        return self.v


class _B:
    def __init__(self, cls_id, conf, xyxy):
        self.cls, self.conf, self.xyxy = [_V(cls_id)], [_V(conf)], [_V(xyxy)]


def _detector_with(fake_weights, boxes, masks_xy):
    det = EcoSortDetector(weights_path=fake_weights, guides_path=GUIDES_PATH)
    masks = None if masks_xy is None else SimpleNamespace(xy=masks_xy)
    result = SimpleNamespace(names=NAMES, boxes=boxes, masks=masks)
    det.model = SimpleNamespace(names=NAMES, predict=lambda **kw: [result])
    return det


def test_phat_hien_co_da_giac_khi_la_mo_hinh_segmentation(fake_weights, png_bytes):
    poly = [[10.123, 5.0], [40.0, 6.0], [30.0, 40.0]]
    det = _detector_with(fake_weights, [_B(5, 0.9, [5, 5, 45, 45])], [poly])
    res = det.detect(png_bytes)
    assert res["detections"][0]["polygon"] == [[10.1, 5.0], [40.0, 6.0], [30.0, 40.0]]


def test_khong_co_da_giac_khi_la_mo_hinh_detection(fake_weights, png_bytes):
    det = _detector_with(fake_weights, [_B(5, 0.9, [5, 5, 45, 45])], None)
    assert "polygon" not in det.detect(png_bytes)["detections"][0]


def test_da_giac_it_hon_3_diem_bi_bo_qua(fake_weights, png_bytes):
    det = _detector_with(fake_weights, [_B(1, 0.7, [1, 1, 9, 9])], [[[1.0, 1.0], [2.0, 2.0]]])
    assert "polygon" not in det.detect(png_bytes)["detections"][0]


def test_da_giac_khop_dung_khung_theo_thu_tu(fake_weights, png_bytes):
    boxes = [_B(5, 0.9, [0, 0, 10, 10]), _B(1, 0.8, [20, 20, 30, 30])]
    polys = [[[0, 0], [10, 0], [5, 10]], [[20, 20], [30, 20], [25, 30]]]
    res = _detector_with(fake_weights, boxes, polys).detect(png_bytes)
    assert [d["label"] for d in res["detections"]] == ["PLASTIC", "CARDBOARD"]
    assert res["detections"][1]["polygon"][0] == [20.0, 20.0]


def test_draw_ve_duoc_da_giac_va_khung_giu_nguyen_kich_thuoc(fake_weights, png_bytes):
    det = _detector_with(fake_weights, [], None)
    dets = [
        {"label": "PLASTIC", "confidence": 0.9, "bbox": [0, 0, 20, 20], "polygon": [[0, 0], [20, 0], [10, 20]]},
        {"label": "PAPER", "confidence": 0.5, "bbox": [30, 10, 60, 40]},                # chỉ có khung
        {"label": "METAL", "confidence": 0.5, "bbox": [0, 0, 5, 5], "polygon": [[1, 1]]},  # đa giác hỏng -> dùng khung
    ]
    assert det.draw(png_bytes, dets).size == (64, 48)
