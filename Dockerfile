FROM python:3.12-slim

# Links the GHCR package to its source repo and documents the image.
LABEL org.opencontainers.image.source="https://github.com/jimmyb25/DS2022-Data-Project-1" \
      org.opencontainers.image.description="Palmer Penguins ETL pipeline (DS2022 Data Project 1)" \
      org.opencontainers.image.licenses="MIT"

# Pinned uv binary so dependency installs are reproducible.
COPY --from=ghcr.io/astral-sh/uv:0.12.15 /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# Install locked dependencies first so this layer is cached when only code changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

COPY src ./src
COPY data ./data
COPY tests ./tests
RUN uv sync --locked

ENV PATH="/app/.venv/bin:$PATH"

# Default: run the full pipeline on the bundled data. Mount /app/output to keep results.
CMD ["penguin-etl", "--input", "data/penguins.csv", "--output-dir", "output"]
