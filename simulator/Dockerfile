# syntax=docker/dockerfile:1

FROM python:3.12-slim AS build
WORKDIR /build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt .
RUN pip install --prefix=/install -r requirements.txt

# Clean production image: prod deps only, non-root, no pytest, no tests.
FROM python:3.12-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=build /install /usr/local
RUN useradd --create-home --uid 10001 appuser
WORKDIR /app
COPY src ./src
USER appuser
CMD ["python", "-m", "src.main"]

# Test image: production runtime + dev deps + tests. Selected via `target: test`.
FROM runtime AS test
USER root
ENV PYTHONPATH=/app
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY pytest.ini ./
COPY tests ./tests
CMD ["pytest", "-q"]
