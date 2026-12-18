# Helpdesk, cloud native

A helpdesk / support ticket app (customers open tickets for their Apple products, staff answer in the Django admin),
running on **Amazon EKS**: built from [eks-platform-template](https://github.com/SziNo/eks-platform-template), the
platform that gives the cluster, the networking, the permissions, observability and the CI/CD patterns. This
repository adds the application and everything it needs around it: a managed database, a CDN for the frontend, the
secrets, the deployment pipeline.

> **Status:** phase A of the roadmap below: the application is in, the AWS parts follow phase by phase.

| Part     | Stack                                                                                                      |
| -------- | ---------------------------------------------------------------------------------------------------------- |
| Backend  | Python 3.14, Django 5.2 LTS, Django REST Framework, simplejwt, gunicorn ([README](apps/backend/README.md)) |
| Frontend | React 19, TypeScript (strict), Vite, Redux Toolkit ([README](apps/frontend/README.md))                     |
| Database | PostgreSQL 18: Amazon RDS in AWS, a `postgres` container locally                                           |
| Platform | EKS, Karpenter (spot), Envoy Gateway, Prometheus, Grafana, Loki: from the template                         |

## Architecture

```text
  browser ── HTTPS ──► CloudFront (one domain, HTTPS)
                         │
                         ├── /api/* ──► NLB ──► Envoy Gateway ──► backend pods ──► RDS PostgreSQL 18
                         │              (the platform's)          (gunicorn :8080)   (private subnets)
                         │              the HTTPRoute matches only requests with
                         │              CloudFront's secret header
                         │
                         └── default ─► S3 bucket: index.html + assets/
                                        (private, Origin Access Control; a CloudFront Function
                                        sends app routes like /tickets to index.html)

  Secrets:     AWS Secrets Manager → External Secrets Operator (Pod Identity, read-only) → a Kubernetes Secret
  Migrations:  a Kubernetes Job before every rollout, never at pod start
  Deployment:  GitHub Actions (push), no long-lived keys: OIDC roles, cluster access for ONE namespace
  Logs:        JSON to stdout → Alloy → Loki → Grafana
```

The frontend calls relative `/api/...` paths: one domain, no CORS, no API URL in the build.

## Decisions

The reasons, with the alternatives, are in [docs/project-notes.md](docs/project-notes.md). In short:

| Question                | Chosen                                                    | Instead of                                        |
| ----------------------- | --------------------------------------------------------- | ------------------------------------------------- |
| Deployment              | push: GitHub Actions applies the manifests                | GitOps (Argo CD): the next project shows that one |
| Database                | Amazon RDS for PostgreSQL 18                              | PostgreSQL in the cluster (a StatefulSet)         |
| Secrets in the cluster  | External Secrets Operator, from AWS Secrets Manager       | a Kubernetes Secret written by Terraform          |
| Only through CloudFront | a secret header from CloudFront, matched by the HTTPRoute | a CloudFront VPC origin with an internal NLB      |
| Manifests               | Kustomize (built into `kubectl`)                          | a Helm chart                                      |

## Repository structure

```text
apps/
├── backend/           Django API + its Dockerfile (the image for EKS)
└── frontend/          React app, built to static files (for S3)
docker-compose.yml     the whole app locally: postgres + migrate + backend + gateway
gateway/nginx.conf     the local stand-in for CloudFront (compose only)
terraform/             bootstrap, infra, platform, account: from the template (app: the project's AWS parts, phase C)
k8s/                   the Kubernetes manifests (phase E)
scripts/               the template's lifecycle scripts (build, check, destroy, cost)
.github/workflows/     the template's CI + the app's CI and deployment
docs/                  project-notes.md (this project's decisions) + the template's learning material
```

## Roadmap

- [x] **A. Foundations:** the application, the local stack, the repository settings, the app's CI
- [ ] **B. Image:** the backend image to ECR from CI (keyless)
- [ ] **C. AWS parts** (`terraform/app`): RDS, the S3 bucket, CloudFront, the deploy roles
- [ ] **D. Secrets:** External Secrets Operator with a read-only Pod Identity role
- [ ] **E. Manifests** (Kustomize): migration Job, Deployment, Service, HTTPRoute, PodDisruptionBudget, HPA
- [ ] **F. Deployment** from GitHub Actions: migrate, roll out, upload the frontend
- [ ] **G. Observability** for the app: its logs in Grafana
- [ ] **H. Live test** and teardown, with the bill

## The platform underneath

The cluster and everything below it come from
[eks-platform-template](https://github.com/SziNo/eks-platform-template): its README explains how to build and destroy
it step by step, and its learning path ([docs/README.md](docs/README.md)) explains how it works. The scripts are the
same: `./scripts/cost-estimate.sh`, `./scripts/apply-all.sh`, `./scripts/smoke-test.sh`, `./scripts/teardown.sh`.

## How it was built

Step by step, together with Claude (Anthropic's AI assistant) in a chat, deliberately **not** with Claude Code: no
agent wrote the repository for me. Every piece was planned and discussed first; then I put it in place, ran it and
checked it, one part at a time. The goal is to understand every line, not only to have it.

## Run it locally

### 1. Everything in containers (like AWS)

Needs Docker and Node (for the frontend build).

```bash
cp .env.example .env               # fill in POSTGRES_PASSWORD and DJANGO_SECRET_KEY
npm --prefix apps/frontend ci
npm --prefix apps/frontend run build    # the gateway serves apps/frontend/dist
docker compose up --build          # http://localhost:8000
```

- `postgres` (pinned `postgres:18.7-trixie`) starts first; `migrate` runs the migrations once and
  exits; `backend` (gunicorn) starts only after `migrate` **completed successfully**; `gateway`
  starts when the backend's `/readyz` answers.
- Only the gateway is reachable from your machine (`localhost:8000`); postgres and the backend are
  only inside the compose network.
- A staff user for the admin (http://localhost:8000/api/admin/):
  `docker compose exec backend python manage.py createsuperuser`
- The health checks are not routed through the gateway (like through CloudFront). Call them in the
  container: `docker compose exec backend python -c "import urllib.request as u; print(u.urlopen('http://localhost:8080/readyz').read())"`
- After the start (and after the checks above), the backend log must contain no `error` (or
  `critical`) line. The command prints the offending lines and exits non-zero if there is one:
  `! docker compose logs --no-color --no-log-prefix backend | grep -E '"level": "(error|critical)"'`
- After a frontend change: `npm --prefix apps/frontend run build`, then reload the page (the gateway
  serves the folder directly).
- Stop: `docker compose down` (data stays) or `docker compose down -v` (deletes the database volume).

### 2. Development mode (app without containers)

```bash
# PostgreSQL only
docker run -d --name helpdesk-db -p 5432:5432 \
  -e POSTGRES_DB=helpdesk -e POSTGRES_USER=helpdesk -e POSTGRES_PASSWORD=helpdesk \
  postgres:18.7-trixie

# Backend: http://localhost:8080
cd apps/backend
cp .env.example .env               # DJANGO_SECRET_KEY, DB_PASSWORD=helpdesk
uv sync
uv run --env-file .env manage.py migrate
uv run --env-file .env manage.py runserver 8080

# Frontend: http://localhost:3000 (Vite forwards /api to :8080)
cd apps/frontend
npm ci
npm run dev
```

## Environment variables

| Where          | Variables                                                                                                                                                                                                                                                                                                                        |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| backend        | required: `DJANGO_SECRET_KEY`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DJANGO_ALLOWED_HOSTS`; optional: `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_DEBUG`, `PORT`, `TRUSTED_PROXY_CIDRS`, `WEB_CONCURRENCY`, `GUNICORN_THREADS`. Details: [apps/backend/README.md](apps/backend/README.md#environment-variables) |
| backend tests  | `TEST_DATABASE_URL` (a local test database only, see the backend README)                                                                                                                                                                                                                                                         |
| frontend       | none at runtime or build time; `VITE_DEV_API_TARGET` only for the dev server                                                                                                                                                                                                                                                     |
| docker compose | `POSTGRES_PASSWORD`, `DJANGO_SECRET_KEY` in the root `.env` (from `.env.example`)                                                                                                                                                                                                                                                |

No secret is in any committed file. Every `.env` is git-ignored (root and both apps); only the
`.env.example` files with empty values are committed.

## Endpoints

| Method           | Path                                           | Auth    |
| ---------------- | ---------------------------------------------- | ------- |
| POST             | `/api/users` (register), `/api/users/login`    | -       |
| GET              | `/api/users/me`                                | Bearer  |
| GET, POST        | `/api/tickets`                                 | Bearer  |
| GET, PUT, DELETE | `/api/tickets/<id>`                            | Bearer  |
| GET, POST        | `/api/tickets/<id>/notes`                      | Bearer  |
|                  | `/api/admin/` (Django admin, staff)            | session |
| GET              | `/healthz`, `/readyz` (probes, not under /api) | -       |

Bodies, answers, status codes and error messages: [apps/backend/README.md](apps/backend/README.md#endpoints).

## Tests

| Part     | Tools                                                 | Tests | Command                                                                                       |
| -------- | ----------------------------------------------------- | ----- | --------------------------------------------------------------------------------------------- |
| backend  | pytest, pytest-django, DRF APIClient, real PostgreSQL | 127   | `TEST_DATABASE_URL=postgresql://helpdesk:helpdesk@localhost:5433/helpdesk_test uv run pytest` |
| frontend | Vitest, jsdom, React Testing Library                  | 32    | `npm test`                                                                                    |

Both run once and return a non-zero exit code on failure, so CI can use them as they are. Both are
independent of test order and time zone. Lint: `uv run ruff check . && uv run ruff format --check .`
(backend), `npm run typecheck && npm run lint` (frontend). The backend tests refuse to run unless
`TEST_DATABASE_URL` is clearly a local test database (see the backend README).

## Versions

| What                            | Version                                     |
| ------------------------------- | ------------------------------------------- |
| Python                          | 3.14.11 (`python:3.14.11-slim-trixie`)      |
| Django / DRF / simplejwt        | 5.2.20 LTS / 3.18.3 / 5.5.1                 |
| psycopg / gunicorn / whitenoise | 3.3.10 / 27.0.1 / 6.12.0                    |
| pytest / pytest-django / ruff   | 9.2.0 / 4.14.0 / 0.17.7                     |
| uv                              | 0.13.15                                     |
| Node.js                         | 26.15.0 LTS                                 |
| TypeScript / Vite / React       | 6.0.3 / 8.4.2 / 19.3.1                      |
| PostgreSQL                      | `postgres:18.7-trixie`                      |
| Gateway (compose only)          | `nginxinc/nginx-unprivileged:1.30.6-alpine` |

The full lists are in the two app READMEs. Every version is pinned exactly: `uv.lock`,
`package-lock.json` and exact image tags.

**PostgreSQL and RDS:** the default PostgreSQL version of Amazon RDS was 18.3 when this was written
(`aws rds describe-db-engine-versions --default-only --engine postgres`), and RDS offers 18.1-18.7.
Locally the newest 18.x that RDS also offers is used (18.7); the RDS instance should use
`engine_version = "18.7"`. **The major version of the compose / test image must always match the
RDS engine.**

## What changed compared to the MERN version

### Stack

| Part     | MERN (`helpdesk-eks-ready`)                               | Now                                                                       |
| -------- | --------------------------------------------------------- | ------------------------------------------------------------------------- |
| Backend  | Node 24, Express 5, Mongoose 9, bcrypt, JWT               | Python 3.14, Django 5.2 LTS, DRF, simplejwt, gunicorn                     |
| Database | MongoDB (Atlas planned)                                   | PostgreSQL 18 (Amazon RDS)                                                |
| Frontend | React 19, Vite, **JavaScript**, nginx container           | React 19, Vite, **TypeScript (strict)**, static build for S3 + CloudFront |
| Routing  | Kubernetes Gateway: `/api` → backend, `/` → frontend pods | CloudFront: `/api/*` → backend (NLB → Envoy), everything else → S3        |
| Admin    | none                                                      | Django admin at `/api/admin/`                                             |

Why Django + DRF: its built-in user model, password hashing, ORM, migrations and admin cover most
of what this app needs, with less code to own. Why S3 + CloudFront for the frontend: static files
need no pods; it is cheaper, scales by itself, and CloudFront gives HTTPS and one domain for the app
and the API.

### Data model: MongoDB → PostgreSQL

| MongoDB (Mongoose)                             | PostgreSQL (Django)                                                                                                                                                                   |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `users` (name, email, password, isAdmin)       | `accounts_user`: custom user model from the first migration, login with e-mail, `is_staff` / `is_superuser` instead of `isAdmin`, Django's password hashing instead of bcrypt by hand |
| `tickets` (user ref, product enum, ...)        | `tickets_ticket`: real foreign key (ON DELETE CASCADE), CHECK constraints for product and status, index `(user_id, created_at)`                                                       |
| `notes` (user, ticket, text, isStaff, staffId) | `tickets_note`: foreign keys (ticket CASCADE, user RESTRICT), index `(ticket_id, created_at)`; `staffId` removed (never used)                                                         |
| ObjectId `_id`                                 | UUIDv7 `id`                                                                                                                                                                           |
| no rules between documents                     | the database enforces the relations and the allowed values                                                                                                                            |

### API

- **`_id` → `id`** in every response (decision 2). The other field names stay (`createdAt`,
  `updatedAt`, `isStaff`); `__v` is gone.
- **Another user's ticket or its notes: 401 → 404** (decision 4; this was the open point of the
  MERN version). The answer does not reveal that the ticket exists.
- **One error format:** every error is `{"message": "..."}`. The old `stack` field is gone; an
  unexpected error answers `Internal server error` (the details go to the log; with
  `DJANGO_DEBUG=true` the real message).
- **Adding a note answers 201** (was 200), like creating a ticket.
- **Passwords** must pass Django's password validators (length, common, numeric, similarity); the
  message appears in a toast.
- **E-mail addresses are lower-cased** on register and login: `Elek@Example.com` and
  `elek@example.com` are the same account.
- **Invalid e-mail format** on register: 400 (`Enter a valid email address.`).
- **Inactive users** (`is_active = False`) cannot log in, and their tokens stop working (401).
- **Trailing slash:** `/api/x` and `/api/x/` both work, without redirect.
- **Auth stays a JWT** in `Authorization: Bearer <token>`, 30 days, no refresh (decision 3).

### Kept from the MERN version

The behaviour of the "Old bugs fixed" list is kept, each with a regression test:

1. An unexpected error answers **500**, never 200 (backend `test_regression.py`).
2. Deleting a ticket really deletes it.
3. Notes of a missing ticket: **404**, not a crash.
4. The token of a deleted user: **401**.
5. `PUT /api/tickets/<id>` changes only `product`, `description`, `status`, with validation; the
   owner cannot be changed.
6. Closing a ticket right after a reload of its page works (toast + redirect), and adding a note
   to a note list that failed to load works; `toastError` always shows text (frontend slice tests
   and `Ticket.test.tsx`).

Also kept: the frontend's 404 page for unknown routes, the health endpoints, the startup check of
the required variables, JSON logs with a request line, the real client IP only from trusted proxies,
graceful shutdown, a non-root numeric user in the image.

### Small frontend fixes found while porting

- The login page shows the spinner while logging in (the old `login.pending` set `isLoading` to
  `false`, unlike register).
- The ticket list shows an error toast if loading fails (it failed silently before).
- The "Customer Email" label of the new ticket form pointed to the name field (`htmlFor`).

### Decisions

1. **Django + DRF**, not FastAPI: built-in user model, password hashing, ORM, migrations, admin.
2. **`id` instead of `_id`** in every response; the TypeScript frontend uses `id`.
3. **Auth stays a JWT** in the `Authorization` header, stored in `localStorage`, one access token
   for 30 days, no refresh flow. Register and login answer `{ id, name, email, token }`.
4. **Another user's ticket answers 404**, not 401: it does not reveal that the ticket exists.
5. **Django admin for staff** at `/api/admin/`, static files at `/api/static/` (WhiteNoise), so the
   CloudFront rule `/api/*` reaches both.
6. **The folder structure of the template** (`apps/backend/`, `apps/frontend/`).
7. **Only the application now**: no Terraform, Kubernetes manifests or workflows yet.
8. **Staff users are deactivated, not deleted** (`is_active = False`). `tickets_note.user_id` is
   `ON DELETE RESTRICT`, so a staff user with notes on other people's tickets cannot be deleted;
   deactivation blocks the login and the tokens but keeps their notes. Deleting a customer still
   works: their tickets and notes go with them.
9. **`SECURE_PROXY_SSL_HEADER` is not set**: Envoy listens on HTTP and sets
   `X-Forwarded-Proto: http`, and other headers could be faked through the public NLB.
   `DJANGO_CSRF_TRUSTED_ORIGINS` covers the admin form; CloudFront does the HTTPS redirect and HSTS.
10. **Migrations never run at container start**: a separate command (compose: the `migrate`
    service; Kubernetes: a Job).
11. **uv** for the Python dependencies: one tool for the Python version, the virtual environment and
    a lock file with hashes; fast, cached Docker builds.
12. **TypeScript 6.0.3**, not 7: typescript-eslint does not support 7 yet.

## Open points

- **httpOnly cookie instead of `localStorage`.** The token in `localStorage` can be read by any
  script on the page (XSS). An httpOnly, `Secure`, `SameSite` cookie set by the backend would hide
  it from JavaScript; it needs CSRF protection for the API and a change in the frontend's auth
  service.
- **Refresh tokens.** One access token for 30 days means a stolen token works for 30 days and
  cannot be revoked. Short access tokens (minutes) with a refresh token (simplejwt supports it,
  with a blacklist for logout) would fix this.
- **Expired token in the frontend.** After 30 days every call answers `Not authorized` in a toast,
  but the user is not logged out. The frontend could log out on any 401 (an axios interceptor).
- **The real client IP in AWS.** CloudFront's edge addresses are public, so with the default
  `TRUSTED_PROXY_CIDRS` (private ranges) the request log shows the CloudFront edge IP, not the
  visitor. Options: add CloudFront's origin-facing ranges (the managed prefix list
  `com.amazonaws.global.cloudfront.origin-facing`) to `TRUSTED_PROXY_CIDRS`, or read the
  `CloudFront-Viewer-Address` header, but only after making sure the origin can be reached only
  through CloudFront (otherwise it can be faked).
- **Origin only through CloudFront.** The NLB is public: requests can skip CloudFront. A secret
  header added by CloudFront and checked at the gateway, or a security group with the CloudFront
  prefix list, would close this.
- **Staff in the app.** Staff answer in the Django admin; there is no staff view in the React app.
