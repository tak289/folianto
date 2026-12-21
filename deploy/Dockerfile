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
# - Tesseract with German and English language data, for OCR of scans
# - time zone data, for the time zone of scheduled backups
# - pg_dump and pg_restore for backups. They must not be older than the PostgreSQL server, so
#   they come from the PostgreSQL project's own repository (PGDG), in the server's version.
ARG POSTGRES_CLIENT_VERSION=18
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates postgresql-common \
 && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
 && apt-get install -y --no-install-recommends \
      "postgresql-client-${POSTGRES_CLIENT_VERSION}" \
      tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng tzdata \
 && rm -rf /var/lib/apt/lists/*
# The same folders as the native packages: configuration, data and backups. Fixed ids, so that
# the owner of bind-mounted folders stays the same across image versions.
RUN groupadd --system --gid 990 folianto \
 && useradd --system --uid 990 --gid folianto --home-dir /var/lib/folianto \
      --shell /usr/sbin/nologin folianto \
 && install -d -m 0755 /etc/folianto \
 && install -d -m 0750 -o folianto -g folianto /var/lib/folianto /var/backups/folianto
COPY --from=backend /opt/folianto /opt/folianto
COPY --from=frontend /src/frontend/build /usr/share/folianto/static
COPY deploy/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
ENV PATH=/opt/folianto/bin:$PATH \
    FOLIANTO_HOST=0.0.0.0 \
    FOLIANTO_PORT=8000 \
    FOLIANTO_STATIC_DIR=/usr/share/folianto/static \
    FOLIANTO_DATA_DIR=/var/lib/folianto \
    FOLIANTO_BACKUP_DIR=/var/backups/folianto
WORKDIR /var/lib/folianto
VOLUME ["/var/lib/folianto", "/var/backups/folianto"]
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')"]
# Starts as root to prepare the mounted folders, then runs Folianto as the user "folianto".
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["folianto", "serve"]
