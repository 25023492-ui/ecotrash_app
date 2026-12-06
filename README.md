---
title: EcoSort
emoji: ♻️
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# EcoSort – Nhận diện và hướng dẫn phân loại rác thải bằng YOLOv8

Ứng dụng web nhận diện **nhiều món rác trong một ảnh** (hoặc qua camera trực tiếp), vẽ khung quanh từng món,
đếm số lượng theo loại và hướng dẫn cách xử lý bằng tiếng Việt. Bài tập lớn học phần Trí tuệ nhân tạo (Application Track).

- **Bản chạy trực tuyến:** [ĐIỀN LINK https://<tên-người-dùng>-<tên-space>.hf.space]
- **Nhóm:** 20 – Thành viên: Nguyễn Đức Mạnh

## Chức năng

| Chức năng | Mô tả |
|---|---|
| Nhận diện từ ảnh | Tải ảnh lên, YOLOv8 vẽ khung và đếm theo loại |
| Camera trực tiếp | Gửi khung hình liên tục lên máy chủ, vẽ khung theo thời gian thực |
| Hướng dẫn xử lý | Bỏ vào thùng nào, cách làm sạch (tiếng Việt, `backend/huong_dan.json`) |
| Phản hồi Đúng/Sai | Lưu vào SQLite để cải thiện mô hình về sau |
| Thống kê | Biểu đồ số lượng từng loại từ lịch sử nhận diện |

6 loại rác: BIODEGRADABLE (hữu cơ), CARDBOARD (bìa carton), GLASS (thủy tinh), METAL (kim loại), PAPER (giấy), PLASTIC (nhựa).

## Kiến trúc

```
Trình duyệt (HTML/JS, canvas, getUserMedia)
      │  HTTP: POST /predict (ảnh)   POST /feedback   GET /stats /history /health
      ▼
FastAPI (backend/main.py)  ──►  EcoSortDetector (backend/detector.py, YOLOv8)
      │                                 └─ backend/weights/best.pt
      └─►  SQLite (backend/database.py): lịch sử nhận diện + phản hồi
```

## Cấu trúc thư mục

```
backend/   main.py, detector.py, database.py, huong_dan.json, weights/best.pt
frontend/  index.html, app.js, style.css
tests/     pytest (mô hình YOLO giả, kiểm thử phần mềm)
Dockerfile, requirements.txt, requirements-dev.txt, pytest.ini
```

## Chạy trên máy

Yêu cầu Python 3.10 hoặc 3.11. Đặt file mô hình vào `backend/weights/best.pt`.

```
python -m venv venv
venv\Scripts\activate          # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --port 8000
```

Mở `http://localhost:8000` (tài liệu API tự sinh tại `/docs`). **Chạy lệnh `uvicorn` từ thư mục gốc dự án.**
Camera chỉ hoạt động trên `localhost` hoặc HTTPS.

## Kiểm thử

```
pip install -r requirements-dev.txt
python -m pytest
```

Các test kiểm tra phần mềm (API, cơ sở dữ liệu, xử lý ảnh, xử lý lỗi) bằng mô hình giả.
Chất lượng thật của mô hình được đánh giá riêng ở mục dưới.

## Mô hình và dữ liệu

- Mô hình: YOLOv8n, huấn luyện tiếp từ trọng số tiền huấn luyện (Transfer Learning) trên Google Colab.
- Dữ liệu: bộ *waste-detection* (Roboflow Universe, `garbage-abhk2/waste-detection-pp0jv`, phiên bản 8), giấy phép **CC BY 4.0**.
- Kết quả trên **tập test** (612 ảnh, 3253 khung) của đợt huấn luyện v3:

| Chỉ số | Giá trị |
|---|---|
| Precision | 0.769 |
| Recall | 0.578 |
| mAP50 | 0.674 |
| mAP50-95 | 0.467 |

- Kết quả sau khi bổ sung dữ liệu rác Việt Nam: [ĐIỀN SAU KHI ĐÁNH GIÁ XONG]

## Hạn chế

- Mô hình chỉ có 6 lớp, chưa nhận hộp xốp, pin, bóng đèn.
- Với cảnh phức tạp (đường phố, có người), mô hình có thể vẽ khung lớn lên vùng không có rác và bỏ sót món nhỏ.
- Recall thấp (khoảng 0.58 trên tập test): nhiều món rác bị bỏ sót.
- Bản triển khai miễn phí chạy bằng CPU, camera trực tiếp có thể chậm khi nhiều người dùng cùng lúc.
- Cơ sở dữ liệu SQLite trên bản trực tuyến miễn phí bị xóa khi Space khởi động lại.
- Nội dung hướng dẫn xử lý cần đối chiếu với quy định phân loại rác tại địa phương.

## Triển khai lên Hugging Face Spaces

1. Tạo Space tại huggingface.co: SDK **Docker**, hardware **CPU Basic (miễn phí)**, Visibility **Public**.
2. `git clone` Space về, chép vào các file: `backend/` (kèm `weights/best.pt`), `frontend/`, `Dockerfile`, `requirements.txt`, `.dockerignore`, `README.md` này.
3. `git add .`, `git commit`, `git push` (đăng nhập bằng access token loại *write*).
4. Theo dõi tab **Logs** cho tới khi build xong, rồi mở `https://<tên-người-dùng>-<tên-space>.hf.space`.
