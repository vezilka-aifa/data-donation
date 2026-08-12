# syntax=docker/dockerfile:1.6
#
# Multi-stage (#206):
# - builder stage installs the C toolchain + dev headers, runs `pip wheel` to
#   prebuild any source-only deps into /wheels;
# - runtime stage starts clean, copies the wheels, pip-installs them, and
#   carries only the system libraries actually needed at runtime (tesseract +
#   fonts; psycopg2-binary, lxml, Pillow, pymupdf, cryptography ship manylinux
#   wheels that bundle their own native libs, so no -dev / runtime-lib
#   equivalents are needed on the runtime image).
#
# Patch + digest pinned for reproducibility & supply-chain integrity (#207).
ARG PYTHON_IMAGE=python:3.12.13-slim@sha256:090ba77e2958f6af52a5341f788b50b032dd4ca28377d2893dcf1ecbdfdfe203

# ---- builder ---------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS builder
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        libxml2-dev \
        libxslt1-dev \
        libfreetype6-dev \
        libjpeg62-turbo-dev \
        zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements.lock /build/
RUN pip install --upgrade pip \
    && pip wheel --wheel-dir /wheels -r /build/requirements.lock \
    && pip wheel --wheel-dir /wheels gunicorn

# ---- runtime ---------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata

WORKDIR /app

# Runtime apt deps only - no compiler, no -dev headers. Tesseract + its
# script packs + fonts are required by the OCR pipeline. curl is kept for
# in-container debugging.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        fonts-dejavu-core \
        fonts-noto-core \
        tesseract-ocr \
        tesseract-ocr-mkd \
        tesseract-ocr-script-latn \
        tesseract-ocr-script-cyrl \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps from the wheels prebuilt in the builder stage.
COPY --from=builder /wheels /wheels
RUN pip install --upgrade pip \
    && pip install --no-cache-dir /wheels/*.whl \
    && rm -rf /wheels

# Drop privileges before the ENTRYPOINT. uid 1001 matches the host owner of
# ./data/media and ./data/static (the bind-mount targets in the root
# docker-compose.yml), so the container can read/write them without an
# explicit host chown. Override with --build-arg APP_UID=<n> if a different
# host uid owns the bind mounts.
ARG APP_UID=1001
ARG APP_GID=1001
RUN groupadd --system --gid ${APP_GID} app \
    && useradd --system --uid ${APP_UID} --gid ${APP_GID} \
               --home-dir /app --shell /usr/sbin/nologin app

COPY --chown=app:app . /app/
COPY --chown=app:app docker-entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh \
    && mkdir -p /app/staticfiles /app/media \
    && chown -R app:app /app

USER app

EXPOSE 8000
# #198 - give compose a real liveness signal instead of `service_started`.
# start-period 30s covers the entrypoint's wait-for-postgres + migrate +
# collectstatic on first boot. After the warm-up, a single failed probe
# wouldn't trip retries - we want 3 misses before declaring unhealthy.
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health/ || exit 1
ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "vezilka_data_donations.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "9", \
     "--preload", \
     "--timeout", "120", \
     "--max-requests", "250", \
     "--max-requests-jitter", "50", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
