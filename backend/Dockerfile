FROM python:3.12-slim AS runtime

WORKDIR /app
ARG GIT_SHA=
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    GIT_SHA=${GIT_SHA} \
    UPLOAD_DIR=/data/uploads

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin sentinel

COPY pyproject.toml ./
COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic
RUN python -m pip install --upgrade "pip>=26.2" \
    && pip install --no-cache-dir . \
    && pip uninstall -y orjson \
    && mkdir -p /data/uploads \
    && chown -R sentinel:sentinel /app /data/uploads

COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod 755 /docker-entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM runtime AS dev

USER root
# ENTRYPOINT [] drops the runtime CMD. Restore the API process for this stage.
ENTRYPOINT []
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
COPY tests ./tests
COPY scenarios ./scenarios
RUN pip install --no-cache-dir ".[dev]" \
    && pip uninstall -y orjson

FROM runtime
