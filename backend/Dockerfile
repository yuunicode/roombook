FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

# 이미지에 앱 버전을 넣는다(app-release.json의 currentVersion). 프런트 버전과 다르면 브라우저가 새로고침된다.
ARG APP_VERSION=0.0.0
ENV ROOMBOOK_VERSION=${APP_VERSION}

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.8.22 /uv /uvx /bin/

COPY pyproject.toml uv.lock alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts
COPY docker-entrypoint.sh ./docker-entrypoint.sh

RUN uv sync --frozen --no-dev \
    && chmod +x /app/docker-entrypoint.sh

EXPOSE 9191

CMD ["./docker-entrypoint.sh"]
