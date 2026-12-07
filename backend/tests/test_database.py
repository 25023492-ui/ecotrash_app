import pytest

from backend.database import Database


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "ecosort_test.db")


@pytest.fixture
def sample_user(db):
    return db.create_user("nguyenvana", "vana@example.com", "matkhau123", role="user")


def test_luu_nhan_dien_tra_ve_id_tang_dan(db, sample_user):
    uid = sample_user["id"]
    a = db.save_detection(100, 80, 0.25, {"PLASTIC": 1}, user_id=uid)
    b = db.save_detection(100, 80, 0.25, {"PAPER": 2}, user_id=uid)
    assert isinstance(a, int)
    assert b == a + 1


def test_khach_chua_dang_nhap_khong_luu_va_khong_co_lich_su(db):
    det_id = db.save_detection(100, 80, 0.25, {"PLASTIC": 1}, user_id=None)
    assert det_id is None
    assert db.list_history(limit=10, user_id=None) == []


def test_thong_ke_cong_don_theo_loai(db, sample_user):
    uid = sample_user["id"]
    db.save_detection(10, 10, 0.25, {"PLASTIC": 2, "PAPER": 1}, user_id=uid)
    db.save_detection(10, 10, 0.25, {"PLASTIC": 1}, user_id=uid)
    stats = db.get_stats()
    assert stats["images"] == 2
    assert stats["detections"] == 4
    assert stats["by_class"]["PLASTIC"] == 3
    assert stats["by_class"]["PAPER"] == 1


def test_phan_hoi_va_ty_le_dung(db, sample_user):
    uid = sample_user["id"]
    det = db.save_detection(10, 10, 0.25, {"PLASTIC": 1}, user_id=uid)
    db.save_feedback(det, True)
    db.save_feedback(det, False, correct_label="METAL", note="Nhầm vỏ lon")
    stats = db.get_stats()
    assert stats["feedback_total"] == 2
    assert stats["feedback_correct"] == 1
    assert stats["accuracy_rate"] == 0.5


def test_lich_su_moi_nhat_truoc_va_gioi_han(db, sample_user):
    uid = sample_user["id"]
    for i in range(5):
        db.save_detection(10, 10, 0.25, {"METAL": i + 1}, user_id=uid)
    history = db.list_history(limit=3, user_id=uid)
    assert len(history) == 3
    assert [h["counts"]["METAL"] for h in history] == [5, 4, 3]


def test_du_lieu_con_sau_khi_mo_lai_database(tmp_path):
    path = tmp_path / "persist.db"
    db1 = Database(path)
    user = db1.create_user("tester", "tester@example.com", "123456", role="user")
    db1.save_detection(10, 10, 0.25, {"GLASS": 1}, user_id=user["id"])

    db2 = Database(path)
    assert db2.get_stats()["images"] == 1
    assert len(db2.list_history(limit=10, user_id=user["id"])) == 1


def test_xoa_mot_lich_su_va_phan_quyen_chu_so_huu(db):
    u1 = db.create_user("user_one", "u1@example.com", "123456", role="user")
    u2 = db.create_user("user_two", "u2@example.com", "123456", role="user")

    d1 = db.save_detection(100, 100, 0.25, {"PLASTIC": 1}, user_id=u1["id"])
    d2 = db.save_detection(100, 100, 0.25, {"PAPER": 1}, user_id=u2["id"])

    with pytest.raises(LookupError):
        db.delete_detection_for_user(d2, user_id=u1["id"], is_admin=False)

    db.delete_detection_for_user(d1, user_id=u1["id"], is_admin=False)
    assert db.list_history(limit=10, user_id=u1["id"]) == []

    db.delete_detection_for_user(d2, user_id=999, is_admin=True)
    assert db.list_history(limit=10, user_id=u2["id"]) == []


def test_xoa_toan_bo_lich_su_cua_user(db):
    u1 = db.create_user("user_clear", "clear@example.com", "123456", role="user")
    u2 = db.create_user("user_keep", "keep@example.com", "123456", role="user")

    db.save_detection(100, 100, 0.25, {"PLASTIC": 1}, user_id=u1["id"])
    db.save_detection(100, 100, 0.25, {"PAPER": 2}, user_id=u1["id"])
    db.save_detection(100, 100, 0.25, {"GLASS": 1}, user_id=u2["id"])

    removed = db.delete_user_history(u1["id"])
    assert removed == 2
    assert db.list_history(limit=10, user_id=u1["id"]) == []
    assert len(db.list_history(limit=10, user_id=u2["id"])) == 1


def test_xoa_tai_khoan_xoa_luon_lich_su_cua_user(db, sample_user):
    uid = sample_user["id"]
    db.save_detection(100, 100, 0.25, {"BIODEGRADABLE": 1}, user_id=uid)
    db.save_detection(100, 100, 0.25, {"CARDBOARD": 1}, user_id=uid)

    db.delete_user(uid)

    assert db.get_user_by_id(uid) is None
    assert db.list_history(limit=10, user_id=uid) == []
    assert db.get_stats()["images"] == 0