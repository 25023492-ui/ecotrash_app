from __future__ import annotations

import logging
import os
import csv
import io
from fastapi.responses import FileResponse, StreamingResponse
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

from backend.auth import (
    create_access_token,
    get_current_user,
    get_optional_user,
    require_admin,
    verify_password,
)
from backend.database import Database
from backend.detector import EcoSortDetector

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ecosort.main")

_env_file = Path(__file__).resolve().parent.parent / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _stripped = _line.strip()
        if not _stripped or _stripped.startswith("#") or "=" not in _stripped:
            continue
        _k, _v = _stripped.split("=", 1)
        os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

BASE_DIR = Path(__file__).resolve().parent.parent

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
DEFAULT_WEIGHTS = BACKEND_DIR / "weights" / "best.pt"
DEFAULT_GUIDES = BACKEND_DIR / "huong_dan.json"
DEFAULT_DB = BASE_DIR / "data" / "ecosort.db"

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

detector: EcoSortDetector | None = None
db: Database | None = None


class FeedbackIn(BaseModel):
    detection_id: int
    is_correct: bool
    correct_label: str | None = None
    note: str | None = Field(default=None, max_length=300)


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class LoginIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=6, max_length=128)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=6, max_length=200)
    new_password: str = Field(min_length=6, max_length=128)


class RoleUpdateIn(BaseModel):
    role: str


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


app = FastAPI(title="EcoSort API", version="2.1.0", lifespan=lifespan)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def _require_db() -> Database:
    if db is None:
        raise HTTPException(status_code=503, detail="Cơ sở dữ liệu chưa sẵn sàng.")
    return db


def _current_user_id(current_user: dict[str, Any]) -> int:
    return int(current_user["sub"])


def _is_admin(current_user: dict[str, Any]) -> bool:
    return current_user.get("role") == "admin"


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


@app.post("/auth/register", status_code=201)
def register_user(payload: RegisterIn) -> dict[str, Any]:
    database = _require_db()
    try:
        user = database.create_user(payload.username, str(payload.email), payload.password, role="user")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    token = create_access_token(user["id"], user["username"], user["role"])
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.post("/auth/login")
def login_user(payload: LoginIn) -> dict[str, Any]:
    database = _require_db()
    row = database.get_user_by_login(payload.identifier)
    if row is None or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Sai tên đăng nhập/email hoặc mật khẩu.")
    user = {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "role": row["role"],
        "created_at": row["created_at"],
    }
    token = create_access_token(user["id"], user["username"], user["role"])
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.post("/auth/forgot-password")
def forgot_password(payload: ForgotPasswordIn) -> dict[str, Any]:
    database = _require_db()
    reset_token = database.create_password_reset(str(payload.email))
    response: dict[str, Any] = {
        "status": "ok",
        "message": "Nếu email tồn tại, yêu cầu đặt lại mật khẩu đã được ghi nhận. "
                   "Hệ thống chưa cấu hình gửi email, vui lòng liên hệ quản trị viên.",
    }
    # Chỉ trả mã trực tiếp ở chế độ thử nghiệm. KHÔNG bật khi triển khai công khai,
    # vì ai biết email của người khác cũng chiếm được tài khoản đó.
    if reset_token and os.getenv("ECOSORT_DEBUG_RESET") == "1":
        response["reset_token"] = reset_token
    return response


