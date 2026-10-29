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
# Default Railway command; Render overrides with app.runtime render-web, which
# validates production/TLS, migrates under a DB lock and bootstraps once.
# Both use PORT, no reload, and no embedded credentials or local data.
CMD ["python", "-m", "app.runtime", "web"]
