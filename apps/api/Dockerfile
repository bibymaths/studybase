FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /bin/uv

WORKDIR /app

# Install the locked dependencies first, so this layer is cached between code changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra postgres --extra s3 --no-install-project
ENV PATH="/app/.venv/bin:${PATH}"

COPY . .

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
