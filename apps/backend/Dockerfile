# Helpdesk backend - production image (multi-stage)
#
# Build (EKS x86 nodes):
#   docker build --platform linux/amd64 -t helpdesk-backend:local .
# Run (the variables come from the environment, no secret is in the image):
#   docker run --rm -p 8080:8080 --env-file .env helpdesk-backend:local
# Migrations are NOT run at start: run them once, separately:
#   docker run --rm --env-file .env helpdesk-backend:local python manage.py migrate

# uv only copies its binary into the build stage
FROM ghcr.io/astral-sh/uv:0.13.15 AS uv

# ---- 1. build: virtual environment + static files ----
FROM python:3.14.11-slim-trixie AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app

# Dependencies first, in their own layer: it is rebuilt only when the lock file changes
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

COPY . .
# collectstatic needs the settings to load: placeholder values, used only in this step
RUN DJANGO_SECRET_KEY=build-only DB_HOST=unused DB_PORT=5432 DB_NAME=unused \
    DB_USER=unused DB_PASSWORD=unused DJANGO_ALLOWED_HOSTS=unused \
    .venv/bin/python manage.py collectstatic --noinput

# ---- 2. runtime: no uv, no build tools, no cache ----
FROM python:3.14.11-slim-trixie
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080
WORKDIR /app
# The files stay owned by root: the app user can read them but not change them
COPY --from=build /app /app
# Numeric non-root user: Kubernetes runAsNonRoot can verify it
USER 10001:10001
EXPOSE 8080
# Exec form: gunicorn is PID 1 and receives SIGTERM directly
CMD ["gunicorn", "--config", "gunicorn.conf.py", "config.wsgi:application"]
