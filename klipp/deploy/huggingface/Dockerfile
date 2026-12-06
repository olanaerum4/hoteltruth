# Snipt på Hugging Face Spaces (gratis CPU): alt i én container.
# Redis og SQLite kjører inne i containeren, og lagringen er midlertidig.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    FACE_MODEL_PATH=/data/models/blaze_face_short_range.tflite \
    EMOJI_FONT_PATH=/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core fonts-noto-color-emoji fontconfig ca-certificates \
    libegl1 libgles2 redis-server \
 && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra whisper

COPY . .
# Spaces kjører containeren som bruker 1000.
RUN useradd --create-home --uid 1000 klipp && mkdir -p /data && chown -R klipp /data /app
USER klipp

EXPOSE 7860
CMD ["bash", "scripts/space-start.sh"]
