# syntax=docker/dockerfile:1

# builder: install runtime-only deps (above the dev sentinel) into a venv.
FROM python:3.12-slim AS builder
WORKDIR /build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt .
RUN sed '/--- dev only/q' requirements.txt > requirements.runtime.txt \
    && python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.runtime.txt

# runtime: clean non-root image, no dev deps.
FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
COPY --from=builder /opt/venv /opt/venv
COPY app ./app
RUN useradd --system --uid 10001 appuser
USER appuser
EXPOSE 8001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]

# test: layers dev deps + tests on runtime (SCORING_BUILD_TARGET=test).
FROM runtime AS test
USER root
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY tests ./tests
USER appuser
CMD ["pytest", "-q"]
