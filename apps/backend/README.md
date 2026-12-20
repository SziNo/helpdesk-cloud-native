# Helpdesk backend

The REST API of the helpdesk / support ticket app: **Python 3.14, Django 5.2 LTS, Django REST
Framework, PostgreSQL**, JWT auth with `djangorestframework-simplejwt`, served by **gunicorn** on
port **8080**.

This folder is self-contained: it can be copied as it is into `apps/backend/` of a repository made
from the EKS platform template.

## Contents

- [Structure](#structure)
- [Run it locally](#run-it-locally)
- [Environment variables](#environment-variables)
- [Endpoints](#endpoints)
- [Data model](#data-model)
- [Tests](#tests)
- [Production behaviour](#production-behaviour)
- [Admin](#admin)
- [Versions](#versions)

## Structure

```text
apps/backend/
├── pyproject.toml, uv.lock   dependencies (managed by uv), ruff and pytest settings
├── manage.py                 Django's command line (migrate, createsuperuser, runserver,
│                             ensure_superuser: accounts/management/commands/)
├── gunicorn.conf.py          production server settings
├── Dockerfile, .dockerignore
├── config/                   settings.py, settings_test.py, urls.py, wsgi.py,
│                             env.py (reading the environment), db_guard.py (test safety)
├── core/                     health checks, request log, client IP, JSON logging,
│                             the JSON error handler
├── accounts/                 the User model (login with e-mail), register / login / me, admin
├── tickets/                  Ticket and Note: models, serializers, views, admin, migrations
└── tests/                    pytest tests (real PostgreSQL)
```

## Run it locally

You need [uv](https://docs.astral.sh/uv/) (it installs the right Python by itself) and Docker for
PostgreSQL.

```bash
# 1. PostgreSQL (the version must match RDS, see "Versions")
docker run -d --name helpdesk-db -p 5432:5432 \
  -e POSTGRES_DB=helpdesk -e POSTGRES_USER=helpdesk -e POSTGRES_PASSWORD=helpdesk \
  postgres:18.7-trixie

# 2. Configuration
cp .env.example .env           # fill in DJANGO_SECRET_KEY and DB_PASSWORD (helpdesk)

# 3. Dependencies, migrations, a staff user, the development server
uv sync
uv run --env-file .env manage.py migrate
uv run --env-file .env manage.py createsuperuser
uv run --env-file .env manage.py runserver 8080    # http://localhost:8080/api/...
```

Add `DJANGO_DEBUG=true` to `.env` for detailed error pages while developing.

The frontend's dev server (`npm run dev` in `apps/frontend`) forwards `/api` to port 8080.

### With Docker (the production image)

```bash
docker build --platform linux/amd64 -t helpdesk-backend:local .
# Migrations are a separate step, never part of the start (see below)
docker run --rm --env-file .env -e DB_HOST=host.docker.internal helpdesk-backend:local \
  python manage.py migrate
docker run --rm -p 8080:8080 --env-file .env -e DB_HOST=host.docker.internal helpdesk-backend:local
```

The whole stack (PostgreSQL, migrations, backend, a CloudFront-like gateway) runs with docker
compose from the project root: see the root `README.md`.

## Environment variables

All configuration comes from environment variables. A missing required variable stops the process
at start with a clear message and exit code 1 (on Kubernetes the pod log shows it at once).

| Name                          | Required | Default                          | Description                                                                                                                                                     |
| ----------------------------- | -------- | -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `DJANGO_SECRET_KEY`           | **yes**  | -                                | Signs the JWT tokens and the admin session. Secret. Changing it logs everybody out.                                                                             |
| `DB_HOST`                     | **yes**  | -                                | PostgreSQL host                                                                                                                                                 |
| `DB_PORT`                     | **yes**  | -                                | PostgreSQL port                                                                                                                                                 |
| `DB_NAME`                     | **yes**  | -                                | Database name                                                                                                                                                   |
| `DB_USER`                     | **yes**  | -                                | Database user                                                                                                                                                   |
| `DB_PASSWORD`                 | **yes**  | -                                | Database password. Secret. In AWS the `DB_*` values come from the RDS-managed secret, so they are separate variables, not one URL.                             |
| `DJANGO_ALLOWED_HOSTS`        | **yes**  | -                                | Comma-separated host names the backend answers to (the `Host` header CloudFront sends to the origin)                                                          |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | no       | empty                            | Comma-separated origins allowed to POST the admin login form, e.g. `https://helpdesk.example.com`. Needed behind CloudFront (see "Behind proxies").            |
| `DJANGO_DEBUG`                | no       | `false`                          | `true` shows error details. Never in production.                                                                                                               |
| `PORT`                        | no       | `8080`                           | Port of gunicorn                                                                                                                                                |
| `TRUSTED_PROXY_CIDRS`         | no       | private and loopback ranges      | Proxies whose `X-Forwarded-For` entry is believed (see "Behind proxies")                                                                                        |
| `WEB_CONCURRENCY`             | no       | `2`                              | Gunicorn worker processes. Match it to the pod's CPU request.                                                                                                  |
| `GUNICORN_THREADS`            | no       | `4`                              | Threads per worker                                                                                                                                              |

`.env` is git-ignored and docker-ignored; only `.env.example` (no real values) is committed.

## Endpoints

All API paths work with and without a trailing slash (`/api/tickets` and `/api/tickets/`), and
nothing is ever redirected (`APPEND_SLASH = False`, every route ends in `/?$`). A redirect would
lose the body of a POST.

| Method | Path                       | Auth   | Body                                        | Answer                                          | Status codes                                   |
| ------ | -------------------------- | ------ | ------------------------------------------- | ----------------------------------------------- | ---------------------------------------------- |
| POST   | `/api/users`               | -      | `{name, email, password}`                   | `{id, name, email, token}`                      | 201, 400                                       |
| POST   | `/api/users/login`         | -      | `{email, password}`                         | `{id, name, email, token}`                      | 200, 401 `Invalid credentials`                 |
| GET    | `/api/users/me`            | Bearer | -                                           | `{id, email, name}`                             | 200, 401                                       |
| GET    | `/api/tickets`             | Bearer | -                                           | `Ticket[]`, oldest first                        | 200, 401                                       |
| POST   | `/api/tickets`             | Bearer | `{product, description}`                    | `Ticket` (status is always `new`)               | 201, 400, 401                                  |
| GET    | `/api/tickets/<id>`        | Bearer | -                                           | `Ticket`                                        | 200, 401, 404                                  |
| PUT    | `/api/tickets/<id>`        | Bearer | any of `{product, description, status}`     | `Ticket`                                        | 200, 400, 401, 404                             |
| DELETE | `/api/tickets/<id>`        | Bearer | -                                           | `{success: true}`                               | 200, 401, 404                                  |
| GET    | `/api/tickets/<id>/notes`  | Bearer | -                                           | `Note[]`, oldest first                          | 200, 401, 404                                  |
| POST   | `/api/tickets/<id>/notes`  | Bearer | `{text}`                                    | `Note`                                          | 201, 400, 401, 404                             |
| any    | any other `/api/...`       | -      | -                                           | `{message: "Not found - <path>"}`               | 404                                            |
| GET    | `/api/admin/`              | session| -                                           | Django admin (staff only)                       |                                                |
| GET    | `/api/static/...`          | -      | -                                           | the admin's static files (WhiteNoise)           |                                                |
| GET    | `/healthz`                 | -      | -                                           | `{status: "ok"}`                                | 200 while the process runs                     |
| GET    | `/readyz`                  | -      | -                                           | `{status: "ready"}` / `{status: "not ready", reason: "database"}` | 200 / 503 (`SELECT 1` fails) |

- `Ticket`: `{id, user, product, description, status, createdAt, updatedAt}`. `product` is one of
  `iPhone`, `Macbook Pro`, `Macbook Air`, `iMac`, `iPad`; `status` is `new`, `open` or `closed`.
- `Note`: `{id, user, ticket, text, isStaff, createdAt, updatedAt}`.
- Every `id` is a UUID string. The JSON keeps the camelCase names of the old API (`createdAt`,
  `isStaff`); the database columns are snake_case.
- **Another user's ticket (or its notes) answers 404**, exactly like a missing one: the answer does
  not reveal that the ticket exists.
- `PUT` changes only `product`, `description` and `status`, with validation. Any other field in the
  body (`user`, `id`, ...) is ignored.
- The token is sent as `Authorization: Bearer <token>`. It is valid for 30 days; there is no refresh
  flow.

### Errors

Every error is JSON with one field: `{"message": "..."}`. The frontend shows
`error.response.data.message` in a toast. A custom DRF exception handler (`core/exceptions.py`)
turns DRF's `{"detail": ...}` and field error dicts into this one message, and Django's 400 / 404 /
500 handlers answer JSON too.

| Situation                                                | Status | Message                                               |
| -------------------------------------------------------- | ------ | ----------------------------------------------------- |
| missing register field                                   | 400    | `Please include all fields`                           |
| e-mail already registered (in any letter case)           | 400    | `User already exists`                                 |
| invalid e-mail / weak password                           | 400    | Django's validator messages, e.g. `This password is too common.` |
| missing ticket field / invalid product or status        | 400    | `Please add a product and description`, `Please select a valid product`, ... |
| note without text                                        | 400    | `Please add some text`                                |
| malformed JSON                                           | 400    | `Malformed JSON request body`                         |
| wrong e-mail or password                                 | 401    | `Invalid credentials`                                 |
| missing / invalid / expired token, deleted or inactive user | 401 | `Not authorized`                                     |
| missing ticket, or another user's ticket                 | 404    | `Ticket not found`                                    |
| unknown `/api/...` path                                  | 404    | `Not found - /api/...`                                |
| unexpected error                                         | 500    | `Internal server error` (details only in the log; with `DJANGO_DEBUG=true` the real message) |

**Passwords** must pass Django's validators: at least 8 characters, not too similar to the name or
e-mail, not a common password, not only digits. **E-mail addresses** are stored and compared in
lower case.

## Data model

PostgreSQL tables (created by the migrations):

| Table               | Columns                                                                                                         | Constraints and indexes                                                                                       |
| ------------------- | --------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| `accounts_user`     | `id uuid`, `email varchar(254)`, `name varchar(255)`, `password`, `is_staff`, `is_superuser`, `is_active`, `last_login`, `created_at`, `updated_at` | `email` UNIQUE (always lower case)                                         |
| `tickets_ticket`    | `id uuid`, `user_id uuid`, `product varchar(20)`, `description text`, `status varchar(10)`, `created_at`, `updated_at` | FK `user_id` ON DELETE CASCADE; CHECK product / status values; CHECK description not blank; index `(user_id, created_at)` |
| `tickets_note`      | `id uuid`, `ticket_id uuid`, `user_id uuid`, `text text`, `is_staff bool`, `created_at`, `updated_at`           | FK `ticket_id` CASCADE; FK `user_id` RESTRICT; CHECK text not blank; index `(ticket_id, created_at)`        |

Plus Django's own tables (groups, permissions, sessions, admin log, migrations).

- **UUIDv7 primary keys** (Python 3.14's `uuid.uuid7`): opaque like the old MongoDB ids, they do
  not reveal how many tickets exist, and they grow in time order, so the index stays compact.
- **Deleting a customer** deletes their tickets, and through the tickets their notes (CASCADE).
- **`tickets_note.user_id` is RESTRICT**: a staff user who wrote notes on other people's tickets
  cannot be deleted. **Staff users are never deleted, they are deactivated** (`is_active = False`
  in the admin): they cannot log in any more, their tokens stop working, and their notes stay with
  their name. That is why RESTRICT causes no trouble in practice.
- The old `staffId` field of the MongoDB note is gone: it was never written or read. The author of
  a note is `user`; a note written by staff in the admin has `is_staff = true`.

## Tests

```bash
# A throw-away PostgreSQL on another port (so it does not clash with the dev database)
docker run -d --rm --name helpdesk-test-db -p 5433:5432 \
  -e POSTGRES_USER=helpdesk -e POSTGRES_PASSWORD=helpdesk postgres:18.7-trixie

uv sync
uv run ruff check .
uv run ruff format --check .
TEST_DATABASE_URL=postgresql://helpdesk:helpdesk@localhost:5433/helpdesk_test uv run pytest

docker stop helpdesk-test-db       # --rm deletes the container too
```

`uv run pytest` runs everything once; its exit code is the result, so CI can use it as it is. In
CI, the database is a `postgres:18.7-trixie` service container (host `localhost` or `postgres`).

**127 tests** (pytest + pytest-django + DRF's `APIClient`, against a real PostgreSQL):

| File                | What                                                                                                                           |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `test_db_guard.py`  | the protection against the wrong database                                                                                      |
| `test_health.py`    | `/healthz`, `/readyz` with and without the database, probes with the pod IP as host                                            |
| `test_users.py`     | register, login, `/me`, lower-case e-mail, password rules, inactive user, expired token, 30-day lifetime                      |
| `test_tickets.py`   | ticket CRUD, validation, only own tickets, 404 for another user's ticket                                                       |
| `test_notes.py`     | notes, validation, 404 for another user's ticket                                                                               |
| `test_regression.py`| the old bugs 1-5 (see the root README)                                                                                         |
| `test_api_errors.py`| JSON 404 for unknown paths, malformed JSON, 405, trailing slash with and without, no redirect                                 |
| `test_infra.py`     | client IP from `X-Forwarded-For`, JSON log lines, the request log, the start-up env check (exit code 1), gunicorn's control socket is off |
| `test_admin.py`     | admin login page, lists with filters and search, staff notes from the admin, RESTRICT on staff users                          |

**Independent of order and time zone.** `pytest-randomly` runs the tests in a new random order
every time; every test runs in a transaction that is rolled back; `USE_TZ = True` with UTC. Checked
with `TZ=Pacific/Auckland` too.

### Protection against the wrong database

pytest-django **creates and, at the end, drops** the test database. If the tests pointed at a
development, shared or production server, a test run could destroy data. So the tests only run
when the database is clearly a local test database:

- it comes **only** from `TEST_DATABASE_URL` (the `DB_*` values of `.env` are overwritten in
  `config/settings_test.py`, so the tests can never use them);
- the scheme is `postgres://` or `postgresql://`;
- every host is `localhost`, `127.0.0.1` or `postgres` (docker / CI service container);
- the database name contains `test` (e.g. `helpdesk_test`).

pytest-django would normally create a database called `test_<name>`. Here its test name is set to
exactly the checked name, so the database that is created and dropped is the one the guard
approved.

Otherwise the run stops with a clear message and a non-zero exit code **before any database
connection**. The check runs twice: when `config.settings_test` is imported, and again in
`tests/conftest.py` on the final settings (this also catches a `--ds` override). Its own tests are
in `tests/test_db_guard.py`.

The test settings also use a fast password hasher and a random `DJANGO_SECRET_KEY` per run, so the
tests need no `.env`.

## Production behaviour

### Migrations are never run at container start

The image starts gunicorn only. Migrations are a separate command:

```bash
python manage.py migrate --noinput
```

Why: with several pods starting at the same time, every pod would try to migrate at once; a failed
migration would put every pod into a crash loop; and a rollout should not change the schema by
surprise. So the schema change is its own, visible step:

- **locally:** the one-off `migrate` service of docker compose; the backend starts only after it
  completed successfully;
- **on Kubernetes:** a `Job` with the same image and this command, run before the new Deployment
  is rolled out (a later step in the project repository).

### Gunicorn and graceful shutdown

- `gunicorn.conf.py`: port `$PORT` (8080), `WEB_CONCURRENCY` workers (default 2) with
  `GUNICORN_THREADS` threads (default 4). The worker count is not computed from the CPU count,
  because inside a container that shows the node's CPUs, not the pod's limit.
- On **SIGTERM** (Kubernetes stops the pod) gunicorn stops accepting connections, lets the running
  requests finish, then exits. `graceful_timeout = 20` seconds, below Kubernetes' default 30
  seconds, so a stuck request cannot turn into a SIGKILL. The `CMD` is in exec form, so gunicorn is
  PID 1 and gets the signal directly.
- **The control socket is off** (`control_socket_disable = True`). Gunicorn 25.1+ opens a Unix
  socket for `gunicornc` (worker status, changing the worker count, reload) by default at
  `$HOME/.gunicorn/gunicorn.ctl`. It is disabled rather than moved to a writable place (e.g.
  `/tmp`), because nothing uses it: Kubernetes manages the pod (scaling is the replica count, a
  reload is a rollout, a stop is SIGTERM), and changing the workers at runtime would drift from the
  declared configuration and be lost at the next restart. It also means one thread and one socket
  less, and nothing needs a writable path if the pod later gets `readOnlyRootFilesystem`. Before,
  user `10001` (whose home is `/`) could not create `/.gunicorn`, so every start logged
  `Control server error: [Errno 13] Permission denied: '/.gunicorn'` at `error` level.

### Health checks

`/healthz` (liveness) and `/readyz` (readiness) are answered by the first middleware, before
Django checks the `Host` header: the kubelet calls the pod IP, which is not in
`DJANGO_ALLOWED_HOSTS`. They are not under `/api`, so they are not reachable through CloudFront,
and they are not written to the request log (the probes call them often).

### Logging

One JSON object per line; `info` and `warning` go to stdout, `error` to stderr. Every request gets
one line (`method`, `path`, `status`, `durationMs`, `ip`), except the health checks. Unexpected
errors are logged with the stack trace. Gunicorn's own messages use the same format; its access
log is off, because the Django middleware writes a better one (with the real client IP).

```json
{"time": "2026-12-13T17:52:03.200108+00:00", "level": "info", "logger": "helpdesk.request", "message": "request", "method": "GET", "path": "/api/tickets", "status": 200, "durationMs": 16.8, "ip": "198.51.100.23"}
```

### Behind proxies (CloudFront → NLB → Envoy → pod)

**Client IP.** Every proxy appends the address it received the request from to
`X-Forwarded-For`. A client can write anything at the start of that header, so `core/client_ip.py`
walks it from the right, and only while the current hop is in `TRUSTED_PROXY_CIDRS`. The first
untrusted address is the client. The default trusts only the private and loopback ranges (the
VPC, the docker network), like the old app's `trust proxy` setting.

**`SECURE_PROXY_SSL_HEADER` is deliberately not set.** The viewer talks HTTPS to CloudFront, but the
Envoy Gateway listens on HTTP and sets `X-Forwarded-Proto: http`. So the header cannot tell the
real scheme. Other headers (e.g. `CloudFront-Forwarded-Proto`) could be faked by calling the public
NLB directly. Django therefore sees every request as HTTP, and these settings cover the rest:

- `DJANGO_CSRF_TRUSTED_ORIGINS=https://<your domain>`: the admin login form is posted from
  `https://`, and Django compares the `Origin` header with this list.
- `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` are on when `DJANGO_DEBUG` is off: browsers send
  the cookies only over HTTPS (and on `http://localhost`).
- HTTPS redirect and HSTS belong to CloudFront (viewer protocol policy, response headers policy).
  That is why the checks `security.W004` and `security.W008` are silenced; `manage.py check
  --deploy` reports no other issue.

### Docker image

Multi-stage `Dockerfile`:

- **build stage:** `python:3.14.11-slim-trixie` plus the `uv` binary. The dependencies are installed
  from `uv.lock` in their own cached layer (`uv sync --frozen --no-dev`). `collectstatic` runs at
  build time (placeholder settings values, used only for this step).
- **runtime stage:** the same slim base, only the virtual environment, the code and the collected
  static files. No uv, no compiler (`psycopg[binary]` brings its own libpq). Numeric non-root user
  `10001:10001`, exec-form `CMD`.

```bash
docker build --platform linux/amd64 -t helpdesk-backend:local .
```

## Admin

Django admin at **`/api/admin/`**, for staff users (`is_staff`). Its static files are served by
WhiteNoise at `/api/static/`, so the CloudFront rule `/api/*` reaches them too.

- **Users:** search by e-mail and name, filter by staff / active. Create the first one with
  `python manage.py createsuperuser` (locally: `docker compose exec backend python manage.py
  createsuperuser`). On AWS the migration Job does it before every rollout with
  `python manage.py ensure_superuser`: it reads `DJANGO_SUPERUSER_EMAIL`, `DJANGO_SUPERUSER_NAME`,
  `DJANGO_SUPERUSER_PASSWORD`, creates the user if it is missing and changes nothing if it exists
  (`createsuperuser --noinput` would fail from the second deploy on).
- **Tickets:** list filter by status and product, search by description, id or the customer's
  e-mail; the notes are shown below the ticket, and a staff user can add an answer there.
- **Notes:** filter by staff / customer, search by text.
- A note added in the admin gets the logged-in staff user and `is_staff = true`; the customer sees
  it as "Note from Staff".
- **Remove a staff user by unticking "Active", not by deleting** (see "Data model").

## Versions

Pinned in `pyproject.toml` / `uv.lock` and in the `Dockerfile`:

| Package                         | Version                                                     |
| ------------------------------- | ----------------------------------------------------------- |
| Python                          | 3.14.11 (`python:3.14.11-slim-trixie`)                      |
| Django                          | 5.2.20 (LTS, supported until April 2028)                   |
| djangorestframework             | 3.18.3                                                      |
| djangorestframework-simplejwt   | 5.5.1                                                       |
| psycopg (binary)                | 3.3.10                                                      |
| gunicorn                        | 27.0.1                                                      |
| whitenoise                      | 6.12.0                                                      |
| pytest / pytest-django / pytest-randomly | 9.2.0 / 4.14.0 / 5.1.0                             |
| ruff                            | 0.17.7                                                      |
| uv                              | 0.13.15 (`ghcr.io/astral-sh/uv:0.13.15` in the Dockerfile)  |
| PostgreSQL (tests, compose)     | 18.7 (`postgres:18.7-trixie`), must match the RDS engine    |

Why Django 5.2 and not 6.1: 5.2 is the current LTS, and simplejwt 5.5.1 officially supports Django
up to 5.2. Why Python 3.14 and not 3.15: Django 5.2 supports Python up to 3.14.
