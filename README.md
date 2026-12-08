# EcoSort — Hệ thống Nhận diện & Hướng dẫn Phân loại Rác thải Thông minh

Ứng dụng web full-stack hỗ trợ nhận diện, khoanh vùng (object detection & instance segmentation) rác thải qua ảnh tải lên hoặc camera và đưa ra hướng dẫn phân loại, xử lý tại nguồn bằng tiếng Việt theo 6 nhóm rác phổ biến.

- **Ứng dụng trực tuyến (Render):** https://ecotrash-app.onrender.com
- **Kiểm tra trạng thái hệ thống (Healthcheck):** https://ecotrash-app.onrender.com/health
- **Mã nguồn (GitHub):** https://github.com/25023492-ui/ecotrash_app

---

## 1. Tính năng chính

- **Nhận diện & phân đoạn 6 nhóm rác thải bằng YOLOv8-Seg:**
  - `BIODEGRADABLE` (Rác hữu cơ / dễ phân hủy)
  - `CARDBOARD` (Bìa carton)
  - `GLASS` (Thủy tinh)
  - `METAL` (Kim loại)
  - `PAPER` (Giấy)
  - `PLASTIC` (Nhựa)
- **Tùy chỉnh ngưỡng tin cậy (`conf`) & trực quan hóa kết quả:**
  - Thanh trượt điều chỉnh ngưỡng tin cậy từ `0.05` đến `0.95` (mặc định `0.25`).
  - Vẽ khung bao (`bounding box`) và vùng đa giác (`polygon segmentation`) trực tiếp lên ảnh kèm nhãn tiếng Việt, độ tin cậy và thống kê số lượng từng loại rác.
  - Hiển thị hướng dẫn phân loại, làm sạch và lưu ý xử lý chi tiết bằng tiếng Việt cho từng nhóm rác từ `backend/huong_dan.json`.
- **Hỗ trợ cả tải ảnh và chụp từ Camera:**
  - Tải ảnh trực tiếp (`JPG`, `PNG`, `JFIF`, `WEBP`, giới hạn dung lượng mặc định `10 MB`).
  - Luồng **Bật camera → Chụp & nhận diện** (chụp khung hình hiện tại, gửi phân tích và tự động tắt camera để tiết kiệm tài nguyên).
- **Quản lý tài khoản & Phân quyền (`Guest` / `User` / `Admin`):**
  - Chế độ khách (`Guest`): dùng thử nhận diện nhanh và lưu lịch sử cục bộ trên trình duyệt.
  - Người dùng (`User`): đăng ký/đăng nhập bằng email, khôi phục mật khẩu và lưu lịch sử nhận diện cá nhân vào SQLite.
  - Quản trị viên (`Admin`): xem thống kê tổng quan toàn hệ thống, phân bố nhóm rác và quản lý danh sách tài khoản người dùng.

---

## 2. Kết quả huấn luyện & đánh giá mô hình (YOLOv8-Seg)

Mô hình nhận diện & phân đoạn 6 nhóm rác thải (`backend/weights/best.pt`) đạt hiệu năng tốt nhất tại Epoch 12–14 trên tập kiểm định (`val`):

| Chỉ số đánh giá | Bounding Box `(B)` | Segmentation Mask `(M)` | Ghi chú |
| :--- | :---: | :---: | :--- |
| **mAP@50** | **77.83%** (`0.7783`) | **76.80%** (`0.7680`) | Box: Epoch 14 · Mask: Epoch 12 |
| **mAP@50-95** | **71.83%** (`0.7183`) | **70.17%** (`0.7017`) | Đạt đỉnh tại Epoch 14 |
| **Precision** | **80.74%** (`0.8074`) | **82.09%** (`0.8209`) | Tại epoch đạt mAP@50 cao nhất |
| **Recall** | **70.79%** (`0.7079`) | **69.23%** (`0.6923`) | Tại epoch đạt mAP@50 cao nhất |

---

## 3. Công nghệ sử dụng

- **Mô hình AI:** Ultralytics YOLOv8 Segmentation (`backend/weights/best.pt`)
- **Backend:** Python, FastAPI, Uvicorn, Pydantic, Pillow, OpenCV / NumPy
- **Cơ sở dữ liệu & Xác thực:** SQLite (`backend/database.py`), băm mật khẩu & token phiên (`backend/auth.py`)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript (`frontend/index.html`, `frontend/style.css`, `frontend/app.js`)
- **Kiểm thử tự động:** Pytest (`backend/tests/`)
- **Triển khai:** Docker trên Render (`Dockerfile`, `requirements.txt`)

---

## 4. Cấu trúc thư mục

```text
ECOSORT_APP/
├── backend/
│   ├── main.py              # Khởi tạo FastAPI, định tuyến API & phục vụ frontend
│   ├── detector.py          # Nạp trọng số YOLOv8, tiền xử lý ảnh & suy luận
│   ├── database.py          # Quản lý SQLite (users, lịch sử nhận diện, thống kê)
│   ├── auth.py              # Đăng ký, đăng nhập, phân quyền admin & bảo mật phiên
│   ├── huong_dan.json       # Dữ liệu hướng dẫn phân loại 6 nhóm rác bằng tiếng Việt
│   ├── weights/
│   │   └── best.pt          # Trọng số mô hình YOLOv8-Seg đã huấn luyện
│   └── tests/               # Bộ kiểm thử tự động với pytest
│       ├── conftest.py
│       ├── test_api.py
│       ├── test_auth_admin.py
│       ├── test_camera_flow.py
│       ├── test_database.py
│       ├── test_polygon.py
│       └── test_security.py
├── frontend/
│   ├── index.html           # Giao diện chính & modal đăng nhập/đăng ký
│   ├── style.css            # Giao diện tối, bảng thống kê & hiển thị responsive
│   └── app.js               # Xử lý tải ảnh, camera, vẽ overlay, lịch sử & gọi API
├── Dockerfile               # Đóng gói container triển khai trên Render
├── pytest.ini               # Cấu hình chạy pytest
├── requirements.txt         # Danh sách thư viện Python
└── README.md
