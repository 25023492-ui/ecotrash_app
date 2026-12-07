"""detector.py - Nạp mô hình YOLOv8 (Detection / Segmentation) và nhận diện rác trong ảnh.

Chạy thử:
    python backend/detector.py samples/test2.png --conf 0.25 --out samples/test2_ketqua.png
"""
import io
import json
import logging
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps
from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_WEIGHTS = BASE_DIR / "weights" / "best.pt"

logger = logging.getLogger("ecosort.detector")

# Màu khung / đa giác cho từng loại rác
COLORS = {
    "BIODEGRADABLE": "#8d6e63",
    "CARDBOARD": "#f9a825",
    "GLASS": "#26c6da",
    "METAL": "#78909c",
    "PAPER": "#7e57c2",
    "PLASTIC": "#e53935",
}


def default_guide(label: str) -> dict:
    """Hướng dẫn dự phòng khi loại rác chưa có trong huong_dan.json."""
    return {
        "ten_tieng_viet": label,
        "nhom_thung": "Chưa có hướng dẫn",
        "huong_dan": "Phân loại theo hướng dẫn xử lý rác tại địa phương.",
        "tai_che": "",
    }


def _hex_to_rgba(hex_color: str, alpha: int) -> tuple[int, int, int, int]:
    clean = str(hex_color or "").lstrip("#").strip()
    if len(clean) != 6:
        return (16, 185, 129, alpha)
    return (
        int(clean[0:2], 16),
        int(clean[2:4], 16),
        int(clean[4:6], 16),
        alpha,
    )


def _extract_polygon(result, idx: int) -> list[list[float]] | None:
    """Trích xuất danh sách tọa độ [x, y] của mask thứ idx từ result.masks.xy."""
    masks = getattr(result, "masks", None)
    if masks is None:
        return None
    xy_list = getattr(masks, "xy", None)
    if xy_list is None or idx >= len(xy_list):
        return None

    raw_pts = xy_list[idx]
    if raw_pts is None or len(raw_pts) < 3:
        return None

    polygon: list[list[float]] = []
    for pt in raw_pts:
        if len(pt) >= 2:
            polygon.append([round(float(pt[0]), 1), round(float(pt[1]), 1)])
    return polygon if len(polygon) >= 3 else None


def _valid_polygon(polygon) -> list[tuple[float, float]] | None:
    if not isinstance(polygon, list) or len(polygon) < 3:
        return None
    pts = [
        (float(pt[0]), float(pt[1]))
        for pt in polygon
        if isinstance(pt, (list, tuple)) and len(pt) >= 2
    ]
    return pts if len(pts) >= 3 else None


