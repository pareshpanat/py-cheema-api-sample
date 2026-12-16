FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY app.py ./

RUN pip install --upgrade pip && \
    pip wheel --wheel-dir /wheels .


FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN useradd --create-home --uid 10001 appuser && \
    mkdir -p /app/data && chown appuser:appuser /app/data

# The SQLite databases (orders, audit log, scheduler lock) live in /app/data.
# Mount a volume there to keep them across container restarts.
VOLUME ["/app/data"]

COPY --from=builder /wheels /wheels
RUN pip install /wheels/* && rm -rf /wheels

COPY .env.example ./.env.example

EXPOSE 8000

USER appuser

CMD ["cheema", "run", "cheema_api_sample.main:app", "--host", "0.0.0.0", "--port", "8000"]
