"""detector.py - Nạp mô hình YOLOv8 và nhận diện rác trong ảnh.

Chạy thử:
    python backend/detector.py samples/test2.png --conf 0.25 --out samples/test2_ketqua.png
"""
import io
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps
from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_WEIGHTS = BASE_DIR / "weights" / "best.pt"

# Màu khung cho từng loại rác (dùng khi tự vẽ khung bằng Pillow)
COLORS = {
    "BIODEGRADABLE": "#8d6e63",
    "CARDBOARD": "#f9a825",
    "GLASS": "#26c6da",
    "METAL": "#78909c",
    "PAPER": "#7e57c2",
    "PLASTIC": "#e53935",
}


class EcoSortDetector:
    def __init__(self, weights_path=DEFAULT_WEIGHTS, imgsz: int = 640):
        weights_path = Path(weights_path)
        if not weights_path.exists():
            raise FileNotFoundError(f"Không tìm thấy mô hình: {weights_path}")
        self.model = YOLO(str(weights_path))  # nạp một lần duy nhất
        self.imgsz = imgsz
        self._lock = threading.Lock()  # YOLO không an toàn khi nhiều luồng gọi cùng lúc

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
        số lượng từng loại và thời gian suy luận (mili giây)."""
        img = self.load_image(source)

        start = time.perf_counter()
        with self._lock:
            result = self.model.predict(
                source=img, imgsz=self.imgsz, conf=conf, verbose=False
            )[0]
        inference_ms = (time.perf_counter() - start) * 1000

        detections, counts = [], {}
        for box in result.boxes:
            label = result.names[int(box.cls[0].item())]
            x1, y1, x2, y2 = [round(float(v), 1) for v in box.xyxy[0].tolist()]
            detections.append({
                "label": label,
                "confidence": round(float(box.conf[0].item()), 4),
                "bbox": [x1, y1, x2, y2],
            })
            counts[label] = counts.get(label, 0) + 1

        return {
            "width": img.width,
            "height": img.height,
            "inference_ms": round(inference_ms, 1),
            "detections": detections,
            "counts": counts,
        }

    """detector.py - Nạp mô hình YOLOv8 và nhận diện rác trong ảnh.

Chạy thử:
    python backend/detector.py samples/test2.png --conf 0.25 --out samples/test2_ketqua.png
"""
import io
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps
from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_WEIGHTS = BASE_DIR / "weights" / "best.pt"

# Màu khung cho từng loại rác (dùng khi tự vẽ khung bằng Pillow)
COLORS = {
    "BIODEGRADABLE": "#8d6e63",
    "CARDBOARD": "#f9a825",
    "GLASS": "#26c6da",
    "METAL": "#78909c",
    "PAPER": "#7e57c2",
    "PLASTIC": "#e53935",
}


class EcoSortDetector:
    def __init__(self, weights_path=DEFAULT_WEIGHTS, imgsz: int = 640):
        weights_path = Path(weights_path)
        if not weights_path.exists():
            raise FileNotFoundError(f"Không tìm thấy mô hình: {weights_path}")
        self.model = YOLO(str(weights_path))  # nạp một lần duy nhất
        self.imgsz = imgsz
        self._lock = threading.Lock()  # YOLO không an toàn khi nhiều luồng gọi cùng lúc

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
        số lượng từng loại và thời gian suy luận (mili giây)."""
        img = self.load_image(source)

        start = time.perf_counter()
        with self._lock:
            result = self.model.predict(
                source=img, imgsz=self.imgsz, conf=conf, verbose=False
            )[0]
        inference_ms = (time.perf_counter() - start) * 1000

        detections, counts = [], {}
        for box in result.boxes:
            label = result.names[int(box.cls[0].item())]
            x1, y1, x2, y2 = [round(float(v), 1) for v in box.xyxy[0].tolist()]
            detections.append({
                "label": label,
                "confidence": round(float(box.conf[0].item()), 4),
                "bbox": [x1, y1, x2, y2],
            })
            counts[label] = counts.get(label, 0) + 1

        return {
            "width": img.width,
            "height": img.height,
            "inference_ms": round(inference_ms, 1),
            "detections": detections,
            "counts": counts,
        }

    def draw(self, source, detections: list, out_path=None) -> Image.Image:
        """Vẽ khung và nhãn (có nền màu và chữ lớn) lên ảnh."""
        img = self.load_image(source)
        pen = ImageDraw.Draw(img)

        try:
            font = ImageFont.truetype("arial.ttf", size=18)
        except OSError:
            font = ImageFont.load_default()

        for det in detections:
            x1, y1, x2, y2 = det["bbox"]
            color = COLORS.get(det["label"], "#ffffff")
            caption = f"{det['label']} {det['confidence']:.0%}"

            # 1. Vẽ khung chữ nhật quanh vật thể
            pen.rectangle([x1, y1, x2, y2], outline=color, width=3)

            # 2. Đo kích thước chữ để vẽ ô nền màu vừa khít
            left, top, right, bottom = pen.textbbox((0, 0), caption, font=font)
            text_w = right - left
            text_h = bottom - top
            pad = 4

            # Đặt nhãn phía trên khung; nếu sát mép trên quá thì đẩy vào bên trong khung
            box_y1 = y1 - text_h - pad * 2
            if box_y1 < 0:
                box_y1 = y1
            box_y2 = box_y1 + text_h + pad * 2

            # 3. Tô nền màu đặc và viết chữ trắng đè lên
            pen.rectangle([x1, box_y1, x1 + text_w + pad * 2, box_y2], fill=color)
            pen.text((x1 + pad, box_y1 + pad), caption, fill="#ffffff", font=font)

        if out_path:
            img.save(out_path)
        return img


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Thử EcoSortDetector trên một ảnh")
    ap.add_argument("image", help="đường dẫn ảnh cần nhận diện")
    ap.add_argument("--conf", type=float, default=0.25, help="ngưỡng tin cậy")
    ap.add_argument("--out", default=None, help="lưu ảnh có khung vào file này")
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
        print(f"  {d['label']:<14} {d['confidence']:.2f}  khung={d['bbox']}")
    print(f"Thời gian suy luận trung bình 5 lần: {sum(times) / len(times):.1f} ms")

    if args.out:
        detector.draw(args.image, res["detections"], args.out)
        print(f"Đã lưu ảnh có khung: {args.out}")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Thử EcoSortDetector trên một ảnh")
    ap.add_argument("image", help="đường dẫn ảnh cần nhận diện")
    ap.add_argument("--conf", type=float, default=0.25, help="ngưỡng tin cậy")
    ap.add_argument("--out", default=None, help="lưu ảnh có khung vào file này")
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
        print(f"  {d['label']:<14} {d['confidence']:.2f}  khung={d['bbox']}")
    print(f"Thời gian suy luận trung bình 5 lần: {sum(times) / len(times):.1f} ms")

    if args.out:
        detector.draw(args.image, res["detections"], args.out)
        print(f"Đã lưu ảnh có khung: {args.out}")