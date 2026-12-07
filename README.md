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

Ứng dụng web nhận diện và phân vùng **nhiều món rác trong một ảnh** (hoặc qua camera trực tiếp), vẽ vùng phân đoạn/khung quanh từng món,
đếm số lượng theo loại và hướng dẫn cách xử lý bằng tiếng Việt. Bài tập lớn học phần Trí tuệ nhân tạo (Application Track).

- **Bản chạy trực tuyến:** https://ecotrash-app.onrender.com/
- **Nhóm:** 20 – Thành viên: Nguyễn Đức Mạnh

## Chức năng

| Chức năng | Mô tả |
|---|---|
| Nhận diện từ ảnh | Tải ảnh lên, YOLOv8 Segmentation vẽ vùng/khung và đếm theo loại |
| Camera trực tiếp | Chụp ảnh trực tiếp từ camera và gửi lên máy chủ, vẽ vùng/khung nhận diện |
| Hướng dẫn xử lý | Bỏ vào thùng nào, cách làm sạch, tái chế, ví dụ và lưu ý nhầm lẫn (tiếng Việt, `backend/huong_dan.json`) |
| Phản hồi Đúng/Sai | Lưu vào SQLite để cải thiện mô hình về sau |
| Thống kê | Biểu đồ số lượng từng loại và bảng quản trị người dùng/phản hồi/lịch sử |

6 loại rác: BIODEGRADABLE (hữu cơ), CARDBOARD (bìa carton), GLASS (thủy tinh), METAL (kim loại), PAPER (giấy), PLASTIC (nhựa).

## Kiến trúc

Trình duyệt (HTML/JS, canvas, getUserMedia)
│  HTTP: POST /predict (ảnh)   POST /feedback   GET /stats /history /health   /auth/*   /admin/*
▼
FastAPI (backend/main.py)  ──►  EcoSortDetector (backend/detector.py, YOLOv8)
│                                 └─ backend/weights/best.pt
└─►  SQLite (backend/database.py): người dùng, lịch sử nhận diện, phản hồi, đặt lại mật khẩu


## Cấu trúc thư mục

backend/   main.py, detector.py, database.py, auth.py, huong_dan.json, weights/best.pt
frontend/  index.html, app.js, style.css
tests/     pytest (mô hình YOLO giả, kiểm thử phần mềm)
Dockerfile, requirements.txt, requirements-dev.txt, pytest.ini


## Chạy trên máy

Yêu cầu Python 3.10 hoặc 3.11. Đặt file mô hình vào `backend/weights/best.pt`.

python -m venv venv
venv\Scripts\activate          # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --port 8000


Mở `http://localhost:8000` (tài liệu API tự sinh tại `/docs`). **Chạy lệnh `uvicorn` từ thư mục gốc dự án.**
Camera chỉ hoạt động trên `localhost` hoặc HTTPS.

## Kiểm thử

pip install -r requirements-dev.txt
python -m pytest


Các test kiểm tra phần mềm (API, cơ sở dữ liệu, xử lý ảnh, xử lý lỗi) bằng mô hình giả.
Chất lượng thật của mô hình được đánh giá riêng ở mục dưới.

## Mô hình và dữ liệu

- Mô hình: YOLOv8 Segmentation (`best.pt`), huấn luyện tiếp từ trọng số tiền huấn luyện (Transfer Learning) trên Google Colab qua các vòng thử nghiệm (`ecosort_v3` / `v5`, `ecosort_v6_seg`, `ecosort_250_only`, `ecosort_v6_boost`, `ecosort_v6_boost_250x6`).
- Dữ liệu: Gộp bộ dữ liệu phân loại rác nhiều lớp từ Roboflow, dữ liệu sinh học và 250 ảnh bổ sung có gán nhãn/polygon.
- Kết quả trên **tập test** (612 ảnh, 3253 khung) của đợt huấn luyện v3:

| Chỉ số | Giá trị |
|---|---|
| Precision | 0.769 |
| Recall | 0.578 |
| mAP50 | 0.674 |
| mAP50-95 | 0.467 |

- Kết quả sau khi mở rộng/tinh chỉnh dữ liệu: `ecosort_v6_seg` đạt Mask mAP50 = 0.723 trên 657 ảnh `val` của bộ gộp; `ecosort_250_only` đạt Box mAP50 = 0.262 / Mask mAP50 = 0.258; bản `ecosort_v6_boost_250x6` được chốt làm trọng số `best.pt` cho bản triển khai.

## Hạn chế

- Mô hình chỉ có 6 lớp, chưa nhận hộp xốp, pin, bóng đèn.
- Với cảnh phức tạp hoặc có vật thể tương đồng/dính bẩn, mô hình có thể nhầm nhãn hoặc bỏ sót món nhỏ.
- Recall còn hạn chế ở một số bối cảnh thực tế nên có thể bỏ sót vật thể.
- Bản triển khai miễn phí chạy bằng CPU, tốc độ suy luận phụ thuộc tài nguyên máy chủ/máy chạy cục bộ.
- Cơ sở dữ liệu SQLite trên bản trực tuyến miễn phí có thể bị đặt lại khi dịch vụ khởi động lại hoặc redeploy.
- Nội dung hướng dẫn xử lý cần đối chiếu với quy định phân loại rác tại địa phương.

## Triển khai lên Render

1. Tạo Web Service trên Render trỏ tới repository `https://github.com/25023492-ui/ecotrash_app.git` (nhánh `main`), cấu hình build/run phù hợp với dự án (hoặc Docker / Python).
2. Đảm bảo mã nguồn có đầy đủ `backend/` (kèm `weights/best.pt`), `frontend/`, `requirements.txt` và `README.md`.
3. `git add .`, `git commit`, `git push origin main` lên GitHub.
4. Theo dõi quá trình build/deploy trên Render cho tới khi hoạt động, rồi mở `https://ecotrash-app.onrender.com/`.