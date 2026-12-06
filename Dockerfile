# EcoSort - triển khai lên Hugging Face Spaces (Docker, CPU Basic)
FROM python:3.11-slim

# Thư viện hệ thống mà OpenCV (do ultralytics cài) cần
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces chạy bằng người dùng UID 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1
WORKDIR $HOME/app

# Cài PyTorch bản CPU trước để image nhẹ hơn nhiều so với bản GPU
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user backend ./backend
COPY --chown=user frontend ./frontend

# Thư mục ứng dụng không ghi được, nên đặt cơ sở dữ liệu SQLite ở /tmp.
# Lưu ý: /tmp bị xóa khi Space khởi động lại (gói miễn phí không có ổ đĩa bền vững).
ENV ECOSORT_DB_PATH=/tmp/ecosort.db

EXPOSE 7860
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "7860"]
