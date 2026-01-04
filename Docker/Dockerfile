# Development Dockerfile for local testing (docker-compose friendly)
# This is the default Dockerfile for `docker build . -t careflow:latest`

FROM python:3.11-slim

WORKDIR /app

# Install build, runtime, and utility dependencies in one layer
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Security: Create non-root user
RUN useradd -m -u 1000 careflow && chown -R careflow:careflow /app

# Install uv for faster dependency resolution
RUN pip install uv

# Copy requirements and install Python dependencies with uv
COPY requirements.txt .
RUN uv pip install --system --no-cache-dir -r requirements.txt

# Copy application code
COPY --chown=careflow:careflow . .

# Set environment variables (can be overridden with -e or .env)
ENV PATH=/home/careflow/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LOG_LEVEL=INFO

# Switch to non-root user
USER careflow

# Health check (optional - comment out if testing without health endpoint)
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8001/health || exit 1

# Expose port
EXPOSE 8001

# Run FastAPI with Uvicorn (1 worker for dev, use multiple for prod)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001", "--reload"]
