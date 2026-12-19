FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy pyproject.toml and install third-party dependencies first for Docker layer caching
COPY pyproject.toml ./
RUN mkdir -p app && touch app/__init__.py && \
    pip install --upgrade pip && \
    pip install hatchling editables && \
    pip install -e ".[dev]"

# Copy application source code
COPY . .

# Install the application package without reinstalling dependencies
RUN pip install --no-deps -e .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
