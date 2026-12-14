FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

# Cài thư viện trước để Docker cache được lớp này khi chỉ sửa mã nguồn.
COPY requirements.txt .
RUN pip install -r requirements.txt

# data/ bắt buộc có trong image: classifier tự huấn luyện từ data/prompts_eval.csv
# khi khởi động, và RAG đọc tài liệu trong data/docs/.
COPY app ./app
COPY ui ./ui
COPY data ./data

# Không chạy bằng root. Khóa mã hóa KHÔNG nằm trong image: truyền lúc chạy qua biến môi trường.
RUN useradd -m appuser && mkdir -p /app/logs && chown -R appuser /app
USER appuser

EXPOSE 8000 8501
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