class EcoSortDetector:
    def __init__(self, weights_path=DEFAULT_WEIGHTS, guides_path=BASE_DIR / "huong_dan.json", imgsz: int = 640):
        weights_path = Path(weights_path)
        if not weights_path.exists():
            raise FileNotFoundError(f"Không tìm thấy mô hình: {weights_path}")
        self.model = YOLO(str(weights_path))  # nạp một lần duy nhất
        self.imgsz = imgsz
        self._lock = threading.Lock()  # YOLO không an toàn khi nhiều luồng gọi cùng lúc
        self.guides = self._load_guides(guides_path)

    @property
    def class_names(self) -> list:
        return list(self.model.names.values())

    @staticmethod
    def _load_guides(guides_path) -> dict:
        """Nạp bảng hướng dẫn xử lý rác (tiếng Việt) từ file JSON."""
        if not guides_path:
            return {}
        path = Path(guides_path)
        if not path.exists():
            logger.warning("Không tìm thấy file hướng dẫn: %s", path)
            return {}
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def warmup(self) -> None:
        """Chạy thử một ảnh trống để lần nhận diện đầu của người dùng không bị chậm."""
        self.detect(Image.new("RGB", (640, 640), (128, 128, 128)), conf=0.25)

    def predict_bytes(self, raw_bytes: bytes, conf: float = 0.25) -> dict:
        """Nhận diện từ bytes của ảnh (dùng cho API) và gắn hướng dẫn xử lý từng loại."""
        result = self.detect(raw_bytes, conf=conf)
        result["guides"] = {
            label: self.guides.get(label, default_guide(label))
            for label in sorted(result["counts"])
        }
        return result

    @staticmethod
    def load_image(source) -> Image.Image:
        """Nhận đường dẫn, bytes hoặc ảnh PIL; trả về ảnh PIL dạng RGB, đã sửa hướng xoay."""
        if isinstance(source, Image.Image):
            img = source
        elif isinstance(source, (bytes, bytearray)):
            img = Image.open(io.BytesIO(source))
        else:
            img = Image.open(source)
        return ImageOps.exif_transpose(img).convert("RGB")

    def detect(self, source, conf: float = 0.25) -> dict:
        """Nhận diện rác trong một ảnh. Trả về dict gồm kích thước ảnh, danh sách món,
        số lượng từng loại, đa giác (nếu là model segmentation) và thời gian suy luận (ms)."""
        img = self.load_image(source)

        start = time.perf_counter()
        with self._lock:
            result = self.model.predict(
                source=img, imgsz=self.imgsz, conf=conf, verbose=False
            )[0]
        inference_ms = (time.perf_counter() - start) * 1000

        detections, counts = [], {}
        boxes = getattr(result, "boxes", None) or []
        for idx, box in enumerate(boxes):
            label = result.names[int(box.cls[0].item())]
            x1, y1, x2, y2 = [round(float(v), 1) for v in box.xyxy[0].tolist()]
            item = {
                "label": label,
                "confidence": round(float(box.conf[0].item()), 4),
                "bbox": [x1, y1, x2, y2],
            }
            polygon = _extract_polygon(result, idx)
            if polygon:
                item["polygon"] = polygon

            detections.append(item)
            counts[label] = counts.get(label, 0) + 1

        return {
            "width": img.width,
            "height": img.height,
            "inference_ms": round(inference_ms, 1),
            "detections": detections,
            "counts": counts,
        }

    def draw(self, source, detections: list, out_path=None) -> Image.Image:
        """Vẽ đa giác (nếu có) hoặc khung chữ nhật và nhãn lên ảnh."""
        img = self.load_image(source).convert("RGBA")
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        overlay_pen = ImageDraw.Draw(overlay, "RGBA")
        pen = ImageDraw.Draw(img, "RGBA")

        try:
            font = ImageFont.truetype("arial.ttf", size=18)
        except OSError:
            font = ImageFont.load_default()

        for det in detections:
            hex_color = COLORS.get(det["label"], "#ffffff")
            stroke_rgba = _hex_to_rgba(hex_color, 255)
            fill_rgba = _hex_to_rgba(hex_color, 55)
            caption = f"{det['label']} {det['confidence']:.0%}"

            poly_pts = _valid_polygon(det.get("polygon"))
            bbox = det.get("bbox")

            if poly_pts:
                overlay_pen.polygon(poly_pts, fill=fill_rgba, outline=stroke_rgba)
                pen.line(poly_pts + [poly_pts[0]], fill=stroke_rgba, width=3)
                anchor_x = min(p[0] for p in poly_pts)
                anchor_y = min(p[1] for p in poly_pts)
            elif isinstance(bbox, (list, tuple)) and len(bbox) >= 4:
                x1, y1, x2, y2 = [float(v) for v in bbox[:4]]
                overlay_pen.rectangle([x1, y1, x2, y2], fill=_hex_to_rgba(hex_color, 30))
                pen.rectangle([x1, y1, x2, y2], outline=stroke_rgba, width=3)
                anchor_x, anchor_y = x1, y1
            else:
                continue

            left, top, right, bottom = pen.textbbox((0, 0), caption, font=font)
            text_w = right - left
            text_h = bottom - top
            pad = 4

            box_x1 = max(0.0, min(float(anchor_x), float(img.width) - (text_w + pad * 2)))
            box_y1 = float(anchor_y) - text_h - pad * 2
            if box_y1 < 0:
                box_y1 = max(0.0, float(anchor_y))
            box_x2 = box_x1 + text_w + pad * 2
            box_y2 = box_y1 + text_h + pad * 2

            pen.rectangle([box_x1, box_y1, box_x2, box_y2], fill=stroke_rgba)
            pen.text((box_x1 + pad, box_y1 + pad), caption, fill="#ffffff", font=font)

        merged = Image.alpha_composite(img, overlay).convert("RGB")
        if out_path:
            merged.save(out_path)
        return merged


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Thử EcoSortDetector trên một ảnh")
    ap.add_argument("image", help="đường dẫn ảnh cần nhận diện")
    ap.add_argument("--conf", type=float, default=0.25, help="ngưỡng tin cậy")
    ap.add_argument("--out", default=None, help="lưu ảnh có khung/đa giác vào file này")
    args = ap.parse_args()

    detector = EcoSortDetector()
    detector.detect(args.image, args.conf)  # lần đầu chạy luôn chậm hơn, bỏ qua khi đo

    times = []
    for _ in range(5):
        res = detector.detect(args.image, args.conf)
        times.append(res["inference_ms"])

    print(f"Ảnh {res['width']}x{res['height']}, conf={args.conf}: "
          f"{len(res['detections'])} món, số lượng: {res['counts']}")
    for d in res["detections"]:
        extra = f"  poly_pts={len(d['polygon'])}" if "polygon" in d else ""
        print(f"  {d['label']:<14} {d['confidence']:.2f}  khung={d['bbox']}{extra}")
    print(f"Thời gian suy luận trung bình 5 lần: {sum(times) / len(times):.1f} ms")

    if args.out:
        detector.draw(args.image, res["detections"], args.out)
        print(f"Đã lưu ảnh kết quả: {args.out}")