FROM python:3.12-slim

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy workspace definition first (layer cache)
COPY pyproject.toml uv.lock* ./
COPY packages/ packages/

# Install all workspace dependencies
RUN uv sync --no-dev

# Copy entrypoint
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
