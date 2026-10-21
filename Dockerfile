# Copyright (c) 2026 Jan Van Herck
# GitHub: https://github.com/jvherck

# Multi-stage build for optimal image size
FROM python:3.14-slim AS builder

# Set working directory
WORKDIR /app

# Install system dependencies (only needed when a dependency has no pre-built wheel)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies into a virtual environment that is copied to the final image
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Production stage
FROM python:3.14-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PATH=/opt/venv/bin:$PATH \
    HEALTHCHECK_FILE=/tmp/bot-healthy

# Create non-root user
RUN useradd -m -u 1000 botuser && \
    mkdir -p /app/logs /app/data && \
    chown -R botuser:botuser /app

# Set working directory
WORKDIR /app

# Copy Python dependencies from builder
COPY --from=builder /opt/venv /opt/venv

# Copy application code
COPY --chown=botuser:botuser bot/ ./bot/
COPY --chown=botuser:botuser migrations/ ./migrations/
COPY --chown=botuser:botuser main.py alembic.ini pyproject.toml ./

# Switch to non-root user
USER botuser

# Health check: the bot touches HEALTHCHECK_FILE every 30 seconds while it's connected to Discord
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import os, sys, time; f = os.environ['HEALTHCHECK_FILE']; sys.exit(0 if os.path.exists(f) and time.time() - os.path.getmtime(f) < 90 else 1)"

# Run the bot
CMD ["python", "main.py"]
