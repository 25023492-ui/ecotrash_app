"""database.py - Lưu lịch sử nhận diện và phản hồi của người dùng bằng SQLite.

Chỉ lưu số liệu (kích thước ảnh, số lượng từng loại, thời gian xử lý), KHÔNG lưu ảnh người dùng,
để tránh giữ ảnh có người hoặc thông tin riêng tư.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS detections (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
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
    detection_id   INTEGER NOT NULL REFERENCES detections(id),
    is_correct     INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
    correct_label  TEXT,
    note           TEXT,
    created_at     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_detection ON feedback(detection_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._session() as conn:
            conn.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def _session(self):
        """Mỗi lần gọi một kết nối riêng: an toàn khi FastAPI chạy hàm trong nhiều luồng."""
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def save_detection(self, width: int, height: int, conf: float,
                       counts: dict, inference_ms: float | None = None) -> int:
        with self._session() as conn:
            cur = conn.execute(
                "INSERT INTO detections (created_at, width, height, conf, total, counts_json, inference_ms) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (_now(), width, height, conf, sum(counts.values()), json.dumps(counts), inference_ms),
            )
            return cur.lastrowid

    def save_feedback(self, detection_id: int, is_correct: bool,
                      correct_label: str | None = None, note: str | None = None) -> int:
        """Ném LookupError nếu detection_id không tồn tại."""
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

    def list_history(self, limit: int = 20) -> list[dict]:
        with self._session() as conn:
            rows = conn.execute(
                "SELECT id, created_at, width, height, conf, total, counts_json, inference_ms "
                "FROM detections ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        history = []
        for r in rows:
            item = dict(r)
            item["counts"] = json.loads(item.pop("counts_json"))
            history.append(item)
        return history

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
