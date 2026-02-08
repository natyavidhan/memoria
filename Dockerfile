# --- Build stage ---
FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# --- Runtime stage ---
FROM python:3.12-slim

# Runtime dependencies for PyMuPDF
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages
COPY --from=builder /install /usr/local

# App code
WORKDIR /app
COPY . .

# Cache directory for HuggingFace models
RUN mkdir -p /app/.cache
ENV HF_HOME=/app/.cache
ENV HF_HUB_DISABLE_SYMLINKS_WARNING=1

# Non-root user
RUN adduser --disabled-password --no-create-home appuser \
    && chown -R appuser:appuser /app/.cache
USER appuser

EXPOSE 8000

# Gunicorn with generous timeout for PDF processing + model loading
CMD ["gunicorn", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "1", \
     "--threads", "4", \
     "--timeout", "300", \
     "--access-logfile", "-", \
     "run:app"]
