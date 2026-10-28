FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.lock ./requirements.lock
RUN pip install --no-cache-dir -r requirements.lock \
    && groupadd --gid 10001 nexora \
    && useradd --uid 10001 --gid nexora --create-home nexora \
    && mkdir -m 700 /app/.local \
    && chown nexora:nexora /app/.local
COPY --chown=nexora:nexora app ./app
COPY --chown=nexora:nexora frontend ./frontend
COPY --chown=nexora:nexora migrations ./migrations
COPY --chown=nexora:nexora alembic.ini ./alembic.ini
USER nexora
# Railway supplies PORT. No reload, migration, seed or embedded secret at startup.
CMD ["python", "-m", "app.runtime", "web"]
