# syntax=docker/dockerfile:1
# Build context: the repository root, e.g. `docker build -f deploy/Dockerfile .`

# --- Stage 1: build the static frontend -------------------------------------
FROM docker.io/library/node:26-alpine AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- Stage 2: install the backend into a virtual environment ----------------
FROM docker.io/library/python:3.13-slim AS backend
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/folianto
WORKDIR /src/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/ ./
RUN uv sync --locked --no-dev --no-editable

# --- Stage 3: runtime --------------------------------------------------------
FROM docker.io/library/python:3.13-slim
# Tesseract with German and English language data, for OCR of scans
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/*
RUN useradd --system --home-dir /var/lib/folianto --create-home folianto
COPY --from=backend /opt/folianto /opt/folianto
COPY --from=frontend /src/frontend/build /usr/share/folianto/static
ENV PATH=/opt/folianto/bin:$PATH \
    FOLIANTO_HOST=0.0.0.0 \
    FOLIANTO_PORT=8000 \
    FOLIANTO_STATIC_DIR=/usr/share/folianto/static
USER folianto
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')"]
CMD ["folianto", "serve"]
