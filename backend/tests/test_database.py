import pytest

from backend.database import Database


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "test.db")


def test_tao_database_va_bang(db):
    assert db.path.exists()
    assert db.get_stats()["images"] == 0


def test_luu_nhan_dien_tra_ve_id_tang_dan(db):
    a = db.save_detection(100, 80, 0.25, {"PLASTIC": 1})
    b = db.save_detection(100, 80, 0.25, {"PAPER": 2})
    assert b == a + 1


def test_thong_ke_cong_don_theo_loai(db):
    db.save_detection(10, 10, 0.25, {"PLASTIC": 2, "PAPER": 1})
    db.save_detection(10, 10, 0.25, {"PLASTIC": 1})
    stats = db.get_stats()
    assert stats["images"] == 2
    assert stats["detections"] == 4
    assert stats["by_class"] == {"PLASTIC": 3, "PAPER": 1}


def test_phan_hoi_va_ty_le_dung(db):
    det = db.save_detection(10, 10, 0.25, {"PLASTIC": 1})
    db.save_feedback(det, True)
    db.save_feedback(det, False, correct_label="PAPER")
    stats = db.get_stats()
    assert stats["feedback_total"] == 2
    assert stats["feedback_correct"] == 1
    assert stats["accuracy_rate"] == 0.5


def test_ty_le_dung_la_none_khi_chua_co_phan_hoi(db):
    assert db.get_stats()["accuracy_rate"] is None


def test_phan_hoi_cho_id_khong_ton_tai_bao_loi(db):
    with pytest.raises(LookupError):
        db.save_feedback(999, True)


def test_lich_su_moi_nhat_truoc_va_gioi_han(db):
    for i in range(5):
        db.save_detection(10, 10, 0.25, {"METAL": i + 1})
    history = db.list_history(limit=3)
    assert len(history) == 3
    assert history[0]["counts"] == {"METAL": 5}
    assert history[0]["id"] > history[1]["id"]


def test_du_lieu_con_sau_khi_mo_lai_database(tmp_path):
    path = tmp_path / "persist.db"
    Database(path).save_detection(10, 10, 0.25, {"GLASS": 1})
    assert Database(path).get_stats()["images"] == 1