@app.post("/auth/reset-password")
def reset_password(payload: ResetPasswordIn) -> dict[str, Any]:
    database = _require_db()
    try:
        database.reset_password_with_token(payload.token, payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", "message": "Đặt lại mật khẩu thành công. Bạn có thể đăng nhập ngay."}


@app.get("/auth/me")
def get_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    database = _require_db()
    user = database.get_user_by_id(_current_user_id(current_user))
    if user is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    return user


@app.delete("/users/me")
def delete_my_account(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    database = _require_db()
    uid = _current_user_id(current_user)
    if _is_admin(current_user):
        raise HTTPException(status_code=400, detail="Tài khoản admin không thể tự xóa trực tiếp.")
    try:
        database.delete_user(uid)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "ok", "deleted": True, "deleted_user_id": uid}


@app.post("/predict")
def predict_waste(
    file: UploadFile = File(...),
    conf: float = Form(0.25),
    current_user: dict[str, Any] | None = Depends(get_optional_user),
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
    except (ValueError, OSError) as exc:
        logger.warning("Không đọc được ảnh đầu vào: %s", exc)
        raise HTTPException(status_code=400, detail=f"Không đọc được ảnh hợp lệ: {exc}") from exc
    except Exception as exc:
        logger.exception("Lỗi mô hình khi suy luận")
        raise HTTPException(status_code=500, detail=f"Lỗi mô hình khi xử lý ảnh: {exc}") from exc

    result["detection_id"] = None
    if db is not None and current_user is not None:
        try:
            result["detection_id"] = db.save_detection(
                width=result["width"],
                height=result["height"],
                conf=conf,
                counts=result["counts"],
                inference_ms=result.get("inference_ms"),
                user_id=_current_user_id(current_user),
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
            detection_id=payload.detection_id,
            is_correct=payload.is_correct,
            correct_label=payload.correct_label,
            note=payload.note,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "ok", "feedback_id": feedback_id}


@app.get("/stats")
def get_stats(_: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    database = _require_db()
    return database.get_stats()


@app.get("/history")
def get_history(
    limit: int = Query(20, ge=1, le=200),
    current_user: dict[str, Any] | None = Depends(get_optional_user),
) -> list[dict[str, Any]]:
    database = _require_db()
    user_id = _current_user_id(current_user) if current_user else None
    return database.list_history(limit, user_id=user_id)


@app.delete("/history/{item_id}")
def delete_history_item(
    item_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    database = _require_db()
    try:
        database.delete_detection_for_user(
            detection_id=item_id,
            user_id=_current_user_id(current_user),
            is_admin=_is_admin(current_user),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "ok", "deleted": True, "id": item_id}


@app.delete("/history")
def clear_history(
    user_id: int | None = None,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    database = _require_db()
    current_uid = _current_user_id(current_user)
    if user_id is not None and not _is_admin(current_user) and user_id != current_uid:
        raise HTTPException(status_code=403, detail="Bạn chỉ có thể xóa lịch sử của chính mình.")
    target_id = user_id if (_is_admin(current_user) and user_id is not None) else current_uid
    deleted_count = database.delete_user_history(target_id)
    return {"status": "ok", "deleted": True, "deleted_count": deleted_count, "user_id": target_id}


@app.get("/admin/users")
def admin_list_users(_: dict[str, Any] = Depends(require_admin)) -> list[dict[str, Any]]:
    database = _require_db()
    return database.list_users()


@app.get("/admin/detections")
def admin_list_detections(
    limit: int = Query(100, ge=1, le=500),
    _: dict[str, Any] = Depends(require_admin),
) -> list[dict[str, Any]]:
    database = _require_db()
    return database.list_all_detections(limit)


@app.delete("/admin/detections/{detection_id}")
def admin_delete_detection(
    detection_id: int,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    database = _require_db()
    try:
        database.delete_detection(detection_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "ok", "deleted_detection_id": detection_id}


@app.get("/admin/feedbacks")
def admin_list_feedbacks(
    limit: int = Query(100, ge=1, le=500),
    _: dict[str, Any] = Depends(require_admin),
) -> list[dict[str, Any]]:
    database = _require_db()
    return database.list_incorrect_feedbacks(limit)


@app.patch("/admin/users/{user_id}/role")
def admin_update_user_role(
    user_id: int,
    payload: RoleUpdateIn,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    database = _require_db()
    target = database.get_user_by_id(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy người dùng id={user_id}")
    if target["role"] == "admin" and payload.role != "admin" and database.count_admins() <= 1:
        raise HTTPException(status_code=400, detail="Không thể hạ quyền tài khoản admin cuối cùng.")
    try:
        return database.update_user_role(user_id, payload.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/admin/users/{user_id}")
def admin_delete_user(
    user_id: int,
    current_user: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    database = _require_db()
    if user_id == _current_user_id(current_user):
        raise HTTPException(status_code=400, detail="Không thể tự xóa tài khoản admin đang đăng nhập.")
    target = database.get_user_by_id(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy người dùng id={user_id}")
    if target["role"] == "admin" and database.count_admins() <= 1:
        raise HTTPException(status_code=400, detail="Không thể xóa tài khoản admin cuối cùng.")
    try:
        database.delete_user(user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "ok", "deleted": True, "deleted_user_id": user_id}


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)


@app.post("/auth/change-password")
def change_password(
    payload: ChangePasswordIn,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    database = _require_db()
    uid = _current_user_id(current_user)
    user = database.get_user_by_id(uid)
    if user is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    row = database.get_user_by_login(user["username"])
    if row is None or not verify_password(payload.current_password, row["password_hash"]):
        raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không đúng.")
    try:
        database.update_password(uid, payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", "message": "Đổi mật khẩu thành công."}


@app.get("/admin/feedbacks/export")
def admin_export_feedbacks_csv(
    limit: int = Query(500, ge=1, le=2000),
    _: dict[str, Any] = Depends(require_admin),
) -> StreamingResponse:
    database = _require_db()
    items = database.list_incorrect_feedbacks(limit)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "detection_id", "correct_label", "note", "created_at", "conf", "detected_counts"])
    for item in items:
        writer.writerow([
            item.get("id"),
            item.get("detection_id"),
            item.get("correct_label") or "",
            item.get("note") or "",
            item.get("created_at") or "",
            item.get("conf"),
            str(item.get("detected_counts") or {}),
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=ecosort_incorrect_feedbacks.csv"},
    )
