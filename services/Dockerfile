# One image for all five services. The command decides which one runs.
FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
# The libraries change less often than our code, so Docker can keep this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

FROM python:3.13-slim
RUN useradd --uid 10001 --no-create-home watchpost
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY migrations migrations
COPY watchpost watchpost
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001
EXPOSE 8000 9000
CMD ["uvicorn", "watchpost.console:app", "--host", "0.0.0.0", "--port", "8000"]
