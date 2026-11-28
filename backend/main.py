import json
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.detector import EcoSortDetector

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
FRONTEND_DIR = PROJECT_DIR / "frontend"
GUIDE_PATH = BASE_DIR / "huong_dan.json"

app = FastAPI(title="EcoSort API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

detector = EcoSortDetector()


def load_guides() -> dict:
    if not GUIDE_PATH.exists():
        return {}
    with GUIDE_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


GUIDES = load_guides()


@app.get("/")
def serve_home():
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Chưa tìm thấy frontend/index.html")
    return FileResponse(index_file)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "classes": list(detector.model.names.values()),
        "guides_loaded": len(GUIDES),
    }


@app.post("/predict")
async def predict_waste(
    file: UploadFile = File(...),
    conf: float = Form(0.25),
):
    if not 0.0 <= conf <= 1.0:
        raise HTTPException(status_code=400, detail="Ngưỡng conf phải nằm trong khoảng [0.0, 1.0].")

    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="File ảnh rỗng.")

    try:
        result = detector.detect(image_bytes, conf=conf)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Không thể đọc hoặc xử lý ảnh: {exc}") from exc

    detected_labels = sorted(result["counts"].keys())
    result["guides"] = {
        label: GUIDES.get(
            label,
            {
                "ten_tieng_viet": label,
                "nhom_thung": "Chưa có hướng dẫn",
                "huong_dan": "Phân loại theo hướng dẫn xử lý rác tại địa phương.",
                "tai_che": "",
            },
        )
        for label in detected_labels
    }
    return result