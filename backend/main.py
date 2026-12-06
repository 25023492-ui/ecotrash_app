from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.database import Database
from backend.detector import EcoSortDetector

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ecosort.main")

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
DEFAULT_WEIGHTS = BACKEND_DIR / "weights" / "best.pt"
DEFAULT_GUIDES = BACKEND_DIR / "huong_dan.json"
DEFAULT_DB = BASE_DIR / "data" / "ecosort.db"  # có thể đổi bằng biến môi trường ECOSORT_DB_PATH

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

detector: EcoSortDetector | None = None
db: Database | None = None


class FeedbackIn(BaseModel):
    detection_id: int
    is_correct: bool
    correct_label: str | None = None
    note: str | None = Field(default=None, max_length=300)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Nạp mô hình, làm nóng và mở cơ sở dữ liệu một lần khi server khởi động."""
    global detector, db
    try:
        detector = EcoSortDetector(weights_path=DEFAULT_WEIGHTS, guides_path=DEFAULT_GUIDES)
        detector.warmup()
        logger.info("Đã nạp mô hình và làm nóng xong.")
    except Exception:
        logger.exception("Không nạp được mô hình khi khởi động.")
        detector = None
    try:
        db = Database(os.getenv("ECOSORT_DB_PATH") or DEFAULT_DB)
    except Exception:
        logger.exception("Không mở được cơ sở dữ liệu SQLite.")
        db = None
    yield


app = FastAPI(title="EcoSort API", version="1.0.0", lifespan=lifespan)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy giao diện frontend/index.html.")
    return FileResponse(index_file)


@app.get("/health")
def health_check() -> dict[str, Any]:
    ready = detector is not None
    return {
        "status": "ok" if ready else "error",
        "classes": detector.class_names if ready else [],
        "guides_loaded": len(detector.guides) if ready else 0,
        "weights_exists": DEFAULT_WEIGHTS.exists(),
        "database_ready": db is not None,
        "max_upload_mb": MAX_UPLOAD_BYTES // (1024 * 1024),
    }


@app.post("/predict")
def predict_waste(
    file: UploadFile = File(...),
    conf: float = Form(0.25),
) -> dict[str, Any]:
    if not (0.0 < conf < 1.0):
        raise HTTPException(status_code=400, detail="Ngưỡng tin cậy conf phải nằm trong khoảng (0.0, 1.0).")

    if detector is None:
        raise HTTPException(status_code=503, detail="Mô hình chưa sẵn sàng. Kiểm tra backend/weights/best.pt.")

    raw_bytes = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="File tải lên rỗng.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Kích thước file vượt quá giới hạn {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )

    try:
        result = detector.predict_bytes(raw_bytes=raw_bytes, conf=conf)
    except (ValueError, OSError) as exc:  # ảnh hỏng hoặc không phải ảnh
        logger.warning("Không đọc được ảnh đầu vào: %s", exc)
        raise HTTPException(status_code=400, detail=f"Không đọc được ảnh hợp lệ: {exc}") from exc
    except Exception as exc:
        logger.exception("Lỗi mô hình khi suy luận")
        raise HTTPException(status_code=500, detail=f"Lỗi mô hình khi xử lý ảnh: {exc}") from exc

    result["detection_id"] = None
    if db is not None:
        try:  # lưu lịch sử lỗi cũng không được làm hỏng kết quả nhận diện
            result["detection_id"] = db.save_detection(
                width=result["width"], height=result["height"], conf=conf,
                counts=result["counts"], inference_ms=result.get("inference_ms"),
            )
        except Exception:
            logger.exception("Không lưu được lịch sử nhận diện")
    return result


@app.post("/feedback")
def submit_feedback(payload: FeedbackIn) -> dict[str, Any]:
    if db is None or detector is None:
        raise HTTPException(status_code=503, detail="Hệ thống chưa sẵn sàng để lưu phản hồi.")
    if payload.correct_label is not None and payload.correct_label not in detector.class_names:
        raise HTTPException(status_code=400, detail="Nhãn đúng không thuộc danh sách loại rác của mô hình.")
    try:
        feedback_id = db.save_feedback(
            detection_id=payload.detection_id, is_correct=payload.is_correct,
            correct_label=payload.correct_label, note=payload.note,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "ok", "feedback_id": feedback_id}


@app.get("/stats")
def get_stats() -> dict[str, Any]:
    if db is None:
        raise HTTPException(status_code=503, detail="Cơ sở dữ liệu chưa sẵn sàng.")
    return db.get_stats()


@app.get("/history")
def get_history(limit: int = Query(20, ge=1, le=200)) -> list[dict[str, Any]]:
    if db is None:
        raise HTTPException(status_code=503, detail="Cơ sở dữ liệu chưa sẵn sàng.")
    return db.list_history(limit)
