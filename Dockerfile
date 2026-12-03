FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TORCH_HOME=/opt/torch

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        gosu \
        libgl1 \
        libglib2.0-0 \
        libgomp1 \
        libsm6 \
        libxext6 \
        libxrender1 \
        tesseract-ocr \
        tesseract-ocr-asm \
        tesseract-ocr-eng \
        tesseract-ocr-hin \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install \
        --index-url https://download.pytorch.org/whl/cpu \
        torch==2.4.1 torchvision==0.19.1 \
    && python -m pip install -r requirements.txt

RUN python -c "from torchvision.models.detection import FasterRCNN_MobileNet_V3_Large_320_FPN_Weights; FasterRCNN_MobileNet_V3_Large_320_FPN_Weights.DEFAULT.get_state_dict(progress=True, check_hash=True)"

COPY . .
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /var/data \
    && chown app:app /var/data \
    && chmod 755 /usr/local/bin/docker-entrypoint

ENTRYPOINT ["/usr/local/bin/docker-entrypoint"]
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
