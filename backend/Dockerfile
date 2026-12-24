FROM python:3.12-slim AS api
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/srv PIP_NO_CACHE_DIR=1 STORAGE_DIR=/data/storage
COPY pyproject.toml ./
RUN mkdir app && touch app/__init__.py && pip install . && rm -rf app build *.egg-info
COPY . .
RUN useradd --create-home --uid 10001 sos && mkdir -p /data/storage /data/models && chown -R sos /data
USER sos
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM api AS worker
USER root
# PaddleOCR이 쓰는 OpenCV와 OpenMP
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/*
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install ".[worker]"
ENV HF_HOME=/data/models/huggingface PADDLE_PDX_CACHE_HOME=/data/models/paddle
USER sos
CMD ["python", "-m", "app.worker"]
