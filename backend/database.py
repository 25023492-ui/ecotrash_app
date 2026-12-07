"""database.py - Lưu lịch sử nhận diện, phản hồi, tài khoản và đặt lại mật khẩu bằng SQLite.

Chỉ lưu số liệu (kích thước ảnh, số lượng từng loại, thời gian xử lý), KHÔNG lưu ảnh người dùng.
Khách chưa đăng nhập (user_id is None) không được lưu lịch sử.
"""
import json
import logging
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.auth import hash_password

logger = logging.getLogger("ecosort.database")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    username       TEXT    NOT NULL UNIQUE,
    email          TEXT    NOT NULL UNIQUE,
    password_hash  TEXT    NOT NULL,
    role           TEXT    NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    created_at     TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS detections (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at    TEXT    NOT NULL,
    width         INTEGER NOT NULL,
    height        INTEGER NOT NULL,
    conf          REAL    NOT NULL,
    total         INTEGER NOT NULL,
    counts_json   TEXT    NOT NULL,
    inference_ms  REAL
);
CREATE TABLE IF NOT EXISTS feedback (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    detection_id   INTEGER NOT NULL REFERENCES detections(id) ON DELETE CASCADE,
    is_correct     INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
    correct_label  TEXT,
    note           TEXT,
    created_at     TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS password_resets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token       TEXT    NOT NULL UNIQUE,
    expires_at  TEXT    NOT NULL,
    used        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_feedback_detection ON feedback(detection_id);
"""


def _now_dt() -> datetime:
    return datetime.now(timezone.utc)


def _now() -> str:
    return _now_dt().isoformat(timespec="seconds")


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._session() as conn:
            conn.executescript(SCHEMA)
            self._migrate_schema(conn)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_detections_user ON detections(user_id)")
            self._ensure_default_admin(conn)

    def _migrate_schema(self, conn: sqlite3.Connection) -> None:
        det_cols = {row["name"] for row in conn.execute("PRAGMA table_info(detections)").fetchall()}
        if "user_id" not in det_cols:
            conn.execute("ALTER TABLE detections ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE SET NULL")

        user_cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "email" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN email TEXT")
        conn.execute(
            "UPDATE users SET email = username || '@ecosort.local' WHERE email IS NULL OR TRIM(email) = ''"
        )
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email)")

    def _ensure_default_admin(self, conn: sqlite3.Connection) -> None:
        admin_user = (os.getenv("ECOSORT_ADMIN_USER") or "admin").strip()
        admin_pass = os.getenv("ECOSORT_ADMIN_PASS")
        generated = False
        if not admin_pass:
            admin_pass = secrets.token_urlsafe(9)  # không dùng mật khẩu mặc định cố định
            generated = True
        admin_email = (os.getenv("ECOSORT_ADMIN_EMAIL") or "admin@ecosort.local").strip().lower()
        existing = conn.execute("SELECT id FROM users WHERE username = ?", (admin_user,)).fetchone()
        if existing is None:
            conn.execute(
                "INSERT INTO users (username, email, password_hash, role, created_at) VALUES (?, ?, ?, 'admin', ?)",
                (admin_user, admin_email, hash_password(admin_pass), _now()),
            )
            if generated:
                logger.warning("Đã tạo tài khoản quản trị '%s' với mật khẩu tạm thời: %s "
                               "(hãy đặt biến môi trường ECOSORT_ADMIN_PASS).", admin_user, admin_pass)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def _session(self):
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def create_user(self, username: str, email: str, password: str, role: str = "user") -> dict:
        clean_name = username.strip()
        clean_email = email.strip().lower()
        if len(clean_name) < 3:
            raise ValueError("Tên đăng nhập phải có ít nhất 3 ký tự.")
        if not EMAIL_RE.match(clean_email):
            raise ValueError("Địa chỉ email không hợp lệ.")
        if len(password) < 6:
            raise ValueError("Mật khẩu phải có ít nhất 6 ký tự.")
        if role not in ("user", "admin"):
            raise ValueError("Vai trò không hợp lệ.")

        now = _now()
        try:
            with self._session() as conn:
                cur = conn.execute(
                    "INSERT INTO users (username, email, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
                    (clean_name, clean_email, hash_password(password), role, now),
                )
                user_id = cur.lastrowid
        except sqlite3.IntegrityError as exc:
            raise ValueError("Tên đăng nhập hoặc email đã tồn tại.") from exc

        return {"id": user_id, "username": clean_name, "email": clean_email, "role": role, "created_at": now}

    def get_user_by_login(self, identifier: str) -> dict | None:
        clean = identifier.strip()
        with self._session() as conn:
            row = conn.execute(
                "SELECT id, username, email, password_hash, role, created_at "
                "FROM users WHERE username = ? OR LOWER(email) = LOWER(?)",
                (clean, clean),
            ).fetchone()
        return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> dict | None:
        with self._session() as conn:
            row = conn.execute(
                "SELECT id, username, email, role, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_users(self) -> list[dict]:
        with self._session() as conn:
            rows = conn.execute(
                "SELECT id, username, email, role, created_at FROM users ORDER BY id ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def update_user_role(self, user_id: int, role: str) -> dict:
        if role not in ("user", "admin"):
            raise ValueError("Vai trò phải là 'user' hoặc 'admin'.")
        with self._session() as conn:
            cur = conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
            if cur.rowcount == 0:
                raise LookupError(f"Không tìm thấy người dùng id={user_id}")
            row = conn.execute(
                "SELECT id, username, email, role, created_at FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return dict(row)

    def delete_user(self, user_id: int) -> None:
        with self._session() as conn:
            conn.execute("DELETE FROM detections WHERE user_id = ?", (user_id,))
            cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            if cur.rowcount == 0:
                raise LookupError(f"Không tìm thấy người dùng id={user_id}")

    def create_password_reset(self, email: str) -> str | None:
        clean_email = email.strip().lower()
        with self._session() as conn:
            row = conn.execute("SELECT id FROM users WHERE LOWER(email) = ?", (clean_email,)).fetchone()
            if row is None:
                return None
            token = secrets.token_urlsafe(18)
            expires_at = (_now_dt() + timedelta(minutes=15)).isoformat(timespec="seconds")
            conn.execute(
                "INSERT INTO password_resets (user_id, token, expires_at, used) VALUES (?, ?, ?, 0)",
                (row["id"], token, expires_at),
            )
            return token

    def reset_password_with_token(self, token: str, new_password: str) -> None:
        if len(new_password) < 6:
            raise ValueError("Mật khẩu mới phải có ít nhất 6 ký tự.")
        clean_token = token.strip()
        with self._session() as conn:
            row = conn.execute(
                "SELECT id, user_id, expires_at, used FROM password_resets WHERE token = ?",
                (clean_token,),
            ).fetchone()
            if row is None or row["used"]:
                raise ValueError("Mã đặt lại mật khẩu không hợp lệ hoặc đã sử dụng.")
            if datetime.fromisoformat(row["expires_at"]) < _now_dt():
                raise ValueError("Mã đặt lại mật khẩu đã hết hạn.")

            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(new_password), row["user_id"]),
            )
            conn.execute("UPDATE password_resets SET used = 1 WHERE id = ?", (row["id"],))

    def save_detection(
        self,
        width: int,
        height: int,
        conf: float,
        counts: dict,
        inference_ms: float | None = None,
        user_id: int | None = None,
    ) -> int | None:
        # Khách chưa đăng nhập không lưu lịch sử
        if user_id is None:
            return None
        with self._session() as conn:
            cur = conn.execute(
                "INSERT INTO detections (user_id, created_at, width, height, conf, total, counts_json, inference_ms) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, _now(), width, height, conf, sum(counts.values()), json.dumps(counts), inference_ms),
            )
            return cur.lastrowid

    def save_feedback(self, detection_id: int, is_correct: bool,
                      correct_label: str | None = None, note: str | None = None) -> int:
        with self._session() as conn:
            found = conn.execute("SELECT 1 FROM detections WHERE id = ?", (detection_id,)).fetchone()
            if found is None:
                raise LookupError(f"Không có lần nhận diện id={detection_id}")
            cur = conn.execute(
                "INSERT INTO feedback (detection_id, is_correct, correct_label, note, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (detection_id, int(is_correct), correct_label, note, _now()),
            )
            return cur.lastrowid

    def list_history(self, limit: int = 20, user_id: int | None = None) -> list[dict]:
        # Khách chưa đăng nhập không có lịch sử lưu trữ
        if user_id is None:
            return []
        with self._session() as conn:
            rows = conn.execute(
                "SELECT id, user_id, created_at, width, height, conf, total, counts_json, inference_ms "
                "FROM detections WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        history = []
        for r in rows:
            item = dict(r)
            item["counts"] = json.loads(item.pop("counts_json"))
            history.append(item)
        return history

    def list_all_detections(self, limit: int = 100) -> list[dict]:
        with self._session() as conn:
            rows = conn.execute(
                "SELECT d.id, d.user_id, u.username, d.created_at, d.width, d.height, "
                "d.conf, d.total, d.counts_json, d.inference_ms "
                "FROM detections d LEFT JOIN users u ON d.user_id = u.id "
                "ORDER BY d.id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        items = []
        for r in rows:
            item = dict(r)
            item["counts"] = json.loads(item.pop("counts_json"))
            items.append(item)
        return items

    def delete_detection(self, detection_id: int) -> None:
        with self._session() as conn:
            cur = conn.execute("DELETE FROM detections WHERE id = ?", (detection_id,))
            if cur.rowcount == 0:
                raise LookupError(f"Không có lần nhận diện id={detection_id}")

    def delete_detection_for_user(
        self, detection_id: int, user_id: int | None = None, is_admin: bool = False
    ) -> None:
        with self._session() as conn:
            if is_admin:
                cur = conn.execute("DELETE FROM detections WHERE id = ?", (detection_id,))
            else:
                cur = conn.execute(
                    "DELETE FROM detections WHERE id = ? AND user_id = ?",
                    (detection_id, user_id),
                )
            if cur.rowcount == 0:
                raise LookupError(f"Không có lần nhận diện id={detection_id} hoặc không có quyền xóa")

    def delete_user_history(self, user_id: int) -> int:
        with self._session() as conn:
            cur = conn.execute("DELETE FROM detections WHERE user_id = ?", (user_id,))
            return cur.rowcount

    def list_incorrect_feedbacks(self, limit: int = 100) -> list[dict]:
        with self._session() as conn:
            rows = conn.execute(
                "SELECT f.id, f.detection_id, f.is_correct, f.correct_label, f.note, f.created_at, "
                "d.counts_json, d.conf "
                "FROM feedback f JOIN detections d ON f.detection_id = d.id "
                "WHERE f.is_correct = 0 ORDER BY f.id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        items = []
        for r in rows:
            item = dict(r)
            item["detected_counts"] = json.loads(item.pop("counts_json"))
            items.append(item)
        return items

    def get_stats(self) -> dict:
        with self._session() as conn:
            rows = conn.execute("SELECT counts_json FROM detections").fetchall()
            fb_total, fb_correct = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(is_correct), 0) FROM feedback"
            ).fetchone()
        by_class: dict[str, int] = {}
        for r in rows:
            for label, n in json.loads(r["counts_json"]).items():
                by_class[label] = by_class.get(label, 0) + n
        return {
            "images": len(rows),
            "detections": sum(by_class.values()),
            "by_class": by_class,
            "feedback_total": fb_total,
            "feedback_correct": fb_correct,
            "accuracy_rate": round(fb_correct / fb_total, 4) if fb_total else None,
        }
    def count_admins(self) -> int:
        with self._session() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin'").fetchone()
            return int(row["cnt"]) if row else 0

    def update_password(self, user_id: int, new_password: str) -> None:
        if len(new_password) < 6:
            raise ValueError("Mật khẩu mới phải có ít nhất 6 ký tự.")
        with self._session() as conn:
            cur = conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(new_password), user_id),
            )
            if cur.rowcount == 0:
                raise LookupError(f"Không tìm thấy người dùng id={user_id}")
